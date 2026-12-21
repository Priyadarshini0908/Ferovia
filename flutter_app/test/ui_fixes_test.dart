import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:ferovia_flutter/models/batch.dart';
import 'package:ferovia_flutter/models/phase3.dart';
import 'package:ferovia_flutter/state/samples_logic.dart';

import 'phase2_test.dart' show boot, byTag, close, openTab;
import 'test_helpers.dart';

const lab = [
  'batch.view',
  'sample.manage',
  'sample.delete',
  'qc.verify',
  'report.generate',
  'reading.add',
  'batch.create',
  'batch.edit_setpoints',
  'simulator.run',
  'ai.recommend',
  'alert.acknowledge',
  'user.manage',
];

/// Phone-sized windows, portrait and landscape (logical px at ratio 1).
const sizes = <String, Size>{
  'small portrait 320x568': Size(320, 568),
  'phone portrait 360x740': Size(360, 740),
  'phone landscape 740x360': Size(740, 360),
  'small landscape 568x320': Size(568, 320),
};

Future<void> resize(WidgetTester t, Size s) async {
  t.view.physicalSize = s;
  t.view.devicePixelRatio = 1;
  addTearDown(t.view.resetPhysicalSize);
  addTearDown(t.view.resetDevicePixelRatio);
}

final _errors = <FlutterErrorDetails>[];

/// Collects layout errors with the offending widget (instead of the test framework swallowing them).
void Function(FlutterErrorDetails)? _orig;
void captureErrors() {
  _errors.clear();
  _orig = FlutterError.onError;
  FlutterError.onError = _errors.add;
}

void restoreErrors() => FlutterError.onError = _orig ?? FlutterError.onError;

/// Fails with the widget that overflowed (which Row/Column, in which file).
void noOverflow(WidgetTester t, String where) {
  t.takeException();
  if (_errors.isEmpty) return;
  restoreErrors();
  final text = _errors.first.toString();
  final at = RegExp(r'relevant error-causing widget was:[\s\S]{0,400}')
          .firstMatch(text)
          ?.group(0) ??
      text;
  fail(
      'Layout error at $where (${_errors.length} errors): ${text.split('\n').take(3).join(' ')}\n$at');
}

/// Scrolls the page (the biggest vertical scrollable on screen: not the filter chips, not a text field) until [tag] is built, then centres it.
Future<void> scrollTo(WidgetTester t, String tag) async {
  final all =
      find.byWidgetPredicate((w) => w is Scrollable && w.axis == Axis.vertical);
  var best = all.first;
  var area = 0.0;
  for (var i = 0; i < all.evaluate().length; i++) {
    final sz = t.getSize(all.at(i));
    if (sz.width * sz.height > area) {
      area = sz.width * sz.height;
      best = all.at(i);
    }
  }
  for (final d in [300.0, -300.0]) {
    if (byTag(tag).evaluate().isNotEmpty) break;
    try {
      await t.scrollUntilVisible(byTag(tag), d,
          scrollable: best, maxScrolls: 100);
    } catch (_) {}
  }
  await Scrollable.ensureVisible(t.element(byTag(tag)), alignment: 0.5);
  await t.pumpAndSettle();
}

Future<void> openFirstBatch(WidgetTester t, {String tab = ''}) async {
  await openTab(t, 'nav_batches_tab');
  await scrollTo(t, 'batches_item_0_card');
  await t.tap(byTag('batches_item_0_card'));
  await t.pumpAndSettle();
  if (tab.isNotEmpty) await openTab(t, 'batch_tab_$tab');
}

/// The test framework draws text in a wide placeholder font. Load the app's real font (Poppins) so widths are what a phone shows.
Future<void> loadAppFont() async {
  final loader = FontLoader('Poppins');
  for (final f in ['regular', 'medium', 'semibold', 'bold']) {
    loader.addFont(rootBundle.load('assets/fonts/poppins_$f.ttf'));
  }
  await loader.load();
}

