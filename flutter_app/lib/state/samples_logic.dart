import '../models/batch.dart';
import '../models/phase3.dart';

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


/// The growth phase as the Overview words it (the server sends lag / exponential / deceleration / stationary / death).
String phaseLabel(String p) => const {
      'lag': 'Lag',
      'exponential': 'Exponential',
      'deceleration': 'Deceleration',
      'stationary': 'Stationary',
      'death': 'Death',
      'unknown': 'Not enough samples yet',
    }[p] ?? p;

/// The server only calculates Yp/s, Yx/s and % of theoretical when the substrate falls by at least this much (g/L).
const minSubstrateDrop = 0.5;

/// Why the yield KPIs are blank, in words, or null when nothing is wrong. A bare dash told the user nothing.
String? yieldDataNote(List<Sample> samples, BatchKpis k) {
  if (k.ypS != null && k.yxS != null) return null;
  final withS = [for (final s in samples) if (s.substrateGL != null && s.productGL != null) s]..sort((a, b) => a.timeH.compareTo(b.timeH));
  if (withS.length < 2) {
    return 'Yp/s, Yx/s and % of theoretical need at least two samples that have both substrate and product.';
  }
  final first = withS.first, last = withS.last;
  final drop = first.substrateGL! - last.substrateGL!;
  if (drop < minSubstrateDrop) {
    String g(double v) => v.toStringAsFixed(1);
    return 'Check data: substrate is ${g(first.substrateGL!)} g/L at t = ${g(first.timeH)} h but ${g(last.substrateGL!)} g/L at '
        't = ${g(last.timeH)} h, so it did not fall (it must drop by at least $minSubstrateDrop g/L). Yields cannot be calculated; '
        'check the t = ${g(last.timeH)} h sample.';
  }
  return null;
}
