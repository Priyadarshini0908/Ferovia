import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../api/api_client.dart';
import '../api/csv_picker.dart';
import '../models/lifecycle.dart';
import '../models/batch.dart';
import '../policy/role_policy.dart';
import '../state/auth_controller.dart';
import '../state/batch_detail_controller.dart';
import '../state/samples_logic.dart';
import '../state/sync_controller.dart';
import '../theme.dart';
import '../widgets/charts.dart';
import '../widgets/common.dart';
import '../widgets/samples_section.dart';
import 'batch/analysis_tab.dart';
import 'batch/downstream_tab.dart';
import 'batch/process_tab.dart';
import 'batch/stepper_card.dart';
import 'batch/upstream_tab.dart';
import 'batch_form_screen.dart';

/// Opens a batch. A pushed page is not below the home screen's providers, so the sync controller is handed over here.
Future<void> openBatch(BuildContext context, int batchId) {
  final sync = context.read<SyncController>();
  return Navigator.of(context).push(MaterialPageRoute(
    builder: (_) => ChangeNotifierProvider<SyncController>.value(value: sync, child: BatchDetailScreen(batchId: batchId)),
  ));
}

class BatchDetailScreen extends StatelessWidget {
  final int batchId;
  const BatchDetailScreen({super.key, required this.batchId});

  @override
  Widget build(BuildContext context) {
    return ChangeNotifierProvider(
      create: (c) => BatchDetailController(c.read<ApiClient>(), batchId)..load(),
      child: const _DetailBody(),
    );
  }
}

class _DetailBody extends StatefulWidget {
  const _DetailBody();
  @override
  State<_DetailBody> createState() => _DetailBodyState();
}

class _DetailBodyState extends State<_DetailBody> {
  late final SyncController _sync;
  final _vals = {for (final k in ['time_h', 'temperature_c', 'ph', 'do_pct']) k: TextEditingController()};

  @override
  void initState() {
    super.initState();
    _sync = context.read<SyncController>()..addOnChange(_onSync);
  }

  void _onSync() {
    if (mounted) context.read<BatchDetailController>().load();
  }

