import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../state/twin_controller.dart';
import '../theme.dart';
import '../widgets/charts.dart';
import '../widgets/common.dart';

/// Kinetic Simulator (batch mode, Monod model solved with RK4 on the server).
class TwinScreen extends StatefulWidget {
  const TwinScreen({super.key});
  @override
  State<TwinScreen> createState() => _TwinScreenState();
}

class _TwinScreenState extends State<TwinScreen> {
  final _vals = {for (final f in twinFields) f.key: TextEditingController(text: f.def)};

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => context.read<TwinController>().loadPresets());
  }

  @override
  void dispose() {
    for (final c in _vals.values) {
      c.dispose();
    }
    super.dispose();
  }

  void _applyPreset(TwinController c, String key) {
    final p = c.presets.firstWhere((x) => x.key == key);
    c.selectPreset(key);
    final v = c.presetValues(p);
    for (final e in v.entries) {
      _vals[e.key]!.text = e.value;
    }
  }

  @override
  Widget build(BuildContext context) {
    final c = context.watch<TwinController>();
    final fx = context.fx;
    final r = c.result;
    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.all(16),
      children: [
        const AppTopBar(),
        const SizedBox(height: 14),
        tagged('twin_title_text', Text('Kinetic Simulator', style: Theme.of(context).textTheme.headlineMedium?.copyWith(color: fx.accent)),
            label: 'Kinetic Simulator'),
        const SizedBox(height: 4),
        Text('Batch-mode Monod model. Typical literature values, not fitted to your strain.', style: TextStyle(color: fx.textMuted, fontSize: 12)),
        if (c.presets.isNotEmpty) ...[
          const SectionTitle('Presets', 'twin_presets_title_text'),
          Wrap(spacing: 8, runSpacing: 4, children: [
            for (final p in c.presets)
              tagged(
                'twin_preset_${p.key}',
                ChoiceChip(label: Text(p.label), selected: c.preset == p.key, onSelected: (_) => _applyPreset(c, p.key)),
                label: 'Preset ${p.label}',
              ),
          ]),
        ],
        const SectionTitle('Parameters', 'twin_params_title_text'),
        AppCard(
          tag: 'twin_form',
          label: 'Simulator parameters',
          child: Column(children: [
            for (final f in twinFields)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: FeroviaTextField(
                  controller: _vals[f.key]!,
                  label: f.label,
                  tag: 'twin_${f.key}_input',
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                ),
              ),
            if (c.error != null) ...[ErrorBanner(c.error!, tag: 'twin_error_banner'), const SizedBox(height: 10)],
            PrimaryButton(
              text: 'Run simulation',
              tag: 'twin_run_btn',
              icon: Icons.play_arrow,
              loading: c.running,
              onPressed: () => c.run({for (final e in _vals.entries) e.key: e.value.text}),
            ),
          ]),
        ),
        if (r == null && !c.running)
          const EmptyState(
            icon: Icons.insights,
            message: 'Run a simulation to see the curves.',
            hint: 'Pick a preset or change the parameters above.',
            tag: 'twin_empty',
          ),
        if (r != null) ...[
          const SectionTitle('Result', 'twin_result_title_text'),
          Row(children: [
            Expanded(child: KpiCard(label: 'Titre (g/L)', value: fmt(r.titre, 2), tag: 'twin_titre_card', accent: amberAccent, icon: Icons.local_drink_outlined)),
            const SizedBox(width: 10),
            Expanded(child: KpiCard(label: 'Productivity (g/L/h)', value: fmt(r.productivity, 3), tag: 'twin_productivity_card', accent: tealPrimary, icon: Icons.speed)),
          ]),
          const SizedBox(height: 10),
          Row(children: [
            Expanded(child: KpiCard(label: 'Yp/s (g/g)', value: fmt(r.ypS, 3), tag: 'twin_yps_card', accent: violetAccent, icon: Icons.percent)),
            const SizedBox(width: 10),
            Expanded(child: KpiCard(label: 'Peak μ (1/h)', value: fmt(r.peakGrowthRate, 3), tag: 'twin_mu_card', accent: coralAccent, icon: Icons.trending_up)),
          ]),
          const SizedBox(height: 14),
          FeroviaXYChart(
            tag: 'twin_chart',
            names: const ['Biomass X', 'Substrate S', 'Product P'],
            colors: const [tealPrimary, amberAccent, violetAccent],
            height: 220,
            series: [
              for (final y in [r.biomass, r.substrate, r.product])
                [for (var i = 0; i < r.time.length && i < y.length; i++) FlSpot(r.time[i], y[i])],
            ],
          ),
          const SizedBox(height: 6),
          LegendText('g/L against time in hours. 95% of the substrate is used by ${fmt(r.timeTo95, 1)} h.', tag: 'twin_chart_legend_text'),
        ],
      ],
    );
  }
}
