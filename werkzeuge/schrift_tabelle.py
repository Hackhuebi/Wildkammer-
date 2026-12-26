"""Erzeugt wildkammer/app/schrift_poppins.py: Breiten und Höhen der Zeichen von Poppins Bold (ppb.ttf),
der Standardschrift der Niimbot-Integration. Damit kann die Wildkammer ohne Pillow ausrechnen, wie groß ein
Text aufs Etikett passt. Aufruf: python werkzeuge/schrift_tabelle.py <pfad/zu/ppb.ttf>"""
import os
import sys

from PIL import ImageFont

ZEICHEN = ([chr(c) for c in range(32, 127)] + [chr(c) for c in range(160, 256)]
           + list("€„“‚‘’–—…•×≤≥±→←ŒœŠšŽžŸ"))


def main(pfad):
    f = ImageFont.truetype(pfad, 1000)
    zeilen = []
    for z in ZEICHEN:
        breite = f.getlength(z)
        if z.strip():
            x0, y0, x1, y1 = f.getbbox(z, anchor="ls")
            oben, unten = -y0, y1
        else:
            oben = unten = 0
        zeilen.append(f"    {z!r}: ({breite:.0f}, {oben}, {unten}),")
    ziel = os.path.join(os.path.dirname(__file__), "..", "wildkammer", "app", "schrift_poppins.py")
    with open(ziel, "w", encoding="utf-8") as datei:
        datei.write('"""Poppins Bold (ppb.ttf der Niimbot-Integration), je Zeichen: Vorschub, Höhe über und Tiefe unter\n'
                    'der Grundlinie, alles in Tausendstel der Schriftgröße. Erzeugt von werkzeuge/schrift_tabelle.py."""\n\n'
                    "ZEICHEN = {\n" + "\n".join(zeilen) + "\n}\n")
    print("geschrieben:", os.path.normpath(ziel), len(zeilen), "Zeichen")


if __name__ == "__main__":
    main(sys.argv[1])