  @override
  void dispose() {
    _sync.removeOnChange(_onSync);
    for (final c in _vals.values) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _addReading() async {
    final c = context.read<BatchDetailController>();
    final ok = await c.addReading({for (final e in _vals.entries) e.key: e.value.text});
    if (ok && mounted) {
      for (final t in _vals.values) {
        t.clear();
      }
      showMessage(context, 'Reading added.');
    }
  }

  Future<void> _importCsv() async {
    final c = context.read<BatchDetailController>();
    final picked = await context.read<CsvPicker>().pick();
    if (picked == null) return;
    try {
      final n = await c.importReadingsCsv(picked.bytes, picked.name);
      if (mounted) showMessage(context, 'Imported $n reading${n == 1 ? '' : 's'}.');
    } on ApiException catch (e) {
      if (mounted) showMessage(context, e.message, error: true);
    }
  }

  /// Reopening a finished batch: say what will happen, ask for a short reason, then send it (the server stores it with the activity record).
  Future<void> _reopen(String to) async {
    final c = context.read<BatchDetailController>();
    final reason = TextEditingController();
    String? err;
    final what = to == 'completed'
        ? 'The batch goes back to Completed; the downstream work for it stops until it is started again.'
        : 'The batch returns to Running and its frozen KPIs unfreeze (they are recalculated from the live data). New readings and samples can be added again.';
    final why = await showDialog<String>(
      context: context,
      builder: (d) => StatefulBuilder(
        builder: (d, setS) => AlertDialog(
          key: const Key('batch_detail_reopen_dialog'),
          title: Text('Reopen ${c.batch?.batchCode ?? 'this batch'}?'),
          content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
            tagged('batch_detail_reopen_text', Text('$what The reopening is recorded with your name, the time and the reason.'), label: what),
            const SizedBox(height: 12),
            FeroviaTextField(controller: reason, label: 'Why is it being reopened? (required)', tag: 'batch_detail_reopen_reason_input'),
            if (err != null) Padding(padding: const EdgeInsets.only(top: 6), child: tagged('batch_detail_reopen_error_text', Text(err!, style: const TextStyle(color: statusCritical, fontSize: 12.5)), label: err)),
          ]),
          actions: [
            TextButton(key: const Key('batch_detail_reopen_cancel_btn'), onPressed: () => Navigator.pop(d), child: const Text('Cancel')),
            TextButton(
              key: const Key('batch_detail_reopen_confirm_btn'),
              onPressed: () {
                final t = reason.text.trim();
                if (t.length < 3) {
                  setS(() => err = 'Say why the batch is being reopened (a few words).');
                  return;
                }
                Navigator.pop(d, t);
              },
              child: const Text('Reopen batch'),
            ),
          ],
        ),
      ),
    );
    if (why == null || !mounted) return;
    final e = await c.setStatus(to, reason: why);
    if (mounted) showMessage(context, e ?? 'Status is now $to.', error: e != null);
  }

  Future<void> _setStatus(String status, {bool confirm = false}) async {
    final c = context.read<BatchDetailController>();
    if (confirm) {
      final ok = await showDialog<bool>(
        context: context,
        builder: (d) => AlertDialog(
          key: const Key('batch_detail_abort_dialog'),
          title: const Text('Abort this batch?'),
          content: const Text('An aborted batch cannot be started again.'),
          actions: [
            TextButton(key: const Key('batch_detail_abort_cancel_btn'), onPressed: () => Navigator.pop(d, false), child: const Text('Cancel')),
            TextButton(
                key: const Key('batch_detail_abort_confirm_btn'),
                onPressed: () => Navigator.pop(d, true),
                child: const Text('Abort batch', style: TextStyle(color: statusCritical))),
          ],
        ),
      );
      if (ok != true) return;
    }
    final err = await c.setStatus(status);
    if (mounted) showMessage(context, err ?? 'Status is now $status.', error: err != null);
  }

  Future<void> _edit() async {
    final c = context.read<BatchDetailController>();
    final saved = await Navigator.of(context).push<Batch>(MaterialPageRoute(builder: (_) => BatchFormScreen(batch: c.batch)));
    if (saved != null && mounted) c.load();
  }

  Widget _page(BatchDetailController c, List<Widget> children) {
    final fx = context.fx;
    return RefreshIndicator(
      color: fx.accent,
      backgroundColor: fx.surface,
      onRefresh: c.load,
      child: ListView(physics: const AlwaysScrollableScrollPhysics(), padding: const EdgeInsets.fromLTRB(16, 8, 16, 32), children: children),
    );
  }

  @override
  Widget build(BuildContext context) {
    final c = context.watch<BatchDetailController>();
    final perms = context.watch<AuthController>().permissions;
    final fx = context.fx;
    final b = c.batch;
    final appBar = AppBar(
      leading: tagged('batch_detail_back_btn', BackButton(onPressed: () => Navigator.of(context).maybePop())),
      title: tagged('batch_detail_code_text', Text(b?.batchCode ?? 'Batch')),
      actions: const [ThemeToggle()],
    );
    if (b == null) {
      return Scaffold(
        appBar: appBar,
        body: RefreshIndicator(
          color: fx.accent,
          backgroundColor: fx.surface,
          onRefresh: c.load,
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 32),
            children: [LoadState(loading: c.loading, error: c.error, prefix: 'batch_detail', onRetry: c.load)],
          ),
        ),
      );
    }
    // Tabs without a permission are not shown at all.
    // Four tabs, in the order the batch record is made: Overview, Process (upstream, readings, samples), Analysis, Downstream (steps,
    // QC and release, report, traceability). Nothing was removed; the Report and Traceability section keeps its permission.
    final tabs = <(String, String, Widget)>[
      ('overview', 'Overview', _page(c, _overview(c, b, perms))),
      ('process', b.isFrozen ? 'Process record' : 'Process', _process(c, b, perms)),
      if (RolePolicy.canSimulate(perms) || RolePolicy.canUseAfieAndAi(perms)) ('analysis', 'Analysis', const AnalysisTab()),
      ('downstream', 'Downstream', DownstreamTab(perms: perms)),
    ];
    return DefaultTabController(
      length: tabs.length,
      child: Scaffold(
        appBar: AppBar(
          leading: appBar.leading,
          title: appBar.title,
          actions: appBar.actions,
          bottom: TabBar(
            // four short tabs share the width: no sideways scrolling, even at 320 px
            labelPadding: const EdgeInsets.symmetric(horizontal: 2),
            labelStyle: const TextStyle(fontSize: 13.5, fontWeight: FontWeight.w600),
            unselectedLabelStyle: const TextStyle(fontSize: 13.5, fontWeight: FontWeight.w500),
            // the label shrinks to fit rather than being cut off, even at 320 px
            tabs: [for (final t in tabs) Tab(key: Key('batch_tab_${t.$1}'), child: FittedBox(fit: BoxFit.scaleDown, child: Text(t.$2)))],
          ),
        ),
        body: TabBarView(physics: const NeverScrollableScrollPhysics(), children: [for (final t in tabs) t.$3]),
      ),
    );
  }

  List<Widget> _overview(BatchDetailController c, Batch b, Set<String> perms) {
    final fx = context.fx;
    return [
      LifecycleStepper(lifecycle: c.lifecycle, status: b.status),
      const SizedBox(height: 12),
      _Header(batch: b),
      if (b.isFrozen) _FrozenBanner(batch: b, perms: perms, tag: 'overview_frozen_record_text'),
      if (b.reopened != null)
        Padding(
          padding: const EdgeInsets.only(top: 8),
          child: tagged('batch_reopened_text', Text('Reopened by ${b.reopened!.by}${b.reopened!.at == null ? '' : ' on ${b.reopened!.at!.toString().substring(0, 16)}'}: ${b.reopened!.reason}', style: TextStyle(color: fx.textMuted, fontSize: 12.5)),
              label: 'Reopened by ${b.reopened!.by}: ${b.reopened!.reason}'),
        ),
      const SizedBox(height: 14),
      _ParamGrid(batch: b),
      if (c.kpis != null) ...[const SectionTitle('Yield and quality', 'batch_detail_kpi_title_text'), _KpiPanel(k: c.kpis!, note: yieldDataNote(c.samples, c.kpis!), onShowSamples: c.focusSamples)],
      const SectionTitle('Open alerts', 'batch_detail_alerts_title_text'),
      if (c.alerts.isEmpty)
        const EmptyState(icon: Icons.verified_outlined, message: 'No open alerts for this batch.', tag: 'batch_detail_alerts_empty')
      else
        for (final a in c.alerts)
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: AppCard(
              accent: severityColor(a.severity),
              tag: 'batch_detail_alert_${a.id}_card',
              label: a.title,
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  Expanded(child: Text(a.title, style: const TextStyle(fontWeight: FontWeight.w600))),
                  PillChip(a.severity.toUpperCase(), color: severityColor(a.severity)),
                ]),
                if (a.message.isNotEmpty) Padding(padding: const EdgeInsets.only(top: 4), child: Text(a.message, style: TextStyle(fontSize: 13, color: fx.textSecondary))),
                if (a.occurrences > 1) tagged('batch_detail_alert_${a.id}_count_text', Text('seen ${a.occurrences}×', style: TextStyle(fontSize: 12, color: fx.textMuted))),
              ]),
            ),
          ),
      _Actions(batch: b, perms: perms, lifecycle: c.lifecycle, busy: c.busy, onStatus: _setStatus, onReopen: _reopen, onEdit: _edit),
    ];
  }

  List<Widget> _readings(BatchDetailController c, Batch b, Set<String> perms) => [
        _Charts(readings: c.readings),
        if (RolePolicy.canAddReadings(perms, b.status))
          if (RolePolicy.isAborted(b.status))
            Padding(padding: const EdgeInsets.only(top: 14), child: LegendText(RolePolicy.runNote(b.status, 'readings')!, tag: 'batch_detail_reading_not_started_text'))
          else
            _ReadingForm(vals: _vals, onAdd: _addReading, onImport: _importCsv, ctrl: c, note: RolePolicy.runNote(b.status, 'readings')),
      ];

  /// Process tab: upstream preparation, then the readings of the run, then the lab samples.
  Widget _process(BatchDetailController c, Batch b, Set<String> perms) {
    final u = c.upstream;
    final nr = c.readings.length, ns = c.samples.length;
    return ProcessTab(
      onRefresh: c.load,
      banner: b.isFrozen ? _FrozenBanner(batch: b, perms: perms, tag: 'process_frozen_record_text') : null,
      stages: [
        ProcessStage(
          key: 'upstream',
          title: 'Upstream preparation',
          short: 'Upstream',
          when: 'Before the run: media, sterilisation, seed, calibration, strain',
          summary: u == null ? 'Not available' : (u.ready ? 'Checklist complete' : 'Checklist incomplete'),
          tone: u == null ? null : (u.ready ? statusSuccess : statusWarning),
          children: UpstreamTab(perms: perms).children(context),
        ),
        ProcessStage(
          key: 'readings',
          title: 'Readings',
          short: 'Readings',
          when: 'During the run: online temperature, pH and dissolved oxygen',
          summary: nr == 0 ? 'No readings yet' : '$nr reading${nr == 1 ? '' : 's'}',
          children: _readings(c, b, perms),
        ),
        ProcessStage(
          key: 'samples',
          title: 'Samples',
          short: 'Samples',
          when: 'Lab results: biomass, substrate and product, then QC',
          summary: ns == 0 ? 'No samples yet' : '$ns sample${ns == 1 ? '' : 's'}',
          children: [SamplesSection(ctrl: c, perms: perms, status: b.status)],
        ),
      ],
    );
  }
}

