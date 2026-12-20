import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../policy/role_policy.dart';
import '../../state/batch_detail_controller.dart';
import '../../theme.dart';
import '../../widgets/common.dart';
import 'form_sheet.dart';

String _g(dynamic v) => v is num ? (v == v.roundToDouble() ? v.toStringAsFixed(0) : v.toString()) : '$v';

/// What was prepared before the run: media and lots, sterilisation (F0), seed train, probe calibration, strain. The server will not
/// Prepare or Start the batch until all five exist.
class UpstreamTab extends StatelessWidget {
  final Set<String> perms;
  const UpstreamTab({super.key, required this.perms});

  @override
  Widget build(BuildContext context) => ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
        children: children(context),
      );

  List<Widget> children(BuildContext context) {
    final c = context.watch<BatchDetailController>();
    final fx = context.fx;
    final u = c.upstream;
    final status = c.batch?.status ?? '';
    final canEdit = RolePolicy.canRecordUpstream(perms, status) && (u?.editable ?? true);
    if (u == null) {
      return const [EmptyState(icon: Icons.inventory_2_outlined, message: 'Upstream records are not available.', hint: 'Pull down to refresh.', tag: 'batch_upstream_unavailable')];
    }

    Future<void> sheet(String name, String title, List<SheetField> fields, Map<String, dynamic> Function(Map<String, String>) body, {String? note, String? Function(Map<String, String>)? check}) async {
      final ok = await showFieldsSheet(context,
          tag: 'upstream_$name',
          title: title,
          note: note,
          fields: fields,
          onSave: (v) async {
            final problem = check?.call(v);
            if (problem != null) return problem;
            return c.saveUpstream(name, body(v));
          });
      if (ok && context.mounted) showMessage(context, 'Saved.');
    }

    Widget card(String key, String title, IconData icon, bool done, List<Widget> body, VoidCallback? onEdit, String editLabel) => Padding(
          padding: const EdgeInsets.only(bottom: 10),
          child: AppCard(
            accent: done ? statusSuccess : statusWarning,
            tag: 'batch_upstream_${key}_card',
            label: '$title: ${done ? 'recorded' : 'not recorded'}',
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                Icon(icon, size: 18, color: done ? statusSuccess : statusWarning),
                const SizedBox(width: 8),
                Expanded(child: Text(title, style: const TextStyle(fontWeight: FontWeight.w700))),
                PillChip(done ? 'RECORDED' : 'MISSING', color: done ? statusSuccess : statusWarning),
              ]),
              const SizedBox(height: 8),
              if (done) ...body else Text('Nothing recorded yet.', style: TextStyle(fontSize: 13, color: fx.textMuted)),
              if (onEdit != null) ...[
                const SizedBox(height: 10),
                SecondaryButton(text: editLabel, tag: 'batch_upstream_${key}_edit_btn', icon: Icons.edit_outlined, onPressed: c.busy ? null : onEdit),
              ],
            ]),
          ),
        );

    Widget line(String a, String b) => Padding(
        padding: const EdgeInsets.only(bottom: 3),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          SizedBox(width: 110, child: Text(a, style: TextStyle(fontSize: 12, color: fx.textMuted))),
          Expanded(child: Text(b, style: TextStyle(fontSize: 13, color: fx.text))),
        ]));

    final m = u.media, st = u.sterilisation, sd = u.seedTrain, sr = u.strain;
    final ph = u.calibration('ph'), dox = u.calibration('do');
    return [
        const Center(child: Illustration(name: 'checklist', caption: 'Record what went into the batch before it starts.', tag: 'upstream_illustration')),
        AppCard(
          accent: u.ready ? statusSuccess : statusWarning,
          tag: 'batch_upstream_checklist',
          label: u.ready ? 'Upstream checklist complete' : 'Upstream checklist incomplete',
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              Icon(u.ready ? Icons.check_circle : Icons.pending_actions, color: u.ready ? statusSuccess : statusWarning),
              const SizedBox(width: 8),
              Expanded(
                  child: tagged('batch_upstream_status_text',
                      Text(u.ready ? 'Everything is recorded: the batch can be started.' : 'The batch cannot be started yet.', style: const TextStyle(fontWeight: FontWeight.w700)))),
            ]),
            for (final item in u.checklist)
              Padding(
                padding: const EdgeInsets.only(top: 6),
                child: tagged(
                  'batch_upstream_check_${item.key}',
                  Row(children: [
                    Icon(item.done ? Icons.check_box : Icons.check_box_outline_blank, size: 18, color: item.done ? statusSuccess : fx.textMuted),
                    const SizedBox(width: 8),
                    Text(item.label),
                  ]),
                  label: '${item.label}: ${item.done ? 'done' : 'missing'}',
                  container: true,
                ),
              ),
            if (!u.editable) const Padding(padding: EdgeInsets.only(top: 8), child: LegendText('Locked: upstream records cannot change once the batch has started.', tag: 'batch_upstream_locked_text')),
          ]),
        ),
        const SizedBox(height: 12),
        card('media', 'Media and raw-material lots', Icons.science_outlined, m != null, [
          if (m != null) ...[
            line('Medium', '${m['medium_name']}'),
            for (final comp in ((m['components'] as List?) ?? const []).whereType<Map>())
              line('${comp['name']}', '${_g(comp['quantity'])} ${comp['unit']}, lot ${comp['lot_number']}'),
          ],
        ], canEdit ? () => _mediaSheet(context, c) : null, m == null ? 'Record media' : 'Change media'),
        card('sterilisation', 'Sterilisation', Icons.local_fire_department_outlined, st != null, [
          if (st != null) ...[
            line('Temperature', '${_g(st['temperature_c'])} °C for ${_g(st['hold_minutes'])} min'),
            line('F0', '${_g(st['f0_value'])} min (${st['f0_source']})'),
            line('Operator', '${st['recorded_by_name'] ?? ''}'),
          ],
        ], canEdit
            ? () => sheet('sterilisation', 'Sterilisation', const [SheetField('temperature_c', 'Temperature (°C)', initial: '121'), SheetField('hold_minutes', 'Hold time (min)', initial: '20'), SheetField('f0_value', 'Measured F0 (optional)')],
                (v) => {'temperature_c': num0(v['temperature_c']!), 'hold_minutes': num0(v['hold_minutes']!), if (num0(v['f0_value']!) != null) 'f0_value': num0(v['f0_value']!)},
                note: 'F0 is calculated from temperature and hold time unless you enter a measured value.',
                check: (v) => num0(v['temperature_c']!) == null || num0(v['hold_minutes']!) == null ? 'Temperature and hold time must be numbers.' : null)
            : null, st == null ? 'Record sterilisation' : 'Change sterilisation'),
        card('seed_train', 'Seed train', Icons.grass, sd != null, [
          if (sd != null) ...[
            line('Origin', (sd['parent_batch_code'] != null && '${sd['parent_batch_code']}'.isNotEmpty) ? 'parent batch ${sd['parent_batch_code']}' : 'seed ID ${sd['seed_id']}'),
            line('Inoculum', '${_g(sd['inoculum_volume_ml'])} mL'),
            line('OD600', _g(sd['od600'])),
            line('Age', '${_g(sd['age_hours'])} h'),
          ],
        ], canEdit ? () => _seedSheet(context, c) : null, sd == null ? 'Record seed train' : 'Change seed train'),
        card('calibration', 'Probe calibration', Icons.tune, ph != null && dox != null, [
          line('pH probe', ph == null ? 'not recorded' : 'buffers ${_g(ph['buffer_low'])} / ${_g(ph['buffer_high'])} on ${ph['calibrated_on']}'),
          line('DO probe', dox == null ? 'not recorded' : 'zero ${_g(dox['buffer_low'])} / span ${_g(dox['buffer_high'])} on ${dox['calibrated_on']}'),
        ], null, ''),
        if (canEdit)
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: Row(children: [
              Expanded(
                  child: SecondaryButton(
                      text: ph == null ? 'Record pH' : 'Change pH',
                      tag: 'batch_upstream_calibration_ph_btn',
                      onPressed: () => sheet('calibration', 'pH probe calibration',
                          [SheetField('buffer_low', 'Low buffer', initial: ph == null ? '4.01' : _g(ph['buffer_low'])), SheetField('buffer_high', 'High buffer', initial: ph == null ? '7.0' : _g(ph['buffer_high']))],
                          (v) => {'probe': 'ph', 'buffer_low': num0(v['buffer_low']!), 'buffer_high': num0(v['buffer_high']!)},
                          note: 'pH 0 to 14, low below high. Dated today.',
                          check: (v) => num0(v['buffer_low']!) == null || num0(v['buffer_high']!) == null ? 'Buffer values must be numbers.' : null))),
              const SizedBox(width: 10),
              Expanded(
                  child: SecondaryButton(
                      text: dox == null ? 'Record DO' : 'Change DO',
                      tag: 'batch_upstream_calibration_do_btn',
                      onPressed: () => sheet('calibration', 'Dissolved-oxygen probe calibration',
                          [SheetField('buffer_low', 'Zero point (%)', initial: dox == null ? '0' : _g(dox['buffer_low'])), SheetField('buffer_high', 'Span point (%)', initial: dox == null ? '100' : _g(dox['buffer_high']))],
                          (v) => {'probe': 'do', 'buffer_low': num0(v['buffer_low']!), 'buffer_high': num0(v['buffer_high']!)},
                          note: 'Zero 0 to 20, span 50 to 150. Dated today.',
                          check: (v) => num0(v['buffer_low']!) == null || num0(v['buffer_high']!) == null ? 'Calibration points must be numbers.' : null))),
            ]),
          ),
        card('strain', 'Strain', Icons.biotech_outlined, sr != null, [
          if (sr != null) ...[line('Cell bank ID', '${sr['cell_bank_id']}'), line('Passage', _g(sr['passage_number']))],
        ], canEdit
            ? () => sheet('strain', 'Strain reference', [SheetField('cell_bank_id', 'Cell bank ID', number: false, initial: sr == null ? '' : '${sr['cell_bank_id']}'), SheetField('passage_number', 'Passage number', initial: sr == null ? '' : _g(sr['passage_number']))],
                (v) => {'cell_bank_id': v['cell_bank_id'], 'passage_number': num0(v['passage_number']!)?.toInt()},
                check: (v) => v['cell_bank_id']!.isEmpty || num0(v['passage_number']!) == null ? 'Enter the cell bank ID and the passage number.' : null)
            : null, sr == null ? 'Record strain' : 'Change strain'),
        if (!canEdit && !(u.ready))
          LegendText(perms.contains(RolePolicy.upstreamRecord) ? 'Records can only be added while the batch is Planned or Prepared.' : 'Only the Process Operator records upstream data.', tag: 'batch_upstream_readonly_text'),
    ];
  }

  Future<void> _seedSheet(BuildContext context, BatchDetailController c) async {
    final sd = c.upstream?.seedTrain;
    final ok = await showFieldsSheet(context,
        tag: 'upstream_seed_train',
        title: 'Seed train',
        note: 'Give the parent batch code (the seed came from another batch) or a seed ID.',
        fields: [
          SheetField('parent_code', 'Parent batch code (optional)', number: false, initial: '${sd?['parent_batch_code'] ?? ''}'),
          SheetField('seed_id', 'Seed ID (optional)', number: false, initial: '${sd?['seed_id'] ?? ''}'),
          SheetField('inoculum_volume_ml', 'Inoculum volume (mL)', initial: sd == null ? '' : _g(sd['inoculum_volume_ml'])),
          SheetField('od600', 'OD600 of the seed', initial: sd == null ? '' : _g(sd['od600'])),
          SheetField('age_hours', 'Seed age (h)', initial: sd == null ? '' : _g(sd['age_hours'])),
        ],
        onSave: (v) async {
          final vol = num0(v['inoculum_volume_ml']!), od = num0(v['od600']!), age = num0(v['age_hours']!);
          if (vol == null || od == null || age == null) return 'Inoculum volume, OD600 and age must be numbers.';
          if (v['parent_code']!.isEmpty && v['seed_id']!.isEmpty) return 'Give the parent batch code or a seed ID.';
          int? parent;
          if (v['parent_code']!.isNotEmpty) {
            parent = await c.findBatchId(v['parent_code']!);
            if (parent == null) return 'No batch with the code ${v['parent_code']} was found.';
          }
          return c.saveUpstream('seed-train', {
            'parent_batch': parent,
            'seed_id': v['seed_id'],
            'inoculum_volume_ml': vol,
            'od600': od,
            'age_hours': age,
          });
        });
    if (ok && context.mounted) showMessage(context, 'Saved.');
  }

  Future<void> _mediaSheet(BuildContext context, BatchDetailController c) async {
    final ok = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => _MediaSheet(ctrl: c),
    );
    if (ok == true && context.mounted) showMessage(context, 'Saved.');
  }
}

