import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Notification preferences, kept on this phone. (There is no push service: they control what the open app shows.)
class PrefsController extends ChangeNotifier {
  static const _kPopups = 'pref_alert_popups';
  static const _kCerts = 'pref_cert_reminders';
  final SharedPreferences? _prefs;
  bool alertPopups = true;
  bool certReminders = true;

  PrefsController([this._prefs]) {
    alertPopups = _prefs?.getBool(_kPopups) ?? true;
    certReminders = _prefs?.getBool(_kCerts) ?? true;
  }

  void setAlertPopups(bool v) {
    alertPopups = v;
    _prefs?.setBool(_kPopups, v);
    notifyListeners();
  }

  void setCertReminders(bool v) {
    certReminders = v;
    _prefs?.setBool(_kCerts, v);
    notifyListeners();
  }
}
