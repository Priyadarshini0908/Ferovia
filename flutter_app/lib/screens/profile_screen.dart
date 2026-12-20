import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:qr_flutter/qr_flutter.dart';

import '../config.dart';
import '../models/profile.dart';
import '../models/user.dart';
import '../policy/role_policy.dart';
import '../state/auth_controller.dart';
import '../state/prefs_controller.dart';
import '../state/profile_controller.dart';
import '../state/theme_controller.dart';
import '../theme.dart';
import '../widgets/common.dart';
import '../widgets/signature_pad.dart';
import 'settings_screen.dart';

String initialsOf(User? u) {
  final name = (u?.fullName.trim().isNotEmpty ?? false) ? u!.fullName.trim() : (u?.email.split('@').first ?? '?');
  final parts = name.split(RegExp(r'[\s._-]+')).where((p) => p.isNotEmpty).toList();
  if (parts.isEmpty) return '?';
  if (parts.length == 1) return parts.first.substring(0, parts.first.length >= 2 ? 2 : 1).toUpperCase();
  return (parts.first[0] + parts.last[0]).toUpperCase();
}

/// Redesigned profile: gradient header, ID badge with QR, stats, training, signature, activity, permissions, preferences.
class ProfileScreen extends StatelessWidget {
  const ProfileScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final me = context.watch<AuthController>().user;
    final pc = context.watch<ProfileController>();
    final perms = context.watch<AuthController>().permissions;
    final title = RolePolicy.title(me?.designation ?? '', me?.role ?? '');
    return RefreshIndicator(
      onRefresh: () async {
        await context.read<AuthController>().refreshProfile();
        await pc.load();
      },
      child: ListView(padding: const EdgeInsets.fromLTRB(16, 16, 16, 28), children: [
        const AppTopBar(),
        const SizedBox(height: 12),
        tagged('settings_page_title_text', Text('Settings', style: Theme.of(context).textTheme.headlineMedium?.copyWith(color: context.fx.accent)), label: 'Settings'),
        const SizedBox(height: 4),
        tagged('profile_title_text', Text('My account', style: Theme.of(context).textTheme.titleLarge), label: 'My account'),
        const SizedBox(height: 12),
        _Header(me: me, title: title),
        const SizedBox(height: 14),
        _IdBadge(me: me, title: title),
        const SectionTitle('Activity in numbers', 'profile_stats_title'),
        _Stats(stats: pc.stats),
        const SectionTitle('Training and certifications', 'profile_certs_title'),
        _Certs(pc: pc),
        const SectionTitle('Digital signature', 'profile_signature_title'),
        _SignatureCard(pc: pc),
        const SectionTitle('Recent activity', 'profile_activity_title'),
        _Activity(pc: pc),
        const SectionTitle('What I may do', 'profile_permissions_title'),
        _Permissions(granted: perms),
        const SectionTitle('Preferences', 'profile_prefs_title'),
        const _Preferences(),
        const SizedBox(height: 14),
        PrimaryButton(text: 'Sign out', tag: 'profile_logout_btn', icon: Icons.logout, onPressed: () => context.read<AuthController>().logout()),
        if (RolePolicy.canManageUsers(perms)) ...[
          const SectionTitle('Users and employees', 'settings_users_title'),
          SecondaryButton(
            text: 'Open users and employees',
            tag: 'profile_settings_btn',
            icon: Icons.groups_outlined,
            onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const SettingsScreen(initialTab: 0))),
          ),
          const SectionTitle('Roles and permissions', 'settings_roles_title'),
          SecondaryButton(
            text: 'Open roles and permissions',
            tag: 'settings_roles_btn',
            icon: Icons.admin_panel_settings_outlined,
            onPressed: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const SettingsScreen(initialTab: 1))),
          ),
        ],
        const SectionTitle('About', 'settings_about_title'),
        Center(child: tagged('profile_version_text', Text('Ferovia $kAppVersion', style: TextStyle(color: context.fx.textMuted, fontSize: 12)), label: 'App version $kAppVersion')),
      ]),
    );
  }
}

