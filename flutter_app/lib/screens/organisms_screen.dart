import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../api/api_client.dart';
import '../theme.dart';
import '../widgets/common.dart';

/// The three settings that edit the organism records. They are one set of data shown three ways, so a value changed here is the same value
/// the alerts, the simulator and the sample form use.
enum OrganismSettings {
  /// Everything: limits, growth and product constants, OD conversion. Needs organism.manage.
  presets('Organism presets', 'organisms', 'Typical textbook values used as defaults and alert limits. Edit them for your strain.', [
    ('t_min', 'Tmin (°C)'), ('t_opt', 'Topt (°C)'), ('t_max', 'Tmax (°C)'), ('ph_min', 'pH min'), ('ph_opt', 'pH opt'), ('ph_max', 'pH max'),
    ('do_min', 'DO min (%)'), ('mu_max', 'µmax (1/h)'), ('ks', 'Ks (g/L)'), ('yxs', 'Yxs (g/g)'), ('ypx', 'Ypx (g/g)'), ('kd', 'kd (1/h)'),
    ('m', 'm (g/g/h)'), ('a', 'a (g/g)'), ('b', 'b (g/g/h)'), ('lag_lambda', 'Lag time (h)'), ('gdcw_per_od', 'gDCW per OD600 (g/L)'),
  ]),

  /// The limits that raise alerts: temperature, pH and dissolved oxygen. Needs alert.thresholds (or organism.manage).
  thresholds('Alert thresholds', 'thresholds', 'An alert is raised when a reading leaves these limits for the organism of the batch.', [
    ('t_min', 'Lowest temperature (°C)'), ('t_max', 'Highest temperature (°C)'), ('ph_min', 'Lowest pH'), ('ph_max', 'Highest pH'),
    ('do_min', 'Lowest dissolved oxygen (%)'),
  ]),

  /// Defaults used when a sample is entered. Needs organism.manage.
  sampleDefaults('Sample defaults', 'sample_defaults', 'Used when a lab sample has only an OD600: biomass is estimated as OD600 times this factor and shown as estimated.', [
    ('gdcw_per_od', 'Biomass per OD600 unit (g DCW/L)'),
  ]);

  final String title;
  final String tag;
  final String note;
  final List<(String, String)> fields;
  const OrganismSettings(this.title, this.tag, this.note, this.fields);
}

class OrganismsScreen extends StatefulWidget {
  final OrganismSettings mode;
  const OrganismsScreen({super.key, required this.mode});
  @override
  State<OrganismsScreen> createState() => _OrganismsScreenState();
}

class _OrganismsScreenState extends State<OrganismsScreen> {
  List<Map<String, dynamic>> _items = const [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final j = await context.read<ApiClient>().get('api/organisms/', fallback: 'Could not load the organisms.');
      final list = j is List ? j : ((j as Map)['results'] as List? ?? const []);
      _items = list.whereType<Map>().map((e) => e.cast<String, dynamic>()).toList();
    } on ApiException catch (e) {
      _error = e.message;
    }
    if (mounted) setState(() => _loading = false);
  }

  @override
  Widget build(BuildContext context) {
    final m = widget.mode;
    return Scaffold(
      appBar: AppBar(title: tagged('${m.tag}_title_text', Text(m.title), label: m.title)),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        tagged('${m.tag}_note_text', Text(m.note, style: TextStyle(color: context.fx.textSecondary, fontSize: 13)), label: m.note),
        const SizedBox(height: 12),
        if (_loading || _error != null) LoadState(loading: _loading, error: _error, prefix: m.tag, onRetry: _load),
        if (!_loading && _error == null && _items.isEmpty) tagged('${m.tag}_empty', const Text('No organisms yet.'), label: 'No organisms yet.'),
        for (var i = 0; i < _items.length; i++) _OrganismCard(key: ValueKey('${m.tag}_${_items[i]['id']}'), index: i, mode: m, item: _items[i]),
      ]),
    );
  }
}

class _OrganismCard extends StatefulWidget {
  final int index;
  final OrganismSettings mode;
  final Map<String, dynamic> item;
  const _OrganismCard({super.key, required this.index, required this.mode, required this.item});
  @override
  State<_OrganismCard> createState() => _OrganismCardState();
}

class _OrganismCardState extends State<_OrganismCard> {
  late final Map<String, TextEditingController> _c = {
    for (final f in widget.mode.fields) f.$1: TextEditingController(text: _show(widget.item[f.$1])),
  };
  bool _busy = false;
  String? _error, _saved;

  static String _show(Object? v) => v == null ? '' : (v is num && v == v.roundToDouble() ? v.toStringAsFixed(0) : '$v');

  @override
  void dispose() {
    for (final c in _c.values) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _save() async {
    final body = <String, dynamic>{};
    for (final f in widget.mode.fields) {
      final v = double.tryParse(_c[f.$1]!.text.trim());
      if (v == null) {
        setState(() {
          _error = '${f.$2} must be a number.';
          _saved = null;
        });
        return;
      }
      body[f.$1] = v;
    }
    setState(() {
      _busy = true;
      _error = null;
      _saved = null;
    });
    try {
      await context.read<ApiClient>().patch('api/organisms/${widget.item['id']}/', body: body, fallback: 'Could not save.');
      _saved = '${widget.item['name']} saved.';
    } on ApiException catch (e) {
      _error = e.message;
    }
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final t = widget.mode.tag, i = widget.index;
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: AppCard(
        tag: '${t}_item_${i}_card',
        label: '${widget.item['name']}',
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('${widget.item['name']}', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 8),
          for (final f in widget.mode.fields)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: FeroviaTextField(
                controller: _c[f.$1]!,
                label: f.$2,
                tag: '${t}_item_${i}_${f.$1}_input',
                keyboardType: const TextInputType.numberWithOptions(decimal: true, signed: true),
              ),
            ),
          if (_error != null) ErrorBanner(_error!, tag: '${t}_item_${i}_error'),
          if (_saved != null) tagged('${t}_item_${i}_saved_text', Text(_saved!, style: const TextStyle(color: statusSuccess)), label: _saved),
          const SizedBox(height: 4),
          PrimaryButton(text: 'Save', tag: '${t}_item_${i}_save_btn', loading: _busy, onPressed: _save),
        ]),
      ),
    );
  }
}
