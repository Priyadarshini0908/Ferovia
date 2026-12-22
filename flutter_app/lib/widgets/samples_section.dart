import 'package:flutter/material.dart';

import '../models/phase3.dart';
import '../policy/role_policy.dart';
import '../state/batch_detail_controller.dart';
import '../state/samples_logic.dart';
import '../theme.dart';
import 'charts.dart';
import 'common.dart';

/// Offline samples of one batch: table, QC verify, add / edit / delete.
class SamplesSection extends StatefulWidget {
  final BatchDetailController ctrl;
  final Set<String> perms;
  final String status;
  const SamplesSection({super.key, required this.ctrl, required this.perms, required this.status});
  @override
  State<SamplesSection> createState() => _SamplesSectionState();
}

class _SamplesSectionState extends State<SamplesSection> {
  final _focusKey = GlobalKey();
  bool _isFocus(Sample s, BatchDetailController c) => c.focusTimes.any((t) => (t - s.timeH).abs() < 1e-6);
  final _vals = {for (final f in sampleFields) f.key: TextEditingController()};
  int? _editing;
  int? _confirmDelete;
  final _formKey = GlobalKey();

  @override
  void dispose() {
    for (final c in _vals.values) {
      c.dispose();
    }
    super.dispose();
  }

  void _clear() {
    for (final c in _vals.values) {
      c.clear();
    }
    setState(() => _editing = null);
  }

  /// Says which sample is being edited (the same wording as the web app).
  String _editTitle(BatchDetailController c) {
    final m = c.samples.where((x) => x.id == _editing);
    if (m.isEmpty) return 'Edit sample';
    final t = m.first.timeH;
    return 'Edit sample at ${t == t.roundToDouble() ? t.toStringAsFixed(0) : t.toString()} h';
  }

