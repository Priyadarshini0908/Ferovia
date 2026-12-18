import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../policy/role_policy.dart';
import '../state/auth_controller.dart';
import '../theme.dart';
import '../widgets/common.dart';

/// Shown instead of the app while the account still has a temporary password (the server refuses everything else).
class SetPasswordScreen extends StatefulWidget {
  const SetPasswordScreen({super.key});
  @override
  State<SetPasswordScreen> createState() => _SetPasswordScreenState();
}

class _SetPasswordScreenState extends State<SetPasswordScreen> {
  final _old = TextEditingController();
  final _new = TextEditingController();
  final _confirm = TextEditingController();
  String? _error;
  bool _busy = false;

  Future<void> _save() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    final e = await context.read<AuthController>().changePassword(_old.text, _new.text, _confirm.text);
    if (mounted) {
      setState(() {
        _busy = false;
        _error = e;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            const Center(child: FeroviaLogo(height: 90)),
            const SizedBox(height: 12),
            tagged('set_password_title_text', Text('Choose a new password', style: Theme.of(context).textTheme.titleLarge),
                label: 'Choose a new password'),
            const SizedBox(height: 6),
            Text('Your administrator gave you a temporary password. Set your own to continue.',
                style: TextStyle(color: context.fx.textSecondary)),
            const SizedBox(height: 6),
            Text(PasswordRules.hint, style: TextStyle(color: context.fx.textMuted, fontSize: 12)),
            const SizedBox(height: 16),
            if (_error != null) ...[ErrorBanner(_error!, tag: 'set_password_error_banner'), const SizedBox(height: 12)],
            FeroviaTextField(controller: _old, label: 'Temporary password', tag: 'set_password_old_input', isPassword: true),
            const SizedBox(height: 12),
            FeroviaTextField(controller: _new, label: 'New password', tag: 'set_password_new_input', isPassword: true),
            const SizedBox(height: 12),
            FeroviaTextField(controller: _confirm, label: 'Confirm new password', tag: 'set_password_confirm_input', isPassword: true),
            const SizedBox(height: 16),
            PrimaryButton(text: 'Save password', tag: 'set_password_save_btn', loading: _busy, onPressed: _save),
            const SizedBox(height: 8),
            tagged('set_password_logout_btn',
                TextButton(onPressed: () => context.read<AuthController>().logout(), child: const Text('Sign out')),
                label: 'Sign out'),
          ]),
        ),
      ),
    );
  }
}
