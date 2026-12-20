import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../api/api_client.dart';
import '../models/profile.dart';
import '../policy/role_policy.dart';
import '../state/admin_controller.dart';
import '../state/auth_controller.dart';
import '../theme.dart';
import '../widgets/common.dart';

/// Settings for an Admin: employees (add, role, employee ID, active, reset password, training) and roles with permissions.
class SettingsScreen extends StatelessWidget {
  /// 0 = Users and employees, 1 = Roles and permissions
  final int initialTab;
  const SettingsScreen({super.key, this.initialTab = 0});
  @override
  Widget build(BuildContext context) {
    return ChangeNotifierProvider(
      create: (c) => AdminController(c.read<ApiClient>())..load(),
      child: DefaultTabController(
        length: 2,
        initialIndex: initialTab,
        child: Scaffold(
          appBar: AppBar(
            title: tagged('settings_title_text', const Text('Users and roles'), label: 'Users and roles'),
            bottom: TabBar(tabs: [
              Tab(child: tagged('settings_employees_tab', const Text('Users and employees'))),
              Tab(child: tagged('settings_roles_tab', const Text('Roles and permissions'))),
            ]),
          ),
          body: const TabBarView(children: [_Employees(), _Roles()]),
        ),
      ),
    );
  }
}

Future<void> showTempPassword(BuildContext context, String who, String password) {
  return showDialog<void>(
    context: context,
    barrierDismissible: false,
    builder: (_) => AlertDialog(
      title: const Text('Temporary password'),
      content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('For $who. It is shown once and is not stored anywhere. Give it to them in person; they must change it at first sign-in.'),
        const SizedBox(height: 12),
        tagged('settings_temp_password_text', SelectableText(password, style: const TextStyle(fontFamily: 'monospace', fontSize: 20, fontWeight: FontWeight.w700)), label: 'Temporary password'),
      ]),
      actions: [TextButton(key: const Key('settings_temp_password_close'), onPressed: () => Navigator.pop(context), child: const Text('I have noted it'))],
    ),
  );
}

class _Employees extends StatelessWidget {
  const _Employees();
  @override
  Widget build(BuildContext context) {
    final a = context.watch<AdminController>();
    final myId = context.read<AuthController>().user?.id;
    return RefreshIndicator(
      onRefresh: a.load,
      child: ListView(padding: const EdgeInsets.all(16), children: [
        PrimaryButton(text: 'Add employee', tag: 'settings_add_employee_btn', icon: Icons.person_add_alt, onPressed: () => _addEmployee(context)),
        const SizedBox(height: 12),
        LoadState(loading: a.loading, error: a.error, prefix: 'settings_employees', onRetry: a.load),
        if (!a.loading && a.error == null && a.users.isEmpty)
          const EmptyState(icon: Icons.group_outlined, message: 'No employees yet.', tag: 'settings_employees_empty'),
        for (var i = 0; i < a.users.length; i++)
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: AppCard(
              tag: 'settings_employee_$i',
              label: a.users[i].displayName,
              onTap: () => _manage(context, a.users[i], isMe: a.users[i].id == myId),
              child: Row(children: [
                CircleAvatar(
                  backgroundColor: context.fx.accent.withValues(alpha: 0.18),
                  child: Text(a.users[i].displayName.substring(0, 1).toUpperCase(), style: TextStyle(color: context.fx.accent, fontWeight: FontWeight.w700)),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(a.users[i].displayName, style: const TextStyle(fontWeight: FontWeight.w600)),
                    Text(a.users[i].email, style: TextStyle(color: context.fx.textSecondary, fontSize: 12)),
                  ]),
                ),
                RoleBadge(RolePolicy.title(a.users[i].designation, a.users[i].role), tag: 'settings_employee_${i}_role'),
                if (!a.users[i].isActive) ...[const SizedBox(width: 6), PillChip('OFF', color: statusCritical, tag: 'settings_employee_${i}_inactive')],
              ]),
            ),
          ),
      ]),
    );
  }

  Future<void> _addEmployee(BuildContext context) async {
    final a = context.read<AdminController>();
    final name = TextEditingController(), email = TextEditingController(), phone = TextEditingController(), empId = TextEditingController();
    int? designation;
    String? error;
    final result = await showModalBottomSheet<Map<String, dynamic>>(
      context: context,
      isScrollControlled: true,
      backgroundColor: context.fx.surface,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(24))),
      builder: (sheet) => StatefulBuilder(builder: (sheet, setS) {
        return Padding(
          padding: EdgeInsets.fromLTRB(20, 20, 20, 20 + MediaQuery.of(sheet).viewInsets.bottom),
          child: SingleChildScrollView(
            child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('Add employee', style: Theme.of(sheet).textTheme.titleMedium),
              const SizedBox(height: 12),
              FeroviaTextField(controller: name, label: 'Full name', tag: 'settings_new_name_input'),
              const SizedBox(height: 10),
              FeroviaTextField(controller: email, label: 'Email', tag: 'settings_new_email_input', keyboardType: TextInputType.emailAddress),
              const SizedBox(height: 10),
              FeroviaTextField(controller: phone, label: 'Phone (optional)', tag: 'settings_new_phone_input', keyboardType: TextInputType.phone),
              const SizedBox(height: 10),
              FeroviaTextField(controller: empId, label: 'Employee ID (optional)', tag: 'settings_new_employee_id_input'),
              const SizedBox(height: 10),
              _DesignationPicker(tag: 'settings_new_designation', value: designation, items: a.designations, onChanged: (v) => setS(() => designation = v)),
              if (error != null) ...[const SizedBox(height: 8), ErrorBanner(error!, tag: 'settings_new_error')],
              const SizedBox(height: 14),
              PrimaryButton(
                text: 'Create account',
                tag: 'settings_new_save_btn',
                onPressed: () async {
                  final (err, reply) = await a.createEmployee(
                      fullName: name.text, email: email.text, phone: phone.text, employeeId: empId.text, designationId: designation);
                  if (err != null) {
                    setS(() => error = err);
                    return;
                  }
                  if (sheet.mounted) Navigator.pop(sheet, reply);
                },
              ),
            ]),
          ),
        );
      }),
    );
    if (result != null && context.mounted) {
      await showTempPassword(context, (result['full_name'] as String?)?.isNotEmpty == true ? result['full_name'] as String : (result['email'] as String? ?? ''), result['temporary_password'] as String? ?? '');
    }
  }

  Future<void> _manage(BuildContext context, AccountRow u, {required bool isMe}) {
    final admin = context.read<AdminController>();
    return showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: context.fx.surface,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(24))),
      builder: (_) => ChangeNotifierProvider.value(value: admin, child: _ManageSheet(user: u, isMe: isMe)),
    );
  }
}

