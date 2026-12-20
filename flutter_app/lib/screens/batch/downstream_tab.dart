import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'report_tab.dart';
import '../../models/lifecycle.dart';
import '../../policy/role_policy.dart';
import '../../state/batch_detail_controller.dart';
import '../../theme.dart';
import '../../widgets/common.dart';
import 'form_sheet.dart';

String _n(double? v, [int d = 1]) => v == null ? '–' : (v == v.roundToDouble() ? v.toStringAsFixed(0) : v.toStringAsFixed(d));

/// Harvest, separation, purification, formulation: input, output and the calculated step yield, the cascade from the fermenter to the
/// packaged product, final product QC and the release.
class DownstreamTab extends StatelessWidget {
  final Set<String> perms;
  const DownstreamTab({super.key, required this.perms});

  Future<void> _release(BuildContext context, BatchDetailController c) async {
    final err = await c.setStatus('released');
    if (context.mounted) showMessage(context, err ?? 'The batch is released.', error: err != null);
  }

  @override
  Widget build(BuildContext context) => ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
        children: [
          ...children(context),
          // The PDF report and the traceability chain close the batch record. Same permission as the old Report tab: only roles that may
          // generate reports see them.
          if (RolePolicy.canDownloadReport(perms)) ...[
            const SectionTitle('Report and traceability', 'batch_report_section_title_text'),
            ...ReportTab(perms: perms).children(context),
          ],
        ],
      );

  List<Widget> children(BuildContext context) {
    final c = context.watch<BatchDetailController>();
    final d = c.downstream;
    final fx = context.fx;
    final status = c.batch?.status ?? '';
    final started = status == 'downstream' || status == 'released';
    if (d == null) {
      return const [EmptyState(icon: Icons.account_tree_outlined, message: 'Downstream data is not available.', hint: 'Pull down to refresh.', tag: 'batch_downstream_unavailable')];
    }
    final canRecord = RolePolicy.canRecordDownstream(perms, status);
    final canQc = RolePolicy.canEnterProductQc(perms, status);
    final top = d.fermentationG;
    return [
        const Center(child: Illustration(name: 'downstream', caption: 'From harvest to a released product.', tag: 'downstream_illustration')),
        if (!started)
          Padding(
            padding: const EdgeInsets.only(bottom: 12),
            child: AppCard(
              tag: 'batch_downstream_not_started',
              label: 'Downstream has not started',
              child: Row(children: [
                Icon(Icons.hourglass_empty, color: fx.textMuted),
                const SizedBox(width: 10),
                Expanded(child: Text(status == 'completed' ? 'The run is completed. The Process Operator starts downstream processing from the Overview tab.' : 'Downstream processing starts after the run is completed.', style: TextStyle(color: fx.textSecondary))),
              ]),
            ),
          ),
        AppCard(
          tag: 'batch_downstream_cascade',
          label: 'Yield cascade',
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('Yield cascade', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 4),
            if (top == null)
              tagged('batch_downstream_start_unknown_text', Text('The fermentation quantity is unknown (no product titre or working volume recorded), so recoveries cannot be shown.', style: TextStyle(fontSize: 12, color: fx.textMuted)))
            else
              tagged('batch_downstream_start_text', Text('Fermenter: ${_n(d.titre, 2)} g/L × ${_n(d.volume)} L = ${_n(top)} g of product', style: TextStyle(fontSize: 12, color: fx.textSecondary))),
            const SizedBox(height: 10),
            for (var i = 0; i < d.stages.length; i++) _StageBar(index: i, stage: d.stages[i], top: top),
            const Divider(height: 22),
            Row(children: [
              Expanded(child: Text('Overall recovery', style: TextStyle(color: fx.textSecondary))),
              tagged('batch_downstream_recovery_text',
                  Text(d.overallPct == null ? 'not available yet' : '${_n(d.overallPct, 2)} %', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700, color: d.overallPct == null ? fx.textMuted : fx.accent))),
            ]),
            if (d.overallPct == null && d.soFarPct != null)
              Text('${_n(d.soFarPct, 2)} % of the fermenter quantity so far; the overall figure appears when all four steps are recorded.', style: TextStyle(fontSize: 11, color: fx.textMuted)),
          ]),
        ),
        const SizedBox(height: 12),
        for (final s in d.steps) _StepCard(step: s, previous: _previousOutput(d, s), canRecord: canRecord, top: top),
        const SizedBox(height: 4),
        _ProductQcCard(d: d, canEnter: canQc),
        const SizedBox(height: 12),
        AppCard(
          accent: d.released ? statusSuccess : (d.ready ? tealPrimary : statusWarning),
          tag: 'batch_downstream_release_card',
          label: d.released ? 'Released' : (d.ready ? 'Ready to release' : 'Not ready to release'),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              Icon(d.released ? Icons.verified : (d.ready ? Icons.task_alt : Icons.rule), color: d.released ? statusSuccess : (d.ready ? tealPrimary : statusWarning)),
              const SizedBox(width: 8),
              Expanded(
                  child: tagged('batch_downstream_release_status_text',
                      Text(d.released ? 'Released${d.releasedBy.isEmpty ? '' : ' by ${d.releasedBy}'}' : (started ? (d.ready ? 'Everything required for release is in place.' : 'Release is blocked:') : 'Release comes after downstream.'),
                          style: const TextStyle(fontWeight: FontWeight.w700)))),
            ]),
            if (!d.released && started)
              for (var i = 0; i < d.blockers.length; i++)
                Padding(padding: const EdgeInsets.only(top: 6), child: tagged('batch_downstream_blocker_${i}_text', Text('• ${d.blockers[i]}', style: TextStyle(fontSize: 13, color: fx.textSecondary)))),
            if (RolePolicy.canRelease(perms, status)) ...[
              const SizedBox(height: 12),
              PrimaryButton(text: 'Release batch', tag: 'batch_detail_release_btn', icon: Icons.verified_outlined, loading: c.busy, onPressed: d.ready ? () => _release(context, c) : null),
            ],
          ]),
        ),
    ];
  }

  static double? _previousOutput(Downstream d, DsStep s) {
    final i = d.steps.indexWhere((x) => x.kind == s.kind);
    if (i <= 0) return d.fermentationG;
    return d.steps[i - 1].outputG;
  }
}

