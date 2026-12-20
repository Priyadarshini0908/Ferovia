import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../models/phase3.dart';
import '../state/advice_controller.dart';
import '../theme.dart';
import '../widgets/common.dart';

/// AFIE (rule-based checks of the process values) and AI advice.
class AdviceScreen extends StatefulWidget {
  const AdviceScreen({super.key});
  @override
  State<AdviceScreen> createState() => _AdviceScreenState();
}

class _AdviceScreenState extends State<AdviceScreen> {
  static const _fields = [
    ('current_temperature', 'Current temperature (°C)', '30'),
    ('target_temperature', 'Target temperature (°C)', '30'),
    ('current_ph', 'Current pH', '5.5'),
    ('target_ph', 'Target pH', '5.5'),
    ('dissolved_oxygen', 'Dissolved oxygen (%)', '40'),
    ('elapsed_hours', 'Elapsed time (h)', '12'),
    ('substrate_concentration', 'Substrate (g/L)', '20'),
    ('biomass_concentration', 'Biomass (g/L)', '5'),
  ];
  final _vals = {for (final f in _fields) f.$1: TextEditingController(text: f.$3)};
  String _organism = '';

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => context.read<AdviceController>().loadOrganisms());
  }

  @override
  void dispose() {
    for (final c in _vals.values) {
      c.dispose();
    }
    super.dispose();
  }

  Map<String, String> get _map => {for (final e in _vals.entries) e.key: e.value.text};

  Widget _field((String, String, String) f) => Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: FeroviaTextField(
          controller: _vals[f.$1]!,
          label: f.$2,
          tag: 'afie_${f.$1}_input',
          keyboardType: const TextInputType.numberWithOptions(decimal: true, signed: true),
        ),
      );

  @override
  Widget build(BuildContext context) {
    final c = context.watch<AdviceController>();
    final fx = context.fx;
    final orgNames = c.organisms.map((o) => o.name).toList();
    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.all(16),
      children: [
        const AppTopBar(),
        const SizedBox(height: 14),
        tagged('afie_title_text', Text('AFIE and AI advice', style: Theme.of(context).textTheme.headlineMedium?.copyWith(color: fx.accent)),
            label: 'AFIE and AI advice'),
        const SizedBox(height: 4),
        Text('Advisory only: nothing here changes a batch.', style: TextStyle(color: fx.textMuted, fontSize: 12)),
        const SectionTitle('Process values', 'afie_values_title_text'),
        AppCard(
          tag: 'afie_form',
          label: 'Process values',
          child: Column(children: [for (final f in _fields.sublist(0, 6)) _field(f)]),
        ),
        const SectionTitle('AFIE check', 'afie_result_title_text'),
        if (c.afieError != null) ...[ErrorBanner(c.afieError!, tag: 'afie_error_banner'), const SizedBox(height: 10)],
        PrimaryButton(text: 'Evaluate with AFIE', tag: 'afie_evaluate_btn', icon: Icons.rule, loading: c.afieBusy, onPressed: () => c.evaluate(_map)),
        const SizedBox(height: 12),
        if (c.afie != null) AfieCard(result: c.afie!),
        const SectionTitle('AI advice', 'afie_ai_title_text'),
        AppCard(
          tag: 'afie_ai_form',
          label: 'AI advice form',
          child: Column(children: [
            tagged(
              'afie_organism_dropdown',
              DropdownButtonFormField<String>(
                key: const Key('afie_organism_field'),
                value: orgNames.contains(_organism) ? _organism : null,
                isExpanded: true,
                decoration: const InputDecoration(labelText: 'Organism', prefixIcon: Icon(Icons.biotech_outlined)),
                items: [for (final n in orgNames) DropdownMenuItem(value: n, child: Text(n))],
                onChanged: (v) => setState(() => _organism = v ?? ''),
              ),
              label: 'Organism',
            ),
            const SizedBox(height: 10),
            for (final f in _fields.sublist(6)) _field(f),
            if (c.adviceError != null) ...[ErrorBanner(c.adviceError!, tag: 'afie_ai_error_banner'), const SizedBox(height: 10)],
            PrimaryButton(text: 'Get AI advice', tag: 'afie_ai_btn', icon: Icons.auto_awesome, loading: c.adviceBusy, onPressed: () => c.recommend(_organism, _map)),
          ]),
        ),
        const SizedBox(height: 12),
        if (c.advice != null) AdviceCard(advice: c.advice!),
      ],
    );
  }
}

