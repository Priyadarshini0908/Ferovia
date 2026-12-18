import 'package:flutter/foundation.dart';

import '../api/api_client.dart';
import '../models/phase3.dart';

/// AFIE (rule-based findings from the current process values) and the AI advice.
class AdviceController extends ChangeNotifier {
  final ApiClient api;
  List<Organism> organisms = const [];
  AfieResult? afie;
  AiAdvice? advice;
  bool afieBusy = false, adviceBusy = false;
  String? afieError, adviceError;

  AdviceController(this.api);

  Future<void> loadOrganisms() async {
    try {
      final j = await api.get('api/organisms/') as Map<String, dynamic>;
      organisms = ((j['results'] as List?) ?? const []).whereType<Map>().map((e) => Organism.fromJson(e.cast<String, dynamic>())).toList();
      notifyListeners();
    } catch (_) {}
  }

  static double? _n(String? s) => double.tryParse((s ?? '').trim().replaceAll(',', '.'));

  static String? checkProcess(Map<String, String> v, {bool needElapsed = false}) {
    const ranges = {
      'current_temperature': (-10.0, 120.0, 'Current temperature'),
      'target_temperature': (0.0, 100.0, 'Target temperature'),
      'current_ph': (0.0, 14.0, 'Current pH'),
      'target_ph': (0.0, 14.0, 'Target pH'),
      'dissolved_oxygen': (0.0, 100.0, 'Dissolved oxygen'),
    };
    for (final e in ranges.entries) {
      final d = _n(v[e.key]);
      if (d == null) return '${e.value.$3} must be a number.';
      if (d < e.value.$1 || d > e.value.$2) return '${e.value.$3} must be between ${e.value.$1.toStringAsFixed(0)} and ${e.value.$2.toStringAsFixed(0)}.';
    }
    if (needElapsed) {
      final d = _n(v['elapsed_hours']);
      if (d == null) return 'Elapsed hours must be a number.';
      if (d < 0 || d > 5000) return 'Elapsed hours must be between 0 and 5000.';
    }
    return null;
  }

  Future<void> evaluate(Map<String, String> v) async {
    final problem = checkProcess(v, needElapsed: true);
    if (problem != null) {
      afieError = problem;
      notifyListeners();
      return;
    }
    afieBusy = true;
    afieError = null;
    notifyListeners();
    try {
      final j = await api.post('api/afie/evaluate/', body: {
        'current_temperature': _n(v['current_temperature']),
        'target_temperature': _n(v['target_temperature']),
        'current_ph': _n(v['current_ph']),
        'target_ph': _n(v['target_ph']),
        'dissolved_oxygen': _n(v['dissolved_oxygen']),
        'elapsed_hours': _n(v['elapsed_hours']),
        'create_alerts': false,
      }, fallback: 'AFIE could not evaluate the values.');
      afie = AfieResult.fromJson(j as Map<String, dynamic>);
    } on ApiException catch (e) {
      afieError = e.message;
    }
    afieBusy = false;
    notifyListeners();
  }

  Future<void> recommend(String organism, Map<String, String> v) async {
    if (organism.trim().isEmpty) {
      adviceError = 'Choose an organism.';
      notifyListeners();
      return;
    }
    var problem = checkProcess(v);
    final sub = _n(v['substrate_concentration']), bio = _n(v['biomass_concentration']);
    if (problem == null && (sub == null || sub < 0 || sub > 1000)) problem = 'Substrate must be between 0 and 1000.';
    if (problem == null && (bio == null || bio < 0 || bio > 500)) problem = 'Biomass must be between 0 and 500.';
    if (problem != null) {
      adviceError = problem;
      notifyListeners();
      return;
    }
    adviceBusy = true;
    adviceError = null;
    notifyListeners();
    try {
      final j = await api.post('api/ai/recommend/', body: {
        'organism': organism,
        'current_temperature': _n(v['current_temperature']),
        'target_temperature': _n(v['target_temperature']),
        'current_ph': _n(v['current_ph']),
        'target_ph': _n(v['target_ph']),
        'dissolved_oxygen': _n(v['dissolved_oxygen']),
        'substrate_concentration': sub,
        'biomass_concentration': bio,
      }, fallback: 'The advice is not available right now.');
      advice = AiAdvice.fromJson(j as Map<String, dynamic>);
    } on ApiException catch (e) {
      adviceError = e.message;
    }
    adviceBusy = false;
    notifyListeners();
  }
}
