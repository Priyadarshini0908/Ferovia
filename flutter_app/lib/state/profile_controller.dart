import 'dart:convert';

import 'package:flutter/foundation.dart';

import '../api/api_client.dart';
import '../models/profile.dart';

/// Everything the Profile page shows besides the account itself.
class ProfileController extends ChangeNotifier {
  final ApiClient api;
  List<Certification> certifications = const [];
  List<ActivityItem> activity = const [];
  ProfileStats stats = const ProfileStats();
  String? signatureDataUrl;
  bool loading = true;
  bool signatureBusy = false;
  String? signatureError;
  String? error;

  ProfileController(this.api);

  Future<void> load() async {
    error = null;
    await Future.wait([_certs(), _activity(), _stats(), _signature()]);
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

  Future<void> _signature() async {
    try {
      final j = await api.get('api/auth/signature/') as Map<String, dynamic>;
      signatureDataUrl = j['image'] as String?;
    } catch (_) {}
  }

  /// Saves the drawn signature (PNG bytes). Returns true when stored.
  Future<bool> saveSignature(List<int> png) async {
    signatureBusy = true;
    signatureError = null;
    notifyListeners();
    try {
      final j = await api.put('api/auth/signature/', body: {'image': 'data:image/png;base64,${base64Encode(png)}'},
          fallback: 'Could not save the signature.') as Map<String, dynamic>;
      signatureDataUrl = j['image'] as String?;
      await _activity();
      return true;
    } on ApiException catch (e) {
      signatureError = e.message;
      return false;
    } finally {
      signatureBusy = false;
      notifyListeners();
    }
  }

  Future<void> removeSignature() async {
    try {
      await api.delete('api/auth/signature/');
      signatureDataUrl = null;
      notifyListeners();
    } on ApiException catch (e) {
      signatureError = e.message;
      notifyListeners();
    }
  }

  /// Decoded PNG of the saved signature, or null.
  Uint8List? get signatureBytes {
    final s = signatureDataUrl;
    if (s == null) return null;
    final i = s.indexOf(',');
    try {
      return base64Decode(i >= 0 ? s.substring(i + 1) : s);
    } catch (_) {
      return null;
    }
  }
}
