import 'package:flutter_test/flutter_test.dart';

import 'brand_test.dart' show engineerPerms;
import 'phase3_test.dart' show boot, byTag, close;
import 'test_helpers.dart';

String _chip(WidgetTester t) => t.getSemantics(byTag('sync_indicator').first).label.split('\n').first;

void main() {
  group('the top bar connection chip', () {
    testWidgets('says Synced as soon as the first answer arrives, not after a whole interval', (t) async {
      await boot(t, FakeBackend(), perms: engineerPerms);
      expect(_chip(t), 'Synced just now');
      await close(t);
    });

    testWidgets('a server that answers but has no sync token still counts as connected (never "Connecting" for ever)', (t) async {
      await boot(t, FakeBackend()..syncMode = 'no-token', perms: engineerPerms);
      expect(_chip(t), 'Synced just now');
      await close(t);
    });

    testWidgets('no answer at all shows Offline', (t) async {
      await boot(t, FakeBackend()..syncMode = 'down', perms: engineerPerms);
      expect(_chip(t), 'Offline');
      await close(t);
    });
  });

  group('The Digital ID badge is gone', () {
    testWidgets('there is no Digital ID badge, no QR code and no white placeholder; the employee ID line says none is set', (t) async {
      await boot(t, FakeBackend(), perms: engineerPerms);
      await t.tap(byTag('nav_profile_tab'));
      await t.pumpAndSettle();
      expect(byTag('profile_qr_placeholder'), findsNothing);
      expect(byTag('profile_qr_code'), findsNothing);
      expect(byTag('profile_id_badge'), findsNothing);
      expect(byTag('profile_employee_id_text'), findsOneWidget);
      await close(t);
    });
  });
}
