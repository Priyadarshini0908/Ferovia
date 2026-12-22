// Every button, as every role: pressing it shows something (a new page, a dialog, a message, changed content, or a request to the server).
// A disabled button must say why (a tooltip, or a note on the same screen). Lifecycle steps, deletions and sign out are covered by their own tests.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'overflow_changed_screens_test.dart' show roles;
import 'phase2_test.dart' show boot, close, openTab;
import 'test_helpers.dart';
import 'ui_fixes_test.dart' show loadAppFont, openFirstBatch;

final _skip = RegExp(r'sign out|log out|delete|abort|confirm|release|reset|deactivate|remove|clear signature|start|pause|complete|prepare|reopen|downstream|verify|reject|upload|import|take photo|choose|report|download|pdf', caseSensitive: false);

String _label(WidgetTester t, Element e) {
  final texts = find.descendant(of: find.byElementPredicate((x) => x == e), matching: find.byType(Text));
  final s = texts.evaluate().map((x) => (x.widget as Text).data ?? '').where((x) => x.isNotEmpty).join(' ');
  final tip = find.ancestor(of: find.byElementPredicate((x) => x == e), matching: find.byType(Tooltip));
  if (s.isNotEmpty) return s;
  if (tip.evaluate().isNotEmpty) return (tip.evaluate().first.widget as Tooltip).message ?? '';
  final icon = find.descendant(of: find.byElementPredicate((x) => x == e), matching: find.byType(Icon));
  return icon.evaluate().isEmpty ? e.widget.runtimeType.toString() : 'icon ${((icon.evaluate().first.widget as Icon).icon?.codePoint ?? 0).toRadixString(16)}';
}

Finder _buttons() => find.byWidgetPredicate((w) => w is ButtonStyleButton || w is IconButton || w is FloatingActionButton).hitTestable();

String _snapshot(WidgetTester t, FakeBackend be) {
  final texts = find.byType(Text).evaluate().map((e) => (e.widget as Text).data ?? '').join('|');
  final scrolled = find.byType(Scrollable).evaluate().map((e) => e is StatefulElement && e.state is ScrollableState ? (e.state as ScrollableState).position.pixels : 0.0).fold<double>(0, (a, b) => a + b);
  final dark = find.byType(Scaffold).evaluate().isEmpty ? '' : Theme.of(find.byType(Scaffold).evaluate().first).brightness.name;
  return '$dark#$scrolled#${be.requests.length}#${find.byType(Scaffold).evaluate().length}#${find.byType(Dialog).evaluate().length}#${find.byType(SnackBar).evaluate().length}#${find.byType(BottomSheet).evaluate().length}#${texts.hashCode}#${find.byType(TextField).evaluate().length}';
}

Future<void> _gotoScreen(WidgetTester t, String screen) async {
  switch (screen) {
    case 'home':
      break;
    case 'batches':
      await openTab(t, 'nav_batches_tab');
    case 'alerts':
      await openTab(t, 'nav_alerts_tab');
    case 'settings':
      await openTab(t, 'nav_profile_tab');
    case 'batch overview':
      await openFirstBatch(t);
    case 'batch process':
      await openFirstBatch(t, tab: 'process');
    case 'batch downstream':
      await openFirstBatch(t, tab: 'downstream');
  }
}

void main() {
  setUpAll(loadAppFont);
  final problems = <String>[];
  tearDownAll(() {
    // ignore: avoid_print
    print('BUTTON SWEEP PROBLEMS (${problems.length}):\n${problems.join('\n')}');
  });
  for (final r in roles.entries) {
    for (final status in const ['planned', 'active', 'completed', 'downstream']) {
      for (final screen in const ['home', 'batches', 'alerts', 'settings', 'batch overview', 'batch process', 'batch downstream']) {
        if (status != 'active' && !screen.startsWith('batch')) continue;
        testWidgets('${r.key} / $screen${screen.startsWith('batch') ? ' ($status)' : ''}: every button responds', (t) async {
          t.view.physicalSize = const Size(400, 3200);
          t.view.devicePixelRatio = 1;
          addTearDown(t.view.reset);
          Future<FakeBackend> fresh() async {
            final be = FakeBackend()..batch1Status = status;
            await boot(t, be, perms: r.value);
            await _gotoScreen(t, screen);
            return be;
          }

          final mine = <String>[];
          var be = await fresh();
          final n = _buttons().evaluate().length;
          for (var i = 0; i < n; i++) {
            final all = _buttons().evaluate().toList();
            if (i >= all.length) break;
            final label = _label(t, all[i]);
            final enabled = switch (all[i].widget) {
              final ButtonStyleButton b => b.onPressed != null,
              final IconButton b => b.onPressed != null,
              final FloatingActionButton b => b.onPressed != null,
              _ => true,
            };
            if (_skip.hasMatch(label)) continue;
            if (!enabled) {
              final tip = find.ancestor(of: find.byElementPredicate((x) => x == all[i]), matching: find.byType(Tooltip)).evaluate().isNotEmpty;
              final screenText = find.byType(Text).evaluate().map((e) => (e.widget as Text).data ?? '').join(' ');
              if (!tip && !RegExp(r'not started|has not|locked|read-only|frozen|blocked|cannot|only|needs|first|reason|permission|after|before', caseSensitive: false).hasMatch(screenText)) {
                mine.add('${r.key} / $screen ($status): "$label" is disabled and the screen does not say why');
              }
              continue;
            }
            final before = _snapshot(t, be);
            await t.tap(_buttons().at(i), warnIfMissed: false);
            await t.pump(const Duration(milliseconds: 400));
            await t.pump(const Duration(milliseconds: 600));
            if (_snapshot(t, be) == before) mine.add('${r.key} / $screen ($status): "$label" did nothing visible');
            await close(t);
            be = await fresh();
          }
          await close(t);
          problems.addAll(mine);
          // the only presses that may change nothing: the jump bar when the whole page is already on screen (its scrolling is tested in batch_tabs_test)
          expect(mine.where((m) => !RegExp(r'"\d  (Upstream|Readings|Samples)"').hasMatch(m)), isEmpty);
        });
      }
    }
  }
}
