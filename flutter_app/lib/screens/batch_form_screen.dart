import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../api/api_client.dart';
import '../models/batch.dart';
import '../policy/role_policy.dart';
import '../state/auth_controller.dart';
import '../state/batch_form_controller.dart';
import '../state/batch_form_logic.dart';
import '../theme.dart';
import '../widgets/common.dart';

/// New batch (needs batch.create) or edit an existing one (batch.edit_setpoints).
class BatchFormScreen extends StatelessWidget {
  final Batch? batch;
  const BatchFormScreen({super.key, this.batch});
  @override
  Widget build(BuildContext context) => ChangeNotifierProvider(
        create: (c) => BatchFormController(c.read<ApiClient>())..loadOrganisms(),
        child: _FormBody(batch: batch),
      );
}

class _FormBody extends StatefulWidget {
  final Batch? batch;
  const _FormBody({required this.batch});
  @override
  State<_FormBody> createState() => _FormBodyState();
}

class _FormBodyState extends State<_FormBody> {
  late final TextEditingController _code, _name, _notes, _substrateName;
  late final Map<String, TextEditingController> _num;
  String _organism = '';
  int? _organismRef;
  late String _status;

  bool get _isEdit => widget.batch != null;

  @override
  void initState() {
    super.initState();
    final b = widget.batch;
    String f(double v) => v == v.roundToDouble() ? v.toStringAsFixed(0) : v.toString();
    _code = TextEditingController(text: b?.batchCode ?? '');
    _name = TextEditingController(text: b?.name ?? '');
    _notes = TextEditingController(text: b?.notes ?? '');
    _substrateName = TextEditingController(text: b?.substrateName ?? '');
    _organism = b?.organism ?? '';
    _status = b?.status ?? 'planned';
    final init = b == null
        ? {for (final x in [...batchNumFields, ...batchSciFields]) x.key: x.def}
        : {
            'volume': f(b.volumeLiters),
            'target_temp': f(b.targetTemperature),
            'current_temp': f(b.currentTemperature),
            'target_ph': f(b.targetPh),
            'current_ph': f(b.currentPh),
            'do': f(b.dissolvedOxygen),
            'substrate': f(b.substrateConcentration),
            'biomass': f(b.biomassConcentration),
            's0': '',
            'x0': '',
          };
    _num = {for (final e in init.entries) e.key: TextEditingController(text: e.value)};
  }