class _DesignationPicker extends StatelessWidget {
  final String tag;
  final int? value;
  final List<Designation> items;
  final ValueChanged<int?> onChanged;
  const _DesignationPicker({required this.tag, required this.value, required this.items, required this.onChanged});
  @override
  Widget build(BuildContext context) => tagged(
        tag,
        DropdownButtonFormField<int?>(
          initialValue: items.any((d) => d.id == value) ? value : null,
          isExpanded: true,
          decoration: const InputDecoration(labelText: 'Role (designation)'),
          items: [
            const DropdownMenuItem<int?>(value: null, child: Text('No designation (view only)')),
            for (final d in items) DropdownMenuItem<int?>(value: d.id, child: Text(d.name)),
          ],
          onChanged: onChanged,
        ),
        label: 'Role',
        container: true,
      );
}

class _ManageSheet extends StatefulWidget {
  final AccountRow user;
  final bool isMe;
  const _ManageSheet({required this.user, required this.isMe});
  @override
  State<_ManageSheet> createState() => _ManageSheetState();
}

class _ManageSheetState extends State<_ManageSheet> {
  late final TextEditingController _empId = TextEditingController(text: widget.user.employeeId);
  final _certName = TextEditingController(), _certIssuer = TextEditingController(), _certFrom = TextEditingController(), _certUntil = TextEditingController();
  List<Certification> _certs = const [];
  String? _error;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _loadCerts();
  }

  Future<void> _loadCerts() async {
    try {
      final c = await context.read<AdminController>().certificationsOf(widget.user.id);
      if (mounted) setState(() => _certs = c);
    } catch (_) {}
  }

  Future<void> _do(Future<(String?, Map<String, dynamic>?)> Function() call, {String? done, bool close = true}) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    final nav = Navigator.of(context);
    final (err, reply) = await call();
    if (!mounted) return;
    setState(() => _busy = false);
    if (err != null) {
      setState(() => _error = err);
      return;
    }
    if (reply?['temporary_password'] != null) {
      await showTempPassword(context, widget.user.displayName, reply!['temporary_password'] as String);
    } else if (done != null) {
      showMessage(context, done);
    }
    if (close && mounted) nav.pop();
  }

  @override
  Widget build(BuildContext context) {
    final a = context.watch<AdminController>();
    final u = a.users.firstWhere((x) => x.id == widget.user.id, orElse: () => widget.user);
    return Padding(
      padding: EdgeInsets.fromLTRB(20, 20, 20, 20 + MediaQuery.of(context).viewInsets.bottom),
      child: SingleChildScrollView(
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(u.displayName, style: Theme.of(context).textTheme.titleMedium),
          Text(u.email, style: TextStyle(color: context.fx.textSecondary, fontSize: 12.5)),
          const SizedBox(height: 14),
          _DesignationPicker(
            tag: 'settings_manage_designation',
            value: u.designationId,
            items: a.designations,
            onChanged: _busy ? (_) {} : (v) => _do(() => a.assignDesignation(u.id, v), done: 'Role saved.', close: false),
          ),
          const SizedBox(height: 10),
          Row(children: [
            Expanded(child: FeroviaTextField(controller: _empId, label: 'Employee ID', tag: 'settings_manage_employee_id_input')),
            const SizedBox(width: 8),
            SizedBox(width: 96, child: SecondaryButton(text: 'Save', tag: 'settings_manage_employee_id_save_btn', onPressed: _busy ? null : () => _do(() => a.setEmployeeId(u.id, _empId.text), done: 'Employee ID saved.', close: false))),
          ]),
          if (!widget.isMe) ...[
            tagged(
              'settings_manage_active_switch',
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                value: u.isActive,
                title: const Text('Account active'),
                subtitle: const Text('Off = cannot sign in'),
                onChanged: _busy ? null : (v) => _do(() => a.setActive(u.id, v), done: v ? 'Account activated.' : 'Account deactivated.', close: false),
              ),
              label: 'Account active',
              container: true,
            ),
            SecondaryButton(text: 'Reset password', tag: 'settings_manage_reset_btn', icon: Icons.lock_reset, onPressed: _busy ? null : () => _do(() => a.resetPassword(u.id), close: false)),
          ],
          if (_error != null) ...[const SizedBox(height: 8), ErrorBanner(_error!, tag: 'settings_manage_error')],
          const SectionTitle('Training and certifications', 'settings_manage_certs_title'),
          if (_certs.isEmpty) Text('None recorded.', key: const Key('settings_manage_certs_empty'), style: TextStyle(color: context.fx.textMuted)),
          for (var i = 0; i < _certs.length; i++)
            ListTile(
              key: Key('settings_manage_cert_$i'),
              contentPadding: EdgeInsets.zero,
              dense: true,
              leading: Icon(Icons.workspace_premium_outlined, color: _certs[i].expired ? statusCritical : statusSuccess),
              title: Text(_certs[i].name),
              subtitle: Text(_certs[i].validUntil == null ? 'No expiry' : '${_certs[i].expired ? 'Expired' : 'Valid until'} ${_certs[i].validUntil!.toIso8601String().substring(0, 10)}'),
              trailing: IconButton(
                key: Key('settings_manage_cert_${i}_delete'),
                tooltip: 'Delete',
                icon: const Icon(Icons.delete_outline),
                onPressed: () async {
                  final err = await a.deleteCertification(_certs[i].id);
                  if (err != null) {
                    setState(() => _error = err);
                  } else {
                    _loadCerts();
                  }
                },
              ),
            ),
          const SizedBox(height: 8),
          FeroviaTextField(controller: _certName, label: 'Course or certificate', tag: 'settings_cert_name_input'),
          const SizedBox(height: 8),
          FeroviaTextField(controller: _certIssuer, label: 'Issued by (optional)', tag: 'settings_cert_issuer_input'),
          const SizedBox(height: 8),
          Row(children: [
            Expanded(child: FeroviaTextField(controller: _certFrom, label: 'Issued (YYYY-MM-DD)', tag: 'settings_cert_issued_input')),
            const SizedBox(width: 8),
            Expanded(child: FeroviaTextField(controller: _certUntil, label: 'Valid until', tag: 'settings_cert_until_input')),
          ]),
          const SizedBox(height: 10),
          SecondaryButton(
            text: 'Add certificate',
            tag: 'settings_cert_add_btn',
            icon: Icons.add,
            onPressed: () async {
              final err = await a.addCertification(userId: u.id, name: _certName.text, issuer: _certIssuer.text, issuedOn: _certFrom.text, validUntil: _certUntil.text);
              if (!mounted) return;
              if (err != null) {
                setState(() => _error = err);
              } else {
                setState(() => _error = null);
                _certName.clear();
                _certIssuer.clear();
                _certFrom.clear();
                _certUntil.clear();
                _loadCerts();
              }
            },
          ),
        ]),
      ),
    );
  }
}