/// A Completed, Downstream or Released batch is a frozen record: say so, and say why nothing can be added.
class _FrozenBanner extends StatelessWidget {
  final Batch batch;
  final Set<String> perms;
  final String tag;
  const _FrozenBanner({required this.batch, required this.perms, required this.tag});
  @override
  Widget build(BuildContext context) {
    final s = batch.status.toLowerCase();
    final word = s == 'completed' ? 'Completed' : s == 'downstream' ? 'in Downstream' : 'Released';
    final tail = s == 'released' ? ' and final.' : (perms.contains('batch.reopen') ? '; reopen the batch to change them.' : '; an Admin can reopen it to change them.');
    final text = 'This batch is $word. Its readings, samples and KPIs are read-only$tail';
    return Padding(
      padding: const EdgeInsets.only(top: 10),
      child: AppCard(
        tag: tag,
        label: 'Frozen batch record. $text',
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Icon(Icons.lock_outline, size: 18, color: context.fx.textMuted),
          const SizedBox(width: 8),
          Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Text('Frozen batch record', style: TextStyle(fontWeight: FontWeight.w700)),
            Text(text, style: TextStyle(color: context.fx.textMuted, fontSize: 12.5)),
          ])),
        ]),
      ),
    );
  }
}

class _Header extends StatelessWidget {
  final Batch batch;
  const _Header({required this.batch});
  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    final col = statusColor(batch.status);
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(24),
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [col.withValues(alpha: fx.dark ? 0.40 : 0.22), fx.surface],
        ),
        border: Border.all(color: col.withValues(alpha: 0.5)),
        boxShadow: [BoxShadow(color: fx.shadow, blurRadius: 20, offset: const Offset(0, 8))],
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Expanded(child: tagged('batch_detail_name_text', Text(batch.name, style: Theme.of(context).textTheme.titleLarge))),
          StatusChip(batch.status, tag: 'batch_detail_status_text'),
        ]),
        const SizedBox(height: 6),
        tagged('batch_detail_organism_text', Text('Organism: ${batch.organism}', style: TextStyle(color: fx.textSecondary))),
        if (batch.substrateName.isNotEmpty) Text('Substrate: ${batch.substrateName}', style: TextStyle(color: fx.textSecondary, fontSize: 13)),
        if (batch.phase != null && batch.phase!.isNotEmpty)
          tagged('batch_detail_phase_text', Text('Phase: ${phaseLabel(batch.phase!)}', style: TextStyle(color: fx.textMuted, fontSize: 12))),
        if (batch.notes.isNotEmpty)
          tagged('batch_detail_notes_text', Padding(padding: const EdgeInsets.only(top: 6), child: Text(batch.notes, style: TextStyle(color: fx.textMuted, fontSize: 12)))),
      ]),
    );
  }
}

