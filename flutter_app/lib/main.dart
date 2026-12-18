import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api/api_client.dart';
import 'api/token_store.dart';
import 'app.dart';
import 'state/prefs_controller.dart';
import 'state/theme_controller.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final prefs = await SharedPreferences.getInstance();
  runApp(FeroviaApp(api: ApiClient(tokens: SecureTokenStore()), theme: ThemeController(prefs), prefs: PrefsController(prefs)));
}
