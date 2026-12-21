"""Regenerate the QR codes (reproducible: same input, same PNG). There is no APK QR any more: the college does not want an APK.

  docs/qr/ferovia-source-qr.png  -> the GitHub repository (source code)   "Scan to view the source code"

The same file is copied to web/img/ for the web app. Needs: pip install "qrcode[pil]"
usage: python scripts/make_qr.py
"""
import pathlib
import shutil
import sys

import qrcode

REPO_URL = "https://github.com/Priyadarshini0908/Ferovia"
ROOT = pathlib.Path(__file__).resolve().parent.parent
CODES = {"ferovia-source-qr.png": REPO_URL}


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
