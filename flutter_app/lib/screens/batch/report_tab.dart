import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../api/file_saver.dart';
import '../../models/lifecycle.dart';
import '../../policy/role_policy.dart';
import '../../state/batch_detail_controller.dart';
import '../../theme.dart';
import '../../widgets/common.dart';
import '../batch_detail_screen.dart' show openBatch;

/// The PDF report and the traceability chain: final product > downstream run > batch > seed > media lots > strain. Batches, lots and cell
/// banks are tappable.
class ReportTab extends StatelessWidget {
  final Set<String> perms;
  const ReportTab({super.key, required this.perms});

  Future<void> _download(BuildContext context) async {
    final c = context.read<BatchDetailController>();
    final (msg, isErr) = await c.downloadReport(context.read<FileSaver>());
    if (context.mounted) showMessage(context, msg, error: isErr);
  }

  @override
  Widget build(BuildContext context) => ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
        children: children(context),
      );

  List<Widget> children(BuildContext context) {
    final c = context.watch<BatchDetailController>();
    final fx = context.fx;
    final b = c.batch;
    final released = b?.status == 'released';
    return [
        AppCard(
          accent: released ? statusSuccess : statusWarning,
          tag: 'batch_report_card',
          label: released ? 'Report: final' : 'Report: draft until release',
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              Icon(released ? Icons.verified_outlined : Icons.edit_note, color: released ? statusSuccess : statusWarning),
              const SizedBox(width: 8),
              Expanded(
                  child: tagged('batch_report_status_text',
                      Text(released ? 'Released: the report is final.' : 'Not released yet: the report is marked as a draft.', style: const TextStyle(fontWeight: FontWeight.w700)))),
            ]),
            const SizedBox(height: 6),
            Text('The PDF has the readings, samples, KPIs, upstream records, the downstream cascade with overall recovery, final product QC and this traceability chain.',
                style: TextStyle(fontSize: 12, color: fx.textMuted)),
            if (RolePolicy.canDownloadReport(perms)) ...[
              const SizedBox(height: 12),
              c.reportBusy
                  ? const Center(key: Key('batch_detail_report_progress'), child: Padding(padding: EdgeInsets.all(8), child: CircularProgressIndicator()))
                  : PrimaryButton(text: 'Download PDF report', tag: 'batch_detail_report_btn', icon: Icons.picture_as_pdf_outlined, onPressed: () => _download(context)),
            ],
          ]),
        ),
        const SectionTitle('Traceability', 'batch_trace_title_text'),
        if (c.trace == null)
          const EmptyState(icon: Icons.account_tree_outlined, message: 'Traceability is not available.', tag: 'batch_trace_unavailable')
        else
          for (var i = 0; i < c.trace!.chain.length; i++) _TraceNode(index: i, node: c.trace!.chain[i], last: i == c.trace!.chain.length - 1),
    ];
  }
}

class _TraceNode extends StatelessWidget {
  final int index;
  final TraceNode node;
  final bool last;
  const _TraceNode({required this.index, required this.node, required this.last});

  static const _icons = {
    'product': Icons.inventory_2_outlined,
    'downstream': Icons.filter_alt_outlined,
    'batch': Icons.science_outlined,
    'seed': Icons.grass,
    'media': Icons.bubble_chart_outlined,
    'strain': Icons.biotech_outlined,
  };

  String _g(dynamic v) => v is num ? (v == v.roundToDouble() ? v.toStringAsFixed(0) : v.toStringAsFixed(2)) : '$v';

