import 'dart:convert';

import 'package:ferovia_flutter/api/api_client.dart';
import 'package:ferovia_flutter/api/token_store.dart';
import 'package:ferovia_flutter/models/user.dart';
import 'package:ferovia_flutter/policy/role_policy.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'test_helpers.dart';

void main() {
  group('token refresh', () {
    test('a 401 renews the access token once and repeats the request', () async {
      final store = MemoryTokenStore();
      await store.save('old', 'ref', User.fromJson(userJson()));
      final calls = <String>[];
      final api = ApiClient(
        baseUrl: 'http://t/',
        tokens: store,
        client: MockClient((req) async {
          calls.add('${req.method} ${req.url.path} ${req.headers['Authorization'] ?? '-'}');
          if (req.url.path.endsWith('/auth/refresh/')) return jsonResponse({'access': 'new', 'refresh': 'ref2'});
          if (req.headers['Authorization'] == 'Bearer new') return jsonResponse({'ok': true});
          return jsonResponse({'detail': 'expired'}, 401);
        }),
      );
      final j = await api.get('api/dashboard/summary/');
      expect(j['ok'], true);
      expect(calls, [
        'GET /api/dashboard/summary/ Bearer old',
        'POST /api/auth/refresh/ -',
        'GET /api/dashboard/summary/ Bearer new',
      ]);
      final s = (await store.read())!;
      expect(s.accessToken, 'new');
      expect(s.refreshToken, 'ref2'); // rotated refresh token is kept
    });

    test('several 401s at once share one refresh call', () async {
      final store = MemoryTokenStore();
      await store.save('old', 'ref', User.fromJson(userJson()));
      var refreshCalls = 0;
      final api = ApiClient(
        baseUrl: 'http://t/',
        tokens: store,
        client: MockClient((req) async {
          if (req.url.path.endsWith('/auth/refresh/')) {
            refreshCalls++;
            await Future<void>.delayed(const Duration(milliseconds: 20));
            return jsonResponse({'access': 'new'});
          }
          if (req.headers['Authorization'] == 'Bearer new') return jsonResponse({'ok': true});
          return jsonResponse({'detail': 'expired'}, 401);
        }),
      );
      await Future.wait([api.get('api/a/'), api.get('api/b/'), api.get('api/c/')]);
      expect(refreshCalls, 1);
    });

    test('a refused refresh clears the session and tells the app', () async {
      final store = MemoryTokenStore();
      await store.save('old', 'ref', User.fromJson(userJson()));
      var expired = false;
      final api = ApiClient(
        baseUrl: 'http://t/',
        tokens: store,
        client: MockClient((req) async => jsonResponse({'detail': 'bad'}, 401)),
      )..onSessionExpired = () => expired = true;
      await expectLater(api.get('api/x/'), throwsA(isA<ApiException>()));
      expect(expired, true);
      expect(await store.read(), isNull);
    });

    test('login and refresh calls carry no Authorization header', () async {
      final store = MemoryTokenStore();
      await store.save('old', 'ref', User.fromJson(userJson()));
      late http.BaseRequest seen;
      final api = ApiClient(
        baseUrl: 'http://t/',
        tokens: store,
        client: MockClient((req) async {
          seen = req;
          return jsonResponse({'user': userJson(), 'access': 'a', 'refresh': 'r'});
        }),
      );
      await api.login('A@B.com', 'x');
      expect(seen.headers.containsKey('Authorization'), false);
    });
  });

  group('errors', () {
    test('an error says what is wrong and what to do next', () {
      String msg(int code, Object body, [String fallback = 'Could not save.']) => ApiClient.errorMessage(http.Response(jsonEncode(body), code), fallback);
      final rows = msg(400, {'rows': [{'row': 3, 'errors': {'ph': ['Ensure this value is less than or equal to 14.']}}]});
      expect(rows, allOf(contains('Nothing was imported or saved'), contains('Row 3: ph: Ensure this value'), isNot(contains('Instance of'))));
      expect(msg(403, {}), contains('Ask an Admin'));
      expect(msg(404, {}), contains('not found'));
      expect(msg(500, {}), allOf(contains('status 500'), contains('nothing was changed')));
      expect(msg(400, {'detail': 'Say why.'}), 'Say why.');
    });

    test('network failure becomes a readable message', () async {
      final api = ApiClient(
          baseUrl: 'http://t/', tokens: MemoryTokenStore(), client: MockClient((_) async => throw http.ClientException('x')));
      await expectLater(api.get('api/x/', fallback: 'f'), throwsA(predicate((e) => e.toString().contains('Cannot reach'))));
    });

    test('field errors are shown as text', () {
      final r = http.Response(jsonEncode({'new_password': ['Too common.']}), 400);
      expect(ApiClient.errorMessage(r, 'fallback'), 'Too common.');
    });
  });

  group('role policy', () {
    test('Admin with user.manage gets Settings; a QC user does not', () {
      expect(RolePolicy.hasSettings({'user.manage'}), true);
      expect(RolePolicy.hasSettings({'qc.verify', 'batch.view'}), false);
    });
    test('navigation tabs follow the permissions', () {
      // Home, Batches, Alerts and Settings for everyone: the Simulator and AFIE now live in the batch page's Analysis tab
      final expected = ['nav_dashboard_tab', 'nav_batches_tab', 'nav_alerts_tab', 'nav_profile_tab'];
      expect(RolePolicy.navTags({'batch.view', 'reading.add'}), expected);
      expect(RolePolicy.navTags({'simulator.run', 'ai.recommend'}), expected);
    });
    test('password rules match the server', () {
      expect(PasswordRules.problem('Abcdef1!', 'Abcdef1!'), isNull);
      expect(PasswordRules.problem('abcdefg1', 'abcdefg1'), isNotNull);
      expect(PasswordRules.problem('Abcdef1!', 'Abcdef1?'), 'Passwords do not match.');
    });
  });
}