class _Header extends StatelessWidget {
  final User? me;
  final String title;
  const _Header({required this.me, required this.title});
  @override
  Widget build(BuildContext context) {
    final name = (me?.fullName.isNotEmpty ?? false) ? me!.fullName : (me?.email ?? '');
    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(24),
        gradient: const LinearGradient(colors: [brandNavy2, brandTeal], begin: Alignment.topLeft, end: Alignment.bottomRight),
        boxShadow: [BoxShadow(color: brandNavy2.withValues(alpha: 0.28), blurRadius: 18, offset: const Offset(0, 8))],
      ),
      child: Row(children: [
        tagged(
          'profile_avatar',
          CircleAvatar(
            radius: 34,
            backgroundColor: Colors.white.withValues(alpha: 0.22),
            child: Text(initialsOf(me), style: const TextStyle(color: Colors.white, fontSize: 24, fontWeight: FontWeight.w700)),
          ),
          label: 'Avatar ${initialsOf(me)}',
        ),
        const SizedBox(width: 16),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            tagged('profile_name_text', Text(name, style: const TextStyle(color: Colors.white, fontSize: 20, fontWeight: FontWeight.w700)), label: name),
            const SizedBox(height: 2),
            tagged('profile_email_text', Text(me?.email ?? '', style: const TextStyle(color: Colors.white70, fontSize: 12.5)), label: me?.email),
            const SizedBox(height: 8),
            Wrap(spacing: 6, runSpacing: 6, children: [
              RoleBadge(title, tag: 'profile_role_badge'),
              if (me?.department.isNotEmpty ?? false)
                tagged('profile_department_text', PillChip(me!.department, color: Colors.white, icon: Icons.apartment), label: 'Department ${me!.department}'),
            ]),
          ]),
        ),
      ]),
    );
  }
}

class _IdBadge extends StatelessWidget {
  final User? me;
  final String title;
  const _IdBadge({required this.me, required this.title});
  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    final id = me?.employeeId ?? '';
    return AppCard(
      tag: 'profile_id_badge',
      label: 'Digital ID badge',
      child: Row(children: [
        // A real QR code must stay dark on white to be scannable. With no employee ID there is nothing to scan, so the placeholder takes the
        // theme's own surface and border instead of a white block on a dark page.
        Container(
          width: 92,
          height: 92,
          padding: const EdgeInsets.all(6),
          decoration: id.isEmpty
              ? BoxDecoration(color: fx.surfaceAlt, borderRadius: BorderRadius.circular(14), border: Border.all(color: fx.border, width: 1.5))
              : BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(14)),
          child: id.isEmpty
              ? Center(child: tagged('profile_qr_placeholder', Icon(Icons.qr_code_2, size: 44, color: fx.textMuted), label: 'No QR code yet'))
              : tagged('profile_qr_code', QrImageView(data: id, padding: EdgeInsets.zero, backgroundColor: Colors.white), label: 'QR code of employee ID $id'),
        ),
        const SizedBox(width: 16),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('DIGITAL ID BADGE', style: TextStyle(color: fx.textMuted, fontSize: 10.5, letterSpacing: 1.2, fontWeight: FontWeight.w700)),
            const SizedBox(height: 4),
            tagged(
              'profile_employee_id_text',
              Text(id.isEmpty ? 'No employee ID yet' : id, style: Theme.of(context).textTheme.titleLarge),
              label: id.isEmpty ? 'No employee ID yet' : 'Employee ID $id',
            ),
            const SizedBox(height: 2),
            Text(id.isEmpty ? 'An Admin assigns it.' : 'Scan to identify this account', style: TextStyle(color: fx.textSecondary, fontSize: 12.5)),
          ]),
        ),
      ]),
    );
  }
}

