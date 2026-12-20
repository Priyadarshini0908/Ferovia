# Ferovia test runner (Windows PowerShell 5.1). Reports are written to test-reports\<option>\.
#
#   powershell -ExecutionPolicy Bypass -File .\run_tests.ps1 backend
#   ... login | selenium | smoke | setup-appium | appium smoke | appium full
#
# Only "smoke" talks to the live site, and it only signs in and reads. Everything else uses a backend on this laptop
# with a throwaway database and random passwords made up for that run.
param(
    [Parameter(Position = 0)][string]$Option = "help",
    [Parameter(Position = 1)][string]$Mode = "smoke"
)
$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$BackendPy = Join-Path $Root "backend\.venv\Scripts\python.exe"
$Excel = Join-Path $Root "scripts\reports\local_excel.py"
$Sdk = Join-Path $env:LOCALAPPDATA "Android\Sdk"
$Adb = Join-Path $Sdk "platform-tools\adb.exe"
$Jbr = "C:\Program Files\Android\Android Studio\jbr"
$Tools = Join-Path $Root ".tools"
$AppiumCmd = Join-Path $Tools "node_modules\.bin\appium.cmd"
$script:Servers = @()
$script:ExitCode = 0

function Step($text) { Write-Host "`n== $text" -ForegroundColor Cyan }

function Assert-Exit($what) { if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)" } }

function New-ReportDir($name) {
    $dir = Join-Path $Root "test-reports\$name"
    if (Test-Path $dir) { Remove-Item $dir -Recurse -Force -Confirm:$false }
    New-Item -ItemType Directory -Force $dir | Out-Null
    return $dir
}

function New-Secret { return "Aa1!" + [guid]::NewGuid().ToString("N").Substring(0, 20) }

function Assert-PortFree($port) {
    $used = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if ($used) { throw "Port $port is already in use (process id $($used[0].OwningProcess)). Close that program first, so the tests cannot hit the wrong server." }
}

function Wait-Url($url, $seconds) {
    $end = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $end) {
        try { Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 3 | Out-Null; return } catch { Start-Sleep -Milliseconds 700 }
    }
    throw "Nothing answered at $url within $seconds s. See the .log files in the report folder."
}

