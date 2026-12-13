"""Environment-driven configuration. No secrets or URLs are hardcoded; override via env vars."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = Path(os.getenv("RESULTS_DIR", ROOT / "Test Results"))

APPIUM_URL = os.getenv("APPIUM_URL", "http://127.0.0.1:4723")
APK_PATH = os.getenv("APK_PATH", str(ROOT / "app/app/build/outputs/apk/debug/app-debug.apk"))
DEVICE_NAME = os.getenv("DEVICE_NAME", "emulator-5554")
DEVICE_NAMES = [d for d in os.getenv("DEVICE_NAMES", DEVICE_NAME).split(",") if d]
APP_PACKAGE = os.getenv("APP_PACKAGE", "com.ferovia.app")
# Backend as seen from the HOST running pytest (the emulator itself uses 10.0.2.2:8000).
API_BASE_URL = os.getenv("AUTOMATION_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")

EXPLICIT_WAIT = float(os.getenv("EXPLICIT_WAIT", "15"))
SHORT_WAIT = float(os.getenv("SHORT_WAIT", "3"))

SHARD_NAME = os.getenv("SHARD_NAME", "local")


def creds(role: str) -> tuple[str, str]:
    """Seeded demo credentials, read from env (same variables seed_demo uses)."""
    r = role.upper()
    email = os.getenv(f"SEED_{r}_EMAIL", f"{role}@ferovia.local")
    # seed_demo gives qc@ the viewer secret and engineer@ the operator secret
    r = {"QC": "VIEWER", "ENGINEER": "OPERATOR"}.get(r, r)
    password = os.getenv(f"SEED_{r}_PASSWORD")
    if not password:
        raise RuntimeError(f"SEED_{r}_PASSWORD is not set; export the password used for seed_demo.")
    return email, password
