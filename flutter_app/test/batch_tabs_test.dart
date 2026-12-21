import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'brand_test.dart' show engineerPerms;
import 'phase3_test.dart' show boot, byTag, close, openFirstBatch, scrollTo;
import 'test_helpers.dart';

List<String> _labels(WidgetTester t) =>
    [for (final w in t.widgetList<Text>(find.descendant(of: find.byType(TabBar), matching: find.byType(Text)))) w.data ?? ''];

double _top(WidgetTester t, String tag) => t.getTopLeft(byTag(tag)).dy;

void main() {
  group('the batch page has four tabs in time order', () {
    testWidgets('Overview, Process, Analysis, Downstream, and none of the old seven', (t) async {
      await boot(t, FakeBackend(), perms: engineerPerms);
      await openFirstBatch(t);
      final tabs = _labels(t);
      expect(tabs, ['Overview', 'Process', 'Analysis', 'Downstream']);
      for (final old in ['upstream', 'readings', 'samples', 'report']) {
        expect(byTag('batch_tab_$old'), findsNothing, reason: old);
      }
      await close(t);
    });

    testWidgets('without simulator and AI permissions there is no Analysis tab, the other three stay', (t) async {
      await boot(t, FakeBackend(), perms: ['batch.view', 'qc.verify']);
      await openFirstBatch(t);
      expect(_labels(t), ['Overview', 'Process', 'Downstream']);
      await close(t);
    });

    testWidgets('the four tab labels fit on a 320 px phone without a sideways scroll bar', (t) async {
      t.view.physicalSize = const Size(320 * 2, 568 * 2);
      t.view.devicePixelRatio = 2;
      addTearDown(t.view.reset);
      await boot(t, FakeBackend(), perms: engineerPerms);
      await openFirstBatch(t);
      final bar = t.widget<TabBar>(find.byType(TabBar));
      expect(bar.isScrollable, false);
      await close(t);
    });
  });

  group('Process: upstream, then readings, then samples, on one page', () {
    testWidgets('three numbered sections in time order, each saying where it sits in the run', (t) async {
      await boot(t, FakeBackend(), perms: engineerPerms);
      await openFirstBatch(t, tab: 'process');
      // scroll each header into view in turn (the page builds lazily), noting where it sits on the page
      final tops = <double>[];
      for (final k in ['upstream', 'readings', 'samples']) {
        await t.tap(byTag('process_jump_$k'));
        await t.pumpAndSettle();
        expect(byTag('process_${k}_header'), findsOneWidget, reason: k);
        tops.add(t.state<ScrollableState>(find.byType(Scrollable).hitTestable().last).position.pixels);
      }
      expect(tops[0] <= tops[1] && tops[1] <= tops[2], true, reason: 'upstream, readings, samples run down the page in that order: $tops');
      await close(t);
    });

    testWidgets('a jump chip takes you to its section', (t) async {
      await boot(t, FakeBackend(), perms: engineerPerms);
      await openFirstBatch(t, tab: 'process');
      for (final k in ['upstream', 'readings', 'samples']) {
        expect(byTag('process_jump_$k'), findsOneWidget, reason: k);
      }
      await t.tap(byTag('process_jump_samples'));
      await t.pumpAndSettle();
      expect(_top(t, 'process_samples_header') < 568, true, reason: 'the Samples header is on screen after the jump');
      await t.tap(byTag('process_jump_upstream'));
      await t.pumpAndSettle();
      expect(_top(t, 'process_upstream_header') < 300, true, reason: 'and back to Upstream');
      await close(t);
    });

    testWidgets('each section has its own empty state', (t) async {
      final be = FakeBackend()
        ..noReadings = true
        ..samples = [];
      await boot(t, be, perms: engineerPerms);
      await openFirstBatch(t, tab: 'process');
      await scrollTo(t, 'batch_detail_readings_empty');
      expect(byTag('batch_detail_readings_empty'), findsOneWidget);
      await scrollTo(t, 'batch_detail_samples_empty');
      expect(byTag('batch_detail_samples_empty'), findsOneWidget);
      await close(t);
    });

    testWidgets('the section headers carry a short status: checklist state, reading and sample counts', (t) async {
      await boot(t, FakeBackend(), perms: engineerPerms);
      await openFirstBatch(t, tab: 'process');
      expect(find.textContaining('Checklist'), findsWidgets);
      await scrollTo(t, 'process_readings_header');
      expect(find.textContaining('reading'), findsWidgets);
      await scrollTo(t, 'process_samples_header');
      expect(find.textContaining('sample'), findsWidgets);
      await close(t);
    });
  });

  group('Downstream carries the report and traceability, with the same permission as before', () {
    testWidgets('a role that may generate reports sees steps, QC and release, then the report and the traceability chain', (t) async {
      await boot(t, FakeBackend(), perms: [...engineerPerms]);
      await openFirstBatch(t, tab: 'downstream');
      await scrollTo(t, 'batch_downstream_cascade');
      expect(byTag('batch_downstream_cascade'), findsOneWidget);
      await scrollTo(t, 'batch_report_section_title_text');
      expect(byTag('batch_report_section_title_text'), findsOneWidget);
      await scrollTo(t, 'batch_trace_product_node');
      expect(byTag('batch_trace_product_node'), findsOneWidget);
      await close(t);
    });

    testWidgets('a role without report.generate sees the downstream steps but not the report or the traceability', (t) async {
      await boot(t, FakeBackend(), perms: ['batch.view', 'qc.verify']);
      await openFirstBatch(t, tab: 'downstream');
      await scrollTo(t, 'batch_downstream_cascade');
      expect(byTag('batch_downstream_cascade'), findsOneWidget);
      expect(byTag('batch_report_section_title_text'), findsNothing);
      expect(byTag('batch_trace_title_text'), findsNothing);
      await close(t);
    });
  });
}