  List<String> _lines() {
    final r = node.raw;
    if (node.missing) return const ['Not recorded'];
    switch (node.type) {
      case 'product':
        final qc = r['qc'] is Map ? (r['qc'] as Map) : null;
        return [
          r['final_product_g'] == null ? 'No packaged quantity recorded yet' : '${_g(r['final_product_g'])} g packaged',
          qc == null ? 'Final product QC not entered' : 'Purity ${qc['purity_pct']} %, potency ${qc['potency']}',
          if (r['released'] == true) 'Released${(r['released_by'] ?? '').toString().isEmpty ? '' : ' by ${r['released_by']}'}',
        ];
      case 'downstream':
        final steps = ((r['steps'] as List?) ?? const []).whereType<Map>();
        return [
          if (steps.isEmpty) 'No step recorded' else steps.map((s) => '${s['label']} ${_g(s['yield_pct'])} %').join(' · '),
          r['overall_recovery_pct'] == null ? 'Overall recovery not available until all steps are recorded' : 'Overall recovery ${_g(r['overall_recovery_pct'])} %',
        ];
      case 'batch':
        return ['${r['batch_code']} · ${r['name']}', '${r['organism']} · ${r['status']}'];
      case 'seed':
        final p = r['parent_batch'] is Map ? (r['parent_batch'] as Map) : null;
        final gen = ((r['genealogy'] as List?) ?? const []).whereType<Map>().map((g) => '${g['batch_code']}').toList();
        return [
          p != null ? 'Parent batch ${p['batch_code']}' : 'Seed ID ${r['seed_id']}',
          'Inoculum ${_g(r['inoculum_volume_ml'])} mL · OD600 ${_g(r['od600'])} · ${_g(r['age_hours'])} h old',
          if (gen.length > 1) 'Lineage: ${gen.join(' from ')}',
        ];
      case 'media':
        final lots = ((r['lots'] as List?) ?? const []).whereType<Map>();
        return ['${r['medium']}', for (final l in lots) '${l['component']}: lot ${l['lot_number']}${((l['also_used_in'] as List?) ?? const []).isEmpty ? '' : ' (also in ${(l['also_used_in'] as List).join(', ')})'}'];
      case 'strain':
        final also = ((r['also_used_in'] as List?) ?? const []);
        return ['Cell bank ${r['cell_bank_id']} · passage ${r['passage_number']}', if (also.isNotEmpty) 'Also used in ${also.join(', ')}'];
    }
    return const [];
  }

  Future<void> _open(BuildContext context) async {
    final ref = node.ref;
    if (ref == null) return;
    // a lot or a cell bank is not a page: show every batch that used it
    final others = <String>[if (node.type == 'strain') ...((node.raw['also_used_in'] as List?) ?? const []).map((e) => '$e')];
    if (node.type != 'media' && node.type != 'strain') {
      if (ref['kind'] == 'batch' && ref['batch_id'] is num) {
        final id = (ref['batch_id'] as num).toInt();
        if (id != context.read<BatchDetailController>().batchId) await openBatch(context, id);
      }
      return;
    }
    if (node.type == 'media') {
      final lots = ((node.raw['lots'] as List?) ?? const []).whereType<Map>().toList();
      await showDialog<void>(
        context: context,
        builder: (d) => AlertDialog(
          key: const Key('batch_trace_lots_dialog'),
          title: const Text('Raw-material lots'),
          content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
            for (final l in lots)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Text('${l['component']}: ${l['lot_number']}\n${((l['also_used_in'] as List?) ?? const []).isEmpty ? 'Only used in this batch' : 'Also used in ${(l['also_used_in'] as List).join(', ')}'}'),
              ),
          ]),
          actions: [TextButton(onPressed: () => Navigator.pop(d), child: const Text('Close'))],
        ),
      );
      return;
    }
    await showDialog<void>(
      context: context,
      builder: (d) => AlertDialog(
        key: const Key('batch_trace_bank_dialog'),
        title: Text('Cell bank ${node.raw['cell_bank_id'] ?? ''}'),
        content: Text(others.isEmpty ? 'Only used in this batch.' : 'Also used in: ${others.join(', ')}'),
        actions: [TextButton(onPressed: () => Navigator.pop(d), child: const Text('Close'))],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    final here = context.read<BatchDetailController>().batchId;
    final ref = node.ref;
    final tappable = !node.missing &&
        ref != null &&
        (node.type == 'media' || node.type == 'strain' || (ref['kind'] == 'batch' && ref['batch_id'] is num && (ref['batch_id'] as num).toInt() != here));
    final lines = _lines();
    return Column(children: [
      tagged(
        'batch_trace_${node.type}_node',
        InkWell(
          borderRadius: BorderRadius.circular(18),
          onTap: tappable ? () => _open(context) : null,
          child: AppCard(
            accent: node.missing ? statusWarning : null,
            label: '${node.label}: ${lines.join('. ')}',
            child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Icon(_icons[node.type] ?? Icons.circle_outlined, color: node.missing ? statusWarning : fx.accent),
              const SizedBox(width: 12),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(node.label, style: const TextStyle(fontWeight: FontWeight.w700)),
                  for (final l in lines) Text(l, style: TextStyle(fontSize: 12.5, color: node.missing ? statusWarning : fx.textSecondary)),
                ]),
              ),
              if (tappable) Icon(Icons.chevron_right, color: fx.textMuted),
            ]),
          ),
        ),
        container: true,
      ),
      if (!last) Icon(Icons.arrow_downward, size: 18, color: fx.textMuted),
      if (!last) const SizedBox(height: 2),
    ]);
  }
}