void main() {
  setUpAll(loadAppFont);
  group('yield note (check data instead of a bare dash)', () {
    const kNone = BatchKpis();
    test('substrate that does not fall: explains which sample to check', () {
      final note = yieldDataNote(const [
        Sample(id: 1, timeH: 0, substrateGL: 20, productGL: 0),
        Sample(id: 2, timeH: 24, substrateGL: 32, productGL: 5),
      ], kNone)!;
      expect(note, contains('Check data'));
      expect(note, contains('20.0 g/L at t = 0.0 h'));
      expect(note, contains('32.0 g/L at t = 24.0 h'));
      expect(note, contains('check the t = 24.0 h sample'));
    });
    test('fewer than two complete samples: asks for more data', () {
      expect(
          yieldDataNote(
              const [Sample(id: 1, timeH: 0, substrateGL: 20, productGL: 0)],
              kNone),
          contains('at least two samples'));
    });
    test('healthy data or yields present: no note', () {
      expect(
          yieldDataNote(const [
            Sample(timeH: 0, substrateGL: 30, productGL: 0),
            Sample(timeH: 24, substrateGL: 5, productGL: 9)
          ], kNone),
          isNull);
      expect(
          yieldDataNote(const [], const BatchKpis(ypS: 0.4, yxS: 0.1)), isNull);
    });
  });

  group('batch detail', () {
    testWidgets(
        'Edit on a sample scrolls the form into view, fills it and says which sample is edited',
        (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: lab);
      await openFirstBatch(t, tab: 'process');
      await scrollTo(t, 'batch_detail_sample_1_edit_btn');
      await t.tap(byTag('batch_detail_sample_1_edit_btn'));
      await t.pumpAndSettle();
      expect(byTag('batch_detail_sample_editing_text'), findsOneWidget);
      expect(find.text('Editing the sample at t = 6.0 h'), findsOneWidget);
      // the form really is on screen now (before the fix it stayed below the fold)
      final top = t.getTopLeft(byTag('batch_detail_sample_form_title_text')).dy;
      expect(top, greaterThanOrEqualTo(0));
      expect(top, lessThan(t.view.physicalSize.height));
      expect(find.widgetWithText(TextField, '3.2'), findsOneWidget);
      expect(byTag('batch_detail_sample_cancel_btn'), findsOneWidget);
      await close(t);
    });

    testWidgets(
        'substrate that rises: Yp/s, Yx/s and % of theoretical say "check data", with the reason',
        (t) async {
      final be = FakeBackend()
        ..samples = [
          {
            'id': 21,
            'time_h': 0,
            'biomass_g_l': 1.0,
            'biomass_value': 1.0,
            'substrate_g_l': 20,
            'product_g_l': 0,
            'qc_verified': false
          },
          {
            'id': 22,
            'time_h': 24,
            'biomass_g_l': 3.2,
            'biomass_value': 3.2,
            'substrate_g_l': 32.0,
            'product_g_l': 4,
            'qc_verified': false
          },
        ]
        ..kpisBody = {
          'kpis': {
            'titre': 4.0,
            'yp_s': null,
            'yx_s': null,
            'productivity': 0.167,
            'pct_of_theoretical': null,
            'check_data': false,
            'frozen': false
          },
          'spec': {'pct_in_spec_overall': 96.4},
        };
      await boot(t, be, perms: lab);
      await openFirstBatch(t);
      await scrollTo(t, 'batch_detail_kpi_panel');
      expect(byTag('batch_detail_yield_note'), findsOneWidget);
      expect(find.textContaining('32.0 g/L at t = 24.0 h'), findsOneWidget);
      expect(find.text('check data'), findsNWidgets(3));
      await close(t);
    });
  });

  group('no overflow, any screen, portrait and landscape', () {
    for (final e in sizes.entries) {
      testWidgets('tiles and every tab fit on ${e.key}', (t) async {
        captureErrors();
        try {
          await resize(t, e.value);
          final be = FakeBackend();
          await boot(t, be, perms: [...lab, 'simulator.run', 'ai.recommend']);
          // Home, Batches, Alerts, Settings
          for (final tab in ['nav_dashboard_tab', 'nav_batches_tab', 'nav_alerts_tab', 'nav_profile_tab']) {
            await openTab(t, tab);
            noOverflow(t, '$tab on ${e.key}');
          }
          // Settings (from Profile) and back
          await openTab(t, 'nav_profile_tab');
          await scrollTo(t, 'profile_settings_btn');
          await t.tap(byTag('profile_settings_btn'));
          await t.pumpAndSettle();
          noOverflow(t, 'settings on ${e.key}');
          await t.pageBack();
          await t.pumpAndSettle();
          // Batch detail: tiles (Temperature, pH, Dissolved O2, Biomass...), KPI panel, charts, samples, form
          await openFirstBatch(t);
          noOverflow(t, 'batch detail tiles on ${e.key}');
          // every tab of the batch page, with something real on it
          for (final tab in {
            'process': [
              'process_upstream_header', 'batch_upstream_checklist', 'batch_upstream_media_card',
              'process_readings_header', 'batch_detail_temp_chart',
              'process_samples_header', 'batch_detail_sample_0_row', 'batch_detail_sample_form',
            ],
            'analysis': ['analysis_context_card', 'afie_form', 'twin_run_btn'],
            'downstream': [
              'batch_downstream_cascade', 'batch_downstream_harvest_card', 'batch_downstream_release_card',
              'batch_report_card', 'batch_trace_product_node',
            ],
            'overview': ['batch_detail_stepper', 'batch_detail_kpi_panel'],
          }.entries) {
            await openTab(t, 'batch_tab_${tab.key}');
            noOverflow(t, 'tab ${tab.key} on ${e.key}');
            for (final tag in tab.value) {
              await scrollTo(t, tag);
              noOverflow(t, '$tag on ${e.key}');
            }
          }
          // the value that used to wrap ("23.0 g/L") must stay on one line
          await scrollTo(t, 'batch_detail_metrics_text');
          final value = find.descendant(
              of: byTag('batch_detail_metrics_text'),
              matching: find.byType(FittedBox));
          expect(value, findsOneWidget);
          expect(t.getSize(value).height, lessThan(30),
              reason: 'value on one line on ${e.key}');
          // New batch form
          await t.pageBack();
          await t.pumpAndSettle();
          await scrollTo(t, 'batches_new_btn');
          await t.tap(byTag('batches_new_btn'));
          await t.pumpAndSettle();
          noOverflow(t, 'batch form on ${e.key}');
        } finally {
          restoreErrors();
        }
        await close(t);
      });
    }
  });
}