/// Current vs target tiles: green when close, amber a bit off, red far off.
class _ParamGrid extends StatelessWidget {
  final Batch batch;
  const _ParamGrid({required this.batch});

  static Color _tone(double diff, double warn, double bad) => diff >= bad ? statusCritical : diff >= warn ? statusWarning : statusSuccess;

  @override
  Widget build(BuildContext context) {
    final b = batch;
    final ns = b.notStarted;   // setpoints only: nobody has measured anything yet
    const notStartedText = 'Not started';
    final t = _tone((b.currentTemperature - b.targetTemperature).abs(), 0.5, 1.5);
    final p = _tone((b.currentPh - b.targetPh).abs(), 0.2, 0.5);
    final doTone = b.dissolvedOxygen >= 30 ? statusSuccess : b.dissolvedOxygen >= 15 ? statusWarning : statusCritical;
    Widget tile(String tag, String label, String value, String sub, Color color, IconData icon) => tagged(
            tag,
            Container(
              padding: const EdgeInsets.all(12),
              decoration: context.fx.card(accent: color),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  Icon(icon, size: 16, color: color),
                  const SizedBox(width: 6),
                  Expanded(child: Text(label, maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 11, color: context.fx.textSecondary))),
                ]),
                const SizedBox(height: 6),
                // one line, shrinks instead of wrapping ("23.0 g/L" used to break in two)
                FittedBox(
                  fit: BoxFit.scaleDown,
                  alignment: Alignment.centerLeft,
                  child: Text(value, maxLines: 1, softWrap: false, style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700, color: context.fx.text)),
                ),
                Text(sub, maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 11, color: context.fx.textMuted)),
              ]),
            ),
            label: '$label $value $sub',
            container: true,
          );
    final tiles = <Widget>[
        tile('batch_detail_temp_text', 'Temperature', ns ? notStartedText : '${b.currentTemperature.toStringAsFixed(1)} °C', 'target ${b.targetTemperature.toStringAsFixed(1)}', ns ? skySecondary : t, Icons.thermostat),
        tile('batch_detail_ph_text', 'pH', ns ? notStartedText : b.currentPh.toStringAsFixed(2), 'target ${b.targetPh.toStringAsFixed(2)}', ns ? skySecondary : p, Icons.water_drop_outlined),
        tile('batch_detail_do_text', 'Dissolved oxygen', ns ? notStartedText : '${b.dissolvedOxygen.toStringAsFixed(0)} %', 'oxygen', ns ? skySecondary : doTone, Icons.bubble_chart_outlined),
        tile('batch_detail_volume_text', 'Volume', '${b.volumeLiters.toStringAsFixed(0)} L', 'working volume', skySecondary, Icons.science_outlined),
        tile('batch_detail_metrics_text', 'Biomass', ns ? notStartedText : '${b.biomassConcentration.toStringAsFixed(1)} g/L', ns ? 'after inoculation' : 'substrate ${b.substrateConcentration.toStringAsFixed(1)}', violetAccent, Icons.grass),
        tile('batch_detail_science_text', 'Product', ns ? notStartedText : '${b.productYield.toStringAsFixed(1)} g/L', 'yield', amberAccent, Icons.local_drink_outlined),
    ];
    // Narrow (phone portrait): 2 per row so a tile is wide enough for its text. Wide (landscape/tablet): 3 per row.
    return LayoutBuilder(builder: (context, box) {
      final perRow = box.maxWidth >= 520 ? 3 : 2;
      const gap = 10.0;
      final w = (box.maxWidth - gap * (perRow - 1)) / perRow;
      return Wrap(spacing: gap, runSpacing: gap, children: [for (final t in tiles) SizedBox(width: w, child: t)]);
    });
  }
}

