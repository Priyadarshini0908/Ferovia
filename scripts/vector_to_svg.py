"""Convert the Android vector drawables used as illustrations into standalone SVGs for the web app (same artwork in both apps).
Usage: python scripts/vector_to_svg.py   (reads app/app/src/main/res/drawable/ill_*.xml + ic_logo.xml -> web/img/*.svg)"""
import glob
import os
import xml.etree.ElementTree as ET

A = "{http://schemas.android.com/apk/res/android}"
AAPT = "{http://schemas.android.com/aapt}"
SRC = "app/app/src/main/res/drawable"
OUT = "web/img"


def convert(path):
    root = ET.parse(path).getroot()
    vw, vh = root.get(A + "viewportWidth"), root.get(A + "viewportHeight")
    defs, body, gid = [], [], 0

    def walk(el):
        nonlocal gid
        for ch in el:
            if ch.tag == "group":
                tx, ty = ch.get(A + "translateX", "0"), ch.get(A + "translateY", "0")
                body.append(f'<g transform="translate({tx} {ty})">')
                walk(ch)
                body.append("</g>")
            elif ch.tag == "path":
                at = {"d": ch.get(A + "pathData")}
                fill = ch.get(A + "fillColor")
                grad = ch.find(f"{AAPT}attr/gradient")
                if grad is not None:
                    gid += 1
                    stops = "".join(f'<stop offset="{i.get(A + "offset")}" stop-color="{i.get(A + "color")}"/>' for i in grad.findall("item"))
                    defs.append(f'<linearGradient id="g{gid}" gradientUnits="userSpaceOnUse" x1="{grad.get(A + "startX")}" y1="{grad.get(A + "startY")}" x2="{grad.get(A + "endX")}" y2="{grad.get(A + "endY")}">{stops}</linearGradient>')
                    at["fill"] = f"url(#g{gid})"
                elif fill:
                    at["fill"] = fill
                elif ch.get(A + "strokeColor"):
                    at["fill"] = "none"
                if ch.get(A + "fillAlpha"):
                    at["fill-opacity"] = ch.get(A + "fillAlpha")
                if ch.get(A + "strokeColor"):
                    at["stroke"] = ch.get(A + "strokeColor")
                    at["stroke-width"] = ch.get(A + "strokeWidth", "1")
                    if ch.get(A + "strokeLineCap"):
                        at["stroke-linecap"] = ch.get(A + "strokeLineCap")
                    if ch.get(A + "strokeLineJoin"):
                        at["stroke-linejoin"] = ch.get(A + "strokeLineJoin")
                body.append("<path " + " ".join(f'{k}="{v}"' for k, v in at.items()) + "/>")

    walk(root)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw} {vh}" role="img" aria-hidden="true"><defs>{"".join(defs)}</defs>{"".join(body)}</svg>\n'


os.makedirs(OUT, exist_ok=True)
for f in sorted(glob.glob(f"{SRC}/ill_*.xml")) + [f"{SRC}/ic_logo.xml"]:
    name = os.path.splitext(os.path.basename(f))[0]
    open(f"{OUT}/{name}.svg", "w", encoding="utf-8").write(convert(f))
    print("wrote", f"{OUT}/{name}.svg")
