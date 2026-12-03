"""Zugang über Port 8099 (QR-Codes, Home-Assistant-Aufrufe) absichern.

Wer darf rein?
- Home-Assistant-App/Seitenleiste (Ingress): kommt immer von 172.30.32.2, Home Assistant hat die Anmeldung geprüft.
- Home Assistant selbst (Sprachbefehle, Claude-Werkzeuge): schickt den geheimen Schlüssel im Kopf
  X-Wildkammer-Schluessel. Den erzeugt das Add-on und trägt ihn beim Einspielen in die Pakete ein.
- Handy nach dem QR-Scan: einmal die PIN eingeben, dann merkt sich das Gerät den Zugang (Cookie).
  Neue PIN oder „Alle Handys abmelden“ macht alle gemerkten Geräte ungültig.
"""
import hashlib
import hmac
import os
import re
import secrets
import threading
import time

INGRESS = "172.30.32.2"
KOPF = "X-Wildkammer-Schluessel"
PLATZHALTER = "@@WILDKAMMER_SCHLUESSEL@@"
COOKIE = "wildkammer_geraet"
GUELTIG = 400 * 24 * 3600  # so lange, wie Browser ein Cookie höchstens behalten


def schluessel_laden(pfad):
    """Geheimer Schlüssel des Add-ons, einmal erzeugt und in /data gespeichert."""
    if os.path.exists(pfad):
        wert = open(pfad, encoding="utf-8").read().strip()
        if re.fullmatch(r"[0-9a-f]{64}", wert):
            return wert
    wert = secrets.token_hex(32)
    os.makedirs(os.path.dirname(pfad) or ".", exist_ok=True)
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(wert)
    try:
        os.chmod(pfad, 0o600)
    except OSError:
        pass
    return wert


def kopf_einfuegen(text, schluessel):
    """Setzt in jedem rest_command, das die Wildkammer aufruft, den Schlüssel als Kopfzeile ein."""
    aus = []
    for zeile in text.splitlines(keepends=True):
        aus.append(zeile)
        m = re.match(r"^(\s*)url:\s*\S*:8099/", zeile)
        if m:
            einzug = m.group(1)
            aus.append(f"{einzug}headers:\n{einzug}  {KOPF}: \"{schluessel}\"\n")
    return "".join(aus).replace(PLATZHALTER, schluessel)


def pin_neu():
    return f"{secrets.randbelow(10**6):06d}"


def geraet_wert(schluessel, stand):
    return hmac.new(schluessel.encode(), f"geraet|{stand}".encode(), hashlib.sha256).hexdigest()


class Sperre:
    """Bremst das Durchprobieren von PINs: nach 5 Fehlversuchen 15 Minuten Pause je Adresse."""

    def __init__(self, versuche=5, pause=900, uhr=time.monotonic):
        self.versuche, self.pause, self.uhr = versuche, pause, uhr
        self.fehler = {}
        self._lock = threading.Lock()

    def gesperrt(self, adresse):
        with self._lock:
            n, seit = self.fehler.get(adresse, (0, 0))
            if n >= self.versuche and self.uhr() - seit < self.pause:
                return True
            if n >= self.versuche:
                self.fehler.pop(adresse, None)
            return False

    def falsch(self, adresse):
        with self._lock:
            n, _ = self.fehler.get(adresse, (0, 0))
            self.fehler[adresse] = (n + 1, self.uhr())

    def richtig(self, adresse):
        with self._lock:
            self.fehler.pop(adresse, None)