class _KpiPanel extends StatelessWidget {
  final BatchKpis k;
  final String? note;
  final void Function(List<double> times) onShowSamples;
  const _KpiPanel({required this.k, this.note, required this.onShowSamples});
  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    // A blank yield is explained ("check data") instead of a bare dash when we know why.
    String yieldCell(double? v, int digits) => v == null && note != null ? 'check data' : fmt(v, digits);
    final rows = <(String, String)>[
      ('Titre (g/L)', fmt(k.titre, 2)),
      ('Yp/s (g/g)', yieldCell(k.ypS, 3)),
      ('Yx/s (g/g)', yieldCell(k.yxS, 3)),
      ('Productivity (g/L/h)', fmt(k.productivity, 3)),
      ('% of theoretical', yieldCell(k.pctOfTheoretical, 1)),
      ('Time in spec (%)', fmt(k.pctInSpec, 1)),
      ('Max µ (1/h)', fmt(k.maxMu, 3)),
      ('Doubling time (h)', fmt(k.doublingTimeH, 2)),
    ];
    return AppCard(
      tag: 'batch_detail_kpi_panel',
      label: 'Batch KPIs',
      child: Column(children: [
        if (k.checkData)
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: tagged(
              'batch_detail_check_data_banner',
              Container(
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(color: statusWarning.withValues(alpha: 0.14), borderRadius: BorderRadius.circular(12), border: Border.all(color: statusWarning)),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    const Icon(Icons.warning_amber_rounded, color: statusWarning, size: 18),
                    const SizedBox(width: 8),
                    Expanded(child: Text(k.checkDataReasons.isEmpty ? 'Check the data: some values look inconsistent.' : k.checkDataReasons.first, style: const TextStyle(fontSize: 12, color: statusWarning))),
                  ]),
                  if (k.checkDataTimes.isNotEmpty)
                    SecondaryButton(
                      text: 'Open the samples at t = ${k.checkDataTimes.map((t) => t.toStringAsFixed(t == t.roundToDouble() ? 0 : 1)).join(' h and t = ')} h',
                      tag: 'batch_detail_check_data_link_btn',
                      icon: Icons.open_in_new,
                      onPressed: () {
                        onShowSamples(k.checkDataTimes);
                        DefaultTabController.of(context).animateTo(1);   // Process, where the samples are
                      },
                    ),
                ]),
              ),
            ),
          ),
        if (note != null && !k.checkData)
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: tagged(
              'batch_detail_yield_note',
              Container(
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(color: statusWarning.withValues(alpha: 0.14), borderRadius: BorderRadius.circular(12), border: Border.all(color: statusWarning)),
                child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  const Icon(Icons.warning_amber_rounded, color: statusWarning, size: 18),
                  const SizedBox(width: 8),
                  Expanded(child: Text(note!, style: const TextStyle(fontSize: 12, color: statusWarning))),
                ]),
              ),
              label: note!,
            ),
          ),
        Wrap(runSpacing: 10, children: [
          for (final r in rows)
            FractionallySizedBox(
              widthFactor: 0.5,
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(r.$1, style: TextStyle(fontSize: 11, color: fx.textMuted)),
                Text(r.$2, maxLines: 1, overflow: TextOverflow.ellipsis,
                    style: r.$2 == 'check data'
                        ? const TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: statusWarning)
                        : TextStyle(fontSize: 17, fontWeight: FontWeight.w600, color: fx.text)),
              ]),
            ),
        ]),
        if (k.frozen) Padding(padding: const EdgeInsets.only(top: 10), child: Row(children: [Icon(Icons.lock_outline, size: 14, color: fx.textMuted), const SizedBox(width: 4), Text('Final values (batch completed)', style: TextStyle(fontSize: 11, color: fx.textMuted))])),
      ]),
    );
  }
}

