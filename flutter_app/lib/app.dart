import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'api/api_client.dart';
import 'api/csv_picker.dart';
import 'api/file_saver.dart';
import 'screens/home_shell.dart';
import 'screens/login_screen.dart';
import 'screens/set_password_screen.dart';
import 'state/advice_controller.dart';
import 'state/alerts_controller.dart';
import 'state/auth_controller.dart';
import 'state/batches_controller.dart';
import 'state/dashboard_controller.dart';
import 'state/sync_controller.dart';
import 'state/twin_controller.dart';
import 'state/prefs_controller.dart';
import 'state/profile_controller.dart';
import 'state/theme_controller.dart';
import 'theme.dart';
import 'widgets/common.dart';

class FeroviaApp extends StatelessWidget {
  final ApiClient api;
  final ThemeController theme;
  final PrefsController prefs;
  final CsvPicker csvPicker;
  final FileSaver fileSaver;
  final Duration syncInterval;
  FeroviaApp({
    super.key,
    required this.api,
    ThemeController? theme,
    PrefsController? prefs,
    CsvPicker? csvPicker,
    FileSaver? fileSaver,
    this.syncInterval = const Duration(seconds: 5),
  })  : theme = theme ?? ThemeController(),
        prefs = prefs ?? PrefsController(),
        csvPicker = csvPicker ?? SystemCsvPicker(),
        fileSaver = fileSaver ?? SystemFileSaver();

  @override
  Widget build(BuildContext context) {
    return MultiProvider(
      providers: [
        Provider<ApiClient>.value(value: api),
        Provider<CsvPicker>.value(value: csvPicker),
        Provider<FileSaver>.value(value: fileSaver),
        ChangeNotifierProvider<ThemeController>.value(value: theme),
        ChangeNotifierProvider<PrefsController>.value(value: prefs),
        ChangeNotifierProvider(create: (_) => AuthController(api)..restore()),
      ],
      child: Consumer<ThemeController>(
        builder: (context, t, _) => MaterialApp(
          title: 'Ferovia',
          debugShowCheckedModeBanner: false,
          theme: feroviaTheme(dark: false),
          darkTheme: feroviaTheme(dark: true),
          themeMode: t.mode,
          home: _Root(syncInterval: syncInterval),
        ),
      ),
    );
  }
}

class _SplashName extends StatelessWidget {
  const _SplashName();
  @override
  Widget build(BuildContext context) => tagged('splash_title_text',
      Text('FEROVIA', style: TextStyle(fontSize: 28, fontWeight: FontWeight.w700, letterSpacing: 28 * 0.12, color: context.fx.dark ? Colors.white : brandNavy)),
      label: 'Ferovia');
}

class _Root extends StatelessWidget {
  final Duration syncInterval;
  const _Root({required this.syncInterval});

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthController>();
    final Widget child;
    switch (auth.status) {
      case AuthStatus.unknown:
        child = const Scaffold(
          key: ValueKey('splash'),
          body: Center(child: Column(mainAxisSize: MainAxisSize.min, children: [FeroviaLogo(height: 120), SizedBox(height: 16), _SplashName(), SizedBox(height: 10), Tagline(tag: 'splash_tagline_text')])),
        );
      case AuthStatus.signedOut:
        child = const LoginScreen(key: ValueKey('login'));
      case AuthStatus.signedIn:
        // a temporary password must be replaced before any other screen exists
        if (auth.user?.mustChangePassword ?? false) {
          child = const SetPasswordScreen(key: ValueKey('set-password'));
        } else {
          // the data controllers live only while signed in, so nothing of one user is shown to the next
          child = _SignedIn(key: ValueKey('app-${auth.user?.id}'), syncInterval: syncInterval);
        }
    }
    return AnimatedSwitcher(duration: const Duration(milliseconds: 300), child: child);
  }
}

class _SignedIn extends StatelessWidget {
  final Duration syncInterval;
  const _SignedIn({super.key, required this.syncInterval});
  @override
  Widget build(BuildContext context) {
    final api = context.read<ApiClient>();
    return MultiProvider(
      providers: [
        ChangeNotifierProvider(create: (_) => SyncController(api, interval: syncInterval)),
        ChangeNotifierProvider(create: (_) => DashboardController(api)),
        ChangeNotifierProvider(create: (_) => BatchesController(api)),
        ChangeNotifierProvider(create: (_) => AlertsController(api)),
        ChangeNotifierProvider(create: (_) => TwinController(api)),
        ChangeNotifierProvider(create: (_) => AdviceController(api)),
        ChangeNotifierProvider(create: (_) => ProfileController(api)..load()),
      ],
      child: const HomeShell(),
    );
  }
}
