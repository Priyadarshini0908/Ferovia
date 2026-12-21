> **Earlier version.** This page describes the first, native Kotlin (Android) version of Ferovia, kept for reference and because its Appium suite is still part of the project. The current phone app is the Flutter app (`flutter_app/`) and there is also a web app; see the README and `docs/CODE_MAP.md`. Nothing here is distributed as an APK.

# Install the APK on your phone (USB) and choose the backend

The backend URL is baked into the APK at build time through `API_BASE_URL` (Gradle `BuildConfig`). Rebuild to change it.

## One-time phone setup
1. Settings -> About phone -> tap **Build number** 7 times (enables Developer options).
2. Settings -> Developer options -> turn on **USB debugging**.
3. Plug the phone in via USB, unlock it, accept the **"Allow USB debugging?"** prompt (tick "Always allow").
4. On the laptop (PowerShell): `& "$env:ANDROID_HOME\platform-tools\adb.exe" devices` -> your phone must show as `device` (not `unauthorized`).

## Option A - backend on your laptop (same Wi-Fi)
1. Start the backend listening on all interfaces (from `backend/`, with your `.env` loaded):
   `python manage.py migrate; python manage.py seed_demo; python manage.py runserver 0.0.0.0:8000`
   and add your laptop IP to `DJANGO_ALLOWED_HOSTS` (e.g. `DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,192.168.1.20`).
2. Allow inbound TCP 8000 in Windows Firewall (first run usually prompts; choose *Private networks*).
3. Phone and laptop on the **same Wi-Fi**. Check from the phone browser: `http://<laptop-ip>:8000/api/health/` must return `{"status":"ok",...}`.
4. Build + install: `.\scripts\build_apk.ps1 -Target laptop -Install` (auto-detects the IP) or `-ApiBaseUrl http://192.168.1.20:8000/`.
   Debug builds allow plain-http to LAN IPs (`app/src/debug/res/xml/network_security_config.xml`); release builds do not.

## Option B - backend on Render
1. Deploy per `docs/RENDER_DEPLOY.md`; open `https://<service>.onrender.com/api/health/` once to wake the free instance (~30-60 s).
2. `.\scripts\build_apk.ps1 -Target render -RenderUrl https://<service>.onrender.com -Install`

## Manual install (without the script)
`cd app; $env:API_BASE_URL="https://<service>.onrender.com/"; .\gradlew.bat assembleDebug`
`& "$env:ANDROID_HOME\platform-tools\adb.exe" install -r app\build\outputs\apk\debug\app-debug.apk`

## Troubleshooting
- `adb devices` empty: try another cable/port, set USB mode to File transfer, install the OEM USB driver.
- `INSTALL_FAILED_UPDATE_INCOMPATIBLE`: `adb uninstall com.ferovia.app` then reinstall.
- App shows "Network unavailable": wrong IP, laptop firewall, different Wi-Fi/guest network isolation, or Django `ALLOWED_HOSTS` missing the IP (browser shows 400 DisallowedHost).
- Login works in browser but not app on Render: free instance asleep - open `/api/health/` first and retry.
- Demo accounts: `admin@ferovia.local`, `operator@ferovia.local`, `qc@ferovia.local`, `engineer@ferovia.local` with the `SEED_*_PASSWORD` values you used for `seed_demo` (which variable belongs to which account: README, "Accounts and permissions").
