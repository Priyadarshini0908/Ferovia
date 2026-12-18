import 'package:flutter/foundation.dart';

import '../api/api_client.dart';
import '../models/user.dart';

enum AuthStatus { unknown, signedOut, signedIn }

class AuthController extends ChangeNotifier {
  final ApiClient api;
  AuthStatus status = AuthStatus.unknown;
  User? user;
  bool busy = false;
  String? error;

  AuthController(this.api) {
    api.onSessionExpired = () {
      user = null;
      status = AuthStatus.signedOut;
      notifyListeners();
    };
  }

  Set<String> get permissions => user?.permissionSet ?? const {};

  /// Called once at start: restores the saved session, if any.
  Future<void> restore() async {
    final s = await api.tokens.read();
    if (s != null && s.isLoggedIn) {
      user = s.user;
      status = AuthStatus.signedIn;
      notifyListeners();
      refreshProfile();
    } else {
      status = AuthStatus.signedOut;
      notifyListeners();
    }
  }

  Future<bool> login(String email, String password) async {
    if (email.trim().isEmpty || password.isEmpty) {
      error = 'Enter your email and password.';
      notifyListeners();
      return false;
    }
    busy = true;
    error = null;
    notifyListeners();
    try {
      user = await api.login(email, password);
      status = AuthStatus.signedIn;
      return true;
    } on ApiException catch (e) {
      error = e.message;
      return false;
    } catch (_) {
      error = 'Network error while signing in.';
      return false;
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  void clearError() {
    if (error != null) {
      error = null;
      notifyListeners();
    }
  }

  /// Re-reads my permissions so buttons follow what an Admin changes.
  Future<void> refreshProfile() async {
    try {
      user = await api.profile();
      notifyListeners();
    } catch (_) {}
  }

  Future<String?> changePassword(String oldPw, String newPw, String confirm) async {
    final problem = PasswordProblem.check(newPw, confirm);
    if (problem != null) return problem;
    try {
      await api.changePassword(oldPw, newPw, confirm);
      await refreshProfile(); // clears must_change_password
      return null;
    } on ApiException catch (e) {
      return e.message;
    }
  }

  Future<void> logout() async {
    await api.logout();
    user = null;
    status = AuthStatus.signedOut;
    notifyListeners();
  }
}

// kept out of the policy file so the controller has no UI imports
class PasswordProblem {
  static String? check(String pw, String confirm) {
    if (pw != confirm) return 'Passwords do not match.';
    final ok = pw.length >= 8 &&
        pw.contains(RegExp(r'[a-z]')) &&
        pw.contains(RegExp(r'[A-Z]')) &&
        pw.contains(RegExp(r'[0-9]')) &&
        pw.contains(RegExp(r'[^a-zA-Z0-9]'));
    return ok ? null : 'At least 8 characters: upper and lower case letters, a number and a symbol.';
  }
}
