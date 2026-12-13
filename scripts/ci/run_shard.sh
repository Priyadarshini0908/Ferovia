#!/usr/bin/env bash
# Runs inside reactivecircus/android-emulator-runner (emulator already booted by the action).
# usage: run_shard.sh <index> <total>     (runs every total-th test of the whole suite, starting at <index>)
set -uo pipefail
export SHARD_INDEX="$1" SHARD_TOTAL="$2"
SHARD="shard-$1"
export SHARD_NAME="$SHARD"
export RESULTS_DIR="$PWD/Test Results"
mkdir -p "$RESULTS_DIR/Logs" "$RESULTS_DIR/JSON/shards" "$RESULTS_DIR/Screenshots" "$RESULTS_DIR/HTML"
INFRA="$RESULTS_DIR/JSON/infra-$SHARD.json"
flag() { python - "$INFRA" "$1" "$2" <<'PY'
import json, sys, pathlib
p = pathlib.Path(sys.argv[1]); d = json.loads(p.read_text()) if p.exists() else {}
d[sys.argv[2]] = sys.argv[3] == "true"; p.write_text(json.dumps(d))
PY
}
flag emulator false; flag apk_install false; flag appium false

# 8. emulator readiness
adb wait-for-device
for i in $(seq 1 120); do
  [ "$(adb shell getprop sys.boot_completed | tr -d '\r')" = "1" ] && break; sleep 2
done
if [ "$(adb shell getprop sys.boot_completed | tr -d '\r')" != "1" ]; then echo "emulator never finished booting"; exit 1; fi
flag emulator true
# A "Pixel Launcher isn't responding" system dialog covers the app on a slow emulator and nothing dismisses it.
adb shell settings put global hide_error_dialogs 1
adb shell am broadcast -a android.intent.action.CLOSE_SYSTEM_DIALOGS > /dev/null 2>&1 || true
python - <<PY
import json, subprocess, pathlib
g = lambda k: subprocess.run(["adb","shell","getprop",k],capture_output=True,text=True).stdout.strip()
pathlib.Path("$RESULTS_DIR/JSON/device-$SHARD.json").write_text(json.dumps({
  "name": g("ro.product.model") or "emulator", "android_version": g("ro.build.version.release"), "api_level": g("ro.build.version.sdk")}))
PY

# 9. install APK
if adb install -r -g "$APK_PATH" ; then flag apk_install true; else echo "APK install failed"; exit 1; fi

# 10/11. Appium server + /status check
nohup appium --address 127.0.0.1 --port 4723 --log "$RESULTS_DIR/Logs/appium-$SHARD.log" > /dev/null 2>&1 &
for i in $(seq 1 60); do
  curl -fsS http://127.0.0.1:4723/status > "$RESULTS_DIR/Logs/appium-status-$SHARD.json" 2>/dev/null && { flag appium true; break; }
  sleep 1
done
if ! curl -fsS http://127.0.0.1:4723/status >/dev/null 2>&1; then echo "Appium failed to start"; exit 1; fi

# 12. pytest. It is stopped (SIGINT, so results are still written) well before the job limit would cancel the whole job.
adb logcat -c || true
timeout --signal=INT --kill-after=120 "${PYTEST_BUDGET:-35m}" python -m pytest -c appium-tests/pytest.ini appium-tests/tests -p no:cacheprovider -v \
  --html="$RESULTS_DIR/HTML/pytest-$SHARD.html" --self-contained-html \
  -o junit_family=xunit2 --junitxml="$RESULTS_DIR/JSON/junit-$SHARD.xml"
rc=$?
echo "pytest exit status: $rc"
# a partial re-run can leave a shard with nothing to do (pytest exit status 5)
[ "$rc" = 5 ] && [ -n "${TEST_IDS:-}" ] && rc=0
adb logcat -d -t 20000 > "$RESULTS_DIR/Logs/logcat-$SHARD.txt" 2>&1 || true
# failed or unfinished tests make the shard red; the report job still publishes whatever ran
exit $rc
