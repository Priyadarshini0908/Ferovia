import 'package:flutter/foundation.dart';

import '../api/api_client.dart';
import '../models/batch.dart';
import '../models/dashboard.dart';

class DashboardController extends ChangeNotifier {
  final ApiClient api;
  bool loading = true;
  String? error;
  DashboardSummary? data;
  Analytics? analytics;
  String organism = '';
  List<BatchSummary> myBatches = const [];
  List<Batch> openBatches = const []; // every batch, for the Home task list

  DashboardController(this.api);

  Future<void> load({required bool withMyBatches}) async {
    loading = true;
    error = null;
    notifyListeners();
    try {
      final j = await api.get('api/dashboard/summary/', fallback: 'Failed to load dashboard.');
      data = DashboardSummary.fromJson(j as Map<String, dynamic>);
    } on ApiException catch (e) {
      error = e.message;
    }
    if (withMyBatches) {
      try {
        final j = await api.get('api/batches/', query: {'mine': 'true', 'page_size': '5'}) as Map<String, dynamic>;
        myBatches = ((j['results'] as List?) ?? const [])
            .whereType<Map>()
            .map((e) => BatchSummary.fromJson(e.cast<String, dynamic>()))
            .toList();
      } catch (_) {}
    }
    try {
      final j = await api.get('api/batches/', query: {'page_size': '100'}) as Map<String, dynamic>;
      openBatches = BatchPage.fromJson(j).items;
    } catch (_) {}
    try {
      final j = await api.get('api/dashboard/analytics/', query: {'variable': 'product_g_l'});
      analytics = Analytics.fromJson(j as Map<String, dynamic>);
      if (!analytics!.organisms.any((o) => o.organism == organism)) {
        organism = analytics!.organisms.isEmpty ? '' : analytics!.organisms.first.organism;
      }
    } catch (_) {}
    loading = false;
    notifyListeners();
  }

  void selectOrganism(String o) {
    organism = o;
    notifyListeners();
  }

  OrganismAnalytics? get selectedOrganism {
    final a = analytics;
    if (a == null) return null;
    for (final o in a.organisms) {
      if (o.organism == organism) return o;
    }
    return null;
  }
}
