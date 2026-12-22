import 'dart:io';

import 'package:ferovia_flutter/policy/role_policy.dart';
import 'package:ferovia_flutter/screens/batch/stepper_card.dart';
import 'package:ferovia_flutter/state/samples_logic.dart';
import 'package:ferovia_flutter/theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'brand_test.dart' show engineerPerms;
import 'phase2_test.dart' show openTab;
import 'phase3_test.dart' show boot, byTag, close, scrollTo, openFirstBatch;
import 'test_helpers.dart';

const adminPerms = ['batch.view', 'user.manage', 'role.manage', 'report.generate', 'organism.manage', 'alert.thresholds'];
final thresholdsOnly = [...engineerPerms, 'alert.thresholds'];

Future<void> _openSettings(WidgetTester t, List<String> perms) async {
  await boot(t, FakeBackend(), perms: perms);
  await t.tap(byTag('nav_profile_tab'));
  await t.pumpAndSettle();
}

/// The non-Latin-1 characters the bundled font (Poppins) really contains. Anything else shows as an empty box.
const _drawn = '–—‘’‚“”„†‡•…‰‹›€™−≤≥≈≠∞√∑∂∆';

void main() {
  test('growth phase wording: every phase the server sends has a proper label', () {
    expect([for (final p in ['lag', 'exponential', 'deceleration', 'stationary', 'death']) phaseLabel(p)],
        ['Lag', 'Exponential', 'Deceleration', 'Stationary', 'Death']);
    expect(phaseLabel('unknown'), 'Not enough samples yet');
  });

  test('no screen text uses a character the bundled font cannot draw (arrows, subscripts, Greek, check marks)', () {
    final bad = <String, Set<String>>{};
    for (final f in Directory('lib').listSync(recursive: true).whereType<File>().where((f) => f.path.endsWith('.dart'))) {
      final odd = f.readAsStringSync().runes.where((r) => r > 0xFF && !_drawn.runes.contains(r)).map(String.fromCharCode).toSet();
      if (odd.isNotEmpty) bad[f.path] = odd;
    }
    expect(bad, isEmpty);
  });

  group('Settings', () {
    testWidgets('an Admin sees Organism presets, Alert thresholds and Sample defaults, each opens its own page', (t) async {
      await _openSettings(t, adminPerms);
      for (final tag in ['settings_organisms_btn', 'settings_thresholds_btn', 'settings_sample_defaults_btn']) {
        await scrollTo(t, tag);
        expect(byTag(tag), findsOneWidget, reason: tag);
      }
      await scrollTo(t, 'settings_thresholds_btn');
      await t.tap(byTag('settings_thresholds_btn'));
      await t.pumpAndSettle();
      expect(byTag('thresholds_title_text'), findsOneWidget);
      expect(byTag('thresholds_item_0_t_min_input'), findsOneWidget);
      expect(byTag('thresholds_item_0_mu_max_input'), findsNothing);      // only the alert limits on this page
      await close(t);
    });

    testWidgets('alert thresholds can be saved; the request carries only the five limits', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: adminPerms);
      await t.tap(byTag('nav_profile_tab'));
      await t.pumpAndSettle();
      await scrollTo(t, 'settings_thresholds_btn');
      await t.tap(byTag('settings_thresholds_btn'));
      await t.pumpAndSettle();
      for (final k in ['t_min', 't_max', 'ph_min', 'ph_max', 'do_min']) {
        await t.enterText(byTag('thresholds_item_0_${k}_input'), '5');
      }
      await t.ensureVisible(byTag('thresholds_item_0_save_btn'));
      await t.tap(byTag('thresholds_item_0_save_btn'));
      await t.pumpAndSettle();
      final patch = be.requests.where((r) => r.method == 'PATCH' && r.url.path.endsWith('/organisms/1/')).toList();
      expect(patch, hasLength(1));
      expect(patch.single.body, contains('"do_min":5'));
      expect(patch.single.body, isNot(contains('mu_max')));
      await close(t);
    });

    testWidgets('an engineer (alert.thresholds only) sees Alert thresholds but not presets or defaults', (t) async {
      await _openSettings(t, thresholdsOnly);
      await scrollTo(t, 'settings_about_title');
      expect(byTag('settings_thresholds_btn'), findsOneWidget);
      expect(byTag('settings_organisms_btn'), findsNothing);
      expect(byTag('settings_sample_defaults_btn'), findsNothing);
      await close(t);
    });

    testWidgets('a role without those permissions sees none of the three', (t) async {
      await _openSettings(t, ['batch.view']);
      await scrollTo(t, 'settings_about_title');
      for (final tag in ['settings_organisms_btn', 'settings_thresholds_btn', 'settings_sample_defaults_btn']) {
        expect(byTag(tag), findsNothing, reason: tag);
      }
      await close(t);
    });

    testWidgets('the signature box is themed (not white) and says where to draw', (t) async {
      await _openSettings(t, engineerPerms);
      await scrollTo(t, 'profile_signature_edit_btn');
      await t.tap(byTag('profile_signature_edit_btn'));
      await t.pumpAndSettle();
      expect(find.text('Draw your signature here'), findsOneWidget);
      final box = t.widget<Container>(find.descendant(of: byTag('signature_pad'), matching: find.byType(Container)).first);
      final deco = box.decoration! as BoxDecoration;
      expect(deco.color, isNot(Colors.white));
      expect((deco.border! as Border).top.width, greaterThanOrEqualTo(1.5));
      await close(t);
    });
  });

  group('lifecycle stepper', () {
    for (final size in const [Size(320, 568), Size(360, 740), Size(740, 360)]) {
      testWidgets('every label is whole and none overlaps its neighbour at ${size.width.toInt()}x${size.height.toInt()}', (t) async {
        t.view.physicalSize = size;
        t.view.devicePixelRatio = 1;
        addTearDown(t.view.reset);
        await t.pumpWidget(MaterialApp(
          theme: feroviaTheme(dark: true),
          home: const Scaffold(body: Padding(padding: EdgeInsets.all(16), child: LifecycleStepper(lifecycle: null, status: 'completed'))),
        ));
        final labels = ['Planned', 'Prepared', 'Running', 'Completed', 'Downstream', 'Released'];
        final rects = [for (final l in labels) t.getRect(find.text(l))];
        for (var i = 0; i < rects.length; i++) {
          expect(rects[i].right, lessThanOrEqualTo(size.width - 8), reason: labels[i]);
          expect(rects[i].left, greaterThanOrEqualTo(8), reason: labels[i]);
          for (var j = i + 1; j < rects.length; j++) {
            expect(rects[i].overlaps(rects[j].deflate(0.5)), isFalse, reason: '${labels[i]} overlaps ${labels[j]}');
          }
        }
        // readable: the text is not scaled down below its set size
        expect(t.widget<Text>(find.text('Downstream')).style!.fontSize, greaterThanOrEqualTo(11));
      });
    }
  });
  group('a batch that has not started shows setpoints, not "current" values', () {
    for (final st in ['planned', 'prepared']) {
      testWidgets('$st: the tiles say Not started and keep the targets', (t) async {
        await boot(t, FakeBackend()..batch1Status = st, perms: engineerPerms);
        await openFirstBatch(t);
        for (final tag in ['batch_detail_temp_text', 'batch_detail_ph_text', 'batch_detail_do_text', 'batch_detail_metrics_text']) {
          expect(find.descendant(of: byTag(tag), matching: find.text('Not started')), findsOneWidget, reason: tag);
        }
        expect(find.descendant(of: byTag('batch_detail_temp_text'), matching: find.text('target 30.0')), findsOneWidget);
        expect(find.descendant(of: byTag('batch_detail_temp_text'), matching: find.textContaining('30.4')), findsNothing);
        expect(find.descendant(of: byTag('batch_detail_metrics_text'), matching: find.textContaining('8.2')), findsNothing);
        await close(t);
      });
    }

    testWidgets('a running batch still shows its current values', (t) async {
      await boot(t, FakeBackend()..batch1Status = 'active', perms: engineerPerms);
      await openFirstBatch(t);
      expect(find.descendant(of: byTag('batch_detail_temp_text'), matching: find.text('30.4 °C')), findsOneWidget);
      expect(find.text('Not started'), findsNothing);
      await close(t);
    });
  });
  group('readings and samples: shown disabled with a reason before the start, gone after an abort', () {
    final operator = [...engineerPerms, 'reading.add', 'sample.manage'];
    for (final st in ['planned', 'prepared']) {
      testWidgets('$st: the reading and sample forms say the batch has not started and cannot be used', (t) async {
        await boot(t, FakeBackend()..batch1Status = st, perms: operator);
        await openFirstBatch(t);
        await openTab(t, 'batch_tab_process');
        await scrollTo(t, 'batch_detail_reading_not_started_text');
        expect(find.textContaining('has not started yet: readings can only be recorded once it is Running'), findsOneWidget);
        expect(t.widget<IgnorePointer>(find.ancestor(of: byTag('batch_detail_reading_add_btn'), matching: find.byType(IgnorePointer)).first).ignoring, isTrue);
        await scrollTo(t, 'batch_detail_sample_not_started_text');
        expect(find.textContaining('has not started yet: lab samples can only be recorded once it is Running'), findsOneWidget);
        expect(t.widget<IgnorePointer>(find.ancestor(of: byTag('batch_detail_sample_add_btn'), matching: find.byType(IgnorePointer)).first).ignoring, isTrue);
        await close(t);
      });
    }

    testWidgets('a running batch: both forms are usable and carry no "not started" line', (t) async {
      await boot(t, FakeBackend()..batch1Status = 'active', perms: operator);
      await openFirstBatch(t);
      await openTab(t, 'batch_tab_process');
      await scrollTo(t, 'batch_detail_reading_add_btn');
      expect(byTag('batch_detail_reading_not_started_text'), findsNothing);
      expect(byTag('batch_detail_sample_not_started_text'), findsNothing);
      expect(t.widget<IgnorePointer>(find.ancestor(of: byTag('batch_detail_reading_add_btn'), matching: find.byType(IgnorePointer)).first).ignoring, isFalse);
      await close(t);
    });

    testWidgets('an aborted batch: no reading form, no sample form, only the reason', (t) async {
      await boot(t, FakeBackend()..batch1Status = 'aborted', perms: operator);
      await openFirstBatch(t);
      await openTab(t, 'batch_tab_process');
      await scrollTo(t, 'batch_detail_reading_not_started_text');
      expect(find.textContaining('The batch was aborted: readings can no longer be added'), findsOneWidget);
      expect(byTag('batch_detail_reading_form'), findsNothing);
      expect(byTag('batch_detail_sample_form'), findsNothing);
      await close(t);
    });
  });

  test('the batch form locks the measured fields of a batch that has not started', () {
    final p = {...engineerPerms, 'reading.add', 'sample.manage'}.toSet();
    expect(RolePolicy.lockedFields(p, 'active'), isEmpty);
    expect(RolePolicy.lockedFields(p, 'planned'), {'current_temp', 'current_ph', 'do', 'substrate', 'biomass'});
    expect(RolePolicy.lockedFields(p, 'prepared'), {'current_temp', 'current_ph', 'do', 'substrate', 'biomass'});
  });
}
