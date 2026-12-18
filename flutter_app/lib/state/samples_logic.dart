/// Sample entry rules, the same as the Kotlin app (validateSample).
class SampleField {
  final String key, label;
  final double min, max;
  final bool required;
  const SampleField(this.key, this.label, this.min, this.max, {this.required = false});
}

const sampleFields = [
  SampleField('time_h', 'Time (h)', 0, 5000, required: true),
  SampleField('biomass_g_l', 'Biomass (g DCW/L)', 0, 500),
  SampleField('od600', 'OD600 (AU, estimated biomass)', 0, 1000),
  SampleField('substrate_g_l', 'Substrate (g/L)', 0, 1000),
  SampleField('product_g_l', 'Product (g/L)', 0, 500),
];

class SampleCheck {
  final Map<String, dynamic>? body;
  final String? error;
  const SampleCheck.ok(this.body) : error = null;
  const SampleCheck.bad(this.error) : body = null;
}

/// [forEdit]: blank measurements are sent as explicit nulls so they can be cleared.
SampleCheck validateSample(Map<String, String> values, {bool forEdit = false}) {
  final d = <String, double>{};
  for (final f in sampleFields) {
    final raw = (values[f.key] ?? '').trim().replaceAll(',', '.');
    if (raw.isEmpty) {
      if (f.required) return SampleCheck.bad('${f.label} is required.');
      continue;
    }
    final v = double.tryParse(raw);
    if (v == null) return SampleCheck.bad('${f.label} must be a number.');
    if (v < f.min || v > f.max) return SampleCheck.bad('${f.label} must be between ${f.min.toStringAsFixed(0)} and ${f.max.toStringAsFixed(0)}.');
    d[f.key] = v;
  }
  if (d['biomass_g_l'] == null && d['od600'] == null) {
    return const SampleCheck.bad('Enter biomass (g DCW/L) or OD600: either one is enough. Substrate and product are optional.');
  }
  final body = <String, dynamic>{'time_h': d['time_h']};
  for (final k in ['biomass_g_l', 'od600', 'substrate_g_l', 'product_g_l']) {
    if (d[k] != null) {
      body[k] = d[k];
    } else if (forEdit) {
      body[k] = null;
    }
  }
  body['biomass_method'] = d['biomass_g_l'] != null ? 'DCW' : 'OD600';
  return SampleCheck.ok(body);
}