class _Charts extends StatelessWidget {
  final List<Reading> readings;
  const _Charts({required this.readings});
  @override
  Widget build(BuildContext context) {
    if (readings.isEmpty) {
      return const EmptyState(
        icon: Icons.show_chart,
        message: 'No readings yet.',
        hint: 'Add a reading or import a CSV file and the charts will appear.',
        tag: 'batch_detail_readings_empty',
      );
    }
    List<FlSpot> s(double Function(Reading) f) => [for (final r in readings) FlSpot(r.timeH, f(r))];
    return Column(children: [
      FeroviaXYChart(tag: 'batch_detail_temp_chart', names: const ['Temperature °C'], colors: const [coralAccent], series: [s((r) => r.temperatureC)]),
      const SizedBox(height: 10),
      FeroviaXYChart(tag: 'batch_detail_ph_chart', names: const ['pH'], colors: const [violetAccent], series: [s((r) => r.ph)]),
      const SizedBox(height: 10),
      FeroviaXYChart(tag: 'batch_detail_do_chart', names: const ['Dissolved oxygen %'], colors: const [tealPrimary], series: [s((r) => r.doPct)]),
      const SizedBox(height: 4),
      LegendText('${readings.length} reading${readings.length == 1 ? '' : 's'} · time in hours', tag: 'batch_detail_readings_count_text'),
    ]);
  }
}

