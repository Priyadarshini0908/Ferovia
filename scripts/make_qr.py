"""Generate docs/qr/ferovia-apk-qr.png pointing at the latest-release APK download URL."""
import sys
import qrcode

url = sys.argv[1] if len(sys.argv) > 1 else "https://github.com/Priyadarshini0908/Ferovia/releases/latest/download/ferovia.apk"
out = sys.argv[2] if len(sys.argv) > 2 else "docs/qr/ferovia-apk-qr.png"
qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_Q, box_size=12, border=4)
qr.add_data(url)
qr.make(fit=True)
qr.make_image(fill_color="black", back_color="white").save(out)
print("wrote", out, "->", url)
