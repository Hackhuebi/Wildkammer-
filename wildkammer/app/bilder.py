"""Eigene Bilder (Aufkleber, Logos) für den Etikettendrucker.

Bilder liegen als PNG/JPEG unter /data/bilder/<name>.png. Home Assistant holt sie als
data-URI ab und schickt sie mit niimbot.print (Element dlimg) an den B1. Kein Bild ist
ohne Schlüssel oder Anmeldung abrufbar: Die Abfrage läuft über /api/ wie alle anderen.
"""
import base64
import binascii
import hashlib
import json
import os
import re
import shutil

GROESSE_MAX = 512 * 1024
ARTEN = {b"\x89PNG\r\n\x1a\n": ("png", "image/png"), b"\xff\xd8\xff": ("jpg", "image/jpeg")}


class BildFehler(ValueError):
    def __init__(self, kennwort):
        super().__init__(kennwort)
        self.kennwort = kennwort


def name_pruefen(name):
    """Kleinbuchstaben, Ziffern, - und _; Umlaute werden umschrieben (Hübijagd -> huebijagd)."""
    n = (name or "").strip().lower()
    for alt, neu in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), (" ", "-")):
        n = n.replace(alt, neu)
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", n):
        raise BildFehler("name_ungueltig")
    return n


def _art(roh):
    for kopf, art in ARTEN.items():
        if roh.startswith(kopf):
            return art
    raise BildFehler("kein_bild")


def entschluesseln(daten):
    """Nimmt reines Base64 oder eine data-URI und gibt die Bytes zurück."""
    text = (daten or "").strip()
    if text.startswith("data:"):
        text = text.split(",", 1)[-1]
    text = re.sub(r"\s+", "", text)
    if not text:
        raise BildFehler("kein_bild")
    try:
        roh = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        raise BildFehler("kein_bild")
    if len(roh) > GROESSE_MAX:
        raise BildFehler("zu_gross")
    _art(roh)
    return roh


def _lesen(pfad, menge=-1):
    with open(pfad, "rb") as f:
        return f.read(menge)


def _pfade(ordner, name):
    return [os.path.join(ordner, f"{name}.{endung}") for endung, _ in ARTEN.values()]


def speichern(ordner, name, daten):
    name = name_pruefen(name)
    roh = entschluesseln(daten)
    endung, _ = _art(roh)
    os.makedirs(ordner, exist_ok=True)
    for alt in _pfade(ordner, name):
        if os.path.exists(alt):
            os.remove(alt)
    with open(os.path.join(ordner, f"{name}.{endung}"), "wb") as f:
        f.write(roh)
    return name


def laden(ordner, name):
    """Das gespeicherte Bild als data-URI, fertig für dlimg."""
    name = name_pruefen(name)
    for pfad in _pfade(ordner, name):
        if os.path.exists(pfad):
            roh = _lesen(pfad)
            _, mime = _art(roh)
            return f"data:{mime};base64," + base64.b64encode(roh).decode()
    raise BildFehler("bild_unbekannt")


def format_mm(ordner, name):
    """Etikettformat aus der Bildgröße (8 Pixel je mm): Breite höchstens 50 mm, Höhe passend dazu."""
    roh_lesen = None
    for pfad in _pfade(ordner, name_pruefen(name)):
        if os.path.exists(pfad):
            roh_lesen = _lesen(pfad, 64 * 1024)
            break
    roh = roh_lesen or b""
    breite = hoehe = 0
    if roh.startswith(b"\x89PNG") and len(roh) >= 24:
        breite, hoehe = int.from_bytes(roh[16:20], "big"), int.from_bytes(roh[20:24], "big")
    elif roh.startswith(b"\xff\xd8"):
        i = 2
        while i + 9 < len(roh):
            if roh[i] != 0xFF:
                break
            marke, laenge = roh[i + 1], int.from_bytes(roh[i + 2:i + 4], "big")
            if marke in (0xC0, 0xC1, 0xC2):
                hoehe, breite = int.from_bytes(roh[i + 5:i + 7], "big"), int.from_bytes(roh[i + 7:i + 9], "big")
                break
            i += 2 + laenge
    if not breite or not hoehe:
        return 50, 50
    b = min(50, max(10, round(breite / 8)))
    return b, min(200, max(10, round(b * hoehe / breite)))


def liste(ordner):
    if not os.path.isdir(ordner):
        return []
    namen = {os.path.splitext(n)[0] for n in os.listdir(ordner)
             if n.rsplit(".", 1)[-1] in {e for e, _ in ARTEN.values()}}
    return sorted(namen)


# Frühere Fassungen mitgelieferter Bilder: Liegt eine davon unverändert im Ordner, darf die neue sie ersetzen.
ALTE_VORLAGEN = {
    "c02c9e6338f7a272d4a0d41dc06b7734f805d253c0b7da37c2a13b6116e7dcd9",  # wildmanufaktur-quadrat 2.33.1
    "ea676c0263fe70aad2937d998cb9433310ace1bffb3d1bc539e2483fe5d66230",  # wildmanufaktur-quer 2.33.1
}


def _pruefsumme(pfad):
    with open(pfad, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def vorlagen_einspielen(quelle, ordner):
    """Mitgelieferte Bilder (z. B. der Hübijagd-Aufkleber) übernehmen. Eigene Bilder werden nie überschrieben;
    eine mitgelieferte Vorlage wird nur aktualisiert, solange sie im Ordner unverändert ist."""
    if not os.path.isdir(quelle):
        return []
    os.makedirs(ordner, exist_ok=True)
    buch_pfad = os.path.join(ordner, ".vorlagen.json")
    try:
        with open(buch_pfad) as f:
            buch = json.load(f)
    except (OSError, ValueError):
        buch = {}
    neu = []
    for datei in sorted(os.listdir(quelle)):
        name = os.path.splitext(datei)[0]
        try:
            name = name_pruefen(name)
            _art(_lesen(os.path.join(quelle, datei), 16))
        except BildFehler:
            continue
        summe = _pruefsumme(os.path.join(quelle, datei))
        if name in liste(ordner):
            vorhanden = [p for p in _pfade(ordner, name) if os.path.exists(p)]
            ist = _pruefsumme(vorhanden[0]) if vorhanden else None
            if ist == summe or not (ist == buch.get(name) or ist in ALTE_VORLAGEN):
                continue
            for alt in vorhanden:
                os.remove(alt)
        shutil.copyfile(os.path.join(quelle, datei), os.path.join(ordner, datei))
        buch[name] = summe
        neu.append(name)
    if neu:
        with open(buch_pfad, "w") as f:
            json.dump(buch, f)
    return neu


def roh(ordner, name):
    """(Bytes, MIME) eines gespeicherten Bildes, z. B. für die Vorschau in der App."""
    name = name_pruefen(name)
    for pfad in _pfade(ordner, name):
        if os.path.exists(pfad):
            daten = _lesen(pfad)
            return daten, _art(daten)[1]
    raise BildFehler("bild_unbekannt")


def loeschen(ordner, name):
    name = name_pruefen(name)
    weg = False
    for pfad in _pfade(ordner, name):
        if os.path.exists(pfad):
            os.remove(pfad)
            weg = True
    if not weg:
        raise BildFehler("bild_unbekannt")