class AfieCard extends StatelessWidget {
  final AfieResult result;
  const AfieCard({super.key, required this.result});
  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    final status = result.overallStatus;
    final color = status == 'nominal' ? statusSuccess : (status == 'critical' ? statusCritical : statusWarning);
    return AppCard(
      accent: color,
      tag: 'afie_result_card',
      label: 'AFIE status $status',
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Icon(status == 'nominal' ? Icons.check_circle : Icons.warning_amber_rounded, color: color),
          const SizedBox(width: 8),
          Expanded(child: tagged('afie_status_text', Text(status == 'nominal' ? 'All values are within range' : 'Status: $status', style: TextStyle(fontWeight: FontWeight.w700, color: color)))),
          PillChip('${result.findings.length} finding${result.findings.length == 1 ? '' : 's'}', color: color),
        ]),
        for (var i = 0; i < result.findings.length; i++) ...[
          const Divider(height: 22),
          tagged(
            'afie_finding_${i}_card',
            Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                Expanded(child: Text(result.findings[i].title, style: const TextStyle(fontWeight: FontWeight.w600))),
                PillChip(result.findings[i].severity.toUpperCase(), color: severityColor(result.findings[i].severity)),
              ]),
              if (result.findings[i].message.isNotEmpty) Text(result.findings[i].message, style: TextStyle(fontSize: 13, color: fx.textSecondary)),
              if (result.findings[i].recommendation.isNotEmpty)
                Padding(padding: const EdgeInsets.only(top: 4), child: Text('Suggested: ${result.findings[i].recommendation}', style: TextStyle(fontSize: 12, color: fx.textMuted))),
            ]),
            container: true,
          ),
        ],
      ]),
    );
  }
}

class AdviceCard extends StatelessWidget {
  final AiAdvice advice;
  const AdviceCard({super.key, required this.advice});
  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    final risk = advice.riskLevel;
    final color = risk == 'high' ? statusCritical : (risk == 'medium' ? statusWarning : statusSuccess);
    return AppCard(
      accent: color,
      tag: 'afie_ai_result_card',
      label: 'AI advice, risk $risk',
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Expanded(child: Text('Advice', style: Theme.of(context).textTheme.titleMedium)),
          PillChip('${risk.toUpperCase()} RISK', color: color, tag: 'afie_ai_risk_chip', semantic: 'Risk $risk'),
        ]),
        if (advice.summary.isNotEmpty) Padding(padding: const EdgeInsets.only(top: 6), child: tagged('afie_ai_summary_text', Text(advice.summary, style: TextStyle(color: fx.textSecondary)))),
        if (advice.yieldGainPct != null)
          Padding(padding: const EdgeInsets.only(top: 6), child: Text('Possible yield gain: ${advice.yieldGainPct!.toStringAsFixed(1)} %', style: const TextStyle(fontWeight: FontWeight.w600))),
        for (var i = 0; i < advice.recommendations.length; i++)
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: tagged('afie_ai_rec_${i}_text', Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Icon(Icons.arrow_right, color: fx.accent),
              Expanded(child: Text(advice.recommendations[i], style: TextStyle(fontSize: 13, color: fx.text))),
            ])),
          ),
        const SizedBox(height: 8),
        Text(advice.source == 'fallback' ? 'Source: built-in rules' : 'Source: ${advice.model.isEmpty ? advice.source : advice.model}',
            style: TextStyle(fontSize: 11, color: fx.textMuted)),
      ]),
    );
  }
}