class _Stats extends StatelessWidget {
  final ProfileStats stats;
  const _Stats({required this.stats});
  @override
  Widget build(BuildContext context) {
    final items = [
      ('profile_stat_batches', 'Batches', stats.batches, Icons.science_outlined, 'created by me'),
      ('profile_stat_samples', 'Samples', stats.samples, Icons.biotech_outlined, 'added by me'),
      ('profile_stat_alerts', 'Alerts handled', stats.alertsHandled, Icons.notifications_active_outlined, 'acknowledged'),
      ('profile_stat_reports', 'Reports', stats.reports, Icons.picture_as_pdf_outlined, 'downloaded'),
    ];
    final fx = context.fx;
    return Column(children: [
      GridView.count(
        crossAxisCount: 2,
        shrinkWrap: true,
        physics: const NeverScrollableScrollPhysics(),
        mainAxisSpacing: 10,
        crossAxisSpacing: 10,
        childAspectRatio: 1.9,
        children: [
          for (final (tag, label, n, icon, _) in items)
            AppCard(
              tag: tag,
              label: '$label: $n',
              padding: const EdgeInsets.all(12),
              child: Row(children: [
                Icon(icon, color: fx.accent),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text('$n', style: Theme.of(context).textTheme.titleLarge),
                    Text(label, style: TextStyle(color: fx.textSecondary, fontSize: 12), maxLines: 1, overflow: TextOverflow.ellipsis),
                  ]),
                ),
              ]),
            ),
        ],
      ),
      const SizedBox(height: 6),
      tagged(
        'profile_stats_note',
        Text(
          stats.since == null ? 'Counts start from your first recorded action.' : 'Samples, alerts and reports are counted since ${_day(stats.since!.toLocal())}.',
          style: TextStyle(color: fx.textMuted, fontSize: 11),
        ),
      ),
    ]);
  }
}

String _day(DateTime d) => '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
String _ago(DateTime? d) {
  if (d == null) return '';
  final diff = DateTime.now().difference(d);
  if (diff.inMinutes < 1) return 'just now';
  if (diff.inMinutes < 60) return '${diff.inMinutes} min ago';
  if (diff.inHours < 24) return '${diff.inHours} h ago';
  if (diff.inDays < 7) return '${diff.inDays} d ago';
  return _day(d);
}

class _Certs extends StatelessWidget {
  final ProfileController pc;
  const _Certs({required this.pc});
  @override
  Widget build(BuildContext context) {
    if (pc.loading) return const SkeletonList(tag: 'profile_certs_loading', count: 2);
    if (pc.certifications.isEmpty) {
      return const EmptyState(icon: Icons.workspace_premium_outlined, message: 'No training recorded yet.', hint: 'An Admin adds your courses and certificates.', tag: 'profile_certs_empty');
    }
    final remind = context.watch<PrefsController>().certReminders;
    final warn = pc.certifications.where((c) => c.expired || c.state == 'expiring').length;
    return Column(children: [
      if (remind && warn > 0)
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: ErrorBanner('$warn of your certificates ${warn == 1 ? 'is' : 'are'} expired or about to expire.', tag: 'profile_certs_warning'),
        ),
      for (var i = 0; i < pc.certifications.length; i++) _CertTile(i, pc.certifications[i]),
    ]);
  }
}

class _CertTile extends StatelessWidget {
  final int i;
  final Certification c;
  const _CertTile(this.i, this.c);
  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    final (color, text) = switch (c.state) {
      'expired' => (statusCritical, 'EXPIRED ${_day(c.validUntil!)}'),
      'expiring' => (statusWarning, 'Expires in ${c.daysLeft} days'),
      'valid' => (statusSuccess, 'Valid until ${_day(c.validUntil!)}'),
      _ => (statusInfo, 'No expiry'),
    };
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: AppCard(
        tag: 'profile_cert_$i',
        label: '${c.name}: $text',
        accent: c.expired ? statusCritical : null,
        padding: const EdgeInsets.all(12),
        child: Row(children: [
          Icon(c.kind == 'training' ? Icons.school_outlined : Icons.workspace_premium_outlined, color: color),
          const SizedBox(width: 12),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(c.name, style: const TextStyle(fontWeight: FontWeight.w600)),
              if (c.issuer.isNotEmpty) Text(c.issuer, style: TextStyle(color: fx.textSecondary, fontSize: 12)),
            ]),
          ),
          PillChip(text, color: color, tag: 'profile_cert_${i}_state', icon: c.expired ? Icons.warning_amber_rounded : null),
        ]),
      ),
    );
  }
}

