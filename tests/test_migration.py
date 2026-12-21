"""Nummerierte Migrationen: alte Datenbanken werden einmal aktualisiert und vorher gesichert."""
import os
import sqlite3
from datetime import datetime

import pytest

import migration
from db import Datenbank
from verkauf import Verkauf

UHR = lambda: datetime(2026, 12, 21, 22, 0)  # noqa: E731

# So sah eine Datenbank aus Version 2.0 aus: ohne Honig, Rabatt, Lieferdatum, Stückzahl …
ALT_2_0 = """
CREATE TABLE stuecke (id INTEGER PRIMARY KEY AUTOINCREMENT, art TEXT NOT NULL, begonnen TEXT NOT NULL);
CREATE TABLE pakete (id INTEGER PRIMARY KEY AUTOINCREMENT, stueck_id INTEGER NOT NULL REFERENCES stuecke(id),
  art TEXT NOT NULL, teil TEXT NOT NULL, datum TEXT NOT NULL, gewicht_g INTEGER, status TEXT NOT NULL DEFAULT 'entwurf',
  erstellt TEXT NOT NULL, ausgelagert TEXT);
CREATE TABLE werte (schluessel TEXT PRIMARY KEY, wert TEXT);
CREATE TABLE wurstprodukte (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL COLLATE NOCASE UNIQUE,
  einheit TEXT NOT NULL DEFAULT 'Stück', preis_cent INTEGER NOT NULL DEFAULT 0, aktiv INTEGER NOT NULL DEFAULT 1,
  erstellt TEXT NOT NULL);
CREATE TABLE kunden (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, telefon TEXT NOT NULL DEFAULT '',
  email TEXT NOT NULL DEFAULT '', adresse TEXT NOT NULL DEFAULT '', notiz TEXT NOT NULL DEFAULT '',
  aktiv INTEGER NOT NULL DEFAULT 1, erstellt TEXT NOT NULL);
CREATE TABLE bestellungen (id INTEGER PRIMARY KEY AUTOINCREMENT, kunde_id INTEGER NOT NULL REFERENCES kunden(id),
  datum TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'offen', notiz TEXT NOT NULL DEFAULT '', erstellt TEXT NOT NULL);
CREATE TABLE auslieferungen (id INTEGER PRIMARY KEY AUTOINCREMENT, bestellung_id INTEGER NOT NULL,
  position_id INTEGER NOT NULL, menge INTEGER NOT NULL, datum TEXT NOT NULL, notiz TEXT NOT NULL DEFAULT '');
CREATE TABLE teilstuecke (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
  varianten TEXT NOT NULL DEFAULT '', erstellt TEXT NOT NULL);
INSERT INTO stuecke VALUES (1, 'Reh', '2025-10-01T10:00:00');
INSERT INTO pakete VALUES (1, 1, 'Reh', 'Rücken', '2025-10-01', 800, 'lager', '2025-10-01T10:00:00', NULL);
INSERT INTO wurstprodukte VALUES (1, 'Salami', 'Stück', 1600, 1, '2025-10-01');
INSERT INTO kunden(id, name, erstellt) VALUES (1, 'Anna', '2025-10-01');
INSERT INTO bestellungen VALUES (1, 1, '2025-10-02', 'ausgeliefert', '', '2025-10-02T09:00:00');
"""


def alte_db(pfad):
    v = sqlite3.connect(pfad)
    v.executescript(ALT_2_0)
    v.close()


def test_neue_datenbank_hat_endstand_ohne_sicherung(tmp_path):
    pfad = tmp_path / "neu.db"
    Datenbank(pfad, UHR)
    assert migration.stand(pfad) == migration.ZIEL
    assert not (tmp_path / "sicherungen").exists()
    namen = [p["name"] for p in Verkauf(Datenbank(pfad, UHR)).produkte()]
    assert "Salami" in namen and "Rapshonig" in namen


def test_alte_datenbank_wird_gesichert_und_aktualisiert(tmp_path):
    pfad = tmp_path / "wildkammer.db"
    alte_db(pfad)
    vk = Verkauf(Datenbank(pfad, UHR))
    assert migration.stand(pfad) == migration.ZIEL
    # Daten bleiben, neue Spalten sind da, Honig kam dazu, Startsortiment nicht doppelt
    namen = [p["name"] for p in vk.produkte()]
    assert namen.count("Salami") == 1 and "Jagdwurst" not in namen and "Lindenhonig" in namen
    v = sqlite3.connect(pfad)
    assert v.execute("SELECT ausgeliefert_am FROM bestellungen WHERE id = 1").fetchone()[0] == "2025-10-02T12:00:00"
    assert {"stueckzahl", "datum_art", "preis_cent"} <= {z[1] for z in v.execute("PRAGMA table_info(pakete)")}
    v.close()
    # Sicherung vom alten Stand liegt daneben und ist unverändert
    sicherungen = os.listdir(tmp_path / "sicherungen")
    assert sicherungen == ["vor-migration-v0-20261221-220000.db"]
    s = sqlite3.connect(tmp_path / "sicherungen" / sicherungen[0])
    assert "kategorie" not in {z[1] for z in s.execute("PRAGMA table_info(wurstprodukte)")}
    s.close()
    # Zweiter Start: nichts mehr zu tun, keine neue Sicherung
    assert migration.aktualisieren(pfad, UHR) == []
    assert len(os.listdir(tmp_path / "sicherungen")) == 1


def test_nur_die_letzten_sicherungen_bleiben(tmp_path):
    pfad = tmp_path / "w.db"
    alte_db(pfad)
    for i in range(migration.BEHALTEN + 3):
        migration.sichern(pfad, 0, lambda i=i: datetime(2026, 1, 1, 0, 0, i))
    assert len(os.listdir(tmp_path / "sicherungen")) == migration.BEHALTEN


def test_neuere_datenbank_wird_nicht_angefasst(tmp_path):
    pfad = tmp_path / "w.db"
    Datenbank(pfad, UHR)
    v = sqlite3.connect(pfad)
    v.execute(f"PRAGMA user_version = {migration.ZIEL + 1}")
    v.close()
    with pytest.raises(migration.ZuNeu):
        Datenbank(pfad, UHR)


def test_fehlgeschlagene_migration_aendert_nichts(tmp_path, monkeypatch):
    pfad = tmp_path / "w.db"
    alte_db(pfad)

    def kaputt(v, uhr):
        v.execute("CREATE TABLE halb (x)")
        raise RuntimeError("Absicht")
    monkeypatch.setattr(migration, "MIGRATIONEN", migration.MIGRATIONEN + [kaputt])
    monkeypatch.setattr(migration, "ZIEL", migration.ZIEL + 1)
    with pytest.raises(RuntimeError):
        migration.aktualisieren(pfad, UHR)
    v = sqlite3.connect(pfad)
    assert v.execute("PRAGMA user_version").fetchone()[0] == 0
    assert not v.execute("SELECT 1 FROM sqlite_master WHERE name IN ('halb', 'zahlungen')").fetchone()
    v.close()
