import 'package:ferovia_flutter/api/token_store.dart';
import 'package:ferovia_flutter/app.dart';
import 'package:ferovia_flutter/models/user.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'test_helpers.dart';
import 'phase3_test.dart' show scrollTo;

Finder byTag(String tag) => find.byKey(Key(tag));

Future<void> _boot(WidgetTester t, FakeBackend be, {TokenStore? store}) async {
  await t.pumpWidget(FeroviaApp(api: be.api(store)));
  await t.pumpAndSettle();
}

/// Removes the app so the 5-second sync timer is cancelled before the test ends.
Future<void> _close(WidgetTester t) async {
  await t.pumpWidget(const SizedBox());
  await t.pump();
}

Future<void> _signIn(WidgetTester t, {String email = 'engineer@ferovia.local', String pw = 'Secret#123'}) async {
  await t.enterText(byTag('login_email_input'), email);
  await t.enterText(byTag('login_password_input'), pw);
  await t.tap(byTag('login_submit_btn'));
  await t.pumpAndSettle();
}

void main() {
  testWidgets('login screen shows title, both inputs and the Sign In button', (t) async {
    await _boot(t, FakeBackend());
    expect(byTag('login_title_text'), findsOneWidget);
    expect(byTag('login_subtitle_text'), findsOneWidget);
    expect(byTag('login_email_input'), findsOneWidget);
    expect(byTag('login_password_input'), findsOneWidget);
    expect(byTag('login_submit_btn'), findsOneWidget);
    expect(find.text('Accounts are created by your administrator.'), findsOneWidget);
  });

  testWidgets('empty email/password shows an error and sends nothing', (t) async {
    final be = FakeBackend();
    await _boot(t, be);
    await t.tap(byTag('login_submit_btn'));
    await t.pumpAndSettle();
    expect(byTag('login_error_banner'), findsOneWidget);
    expect(be.requests.where((r) => r.url.path.endsWith('/auth/login/')), isEmpty);
  });

  testWidgets('wrong credentials show the server message and stay on Login', (t) async {
    final be = FakeBackend()..loginOk = false;
    await _boot(t, be);
    await _signIn(t);
    expect(byTag('login_error_banner'), findsOneWidget);
    expect(find.textContaining('No active account'), findsOneWidget);
    expect(byTag('login_submit_btn'), findsOneWidget);
  });

  testWidgets('good login lands on the Dashboard with KPI cards and charts', (t) async {
    final be = FakeBackend();
    await _boot(t, be);
    await _signIn(t);
    expect(byTag('dashboard_title_text'), findsOneWidget);
    expect(find.text('12'), findsOneWidget); // total batches
    expect(find.text('4'), findsWidgets); // active
    for (final tag in [
      'dashboard_total_card',
      'dashboard_active_card',
      'dashboard_completed_card',
      'dashboard_yield_card',
    ]) {
      expect(byTag(tag), findsOneWidget, reason: tag);
    }
    expect(find.text('41.2'), findsOneWidget); // titre from analytics
    expect(find.text('Signed in as Tomas Weber'), findsOneWidget);   // the role is said once, in the badge
    expect(find.descendant(of: find.byKey(const Key('dashboard_role_badge')), matching: find.textContaining('Engineer', findRichText: true)), findsOneWidget);
    // the charts are further down: scroll to them like a user does
    for (final tag in ['dashboard_status_chart', 'dashboard_temp_chart', 'dashboard_ph_chart', 'dashboard_yield_chart']) {
      await t.scrollUntilVisible(byTag(tag), 300, scrollable: find.byType(Scrollable).first);
      expect(byTag(tag), findsOneWidget, reason: tag);
    }
    await _close(t);
  });

  testWidgets('login sends the lower-cased, trimmed email', (t) async {
    final be = FakeBackend();
    await _boot(t, be);
    await _signIn(t, email: '  Engineer@Ferovia.LOCAL ');
    final login = be.requests.firstWhere((r) => r.url.path.endsWith('/auth/login/'));
    expect(login.body, contains('"email":"engineer@ferovia.local"'));
    await _close(t);
  });

  testWidgets('"My batches" shows only with the batch.create permission', (t) async {
    final withCreate = FakeBackend();
    await _boot(t, withCreate);
    await _signIn(t);
    expect(byTag('dashboard_my_batches_title_text'), findsOneWidget);
    expect(find.textContaining('B-100'), findsOneWidget);
    await _close(t);

    final viewOnly = FakeBackend()..user = userJson(designation: 'QC Analyst', permissions: ['batch.view', 'qc.verify']);
    await _boot(t, viewOnly);
    await _signIn(t);
    expect(byTag('dashboard_title_text'), findsOneWidget);
    expect(byTag('dashboard_my_batches_title_text'), findsNothing);
    expect(viewOnly.requests.where((r) => r.url.queryParameters['mine'] == 'true'), isEmpty);
    await _close(t);
  });

  testWidgets('the admin title shows when there is no designation', (t) async {
    final be = FakeBackend()..user = userJson(role: 'admin', designation: '', permissions: ['batch.view', 'user.manage']);
    await _boot(t, be);
    await _signIn(t);
    expect(find.text('Signed in as Tomas Weber'), findsOneWidget);   // the role is said once, in the badge
    expect(find.descendant(of: find.byKey(const Key('dashboard_role_badge')), matching: find.textContaining('Admin', findRichText: true)), findsOneWidget);
    await _close(t);
  });

  testWidgets('a temporary password forces the Set password screen', (t) async {
    final be = FakeBackend()..mustChange = true;
    await _boot(t, be);
    await _signIn(t);
    expect(byTag('set_password_title_text'), findsOneWidget);
    expect(byTag('dashboard_title_text'), findsNothing);

    // weak password is refused before anything is sent
    await t.enterText(byTag('set_password_old_input'), 'Temp#1234');
    await t.enterText(byTag('set_password_new_input'), 'weak');
    await t.enterText(byTag('set_password_confirm_input'), 'weak');
    await t.tap(byTag('set_password_save_btn'));
    await t.pumpAndSettle();
    expect(byTag('set_password_error_banner'), findsOneWidget);
    expect(be.requests.where((r) => r.url.path.endsWith('/change-password/')), isEmpty);

    // a good one goes through and the app opens
    await t.enterText(byTag('set_password_new_input'), 'Better#Pass1');
    await t.enterText(byTag('set_password_confirm_input'), 'Better#Pass1');
    await t.tap(byTag('set_password_save_btn'));
    await t.pumpAndSettle();
    expect(byTag('dashboard_title_text'), findsOneWidget);
    await _close(t);
  });

  testWidgets('a saved session skips Login; Sign out returns to it and clears the tokens', (t) async {
    final store = MemoryTokenStore();
    await store.save('acc0', 'ref0', User.fromJson(userJson()));
    final be = FakeBackend();
    await _boot(t, be, store: store);
    expect(byTag('dashboard_title_text'), findsOneWidget);

    await t.tap(byTag('nav_profile_tab'));
    await t.pumpAndSettle();
    expect(byTag('profile_title_text'), findsOneWidget);
    await scrollTo(t, 'profile_logout_btn');
    await t.tap(byTag('profile_logout_btn'));
    await t.pumpAndSettle();

    expect(byTag('login_submit_btn'), findsOneWidget);
    expect(await store.read(), isNull);
    final logout = be.requests.firstWhere((r) => r.url.path.endsWith('/auth/logout/'));
    expect(logout.body, contains('ref0')); // the refresh token is sent so the server can end it
    await _close(t);
  });
}