class _SignatureCard extends StatelessWidget {
  final ProfileController pc;
  const _SignatureCard({required this.pc});
  @override
  Widget build(BuildContext context) {
    final bytes = pc.signatureBytes;
    final fx = context.fx;
    return AppCard(
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        if (bytes == null)
          tagged('profile_signature_empty', Text('You have not saved a signature yet. Draw it once; it then appears under the samples you QC-verify and in PDF reports.', style: TextStyle(color: fx.textSecondary)))
        else
          tagged(
            'profile_signature_image',
            Container(
              height: 90,
              width: double.infinity,
              padding: const EdgeInsets.all(8),
              decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(14)),
              child: Image.memory(bytes, fit: BoxFit.contain, alignment: Alignment.centerLeft),
            ),
            label: 'Saved signature',
          ),
        const SizedBox(height: 12),
        Row(children: [
          Expanded(
            child: PrimaryButton(
              text: bytes == null ? 'Draw signature' : 'Draw again',
              tag: 'profile_signature_edit_btn',
              icon: Icons.draw_outlined,
              onPressed: () => showModalBottomSheet<void>(
                context: context,
                isScrollControlled: true,
                backgroundColor: context.fx.surface,
                shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(24))),
                builder: (_) => ChangeNotifierProvider.value(value: pc, child: const _SignatureSheet()),
              ),
            ),
          ),
          if (bytes != null) ...[
            const SizedBox(width: 10),
            SizedBox(width: 120, child: SecondaryButton(text: 'Remove', tag: 'profile_signature_remove_btn', onPressed: pc.removeSignature)),
          ],
        ]),
      ]),
    );
  }
}

class _SignatureSheet extends StatefulWidget {
  const _SignatureSheet();
  @override
  State<_SignatureSheet> createState() => _SignatureSheetState();
}

class _SignatureSheetState extends State<_SignatureSheet> {
  final _pad = GlobalKey<SignaturePadState>();
  bool _has = false;

  Future<void> _save() async {
    final nav = Navigator.of(context);
    final pc = context.read<ProfileController>();
    final png = await _pad.currentState?.toPng();
    if (png == null) return;
    final ok = await pc.saveSignature(png);
    if (!mounted) return;
    if (ok) {
      nav.pop();
      showMessage(context, 'Signature saved.');
    }
  }

  @override
  Widget build(BuildContext context) {
    final pc = context.watch<ProfileController>();
    return Padding(
      padding: EdgeInsets.fromLTRB(20, 20, 20, 20 + MediaQuery.of(context).viewInsets.bottom),
      child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('Draw your signature', style: Theme.of(context).textTheme.titleMedium),
        const SizedBox(height: 4),
        Text('Use your finger. It is stored on your account.', style: TextStyle(color: context.fx.textSecondary, fontSize: 12.5)),
        const SizedBox(height: 12),
        SignaturePad(key: _pad, onChanged: (v) => setState(() => _has = v)),
        if (pc.signatureError != null) ...[const SizedBox(height: 8), ErrorBanner(pc.signatureError!, tag: 'profile_signature_error')],
        const SizedBox(height: 12),
        Row(children: [
          Expanded(child: SecondaryButton(text: 'Clear', tag: 'profile_signature_clear_btn', onPressed: () => _pad.currentState?.clear())),
          const SizedBox(width: 10),
          Expanded(child: PrimaryButton(text: 'Save', tag: 'profile_signature_save_btn', loading: pc.signatureBusy, onPressed: _has ? _save : null)),
        ]),
      ]),
    );
  }
}