class _MediaSheet extends StatefulWidget {
  final BatchDetailController ctrl;
  const _MediaSheet({required this.ctrl});
  @override
  State<_MediaSheet> createState() => _MediaSheetState();
}

class _MediaSheetState extends State<_MediaSheet> {
  final _name = TextEditingController();
  final List<Map<String, TextEditingController>> _rows = [];
  String? _error;
  bool _busy = false;

  Map<String, TextEditingController> _row([String n = '', String q = '', String u = 'g/L', String lot = '']) =>
      {'name': TextEditingController(text: n), 'quantity': TextEditingController(text: q), 'unit': TextEditingController(text: u), 'lot': TextEditingController(text: lot)};

  @override
  void initState() {
    super.initState();
    final m = widget.ctrl.upstream?.media;
    _name.text = '${m?['medium_name'] ?? ''}';
    final comps = ((m?['components'] as List?) ?? const []).whereType<Map>().toList();
    for (final c in comps) {
      _rows.add(_row('${c['name']}', _g(c['quantity']), '${c['unit']}', '${c['lot_number']}'));
    }
    if (_rows.isEmpty) _rows.add(_row());
  }

  @override
  void dispose() {
    _name.dispose();
    for (final r in _rows) {
      for (final c in r.values) {
        c.dispose();
      }
    }
    super.dispose();
  }

