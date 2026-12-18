import 'package:flutter/foundation.dart';

import '../api/api_client.dart';
import '../models/batch.dart';
import '../models/phase3.dart';

/// Create / edit one batch.
class BatchFormController extends ChangeNotifier {
  final ApiClient api;
  List<Organism> organisms = const [];
  bool busy = false;
  String? error;

  BatchFormController(this.api);

  Future<void> loadOrganisms() async {
    try {
      final j = await api.get('api/organisms/') as Map<String, dynamic>;
      organisms = ((j['results'] as List?) ?? const []).whereType<Map>().map((e) => Organism.fromJson(e.cast<String, dynamic>())).toList();
      notifyListeners();
    } catch (_) {}
  }

  void setError(String? e) {
    error = e;
    notifyListeners();
  }

  /// Saves: a new batch is POSTed, an existing one PATCHed (only the fields the user may change are in [body]).
  Future<Batch?> save(Map<String, dynamic> body, {int? batchId}) async {
    busy = true;
    error = null;
    notifyListeners();
    try {
      final j = batchId == null
          ? await api.post('api/batches/', body: body, fallback: 'Could not create the batch.')
          : await api.patch('api/batches/$batchId/', body: body, fallback: 'Could not save the batch.');
      return Batch.fromJson(j as Map<String, dynamic>);
    } on ApiException catch (e) {
      error = e.message;
      return null;
    } finally {
      busy = false;
      notifyListeners();
    }
  }
}
