import 'package:ferovia_flutter/api/csv_picker.dart';
import 'package:ferovia_flutter/api/token_store.dart';
import 'package:ferovia_flutter/app.dart';
import 'package:ferovia_flutter/models/user.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'test_helpers.dart';

Finder byTag(String tag) => find.byKey(Key(tag));

class FakePicker implements CsvPicker {
  final PickedFile? file;
  FakePicker(this.file);
  @override
  Future<PickedFile?> pick() async => file;
}

Future<void> boot(WidgetTester t, FakeBackend be, {List<String>? perms, CsvPicker? picker}) async {
  if (perms != null) be.user = userJson(permissions: perms);
  final store = MemoryTokenStore();
  await store.save('a', 'r', User.fromJson(be.user));
  await t.pumpWidget(FeroviaApp(api: be.api(store), csvPicker: picker ?? FakePicker(null)));
  await t.pumpAndSettle();
}

Future<void> close(WidgetTester t) async {
  await t.pumpWidget(const SizedBox());
  await t.pump();
}

Future<void> openTab(WidgetTester t, String tag) async {
  // the batch page's tab bar scrolls sideways on a narrow phone: bring the tab into view first
  if (tag.startsWith('batch_tab_')) await Scrollable.ensureVisible(t.element(byTag(tag)));
  await t.tap(byTag(tag));
  await t.pumpAndSettle();
}

/// Scrolls until the widget is built, then centres it so a tap lands on it.
Future<void> scrollTo(WidgetTester t, String tag) async {
  // the page on top is the last ListView in the tree (tabs underneath are kept alive)
  final list = find.descendant(of: find.byType(ListView).last, matching: find.byType(Scrollable)).first;
  await t.scrollUntilVisible(byTag(tag), 300, scrollable: list);
  await Scrollable.ensureVisible(t.element(byTag(tag)), alignment: 0.5);
  await t.pumpAndSettle();
}

const operator = ['batch.view', 'reading.add', 'batch.operate', 'alert.acknowledge'];
const viewer = ['batch.view'];

