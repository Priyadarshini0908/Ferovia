"""Detect the backend framework from manifests (used by security-review.yml)."""
import pathlib
import sys
reqs = pathlib.Path("backend/requirements.txt").read_text().lower() if pathlib.Path("backend/requirements.txt").exists() else ""
fw = "django" if "django" in reqs else "unknown"
print(f"framework={fw}")
sys.exit(0 if fw != "unknown" else 1)
