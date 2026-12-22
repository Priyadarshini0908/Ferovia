import 'package:ferovia_flutter/api/csv_picker.dart';
import 'package:ferovia_flutter/api/file_saver.dart';
import 'package:ferovia_flutter/api/token_store.dart';
import 'package:ferovia_flutter/app.dart';
import 'package:ferovia_flutter/models/user.dart';
import 'package:ferovia_flutter/state/batch_detail_controller.dart';
import 'package:ferovia_flutter/state/batch_form_logic.dart';
import 'package:ferovia_flutter/state/samples_logic.dart';
import 'package:ferovia_flutter/state/twin_controller.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'test_helpers.dart';

Finder byTag(String tag) => find.byKey(Key(tag));

class FakeSaver implements FileSaver {
  final List<String> saved = [];
  final List<List<int>> data = [];
  bool cancel = false;
  @override
  Future<String?> save(String fileName, List<int> bytes, {String mimeType = 'application/pdf'}) async {
    if (cancel) return null;
    saved.add(fileName);
    data.add(bytes);
    return 'content://saved/$fileName';
  }
}

class NoPicker implements CsvPicker {
  @override
  Future<PickedFile?> pick() async => null;
}

Future<void> boot(WidgetTester t, FakeBackend be, {List<String>? perms, FileSaver? saver}) async {
  if (perms != null) be.user = userJson(permissions: perms);
  final store = MemoryTokenStore();
  await store.save('a', 'r', User.fromJson(be.user));
  await t.pumpWidget(FeroviaApp(api: be.api(store), csvPicker: NoPicker(), fileSaver: saver));
  await t.pumpAndSettle();
}

Future<void> close(WidgetTester t) async {
  await t.pumpWidget(const SizedBox());
  await t.pump();
}

Future<void> scrollTo(WidgetTester t, String tag) async {
  // the page the user sees: tabs underneath a pushed page are not hit-testable
  Finder list() => find.descendant(of: find.byType(ListView).hitTestable().first, matching: find.byType(Scrollable)).first;
  Future<void> down() async {
    try {
      await t.scrollUntilVisible(byTag(tag), 300, scrollable: list(), maxScrolls: 80);
    } catch (_) {}
  }

  if (byTag(tag).evaluate().isEmpty) {
    await down();
    if (byTag(tag).evaluate().isEmpty) {
      // it is above us: go back to the top, then down again
      await t.drag(list(), const Offset(0, 100000), warnIfMissed: false);
      await t.pumpAndSettle();
      await down();
    }
  }
  await Scrollable.ensureVisible(t.element(byTag(tag)), alignment: 0.5);
  await t.pumpAndSettle();
}

Future<void> openFirstBatch(WidgetTester t, {String tab = ''}) async {
  await t.tap(byTag('nav_batches_tab'));
  await t.pumpAndSettle();
  await t.tap(byTag('batches_item_0_card'));
  await t.pumpAndSettle();
  if (tab.isNotEmpty) await openBatchTab(t, tab);
}

/// The batch page has tabs (Overview, Upstream, Readings, Samples, Analysis, Downstream, Report).
Future<void> openBatchTab(WidgetTester t, String tab) async {
  await Scrollable.ensureVisible(t.element(byTag('batch_tab_$tab')));
  await t.tap(byTag('batch_tab_$tab'));
  await t.pumpAndSettle();
}

const qc = ['batch.view', 'qc.verify'];
const lab = ['batch.view', 'sample.manage', 'sample.delete', 'qc.verify', 'report.generate'];
const engineer = ['batch.view', 'batch.create', 'batch.edit_setpoints', 'simulator.run', 'ai.recommend', 'reading.add', 'sample.manage'];