class _ReadingForm extends StatelessWidget {
  final Map<String, TextEditingController> vals;
  final VoidCallback onAdd, onImport;
  final BatchDetailController ctrl;
  final String? note;   // set (batch not started): the form is shown disabled, with this line
  const _ReadingForm({required this.vals, required this.onAdd, required this.onImport, required this.ctrl, this.note});

  @override
  Widget build(BuildContext context) {
    const labels = {'time_h': 'Time (h)', 'temperature_c': 'Temperature (°C)', 'ph': 'pH', 'do_pct': 'Dissolved oxygen (%)'};
    return Padding(
      padding: const EdgeInsets.only(top: 14),
      child: AppCard(
        tag: 'batch_detail_reading_form',
        label: 'Add a reading',
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text('Add a reading', style: Theme.of(context).textTheme.titleMedium),
          if (note != null) ...[const SizedBox(height: 6), LegendText(note!, tag: 'batch_detail_reading_not_started_text')],
          // not started: the inputs and buttons are shown but cannot be used
          IgnorePointer(ignoring: note != null, child: Opacity(opacity: note != null ? 0.55 : 1, child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          const SizedBox(height: 10),
          if (ctrl.readingError != null) ...[ErrorBanner(ctrl.readingError!, tag: 'batch_detail_reading_error_banner'), const SizedBox(height: 10)],
          for (final e in labels.entries) ...[
            FeroviaTextField(
              controller: vals[e.key]!,
              label: e.value,
              tag: 'batch_detail_reading_${e.key}_input',
              keyboardType: const TextInputType.numberWithOptions(decimal: true, signed: true),
            ),
            const SizedBox(height: 10),
          ],
          PrimaryButton(text: 'Add reading', tag: 'batch_detail_reading_add_btn', icon: Icons.add, loading: ctrl.busy, onPressed: onAdd),
          const SizedBox(height: 10),
          SecondaryButton(text: 'Import CSV', tag: 'batch_detail_reading_import_btn', icon: Icons.upload_file, onPressed: ctrl.busy ? null : onImport),
          const SizedBox(height: 6),
          const LegendText('CSV columns: time_h, temperature_c, ph, do_pct (all rows are checked first; one bad row rejects the file).', tag: 'batch_detail_reading_csv_hint'),
          ]))),
        ]),
      ),
    );
  }
}

class _Actions extends StatelessWidget {
  final Batch batch;
  final Set<String> perms;
  final Lifecycle? lifecycle;
  final bool busy;
  final Future<void> Function(String status, {bool confirm}) onStatus;
  final Future<void> Function(String to) onReopen;
  final VoidCallback onEdit;
  const _Actions({required this.batch, required this.perms, required this.lifecycle, required this.busy, required this.onStatus, required this.onReopen, required this.onEdit});

