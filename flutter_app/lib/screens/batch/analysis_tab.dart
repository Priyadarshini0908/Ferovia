import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../api/api_client.dart';
import '../../models/batch.dart';
import '../../models/phase3.dart';
import '../../state/advice_controller.dart';
import '../../state/batch_detail_controller.dart';
import '../../state/twin_controller.dart';
import '../../theme.dart';
import '../../widgets/charts.dart';
import '../../widgets/common.dart';
import '../advice_screen.dart' show AfieCard, AdviceCard;

/// Kinetic Simulator, AFIE rules, AI advice and the ML prediction for THIS batch. Everything is filled in from the batch (its organism,
/// setpoints, latest readings and samples); the values can still be changed before running. Advisory only: nothing here changes the batch.
class AnalysisTab extends StatelessWidget {
  const AnalysisTab({super.key});
  @override
  Widget build(BuildContext context) {
    final api = context.read<ApiClient>();
    return MultiProvider(
      providers: [
        ChangeNotifierProvider(create: (_) => TwinController(api)..loadPresets()),
        ChangeNotifierProvider(create: (_) => AdviceController(api)),
      ],
      child: const _AnalysisBody(),
    );
  }
}

class _AnalysisBody extends StatefulWidget {
  const _AnalysisBody();
  @override
  State<_AnalysisBody> createState() => _AnalysisBodyState();
}

class _AnalysisBodyState extends State<_AnalysisBody> {
  static const _afieFields = [
    ('current_temperature', 'Current temperature (°C)'),
    ('target_temperature', 'Target temperature (°C)'),
    ('current_ph', 'Current pH'),
    ('target_ph', 'Target pH'),
    ('dissolved_oxygen', 'Dissolved oxygen (%)'),
    ('elapsed_hours', 'Elapsed time (h)'),
    ('substrate_concentration', 'Substrate (g/L)'),
    ('biomass_concentration', 'Biomass (g/L)'),
  ];
  final _afie = {for (final f in _afieFields) f.$1: TextEditingController()};
  final _sim = {for (final f in twinFields) f.key: TextEditingController(text: f.def)};
  bool _filled = false, _simFilled = false;
  Map<String, dynamic>? _ml;
  String? _mlError;
  bool _mlBusy = false;

  @override
  void dispose() {
    for (final c in [..._afie.values, ..._sim.values]) {
      c.dispose();
    }
    super.dispose();
  }

  static String _s(double v) => v == v.roundToDouble() ? v.toStringAsFixed(0) : v.toStringAsFixed(2);

  /// Values come from the batch, nothing is invented: the latest reading if there is one, otherwise the batch's own current values.
  void _fillAfie(BatchDetailController c) {
    final b = c.batch!;
    final last = c.readings.isEmpty ? null : c.readings.last;
    final v = {
      'current_temperature': _s(last?.temperatureC ?? b.currentTemperature),
      'target_temperature': _s(b.targetTemperature),
      'current_ph': _s(last?.ph ?? b.currentPh),
      'target_ph': _s(b.targetPh),
      'dissolved_oxygen': _s(last?.doPct ?? b.dissolvedOxygen),
      'elapsed_hours': _s(last?.timeH ?? 0),
      'substrate_concentration': _s(b.substrateConcentration),
      'biomass_concentration': _s(b.biomassConcentration),
    };
    for (final e in v.entries) {
      _afie[e.key]!.text = e.value;
    }
    _filled = true;
  }

  /// Simulator: the organism's preset for the kinetics, this batch's own start values and length for the rest.
  void _fillSim(BatchDetailController c, TwinController t) {
    if (t.presets.isEmpty) return;
    final org = c.batch!.organism.toLowerCase();
    TwinPreset? p;
    for (final x in t.presets) {
      final o = x.organism.toLowerCase();
      if (o.isNotEmpty && (org.contains(o) || o.contains(org) || org.split(' ').last == o.split(' ').last)) p = x;
    }
    p ??= t.presets.first;
    final v = t.presetValues(p);
    for (final e in v.entries) {
      _sim[e.key]!.text = e.value;
    }
    final first = c.samples.isEmpty ? null : c.samples.first;
    if (first != null) {
      if (first.substrateGL != null && first.substrateGL! > 0) _sim['s0']!.text = _s(first.substrateGL!);
      final x0 = first.biomassValue ?? first.biomassGL;
      if (x0 != null && x0 > 0) _sim['x0']!.text = _s(x0);
    }
    // run at least as long as the preset, and never shorter than what this batch has already run
    final run = double.tryParse(_sim['duration']!.text) ?? 24;
    if (c.readings.isNotEmpty && c.readings.last.timeH > run) _sim['duration']!.text = _s(c.readings.last.timeH);
    t.preset = p.key; // no notify: this runs while building
    _simFilled = true;
  }

