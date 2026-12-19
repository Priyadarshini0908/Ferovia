# Distributing the Flutter app with Firebase App Distribution

Testers install the Flutter app from a **link / QR code** (Firebase App Distribution) instead of receiving an APK file.
The app needs **no Firebase SDK and no `google-services.json`**: Firebase only hosts the build. The app still talks to
the same Render backend as the web app (`flutter_app/lib/config.dart`), so mobile and web stay in sync.

How it fits together: GitHub Actions workflow **"Flutter - Firebase App Distribution"** (`.github/workflows/flutter-distribute.yml`)
analyses, tests and builds the release APK, then uploads it to the Firebase tester group. Run it from
*Actions -> Flutter - Firebase App Distribution -> Run workflow*.

## A. Firebase console (one time, about 10 minutes)

1. Open https://console.firebase.google.com and sign in with your Google account.
2. **Add project** -> name it `Ferovia` -> turn Google Analytics **off** -> **Create project** -> Continue.
3. On the project home page click the **Android icon** (*Add app*).
   - **Android package name:** `com.ferovia.ferovia_flutter` (exactly, it is the app id)
   - App nickname: `Ferovia Flutter`; SHA-1: leave empty -> **Register app**.
   - Skip the rest: on "Download google-services.json" just click **Next** -> **Next** -> **Continue to console**
     (the file is *not* needed).
4. Copy the **App ID**: the gear icon -> **Project settings** -> *Your apps* -> field **App ID**
   (looks like `1:123456789012:android:abcdef0123456789`). This is secret #1, `FIREBASE_APP_ID`.
5. Left menu **Release & Monitor -> App Distribution** -> **Get started**.
6. Tab **Testers & Groups** -> **Add group** -> name `College reviewers`
   (alias must be `college-reviewers`, or change the workflow input) -> **Create group**.
   You may add tester e-mail addresses to it (optional; invite-link users are added automatically).
7. Open the group -> **Invite links** -> **Create invite link** (turn **Auto-approve / "Require approval" OFF**
   so anyone with the link can join immediately) -> **Copy link**. This is the public tester link; send it to me.
   Note: Firebase asks the tester to sign in with a **Google account** on the phone - that cannot be switched off.

## B. Service account for GitHub (one time)

1. Google Cloud console https://console.cloud.google.com -> pick project **Ferovia** (top bar) ->
   **IAM & Admin -> Service accounts** -> **Create service account** -> name `github-distribution` -> **Create and continue**.
2. Role: **Firebase App Distribution Admin** -> **Continue** -> **Done**.
3. Click the new account -> tab **Keys** -> **Add key -> Create new key -> JSON** -> **Create** (a `.json` file downloads).
   Also make sure the **Firebase App Distribution API** is enabled: *APIs & Services -> Library -> "Firebase App Distribution API" -> Enable*.
4. GitHub repo -> **Settings -> Secrets and variables -> Actions -> New repository secret**:
   - `FIREBASE_APP_ID` = the App ID from A.4
   - `FIREBASE_SERVICE_ACCOUNT` = the **whole contents** of the downloaded JSON file
5. Delete the downloaded JSON from your computer (never commit it; `*.json` keys must not be in the repo).

## C. Upload a build

GitHub -> **Actions -> Flutter - Firebase App Distribution -> Run workflow** (defaults are fine). When it is green the
build appears in Firebase under *App Distribution -> Releases*, and testers in the group get an e-mail / the invite link works.
Without the two secrets the workflow still builds the APK (kept as a run artifact) and shows a warning instead of failing.

## D. Tester link and QR code

Paste the invite link (one line) into `docs/qr/firebase-tester-link.txt`, then run `python scripts/make_qr.py`.
It writes `docs/qr/ferovia-flutter-qr.png` (shown in the README). Re-run it only if the link changes.

## Tester's steps (what the college does)

Scan the QR (or open the link) on the Android phone -> sign in with a Google account -> accept the invite ->
tap **Download / Install** (allow "install unknown apps" for the browser/Firebase prompt once) -> open **Ferovia**.