  @override
  Widget build(BuildContext context) {
    final s = batch.status;
    // What the server says blocks a step (for example missing upstream records) is shown instead of letting the user hit an error.
    List<String> blocked(String to) => lifecycle?.to(to)?.blockedBy ?? const [];
    final startBlock = s == 'paused' ? const <String>[] : blocked('active');
    final prepBlock = blocked('prepared');
    final buttons = <Widget>[
      if (RolePolicy.canEditBatch(perms) && !RolePolicy.isLocked(s))
        SecondaryButton(text: 'Edit batch', tag: 'batch_detail_edit_btn', icon: Icons.edit_outlined, onPressed: onEdit),
      if (RolePolicy.canPrepare(perms, s))
        SecondaryButton(text: 'Mark prepared', tag: 'batch_detail_prepare_btn', icon: Icons.fact_check_outlined, onPressed: busy || prepBlock.isNotEmpty ? null : () => onStatus('prepared')),
      if (RolePolicy.canStart(perms, s))
        SecondaryButton(text: s == 'paused' ? 'Resume' : 'Start', tag: 'batch_detail_start_btn', icon: Icons.play_arrow, onPressed: busy || startBlock.isNotEmpty ? null : () => onStatus('active')),
      if (RolePolicy.canPause(perms, s))
        SecondaryButton(text: 'Pause', tag: 'batch_detail_pause_btn', icon: Icons.pause, onPressed: busy ? null : () => onStatus('paused')),
      if (RolePolicy.canComplete(perms, s))
        SecondaryButton(text: 'Complete', tag: 'batch_detail_complete_btn', icon: Icons.check_circle_outline, onPressed: busy ? null : () => onStatus('completed')),
      if (RolePolicy.canStartDownstream(perms, s))
        SecondaryButton(text: 'Start downstream', tag: 'batch_detail_downstream_btn', icon: Icons.filter_alt_outlined, onPressed: busy ? null : () => onStatus('downstream')),
      if (RolePolicy.canReopen(perms, s))
        SecondaryButton(
            text: s == 'downstream' ? 'Back to completed' : 'Reopen',
            tag: 'batch_detail_reopen_btn',
            icon: Icons.lock_open,
            onPressed: busy ? null : () => onReopen(s == 'downstream' ? 'completed' : 'active')),
      if (RolePolicy.canAbort(perms, s))
        SecondaryButton(text: 'Abort', tag: 'batch_detail_abort_btn', icon: Icons.cancel_outlined, color: statusCritical, onPressed: busy ? null : () => onStatus('aborted', confirm: true)),
    ];
    final notes = <Widget>[
      if ((RolePolicy.canStart(perms, s) && startBlock.isNotEmpty) || (RolePolicy.canPrepare(perms, s) && prepBlock.isNotEmpty))
        Padding(
          padding: const EdgeInsets.only(bottom: 10),
          child: AppCard(
            accent: statusWarning,
            tag: 'batch_detail_start_blocked_card',
            label: 'Cannot start yet: ${(startBlock.isNotEmpty ? startBlock : prepBlock).join('; ')}',
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Row(children: [Icon(Icons.pending_actions, color: statusWarning, size: 18), SizedBox(width: 8), Text('Cannot start yet', style: TextStyle(fontWeight: FontWeight.w700))]),
              for (final r in (startBlock.isNotEmpty ? startBlock : prepBlock)) Padding(padding: const EdgeInsets.only(top: 4), child: Text('• $r', style: const TextStyle(fontSize: 13))),
              const SizedBox(height: 4),
              const Text('Record these in the Upstream preparation section of the Process tab.', style: TextStyle(fontSize: 12)),
            ]),
          ),
        ),
    ];
    if (buttons.isEmpty && notes.isEmpty) return const SizedBox.shrink();
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      const SectionTitle('Actions', 'batch_detail_actions_title_text'),
      ...notes,
      for (final b in buttons) Padding(padding: const EdgeInsets.only(bottom: 10), child: b),
    ]);
  }
}
