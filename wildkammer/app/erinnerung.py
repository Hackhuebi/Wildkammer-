"""Zahlungserinnerung: schickt einmal am Tag eine Nachricht aufs Handy, wenn gelieferte Bestellungen
länger als eingestellt unbezahlt sind. Läuft im Add-on, geschickt wird über die Home-Assistant-App."""
import json
import os
import threading
import time
import urllib.request

from verkauf import euro


def _anfrage(url, daten=None):
    token = os.environ.get("SUPERVISOR_TOKEN")
    if not token:
        raise RuntimeError("Kein Zugang zu Home Assistant (nur im Add-on verfügbar)")
    a = urllib.request.Request(url, data=None if daten is None else json.dumps(daten).encode(),
                               method="GET" if daten is None else "POST",
                               headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(a, timeout=30) as antwort:
        text = antwort.read().decode() or "null"
        return json.loads(text)


def geraete():
    """Handys mit Home-Assistant-App, an die Home Assistant Nachrichten schicken kann."""
    dienste = _anfrage("http://supervisor/core/api/services")
    for d in dienste:
        if d.get("domain") == "notify":
            return sorted(k for k in d.get("services", {}) if k.startswith("mobile_app_"))
    return []


_ziel_url = None


def _app_url():
    """Pfad, der beim Antippen der Nachricht die Wildkammer in der App öffnet."""
    global _ziel_url
    if not _ziel_url:
        try:
            info = _anfrage("http://supervisor/addons/self/info")
            # Add-on-Panels liegen im Frontend direkt unter /<slug> (so wie in der Seitenleiste)
            _ziel_url = f"/{info['data']['slug']}"
        except Exception:
            return ""  # später noch einmal versuchen
    return _ziel_url


def text(liste):
    zeilen = [f"{b['kunde']}: {euro(b['offen_cent'])} (seit {b['tage']} {'Tag' if b['tage'] == 1 else 'Tagen'})"
              for b in liste]
    return "\n".join(zeilen)


def senden(ziel, titel, nachricht, anfrage=_anfrage):
    daten = {"title": titel, "message": nachricht}
    url = _app_url() if anfrage is _anfrage else ""
    if url:
        daten["data"] = {"url": url, "clickAction": url}
    anfrage(f"http://supervisor/core/api/services/notify/{ziel}", daten)


def pruefen(vk, jetzt=None, anfrage=_anfrage):
    """Einmal am Tag ab der eingestellten Uhrzeit. Gibt die Zahl der gemeldeten Bestellungen zurück
    (None, wenn heute nichts zu tun war)."""
    jetzt = jetzt or vk.d.uhr()
    tage, ziel = int(vk.einstellung("erinnerung_tage") or 0), vk.einstellung("erinnerung_ziel")
    heute = jetzt.date().isoformat()
    if tage <= 0 or not ziel or vk.einstellung("erinnerung_zuletzt") == heute:
        return None
    if jetzt.strftime("%H:%M") < vk.einstellung("erinnerung_uhrzeit"):
        return None
    liste = vk.ueberfaellig(tage)
    if liste:
        titel = (f"Wildkammer: {len(liste)} Bestellung{'en' if len(liste) != 1 else ''} "
                 f"seit über {tage} Tagen unbezahlt" if tage > 1 else "Wildkammer: unbezahlte Lieferungen")
        senden(ziel, titel, text(liste), anfrage)
    vk.einstellung_setzen("erinnerung_zuletzt", heute)
    return len(liste)


_sperre = threading.Lock()


def vorbestellungen(vk, anfrage=None):
    """Nach neuer Ware: meldet aufs Handy, welche Vorbestellungen jetzt lieferbar wären. Umgewandelt wird von Hand.
    Läuft nach jeder Änderung und im Hintergrund – die Sperre verhindert, dass beide gleichzeitig dieselbe melden."""
    anfrage = anfrage or _anfrage
    with _sperre:
        neu = vk.vorbestellungen_bei_zugang()
    ziel = vk.einstellung("erinnerung_ziel")
    if neu and ziel:
        zeilen = []
        for b in neu:
            ware = ([f"{z['menge']}× {z['produktname']}" for z in b["wurst"]]
                    + [f"{w['menge']}× {w['art']} {w['teil']}" for w in b["wunsch"]])
            zeilen.append(f"#{b['id']} {b['kunde']}: {', '.join(ware)}")
        titel = ("Wildkammer: Vorbestellung jetzt lieferbar" if len(neu) == 1
                 else f"Wildkammer: {len(neu)} Vorbestellungen jetzt lieferbar")
        senden(ziel, titel, "\n".join(zeilen) + "\nIn der App „In Bestellung umwandeln“ tippen.", anfrage)
    return neu


def kopie_ablegen(vk, jetzt=None, ablegen=None, sichern=None):
    """Einmal pro Nacht (ab 3 Uhr): Kopie für einen Umzug nach /share (wildkammer-letzter-start.db) und eine
    geprüfte Sicherung in /share/wildkammer/sicherungen (mehrere Stände, siehe sicherung.py)."""
    jetzt = jetzt or vk.d.uhr()
    heute = jetzt.date().isoformat()
    if jetzt.hour < 3 or vk.einstellung("kopie_zuletzt") == heute:
        return False
    if ablegen is None:
        import einspielen
        ablegen = einspielen.daten_ablegen
    if sichern is None:
        import sicherung
        sichern = lambda d: sicherung.anlegen(d.pfad, jetzt=jetzt)  # noqa: E731
    try:
        ablegen(vk.d)
    finally:
        # Die Sicherung läuft auch, wenn die Umzugskopie scheitert; Fehler stehen in den Einstellungen.
        vk.einstellung_setzen("kopie_zuletzt", heute)
        sichern(vk.d)
    return True


def sicherung_warnen(vk, jetzt=None, anfrage=_anfrage):
    """Einmal am Tag eine Nachricht, wenn die letzte Sicherung älter als 48 Stunden ist oder fehlschlug.
    Gibt True zurück, wenn gewarnt wurde."""
    import sicherung
    jetzt = jetzt or vk.d.uhr()
    ziel, heute = vk.einstellung("erinnerung_ziel"), jetzt.date().isoformat()
    if not ziel or vk.einstellung("sicherung_gewarnt") == heute or jetzt.hour < 8:
        return False
    alter = sicherung.alter_stunden(vk.einstellung("sicherung_zuletzt"), jetzt)
    fehler = vk.einstellung("sicherung_fehler")
    if alter is not None and alter <= sicherung.ALT_STUNDEN and not fehler:
        return False
    if alter is None and not fehler:
        return False  # noch keine Nacht gelaufen
    zeilen = []
    if alter is not None:
        zeilen.append(f"Letzte Sicherung vor {int(alter // 24)} Tagen." if alter >= 48
                      else f"Letzte Sicherung vor {int(alter)} Stunden.")
    if fehler:
        zeilen.append(f"Fehler: {fehler}")
    senden(ziel, "Wildkammer: Sicherung prüfen", "\n".join(zeilen) + "\nIn der App unter Mehr → Sicherung.", anfrage)
    vk.einstellung_setzen("sicherung_gewarnt", heute)
    return True


def haltbar_warnen(vk, jetzt=None, anfrage=_anfrage):
    """Einmal am Tag ab der Erinnerungs-Uhrzeit: Tüten, die neu über der Haltbarkeit sind, aufs Handy.
    Jede Tüte wird nur einmal gemeldet (bis jemand ihr Datum ändert). Gibt die Zahl der gemeldeten Tüten zurück."""
    import haltbar
    jetzt = jetzt or vk.d.uhr()
    heute = jetzt.date().isoformat()
    h = haltbar.Haltbarkeit(vk)
    ziel = vk.einstellung("erinnerung_ziel")
    if not ziel or not h.push() or vk.einstellung("haltbar_zuletzt") == heute:
        return None
    if jetzt.strftime("%H:%M") < (vk.einstellung("erinnerung_uhrzeit") or "18:00"):
        return None
    neu = [p for p in h.lager(jetzt.date())[0] if not p.get("haltbar_gemeldet")]
    if neu:
        titel = ("Wildkammer: 1 Tüte über der Haltbarkeit" if len(neu) == 1
                 else f"Wildkammer: {len(neu)} Tüten über der Haltbarkeit")
        senden(ziel, titel, haltbar.nachricht(neu) + "\nIn der App unter Mehr → Haltbarkeit.", anfrage)
        vk.d.haltbar_gemeldet_setzen([p["id"] for p in neu], heute)
    vk.einstellung_setzen("haltbar_zuletzt", heute)
    return len(neu)


def starten(vk):
    def schleife():
        while True:
            try:
                # Berliner Zeit aus der Datenbank-Uhr; datetime.now() wäre im Container UTC
                pruefen(vk)
            except Exception as fehler:  # Nachricht ist ein Zusatz; das Lager läuft weiter
                print("Wildkammer: Erinnerung fehlgeschlagen:", fehler)
            try:
                vorbestellungen(vk)
            except Exception as fehler:
                print("Wildkammer: Vorbestellungen prüfen fehlgeschlagen:", fehler)
            try:
                kopie_ablegen(vk)
            except Exception as fehler:
                print("Wildkammer: Kopie nach /share fehlgeschlagen:", fehler)
            try:
                haltbar_warnen(vk)
            except Exception as fehler:
                print("Wildkammer: Haltbarkeit prüfen fehlgeschlagen:", fehler)
            try:
                sicherung_warnen(vk)
            except Exception as fehler:
                print("Wildkammer: Sicherung prüfen fehlgeschlagen:", fehler)
            time.sleep(60)
    threading.Thread(target=schleife, daemon=True, name="erinnerung").start()