  @override
  void dispose() {
    for (final c in [_code, _name, _notes, _substrateName, ..._num.values]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _save() async {
    final perms = context.read<AuthController>().permissions;
    final ctrl = context.read<BatchFormController>();
    final locked = _isEdit ? RolePolicy.lockedFields(perms, widget.batch!.status) : <String>{};
    final check = validateBatchForm(
      code: _code.text,
      name: _name.text,
      organism: _organism,
      status: _status,
      notes: _notes.text,
      nums: {for (final e in _num.entries) e.key: e.value.text},
      substrateName: _substrateName.text,
      organismRef: _organismRef ?? widget.batch?.organismRef,
      locked: locked,
    );
    if (check.error != null) {
      ctrl.setError(check.error);
      showMessage(context, check.error!, error: true); // the banner is at the top, Save is at the bottom
      return;
    }
    var body = check.body!;
    if (_isEdit) {
      // the code is fixed once a batch exists; locked measurement fields are already left out of the body
      body = {...body}..remove('batch_code');
    }
    final saved = await ctrl.save(body, batchId: widget.batch?.id);
    if (saved == null && mounted && ctrl.error != null) showMessage(context, ctrl.error!, error: true);
    if (saved != null && mounted) {
      showMessage(context, _isEdit ? 'Batch saved.' : 'Batch created.');
      Navigator.of(context).pop(saved);
    }
  }

  @override
  Widget build(BuildContext context) {
    final ctrl = context.watch<BatchFormController>();
    final perms = context.watch<AuthController>().permissions;
    final locked = _isEdit ? RolePolicy.lockedFields(perms, widget.batch!.status) : <String>{};
    final statuses = RolePolicy.formStatuses(batchStatuses, perms, _isEdit ? widget.batch!.status : '');
    final orgNames = ctrl.organisms.map((o) => o.name).toList();
    final fx = context.fx;
    return Scaffold(
      appBar: AppBar(
        leading: tagged('batch_form_back_btn', BackButton(onPressed: () => Navigator.of(context).maybePop())),
        title: tagged('batch_form_title_text', Text(_isEdit ? 'Edit batch' : 'New batch')),
      ),
      body: ListView(padding: const EdgeInsets.fromLTRB(16, 4, 16, 32), children: [
        if (ctrl.error != null) ...[ErrorBanner(ctrl.error!, tag: 'batch_form_error_banner'), const SizedBox(height: 12)],
        FeroviaTextField(controller: _code, label: _isEdit ? 'Batch code (cannot be changed)' : 'Batch code', tag: 'batch_form_code_input', prefixIcon: Icons.tag, enabled: !_isEdit),
        const SizedBox(height: 12),
        FeroviaTextField(controller: _name, label: 'Batch name', tag: 'batch_form_name_input', prefixIcon: Icons.label_outline),
        const SizedBox(height: 12),
        tagged(
          'batch_form_organism_dropdown',
          DropdownButtonFormField<String>(
            key: const Key('batch_form_organism_field'),
            value: orgNames.contains(_organism) ? _organism : null,
            isExpanded: true,
            decoration: const InputDecoration(labelText: 'Organism', prefixIcon: Icon(Icons.biotech_outlined)),
            items: [for (final n in orgNames) DropdownMenuItem(value: n, child: Text(n))],
            onChanged: (v) {
              if (v == null) return;
              final o = ctrl.organisms.firstWhere((x) => x.name == v);
              setState(() {
                _organism = v;
                _organismRef = o.id;
              });
            },
          ),
          label: 'Organism',
        ),
        if (_isEdit && _organism.isNotEmpty && !orgNames.contains(_organism))
          Padding(padding: const EdgeInsets.only(top: 6), child: Text('Current organism: $_organism', style: TextStyle(color: fx.textMuted, fontSize: 12))),
        const SizedBox(height: 12),
        tagged(
          'batch_form_status_dropdown',
          DropdownButtonFormField<String>(
            key: const Key('batch_form_status_field'),
            value: statuses.contains(_status) ? _status : null,
            decoration: const InputDecoration(labelText: 'Status', prefixIcon: Icon(Icons.flag_outlined)),
            items: [for (final s in statuses) DropdownMenuItem(value: s, child: Text(s[0].toUpperCase() + s.substring(1)))],
            onChanged: (v) => setState(() => _status = v ?? _status),
          ),
          label: 'Status',
        ),
        const SectionTitle('Process values', 'batch_form_values_title_text'),
        for (final f in batchNumFields)
          Padding(
            padding: const EdgeInsets.only(bottom: 12),
            child: FeroviaTextField(
              controller: _num[f.key]!,
              label: locked.contains(f.key) ? '${f.label} (recorded by readings / samples)' : f.label,
              tag: 'batch_form_${f.key}_input',
              keyboardType: const TextInputType.numberWithOptions(decimal: true, signed: true),
              enabled: !locked.contains(f.key),
            ),
          ),
        const SectionTitle('Starting values for the simulator', 'batch_form_science_title_text'),
        FeroviaTextField(controller: _substrateName, label: 'Substrate name (optional)', tag: 'batch_form_substrate_name_input'),
        const SizedBox(height: 12),
        for (final f in batchSciFields)
          Padding(
            padding: const EdgeInsets.only(bottom: 12),
            child: FeroviaTextField(
              controller: _num[f.key]!,
              label: '${f.label} (optional)',
              tag: 'batch_form_${f.key}_input',
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
            ),
          ),
        FeroviaTextField(controller: _notes, label: 'Notes', tag: 'batch_form_notes_input', maxLines: 3),
        const SizedBox(height: 20),
        PrimaryButton(
          text: _isEdit ? 'Save changes' : 'Create batch',
          tag: 'batch_form_save_btn',
          icon: Icons.save_outlined,
          loading: ctrl.busy,
          onPressed: _save,
        ),
      ]),
    );
  }
}
