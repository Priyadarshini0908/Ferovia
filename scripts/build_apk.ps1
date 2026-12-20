# EARLIER VERSION: builds the native Kotlin app (app/), kept for reference and for its Appium suite. The current phone app is Flutter (flutter_app/).
<#
.SYNOPSIS  Build the Ferovia debug APK pointing at a chosen backend, optionally install it on a USB phone.
.EXAMPLE   .\scripts\build_apk.ps1 -Target laptop -Install          # auto-detects this laptop's Wi-Fi/LAN IPv4, port 8000
.EXAMPLE   .\scripts\build_apk.ps1 -Target render -RenderUrl https://ferovia-api.onrender.com -Install
.EXAMPLE   .\scripts\build_apk.ps1 -ApiBaseUrl http://192.168.1.20:8000/
#>
param(
  [ValidateSet('laptop', 'render', 'emulator')][string]$Target = 'emulator',
  [string]$ApiBaseUrl,
  [string]$RenderUrl,
  [int]$Port = 8000,
  [switch]$Install
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if (-not $ApiBaseUrl) {
  switch ($Target) {
    'emulator' { $ApiBaseUrl = 'http://10.0.2.2:8000/' }
    'render'   { if (-not $RenderUrl) { throw 'Pass -RenderUrl https://<your-service>.onrender.com' }; $ApiBaseUrl = $RenderUrl }
    'laptop'   {
      $ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -match 'Wi-?Fi|Ethernet' -and $_.IPAddress -notmatch '^(169\.254|127\.)' } | Select-Object -First 1).IPAddress
      if (-not $ip) { throw 'Could not detect a LAN IPv4; pass -ApiBaseUrl http://<ip>:8000/' }
      $ApiBaseUrl = "http://${ip}:$Port/"
    }
  }
}
if (-not $ApiBaseUrl.EndsWith('/')) { $ApiBaseUrl += '/' }
if ($Target -eq 'render' -and $ApiBaseUrl -notmatch '^https://') { throw 'Render URL must be https://' }
Write-Host "Building APK with API_BASE_URL=$ApiBaseUrl"
$env:API_BASE_URL = $ApiBaseUrl
Push-Location (Join-Path $root 'app')
try { & .\gradlew.bat assembleDebug --no-daemon; if ($LASTEXITCODE) { throw 'gradle build failed' } } finally { Pop-Location }
$apk = Join-Path $root 'app\app\build\outputs\apk\debug\app-debug.apk'
Write-Host "APK: $apk"
if ($Install) {
  $adb = Join-Path $env:ANDROID_HOME 'platform-tools\adb.exe'
  & $adb devices
  & $adb install -r $apk
  if ($LASTEXITCODE) { throw 'adb install failed (see docs/PHONE_INSTALL.md)' }
  Write-Host 'Installed. Open "Ferovia" on the phone.'
}
