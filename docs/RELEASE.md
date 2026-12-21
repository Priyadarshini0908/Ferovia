> **Earlier version.** This page describes the first, native Kotlin (Android) version of Ferovia, kept for reference and because its Appium suite is still part of the project. The current phone app is the Flutter app (`flutter_app/`) and there is also a web app; see the README and `docs/CODE_MAP.md`. Nothing here is distributed as an APK.

# Publishing an APK (GitHub Release)

Asset name MUST stay `ferovia.apk` so `releases/latest/download/ferovia.apk` keeps working.

> **Current release: v1.1.0** (the Flutter phone app, release build, built from `flutter_app/` with `flutter build apk --release`; copy `build/app/outputs/flutter-apk/app-release.apk` to `dist/ferovia.apk` and attach it). The v1.0.0 asset was an early Kotlin build and is superseded; `releases/latest/download/ferovia.apk` serves v1.1.0. The Build section below describes the Kotlin app's build.

## Build
`$env:API_BASE_URL='https://ferovia-backend-knl6.onrender.com/'; cd app; .\gradlew.bat testDebugUnitTest assembleDebug; copy app\build\outputs\apk\debug\app-debug.apk ..\dist\ferovia.apk`
(debug-signed APK: fine for demos, installs on any phone, not Play-Store signed.)

## Publish with gh (after `gh auth login`)
`& "C:\Program Files\GitHub CLI\gh.exe" release create v1.0.0 dist\ferovia.apk --title "Ferovia v1.0.0" --notes "Debug APK pointing at the Render backend."`

## Publish manually (website)
1. GitHub repo -> **Releases** -> **Draft a new release**.
2. Choose a tag: type `v1.0.0` -> *Create new tag on publish*, target `main`.
3. Title `Ferovia v1.0.0`; drag `dist\ferovia.apk` into the assets box; wait for the upload to finish.
4. **Publish release** (not "pre-release", not draft - `latest` ignores both).

## Who can download it
Private-repo release assets require a signed-in GitHub account with access, so a stranger opening the link gets a 404. Make the repo public (Settings -> General -> Danger Zone -> Change visibility; check first that no secrets are committed, env secrets live in Render/GitHub secrets only) or host the APK elsewhere.

## Day-of checklist
- Open the Render URL `/api/health/` ~2 minutes before the demo (wakes the free instance).
- Open the download link from a phone not signed into GitHub (mobile data) before presenting.
- Phone: allow "Install unknown apps" for the browser/Chrome when prompted.

## Replace the APK in an existing release (keeps the link valid)
The link is `releases/latest/download/ferovia.apk`, so only the asset must be replaced, with the **same file name**:
- Website: Releases -> `v1.0.0` -> **Edit** (pencil) -> delete the old `ferovia.apk` under assets (x) -> drag the new `dist\ferovia.apk` -> **Update release**.
- gh CLI: `& "C:\Program Files\GitHub CLI\gh.exe" release upload v1.0.0 dist\ferovia.apk --clobber`
Then open the link on a phone and confirm the new look (Poppins font, flask logo) before presenting. Phones that already installed the old APK update in place (same package, same debug key) only if signed with the same debug keystore, i.e. built on this laptop; otherwise uninstall first.
