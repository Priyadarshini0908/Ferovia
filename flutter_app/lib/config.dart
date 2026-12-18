/// Backend base URL. Set at build time:
///   flutter run --dart-define=API_BASE_URL=http://127.0.0.1:8000/
/// Default is the live Render backend (the same one the Kotlin app and the web use). No secrets live in the app.
const String kApiBaseUrl = String.fromEnvironment(
  'API_BASE_URL',
  defaultValue: 'https://ferovia-backend-knl6.onrender.com/',
);

/// Sync poll interval (the web and the Kotlin app poll every 5 seconds).
const Duration kSyncInterval = Duration(seconds: 5);

/// Shown on the Profile page; keep in step with `version:` in pubspec.yaml.
const String kAppVersion = '1.0.0 (build 1)';
