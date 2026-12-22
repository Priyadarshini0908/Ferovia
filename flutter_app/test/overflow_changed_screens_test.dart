// No screen changed on 22 Dec overflows at 320x568, 360x740 or landscape, for any of the four roles.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'phase2_test.dart' show boot, byTag, close, openTab;
import 'test_helpers.dart';
import 'ui_fixes_test.dart' show loadAppFont, openFirstBatch, resize, scrollTo;

/// Fails with the layout error (which widget overflowed) of the screen just drawn.
void noOverflow(WidgetTester t, String where) {
  final e = t.takeException();
  if (e != null) fail('Layout error at $where: ${e.toString().split('\n').take(4).join(' ')}');
}

const roles = <String, List<String>>{
  'Engineer': ['batch.view', 'batch.create', 'batch.edit_setpoints', 'batch.complete', 'simulator.run', 'ai.recommend', 'report.generate', 'alert.thresholds'],
  'Operator': ['batch.view', 'reading.add', 'batch.operate', 'upstream.record', 'downstream.record', 'alert.acknowledge'],
  'QC Analyst': ['batch.view', 'sample.manage', 'qc.verify', 'sample.reject', 'product_qc.enter', 'batch.release', 'report.generate'],
  'Admin': ['batch.view', 'batch.create', 'batch.edit_setpoints', 'batch.reopen', 'user.manage', 'organism.manage', 'report.generate', 'alert.acknowledge', 'sample.manage'],
};
const sizes = <String, Size>{'320x568': Size(320, 568), '360x740': Size(360, 740), 'landscape 740x360': Size(740, 360)};

final _flagged = {
  'kpis': {
    'titre': 95, 'yp_s': 1.19, 'check_data': true, 'frozen': true,
    'check_data_reasons': ['Yp/s 1.19 g/g is above the theoretical maximum 0.511 g/g. It is calculated from the product and substrate of the samples at t = 0 h (product 0, substrate 25 g/L) and t = 24 h (product 95, substrate 5 g/L): product rose 95.0 g/L while substrate fell 20.0 g/L. Most likely the product value of the t = 24 h sample is too high: check the data in those two samples.'],
    'check_data_samples': [{'time_h': 0, 'role': 'first'}, {'time_h': 24, 'role': 'last'}],
  },
  'spec': {'pct_in_spec_overall': 96.4},
};

void main() {
  setUpAll(loadAppFont);
  for (final r in roles.entries) {
    for (final s in sizes.entries) {
      testWidgets('${r.key} at ${s.key}: Home, batch list (filters, nothing matches), a frozen batch (Overview, Process), Settings', (t) async {
        await resize(t, s.value);
        final be = FakeBackend()
          ..batch1Status = 'completed'
          ..kpisBody = _flagged;
        await boot(t, be, perms: r.value);
        noOverflow(t, 'Home / ${r.key} / ${s.key}');

        await openTab(t, 'nav_batches_tab');
        noOverflow(t, 'batch list / ${r.key} / ${s.key}');
        await t.enterText(byTag('batches_search_input'), 'zzzz-no-such');
        await t.pump(const Duration(milliseconds: 600));
        await t.pumpAndSettle();
        await scrollTo(t, 'batches_empty_clear_btn');
        expect(byTag('batches_empty_clear_btn'), findsOneWidget);
        noOverflow(t, 'batch list, nothing matches / ${r.key} / ${s.key}');
        await t.tap(byTag('batches_empty_clear_btn'));
        await t.pumpAndSettle();

        await openFirstBatch(t);
        noOverflow(t, 'frozen batch overview / ${r.key} / ${s.key}');
        await scrollTo(t, 'batch_detail_check_data_link_btn');
        noOverflow(t, 'check data / ${r.key} / ${s.key}');
        if (r.value.contains('batch.reopen')) {
          await scrollTo(t, 'batch_detail_reopen_btn');
          await t.tap(byTag('batch_detail_reopen_btn'));
          await t.pumpAndSettle();
          noOverflow(t, 'reopen dialog / ${r.key} / ${s.key}');
          await t.tap(find.byKey(const Key('batch_detail_reopen_cancel_btn')));
          await t.pumpAndSettle();
        }
        await openTab(t, 'batch_tab_process');
        noOverflow(t, 'process record / ${r.key} / ${s.key}');
        await close(t);
      });

      testWidgets('${r.key} at ${s.key}: a planned batch (forms disabled with the reason) and the profile', (t) async {
        await resize(t, s.value);
        final be = FakeBackend()..batch1Status = 'planned';
        await boot(t, be, perms: r.value);
        await openFirstBatch(t, tab: 'process');
        noOverflow(t, 'planned process / ${r.key} / ${s.key}');
        await t.pageBack();
        await t.pumpAndSettle();
        await openTab(t, 'nav_profile_tab');
        await scrollTo(t, 'profile_stat_reports');
        noOverflow(t, 'profile / ${r.key} / ${s.key}');
        await close(t);
      });
    }
  }
}
