# Ferovia (Flutter app)

The Flutter version of the Ferovia / FermentIQ mobile app. It talks to the **same live backend** as the Kotlin app and the web app
(default `https://ferovia-backend-knl6.onrender.com/`), so everything you do here shows up there within about 5 seconds, and the other way round.
Package `com.ferovia.ferovia_flutter`, name on the phone "Ferovia" (same as the Kotlin app; the two apps differ by package) (it installs next to the Kotlin app).

## Open and run in Android Studio

1. Android Studio: **File > Open** and pick the folder `D:\First_Project\flutter_app` (not the repo root).
2. First time only: **File > Settings > Plugins**, install **Flutter** (it adds **Dart**), restart. **Settings > Languages & Frameworks > Flutter**: Flutter SDK path `D:\flutter`.
3. Let it run **Pub get** (banner at the top of `pubspec.yaml`), or in a terminal: `flutter pub get`. If your C: drive is nearly full, set the user environment variable `PUB_CACHE` to `D:\flutter_pub_cache` first (that is what was done here).
4. Plug in the phone (USB debugging on), choose it in the device drop-down at the top, press the green **Run** button. First build takes a few minutes.
5. A different server: **Run > Edit Configurations > Additional run args**: `--dart-define=API_BASE_URL=https://your-server/` .

From a terminal instead: `flutter run -d <device id>` (list with `flutter devices`), or `flutter build apk --debug` (file: `build/app/outputs/flutter-apk/app-debug.apk`).

## Tests

`flutter test` (widget and logic tests with a fake backend; no phone or network needed) and `flutter analyze`.

## What is in it

Login with token refresh, role-driven screens (everything follows the account's permission codes, never role names), Dashboard, Batches (search, status chips, create and edit, detail with charts,
manual and CSV readings, lab samples with QC verify and the verifier's signature, KPIs, PDF report download), Alerts with acknowledge and a badge, Kinetic Simulator (base model and presets),
AFIE and AI advice, Profile (ID badge with QR code, certificates with expiry warning, drawn signature, activity log, stats, permission chips, dark/light, preferences) and, for Admins, Settings (employees, roles, certificates).
Test ids for Appium are set as both `Key` and `Semantics.identifier` using the same names as the Kotlin app's test tags.

Not built: extended-model options and what-if in the simulator, batch photo upload, batch delete, organism/threshold editing, push notifications.