function Start-Server($file, $arguments, $dir, $log) {
    $p = Start-Process -FilePath $file -ArgumentList $arguments -WorkingDirectory $dir -PassThru -WindowStyle Hidden `
        -RedirectStandardOutput $log -RedirectStandardError "$log.err"
    $script:Servers += $p
}

function Stop-Servers {
    foreach ($p in $script:Servers) {
        # /T also stops the child process that the venv python.exe (or npm's .cmd) starts
        if (-not $p.HasExited) { & taskkill.exe /PID $p.Id /T /F | Out-Null }
    }
    $script:Servers = @()
}

# Django on 127.0.0.1:8000 with a fresh database. Never the live site.
function Start-LocalBackend($out) {
    Step "Starting the local backend (fresh database, seeded demo data)"
    Assert-PortFree 8000
    $env:SEED_ADMIN_PASSWORD = New-Secret
    $env:SEED_OPERATOR_PASSWORD = New-Secret
    $env:SEED_VIEWER_PASSWORD = New-Secret
    $env:DJANGO_SECRET_KEY = (New-Secret) + (New-Secret)
    $env:DJANGO_DEBUG = "True"
    $env:DJANGO_ALLOWED_HOSTS = "localhost,127.0.0.1"
    $env:CORS_ALLOWED_ORIGINS = "http://127.0.0.1:5500"
    $env:DATABASE_URL = "sqlite:///" + ((Join-Path $out "local.sqlite3") -replace "\\", "/")
    $env:ANTHROPIC_API_KEY = ""
    $env:THROTTLE_LOGIN_RATE = "50000/minute"
    $env:THROTTLE_ANON_RATE = "50000/minute"
    $env:THROTTLE_USER_RATE = "500000/minute"
    Push-Location (Join-Path $Root "backend")
    try {
        & $BackendPy manage.py migrate --noinput | Out-Null; Assert-Exit "migrate"
        & $BackendPy manage.py seed_demo | Out-Null; Assert-Exit "seed_demo"
    } finally { Pop-Location }
    Start-Server $BackendPy "manage.py runserver 127.0.0.1:8000 --noreload" (Join-Path $Root "backend") (Join-Path $out "backend.log")
    Wait-Url "http://127.0.0.1:8000/api/health/" 90
}

# A copy of web\ whose config.js points at the local backend
function Start-LocalWeb($out) {
    Step "Starting the local web server"
    Assert-PortFree 5500
    $copy = Join-Path $out "web"
    Copy-Item (Join-Path $Root "web") $copy -Recurse
    Set-Content (Join-Path $copy "config.js") 'window.FEROVIA_CONFIG = { API_BASE_URL: "http://127.0.0.1:8000/" };' -Encoding ascii
    Start-Server $BackendPy "-m http.server 5500 --bind 127.0.0.1" $copy (Join-Path $out "web.log")
    Wait-Url "http://127.0.0.1:5500/config.js" 30
}

function Show-Report($path) { Write-Host "`n  Excel report: $path" -ForegroundColor Green }

function Run-Backend {
    $out = New-ReportDir "backend"
    Step "Backend tests (about 5 to 10 minutes)"
    Push-Location (Join-Path $Root "backend")
    try { & $BackendPy -m pytest -q -p no:cacheprovider --junitxml="$out\junit.xml"; $script:ExitCode = $LASTEXITCODE }
    finally { Pop-Location }
    & $BackendPy $Excel junit "$out\junit.xml" "$out\Backend_Test_Report.xlsx" "Backend (pytest)" "In-process test database"
    Show-Report "$out\Backend_Test_Report.xlsx"
}

function Run-Login {
    $out = New-ReportDir "login"
    Start-LocalBackend $out
    Start-LocalWeb $out
    $dir = Join-Path $Root "selenium-tests"
    Push-Location $dir
    try {
        if (-not (Test-Path "node_modules\mocha")) { Step "Installing the login test packages"; & npm.cmd ci; Assert-Exit "npm ci" }
        $env:WEB_URL = "http://127.0.0.1:5500/"
        $env:API_URL = "http://127.0.0.1:8000/"
        $env:REPORT_DIR = $out
        Step "Login tests (about 8 minutes, headless Chrome)"
        & npx.cmd mocha tests/login-tests.js
        $script:ExitCode = $LASTEXITCODE
    } finally { Pop-Location }
    & $BackendPy $Excel totals "$out\login-results.json"
    Show-Report "$out\Login_Test_Report.xlsx"
}

function Run-Selenium {
    $out = New-ReportDir "selenium"
    $dir = Join-Path $Root "selenium-tests"
    $py = Join-Path $dir ".venv\Scripts\python.exe"
    if (-not (Test-Path $py)) {
        Step "One-time setup: a Python environment for Selenium (small download)"
        & $BackendPy -m venv (Join-Path $dir ".venv"); Assert-Exit "venv"
        & $py -m pip install -q -r (Join-Path $dir "requirements.txt"); Assert-Exit "pip install"
    }
    Start-LocalBackend $out
    Start-LocalWeb $out
    $env:BASE_URL = "http://127.0.0.1:5500/"
    $env:API_URL = "http://127.0.0.1:8000/"
    $tokens = Join-Path $dir "tokens.json"   # cached sign-ins from another server would break every test
    if (Test-Path $tokens) { Remove-Item $tokens -Confirm:$false }
    Step "Python Selenium suite against the local copy (about 10 minutes)"
    Push-Location $dir
    $extra = @($env:SELENIUM_ARGS -split " " | Where-Object { $_ })   # optional: SELENIUM_ARGS="tests/test_11_lifecycle_ui.py" runs just those files
    try { & $py -m pytest -n 4 --reruns 1 --reruns-delay 3 -p no:cacheprovider --junitxml="$out\junit.xml" @extra; $script:ExitCode = $LASTEXITCODE }
    finally { Pop-Location }
    & $BackendPy $Excel junit "$out\junit.xml" "$out\Selenium_Test_Report.xlsx" "Selenium (Python)" "http://127.0.0.1:5500/ (local copy)"
    Show-Report "$out\Selenium_Test_Report.xlsx"
}

function Run-Smoke {
    $out = New-ReportDir "smoke"
    $live = "https://ferovia-backend-knl6.onrender.com/"
    foreach ($role in "ADMIN", "OPERATOR", "VIEWER") {
        $name = "FEROVIA_${role}_PASSWORD"
        if (-not [Environment]::GetEnvironmentVariable($name)) {
            $secure = Read-Host "Live demo password for the $($role.ToLower()) account (not shown, not saved)" -AsSecureString
            $plain = (New-Object System.Net.NetworkCredential("", $secure)).Password
            [Environment]::SetEnvironmentVariable($name, $plain)
        }
    }
    Step "Read-only smoke check of the LIVE site (the first request can take a minute while the server wakes up)"
    & $BackendPy (Join-Path $Root "scripts\smoke_live.py") --read-only --base $live --json "$out\smoke.json"
    $script:ExitCode = $LASTEXITCODE
    & $BackendPy $Excel smoke "$out\smoke.json" "$out\Smoke_Test_Report.xlsx" "Live smoke (read-only)" $live
    Show-Report "$out\Smoke_Test_Report.xlsx"
}

function Get-Phone {
    if (-not (Test-Path $Adb)) { throw "adb was not found at $Adb. Install 'Android SDK Platform-Tools' from Android Studio > SDK Manager." }
    $lines = & $Adb devices | Select-Object -Skip 1 | Where-Object { $_ -match "\S" -and $_ -notmatch "^emulator-" -and $_ -notmatch "^\*" }
    $ready = @($lines | Where-Object { $_ -match "\sdevice$" })
    if ($ready.Count -eq 1) { return ($ready[0] -split "\s+")[0] }
    if ($ready.Count -gt 1) { throw "More than one phone is connected. Leave only one." }
    if (@($lines | Where-Object { $_ -match "unauthorized" }).Count) {
        throw "The phone is connected but not authorised. Unlock it and tap 'Allow' on the 'Allow USB debugging?' popup, then run this again."
    }
    throw @"
No phone detected. On the phone:
  1. Settings > About phone: tap 'Build number' 7 times.
  2. Settings > Developer options: turn ON 'USB debugging' (Xiaomi/Redmi/Poco: also 'Install via USB' and 'USB debugging (Security settings)').
  3. Connect with a DATA cable, choose 'File transfer' on the phone, then tap 'Allow' on the USB debugging popup.
Then check with:  & "$Adb" devices
"@
}

function Test-AppiumInstalled {
    $env:APPIUM_HOME = Join-Path $Tools "appium-home"
    return (Test-Path $AppiumCmd) -and (Test-Path (Join-Path $env:APPIUM_HOME "node_modules\appium-uiautomator2-driver"))
}

function Run-SetupAppium {
    if (Test-AppiumInstalled) { Write-Host "Appium and the uiautomator2 driver are already installed."; return }
    Write-Host "This downloads the Appium server and the uiautomator2 driver into $Tools (on D:, not C:)."
    Write-Host "Estimated size with all their dependencies: about 300 MB. It is an estimate; npm does not report the total in advance."
    if ((Read-Host "Install now? (y/n)") -ne "y") { Write-Host "Nothing installed."; return }
    New-Item -ItemType Directory -Force $Tools | Out-Null
    & npm.cmd install --prefix $Tools appium@4.1.0; Assert-Exit "npm install appium"
    & $AppiumCmd driver install uiautomator2; Assert-Exit "uiautomator2 driver install"
    $mb = [math]::Round((Get-ChildItem $Tools -Recurse -File | Measure-Object Length -Sum).Sum / 1MB)
    Write-Host "Installed. Size on disk: $mb MB" -ForegroundColor Green
}

function Run-Appium($mode) {
    if ("smoke", "full" -notcontains $mode -and $mode -notmatch "^tc_") { throw "Use: appium smoke, appium full, or appium TC_NOTIF_007,TC_NOTIF_008" }
    $udid = Get-Phone
    if (-not (Test-AppiumInstalled)) { throw "Appium is not installed yet. Run:  powershell -ExecutionPolicy Bypass -File .\run_tests.ps1 setup-appium" }
    $py = Join-Path $Root "appium-tests\.venv\Scripts\python.exe"
    if (-not (Test-Path $py)) {
        Step "One-time setup: a Python environment for Appium (small download)"
        & $BackendPy -m venv (Join-Path $Root "appium-tests\.venv"); Assert-Exit "venv"
        & $py -m pip install -q -r (Join-Path $Root "appium-tests\requirements.txt"); Assert-Exit "pip install"
    }
    $out = New-ReportDir $(if ($mode -match "^tc_") { "appium-selected" } else { "appium-$mode" })
    $env:ANDROID_HOME = $Sdk
    $env:ANDROID_SDK_ROOT = $Sdk
    $env:JAVA_HOME = $Jbr
    $env:PATH = "$(Join-Path $Sdk 'platform-tools');$Jbr\bin;$env:PATH"

    Step "Building a debug APK that talks to this laptop (http://127.0.0.1:8000/)"
    $env:API_BASE_URL = "http://127.0.0.1:8000/"
    Push-Location (Join-Path $Root "app")
    try { & .\gradlew.bat assembleDebug --console=plain -q; Assert-Exit "Gradle build" } finally { Pop-Location }
    Remove-Item Env:\API_BASE_URL
    $apk = Join-Path $out "ferovia-local.apk"
    Copy-Item (Join-Path $Root "app\app\build\outputs\apk\debug\app-debug.apk") $apk

    Start-LocalBackend $out
    $stayOn = (& $Adb -s $udid shell settings get global stay_on_while_plugged_in | Out-String).Trim()
    try {
        Step "Preparing the phone $udid (keep it unlocked and do not touch it)"
        & $Adb -s $udid shell svc power stayon usb
        & $Adb -s $udid reverse tcp:8000 tcp:8000; Assert-Exit "adb reverse"
        # Installed here on purpose: Appium skips the install when the version number matches, which would
        # leave the normal app (pointed at the LIVE server) on the phone.
        & $Adb -s $udid install -r -g $apk
        if ($LASTEXITCODE -ne 0) { throw "The APK did not install. If the message mentions signatures, uninstall Ferovia from the phone and run again." }

        Step "Starting the Appium server"
        Assert-PortFree 4723
        Start-Server $AppiumCmd "--address 127.0.0.1 --port 4723 --log `"$out\appium.log`"" $Root (Join-Path $out "appium-console.log")
        Wait-Url "http://127.0.0.1:4723/status" 90

        $env:DEVICE_NAMES = $udid
        $env:APK_PATH = $apk
        $env:AUTOMATION_API_BASE_URL = "http://127.0.0.1:8000"
        $env:USB_REVERSE_DEVICE = $udid
        $env:RESULTS_DIR = $out
        $env:SHARD_NAME = "phone"
        $env:CATALOG_OUT = Join-Path $out "catalog.json"
        $env:TEST_IDS = ""
        if ($mode -match "^tc_") {
            $env:TEST_IDS = $mode.ToUpper() -replace ",", " "
            Step "Appium: only $env:TEST_IDS"
        } elseif ($mode -eq "smoke") {
            $env:TEST_IDS = (Get-Content (Join-Path $Root "appium-tests\data\smoke_ids.txt") | Where-Object { $_ }) -join " "
            Step "Appium smoke: $(($env:TEST_IDS -split ' ').Count) tests (estimate 10 to 20 minutes)"
        } else {
            Step "Appium full: all 400 tests (estimate 2.5 to 3 hours)"
        }
        & $py -m pytest -c (Join-Path $Root "appium-tests\pytest.ini") (Join-Path $Root "appium-tests\tests") -p no:cacheprovider -v
        $script:ExitCode = $LASTEXITCODE

        $env:PYTHONPATH = Join-Path $Root "appium-tests"
        & $py -m reports.build_reports --shards "$out\JSON\shards" --out $out --catalog "$out\catalog.json"
        & $BackendPy $Excel totals "$out\JSON\execution-results.json"
        $report = Get-ChildItem $out -Recurse -Filter "Automation_Test_Report.xlsx" | Select-Object -First 1
        if ($report) { Show-Report $report.FullName } else { Write-Host "No Excel report was produced; see the messages above." -ForegroundColor Red }
    } finally {
        Step "Restoring the phone"
        & $Adb -s $udid reverse --remove tcp:8000
        if ($stayOn -match "^\d+$") { & $Adb -s $udid shell settings put global stay_on_while_plugged_in $stayOn }
        $release = Join-Path $Root "dist\ferovia.apk"
        if (Test-Path $release) { Write-Host "Putting the normal app (live server) back on the phone"; & $Adb -s $udid install -r $release }
        else { Write-Host "Reinstall ferovia.apk from the GitHub release: the phone still has the local test build." -ForegroundColor Yellow }
    }
}

# environment changes made for a run must not stay in your terminal
$saved = @{}
Get-ChildItem Env: | ForEach-Object { $saved[$_.Name] = $_.Value }
try {
    if (-not (Test-Path $BackendPy) -and $Option -ne "help") {
        throw "backend\.venv is missing. Create it:  python -m venv backend\.venv ; backend\.venv\Scripts\pip install -r backend\requirements.txt"
    }
    switch ($Option.ToLower()) {
        "backend"      { Run-Backend }
        "login"        { Run-Login }
        "selenium"     { Run-Selenium }
        "smoke"        { Run-Smoke }
        "setup-appium" { Run-SetupAppium }
        "appium"       { Run-Appium $Mode.ToLower() }
        default        { Write-Host "Usage: powershell -ExecutionPolicy Bypass -File .\run_tests.ps1 backend | login | selenium | smoke | setup-appium | appium smoke | appium full" }
    }
} catch {
    Write-Host "`nERROR: $($_.Exception.Message)" -ForegroundColor Red
    $script:ExitCode = 1
} finally {
    Stop-Servers
    Get-ChildItem Env: | ForEach-Object { if (-not $saved.ContainsKey($_.Name)) { Remove-Item "Env:\$($_.Name)" } }
    foreach ($k in $saved.Keys) { Set-Item "Env:\$k" $saved[$k] }
}
exit $script:ExitCode