  Future<void> _predict(BatchDetailController c) async {
    setState(() {
      _mlBusy = true;
      _mlError = null;
    });
    try {
      final j = await context.read<ApiClient>().post('api/ml/predict/', body: {'batch_id': c.batchId}, fallback: 'The prediction is not available right now.');
      _ml = (j as Map).cast<String, dynamic>();
    } on ApiException catch (e) {
      _mlError = e.message;
      _ml = null;
    }
    if (mounted) setState(() => _mlBusy = false);
  }

  @override
  Widget build(BuildContext context) {
    final c = context.watch<BatchDetailController>();
    final t = context.watch<TwinController>();
    final a = context.watch<AdviceController>();
    final fx = context.fx;
    final Batch? b = c.batch;
    if (b == null) return const SizedBox.shrink();
    if (!_filled) _fillAfie(c);
    if (!_simFilled) _fillSim(c, t);
    final r = t.result;
    Widget afieField(String k, String label) => Padding(
          padding: const EdgeInsets.only(bottom: 10),
          child: FeroviaTextField(controller: _afie[k]!, label: label, tag: 'afie_${k}_input', keyboardType: const TextInputType.numberWithOptions(decimal: true, signed: true)),
        );
    // read at tap time: what was typed after the last rebuild must be what is sent
    Map<String, String> afieMap() => {for (final e in _afie.entries) e.key: e.value.text};
    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
      children: [
        const Center(child: Illustration(name: 'growth', caption: 'Simulate, evaluate and predict this batch.', tag: 'analysis_illustration')),
        AppCard(
          tag: 'analysis_context_card',
          label: 'Analysis of ${b.batchCode}',
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('Filled in from this batch', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 4),
            tagged('analysis_context_text',
                Text('${b.organism} · setpoints ${_s(b.targetTemperature)} °C, pH ${_s(b.targetPh)} · ${c.readings.length} readings, ${c.samples.length} samples. You can change a value before running. Advisory only: nothing here changes the batch.',
                    style: TextStyle(fontSize: 12.5, color: fx.textSecondary))),
          ]),
        ),
        const SectionTitle('AFIE check', 'afie_result_title_text'),
        AppCard(tag: 'afie_form', label: 'Process values', child: Column(children: [for (final f in _afieFields.sublist(0, 6)) afieField(f.$1, f.$2)])),
        if (a.afieError != null) ...[ErrorBanner(a.afieError!, tag: 'afie_error_banner'), const SizedBox(height: 10)],
        PrimaryButton(text: 'Evaluate with AFIE', tag: 'afie_evaluate_btn', icon: Icons.rule, loading: a.afieBusy, onPressed: () => a.evaluate(afieMap())),
        const SizedBox(height: 12),
        if (a.afie != null) AfieCard(result: a.afie!),
        const SectionTitle('AI advice', 'afie_ai_title_text'),
        AppCard(
          tag: 'afie_ai_form',
          label: 'AI advice form',
          child: Column(children: [
            for (final f in _afieFields.sublist(6)) afieField(f.$1, f.$2),
            if (a.adviceError != null) ...[ErrorBanner(a.adviceError!, tag: 'afie_ai_error_banner'), const SizedBox(height: 10)],
            PrimaryButton(text: 'Get AI advice', tag: 'afie_ai_btn', icon: Icons.auto_awesome, loading: a.adviceBusy, onPressed: () => a.recommend(b.organism, afieMap())),
          ]),
        ),
        const SizedBox(height: 12),
        if (a.advice != null) AdviceCard(advice: a.advice!),
        const SectionTitle('ML prediction', 'analysis_ml_title_text'),
        AppCard(
          tag: 'analysis_ml_card',
          label: 'ML prediction',
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('Predicted final titre and Yp/s from this batch\'s lab samples, with an anomaly check on what was measured.', style: TextStyle(fontSize: 12.5, color: fx.textSecondary)),
            const SizedBox(height: 10),
            if (_mlError != null) ...[ErrorBanner(_mlError!, tag: 'analysis_ml_error_banner'), const SizedBox(height: 10)],
            PrimaryButton(text: 'Predict with ML', tag: 'analysis_ml_btn', icon: Icons.model_training, loading: _mlBusy, onPressed: () => _predict(c)),
            if (_ml != null) ..._mlResult(context, _ml!),
          ]),
        ),
        const SectionTitle('Kinetic Simulator', 'twin_title_text'),
        Text('Batch-mode Monod model. Typical literature values for ${b.organism}, not fitted to your strain.', style: TextStyle(color: fx.textMuted, fontSize: 12)),
        const SizedBox(height: 8),
        AppCard(
          tag: 'twin_form',
          label: 'Simulator parameters',
          child: Column(children: [
            for (final f in twinFields)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: FeroviaTextField(controller: _sim[f.key]!, label: f.label, tag: 'twin_${f.key}_input', keyboardType: const TextInputType.numberWithOptions(decimal: true)),
              ),
            if (t.error != null) ...[ErrorBanner(t.error!, tag: 'twin_error_banner'), const SizedBox(height: 10)],
            PrimaryButton(text: 'Run simulation', tag: 'twin_run_btn', icon: Icons.play_arrow, loading: t.running, onPressed: () => t.run({for (final e in _sim.entries) e.key: e.value.text})),
          ]),
        ),
        if (r != null) ...[
          const SizedBox(height: 12),
          Row(children: [
            Expanded(child: KpiCard(label: 'Titre (g/L)', value: fmt(r.titre, 2), tag: 'twin_titre_card', accent: amberAccent, icon: Icons.local_drink_outlined)),
            const SizedBox(width: 10),
            Expanded(child: KpiCard(label: 'Yp/s (g/g)', value: fmt(r.ypS, 3), tag: 'twin_yps_card', accent: violetAccent, icon: Icons.percent)),
          ]),
          const SizedBox(height: 10),
          FeroviaXYChart(
            tag: 'twin_chart',
            names: const ['Biomass X', 'Substrate S', 'Product P'],
            colors: const [tealPrimary, amberAccent, violetAccent],
            height: 220,
            series: [
              for (final y in [r.biomass, r.substrate, r.product]) [for (var i = 0; i < r.time.length && i < y.length; i++) FlSpot(r.time[i], y[i])],
            ],
          ),
          const SizedBox(height: 6),
          const LegendText('g/L against time in hours.', tag: 'twin_chart_legend_text'),
        ],
      ],
    );
  }

  List<Widget> _mlResult(BuildContext context, Map<String, dynamic> j) {
    final fx = context.fx;
    final p = (j['predictions'] as Map?)?.cast<String, dynamic>() ?? const {};
    final an = j['anomaly'] is Map ? (j['anomaly'] as Map).cast<String, dynamic>() : null;
    String range(dynamic r) => r is List && r.length == 2 ? ' (${r[0]} to ${r[1]})' : '';
    return [
      const Divider(height: 22),
      tagged('analysis_ml_titre_text', Text('Predicted titre: ${p['titre_g_l']} g/L${range(p['titre_range_g_l'])}', style: const TextStyle(fontWeight: FontWeight.w700))),
      tagged('analysis_ml_yps_text', Text('Predicted Yp/s: ${p['yp_s_g_g']} g/g${range(p['yp_s_range_g_g'])}', style: const TextStyle(fontWeight: FontWeight.w600))),
      const SizedBox(height: 6),
      if (an != null)
        tagged('analysis_ml_anomaly_text',
            Text(an['is_anomaly'] == true ? 'Anomaly check: this batch looks unusual compared with the prediction.' : 'Anomaly check: nothing unusual.',
                style: TextStyle(color: an['is_anomaly'] == true ? statusWarning : statusSuccess, fontWeight: FontWeight.w600))),
      for (final n in ((j['notes'] as List?) ?? const [])) Padding(padding: const EdgeInsets.only(top: 4), child: Text('$n', style: TextStyle(fontSize: 11, color: fx.textMuted))),
    ];
  }
}
