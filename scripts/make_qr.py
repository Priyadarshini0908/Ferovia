"""Regenerate both QR codes (reproducible: same input, same PNG).

  docs/qr/ferovia-source-qr.png  -> the GitHub repository (source code)   "Scan to view the source code"
  docs/qr/ferovia-apk-qr.png     -> the latest-release APK download       "Scan to install the app"

The same two files are copied to web/img/ for the web app. Needs: pip install "qrcode[pil]"
usage: python scripts/make_qr.py            (both codes, default URLs)
       python scripts/make_qr.py <apk-url>  (override the APK URL only, e.g. when the APK is hosted elsewhere)
"""
import pathlib
import shutil
import sys

import qrcode

REPO_URL = "https://github.com/Priyadarshini0908/Ferovia"
APK_URL = f"{REPO_URL}/releases/latest/download/ferovia.apk"
ROOT = pathlib.Path(__file__).resolve().parent.parent
CODES = {"ferovia-source-qr.png": REPO_URL, "ferovia-apk-qr.png": sys.argv[1] if len(sys.argv) > 1 else APK_URL}


def make(url: str, out: pathlib.Path) -> None:
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_Q, box_size=12, border=4)
    qr.add_data(url)
    qr.make(fit=True)
    qr.make_image(fill_color="black", back_color="white").save(out)

FIREBASE_LINK_FILE = ROOT / "docs" / "qr" / "firebase-tester-link.txt"
if FIREBASE_LINK_FILE.exists():
    link = FIREBASE_LINK_FILE.read_text(encoding="utf-8").strip()
    if link.startswith("https://"):
        target = ROOT / "docs" / "qr" / "ferovia-flutter-qr.png"
        make(link, target)  # docs only: not copied to the web app
        print("wrote", target.relative_to(ROOT), "->", link)

for name, url in CODES.items():
    target = ROOT / "docs" / "qr" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    make(url, target)
    web = ROOT / "web" / "img" / name
    shutil.copyfile(target, web)
    print("wrote", target.relative_to(ROOT), "and", web.relative_to(ROOT), "->", url)
