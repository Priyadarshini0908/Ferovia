import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../state/auth_controller.dart';
import '../theme.dart';
import '../widgets/common.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _email = TextEditingController();
  final _password = TextEditingController();

  @override
  void dispose() {
    _email.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    FocusScope.of(context).unfocus();
    await context.read<AuthController>().login(_email.text, _password.text);
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthController>();
    return Scaffold(
            body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
              const FeroviaLogo(height: 110),
              const SizedBox(height: 8),
              tagged('login_title_text',
                  const Text('Ferovia', style: TextStyle(fontSize: 24, fontWeight: FontWeight.w700, color: tealPrimary)),
                  label: 'Ferovia'),
              tagged('login_subtitle_text',
                  Text('FermentIQ Bioprocess Monitor', style: TextStyle(fontSize: 13, color: context.fx.textSecondary)),
                  label: 'FermentIQ Bioprocess Monitor'),
              const SizedBox(height: 24),
              AppCard(
                padding: const EdgeInsets.all(20),
                child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                    Text('Sign In', style: Theme.of(context).textTheme.titleLarge),
                    const SizedBox(height: 14),
                    if (auth.error != null) ...[
                      ErrorBanner(auth.error!, tag: 'login_error_banner'),
                      const SizedBox(height: 14),
                    ],
                    FeroviaTextField(
                      controller: _email,
                      label: 'Email',
                      tag: 'login_email_input',
                      keyboardType: TextInputType.emailAddress,
                      textInputAction: TextInputAction.next,
                      onChanged: (_) => auth.clearError(),
                    ),
                    const SizedBox(height: 14),
                    FeroviaTextField(
                      controller: _password,
                      label: 'Password',
                      tag: 'login_password_input',
                      isPassword: true,
                      keyboardType: TextInputType.visiblePassword,
                      textInputAction: TextInputAction.done,
                      onSubmitted: (_) => _submit(),
                      onChanged: (_) => auth.clearError(),
                    ),
                    const SizedBox(height: 14),
                    PrimaryButton(text: 'Sign In', tag: 'login_submit_btn', loading: auth.busy, onPressed: _submit),
                    const SizedBox(height: 14),
                    Center(
                      child: Text('Accounts are created by your administrator.',
                          textAlign: TextAlign.center, style: TextStyle(color: context.fx.textSecondary, fontSize: 13)),
                    ),
                  ]),
              ),
            ]),
          ),
        ),
      ),
    );
  }
}
