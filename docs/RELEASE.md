# Publishing the APK (GitHub Release + QR)

Asset name MUST stay `ferovia.apk` so `releases/latest/download/ferovia.apk` (the QR target) keeps working.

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

## Make the QR work for everyone
Private-repo release assets require a signed-in GitHub account with access, so a stranger scanning the QR gets a 404. Choose one:
1. **Make the repo public** (Settings -> General -> Danger Zone -> Change visibility). Check first that no secrets are committed (Gitleaks scan was clean; env secrets live in Render/GitHub secrets only).
2. Keep it private and host the APK elsewhere (Google Drive "anyone with the link", or a public release-only repo), then regenerate the QR: `python scripts/make_qr.py <url> docs/qr/ferovia-apk-qr.png`.

## Day-of checklist
- Open the Render URL `/api/health/` ~2 minutes before the demo (wakes the free instance).
- Test the QR from a phone not signed into GitHub (mobile data) before presenting.
- Phone: allow "Install unknown apps" for the browser/Chrome when prompted.

## Replace the APK in an existing release (keeps the QR valid)
The QR points to `releases/latest/download/ferovia.apk`, so only the asset must be replaced, with the **same file name**:
- Website: Releases -> `v1.0.0` -> **Edit** (pencil) -> delete the old `ferovia.apk` under assets (x) -> drag the new `dist\ferovia.apk` -> **Update release**.
- gh CLI: `& "C:\Program Files\GitHub CLI\gh.exe" release upload v1.0.0 dist\ferovia.apk --clobber`
Then re-scan the QR on a phone and confirm the new look (Poppins font, flask logo) before presenting. Phones that already installed the old APK update in place (same package, same debug key) only if signed with the same debug keystore, i.e. built on this laptop; otherwise uninstall first.
