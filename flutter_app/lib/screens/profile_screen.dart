import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../policy/role_policy.dart';
import '../state/auth_controller.dart';
import '../theme.dart';
import '../widgets/common.dart';

/// Phase 1: who is signed in, and Sign out. (Edit profile, Settings and roles come in the next phase.)
class ProfileScreen extends StatelessWidget {
  const ProfileScreen({super.key});
  @override
  Widget build(BuildContext context) {
    final me = context.watch<AuthController>().user;
    final title = RolePolicy.title(me?.designation ?? '', me?.role ?? '');
    return ListView(padding: const EdgeInsets.all(16), children: [
      const AppTopBar(),
      const SizedBox(height: 12),
      tagged('profile_title_text', Text('Profile', style: Theme.of(context).textTheme.headlineMedium?.copyWith(color: context.fx.accent)),
          label: 'Profile'),
      const SizedBox(height: 12),
      AppCard(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            tagged('profile_name_text', Text(me?.fullName.isNotEmpty == true ? me!.fullName : (me?.email ?? ''), style: Theme.of(context).textTheme.titleMedium)),
            const SizedBox(height: 4),
            tagged('profile_email_text', Text(me?.email ?? '', style: TextStyle(color: context.fx.textSecondary))),
            const SizedBox(height: 8),
            RoleBadge(title, tag: 'profile_role_badge'),
          ]),
      ),
      const SizedBox(height: 16),
      PrimaryButton(text: 'Sign out', tag: 'profile_logout_btn', onPressed: () => context.read<AuthController>().logout()),
    ]);
  }
}
