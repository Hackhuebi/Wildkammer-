"""Sicherungen der Datenbank in mehreren Ständen.

Jede Nacht (und direkt vor jedem Home-Assistant-Backup) eine geprüfte Kopie nach
/share/wildkammer/sicherungen/wildkammer-JJJJ-MM-TT.db. Behalten werden die letzten 7 Tage,
je eine pro Woche für 4 Wochen und je eine pro Monat für 12 Monate. Weil /share im
Home-Assistant-Backup steckt, landen alle Stände auch im Cloud-Backup.

Aufruf von Home Assistant vor einem Backup (config.yaml: backup_pre):
    python /app/sicherung.py vor-backup
"""
import os
import re
import sqlite3
import sys
from datetime import date, datetime
from zoneinfo import ZoneInfo

ORDNER = os.environ.get("WILDKAMMER_SICHERUNGEN", "/share/wildkammer/sicherungen")
DB = os.environ.get("WILDKAMMER_DB", "/data/wildkammer.db")
TAGE, WOCHEN, MONATE = 7, 4, 12
ALT_STUNDEN = 48  # älter als das: Warnung
_NAME = re.compile(r"^wildkammer-(\d{4}-\d{2}-\d{2})\.db$")


class SicherungFehler(Exception):
    pass


def _jetzt():
    return datetime.now(ZoneInfo("Europe/Berlin"))


def _pruefen(pfad):
    """Kopie öffnen und prüfen: SQLite intakt und die Kerntabellen da."""
    v = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
    try:
        ergebnis = v.execute("PRAGMA integrity_check").fetchone()[0]
        if ergebnis != "ok":
            raise SicherungFehler(f"Kopie beschädigt: {ergebnis}")
        tabellen = {z[0] for z in v.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        fehlt = {"pakete", "bestellungen", "wurstprodukte", "kunden"} - tabellen
        if fehlt:
            raise SicherungFehler("Tabellen fehlen: " + ", ".join(sorted(fehlt)))
    finally:
        v.close()


def _status(pfad_db, **werte):
    """Ergebnis in den Einstellungen der Wildkammer vermerken (für Anzeige und Warnung)."""
    v = sqlite3.connect(pfad_db, timeout=15)
    try:
        with v:
            for k, w in werte.items():
                v.execute("INSERT INTO einstellungen(schluessel, wert) VALUES(?, ?) "
                          "ON CONFLICT(schluessel) DO UPDATE SET wert = excluded.wert", (k, str(w)))
    finally:
        v.close()


def liste(ordner=None):
    """Vorhandene Sicherungen, neueste zuerst: [{name, tag, bytes}]."""
    ordner = ordner or ORDNER
    if not os.path.isdir(ordner):
        return []
    aus = []
    for name in os.listdir(ordner):
        m = _NAME.match(name)
        if m:
            aus.append({"name": name, "tag": m.group(1), "bytes": os.path.getsize(os.path.join(ordner, name))})
    return sorted(aus, key=lambda s: s["tag"], reverse=True)


def behalten(tage_liste, heute):
    """Welche Tage bleiben: die letzten TAGE Tage, die neueste je Woche (WOCHEN Wochen),
    die neueste je Monat (MONATE Monate)."""
    tage_liste = sorted(set(tage_liste), reverse=True)
    bleiben = set()
    for t in tage_liste:
        if (heute - date.fromisoformat(t)).days < TAGE:
            bleiben.add(t)
    wochen, monate = {}, {}
    for t in tage_liste:  # neueste zuerst: der erste Treffer je Woche/Monat ist der neueste
        d = date.fromisoformat(t)
        w = d.isocalendar()[:2]
        if (heute - d).days < WOCHEN * 7:
            wochen.setdefault(w, t)
        m = (d.year, d.month)
        if (heute.year - d.year) * 12 + heute.month - d.month < MONATE:
            monate.setdefault(m, t)
    return bleiben | set(wochen.values()) | set(monate.values())


def anlegen(pfad_db=None, ordner=None, jetzt=None):
    """Geprüfte Kopie für heute anlegen (ersetzt eine frühere von heute), alte Stände aufräumen.
    Gibt den Dateinamen zurück. Ergebnis und Fehler stehen danach in den Einstellungen."""
    pfad_db, ordner, jetzt = pfad_db or DB, ordner or ORDNER, jetzt or _jetzt()
    name = f"wildkammer-{jetzt.date().isoformat()}.db"
    ziel = os.path.join(ordner, name)
    zwischen = ziel + ".neu"
    try:
        os.makedirs(ordner, exist_ok=True)
        if os.path.exists(zwischen):
            os.remove(zwischen)
        q, z = sqlite3.connect(pfad_db, timeout=15), sqlite3.connect(zwischen)
        try:
            with z:
                q.backup(z)
            # Eine einzelne Datei ohne -wal/-shm daneben, damit sie sich einfach kopieren und öffnen lässt.
            z.execute("PRAGMA journal_mode=DELETE")
        finally:
            q.close()
            z.close()
        _pruefen(zwischen)
        os.replace(zwischen, ziel)
        bleiben = behalten([s["tag"] for s in liste(ordner)], jetzt.date())
        for s in liste(ordner):
            if s["tag"] not in bleiben:
                os.remove(os.path.join(ordner, s["name"]))
    except Exception as fehler:
        for rest in (zwischen, zwischen + "-wal", zwischen + "-shm", zwischen + "-journal"):
            if os.path.exists(rest):
                os.remove(rest)
        try:
            _status(pfad_db, sicherung_fehler=f"{jetzt.isoformat(timespec='minutes')}: {fehler}")
        except Exception:
            pass
        raise
    _status(pfad_db, sicherung_zuletzt=jetzt.isoformat(timespec="seconds"), sicherung_fehler="")
    return name


def vor_ha_backup(pfad_db=None, ordner=None, jetzt=None):
    """Vor einem Home-Assistant-Backup: frische Sicherung und das Write-Ahead-Log in die Datenbankdatei
    schreiben, damit die Kopie, die Home Assistant von /data zieht, vollständig ist."""
    pfad_db = pfad_db or DB
    name = anlegen(pfad_db, ordner, jetzt)
    v = sqlite3.connect(pfad_db, timeout=30)
    try:
        v.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        v.close()
    return name


def alter_stunden(zuletzt, jetzt):
    """Stunden seit der letzten Sicherung (None, wenn es noch keine gab)."""
    if not zuletzt:
        return None
    return (jetzt - datetime.fromisoformat(zuletzt)).total_seconds() / 3600


if __name__ == "__main__":
    if sys.argv[1:] == ["vor-backup"]:
        try:
            print("Wildkammer: Sicherung vor Home-Assistant-Backup:", vor_ha_backup())
        except Exception as f:  # Das Backup selbst soll trotzdem laufen
            print("Wildkammer: Sicherung vor Backup fehlgeschlagen:", f)
    else:
        print("Aufruf: python sicherung.py vor-backup")
