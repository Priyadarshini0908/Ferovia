/// Batch form rules, the same limits as the Kotlin app (BatchValidation.kt) and the server.
class NumField {
  final String key, label;
  final double min, max;
  final String def;
  const NumField(this.key, this.label, this.min, this.max, this.def);
}

const batchNumFields = [
  NumField('volume', 'Volume (L)', 0.1, 500000, '500'),
  NumField('target_temp', 'Target temperature (°C)', 0, 100, '30'),
  NumField('current_temp', 'Current temperature (°C)', -10, 120, '30'),
  NumField('target_ph', 'Target pH', 0, 14, '5.5'),
  NumField('current_ph', 'Current pH', 0, 14, '5.5'),
  NumField('do', 'Dissolved oxygen (%)', 0, 100, '45'),
  NumField('substrate', 'Substrate (g/L)', 0, 1000, '20'),
  NumField('biomass', 'Biomass (g/L)', 0, 500, '1'),
];

const batchSciFields = [
  NumField('s0', 'Initial substrate S0 (g/L)', 0, 1000, '20'),
  NumField('x0', 'Initial biomass X0 (g/L)', 0, 500, '1'),
];

const batchStatuses = ['planned', 'prepared', 'active', 'paused', 'completed', 'downstream', 'released', 'aborted'];

class FormCheck {
  final Map<String, dynamic>? body;
  final String? error;
  const FormCheck.ok(this.body) : error = null;
  const FormCheck.bad(this.error) : body = null;
}

/// [locked] fields are left out of the request (an existing batch: only who records a measurement may change it).
FormCheck validateBatchForm({
  required String code,
  required String name,
  required String organism,
  required String status,
  required String notes,
  required Map<String, String> nums,
  String substrateName = '',
  int? organismRef,
  Set<String> locked = const {},
}) {
  if (code.trim().isEmpty) return const FormCheck.bad('Batch code is required.');
  if (code.trim().length > 40) return const FormCheck.bad('Batch code must be at most 40 characters.');
  if (name.trim().isEmpty) return const FormCheck.bad('Batch name is required.');
  if (organism.trim().isEmpty) return const FormCheck.bad('Organism is required.');
  final v = <String, double>{};
  for (final f in batchNumFields) {
    if (locked.contains(f.key)) continue;
    final d = double.tryParse((nums[f.key] ?? '').trim().replaceAll(',', '.'));
    if (d == null) return FormCheck.bad('${f.label} must be a number.');
    if (d < f.min || d > f.max) return FormCheck.bad('${f.label} must be between ${f.min} and ${f.max}.');
    v[f.key] = d;
  }
  final sci = <String, double>{};
  for (final f in batchSciFields) {
    final raw = (nums[f.key] ?? '').trim().replaceAll(',', '.');
    if (raw.isEmpty) continue;
    final d = double.tryParse(raw);
    if (d == null) return FormCheck.bad('${f.label} must be a number.');
    if (d < f.min || d > f.max) return FormCheck.bad('${f.label} must be between ${f.min} and ${f.max}.');
    sci[f.key] = d;
  }
  final body = <String, dynamic>{
    'batch_code': code.trim(),
    'name': name.trim(),
    'organism': organism.trim(),
    'status': status,
    'notes': notes.trim(),
    if (organismRef != null) 'organism_ref': organismRef,
    if (substrateName.trim().isNotEmpty) 'substrate_name': substrateName.trim(),
    if (sci['s0'] != null) 's0_g_l': sci['s0'],
    if (sci['x0'] != null) 'x0_g_l': sci['x0'],
    if (v.containsKey('volume')) 'volume_liters': v['volume'],
    if (v.containsKey('target_temp')) 'target_temperature': v['target_temp'],
    if (v.containsKey('current_temp')) 'current_temperature': v['current_temp'],
    if (v.containsKey('target_ph')) 'target_ph': v['target_ph'],
    if (v.containsKey('current_ph')) 'current_ph': v['current_ph'],
    if (v.containsKey('do')) 'dissolved_oxygen': v['do'],
    if (v.containsKey('substrate')) 'substrate_concentration': v['substrate'],
    if (v.containsKey('biomass')) 'biomass_concentration': v['biomass'],
  };
  return FormCheck.ok(body);
}