void main() {
  group('batches list', () {
    testWidgets('lists batches with status chips and a count', (t) async {
      final be = FakeBackend();
      await boot(t, be);
      await openTab(t, 'nav_batches_tab');
      expect(byTag('batches_title_text'), findsOneWidget);
      expect(byTag('batches_item_0_card'), findsOneWidget);
      expect(byTag('batches_item_0_status_chip'), findsOneWidget);
      expect(find.text('B-100'), findsOneWidget);
      expect(find.text('ACTIVE'), findsOneWidget);
      expect(find.text('3 batches'), findsOneWidget);
      await close(t);
    });

    testWidgets('search waits for a pause, then asks the server; no match shows a friendly empty state', (t) async {
      final be = FakeBackend();
      await boot(t, be);
      await openTab(t, 'nav_batches_tab');
      await t.enterText(byTag('batches_search_input'), 'coli');
      await t.pump(const Duration(milliseconds: 100));
      expect(be.where((r) => r.url.queryParameters['search'] == 'coli'), isEmpty); // still typing
      await t.pump(const Duration(milliseconds: 500));
      await t.pumpAndSettle();
      expect(be.where((r) => r.url.queryParameters['search'] == 'coli'), isNotEmpty);
      expect(find.text('B-100'), findsNothing);
      expect(find.text('B-200'), findsOneWidget);

      await t.enterText(byTag('batches_search_input'), 'zzzz');
      await t.pump(const Duration(milliseconds: 600));
      await t.pumpAndSettle();
      expect(byTag('batches_empty'), findsOneWidget);
      expect(find.text('No batches match: search "zzzz".'), findsOneWidget);   // says which filter is on
      expect(byTag('batches_empty_clear_btn'), findsOneWidget);
      await t.tap(byTag('batches_empty_clear_btn'));                          // and offers a way out
      await t.pumpAndSettle();
      expect(find.text('B-100'), findsOneWidget);
      await close(t);
    });

    testWidgets('the organism filter is a dropdown of the organisms that exist; with a status on top, "nothing" names both filters', (t) async {
      final be = FakeBackend();
      await boot(t, be);
      await openTab(t, 'nav_batches_tab');
      expect(find.byKey(const Key('batches_organism_dropdown')), findsOneWidget);
      await t.tap(find.byKey(const Key('batches_organism_dropdown')));
      await t.pumpAndSettle();
      expect(find.text('All organisms'), findsWidgets);
      await t.tap(find.text('Escherichia coli').last);
      await t.pumpAndSettle();
      expect(be.where((r) => r.url.queryParameters['organism'] == 'Escherichia coli'), isNotEmpty);
      expect(find.text('B-100'), findsNothing);
      expect(find.text('B-200'), findsOneWidget);
      await t.tap(byTag('batches_filter_prepared'));
      await t.pumpAndSettle();
      expect(find.text('No batches match: status Prepared, organism Escherichia coli.'), findsOneWidget);
      await t.tap(byTag('batches_empty_clear_btn'));
      await t.pumpAndSettle();
      expect(find.text('B-100'), findsOneWidget);
      await close(t);
    });

    testWidgets('a status filter chip narrows the list and tapping it again clears it', (t) async {
      final be = FakeBackend();
      await boot(t, be);
      await openTab(t, 'nav_batches_tab');
      await t.tap(byTag('batches_filter_completed'));
      await t.pumpAndSettle();
      expect(find.text('B-300'), findsOneWidget);
      expect(find.text('B-100'), findsNothing);
      await t.tap(byTag('batches_filter_completed'));
      await t.pumpAndSettle();
      expect(find.text('B-100'), findsOneWidget);
      await close(t);
    });
  });

  group('batch detail', () {
    testWidgets('shows the batch, KPI panel with a data warning, and the reading charts', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: viewer);
      await openTab(t, 'nav_batches_tab');
      await t.tap(byTag('batches_item_0_card'));
      await t.pumpAndSettle();
      expect(byTag('batch_detail_name_text'), findsOneWidget);
      expect(find.text('Yeast run'), findsOneWidget);
      expect(byTag('batch_detail_temp_text'), findsOneWidget);
      expect(byTag('batch_detail_stepper'), findsOneWidget); // the lifecycle stepper is on the Overview tab
      await scrollTo(t, 'batch_detail_kpi_panel');
      expect(find.text('41.50'), findsOneWidget);
      expect(byTag('batch_detail_check_data_banner'), findsOneWidget);
      await openTab(t, 'batch_tab_process');
      for (final tag in ['batch_detail_temp_chart', 'batch_detail_ph_chart', 'batch_detail_do_chart']) {
        await scrollTo(t, tag);
        expect(byTag(tag), findsOneWidget, reason: tag);
      }
      // a view-only account gets no reading form and no action buttons
      expect(byTag('batch_detail_reading_form'), findsNothing);
      expect(byTag('batch_detail_start_btn'), findsNothing);
      await close(t);
    });

    testWidgets('no readings: friendly empty state instead of empty charts', (t) async {
      final be = FakeBackend()..noReadings = true;
      await boot(t, be, perms: viewer);
      await openTab(t, 'nav_batches_tab');
      await t.tap(byTag('batches_item_0_card'));
      await t.pumpAndSettle();
      await openTab(t, 'batch_tab_process');
      await scrollTo(t, 'batch_detail_readings_empty');
      expect(find.text('No readings yet.'), findsOneWidget);
      await close(t);
    });

    testWidgets('manual reading: out-of-range values are refused locally, a valid one is sent as numbers', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: operator);
      await openTab(t, 'nav_batches_tab');
      await t.tap(byTag('batches_item_0_card'));
      await t.pumpAndSettle();
      await openTab(t, 'batch_tab_process');
      await scrollTo(t, 'batch_detail_reading_add_btn');

      Future<void> fill(String time, String temp, String ph, String doPct) async {
        await t.enterText(byTag('batch_detail_reading_time_h_input'), time);
        await t.enterText(byTag('batch_detail_reading_temperature_c_input'), temp);
        await t.enterText(byTag('batch_detail_reading_ph_input'), ph);
        await t.enterText(byTag('batch_detail_reading_do_pct_input'), doPct);
      }

      await fill('3', '30', '15', '50'); // pH 15 is impossible
      await scrollTo(t, 'batch_detail_reading_add_btn'); // typing scrolled the form: bring the button back
      await t.tap(byTag('batch_detail_reading_add_btn'));
      await t.pumpAndSettle();
      expect(find.textContaining('pH must be between 0 and 14'), findsOneWidget);
      expect(be.posts('/readings/'), isEmpty);

      await fill('3', '30,5', '5.6', '48'); // comma decimal is accepted
      await scrollTo(t, 'batch_detail_reading_add_btn');
      await t.tap(byTag('batch_detail_reading_add_btn'));
      await t.pumpAndSettle();
      final sent = be.posts('/readings/');
      expect(sent, hasLength(1));
      expect(sent.single.body, contains('"temperature_c":30.5'));
      expect(sent.single.body, contains('"ph":5.6'));
      expect(find.text('Reading added.'), findsOneWidget);
      await close(t);
    });

    testWidgets('CSV import uploads the chosen file as multipart and reports the row count', (t) async {
      final be = FakeBackend();
      final picker = FakePicker(const PickedFile('r.csv', [116, 105, 109, 101, 95, 104, 10, 49]));
      await boot(t, be, perms: operator, picker: picker);
      await openTab(t, 'nav_batches_tab');
      await t.tap(byTag('batches_item_0_card'));
      await t.pumpAndSettle();
      await openTab(t, 'batch_tab_process');
      await scrollTo(t, 'batch_detail_reading_import_btn');
      await t.tap(byTag('batch_detail_reading_import_btn'));
      await t.pumpAndSettle();
      final up = be.posts('/readings/import-csv/');
      expect(up, hasLength(1));
      expect(up.single.headers['content-type'], startsWith('multipart/form-data'));
      expect(find.text('Imported 3 readings.'), findsOneWidget);
      await close(t);
    });

    testWidgets('cancelling the file chooser sends nothing', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: operator);
      await openTab(t, 'nav_batches_tab');
      await t.tap(byTag('batches_item_0_card'));
      await t.pumpAndSettle();
      await openTab(t, 'batch_tab_process');
      await scrollTo(t, 'batch_detail_reading_import_btn');
      await t.tap(byTag('batch_detail_reading_import_btn'));
      await t.pumpAndSettle();
      expect(be.posts('/readings/import-csv/'), isEmpty);
      await close(t);
    });

    testWidgets('status buttons follow permission and status; Abort asks first', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: operator);
      await openTab(t, 'nav_batches_tab');
      await t.tap(byTag('batches_item_0_card')); // active
      await t.pumpAndSettle();
      await scrollTo(t, 'batch_detail_pause_btn');
      expect(byTag('batch_detail_pause_btn'), findsOneWidget);
      expect(byTag('batch_detail_start_btn'), findsNothing);
      expect(byTag('batch_detail_complete_btn'), findsNothing); // needs batch.complete
      await t.tap(byTag('batch_detail_abort_btn'));
      await t.pumpAndSettle();
      expect(byTag('batch_detail_abort_dialog'), findsOneWidget);
      await t.tap(byTag('batch_detail_abort_cancel_btn'));
      await t.pumpAndSettle();
      expect(be.where((r) => r.method == 'PATCH'), isEmpty);

      await t.tap(byTag('batch_detail_pause_btn'));
      await t.pumpAndSettle();
      expect(be.where((r) => r.method == 'PATCH').single.body, contains('"status":"paused"'));
      await close(t);
    });
  });

  group('alerts', () {
    testWidgets('the Alerts tab shows a red unread badge and the alerts with severity chips', (t) async {
      final be = FakeBackend();
      await boot(t, be);
      expect(byTag('nav_alerts_badge_text'), findsOneWidget);
      await openTab(t, 'nav_alerts_tab');
      expect(find.text('Temperature too high'), findsOneWidget);
      expect(byTag('alerts_item_0_severity_chip'), findsOneWidget);
      expect(byTag('alerts_unread_chip'), findsOneWidget);
      expect(find.text('Acknowledged'), findsOneWidget); // the second one was already read
      await close(t);
    });

    testWidgets('Acknowledge is offered only with alert.acknowledge, and marks the alert read', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: operator);
      await openTab(t, 'nav_alerts_tab');
      expect(byTag('alerts_item_0_mark_read_btn'), findsOneWidget);
      expect(byTag('alerts_item_1_mark_read_btn'), findsNothing); // already acknowledged
      await t.tap(byTag('alerts_item_0_mark_read_btn'));
      await t.pumpAndSettle();
      expect(be.posts('/alerts/11/mark-read/'), hasLength(1));
      expect(byTag('alerts_item_0_mark_read_btn'), findsNothing);
      expect(byTag('nav_alerts_badge_text'), findsNothing); // nothing unread any more
      await close(t);

      final viewOnly = FakeBackend();
      await boot(t, viewOnly, perms: viewer);
      await openTab(t, 'nav_alerts_tab');
      expect(byTag('alerts_item_0_card'), findsOneWidget);
      expect(byTag('alerts_item_0_mark_read_btn'), findsNothing);
      await close(t);
    });

    testWidgets('severity filter asks the server; no alerts shows "All clear"', (t) async {
      final be = FakeBackend();
      await boot(t, be);
      await openTab(t, 'nav_alerts_tab');
      await t.tap(byTag('alerts_filter_warning'));
      await t.pumpAndSettle();
      expect(be.where((r) => r.url.queryParameters['severity'] == 'warning'), isNotEmpty);
      expect(find.text('pH drifting'), findsOneWidget);
      expect(find.text('Temperature too high'), findsNothing);
      await close(t);

      final quiet = FakeBackend()..noAlerts = true;
      await boot(t, quiet);
      await openTab(t, 'nav_alerts_tab');
      expect(byTag('alerts_empty'), findsOneWidget);
      expect(find.text('All clear. No alerts right now.'), findsOneWidget);
      expect(byTag('nav_alerts_badge_text'), findsNothing);
      await close(t);
    });
  });

  group('design', () {
    testWidgets('the theme toggle switches between dark and light', (t) async {
      final be = FakeBackend();
      await boot(t, be);
      Brightness current() => Theme.of(t.element(byTag('dashboard_title_text'))).brightness;
      expect(current(), Brightness.dark);
      await t.tap(byTag('theme_toggle_btn').first);
      await t.pumpAndSettle();
      expect(current(), Brightness.light);
      await t.tap(byTag('theme_toggle_btn').first);
      await t.pumpAndSettle();
      expect(current(), Brightness.dark);
      await close(t);
    });

    testWidgets('signing out removes the data of the previous user', (t) async {
      final be = FakeBackend();
      await boot(t, be);
      await openTab(t, 'nav_batches_tab');
      expect(find.text('B-100'), findsOneWidget);
      await openTab(t, 'nav_profile_tab');
      await scrollTo(t, 'profile_logout_btn');
      await t.tap(byTag('profile_logout_btn'));
      await t.pumpAndSettle();
      expect(byTag('login_submit_btn'), findsOneWidget);
      expect(find.text('B-100'), findsNothing);
      await close(t);
    });
  });
}
