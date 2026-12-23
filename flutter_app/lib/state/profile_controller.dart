import 'package:flutter/foundation.dart';

import '../api/api_client.dart';
import '../models/profile.dart';

/// Everything the Profile page shows besides the account itself.
class ProfileController extends ChangeNotifier {
  final ApiClient api;
  List<Certification> certifications = const [];
  List<ActivityItem> activity = const [];
  ProfileStats stats = const ProfileStats();
  bool loading = true;
  String? error;

  ProfileController(this.api);

  Future<void> load() async {
    error = null;
    await Future.wait([_certs(), _activity(), _stats()]);
    loading = false;
    notifyListeners();
  }

  Future<void> _certs() async {
    try {
      final j = await api.get('api/auth/certifications/') as Map<String, dynamic>;
      certifications = ((j['results'] as List?) ?? const []).whereType<Map>().map((e) => Certification.fromJson(e.cast<String, dynamic>())).toList();
    } on ApiException catch (e) {
      error = e.message;
    }
  }

  Future<void> _activity() async {
    try {
      final j = await api.get('api/auth/activity/', query: {'limit': '15'}) as Map<String, dynamic>;
      activity = ((j['results'] as List?) ?? const []).whereType<Map>().map((e) => ActivityItem.fromJson(e.cast<String, dynamic>())).toList();
    } catch (_) {}
  }

  Future<void> _stats() async {
    try {
      stats = ProfileStats.fromJson(await api.get('api/auth/stats/') as Map<String, dynamic>);
    } catch (_) {}
  }
}