  Future<void> _save() async {
    final comps = <Map<String, dynamic>>[];
    for (final r in _rows) {
      final n = r['name']!.text.trim(), lot = r['lot']!.text.trim(), q = num0(r['quantity']!.text);
      if (n.isEmpty && lot.isEmpty && r['quantity']!.text.trim().isEmpty) continue;
      if (n.isEmpty || lot.isEmpty || q == null) {
        setState(() => _error = 'Every component needs a name, a quantity and a raw-material lot number.');
        return;
      }
      comps.add({'name': n, 'quantity': q, 'unit': r['unit']!.text.trim().isEmpty ? 'g/L' : r['unit']!.text.trim(), 'lot_number': lot});
    }
    if (_name.text.trim().isEmpty) return setState(() => _error = 'Give the medium a name.');
    if (comps.isEmpty) return setState(() => _error = 'Add at least one component with its lot number.');
    setState(() {
      _busy = true;
      _error = null;
    });
    final err = await widget.ctrl.saveUpstream('media', {'medium_name': _name.text.trim(), 'components': comps});
    if (!mounted) return;
    if (err == null) {
      Navigator.of(context).pop(true);
    } else {
      setState(() {
        _busy = false;
        _error = err;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.fromLTRB(16, 0, 16, MediaQuery.of(context).viewInsets.bottom + 16),
      child: SingleChildScrollView(
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text('Media and raw-material lots', style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: 4),
          Text('Every component needs the lot number of the raw material that was used.', style: TextStyle(fontSize: 12, color: context.fx.textMuted)),
          const SizedBox(height: 12),
          if (_error != null) ...[ErrorBanner(_error!, tag: 'upstream_media_error_banner'), const SizedBox(height: 10)],
          FeroviaTextField(controller: _name, label: 'Medium name', tag: 'upstream_media_medium_name_input'),
          const SizedBox(height: 10),
          for (var i = 0; i < _rows.length; i++) ...[
            Text('Component ${i + 1}', style: TextStyle(fontSize: 12, color: context.fx.textMuted)),
            const SizedBox(height: 4),
            FeroviaTextField(controller: _rows[i]['name']!, label: 'Name', tag: 'upstream_media_c${i}_name_input'),
            const SizedBox(height: 6),
            Row(children: [
              Expanded(child: FeroviaTextField(controller: _rows[i]['quantity']!, label: 'Quantity', tag: 'upstream_media_c${i}_quantity_input', keyboardType: const TextInputType.numberWithOptions(decimal: true))),
              const SizedBox(width: 8),
              Expanded(child: FeroviaTextField(controller: _rows[i]['unit']!, label: 'Unit', tag: 'upstream_media_c${i}_unit_input')),
            ]),
            const SizedBox(height: 6),
            FeroviaTextField(controller: _rows[i]['lot']!, label: 'Lot number', tag: 'upstream_media_c${i}_lot_input'),
            const SizedBox(height: 12),
          ],
          SecondaryButton(text: 'Add a component', tag: 'upstream_media_add_component_btn', icon: Icons.add, onPressed: () => setState(() => _rows.add(_row()))),
          const SizedBox(height: 10),
          PrimaryButton(text: 'Save', tag: 'upstream_media_save_btn', icon: Icons.save_outlined, loading: _busy, onPressed: _save),
        ]),
      ),
    );
  }
}
