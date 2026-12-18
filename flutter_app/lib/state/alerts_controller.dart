import 'package:flutter/foundation.dart';

import '../api/api_client.dart';
import '../models/batch.dart';

class AlertsController extends ChangeNotifier {
  final ApiClient api;
  List<AlertItem> items = const [];
  bool loading = false;
  bool loadedOnce = false;
  String? error;
  String severity = ''; // '' = all
  int unread = 0;

  AlertsController(this.api);

  static const severities = ['critical', 'warning', 'info'];

  Future<void> load() async {
    loading = true;
    error = null;
    notifyListeners();
    try {
      final j = await api.get('api/alerts/', query: {'severity': severity}, fallback: 'Failed to load alerts.');
      items = ((j as Map<String, dynamic>)['results'] as List? ?? const [])
          .whereType<Map>()
          .map((e) => AlertItem.fromJson(e.cast<String, dynamic>()))
          .toList();
      loadedOnce = true;
    } on ApiException catch (e) {
      error = e.message;
    }
    loading = false;
    notifyListeners();
    refreshUnread();
  }

  Future<void> refreshUnread() async {
    try {
      final j = await api.get('api/alerts/unread-count/') as Map<String, dynamic>;
      final n = (j['unread_count'] as num?)?.toInt() ?? 0;
      if (n != unread) {
        unread = n;
        notifyListeners();
      }
    } catch (_) {}
  }

  void setSeverity(String v) {
    severity = severity == v ? '' : v;
    load();
  }

  /// "Acknowledge": marks the alert as read for everyone (needs the alert.acknowledge permission).
  Future<String?> acknowledge(int id) async {
    try {
      await api.post('api/alerts/$id/mark-read/', fallback: 'Could not acknowledge the alert.');
      items = [for (final a in items) a.id == id ? a.asRead() : a];
      notifyListeners();
      refreshUnread();
      return null;
    } on ApiException catch (e) {
      return e.message;
    }
  }

  void clear() {
    items = const [];
    unread = 0;
    loadedOnce = false;
    notifyListeners();
  }
}