void main() {
  group('pure rules', () {
    test('sample: time and biomass or OD600 are required; comma decimals work; edit sends nulls', () {
      expect(validateSample({'time_h': ''}).error, 'Time (h) is required.');
      expect(validateSample({'time_h': '2'}).error, contains('Enter biomass'));
      expect(validateSample({'time_h': '2', 'biomass_g_l': '900'}).error, contains('between 0 and 500'));
      final ok = validateSample({'time_h': '2', 'biomass_g_l': '3,5', 'substrate_g_l': ''});
      expect(ok.body, {'time_h': 2.0, 'biomass_g_l': 3.5, 'biomass_method': 'DCW'});
      final od = validateSample({'time_h': '2', 'od600': '1.2'});
      expect(od.body!['biomass_method'], 'OD600');
      final edit = validateSample({'time_h': '2', 'biomass_g_l': '3', 'product_g_l': ''}, forEdit: true);
      expect(edit.body!.containsKey('product_g_l'), true);
      expect(edit.body!['product_g_l'], isNull);
    });

    test('batch form: required text, ranges, locked fields left out', () {
      Map<String, String> nums() => {for (final f in [...batchNumFields, ...batchSciFields]) f.key: f.def};
      FormCheck check({String code = 'B1', String name = 'N', String org = 'E. coli', Map<String, String>? n, Set<String> locked = const {}}) =>
          validateBatchForm(code: code, name: name, organism: org, status: 'planned', notes: '', nums: n ?? nums(), locked: locked);
      expect(check(code: ' ').error, 'Batch code is required.');
      expect(check(name: '').error, 'Batch name is required.');
      expect(check(org: '').error, 'Organism is required.');
      expect(check(n: {...nums(), 'target_ph': '15'}).error, contains('Target pH must be between'));
      final ok = check();
      expect(ok.body!['volume_liters'], 500.0);
      final locked = check(locked: {'current_temp', 'current_ph', 'do'});
      expect(locked.body!.containsKey('current_temperature'), false);
      expect(locked.body!.containsKey('target_temperature'), true);
    });

    test('report file name keeps only safe characters', () {
      expect(BatchDetailController.reportFileName('B-100'), 'Ferovia_B-100_report.pdf');
      expect(BatchDetailController.reportFileName('../a b/c'), 'Ferovia_.._a_b_c_report.pdf');
      expect(BatchDetailController.reportFileName('///'), 'Ferovia_batch_report.pdf');
    });
  });

  group('samples', () {
    testWidgets('rows show values and the QC badge; Verify only with qc.verify and only for unverified', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: qc);
      await openFirstBatch(t, tab: 'process');
      await scrollTo(t, 'batch_detail_sample_0_row');
      expect(byTag('batch_detail_sample_1_verified_badge'), findsOneWidget);
      expect(byTag('batch_detail_sample_0_verified_badge'), findsNothing);
      expect(byTag('batch_detail_sample_0_verify_btn'), findsOneWidget);
      expect(byTag('batch_detail_sample_1_verify_btn'), findsNothing);
      expect(find.textContaining('Verified by Q. Analyst'), findsOneWidget);
      // QC cannot add or edit
      expect(byTag('batch_detail_sample_form'), findsNothing);
      await t.tap(byTag('batch_detail_sample_0_verify_btn'));
      await t.pumpAndSettle();
      expect(be.posts('/samples/21/verify/'), hasLength(1));
      expect(byTag('batch_detail_sample_0_verified_badge'), findsOneWidget);
      await close(t);
    });

    testWidgets('a viewer sees samples but no buttons', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: ['batch.view']);
      await openFirstBatch(t, tab: 'process');
      await scrollTo(t, 'batch_detail_sample_0_row');
      expect(byTag('batch_detail_sample_0_verify_btn'), findsNothing);
      expect(byTag('batch_detail_sample_0_edit_btn'), findsNothing);
      expect(byTag('batch_detail_sample_0_delete_btn'), findsNothing);
      expect(byTag('batch_detail_sample_add_btn'), findsNothing);
      await close(t);
    });

    testWidgets('add a sample: bad input refused locally, a good one is sent', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: lab);
      await openFirstBatch(t, tab: 'process');
      await scrollTo(t, 'batch_detail_sample_add_btn');
      await t.enterText(byTag('batch_detail_sample_time_h_input'), '12');
      await scrollTo(t, 'batch_detail_sample_add_btn');
      await t.tap(byTag('batch_detail_sample_add_btn'));
      await t.pumpAndSettle();
      expect(byTag('batch_detail_sample_error_banner'), findsOneWidget); // no biomass or OD600
      expect(be.posts('/samples/'), isEmpty);

      await t.enterText(byTag('batch_detail_sample_biomass_g_l_input'), '5,5');
      await scrollTo(t, 'batch_detail_sample_add_btn');
      await t.tap(byTag('batch_detail_sample_add_btn'));
      await t.pumpAndSettle();
      final sent = be.posts('/samples/');
      expect(sent, hasLength(1));
      expect(sent.single.body, contains('"biomass_g_l":5.5'));
      expect(sent.single.body, contains('"time_h":12.0'));
      await close(t);
    });

    testWidgets('edit prefills the form; delete needs a second tap', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: lab);
      await openFirstBatch(t, tab: 'process');
      await scrollTo(t, 'batch_detail_sample_0_edit_btn');
      await t.tap(byTag('batch_detail_sample_0_edit_btn'));
      await t.pumpAndSettle();
      await scrollTo(t, 'batch_detail_sample_form_title_text');
      expect(find.textContaining('Edit sample at'), findsWidgets);   // says which sample is being edited
      await scrollTo(t, 'batch_detail_sample_cancel_btn');
      await t.tap(byTag('batch_detail_sample_cancel_btn'));
      await t.pumpAndSettle();

      await scrollTo(t, 'batch_detail_sample_0_delete_btn');
      await t.tap(byTag('batch_detail_sample_0_delete_btn'));
      await t.pumpAndSettle();
      expect(find.text('Really delete?'), findsOneWidget);
      expect(be.where((r) => r.method == 'DELETE'), isEmpty);
      await t.tap(byTag('batch_detail_sample_0_delete_btn'));
      await t.pumpAndSettle();
      expect(be.where((r) => r.method == 'DELETE'), hasLength(1));
      await close(t);
    });
  });

  group('report', () {
    testWidgets('downloads the PDF and hands it to the Save dialog with a safe name', (t) async {
      final be = FakeBackend();
      final saver = FakeSaver();
      await boot(t, be, perms: lab, saver: saver);
      await openFirstBatch(t, tab: 'downstream');
      await scrollTo(t, 'batch_detail_report_btn');
      await t.tap(byTag('batch_detail_report_btn'));
      await t.pumpAndSettle();
      expect(saver.saved, ['Ferovia_B-100_report.pdf']);
      expect(saver.data.single.take(4), [37, 80, 68, 70]); // %PDF
      final req = be.requests.firstWhere((r) => r.url.path.endsWith('/report.pdf'));
      expect(req.headers['Accept'], '*/*');
      expect(find.text('Report saved.'), findsOneWidget);
      await close(t);
    });

    testWidgets('a server error and a cancelled save are both reported, nothing is faked', (t) async {
      final be = FakeBackend()..reportFails = true;
      final saver = FakeSaver();
      await boot(t, be, perms: lab, saver: saver);
      await openFirstBatch(t, tab: 'downstream');
      await scrollTo(t, 'batch_detail_report_btn');
      await t.tap(byTag('batch_detail_report_btn'));
      await t.pumpAndSettle();
      expect(find.text('Report generation failed.'), findsOneWidget);
      expect(saver.saved, isEmpty);
      await close(t);

      final be2 = FakeBackend();
      final saver2 = FakeSaver()..cancel = true;
      await boot(t, be2, perms: lab, saver: saver2);
      await openFirstBatch(t, tab: 'downstream');
      await scrollTo(t, 'batch_detail_report_btn');
      await t.tap(byTag('batch_detail_report_btn'));
      await t.pumpAndSettle();
      expect(find.text('Report not saved.'), findsOneWidget);
      await close(t);
    });

    testWidgets('no report button without report.generate', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: qc);
      await openFirstBatch(t, tab: 'downstream');
      expect(byTag('batch_tab_report'), findsNothing); // the old Report tab is gone: its content is a section of Downstream
      expect(byTag('batch_report_section_title_text'), findsNothing); // and that section is hidden without the permission
      expect(byTag('batch_trace_title_text'), findsNothing);
      expect(byTag('batch_detail_report_btn'), findsNothing);
      await close(t);
    });
  });

  group('batch create / edit', () {
    testWidgets('New batch appears only with batch.create; validation, duplicate-code error, then success', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: ['batch.view']);
      await t.tap(byTag('nav_batches_tab'));
      await t.pumpAndSettle();
      expect(byTag('batches_new_btn'), findsNothing);
      await close(t);

      final be2 = FakeBackend();
      await boot(t, be2, perms: [...engineer]);
      await t.tap(byTag('nav_batches_tab'));
      await t.pumpAndSettle();
      await t.tap(byTag('batches_new_btn'));
      await t.pumpAndSettle();
      expect(byTag('batch_form_title_text'), findsOneWidget);

      await scrollTo(t, 'batch_form_save_btn');
      await t.tap(byTag('batch_form_save_btn')); // nothing filled in
      await t.pumpAndSettle();
      expect(find.text('Batch code is required.'), findsOneWidget);
      expect(be2.posts('/api/batches/'), isEmpty);

      await scrollTo(t, 'batch_form_code_input');

      await t.enterText(byTag('batch_form_code_input'), 'DUP');
      await scrollTo(t, 'batch_form_name_input');
      await t.enterText(byTag('batch_form_name_input'), 'Test run');
      await scrollTo(t, 'batch_form_organism_dropdown');
      await t.tap(byTag('batch_form_organism_dropdown'));
      await t.pumpAndSettle();
      await t.tap(find.text('Escherichia coli').last);
      await t.pumpAndSettle();
      await scrollTo(t, 'batch_form_save_btn');
      await t.tap(byTag('batch_form_save_btn'));
      await t.pumpAndSettle();
      expect(find.text('A batch with this code already exists.'), findsOneWidget);

      await scrollTo(t, 'batch_form_code_input');

      await t.enterText(byTag('batch_form_code_input'), 'NEW-1');
      await scrollTo(t, 'batch_form_save_btn');
      await t.tap(byTag('batch_form_save_btn'));
      await t.pumpAndSettle();
      final sent = be2.posts('/api/batches/');
      expect(sent, hasLength(2));
      expect(sent.last.body, contains('"batch_code":"NEW-1"'));
      expect(sent.last.body, contains('"organism_ref":2'));
      expect(sent.last.body, contains('"status":"planned"'));
      expect(byTag('batches_title_text'), findsOneWidget); // back on the list
      await close(t);
    });

    testWidgets('Edit batch needs batch.edit_setpoints; locked measurement fields are disabled and not sent', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: ['batch.view', 'batch.edit_setpoints']);
      await openFirstBatch(t);
      await scrollTo(t, 'batch_detail_edit_btn');
      await t.tap(byTag('batch_detail_edit_btn'));
      await t.pumpAndSettle();
      expect(find.text('Edit batch'), findsOneWidget);
      expect(t.widget<TextField>(byTag('batch_form_current_temp_input')).enabled, false);
      expect(t.widget<TextField>(byTag('batch_form_code_input')).enabled, false);
      expect(t.widget<TextField>(byTag('batch_form_target_temp_input')).enabled, true);
      await scrollTo(t, 'batch_form_target_temp_input');
      await t.enterText(byTag('batch_form_target_temp_input'), '31');
      await scrollTo(t, 'batch_form_save_btn');
      await t.tap(byTag('batch_form_save_btn'));
      await t.pumpAndSettle();
      final patch = be.where((r) => r.method == 'PATCH' && r.url.path.endsWith('/api/batches/1/')).single;
      expect(patch.body, contains('"target_temperature":31.0'));
      expect(patch.body, isNot(contains('current_temperature')));
      expect(patch.body, isNot(contains('batch_code')));
      await close(t);

      final be2 = FakeBackend();
      await boot(t, be2, perms: ['batch.view']);
      await openFirstBatch(t);
      expect(byTag('batch_detail_edit_btn'), findsNothing);
      await close(t);
    });
  });

  group('simulator', () {
    testWidgets('the Analysis tab exists only with simulator.run or ai.recommend; the simulator is filled in from the batch and runs', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: ['batch.view']);
      expect(byTag('nav_digital_twin_tab'), findsNothing); // no separate Simulator tab any more
      await openFirstBatch(t);
      expect(byTag('batch_tab_analysis'), findsNothing);
      await close(t);

      final be2 = FakeBackend();
      await boot(t, be2, perms: engineer);
      expect(byTag('nav_digital_twin_tab'), findsNothing);
      await openFirstBatch(t, tab: 'analysis');
      expect(byTag('analysis_context_card'), findsOneWidget);
      // organism preset for the kinetics, this batch's own first sample for S0 and X0
      await scrollTo(t, 'twin_mu_max_input');
      expect(t.widget<TextField>(byTag('twin_mu_max_input')).controller!.text, '0.4');
      await scrollTo(t, 'twin_s0_input');
      expect(t.widget<TextField>(byTag('twin_s0_input')).controller!.text, '25');
      await scrollTo(t, 'twin_x0_input');
      expect(t.widget<TextField>(byTag('twin_x0_input')).controller!.text, '1');
      await scrollTo(t, 'twin_run_btn');
      await t.tap(byTag('twin_run_btn'));
      await t.pumpAndSettle();
      final sent = be2.posts('/simulate/').single.body;
      expect(sent, contains('"mu_opt":0.4'));
      expect(sent, contains('"s0":25.0'));
      await scrollTo(t, 'twin_titre_card');
      expect(find.text('7.00'), findsOneWidget);
      await close(t);
    });

    test('simulator form rules: dt not above duration, number checks', () {
      Map<String, String> v() => {'mu_max': '0.45', 'ks': '2.5', 'y_xs': '0.5', 'y_px': '0.35', 'x0': '1', 's0': '25', 'p0': '0', 'duration': '24', 'dt': '0.5'};
      expect(TwinControllerHelper.build(v()).$2, isNull);
      expect(TwinControllerHelper.build({...v(), 'duration': '2', 'dt': '4'}).$2, contains('dt must not exceed'));
      expect(TwinControllerHelper.build({...v(), 'mu_max': 'x'}).$2, contains('must be a number'));
      expect(TwinControllerHelper.build({...v(), 'duration': '500', 'dt': '0.05'}).$2, contains('Too many'));
    });
  });

  group('AFIE and AI advice', () {
    testWidgets('AFIE and AI advice are filled in from the batch; findings show with severity, the AI advice with its risk', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: engineer);
      await openFirstBatch(t, tab: 'analysis');
      // latest reading of B-100 (31 C, pH 5.7, DO 50 at 2 h) and the batch's own setpoints
      expect(t.widget<TextField>(byTag('afie_current_temperature_input')).controller!.text, '31');
      expect(t.widget<TextField>(byTag('afie_target_temperature_input')).controller!.text, '30');
      expect(t.widget<TextField>(byTag('afie_elapsed_hours_input')).controller!.text, '2');
      await t.enterText(byTag('afie_current_temperature_input'), '36');
      await scrollTo(t, 'afie_evaluate_btn');
      await t.tap(byTag('afie_evaluate_btn'));
      await t.pumpAndSettle();
      expect(byTag('afie_result_card'), findsOneWidget);
      expect(byTag('afie_finding_0_card'), findsOneWidget);
      expect(find.text('Temperature too high'), findsOneWidget);

      // no organism to choose: it is the batch's own
      await scrollTo(t, 'afie_ai_btn');
      await t.tap(byTag('afie_ai_btn'));
      await t.pumpAndSettle();
      expect(be.posts('/ai/recommend/').single.body, contains('Saccharomyces cerevisiae'));
      expect(byTag('afie_ai_risk_chip'), findsOneWidget);
      expect(find.text('MEDIUM RISK'), findsOneWidget);
      expect(find.textContaining('Lower the temperature'), findsOneWidget);
      await close(t);
    });

    testWidgets('the ML prediction uses the batch and shows the predicted titre, its spread and the anomaly check', (t) async {
      final be = FakeBackend();
      await boot(t, be, perms: engineer);
      await openFirstBatch(t, tab: 'analysis');
      await scrollTo(t, 'analysis_ml_btn');
      await t.tap(byTag('analysis_ml_btn'));
      await t.pumpAndSettle();
      expect(be.posts('/ml/predict/').single.body, contains('"batch_id":1'));
      expect(find.textContaining('Predicted titre: 41.2 g/L (38.0 to 44.1)'), findsOneWidget);
      expect(find.textContaining('nothing unusual'), findsOneWidget);
      await close(t);
    });
  });
}
