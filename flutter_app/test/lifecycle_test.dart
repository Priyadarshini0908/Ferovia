import 'package:ferovia_flutter/models/batch.dart';
import 'package:ferovia_flutter/policy/role_policy.dart';
import 'package:ferovia_flutter/state/home_tasks.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'phase3_test.dart' show boot, byTag, close, scrollTo, openFirstBatch;
import 'test_helpers.dart';

const operatorPerms = ['batch.view', 'reading.add', 'batch.operate', 'upstream.record', 'downstream.record', 'alert.acknowledge', 'report.generate'];
const qcPerms = ['batch.view', 'qc.verify', 'sample.reject', 'product_qc.enter', 'batch.release', 'report.generate'];
const viewerPerms = ['batch.view', 'report.generate'];

Batch _b(int id, String status) => Batch(id: id, batchCode: 'B-$id', name: 'n$id', organism: 'Yeast', status: status);

void main() {
  group('role policy (lifecycle)', () {
    test('each lifecycle action needs its own permission and the right status', () {
      final op = {'batch.operate', 'upstream.record', 'downstream.record'};
      expect(RolePolicy.canRecordUpstream(op, 'planned'), true);
      expect(RolePolicy.canRecordUpstream(op, 'active'), false); // locked once started
      expect(RolePolicy.canRecordUpstream({'batch.view'}, 'planned'), false);
      expect(RolePolicy.canPrepare(op, 'planned'), true);
      expect(RolePolicy.canStart(op, 'prepared'), true);
      expect(RolePolicy.canStartDownstream(op, 'completed'), true);
      expect(RolePolicy.canStartDownstream(op, 'active'), false);
      expect(RolePolicy.canRecordDownstream(op, 'downstream'), true);
      expect(RolePolicy.canRelease({'batch.release'}, 'downstream'), true);
      expect(RolePolicy.canRelease({'batch.release'}, 'released'), false); // Released is final
      expect(RolePolicy.canRelease(op, 'downstream'), false);
      expect(RolePolicy.canEnterProductQc({'product_qc.enter'}, 'downstream'), true);
      expect(RolePolicy.canRejectSamples({'sample.reject'}, 'completed'), true);
      expect(RolePolicy.canRejectSamples({'sample.reject'}, 'released'), false);
      expect(RolePolicy.canReopen({'batch.reopen'}, 'downstream'), true);
      expect(RolePolicy.canReopen({'batch.reopen'}, 'released'), false);
    });
    test('Completed, Downstream and Released all lock the data', () {
      for (final s in ['completed', 'downstream', 'released']) {
        expect(RolePolicy.isLocked(s), true, reason: s);
        expect(RolePolicy.canAddReadings({'reading.add'}, s), false, reason: s);
        expect(RolePolicy.canChangeSamples({'sample.manage'}, s), false, reason: s);
      }
      expect(RolePolicy.isLocked('active'), false);
    });
    test('a new batch can only be Planned (or finished history): later steps go through the stepper', () {
      expect(RolePolicy.formStatuses(['planned', 'active', 'completed'], {'batch.operate', 'batch.complete'}, ''), ['planned', 'completed']);
      expect(RolePolicy.formStatuses(['planned', 'active', 'completed'], {'batch.operate'}, ''), ['planned']);
      expect(RolePolicy.formStatuses(['planned', 'active', 'completed'], {'batch.operate'}, 'active'), ['active']);
    });
  });

  group('home tasks', () {
    final batches = [_b(1, 'planned'), _b(2, 'active'), _b(3, 'completed'), _b(4, 'downstream'), _b(5, 'released')];
    List<String> keys(Set<String> p, {int unread = 0}) => buildHomeTasks(p, batches, unreadAlerts: unread).map((t) => t.key).toList();

    test('the operator sees preparation, running and downstream work', () {
      final k = keys({'batch.operate', 'downstream.record', 'alert.acknowledge'}, unread: 2);
      expect(k, containsAll(['alerts', 'prepare_1', 'readings_2', 'downstream_start_3', 'downstream_4']));
      expect(k, isNot(contains('release_4')));
    });
    test('the engineer completes finished runs, and QC verifies, enters product QC and releases', () {
      expect(keys({'batch.complete', 'batch.create'}), ['complete_2', 'plan_1']);   // most urgent first: a run to complete before a plan to review
      expect(keys({'batch.complete'}), ['complete_2']);
      final qc = keys({'qc.verify', 'product_qc.enter', 'batch.release'});
      expect(qc, containsAll(['qc_2', 'qc_3', 'qc_4', 'product_qc_4', 'release_4']));
      expect(qc.where((e) => e.endsWith('_5')), isEmpty); // nothing to do on a released batch
    });
    test('a view-only user, and a user with nothing waiting, get an empty list: nothing is made up', () {
      expect(keys({'batch.view'}), isEmpty);
      expect(buildHomeTasks({'batch.operate'}, [_b(9, 'released')]), isEmpty);
    });
    test('alerts become one task only with the acknowledge permission', () {
      expect(buildHomeTasks({'batch.view'}, const [], unreadAlerts: 3), isEmpty);
      expect(buildHomeTasks({'alert.acknowledge'}, const [], unreadAlerts: 1).single.title, 'Acknowledge 1 new alert');
    });
  });

  group('stepper and start gate', () {
    testWidgets('the Overview shows the stepper at the current step', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: viewerPerms);
      await openFirstBatch(t);
      expect(byTag('batch_detail_stepper'), findsOneWidget);
      for (final s in ['planned', 'prepared', 'active', 'completed', 'downstream', 'released']) {
        expect(byTag('batch_stepper_$s'), findsOneWidget, reason: s);
      }
      expect(t.getSemantics(byTag('batch_stepper_active')).label, contains('current step'));
      await close(t);
    });

    testWidgets('a planned batch with missing upstream records: Start is disabled and says why; with all records it works', (t) async {
      final be = FakeBackend()
        ..batch1Status = 'planned'
        ..upstreamMissing = ['sterilisation record', 'seed train', 'probe calibration'];
      await boot(t, be, perms: operatorPerms);
      await openFirstBatch(t);
      await scrollTo(t, 'batch_detail_start_blocked_card');
      expect(find.textContaining('sterilisation record'), findsOneWidget);
      expect(t.widget<OutlinedButton>(find.descendant(of: byTag('batch_detail_start_btn'), matching: find.byType(OutlinedButton))).onPressed, isNull);
      await close(t);

      final be2 = FakeBackend()..batch1Status = 'planned';
      await boot(t, be2, perms: operatorPerms);
      await openFirstBatch(t);
      await scrollTo(t, 'batch_detail_start_btn');
      expect(byTag('batch_detail_start_blocked_card'), findsNothing);
      await t.tap(byTag('batch_detail_start_btn'));
      await t.pumpAndSettle();
      expect(be2.where((r) => r.method == 'PATCH' && r.body.contains('"status":"active"')), hasLength(1));
      await close(t);
    });

    testWidgets('Start downstream appears for a completed batch and needs downstream.record', (t) async {
      final be = FakeBackend()..batch1Status = 'completed';
      await boot(t, be, perms: operatorPerms);
      await openFirstBatch(t);
      await scrollTo(t, 'batch_detail_downstream_btn');
      await t.tap(byTag('batch_detail_downstream_btn'));
      await t.pumpAndSettle();
      expect(be.where((r) => r.method == 'PATCH' && r.body.contains('"status":"downstream"')), hasLength(1));
      await close(t);

      final be2 = FakeBackend()..batch1Status = 'completed';
      await boot(t, be2, perms: viewerPerms);
      await openFirstBatch(t);
      expect(byTag('batch_detail_downstream_btn'), findsNothing);
      await close(t);
    });
  });

  group('a finished batch is a frozen record; reopening asks for a reason', () {
    const roles = {
      'Engineer': ['batch.view', 'batch.create', 'batch.edit_setpoints', 'batch.complete'],
      'Operator': operatorPerms,
      'QC Analyst': qcPerms,
      'Admin': ['batch.view', 'batch.create', 'batch.reopen', 'batch.edit_setpoints'],
    };
    for (final e in roles.entries) {
      testWidgets('${e.key}: the Overview and the Process record say the batch is frozen; Reopen only for the role that may', (t) async {
        final be = FakeBackend()..batch1Status = 'completed';
        await boot(t, be, perms: e.value);
        await openFirstBatch(t);
        expect(byTag('overview_frozen_record_text'), findsOneWidget);
        expect(t.getSemantics(byTag('overview_frozen_record_text')).label, contains('read-only'));
        expect(find.text('Process record'), findsOneWidget);
        if (e.value.contains('batch.reopen')) {
          await scrollTo(t, 'batch_detail_reopen_btn');
          expect(byTag('batch_detail_reopen_btn'), findsOneWidget);
        } else {
          expect(byTag('batch_detail_reopen_btn'), findsNothing);
        }
        await t.tap(find.byKey(const Key('batch_tab_process')));
        await t.pumpAndSettle();
        expect(byTag('process_frozen_record_text'), findsOneWidget);
        await close(t);
      });
    }

    testWidgets('Reopen: a confirmation says what happens, a reason is required, and it is sent with the status change', (t) async {
      final be = FakeBackend()..batch1Status = 'completed';
      await boot(t, be, perms: const ['batch.view', 'batch.reopen']);
      await openFirstBatch(t);
      await scrollTo(t, 'batch_detail_reopen_btn');
      await t.tap(byTag('batch_detail_reopen_btn'));
      await t.pumpAndSettle();
      expect(find.byKey(const Key('batch_detail_reopen_dialog')), findsOneWidget);
      expect(find.textContaining('unfreeze'), findsOneWidget);
      expect(find.textContaining('recorded with your name'), findsOneWidget);
      await t.tap(find.byKey(const Key('batch_detail_reopen_confirm_btn')));            // no reason yet
      await t.pumpAndSettle();
      expect(byTag('batch_detail_reopen_error_text'), findsOneWidget);
      expect(be.where((r) => r.method == 'PATCH' && r.body.contains('"status":"active"')), isEmpty);
      await t.enterText(byTag('batch_detail_reopen_reason_input'), 'Wrong end time was entered');
      await t.tap(find.byKey(const Key('batch_detail_reopen_confirm_btn')));
      await t.pumpAndSettle();
      final sent = be.where((r) => r.method == 'PATCH' && r.body.contains('"status":"active"'));
      expect(sent, hasLength(1));
      expect(sent.single.body, contains('Wrong end time was entered'));
      await close(t);
    });
  });

  group('the "check data" warning says where to check', () {
    testWidgets('it names the samples and a button opens them in Process, highlighted', (t) async {
      final be = FakeBackend()
        ..kpisBody = {
          'kpis': {'titre': 95, 'yp_s': 1.19, 'check_data': true, 'frozen': false,
                   'check_data_reasons': ['Yp/s 1.19 g/g is above the theoretical maximum 0.511 g/g. It is calculated from the samples at t = 0 h and t = 24 h: check the data in those two samples.'],
                   'check_data_samples': [{'time_h': 0, 'role': 'first'}, {'time_h': 24, 'role': 'last'}]},
          'spec': {'pct_in_spec_overall': 96.4},
        };
      await boot(t, be, perms: viewerPerms);
      await openFirstBatch(t);
      await scrollTo(t, 'batch_detail_check_data_banner');
      expect(find.textContaining('t = 24 h'), findsWidgets);
      await scrollTo(t, 'batch_detail_check_data_link_btn');
      expect(find.text('Open the samples at t = 0 h and t = 24 h'), findsOneWidget);
      await t.tap(byTag('batch_detail_check_data_link_btn'));
      await t.pumpAndSettle();
      expect(byTag('process_jump_samples'), findsOneWidget);                 // now in the Process tab
      await close(t);
    });
  });

  group('upstream tab', () {
    testWidgets('shows the checklist and the recorded values with their lot numbers', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: viewerPerms);
      await openFirstBatch(t, tab: 'process');
      expect(find.textContaining('the batch can be started'), findsOneWidget);
      expect(find.textContaining('LOT-GLC-2026-14'), findsOneWidget);
      await scrollTo(t, 'batch_upstream_strain_card');
      expect(find.textContaining('MCB-SC-2401'), findsOneWidget);
      expect(byTag('batch_upstream_sterilisation_edit_btn'), findsNothing); // a viewer cannot record
      await close(t);
    });

    testWidgets('missing records are marked, the operator records sterilisation, a refusal stays in the sheet', (t) async {
      final be = FakeBackend()
        ..batch1Status = 'planned'
        ..upstreamMissing = ['sterilisation record', 'seed train'];
      await boot(t, be, perms: operatorPerms);
      await openFirstBatch(t, tab: 'process');
      expect(find.textContaining('cannot be started yet'), findsOneWidget);
      expect(byTag('upstream_illustration'), findsOneWidget); // the section header picture
      await scrollTo(t, 'batch_upstream_sterilisation_card');
      expect(byTag('batch_upstream_sterilisation_card'), findsOneWidget);
      await scrollTo(t, 'batch_upstream_sterilisation_edit_btn');
      await t.tap(byTag('batch_upstream_sterilisation_edit_btn'));
      await t.pumpAndSettle();
      await t.enterText(byTag('upstream_sterilisation_temperature_c_input'), '115');
      await t.enterText(byTag('upstream_sterilisation_hold_minutes_input'), '30');
      be.writeError = 'Upstream records are locked once the batch has started.';
      await t.tap(byTag('upstream_sterilisation_save_btn'));
      await t.pumpAndSettle();
      expect(byTag('upstream_sterilisation_error_banner'), findsOneWidget); // the sheet stays open with the reason
      expect(find.textContaining('locked once the batch has started'), findsOneWidget);
      be.writeError = null;
      await t.tap(byTag('upstream_sterilisation_save_btn'));
      await t.pumpAndSettle();
      final put = be.where((r) => r.method == 'PUT' && r.url.path.endsWith('/upstream/sterilisation/')).last;
      expect(put.body, contains('"temperature_c":115.0'));
      expect(put.body, contains('"hold_minutes":30.0'));
      expect(find.text('Saved.'), findsOneWidget);
      await close(t);
    });

    testWidgets('media needs a lot number for every component, checked before anything is sent', (t) async {
      final be = FakeBackend()..batch1Status = 'planned';
      await boot(t, be, perms: operatorPerms);
      await openFirstBatch(t, tab: 'process');
      await scrollTo(t, 'batch_upstream_media_edit_btn');
      await t.tap(byTag('batch_upstream_media_edit_btn'));
      await t.pumpAndSettle();
      await t.enterText(byTag('upstream_media_c0_lot_input'), '');
      await t.tap(byTag('upstream_media_save_btn'));
      await t.pumpAndSettle();
      expect(find.textContaining('lot number'), findsWidgets);
      expect(be.where((r) => r.method == 'PUT'), isEmpty);
      await t.enterText(byTag('upstream_media_c0_lot_input'), 'LOT-NEW-7');
      await t.tap(byTag('upstream_media_save_btn'));
      await t.pumpAndSettle();
      expect(be.where((r) => r.method == 'PUT').single.body, contains('LOT-NEW-7'));
      await close(t);
    });

    testWidgets('once the batch has started the records are read-only for everyone', (t) async {
      final be = FakeBackend()..upstreamEditable = false;
      await boot(t, be, perms: operatorPerms);
      await openFirstBatch(t, tab: 'process');
      expect(find.textContaining('Locked'), findsOneWidget);
      expect(byTag('batch_upstream_media_edit_btn'), findsNothing);
      await close(t);
    });
  });

  group('downstream tab', () {
    testWidgets('cascade, step yields and the overall recovery that is not invented before all steps exist', (t) async {
      final be = FakeBackend()..batch1Status = 'downstream';
      await boot(t, be, perms: viewerPerms);
      await openFirstBatch(t, tab: 'downstream');
      expect(find.textContaining('20 g/L × 50 L = 1000 g'), findsOneWidget);
      expect(byTag('batch_downstream_stage_1_bar'), findsOneWidget);
      expect(find.text('95 % yield'), findsOneWidget);
      expect(find.text('not available yet'), findsOneWidget);
      expect(find.textContaining('of the fermenter quantity so far'), findsOneWidget);
      expect(byTag('batch_downstream_separation_record_btn'), findsNothing); // a viewer cannot record
      await close(t);
    });

    testWidgets('the operator records a step: yield above 100 % is refused locally, a valid step is sent in grams', (t) async {
      final be = FakeBackend()..batch1Status = 'downstream';
      await boot(t, be, perms: operatorPerms);
      await openFirstBatch(t, tab: 'downstream');
      await scrollTo(t, 'batch_downstream_separation_record_btn');
      await t.tap(byTag('batch_downstream_separation_record_btn'));
      await t.pumpAndSettle();
      expect(t.widget<TextField>(byTag('downstream_separation_input_g_input')).controller!.text, '950'); // what harvest delivered
      await t.enterText(byTag('downstream_separation_output_g_input'), '960');
      await t.tap(byTag('downstream_separation_save_btn'));
      await t.pumpAndSettle();
      expect(find.textContaining('cannot be larger than the input'), findsOneWidget);
      expect(be.where((r) => r.method == 'PUT'), isEmpty);
      await t.enterText(byTag('downstream_separation_output_g_input'), '855');
      await t.tap(byTag('downstream_separation_save_btn'));
      await t.pumpAndSettle();
      final put = be.where((r) => r.method == 'PUT' && r.url.path.endsWith('/downstream/separation/')).single;
      expect(put.body, contains('"input_g":950.0'));
      expect(put.body, contains('"output_g":855.0'));
      expect(find.text('90 % yield'), findsOneWidget); // calculated by the server, shown as given
      await close(t);
    });

    testWidgets('QC enters product QC; release is disabled until the server says every gate is met, and QC alone can press it', (t) async {
      final be = FakeBackend()..batch1Status = 'downstream';
      await boot(t, be, perms: qcPerms);
      await openFirstBatch(t, tab: 'downstream');
      await scrollTo(t, 'batch_downstream_blocker_0_text');
      expect(find.textContaining('Release is blocked'), findsOneWidget);
      expect(byTag('batch_downstream_blocker_0_text'), findsOneWidget);
      await scrollTo(t, 'batch_downstream_product_qc_btn');
      await t.tap(byTag('batch_downstream_product_qc_btn'));
      await t.pumpAndSettle();
      await t.enterText(byTag('downstream_product_qc_purity_pct_input'), '101');
      await t.enterText(byTag('downstream_product_qc_potency_value_input'), '1200');
      await t.tap(byTag('downstream_product_qc_save_btn'));
      await t.pumpAndSettle();
      expect(find.textContaining('between 0 and 100'), findsOneWidget);
      await t.enterText(byTag('downstream_product_qc_purity_pct_input'), '98.5');
      await t.tap(byTag('downstream_product_qc_save_btn'));
      await t.pumpAndSettle();
      expect(find.text('Purity: 98.5 %'), findsOneWidget);
      await scrollTo(t, 'batch_detail_release_btn');
      expect(t.widget<FilledButton>(find.descendant(of: byTag('batch_detail_release_btn'), matching: find.byType(FilledButton))).onPressed, isNull);
      await close(t);

      final be2 = FakeBackend()
        ..batch1Status = 'downstream'
        ..releaseReady = true;
      await boot(t, be2, perms: qcPerms);
      await openFirstBatch(t, tab: 'downstream');
      await scrollTo(t, 'batch_detail_release_btn');
      await t.tap(byTag('batch_detail_release_btn'));
      await t.pumpAndSettle();
      expect(be2.where((r) => r.method == 'PATCH' && r.body.contains('"status":"released"')), hasLength(1));
      await close(t);

      final be3 = FakeBackend()
        ..batch1Status = 'downstream'
        ..releaseReady = true;
      await boot(t, be3, perms: operatorPerms);
      await openFirstBatch(t, tab: 'downstream');
      expect(byTag('batch_detail_release_btn'), findsNothing); // the operator cannot release
      await close(t);
    });

    testWidgets('a released batch shows who released it and offers no actions', (t) async {
      final be = FakeBackend()
        ..batch1Status = 'released'
        ..releaseReady = true;
      await boot(t, be, perms: qcPerms);
      await openFirstBatch(t, tab: 'downstream');
      await scrollTo(t, 'batch_downstream_release_status_text');
      expect(find.textContaining('Released by Q. Analyst'), findsOneWidget);
      expect(byTag('batch_detail_release_btn'), findsNothing);
      await close(t);
    });
  });

  group('sample rejection', () {
    testWidgets('QC rejects a sample with a reason; the reason is required and then shown on the row', (t) async {
      final be = FakeBackend()..batch1Status = 'completed';
      await boot(t, be, perms: qcPerms);
      await openFirstBatch(t, tab: 'process');
      await scrollTo(t, 'batch_detail_sample_0_reject_btn');
      await t.tap(byTag('batch_detail_sample_0_reject_btn'));
      await t.pumpAndSettle();
      await t.tap(byTag('batch_detail_reject_confirm_btn')); // no reason
      await t.pumpAndSettle();
      expect(be.posts('/reject/'), isEmpty);
      expect(find.text('Say why the sample is rejected.'), findsOneWidget);
      await scrollTo(t, 'batch_detail_sample_0_reject_btn');
      await t.tap(byTag('batch_detail_sample_0_reject_btn'));
      await t.pumpAndSettle();
      await t.enterText(byTag('batch_detail_reject_reason_input'), 'Contaminated plate');
      await t.tap(byTag('batch_detail_reject_confirm_btn'));
      await t.pumpAndSettle();
      expect(be.posts('/reject/').single.body, contains('Contaminated plate'));
      await scrollTo(t, 'batch_detail_sample_0_rejected_badge');
      expect(find.textContaining('Rejected by Q. Analyst: Contaminated plate'), findsOneWidget);
      await close(t);
    });

    testWidgets('without sample.reject there is no Reject button', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: ['batch.view', 'qc.verify']);
      await openFirstBatch(t, tab: 'process');
      await scrollTo(t, 'batch_detail_sample_0_verify_btn');
      expect(byTag('batch_detail_sample_0_reject_btn'), findsNothing);
      await close(t);
    });
  });

  group('traceability', () {
    testWidgets('the chain runs product, downstream, batch, seed, media lots, strain; batches and lots are tappable', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: viewerPerms);
      await openFirstBatch(t, tab: 'downstream');
      await scrollTo(t, 'batch_report_card');
      expect(find.text('Not released yet: the report is marked as a draft.'), findsOneWidget);
      for (final n in ['product', 'downstream', 'batch', 'seed', 'media', 'strain']) {
        await scrollTo(t, 'batch_trace_${n}_node');
        expect(byTag('batch_trace_${n}_node'), findsOneWidget, reason: n);
      }
      // a lot shows every batch that used it
      await scrollTo(t, 'batch_trace_media_node');
      await t.tap(byTag('batch_trace_media_node'));
      await t.pumpAndSettle();
      expect(byTag('batch_trace_lots_dialog'), findsOneWidget);
      expect(find.descendant(of: byTag('batch_trace_lots_dialog'), matching: find.textContaining('Also used in B-300')), findsOneWidget);
      await t.tap(find.text('Close'));
      await t.pumpAndSettle();
      // the cell bank likewise
      await scrollTo(t, 'batch_trace_strain_node');
      await t.tap(byTag('batch_trace_strain_node'));
      await t.pumpAndSettle();
      expect(byTag('batch_trace_bank_dialog'), findsOneWidget);
      expect(find.textContaining('B-300'), findsWidgets);
      await t.tap(find.text('Close'));
      await t.pumpAndSettle();
      // the seed's parent batch opens as a batch page
      await scrollTo(t, 'batch_trace_seed_node');
      await t.tap(byTag('batch_trace_seed_node'));
      await t.pumpAndSettle();
      expect(find.text('B-300'), findsWidgets);
      expect(byTag('batch_detail_code_text'), findsOneWidget);
      await close(t);
    });
  });

  group('Home task list', () {
    testWidgets('shows at most five tasks, however many batches exist, with a View all link to the rest', (t) async {
      final be = FakeBackend()..extraBatches = 20;
      await boot(t, be, perms: operatorPerms);
      for (var i = 0; i < kHomeTaskLimit; i++) {
        expect(byTag('home_task_${i}_card'), findsOneWidget, reason: 'task $i');
      }
      expect(byTag('home_task_${kHomeTaskLimit}_card'), findsNothing);
      await scrollTo(t, 'home_tasks_view_all_btn');
      expect(find.textContaining('View all'), findsOneWidget);
      await t.tap(find.byKey(const Key('home_tasks_view_all_btn')));
      await t.pumpAndSettle();
      expect(byTag('tasks_title_text'), findsOneWidget);
      await scrollTo(t, 'tasks_item_${kHomeTaskLimit + 5}_card');
      expect(byTag('tasks_item_${kHomeTaskLimit + 5}_card'), findsOneWidget);   // the full list goes well past five
      await close(t);
    });

    testWidgets('with five or fewer tasks there is no View all link', (t) async {
      final be = FakeBackend()..batch1Status = 'planned';
      await boot(t, be, perms: operatorPerms);
      expect(find.byKey(const Key('home_tasks_view_all_btn')), findsNothing);
      await close(t);
    });
  });

  test('tasks are most urgent first: alerts, then live runs, then release blockers, then starting and preparing', () {
    final order = sortedByUrgency(const [
      HomeTask('prepare_1', 'p', ''),
      HomeTask('release_2', 'r', ''),
      HomeTask('qc_3', 'q', ''),
      HomeTask('alerts', 'a', ''),
      HomeTask('readings_4', 'w', ''),
      HomeTask('start_5', 's', ''),
    ]).map((x) => x.key).toList();
    expect(order, ['alerts', 'readings_4', 'release_2', 'qc_3', 'start_5', 'prepare_1']);
  });

  group('home screen', () {
    testWidgets('the Home tab lists the tasks of this role from the real batches', (t) async {
      final be = FakeBackend()..batch1Status = 'planned';
      await boot(t, be, perms: operatorPerms);
      expect(byTag('home_tasks_title_text'), findsOneWidget);
      expect(find.text('Record upstream data and start B-100'), findsOneWidget);
      await close(t);

      final be2 = FakeBackend();
      await boot(t, be2, perms: ['batch.view']);
      await scrollTo(t, 'home_tasks_empty_text');
      expect(byTag('home_tasks_empty_text'), findsOneWidget);
      await close(t);
    });

    testWidgets('navigation is Home, Batches, Alerts, Settings: no separate Simulator or AFIE', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: ['batch.view', 'simulator.run', 'ai.recommend']);
      for (final tag in ['nav_dashboard_tab', 'nav_batches_tab', 'nav_alerts_tab', 'nav_profile_tab']) {
        expect(byTag(tag), findsOneWidget, reason: tag);
      }
      expect(find.byType(NavigationDestination), findsNWidgets(4));
      expect(byTag('nav_digital_twin_tab'), findsNothing);
      expect(byTag('nav_afie_tab'), findsNothing);
      await close(t);
    });
  });
}
