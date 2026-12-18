import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import '../config.dart';
import '../models/user.dart';
import 'token_store.dart';

class ApiException implements Exception {
  final String message;
  final int? statusCode;
  const ApiException(this.message, [this.statusCode]);
  @override
  String toString() => message;
}

/// HTTP client for the Ferovia backend: adds the Bearer token, and on a 401 renews it once with the refresh
/// token (one renewal at a time) and repeats the request. If the renewal is refused the session is cleared.
class ApiClient {
  final String baseUrl;
  final TokenStore tokens;
  final http.Client _http;

  /// Called after the session was cleared because the refresh token was refused (the app goes back to Login).
  void Function()? onSessionExpired;

  Future<bool>? _refreshing;

  ApiClient({String? baseUrl, required this.tokens, http.Client? client})
      : baseUrl = _normalise(baseUrl ?? kApiBaseUrl),
        _http = client ?? http.Client();

  static String _normalise(String u) => u.endsWith('/') ? u : '$u/';

  Uri _uri(String path, [Map<String, String?>? query]) {
    final q = <String, String>{};
    query?.forEach((k, v) {
      if (v != null && v.isNotEmpty) q[k] = v;
    });
    return Uri.parse('$baseUrl$path').replace(queryParameters: q.isEmpty ? null : q);
  }

  Future<http.Response> _send(
    String method,
    String path, {
    Object? body,
    Map<String, String?>? query,
    bool auth = true,
    Map<String, String>? headers,
    bool retry = true,
  }) async {
    final session = auth ? await tokens.read() : null;
    final h = <String, String>{
      'Accept': 'application/json',
      if (body != null) 'Content-Type': 'application/json',
      if (session != null && session.accessToken.isNotEmpty) 'Authorization': 'Bearer ${session.accessToken}',
      ...?headers,
    };
    final req = http.Request(method, _uri(path, query))..headers.addAll(h);
    if (body != null) req.body = jsonEncode(body);
    final http.Response res;
    try {
      res = await http.Response.fromStream(await _http.send(req).timeout(const Duration(seconds: 60)));
    } on TimeoutException {
      throw const ApiException('The server took too long to answer. Please try again.');
    } catch (e) {
      throw const ApiException('Cannot reach the server. Check your internet connection.');
    }
    if (res.statusCode == 401 && auth && retry && session != null) {
      final failedToken = session.accessToken;
      if (await _refresh(failedToken)) {
        return _send(method, path, body: body, query: query, auth: auth, headers: headers, retry: false);
      }
    }
    return res;
  }

  /// One renewal at a time: concurrent 401s share the same refresh call.
  Future<bool> _refresh(String failedToken) {
    return _refreshing ??= _doRefresh(failedToken).whenComplete(() => _refreshing = null);
  }

  Future<bool> _doRefresh(String failedToken) async {
    final current = await tokens.read();
    if (current == null || current.refreshToken.isEmpty) return false;
    // another request already renewed it
    if (current.accessToken.isNotEmpty && current.accessToken != failedToken) return true;
    try {
      final res = await _http.post(
        _uri('api/auth/refresh/'),
        headers: {'Content-Type': 'application/json', 'Accept': 'application/json'},
        body: jsonEncode({'refresh': current.refreshToken}),
      );
      if (res.statusCode == 200) {
        final j = jsonDecode(res.body) as Map<String, dynamic>;
        await tokens.updateTokens(j['access'] as String, j['refresh'] as String?);
        return true;
      }
      if (res.statusCode == 400 || res.statusCode == 401) {
        await tokens.clear();
        onSessionExpired?.call();
      }
      return false;
    } catch (_) {
      return false; // offline: keep the session, try again later
    }
  }

  /// Readable text from an error reply: "detail", or the first field message.
  static String errorMessage(http.Response r, String fallback) {
    try {
      final j = jsonDecode(utf8.decode(r.bodyBytes));
      if (j is Map) {
        if (j['detail'] != null) return j['detail'].toString();
        for (final v in j.values) {
          if (v is List && v.isNotEmpty) return v.first.toString();
          if (v is String && v.isNotEmpty) return v;
        }
      }
    } catch (_) {}
    return fallback;
  }

  dynamic _json(http.Response r, String fallback) {
    if (r.statusCode >= 200 && r.statusCode < 300) {
      if (r.bodyBytes.isEmpty) return null;
      return jsonDecode(utf8.decode(r.bodyBytes));
    }
    throw ApiException(errorMessage(r, fallback), r.statusCode);
  }

