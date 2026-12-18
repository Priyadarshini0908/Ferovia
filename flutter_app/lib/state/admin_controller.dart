import 'package:flutter/foundation.dart';

import '../api/api_client.dart';
import '../models/profile.dart';

/// Settings for an Admin (user.manage): employees and roles (designations with their permission codes).
class AdminController extends ChangeNotifier {
  final ApiClient api;
  List<AccountRow> users = const [];
  List<Designation> designations = const [];
  List<PermissionInfo> permissions = const [];
  bool loading = true;
  String? error;

  AdminController(this.api);

  Future<void> load() async {
    error = null;
    try {
      final u = await api.get('api/auth/users/', fallback: 'Could not load the employees.') as Map<String, dynamic>;
      users = ((u['results'] as List?) ?? const []).whereType<Map>().map((e) => AccountRow.fromJson(e.cast<String, dynamic>())).toList();
      final d = await api.get('api/auth/designations/', fallback: 'Could not load the roles.');
      final list = d is List ? d : ((d as Map)['results'] as List? ?? const []);
      designations = list.whereType<Map>().map((e) => Designation.fromJson(e.cast<String, dynamic>())).toList();
      final p = await api.get('api/auth/permissions/') as Map<String, dynamic>;
      permissions = ((p['results'] as List?) ?? const [])
          .whereType<Map>()
          .map((e) => PermissionInfo(e['code'] as String? ?? '', e['label'] as String? ?? ''))
          .toList();
    } on ApiException catch (e) {
      error = e.message;
    }
    loading = false;
    notifyListeners();
  }

  /// Runs an admin call; returns (error, reply).
  Future<(String?, Map<String, dynamic>?)> _run(Future<dynamic> Function() call) async {
    try {
      final r = await call();
      await load();
      return (null, r is Map<String, dynamic> ? r : null);
    } on ApiException catch (e) {
      return (e.message, null);
    }
  }

  /// The reply carries the one-time temporary password (`temporary_password`); the caller shows it once, never stores it.
  Future<(String?, Map<String, dynamic>?)> createEmployee({
    required String fullName,
    required String email,
    String phone = '',
    String employeeId = '',
    int? designationId,
  }) {
    if (fullName.trim().isEmpty) return Future.value(('Enter the full name.', null));
    if (!RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(email.trim())) return Future.value(('Enter a valid email address.', null));
    return _run(() => api.post('api/auth/users/', body: {
          'full_name': fullName.trim(),
          'email': email.trim().toLowerCase(),
          'phone': phone.trim(),
          'employee_id': employeeId.trim(),
          'designation_id': designationId,
        }, fallback: 'Unable to create the account.'));
  }

  Future<(String?, Map<String, dynamic>?)> resetPassword(int id) =>
      _run(() => api.post('api/auth/users/$id/reset-password/', fallback: 'Unable to reset the password.'));

  Future<(String?, Map<String, dynamic>?)> setActive(int id, bool active) =>
      _run(() => api.patch('api/auth/users/$id/', body: {'is_active': active}, fallback: 'Unable to change the account.'));

  /// designationId null clears the designation (view-only account).
  Future<(String?, Map<String, dynamic>?)> assignDesignation(int id, int? designationId) =>
      _run(() => api.patch('api/auth/users/$id/', body: {'designation_id': designationId}, fallback: 'Unable to save the designation.'));

  Future<(String?, Map<String, dynamic>?)> setEmployeeId(int id, String employeeId) =>
      _run(() => api.patch('api/auth/users/$id/', body: {'employee_id': employeeId.trim()}, fallback: 'Unable to save the employee ID.'));

  Future<(String?, Map<String, dynamic>?)> addDesignation(String name) {
    if (name.trim().isEmpty) return Future.value(('Enter a name for the role.', null));
    return _run(() => api.post('api/auth/designations/', body: {'name': name.trim(), 'permissions': ['batch.view']}, fallback: 'Unable to add the role.'));
  }

  Future<(String?, Map<String, dynamic>?)> savePermissions(int id, List<String> codes) =>
      _run(() => api.patch('api/auth/designations/$id/', body: {'permissions': codes}, fallback: 'Unable to save the permissions.'));

  // ---- certifications (Admin keeps the training records of every employee) ----
  Future<List<Certification>> certificationsOf(int userId) async {
    final j = await api.get('api/auth/certifications/', query: {'user': '$userId'}) as Map<String, dynamic>;
    return ((j['results'] as List?) ?? const []).whereType<Map>().map((e) => Certification.fromJson(e.cast<String, dynamic>())).toList();
  }

  Future<String?> addCertification({
    required int userId,
    required String name,
    String kind = 'certification',
    String issuer = '',
    String issuedOn = '',
    String validUntil = '',
  }) async {
    if (name.trim().isEmpty) return 'Enter the name of the training or certification.';
    for (final d in [issuedOn, validUntil]) {
      if (d.trim().isNotEmpty && DateTime.tryParse(d.trim()) == null) return 'Dates must look like 2026-12-31.';
    }
    try {
      await api.post('api/auth/certifications/', body: {
        'user': userId,
        'kind': kind,
        'name': name.trim(),
        'issuer': issuer.trim(),
        if (issuedOn.trim().isNotEmpty) 'issued_on': issuedOn.trim(),
        if (validUntil.trim().isNotEmpty) 'valid_until': validUntil.trim(),
      }, fallback: 'Unable to save the certification.');
      return null;
    } on ApiException catch (e) {
      return e.message;
    }
  }

  Future<String?> deleteCertification(int id) async {
    try {
      await api.delete('api/auth/certifications/$id/');
      return null;
    } on ApiException catch (e) {
      return e.message;
    }
  }
}
