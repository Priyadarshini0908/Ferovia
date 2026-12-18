import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import '../models/user.dart';

class Session {
  final String accessToken;
  final String refreshToken;
  final User user;
  const Session(this.accessToken, this.refreshToken, this.user);
  bool get isLoggedIn => accessToken.isNotEmpty && refreshToken.isNotEmpty;
}

/// Where the JWT pair and the signed-in user live. Secure storage on the phone, in memory in tests.
abstract class TokenStore {
  Future<Session?> read();
  Future<void> save(String access, String refresh, User user);
  Future<void> updateTokens(String access, String? refresh);
  Future<void> updateUser(User user);
  Future<void> clear();
}

class SecureTokenStore implements TokenStore {
  static const _kAccess = 'access_token';
  static const _kRefresh = 'refresh_token';
  static const _kUser = 'user_json';
  final FlutterSecureStorage _s = const FlutterSecureStorage();

  @override
  Future<Session?> read() async {
    final a = await _s.read(key: _kAccess);
    final r = await _s.read(key: _kRefresh);
    final u = await _s.read(key: _kUser);
    if (a == null || r == null || u == null) return null;
    try {
      return Session(a, r, User.fromJson(jsonDecode(u) as Map<String, dynamic>));
    } catch (_) {
      return null;
    }
  }

  @override
  Future<void> save(String access, String refresh, User user) async {
    await _s.write(key: _kAccess, value: access);
    await _s.write(key: _kRefresh, value: refresh);
    await _s.write(key: _kUser, value: jsonEncode(user.toJson()));
  }

  @override
  Future<void> updateTokens(String access, String? refresh) async {
    await _s.write(key: _kAccess, value: access);
    if (refresh != null) await _s.write(key: _kRefresh, value: refresh);
  }

  @override
  Future<void> updateUser(User user) => _s.write(key: _kUser, value: jsonEncode(user.toJson()));

  @override
  Future<void> clear() async {
    await _s.delete(key: _kAccess);
    await _s.delete(key: _kRefresh);
    await _s.delete(key: _kUser);
  }
}

class MemoryTokenStore implements TokenStore {
  Session? _session;
  @override
  Future<Session?> read() async => _session;
  @override
  Future<void> save(String access, String refresh, User user) async => _session = Session(access, refresh, user);
  @override
  Future<void> updateTokens(String access, String? refresh) async {
    final s = _session;
    if (s != null) _session = Session(access, refresh ?? s.refreshToken, s.user);
  }

  @override
  Future<void> updateUser(User user) async {
    final s = _session;
    if (s != null) _session = Session(s.accessToken, s.refreshToken, user);
  }

  @override
  Future<void> clear() async => _session = null;
}
