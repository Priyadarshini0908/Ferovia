class User {
  final int id;
  final String email;
  final String fullName;
  final String role;
  final String organization;
  final String bio;
  final bool isActive;
  final bool mustChangePassword;
  final String designation;
  final List<String> permissions;
  final String employeeId;
  final String department;
  final String phone;

  const User({
    this.id = 0,
    this.email = '',
    this.fullName = '',
    this.role = 'employee',
    this.organization = '',
    this.bio = '',
    this.isActive = true,
    this.mustChangePassword = false,
    this.designation = '',
    this.permissions = const [],
    this.employeeId = '',
    this.department = '',
    this.phone = '',
  });

  factory User.fromJson(Map<String, dynamic> j) => User(
        id: (j['id'] as num?)?.toInt() ?? 0,
        email: j['email'] as String? ?? '',
        fullName: j['full_name'] as String? ?? '',
        role: j['role'] as String? ?? 'employee',
        organization: j['organization'] as String? ?? '',
        bio: j['bio'] as String? ?? '',
        isActive: j['is_active'] as bool? ?? true,
        mustChangePassword: j['must_change_password'] as bool? ?? false,
        designation: j['designation'] as String? ?? '',
        permissions: ((j['permissions'] as List?) ?? const []).map((e) => e.toString()).toList(),
        employeeId: j['employee_id'] as String? ?? '',
        department: j['department'] as String? ?? '',
        phone: j['phone'] as String? ?? '',
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'email': email,
        'full_name': fullName,
        'role': role,
        'organization': organization,
        'bio': bio,
        'is_active': isActive,
        'must_change_password': mustChangePassword,
        'designation': designation,
        'permissions': permissions,
        'employee_id': employeeId,
        'department': department,
        'phone': phone,
      };

  bool get isAdmin => role == 'admin';
  Set<String> get permissionSet => permissions.toSet();
  bool can(String code) => permissions.contains(code);
}