class _Activity extends StatelessWidget {
  final ProfileController pc;
  const _Activity({required this.pc});
  @override
  Widget build(BuildContext context) {
    if (pc.loading) return const SkeletonList(tag: 'profile_activity_loading', count: 2);
    if (pc.activity.isEmpty) {
      return const EmptyState(icon: Icons.history, message: 'Nothing recorded yet.', hint: 'Your next action will show up here.', tag: 'profile_activity_empty');
    }
    final fx = context.fx;
    return AppCard(
      padding: const EdgeInsets.symmetric(vertical: 6, horizontal: 14),
      child: Column(children: [
        for (var i = 0; i < pc.activity.length; i++)
          tagged(
            'profile_activity_$i',
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 8),
              child: Row(children: [
                Icon(Icons.circle, size: 8, color: fx.accent),
                const SizedBox(width: 10),
                Expanded(child: Text(pc.activity[i].text)),
                Text(_ago(pc.activity[i].at), style: TextStyle(color: fx.textMuted, fontSize: 11.5)),
              ]),
            ),
            label: '${pc.activity[i].text} ${_ago(pc.activity[i].at)}',
          ),
      ]),
    );
  }
}

class _Permissions extends StatelessWidget {
  final Set<String> granted;
  const _Permissions({required this.granted});
  @override
  Widget build(BuildContext context) {
    final fx = context.fx;
    return AppCard(
      child: Wrap(spacing: 8, runSpacing: 8, children: [
        for (final e in RolePolicy.permissionLabels.entries)
          tagged(
            'profile_perm_${e.key.replaceAll('.', '_')}',
            Tooltip(
              message: e.value,
              child: PillChip(
                _short(e.key),
                color: granted.contains(e.key) ? statusSuccess : fx.textMuted,
                icon: granted.contains(e.key) ? Icons.check_circle_outline : Icons.lock_outline,
              ),
            ),
            label: '${e.value}: ${granted.contains(e.key) ? 'allowed' : 'not allowed'}',
          ),
      ]),
    );
  }

  static String _short(String code) => code.split('.').map((p) => p.replaceAll('_', ' ')).join(' · ');
}

class _Preferences extends StatelessWidget {
  const _Preferences();
  @override
  Widget build(BuildContext context) {
    final theme = context.watch<ThemeController>();
    final prefs = context.watch<PrefsController>();
    final dark = theme.dark;
    return AppCard(
      padding: const EdgeInsets.symmetric(vertical: 4, horizontal: 6),
      child: Column(children: [
        tagged(
          'profile_dark_mode_switch',
          SwitchListTile(
            value: dark,
            onChanged: (v) => theme.setDark(v),
            title: const Text('Dark theme'),
            subtitle: const Text('Off = light theme'),
            secondary: const Icon(Icons.dark_mode_outlined),
          ),
          label: 'Dark theme',
          container: true,
        ),
        tagged(
          'profile_pref_alert_popups',
          SwitchListTile(
            value: prefs.alertPopups,
            onChanged: prefs.setAlertPopups,
            title: const Text('New-alert message'),
            subtitle: const Text('Show a message when an alert arrives while the app is open'),
            secondary: const Icon(Icons.notifications_active_outlined),
          ),
          label: 'New-alert message',
          container: true,
        ),
        tagged(
          'profile_pref_cert_reminders',
          SwitchListTile(
            value: prefs.certReminders,
            onChanged: prefs.setCertReminders,
            title: const Text('Certificate reminders'),
            subtitle: const Text('Warn when a certificate is expired or ends within 30 days'),
            secondary: const Icon(Icons.workspace_premium_outlined),
          ),
          label: 'Certificate reminders',
          container: true,
        ),
      ]),
    );
  }
}