  Future<dynamic> get(String path, {Map<String, String?>? query, String fallback = 'Request failed.'}) async =>
      _json(await _send('GET', path, query: query), fallback);

  Future<dynamic> post(String path, {Object? body, String fallback = 'Request failed.'}) async =>
      _json(await _send('POST', path, body: body ?? const {}), fallback);

  /// Upload one file as multipart form data (used for CSV import). Renews the token on a 401 like [_send].
  Future<dynamic> postFile(String path, List<int> bytes, String filename,
      {String field = 'file', String fallback = 'Upload failed.', bool retry = true}) async {
    final session = await tokens.read();
    final req = http.MultipartRequest('POST', _uri(path))
      ..headers['Accept'] = 'application/json'
      ..files.add(http.MultipartFile.fromBytes(field, bytes, filename: filename));
    if (session != null && session.accessToken.isNotEmpty) {
      req.headers['Authorization'] = 'Bearer ${session.accessToken}';
    }
    final http.Response res;
    try {
      res = await http.Response.fromStream(await _http.send(req).timeout(const Duration(seconds: 120)));
    } catch (_) {
      throw const ApiException('Cannot reach the server. Check your internet connection.');
    }
    if (res.statusCode == 401 && retry && session != null && await _refresh(session.accessToken)) {
      return postFile(path, bytes, filename, field: field, fallback: fallback, retry: false);
    }
    return _json(res, fallback);
  }

  Future<dynamic> put(String path, {Object? body, String fallback = 'Request failed.'}) async =>
      _json(await _send('PUT', path, body: body ?? const {}), fallback);

  /// Downloads a binary file (the PDF report). `Accept: */*` because the server answers 406 to application/pdf.
  Future<List<int>> getBytes(String path, {String fallback = 'Download failed.'}) async {
    final r = await _send('GET', path, headers: {'Accept': '*/*'});
    if (r.statusCode >= 200 && r.statusCode < 300) return r.bodyBytes;
    throw ApiException(errorMessage(r, fallback), r.statusCode);
  }

  Future<dynamic> delete(String path, {String fallback = 'Request failed.'}) async =>
      _json(await _send('DELETE', path), fallback);

  Future<dynamic> patch(String path, {Object? body, String fallback = 'Request failed.'}) async =>
      _json(await _send('PATCH', path, body: body ?? const {}), fallback);

  /// Cheap change check: the server answers 304 when nothing changed since [etag].
  Future<({String? token, String? etag})> sync(String? etag) async {
    final r = await _send('GET', 'api/sync/', headers: {if (etag != null) 'If-None-Match': etag});
    if (r.statusCode == 304) return (token: null, etag: etag);
    if (r.statusCode == 200) {
      final j = jsonDecode(r.body) as Map<String, dynamic>;
      return (token: j['token'] as String?, etag: r.headers['etag']);
    }
    throw ApiException('sync failed', r.statusCode);
  }

  // ---- auth -------------------------------------------------------------------------------------------------
  Future<User> login(String email, String password) async {
    final r = await _send('POST', 'api/auth/login/',
        body: {'email': email.trim().toLowerCase(), 'password': password}, auth: false);
    final j = _json(r, 'Invalid email or password.') as Map<String, dynamic>;
    final user = User.fromJson(j['user'] as Map<String, dynamic>);
    await tokens.save(j['access'] as String, j['refresh'] as String, user);
    return user;
  }

  Future<User> profile() async {
    final j = await get('api/auth/profile/', fallback: 'Failed to load profile.') as Map<String, dynamic>;
    final user = User.fromJson(j);
    await tokens.updateUser(user);
    return user;
  }

  Future<void> changePassword(String oldPw, String newPw, String confirm) async {
    await post('api/auth/change-password/',
        body: {'old_password': oldPw, 'new_password': newPw, 'new_password_confirm': confirm},
        fallback: 'Could not update password.');
  }

  /// Ends the session on the server (refresh token is blacklisted) and clears it here. Never throws.
  Future<void> logout() async {
    final s = await tokens.read();
    try {
      if (s != null) {
        await _send('POST', 'api/auth/logout/', body: {'refresh': s.refreshToken}, retry: false);
      }
    } catch (_) {}
    await tokens.clear();
  }
}
