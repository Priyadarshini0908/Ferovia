import 'dart:convert';

import 'package:ferovia_flutter/state/prefs_controller.dart';
import 'package:ferovia_flutter/screens/profile_screen.dart' show initialsOf;
import 'package:ferovia_flutter/models/user.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'phase3_test.dart' show boot, byTag, close, scrollTo, openFirstBatch, lab;
import 'test_helpers.dart';

Map<String, dynamic> _me({List<String> perms = const ['batch.view', 'qc.verify'], String role = 'employee', String designation = 'QC Analyst'}) => {
      ...userJson(role: role, designation: designation, permissions: perms),
      'employee_id': 'EMP-0042',
      'department': 'Quality',
    };

Future<void> openProfile(WidgetTester t, FakeBackend be, {List<String> perms = const ['batch.view', 'qc.verify'], String role = 'employee', String designation = 'QC Analyst'}) async {
  be.user = _me(perms: perms, role: role, designation: designation);
  await boot(t, be);
  await t.tap(byTag('nav_profile_tab'));
  await t.pumpAndSettle();
}

String label(WidgetTester t, String tag) => t.getSemantics(byTag(tag)).label;

void main() {
  group('pure rules', () {
    test('avatar initials', () {
      expect(initialsOf(const User(fullName: 'Asha Rao')), 'AR');
      expect(initialsOf(const User(fullName: 'Madonna')), 'MA');
      expect(initialsOf(const User(fullName: '', email: 'jo.kim@x.com')), 'JK');
      expect(initialsOf(null), '?');
    });

    test('notification preferences persist', () async {
      SharedPreferences.setMockInitialValues({});
      final sp = await SharedPreferences.getInstance();
      final a = PrefsController(sp);
      expect(a.alertPopups, true);
      a.setAlertPopups(false);
      a.setCertReminders(false);
      final b = PrefsController(sp);
      expect(b.alertPopups, false);
      expect(b.certReminders, false);
    });
  });

  group('profile', () {
    testWidgets('header: initials avatar, name, role badge, department, employee ID (no Digital ID badge)', (t) async {
      final be = FakeBackend();
      await openProfile(t, be);
      expect(find.text('TW'), findsOneWidget);
      expect(find.text('Tomas Weber'), findsWidgets);
      expect(find.text('QC Analyst'), findsWidgets);
      expect(find.text('Quality'), findsOneWidget);
      expect(find.text('Employee ID EMP-0042'), findsOneWidget);   // the employee ID stays in the account header
      expect(byTag('profile_qr_code'), findsNothing);              // the Digital ID badge and its QR code are gone
      expect(byTag('profile_id_badge'), findsNothing);
      expect(find.textContaining('DIGITAL ID'), findsNothing);
      await close(t);
    });

    testWidgets('no employee ID: friendly text, no badge', (t) async {
      final be = FakeBackend();
      be.user = {..._me(), 'employee_id': ''};
      await boot(t, be);
      await t.tap(byTag('nav_profile_tab'));
      await t.pumpAndSettle();
      expect(find.text('No employee ID yet'), findsOneWidget);
      expect(byTag('profile_qr_code'), findsNothing);
      await close(t);
    });

    testWidgets('stat cards show the counts from the server (an account that may produce all of them)', (t) async {
      final be = FakeBackend();
      await openProfile(t, be, perms: ['batch.view', 'batch.create', 'sample.manage', 'qc.verify', 'alert.acknowledge', 'report.generate']);
      await scrollTo(t, 'profile_stat_reports');
      expect(label(t, 'profile_stat_batches'), contains('Batches: 3'));
      expect(label(t, 'profile_stat_samples'), contains('Samples: 5'));
      expect(label(t, 'profile_stat_alerts'), contains('Alerts handled: 4'));
      expect(label(t, 'profile_stat_reports'), contains('Reports: 6'));
      await close(t);
    });

    // One account per role: the counter is a number only where the role can produce it, otherwise a dash.
    final byRole = {
      'Engineer': ['batch.create', 'report.generate'],
      'Operator': ['alert.acknowledge', 'reading.add'],
      'QC Analyst': ['sample.manage', 'qc.verify', 'report.generate'],
      'Admin': ['batch.create', 'sample.manage', 'alert.acknowledge', 'report.generate'],
    };
    for (final e in byRole.entries) {
      testWidgets('stat cards for ${e.key}: a number where the role can produce it, a dash where it cannot', (t) async {
        final be = FakeBackend();
        await openProfile(t, be, perms: ['batch.view', ...e.value]);
        await scrollTo(t, 'profile_stat_reports');
        const need = {'batches': 'batch.create', 'samples': 'sample.manage', 'verified': 'qc.verify', 'alerts': 'alert.acknowledge', 'reports': 'report.generate'};
        for (final k in need.entries) {
          final shown = e.value.contains(k.value);
          final lab = label(t, 'profile_stat_${k.key}');
          expect(lab.contains(': –'), !shown, reason: '${e.key} ${k.key}: $lab');
        }
        await close(t);
      });
    }

    testWidgets('certifications: valid one is green, expired one is red with a warning banner', (t) async {
      final be = FakeBackend();
      await openProfile(t, be);
      await scrollTo(t, 'profile_cert_1');
      expect(label(t, 'profile_cert_0'), contains('Valid until 2099-01-01'));
      expect(label(t, 'profile_cert_1'), contains('EXPIRED 2020-01-01'));
      expect(byTag('profile_certs_warning'), findsOneWidget);
      await close(t);
    });

    testWidgets('certificate reminders can be switched off (the red chip stays)', (t) async {
      final be = FakeBackend();
      await openProfile(t, be);
      await scrollTo(t, 'profile_pref_cert_reminders');
      await t.tap(find.descendant(of: byTag('profile_pref_cert_reminders'), matching: find.byType(Switch)));
      await t.pumpAndSettle();
      await scrollTo(t, 'profile_cert_1');
      expect(byTag('profile_certs_warning'), findsNothing);
      expect(label(t, 'profile_cert_1'), contains('EXPIRED'));
      await close(t);
    });

    testWidgets('no certificates: friendly empty state', (t) async {
      final be = FakeBackend()..certs = [];
      await openProfile(t, be);
      await scrollTo(t, 'profile_certs_empty');
      expect(find.text('No training recorded yet.'), findsOneWidget);
      await close(t);
    });

    testWidgets('recent activity lists the actions, and an empty log says so', (t) async {
      final be = FakeBackend();
      await openProfile(t, be);
      await scrollTo(t, 'profile_activity_0');
      expect(find.text('Generated the report of B-100'), findsOneWidget);
      await close(t);

      final be2 = FakeBackend()..activityRows = [];
      await openProfile(t, be2);
      await scrollTo(t, 'profile_activity_empty');
      expect(find.text('Nothing recorded yet.'), findsOneWidget);
      await close(t);
    });

    testWidgets('permissions: the account page shows no permission chips (the "What I may do" section is gone)', (t) async {
      final be = FakeBackend();
      await openProfile(t, be);
      await scrollTo(t, 'profile_dark_mode_switch');
      expect(byTag('profile_perm_qc_verify'), findsNothing);
      expect(byTag('profile_perm_batch_delete'), findsNothing);
      expect(find.byIcon(Icons.lock_outline), findsNothing);
      await close(t);
    });

    testWidgets('dark/light switch changes the theme; app version is shown', (t) async {
      final be = FakeBackend();
      await openProfile(t, be);
      await scrollTo(t, 'profile_dark_mode_switch');
      Brightness b() => Theme.of(t.element(byTag('profile_dark_mode_switch'))).brightness;
      final before = b();
      await t.tap(find.descendant(of: byTag('profile_dark_mode_switch'), matching: find.byType(Switch)));
      await t.pumpAndSettle();
      expect(b(), isNot(before));
      await scrollTo(t, 'profile_version_text');
      expect(find.textContaining('Ferovia 1.0.0'), findsOneWidget);
      await close(t);
    });

    testWidgets('the Settings button exists only with user.manage', (t) async {
      final be = FakeBackend();
      await openProfile(t, be);
      await scrollTo(t, 'profile_logout_btn');
      expect(byTag('profile_settings_btn'), findsNothing);
      await close(t);
      await openProfile(t, FakeBackend(), perms: ['batch.view', 'user.manage'], role: 'admin', designation: 'Admin');
      await scrollTo(t, 'profile_settings_btn');
      expect(byTag('profile_settings_btn'), findsOneWidget);
      await close(t);
    });
  });

  group('signature', () {
    Future<void> openPad(WidgetTester t, FakeBackend be) async {
      await openProfile(t, be);
      await scrollTo(t, 'profile_signature_edit_btn');
      await t.tap(byTag('profile_signature_edit_btn'));
      await t.pumpAndSettle();
    }

    testWidgets('Save stays disabled until something is drawn; drawing saves a real PNG and shows it', (t) async {
      final be = FakeBackend();
      await openPad(t, be);
      FilledButton save() => t.widget<FilledButton>(find.descendant(of: byTag('profile_signature_save_btn'), matching: find.byType(FilledButton)));
      expect(save().onPressed, isNull);
      await t.drag(byTag('signature_pad'), const Offset(120, 40));
      await t.pump();
      expect(save().onPressed, isNotNull);
      await t.runAsync(() async {
        await t.tap(byTag('profile_signature_save_btn'));
        await Future<void>.delayed(const Duration(milliseconds: 800));
      });
      await t.pumpAndSettle();
      expect(be.lastSignatureBody, isNotNull);
      final image = (jsonDecode(be.lastSignatureBody!) as Map<String, dynamic>)['image'] as String;
      expect(image, startsWith('data:image/png;base64,'));
      final bytes = base64Decode(image.split(',').last);
      expect(bytes.sublist(1, 4), 'PNG'.codeUnits);
      expect(byTag('profile_signature_image'), findsOneWidget);
      expect(find.text('Signature saved.'), findsOneWidget);
      await close(t);
    });

    testWidgets('Clear empties the pad', (t) async {
      final be = FakeBackend();
      await openPad(t, be);
      await t.drag(byTag('signature_pad'), const Offset(80, 30));
      await t.pump();
      await t.tap(byTag('profile_signature_clear_btn'));
      await t.pump();
      expect(t.widget<FilledButton>(find.descendant(of: byTag('profile_signature_save_btn'), matching: find.byType(FilledButton))).onPressed, isNull);
      await close(t);
    });

    testWidgets('a server refusal is shown and nothing is saved', (t) async {
      final be = FakeBackend()..signatureStatus = 400;
      await openPad(t, be);
      await t.drag(byTag('signature_pad'), const Offset(100, 20));
      await t.pump();
      await t.runAsync(() async {
        await t.tap(byTag('profile_signature_save_btn'));
        await Future<void>.delayed(const Duration(milliseconds: 800));
      });
      await t.pumpAndSettle();
      expect(byTag('profile_signature_error'), findsOneWidget);
      expect(be.signature, isNull);
      await close(t);
    });

    testWidgets('a saved signature is shown and can be removed', (t) async {
      final be = FakeBackend()..signature = {'image': 'data:image/png;base64,$tinyPng'};
      await openProfile(t, be);
      await scrollTo(t, 'profile_signature_image');
      expect(byTag('profile_signature_image'), findsOneWidget);
      await t.tap(byTag('profile_signature_remove_btn'));
      await t.pumpAndSettle();
      expect(be.signature, isNull);
      expect(byTag('profile_signature_empty'), findsOneWidget);
      await close(t);
    });

    testWidgets('a QC-verified sample shows the verifier signature in the batch detail', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: lab);
      await openFirstBatch(t, tab: 'process');
      await scrollTo(t, 'batch_detail_sample_1_signature_image');
      expect(byTag('batch_detail_sample_1_signature_image'), findsOneWidget);
      expect(byTag('batch_detail_sample_0_signature_image'), findsNothing);
      await close(t);
    });

    testWidgets('a blank or 1-pixel stored signature shows nothing (no white bar) but the sample still says who verified it', (t) async {
      final be = FakeBackend()..tinySignature = true;
      await boot(t, be, perms: lab);
      await openFirstBatch(t, tab: 'process');
      await scrollTo(t, 'batch_detail_sample_1_row');
      expect(find.textContaining('Verified by'), findsOneWidget);
      expect(byTag('batch_detail_sample_1_signature_image'), findsNothing);
      await close(t);
    });
  });

  group('settings (Admin)', () {
    const admin = ['batch.view', 'user.manage'];

    Future<void> openSettings(WidgetTester t, FakeBackend be) async {
      await openProfile(t, be, perms: admin, role: 'admin', designation: 'Admin');
      await scrollTo(t, 'profile_settings_btn');
      await t.tap(byTag('profile_settings_btn'));
      await t.pumpAndSettle();
    }

    testWidgets('lists the employees with their roles', (t) async {
      final be = FakeBackend();
      await openSettings(t, be);
      expect(find.text('Daniel Okafor'), findsOneWidget);
      expect(find.text('Process Operator'), findsWidgets);
      await close(t);
    });

    testWidgets('add employee: checks input, shows server errors, then shows the one-time temporary password', (t) async {
      final be = FakeBackend();
      await openSettings(t, be);
      await t.tap(byTag('settings_add_employee_btn'));
      await t.pumpAndSettle();
      await t.tap(byTag('settings_new_save_btn'));
      await t.pumpAndSettle();
      expect(find.text('Enter the full name.'), findsOneWidget);
      await t.enterText(byTag('settings_new_name_input'), 'New Person');
      await t.enterText(byTag('settings_new_email_input'), 'bad');
      await t.tap(byTag('settings_new_save_btn'));
      await t.pumpAndSettle();
      expect(find.text('Enter a valid email address.'), findsOneWidget);
      await t.enterText(byTag('settings_new_email_input'), 'operator@ferovia.local');
      await t.tap(byTag('settings_new_save_btn'));
      await t.pumpAndSettle();
      expect(byTag('settings_new_error'), findsOneWidget); // duplicate email from the server
      await t.enterText(byTag('settings_new_email_input'), 'new.colleague@ferovia.local');
      await t.tap(byTag('settings_new_save_btn'));
      await t.pumpAndSettle();
      expect(find.text('Tmp-Pass-123'), findsOneWidget);
      await t.tap(find.byKey(const Key('settings_temp_password_close')));
      await t.pumpAndSettle();
      expect(find.text('Tmp-Pass-123'), findsNothing); // shown once, then gone
      expect(find.text('New Person'), findsOneWidget);
      final post = be.where((r) => r.method == 'POST' && r.url.path.endsWith('/auth/users/')).last;
      expect(jsonDecode(post.body)['email'], 'new.colleague@ferovia.local');
      await close(t);
    });

    testWidgets('manage employee: reset password, deactivate, employee ID', (t) async {
      final be = FakeBackend();
      await openSettings(t, be);
      await t.tap(byTag('settings_employee_1'));
      await t.pumpAndSettle();
      await t.tap(byTag('settings_manage_reset_btn'));
      await t.pumpAndSettle();
      expect(find.text('Reset-Pass-456'), findsOneWidget);
      await t.tap(find.byKey(const Key('settings_temp_password_close')));
      await t.pumpAndSettle();
      await t.enterText(byTag('settings_manage_employee_id_input'), 'E-99');
      await t.tap(byTag('settings_manage_employee_id_save_btn'));
      await t.pumpAndSettle();
      expect(be.accounts[1]['employee_id'], 'E-99');
      await t.tap(find.descendant(of: byTag('settings_manage_active_switch'), matching: find.byType(Switch)));
      await t.pumpAndSettle();
      expect(be.accounts[1]['is_active'], false);
      await close(t);
    });

    testWidgets('an Admin cannot deactivate or reset their own account here', (t) async {
      final be = FakeBackend();
      await openSettings(t, be);
      await t.tap(byTag('settings_employee_0'));
      await t.pumpAndSettle();
      expect(byTag('settings_manage_reset_btn'), findsNothing);
      expect(byTag('settings_manage_active_switch'), findsNothing);
      await close(t);
    });

    testWidgets('add a certificate for an employee: needs a name and a valid date; then it is saved', (t) async {
      final be = FakeBackend();
      await openSettings(t, be);
      await t.tap(byTag('settings_employee_1'));
      await t.pumpAndSettle();
      await scrollTo(t, 'settings_cert_add_btn');
      await t.tap(byTag('settings_cert_add_btn'));
      await t.pumpAndSettle();
      expect(find.text('Enter the name of the training or certification.'), findsOneWidget);
      await t.enterText(byTag('settings_cert_name_input'), 'GMP basics');
      await t.enterText(byTag('settings_cert_until_input'), '31/12/2027');
      await Scrollable.ensureVisible(t.element(byTag('settings_cert_add_btn')), alignment: 0.5);
      await t.pumpAndSettle();
      await t.tap(byTag('settings_cert_add_btn'));
      await t.pumpAndSettle();
      expect(find.text('Dates must look like 2026-12-31.'), findsOneWidget);
      await t.enterText(byTag('settings_cert_until_input'), '2027-12-31');
      await Scrollable.ensureVisible(t.element(byTag('settings_cert_add_btn')), alignment: 0.5);
      await t.pumpAndSettle();
      await t.tap(byTag('settings_cert_add_btn'));
      await t.pumpAndSettle();
      final post = be.where((r) => r.method == 'POST' && r.url.path.endsWith('/auth/certifications/')).last;
      final body = jsonDecode(post.body) as Map<String, dynamic>;
      expect(body['user'], 8);
      expect(body['name'], 'GMP basics');
      expect(body['valid_until'], '2027-12-31');
      await close(t);
    });

    testWidgets('roles: add a role and save its permissions', (t) async {
      final be = FakeBackend();
      await openSettings(t, be);
      await t.tap(byTag('settings_roles_tab'));
      await t.pumpAndSettle();
      expect(find.text('QC Analyst'), findsOneWidget);
      await t.tap(byTag('settings_role_0'));
      await t.pumpAndSettle();
      await t.tap(find.descendant(of: byTag('settings_perm_batch_operate'), matching: find.byType(Checkbox)));
      await t.pump();
      await t.tap(byTag('settings_perm_save_btn'));
      await t.pumpAndSettle();
      expect(be.designationRows[0]['permissions'], containsAll(['batch.view', 'qc.verify', 'batch.operate']));
      await t.tap(byTag('settings_add_role_btn'));
      await t.pumpAndSettle();
      await t.tap(find.byKey(const Key('settings_new_role_save_btn')));
      await t.pumpAndSettle();
      expect(find.text('Enter a name for the role.'), findsOneWidget);
      await t.enterText(byTag('settings_new_role_input'), 'Shift Lead');
      await t.tap(find.byKey(const Key('settings_new_role_save_btn')));
      await t.pumpAndSettle();
      expect(find.text('Shift Lead'), findsOneWidget);
      await close(t);
    });
  });
}
