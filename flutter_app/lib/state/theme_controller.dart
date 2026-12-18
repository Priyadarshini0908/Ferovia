import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Dark / light switch, remembered between launches. Dark is the default (the Ferovia look).
class ThemeController extends ChangeNotifier {
  static const _key = 'theme_dark';
  bool dark = true;
  final SharedPreferences? _prefs;

  ThemeController([this._prefs]) {
    dark = _prefs?.getBool(_key) ?? true;
  }

  ThemeMode get mode => dark ? ThemeMode.dark : ThemeMode.light;

  void setDark(bool v) {
    if (v == dark) return;
    dark = v;
    _prefs?.setBool(_key, v);
    notifyListeners();
  }

  void toggle() => setDark(!dark);
}
