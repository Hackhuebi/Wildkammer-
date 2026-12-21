"""Sicherungen in mehreren Ständen, Prüfung, Seite und Warnung."""
import os
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_verkauf import api, c, uhr, zugang  # noqa: F401,E402

import erinnerung  # noqa: E402
import sicherung  # noqa: E402
from db import Datenbank  # noqa: E402
from verkauf import Verkauf  # noqa: E402

ZONE = ZoneInfo("Europe/Berlin")


@pytest.fixture
def ordner(tmp_path, monkeypatch):
    o = tmp_path / "sicherungen"
    monkeypatch.setattr(sicherung, "ORDNER", str(o))
    return o


def test_behalten_tage_wochen_monate():
    heute = date(2026, 12, 21)
    alle = [(heute - timedelta(days=i)).isoformat() for i in range(400)]
    bleiben = sicherung.behalten(alle, heute)
    assert {(heute - timedelta(days=i)).isoformat() for i in range(7)} <= bleiben
    assert "2026-12-06" in bleiben and "2026-12-05" not in bleiben  # neueste der Woche 30.11.–6.12.
    assert "2026-11-29" in bleiben and "2026-11-28" not in bleiben  # Woche 23.–29.11.
    assert "2026-11-30" in bleiben          # neueste im November
    assert "2026-01-31" in bleiben and "2025-12-31" not in bleiben  # 12 Monate inkl. Dezember 2026
    assert len(bleiben) <= 7 + 4 + 12


def test_anlegen_pruefen_aufraeumen(tmp_path, ordner):
    pfad = tmp_path / "w.db"
    vk = Verkauf(Datenbank(pfad))
    os.makedirs(ordner)
    for tag in ("2025-01-15", "2026-12-01", "2026-12-20"):
        (ordner / f"wildkammer-{tag}.db").write_bytes(b"alt")
    (ordner / "fremd.txt").write_text("bleibt")
    jetzt = datetime(2026, 12, 21, 3, 5, tzinfo=ZONE)
    assert sicherung.anlegen(str(pfad), jetzt=jetzt) == "wildkammer-2026-12-21.db"
    namen = sorted(os.listdir(ordner))
    assert namen == ["fremd.txt", "wildkammer-2026-12-01.db", "wildkammer-2026-12-20.db", "wildkammer-2026-12-21.db"]
    s = sqlite3.connect(ordner / "wildkammer-2026-12-21.db")
    assert s.execute("SELECT COUNT(*) FROM wurstprodukte").fetchone()[0] > 0
    s.close()
    assert vk.einstellung("sicherung_zuletzt") == "2026-12-21T03:05:00+01:00"
    assert vk.einstellung("sicherung_fehler") == ""
    # Zweimal am selben Tag: eine Datei
    sicherung.anlegen(str(pfad), jetzt=jetzt + timedelta(hours=5))
    assert len([n for n in os.listdir(ordner) if n.startswith("wildkammer-2026-12-21")]) == 1


def test_kaputte_kopie_wird_nicht_abgelegt(tmp_path, ordner, monkeypatch):
    pfad = tmp_path / "w.db"
    vk = Verkauf(Datenbank(pfad))

    def kaputt(p):
        raise sicherung.SicherungFehler("Kopie beschädigt: Test")
    monkeypatch.setattr(sicherung, "_pruefen", kaputt)
    with pytest.raises(sicherung.SicherungFehler):
        sicherung.anlegen(str(pfad), jetzt=datetime(2026, 12, 21, 3, 5, tzinfo=ZONE))
    assert sicherung.liste() == [] and not [n for n in os.listdir(ordner) if n.endswith(".neu")]
    assert "beschädigt" in vk.einstellung("sicherung_fehler")


def test_vor_ha_backup_leert_wal(tmp_path, ordner):
    pfad = tmp_path / "w.db"
    Verkauf(Datenbank(pfad))
    v = sqlite3.connect(pfad)
    v.execute("PRAGMA journal_mode=WAL")
    v.execute("INSERT INTO kunden(name, erstellt) VALUES('Anna', 'x')")
    v.commit()
    assert sicherung.vor_ha_backup(str(pfad), jetzt=datetime(2026, 12, 21, 4, 0, tzinfo=ZONE))
    assert not os.path.exists(str(pfad) + "-wal") or os.path.getsize(str(pfad) + "-wal") == 0
    v.close()


def test_seite_jetzt_sichern_und_laden(c, ordner):
    html = c.get("/sicherung").get_data(as_text=True)
    assert "Noch keine Sicherung" in html and "Jetzt sichern" in html
    r = c.post("/sicherung/jetzt")
    assert "Gesichert" in r.headers["Location"]
    html = c.get("/sicherung").get_data(as_text=True)
    assert "Letzte Sicherung vor wenigen Minuten" in html and "08.11.2026" in html
    name = sicherung.liste()[0]["name"]
    assert c.get(f"/sicherung/datei/{name}").data[:15] == b"SQLite format 3"
    assert c.get("/sicherung/datei/..%2Fw.db").status_code == 404
    assert c.get("/sicherung/datei/v.db").status_code == 404


def test_warnung_bei_alter_sicherung(tmp_path):
    vk = Verkauf(Datenbank(tmp_path / "w.db"))
    gesendet = []
    anfrage = lambda url, daten: gesendet.append(daten)  # noqa: E731
    jetzt = datetime(2026, 12, 21, 9, 0, tzinfo=ZONE)
    assert not erinnerung.sicherung_warnen(vk, jetzt, anfrage)          # kein Ziel
    vk.einstellung_setzen("erinnerung_ziel", "mobile_app_iphone")
    assert not erinnerung.sicherung_warnen(vk, jetzt, anfrage)          # noch nie gesichert, kein Fehler
    vk.einstellung_setzen("sicherung_zuletzt", (jetzt - timedelta(hours=20)).isoformat())
    assert not erinnerung.sicherung_warnen(vk, jetzt, anfrage)          # frisch
    vk.einstellung_setzen("sicherung_zuletzt", (jetzt - timedelta(days=3)).isoformat())
    assert erinnerung.sicherung_warnen(vk, jetzt, anfrage)
    assert "vor 3 Tagen" in gesendet[0]["message"]
    assert not erinnerung.sicherung_warnen(vk, jetzt + timedelta(hours=2), anfrage)  # einmal am Tag
    vk.einstellung_setzen("sicherung_zuletzt", (jetzt - timedelta(hours=5)).isoformat())
    vk.einstellung_setzen("sicherung_fehler", "Platte voll")
    assert erinnerung.sicherung_warnen(vk, jetzt + timedelta(days=1), anfrage)
    assert "Platte voll" in gesendet[1]["message"]