class _StageBar extends StatelessWidget {
  final int index;
  final ({String label, double? grams, double? pct}) stage;
  final double? top;
  const _StageBar({required this.index, required this.stage, required this.top});
  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    final frac = (top != null && top! > 0 && stage.grams != null) ? (stage.grams! / top!).clamp(0.0, 1.0) : 0.0;
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: tagged(
        'batch_downstream_stage_${index}_bar',
        Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Expanded(child: Text(stage.label, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600))),
            Text('${_n(stage.grams)} g${stage.pct == null ? '' : '  ·  ${_n(stage.pct, 1)} %'}', style: TextStyle(fontSize: 12, color: fx.textSecondary)),
          ]),
          const SizedBox(height: 3),
          ClipRRect(borderRadius: BorderRadius.circular(4), child: LinearProgressIndicator(value: frac, minHeight: 8, backgroundColor: fx.border, color: index == 0 ? violetAccent : tealPrimary)),
        ]),
        label: '${stage.label}: ${_n(stage.grams)} grams${stage.pct == null ? '' : ', ${_n(stage.pct, 1)} percent of the start'}',
        container: true,
      ),
    );
  }
}

class _StepCard extends StatelessWidget {
  final DsStep step;
  final double? previous, top;
  final bool canRecord;
  const _StepCard({required this.step, required this.previous, required this.canRecord, required this.top});

