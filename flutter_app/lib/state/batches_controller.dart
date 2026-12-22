import 'dart:async';

import 'package:flutter/foundation.dart';

import '../api/api_client.dart';
import '../models/batch.dart';

/// The Batches tab: a searchable, filterable, paged list.
class BatchesController extends ChangeNotifier {
  final ApiClient api;
  final List<Batch> items = [];
  bool loading = false;
  bool loadingMore = false;
  bool loadedOnce = false;
  String? error;
  String search = '';
  String status = ''; // '' = all
  String organism = ''; // '' = all organisms
  List<String> organisms = const []; // the organisms that exist (presets), for the dropdown
  int page = 1;
  bool hasNext = false;
  int count = 0;
  Timer? _debounce;
  int _generation = 0;

  BatchesController(this.api);

  static const statuses = ['planned', 'prepared', 'active', 'paused', 'completed', 'downstream', 'released', 'aborted'];

  Future<void> load() async {
    final gen = ++_generation;
    loading = true;
    error = null;
    notifyListeners();
    try {
      final j = await api.get('api/batches/',
          query: {'page': '1', 'page_size': '20', 'search': search.trim(), 'status': status, 'organism': organism},
          fallback: 'Failed to load batches.');
      if (gen != _generation) return; // a newer search replaced this one
      final p = BatchPage.fromJson(j as Map<String, dynamic>);
      items
        ..clear()
        ..addAll(p.items);
      page = 1;
      hasNext = p.hasNext;
      count = p.count;
      loadedOnce = true;
    } on ApiException catch (e) {
      if (gen == _generation) error = e.message;
    }
    if (gen == _generation) {
      loading = false;
      notifyListeners();
    }
  }

  Future<void> loadMore() async {
    if (!hasNext || loadingMore || loading) return;
    loadingMore = true;
    notifyListeners();
    try {
      final j = await api.get('api/batches/',
          query: {'page': '${page + 1}', 'page_size': '20', 'search': search.trim(), 'status': status, 'organism': organism});
      final p = BatchPage.fromJson(j as Map<String, dynamic>);
      items.addAll(p.items);
      page += 1;
      hasNext = p.hasNext;
    } on ApiException catch (e) {
      error = e.message;
    }
    loadingMore = false;
    notifyListeners();
  }

  /// Search as you type: waits for a short pause so every key press does not hit the server.
  void setSearch(String v, {Duration delay = const Duration(milliseconds: 400)}) {
    search = v;
    _debounce?.cancel();
    _debounce = Timer(delay, load);
    notifyListeners();
  }

  /// The organism dropdown is built from the organisms that exist, not typed.
  Future<void> loadOrganisms() async {
    try {
      final j = await api.get('api/organisms/') as Map<String, dynamic>;
      organisms = {for (final e in ((j['results'] as List?) ?? const []).whereType<Map>()) (e['name'] as String? ?? '')}.where((n) => n.isNotEmpty).toList()..sort();
      notifyListeners();
    } on ApiException {
      // the dropdown stays on "All organisms"
    }
  }

  void setOrganism(String v) {
    organism = v;
    load();
  }

  bool get filtered => search.trim().isNotEmpty || status.isNotEmpty || organism.isNotEmpty;

  /// Which filters are on, in words (for the "nothing matches" message).
  String get activeFilters => [
        if (search.trim().isNotEmpty) 'search "${search.trim()}"',
        if (status.isNotEmpty) 'status ${status[0].toUpperCase()}${status.substring(1)}',
        if (organism.isNotEmpty) 'organism $organism',
      ].join(', ');

  void clearFilters() {
    search = '';
    status = '';
    organism = '';
    load();
  }

  void setStatus(String v) {
    status = (status == v) ? '' : v;
    load();
  }

  @override
  void dispose() {
    _debounce?.cancel();
    super.dispose();
  }
}