class _Roles extends StatelessWidget {
  const _Roles();
  @override
  Widget build(BuildContext context) {
    final a = context.watch<AdminController>();
    return RefreshIndicator(
      onRefresh: a.load,
      child: ListView(padding: const EdgeInsets.all(16), children: [
        PrimaryButton(text: 'Add role', tag: 'settings_add_role_btn', icon: Icons.add_moderator_outlined, onPressed: () => _addRole(context)),
        const SizedBox(height: 12),
        LoadState(loading: a.loading, error: a.error, prefix: 'settings_roles', onRetry: a.load),
        for (var i = 0; i < a.designations.length; i++)
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: AppCard(
              tag: 'settings_role_$i',
              label: a.designations[i].name,
              onTap: () => _editPermissions(context, a.designations[i]),
              child: Row(children: [
                const Icon(Icons.badge_outlined),
                const SizedBox(width: 12),
                Expanded(child: Text(a.designations[i].name, style: const TextStyle(fontWeight: FontWeight.w600))),
                Text('${a.designations[i].permissions.length} permissions', style: TextStyle(color: context.fx.textSecondary, fontSize: 12)),
                const Icon(Icons.chevron_right),
              ]),
            ),
          ),
      ]),
    );
  }

  Future<void> _addRole(BuildContext context) async {
    final a = context.read<AdminController>();
    final name = TextEditingController();
    String? error;
    await showDialog<void>(
      context: context,
      builder: (d) => StatefulBuilder(
        builder: (d, setS) => AlertDialog(
          title: const Text('Add role'),
          content: Column(mainAxisSize: MainAxisSize.min, children: [
            FeroviaTextField(controller: name, label: 'Role name', tag: 'settings_new_role_input'),
            if (error != null) ...[const SizedBox(height: 8), ErrorBanner(error!, tag: 'settings_new_role_error')],
          ]),
          actions: [
            TextButton(onPressed: () => Navigator.pop(d), child: const Text('Cancel')),
            FilledButton(
              key: const Key('settings_new_role_save_btn'),
              onPressed: () async {
                final (err, _) = await a.addDesignation(name.text);
                if (err != null) {
                  setS(() => error = err);
                } else if (d.mounted) {
                  Navigator.pop(d);
                }
              },
              child: const Text('Add'),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _editPermissions(BuildContext context, Designation d) {
    final a = context.read<AdminController>();
    return showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: context.fx.surface,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(24))),
      builder: (_) => _PermissionSheet(admin: a, role: d),
    );
  }
}

class _PermissionSheet extends StatefulWidget {
  final AdminController admin;
  final Designation role;
  const _PermissionSheet({required this.admin, required this.role});
  @override
  State<_PermissionSheet> createState() => _PermissionSheetState();
}

class _PermissionSheetState extends State<_PermissionSheet> {
  late final Set<String> _on = {...widget.role.permissions};
  String? _error;
  bool _busy = false;

  @override
  Widget build(BuildContext context) {
    final perms = widget.admin.permissions.isNotEmpty
        ? widget.admin.permissions
        : RolePolicy.permissionLabels.entries.map((e) => PermissionInfo(e.key, e.value)).toList();
    return DraggableScrollableSheet(
      expand: false,
      initialChildSize: 0.85,
      maxChildSize: 0.95,
      builder: (context, scroll) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 20, 20, 12),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(widget.role.name, style: Theme.of(context).textTheme.titleMedium),
          Text('Tick what this role may do.', style: TextStyle(color: context.fx.textSecondary, fontSize: 12.5)),
          Expanded(
            child: ListView(controller: scroll, children: [
              for (final p in perms)
                tagged(
                  'settings_perm_${p.code.replaceAll('.', '_')}',
                  CheckboxListTile(
                    dense: true,
                    contentPadding: EdgeInsets.zero,
                    value: _on.contains(p.code),
                    title: Text(p.label),
                    subtitle: Text(p.code, style: TextStyle(color: context.fx.textMuted, fontSize: 11)),
                    onChanged: (v) => setState(() => v == true ? _on.add(p.code) : _on.remove(p.code)),
                  ),
                  label: p.label,
                  container: true,
                ),
            ]),
          ),
          if (_error != null) ErrorBanner(_error!, tag: 'settings_perm_error'),
          const SizedBox(height: 8),
          PrimaryButton(
            text: 'Save permissions',
            tag: 'settings_perm_save_btn',
            loading: _busy,
            onPressed: () async {
              setState(() => _busy = true);
              final nav = Navigator.of(context);
              final (err, _) = await widget.admin.savePermissions(widget.role.id, perms.map((p) => p.code).where(_on.contains).toList());
              if (!mounted) return;
              setState(() {
                _busy = false;
                _error = err;
              });
              if (err == null) {
                nav.pop();
                showMessage(nav.context, 'Permissions saved.');
              }
            },
          ),
        ]),
      ),
    );
  }
}