  @override
  Widget build(BuildContext context) {
    final c = context.read<BatchDetailController>();
    final fx = context.fx;
    final s = step;
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: AppCard(
        accent: s.recorded ? statusSuccess : null,
        tag: 'batch_downstream_${s.kind}_card',
        label: '${s.label}: ${s.recorded ? 'yield ${_n(s.yieldPct, 2)} percent' : 'not recorded'}',
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Expanded(child: Text(s.label, style: const TextStyle(fontWeight: FontWeight.w700))),
            if (s.recorded) tagged('batch_downstream_${s.kind}_yield_text', PillChip('${_n(s.yieldPct, 2)} % yield', color: statusSuccess)) else const PillChip('NOT RECORDED', color: statusWarning),
          ]),
          if (s.recorded) ...[
            const SizedBox(height: 6),
            tagged('batch_downstream_${s.kind}_qty_text', Text('In ${_n(s.inputG)} g  →  out ${_n(s.outputG)} g', style: TextStyle(fontSize: 13, color: fx.textSecondary))),
            if (s.operator.isNotEmpty) Text('Recorded by ${s.operator}${s.recordedAt == null ? '' : ' · ${s.recordedAt!.replaceFirst('T', ' ').split('.').first}'}', style: TextStyle(fontSize: 11, color: fx.textMuted)),
          ],
          if (canRecord) ...[
            const SizedBox(height: 8),
            SecondaryButton(
              text: s.recorded ? 'Change' : 'Record this step',
              tag: 'batch_downstream_${s.kind}_record_btn',
              icon: Icons.edit_outlined,
              onPressed: () async {
                final ok = await showFieldsSheet(
                  context,
                  tag: 'downstream_${s.kind}',
                  title: s.label,
                  note: previous == null ? 'Quantities are grams of product.' : 'Quantities are grams of product. Up to ${_n(previous)} g is available to this step.',
                  fields: [
                    SheetField('input_g', 'Input (g)', initial: s.recorded ? _n(s.inputG) : (previous == null ? '' : _n(previous))),
                    SheetField('output_g', 'Output (g)', initial: s.recorded ? _n(s.outputG) : ''),
                    const SheetField('note', 'Note (optional)', number: false),
                  ],
                  onSave: (v) {
                    final i = num0(v['input_g']!), o = num0(v['output_g']!);
                    if (i == null || o == null) return Future.value('Input and output must be numbers.');
                    if (i <= 0) return Future.value('The input must be more than 0 g.');
                    if (o > i) return Future.value('The output cannot be larger than the input: the yield cannot exceed 100 %.');
                    return c.saveStep(s.kind, i, o, note: v['note']!);
                  },
                );
                if (ok && context.mounted) showMessage(context, '${s.label} saved.');
              },
            ),
          ],
        ]),
      ),
    );
  }
}

class _ProductQcCard extends StatelessWidget {
  final Downstream d;
  final bool canEnter;
  const _ProductQcCard({required this.d, required this.canEnter});
  @override
  Widget build(BuildContext context) {
    final c = context.read<BatchDetailController>();
    final fx = context.fx;
    final q = d.productQc;
    return AppCard(
      accent: q != null ? statusSuccess : null,
      tag: 'batch_downstream_product_qc_card',
      label: q == null ? 'Final product QC: not entered' : 'Final product QC: purity ${q['purity_pct']} percent',
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Expanded(child: Text('Final product QC', style: Theme.of(context).textTheme.titleMedium)),
          if (q != null) const PillChip('ENTERED', color: statusSuccess) else const PillChip('MISSING', color: statusWarning),
        ]),
        const SizedBox(height: 6),
        if (q == null)
          Text('Purity and potency of the packaged product. QC enters them before release.', style: TextStyle(fontSize: 13, color: fx.textMuted))
        else ...[
          tagged('batch_downstream_purity_text', Text('Purity: ${q['purity_pct']} %', style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600))),
          tagged('batch_downstream_potency_text', Text('Potency: ${q['potency_value']} ${q['potency_unit']}', style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600))),
          Text('Entered by ${q['entered_by'] ?? ''}', style: TextStyle(fontSize: 11, color: fx.textMuted)),
        ],
        if (canEnter) ...[
          const SizedBox(height: 10),
          SecondaryButton(
            text: q == null ? 'Enter product QC' : 'Change product QC',
            tag: 'batch_downstream_product_qc_btn',
            icon: Icons.fact_check_outlined,
            onPressed: () async {
              final ok = await showFieldsSheet(
                context,
                tag: 'downstream_product_qc',
                title: 'Final product QC',
                fields: [
                  SheetField('purity_pct', 'Purity (%)', initial: q == null ? '' : '${q['purity_pct']}'),
                  SheetField('potency_value', 'Potency', initial: q == null ? '' : '${q['potency_value']}'),
                  SheetField('potency_unit', 'Potency unit', number: false, initial: q == null ? 'IU/mg' : '${q['potency_unit']}'),
                ],
                onSave: (v) {
                  final p = num0(v['purity_pct']!), po = num0(v['potency_value']!);
                  if (p == null || po == null) return Future.value('Purity and potency must be numbers.');
                  if (p < 0 || p > 100) return Future.value('Purity must be between 0 and 100 %.');
                  return c.saveProductQc(p, po, v['potency_unit']!);
                },
              );
              if (ok && context.mounted) showMessage(context, 'Product QC saved.');
            },
          ),
        ],
      ]),
    );
  }
}
