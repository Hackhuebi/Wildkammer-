"""Druckt ein Etikett aus der App heraus über das Home-Assistant-Skript wild_etikett_rendern."""
import time

import einspielen


def _einmal(etikett, ha, skript="wild_etikett_rendern", feld="e"):
    try:
        antwort = ha(f"/services/script/{skript}?return_response", {feld: etikett})
    except Exception as fehler:
        print("Wildkammer: Druck fehlgeschlagen:", fehler)
        return False
    return bool(((antwort or {}).get("service_response") or {}).get("gedruckt"))


def wurst_drucken(etikett, ha=None, **k):
    """Wurst-/Honigetikett (P-Nummer) über wildkammer_wurst_etikett_rendern."""
    return drucken(etikett, ha, skript="wildkammer_wurst_etikett_rendern", feld="a", **k)


def text_drucken(layout, ha=None, **k):
    """Text-Etikett (ohne QR-Code, ohne Buchung) über wildkammer_text_rendern. layout kommt aus textetikett.layout."""
    if (layout.get("kopien") or 1) > 1:
        k.setdefault("versuche", 1)      # mit Kopien nur ein Versuch – sonst druckt die Wildkammer einzeln
    return drucken(layout, ha, skript="wildkammer_text_rendern", feld="t", **k)


def drucken(etikett, ha=None, versuche=2, pause=4, schlafen=time.sleep, skript="wild_etikett_rendern", feld="e"):
    """True, wenn Home Assistant den Druck bestätigt. Der B1 wacht beim ersten Verbindungsversuch oft erst auf,
    deshalb ein zweiter Versuch nach kurzer Pause. Ohne Home Assistant (kein Token) gar kein Versuch."""
    ha = ha or einspielen._ha
    for nr in range(versuche):
        if _einmal(etikett, ha, skript, feld):
            return True
        if nr + 1 < versuche:
            schlafen(pause)
    return False


def bild_drucken(name, anzahl=1, breite_mm=50, hoehe_mm=50, dichte=3, ha=None):
    """Gespeichertes Bild über das Home-Assistant-Skript wildkammer_bild_drucken. Gibt die Zahl gedruckter Etiketten zurück."""
    ha = ha or einspielen._ha
    try:
        antwort = ha("/services/script/wildkammer_bild_drucken?return_response",
                     {"bild": name, "anzahl": anzahl, "breite_mm": breite_mm, "hoehe_mm": hoehe_mm, "dichte": dichte})
    except Exception as fehler:
        print("Wildkammer: Bilddruck fehlgeschlagen:", fehler)
        return 0
    r = (antwort or {}).get("service_response") or {}
    try:
        return int(r.get("gedruckt") or 0)
    except (TypeError, ValueError):
        return 0