  void _startEdit(Sample s) {
    String f(double? v) => v == null ? '' : (v == v.roundToDouble() ? v.toStringAsFixed(0) : v.toString());
    _vals['time_h']!.text = f(s.timeH);
    _vals['biomass_g_l']!.text = f(s.biomassGL);
    _vals['od600']!.text = f(s.od600);
    _vals['substrate_g_l']!.text = f(s.substrateGL);
    _vals['product_g_l']!.text = f(s.productGL);
    widget.ctrl.sampleError = null;
    setState(() => _editing = s.id);
    // The form is at the bottom of a long page: bring it into view, otherwise Edit looks like it did nothing.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final ctx = _formKey.currentContext;
      if (ctx != null && ctx.mounted) {
        Scrollable.ensureVisible(ctx, duration: const Duration(milliseconds: 350), curve: Curves.easeOut, alignment: 0.05);
      }
    });
  }

  Future<void> _save() async {
    final ok = await widget.ctrl.saveSample({for (final e in _vals.entries) e.key: e.value.text}, sampleId: _editing);
    if (ok && mounted) {
      showMessage(context, _editing == null ? 'Sample added.' : 'Sample saved.');
      _clear();
    }
  }

  Future<void> _verify(Sample s) async {
    final err = await widget.ctrl.verifySample(s.id);
    if (mounted) showMessage(context, err ?? 'Sample verified.', error: err != null);
  }

  Future<void> _reject(Sample s) async {
    final reason = await showDialog<String>(context: context, builder: (_) => const _RejectDialog());
    if (reason == null || !mounted) return;
    if (reason.length < 3) {
      showMessage(context, 'Say why the sample is rejected.', error: true);
      return;
    }
    final err = await widget.ctrl.rejectSample(s.id, reason);
    if (mounted) showMessage(context, err ?? 'Sample rejected.', error: err != null);
  }

  Future<void> _delete(Sample s) async {
    if (_confirmDelete != s.id) {
      setState(() => _confirmDelete = s.id);
      return;
    }
    setState(() => _confirmDelete = null);
    final err = await widget.ctrl.deleteSample(s.id);
    if (mounted) showMessage(context, err ?? 'Sample deleted.', error: err != null);
  }

  @override
  Widget build(BuildContext context) {
    final c = widget.ctrl;
    final p = widget.perms;
    if (c.focusTimes.isNotEmpty) {
      // arrived from a "check data" warning: scroll to the first sample it names (the highlight stays until the batch is left)
      WidgetsBinding.instance.addPostFrameCallback((_) {
        final ctx = _focusKey.currentContext;
        if (ctx != null && ctx.mounted) Scrollable.ensureVisible(ctx, duration: const Duration(milliseconds: 300), alignment: 0.3);
      });
    }
    final canChange = RolePolicy.canChangeSamples(p, widget.status);
    final canDelete = RolePolicy.canDeleteSamples(p, widget.status);
    final canVerify = RolePolicy.canVerifySamples(p);
    final canReject = RolePolicy.canRejectSamples(p, widget.status);
    final runNote = RolePolicy.notStarted(widget.status) ? RolePolicy.runNote(widget.status, 'lab samples') : null;   // not started: form shown disabled
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      const SectionTitle('Samples (offline measurements)', 'batch_detail_samples_title_text'),
      if (c.samples.isEmpty)
        const EmptyState(
          icon: Icons.biotech_outlined,
          message: 'No samples yet.',
          hint: 'Lab measurements of biomass, substrate and product appear here.',
          tag: 'batch_detail_samples_empty',
          illustration: 'samples',
        )
      else
        Column(key: const Key('batch_detail_samples_table'), children: [
          for (var i = 0; i < c.samples.length; i++)
            Padding(
              key: _isFocus(c.samples[i], c) && !c.samples.take(i).any((o) => _isFocus(o, c)) ? _focusKey : null,
              padding: const EdgeInsets.only(bottom: 10),
              child: AppCard(
                accent: _isFocus(c.samples[i], c) ? statusWarning : _editing == c.samples[i].id ? tealPrimary : (c.samples[i].qcVerified ? statusSuccess : (c.samples[i].qcRejected ? statusCritical : null)),
                tag: 'batch_detail_sample_${i}_row',
                label: 'Sample at ${c.samples[i].timeH} hours',
                padding: const EdgeInsets.all(14),
                child: _row(context, c.samples[i], i, canChange, canDelete, canVerify, canReject),
              ),
            ),
        ]),
      if (c.samples.length >= 2) ...[
        const SizedBox(height: 4),
        FeroviaXYChart(
          tag: 'batch_detail_samples_chart',
          names: const ['Biomass', 'Substrate', 'Product'],
          colors: const [tealPrimary, amberAccent, violetAccent],
          series: [
            [for (final s in c.samples) if ((s.biomassValue ?? s.biomassGL) != null) spotXY(s.timeH, (s.biomassValue ?? s.biomassGL)!)],
            [for (final s in c.samples) if (s.substrateGL != null) spotXY(s.timeH, s.substrateGL!)],
            [for (final s in c.samples) if (s.productGL != null) spotXY(s.timeH, s.productGL!)],
          ],
        ),
      ],
      if (canChange && !RolePolicy.isAborted(widget.status)) ...[
        const SizedBox(height: 12),
        AppCard(
          key: _formKey,
          accent: _editing == null ? null : tealPrimary,
          tag: 'batch_detail_sample_form',
          label: _editing == null ? 'Add a sample' : _editTitle(c),
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            tagged('batch_detail_sample_form_title_text',
                Text(_editing == null ? 'Add a sample' : _editTitle(c), style: Theme.of(context).textTheme.titleMedium)),
            if (_editing != null) ...[
              const SizedBox(height: 4),
              tagged('batch_detail_sample_editing_text',
                  Text('Editing the sample at t = ${c.samples.where((x) => x.id == _editing).map((x) => x.timeH.toStringAsFixed(1)).firstOrNull ?? '?'} h',
                      style: const TextStyle(fontSize: 12, color: tealPrimary))),
            ],
            if (runNote != null) ...[const SizedBox(height: 6), LegendText(runNote, tag: 'batch_detail_sample_not_started_text')],
            const SizedBox(height: 10),
            // not started: the inputs and the button are shown but cannot be used
            IgnorePointer(ignoring: runNote != null, child: Opacity(opacity: runNote != null ? 0.55 : 1, child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            if (c.sampleError != null) ...[ErrorBanner(c.sampleError!, tag: 'batch_detail_sample_error_banner'), const SizedBox(height: 10)],
            for (final f in sampleFields) ...[
              FeroviaTextField(
                controller: _vals[f.key]!,
                label: f.label,
                tag: 'batch_detail_sample_${f.key}_input',
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
              ),
              const SizedBox(height: 10),
            ],
            const LegendText('Biomass or OD600 is required; one is enough.', tag: 'batch_detail_sample_hint'),
            const SizedBox(height: 10),
            PrimaryButton(
              text: _editing == null ? 'Add sample' : 'Save changes',
              tag: 'batch_detail_sample_add_btn',
              icon: _editing == null ? Icons.add : Icons.save,
              loading: c.busy,
              onPressed: _save,
            ),
            if (_editing != null) ...[
              const SizedBox(height: 8),
              SecondaryButton(text: 'Cancel edit', tag: 'batch_detail_sample_cancel_btn', onPressed: _clear),
            ],
            ]))),
          ]),
        ),
      ] else if (p.contains(RolePolicy.sampleManage))
        Padding(
          padding: const EdgeInsets.only(top: 6),
          child: LegendText(RolePolicy.isAborted(widget.status) ? RolePolicy.runNote(widget.status, 'lab samples')! : 'This batch is ${widget.status}: samples are locked.',
              tag: 'batch_detail_samples_locked_text'),
        ),
    ]);
  }

  Widget _row(BuildContext context, Sample s, int i, bool canChange, bool canDelete, bool canVerify, bool canReject) {
    final fx = context.fx;
    String v(double? x) => x == null ? '–' : x.toStringAsFixed(2);
    final bio = s.biomassValue ?? s.biomassGL;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Row(children: [
        Text('t = ${s.timeH.toStringAsFixed(1)} h', style: const TextStyle(fontWeight: FontWeight.w700)),
        const Spacer(),
        if (s.qcVerified)
          tagged(
            'batch_detail_sample_${i}_verified_badge',
            const PillChip('QC verified', color: statusSuccess, icon: Icons.verified),
            label: 'QC verified${s.qcVerifiedBy == null ? '' : ' by ${s.qcVerifiedBy}'}',
          ),
        if (s.qcRejected)
          tagged(
            'batch_detail_sample_${i}_rejected_badge',
            const PillChip('QC rejected', color: statusCritical, icon: Icons.block),
            label: 'QC rejected: ${s.qcRejectReason ?? ''}',
          ),
      ]),
      if (s.qcRejected)
        Padding(
          padding: const EdgeInsets.only(top: 6),
          child: tagged('batch_detail_sample_${i}_reject_reason_text',
              Text('Rejected${s.qcRejectedBy == null || s.qcRejectedBy!.isEmpty ? '' : ' by ${s.qcRejectedBy}'}: ${s.qcRejectReason ?? ''}',
                  style: const TextStyle(fontSize: 12, color: statusCritical))),
        ),
      const SizedBox(height: 8),
      Wrap(spacing: 18, runSpacing: 6, children: [
        _cell(fx, 'Biomass${s.biomassEstimated ? ' (est.)' : ''}', v(bio)),
        _cell(fx, 'Substrate', v(s.substrateGL)),
        _cell(fx, 'Product', v(s.productGL)),
      ]),
      if (s.qcVerified && s.qcVerifiedBy != null)
        Padding(padding: const EdgeInsets.only(top: 6), child: Text('Verified by ${s.qcVerifiedBy}', style: TextStyle(fontSize: 11, color: fx.textMuted))),
      if (widget.ctrl.signatures[s.id] != null)
        Padding(
          padding: const EdgeInsets.only(top: 6),
          child: tagged(
            'batch_detail_sample_${i}_signature_image',
            Container(
              height: 44,
              padding: const EdgeInsets.all(4),
              decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(8), border: Border.all(color: fx.border)),
              child: Image.memory(widget.ctrl.signatures[s.id]!, fit: BoxFit.contain, alignment: Alignment.centerLeft, errorBuilder: (_, __, ___) => const SizedBox.shrink()),
            ),
            label: 'Signature of ${s.qcVerifiedBy ?? 'the verifier'}',
          ),
        ),
      if (canVerify && !s.qcVerified || canReject && !s.qcRejected || canChange || canDelete) const SizedBox(height: 8),
      Wrap(spacing: 8, children: [
        if (canVerify && !s.qcVerified)
          SizedBox(width: 120, child: SecondaryButton(text: 'Verify', tag: 'batch_detail_sample_${i}_verify_btn', icon: Icons.verified_outlined, onPressed: () => _verify(s))),
        if (canReject && !s.qcRejected)
          SizedBox(width: 120, child: SecondaryButton(text: 'Reject', tag: 'batch_detail_sample_${i}_reject_btn', icon: Icons.block, color: statusCritical, onPressed: () => _reject(s))),
        if (canChange)
          SizedBox(width: 100, child: SecondaryButton(text: 'Edit', tag: 'batch_detail_sample_${i}_edit_btn', onPressed: () => _startEdit(s))),
        if (canDelete)
          SizedBox(
            width: 150,
            child: SecondaryButton(
              text: _confirmDelete == s.id ? 'Really delete?' : 'Delete',
              tag: 'batch_detail_sample_${i}_delete_btn',
              color: statusCritical,
              onPressed: () => _delete(s),
            ),
          ),
      ]),
    ]);
  }

  Widget _cell(FxColors fx, String label, String value) => Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(label, style: TextStyle(fontSize: 11, color: fx.textMuted)),
        Text(value, style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600, color: fx.text)),
      ]);
}

/// Asks for the reason; the text field's controller lives in this dialog's own state so it is disposed only after the dialog is gone.
class _RejectDialog extends StatefulWidget {
  const _RejectDialog();
  @override
  State<_RejectDialog> createState() => _RejectDialogState();
}

class _RejectDialogState extends State<_RejectDialog> {
  final _reason = TextEditingController();

  @override
  void dispose() {
    _reason.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
        key: const Key('batch_detail_reject_dialog'),
        title: const Text('Reject this sample?'),
        content: FeroviaTextField(controller: _reason, label: 'Reason (required)', tag: 'batch_detail_reject_reason_input'),
        actions: [
          TextButton(key: const Key('batch_detail_reject_cancel_btn'), onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
          TextButton(
              key: const Key('batch_detail_reject_confirm_btn'),
              onPressed: () => Navigator.pop(context, _reason.text.trim()),
              child: const Text('Reject', style: TextStyle(color: statusCritical))),
        ],
      );
}
