"""Eigene Bilder (Aufkleber, Logos) für den Etikettendrucker.

Bilder liegen als PNG/JPEG unter /data/bilder/<name>.png. Home Assistant holt sie als
data-URI ab und schickt sie mit niimbot.print (Element dlimg) an den B1. Kein Bild ist
ohne Schlüssel oder Anmeldung abrufbar: Die Abfrage läuft über /api/ wie alle anderen.
"""
import base64
import binascii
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
            roh = open(pfad, "rb").read()
            _, mime = _art(roh)
            return f"data:{mime};base64," + base64.b64encode(roh).decode()
    raise BildFehler("bild_unbekannt")


def liste(ordner):
    if not os.path.isdir(ordner):
        return []
    namen = {os.path.splitext(n)[0] for n in os.listdir(ordner)
             if n.rsplit(".", 1)[-1] in {e for e, _ in ARTEN.values()}}
    return sorted(namen)


def vorlagen_einspielen(quelle, ordner):
    """Mitgelieferte Bilder (z. B. der Hübijagd-Aufkleber) einmalig übernehmen, eigene nie überschreiben."""
    if not os.path.isdir(quelle):
        return []
    os.makedirs(ordner, exist_ok=True)
    neu = []
    for datei in sorted(os.listdir(quelle)):
        name = os.path.splitext(datei)[0]
        if name in liste(ordner):
            continue
        try:
            name = name_pruefen(name)
            _art(open(os.path.join(quelle, datei), "rb").read(16))
        except BildFehler:
            continue
        shutil.copyfile(os.path.join(quelle, datei), os.path.join(ordner, datei))
        neu.append(name)
    return neu


def roh(ordner, name):
    """(Bytes, MIME) eines gespeicherten Bildes, z. B. für die Vorschau in der App."""
    name = name_pruefen(name)
    for pfad in _pfade(ordner, name):
        if os.path.exists(pfad):
            daten = open(pfad, "rb").read()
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
