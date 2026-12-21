import 'package:ferovia_flutter/screens/settings_screen.dart';
import 'package:ferovia_flutter/app.dart';
import 'package:flutter_test/flutter_test.dart';

import 'brand_test.dart' show adminPerms, engineerPerms;
import 'phase3_test.dart' show boot, byTag, close, scrollTo;
import 'test_helpers.dart';

Future<void> _openSettings(WidgetTester t, List<String> perms) async {
  await boot(t, FakeBackend(), perms: perms);
  await t.tap(byTag('nav_profile_tab'));
  await t.pumpAndSettle();
}

void main() {
  group('Settings: the My account section', () {
    testWidgets('shows who is signed in, their role badge and every account block', (t) async {
      await _openSettings(t, engineerPerms);
      for (final tag in ['profile_name_text', 'profile_email_text', 'profile_role_badge']) {
        expect(byTag(tag), findsOneWidget, reason: tag);
      }
      for (final tag in ['profile_stats_title', 'profile_certs_title', 'profile_signature_title', 'profile_activity_title',
        'profile_prefs_title']) {
        await scrollTo(t, tag);
        expect(byTag(tag), findsOneWidget, reason: tag);
      }
      await close(t);
    });

    testWidgets('there is no "What I may do" section or permission chips, for any role', (t) async {
      for (final perms in [['batch.view'], engineerPerms, ['batch.view', 'user.manage', 'role.manage']]) {
        await _openSettings(t, perms);
        await scrollTo(t, 'profile_prefs_title');
        expect(byTag('profile_permissions_title'), findsNothing);
        expect(find.text('What I may do'), findsNothing);
        expect(find.textContaining('user.manage'), findsNothing);
        expect(find.textContaining('batch · view'), findsNothing);
        await close(t);
      }
    });

    testWidgets('sign out sits in My account and returns to the login screen', (t) async {
      await _openSettings(t, engineerPerms);
      await scrollTo(t, 'profile_logout_btn');
      await t.tap(byTag('profile_logout_btn'));
      await t.pumpAndSettle();
      expect(byTag('login_email_input'), findsOneWidget);
      expect(byTag('profile_logout_btn'), findsNothing);
      await close(t);
    });

    testWidgets('the About section shows the version text', (t) async {
      await _openSettings(t, engineerPerms);
      await scrollTo(t, 'profile_version_text');
      expect(find.textContaining('Ferovia '), findsWidgets);
      await close(t);
    });
  });

  group('Settings: users and roles pages', () {
    testWidgets('the Users and employees button opens the settings page on its first tab', (t) async {
      await _openSettings(t, adminPerms);
      await scrollTo(t, 'profile_settings_btn');
      await t.tap(byTag('profile_settings_btn'));
      await t.pumpAndSettle();
      expect(find.byType(SettingsScreen), findsOneWidget);
      expect(byTag('settings_employees_tab'), findsOneWidget);
      expect(byTag('settings_roles_tab'), findsOneWidget);
      expect(t.widget<SettingsScreen>(find.byType(SettingsScreen)).initialTab, 0);
      await close(t);
    });

    testWidgets('the Roles and permissions button opens the same page on the second tab', (t) async {
      await _openSettings(t, adminPerms);
      await scrollTo(t, 'settings_roles_btn');
      await t.tap(byTag('settings_roles_btn'));
      await t.pumpAndSettle();
      expect(t.widget<SettingsScreen>(find.byType(SettingsScreen)).initialTab, 1);
      await close(t);
    });
  });

  group('splash', () {
    testWidgets('the splash shows the name and the tagline before the login screen', (t) async {
      await t.pumpWidget(FeroviaApp(api: FakeBackend().api(null)));
      await t.pump();
      expect(byTag('splash_title_text'), findsOneWidget);
      expect(byTag('splash_tagline_text'), findsOneWidget);
      await t.pumpAndSettle();
      expect(byTag('splash_title_text'), findsNothing);
      await close(t);
    });
  });
}
