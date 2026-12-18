
class Certification {
  final int id;
  final String kind, name, issuer, state;
  final DateTime? issuedOn, validUntil;
  final int? daysLeft;
  final bool expired;
  const Certification({
    this.id = 0,
    this.kind = 'certification',
    this.name = '',
    this.issuer = '',
    this.state = 'no_expiry',
    this.issuedOn,
    this.validUntil,
    this.daysLeft,
    this.expired = false,
  });
  factory Certification.fromJson(Map<String, dynamic> j) => Certification(
        id: (j['id'] as num?)?.toInt() ?? 0,
        kind: j['kind'] as String? ?? 'certification',
        name: j['name'] as String? ?? '',
        issuer: j['issuer'] as String? ?? '',
        state: j['state'] as String? ?? 'no_expiry',
        issuedOn: DateTime.tryParse(j['issued_on'] as String? ?? ''),
        validUntil: DateTime.tryParse(j['valid_until'] as String? ?? ''),
        daysLeft: (j['days_left'] as num?)?.toInt(),
        expired: j['expired'] as bool? ?? false,
      );
}

class ActivityItem {
  final String action, text;
  final DateTime? at;
  const ActivityItem(this.action, this.text, this.at);
  factory ActivityItem.fromJson(Map<String, dynamic> j) =>
      ActivityItem(j['action'] as String? ?? '', j['text'] as String? ?? '', DateTime.tryParse(j['at'] as String? ?? '')?.toLocal());
}

class ProfileStats {
  final int batches, samples, samplesVerified, alertsHandled, reports;
  final DateTime? since;
  const ProfileStats({this.batches = 0, this.samples = 0, this.samplesVerified = 0, this.alertsHandled = 0, this.reports = 0, this.since});
  factory ProfileStats.fromJson(Map<String, dynamic> j) => ProfileStats(
        batches: (j['batches'] as num?)?.toInt() ?? 0,
        samples: (j['samples'] as num?)?.toInt() ?? 0,
        samplesVerified: (j['samples_verified'] as num?)?.toInt() ?? 0,
        alertsHandled: (j['alerts_handled'] as num?)?.toInt() ?? 0,
        reports: (j['reports'] as num?)?.toInt() ?? 0,
        since: DateTime.tryParse(j['since'] as String? ?? ''),
      );
}

class PermissionInfo {
  final String code, label;
  const PermissionInfo(this.code, this.label);
}

class Designation {
  final int id;
  final String name;
  final List<String> permissions;
  const Designation(this.id, this.name, this.permissions);
  factory Designation.fromJson(Map<String, dynamic> j) => Designation(
        (j['id'] as num?)?.toInt() ?? 0,
        j['name'] as String? ?? '',
        ((j['permissions'] as List?) ?? const []).map((e) => e.toString()).toList(),
      );
}

/// A user row of the Admin's Settings screen.
class AccountRow {
  final int id;
  final String email, fullName, role, designation, employeeId, department;
  final int? designationId;
  final bool isActive;
  const AccountRow({
    this.id = 0,
    this.email = '',
    this.fullName = '',
    this.role = 'employee',
    this.designation = '',
    this.employeeId = '',
    this.department = '',
    this.designationId,
    this.isActive = true,
  });
  factory AccountRow.fromJson(Map<String, dynamic> j) => AccountRow(
        id: (j['id'] as num?)?.toInt() ?? 0,
        email: j['email'] as String? ?? '',
        fullName: j['full_name'] as String? ?? '',
        role: j['role'] as String? ?? 'employee',
        designation: j['designation'] as String? ?? '',
        employeeId: j['employee_id'] as String? ?? '',
        department: j['department'] as String? ?? '',
        designationId: (j['designation_id'] as num?)?.toInt(),
        isActive: j['is_active'] as bool? ?? true,
      );
  String get displayName => fullName.isNotEmpty ? fullName : email;
}
