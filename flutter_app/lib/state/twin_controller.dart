import 'package:flutter/foundation.dart';

import '../api/api_client.dart';
import '../models/phase3.dart';

class TwinField {
  final String key, label, def;
  final double min, max;
  const TwinField(this.key, this.label, this.def, this.min, this.max);
}

/// Base (Monod) model inputs, the same limits as the Kotlin app. `key` is the form key; [apiKey] maps to the server name.
const twinFields = [
  TwinField('mu_max', 'µmax (1/h)', '0.45', 0.001, 5),
  TwinField('ks', 'Ks (g/L)', '2.5', 0.001, 200),
  TwinField('y_xs', 'Yxs (g/g)', '0.5', 0.01, 5),
  TwinField('y_px', 'Ypx: product per biomass (g/g)', '0.35', 0, 50),
  TwinField('x0', 'X0 biomass (g/L)', '1', 0.001, 200),
  TwinField('s0', 'S0 substrate (g/L)', '25', 0, 500),
  TwinField('p0', 'P0 product (g/L)', '0', 0, 500),
  TwinField('duration', 'Duration (h)', '24', 0.5, 500),
  TwinField('dt', 'Step dt (h)', '0.5', 0.05, 4),
];

const _apiName = {'mu_max': 'mu_opt', 'y_px': 'alpha', 'duration': 'duration_hours'};

class TwinController extends ChangeNotifier {
  final ApiClient api;
  List<TwinPreset> presets = const [];
  String? preset;
  TwinResult? result;
  bool running = false;
  String? error;

  TwinController(this.api);

  Future<void> loadPresets() async {
    try {
      final j = await api.get('api/digital-twin/v2/presets/') as Map<String, dynamic>;
      presets = ((j['presets'] as List?) ?? const []).whereType<Map>().map((e) => TwinPreset.fromJson(e.cast<String, dynamic>())).toList();
      notifyListeners();
    } catch (_) {}
  }

  /// Form texts for a preset (unknown keys keep the defaults).
  Map<String, String> presetValues(TwinPreset p) => {
        for (final f in twinFields)
          f.key: _fmt(p.params[_apiName[f.key] ?? f.key]) ?? f.def,
      };

  static String? _fmt(dynamic v) {
    if (v is! num) return null;
    final d = v.toDouble();
    return d == d.roundToDouble() ? d.toStringAsFixed(0) : d.toString();
  }

  /// Validates the form like the Kotlin app. Returns (body, error).
  static (Map<String, dynamic>?, String?) buildBody(Map<String, String> values) {
    final n = <String, double>{};
    for (final f in twinFields) {
      final v = double.tryParse((values[f.key] ?? '').trim().replaceAll(',', '.'));
      if (v == null) return (null, '${f.label} must be a number.');
      if (v < f.min || v > f.max) return (null, '${f.label} must be between ${f.min} and ${f.max}.');
      n[f.key] = v;
    }
    if (n['dt']! > n['duration']!) return (null, 'Step dt must not exceed the duration.');
    if (n['duration']! / n['dt']! > 2000) return (null, 'Too many integration steps; increase dt or reduce the duration.');
    return ({for (final f in twinFields) (_apiName[f.key] ?? f.key): n[f.key], 'model': 'base'}, null);
  }

  Future<void> run(Map<String, String> values) async {
    final (body, problem) = buildBody(values);
    if (problem != null) {
      error = problem;
      notifyListeners();
      return;
    }
    running = true;
    error = null;
    notifyListeners();
    try {
      final j = await api.post('api/digital-twin/v2/simulate/', body: body, fallback: 'The simulation failed.');
      result = TwinResult.fromJson(j as Map<String, dynamic>);
    } on ApiException catch (e) {
      error = e.message;
    }
    running = false;
    notifyListeners();
  }

  void selectPreset(String? key) {
    preset = key;
    notifyListeners();
  }
}

/// Exposed for tests: the form check without a controller.
class TwinControllerHelper {
  static (Map<String, dynamic>?, String?) build(Map<String, String> values) => TwinController.buildBody(values);
}
