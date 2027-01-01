"""Datenbank-Aufbau und nummerierte Migrationen.

Jede Änderung am Datenbankaufbau ist eine Migration mit fester Nummer. Die erreichte Nummer steht in
PRAGMA user_version. Beim Start laufen nur die noch fehlenden Migrationen, jede in einer Transaktion.
Vorher wird die Datenbank nach sicherungen/ kopiert (die letzten {BEHALTEN} bleiben).

Neue Änderung: Funktion _mNNN(v, uhr) schreiben und unten in MIGRATIONEN anhängen.
Nie eine bestehende Migration ändern oder umnummerieren.
"""
import glob
import os
import sqlite3

BEHALTEN = 5

SCHEMA_ETIKETTEN = """
CREATE TABLE IF NOT EXISTS stuecke (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    art TEXT NOT NULL,
    begonnen TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pakete (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    stueck_id INTEGER NOT NULL REFERENCES stuecke(id),
    art TEXT NOT NULL,
    teil TEXT NOT NULL,
    datum TEXT NOT NULL,
    gewicht_g INTEGER CHECK (gewicht_g IS NULL OR gewicht_g > 0),
    status TEXT NOT NULL DEFAULT 'entwurf'
        CHECK (status IN ('entwurf', 'lager', 'raus', 'storniert')),
    erstellt TEXT NOT NULL,
    ausgelagert TEXT
);
CREATE INDEX IF NOT EXISTS pakete_status ON pakete(status, datum);
CREATE TABLE IF NOT EXISTS werte (schluessel TEXT PRIMARY KEY, wert TEXT);
"""

SCHEMA_VERKAUF = """
CREATE TABLE IF NOT EXISTS wurstprodukte (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
    einheit TEXT NOT NULL DEFAULT 'Stück',
    preis_cent INTEGER NOT NULL DEFAULT 0 CHECK (preis_cent >= 0),
    aktiv INTEGER NOT NULL DEFAULT 1 CHECK (aktiv IN (0, 1)),
    erstellt TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS wurstbewegungen (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    produkt_id INTEGER NOT NULL REFERENCES wurstprodukte(id),
    menge INTEGER NOT NULL CHECK (menge != 0),
    art TEXT NOT NULL,
    grund TEXT NOT NULL DEFAULT '',
    erstellt TEXT NOT NULL,
    referenz TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS kunden (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    telefon TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    adresse TEXT NOT NULL DEFAULT '',
    notiz TEXT NOT NULL DEFAULT '',
    aktiv INTEGER NOT NULL DEFAULT 1,
    erstellt TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bestellungen (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kunde_id INTEGER NOT NULL REFERENCES kunden(id),
    datum TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'offen',
    notiz TEXT NOT NULL DEFAULT '',
    erstellt TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bestellpositionen (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bestellung_id INTEGER NOT NULL REFERENCES bestellungen(id),
    produkt_id INTEGER NOT NULL REFERENCES wurstprodukte(id),
    produktname TEXT NOT NULL,
    einheit TEXT NOT NULL,
    menge INTEGER NOT NULL CHECK (menge > 0),
    einzelpreis_cent INTEGER NOT NULL CHECK (einzelpreis_cent >= 0),
    ausgeliefert INTEGER NOT NULL DEFAULT 0 CHECK (ausgeliefert >= 0)
);
CREATE TABLE IF NOT EXISTS bestell_fleisch (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bestellung_id INTEGER NOT NULL REFERENCES bestellungen(id),
    paket_id INTEGER NOT NULL REFERENCES pakete(id),
    preis_cent INTEGER CHECK (preis_cent IS NULL OR preis_cent >= 0),
    ausgeliefert INTEGER NOT NULL DEFAULT 0 CHECK (ausgeliefert IN (0, 1))
);
CREATE TABLE IF NOT EXISTS zahlungen (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bestellung_id INTEGER NOT NULL REFERENCES bestellungen(id),
    betrag_cent INTEGER NOT NULL CHECK (betrag_cent > 0),
    datum TEXT NOT NULL,
    methode TEXT NOT NULL DEFAULT '',
    notiz TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS auslieferungen (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bestellung_id INTEGER NOT NULL REFERENCES bestellungen(id),
    position_id INTEGER NOT NULL,
    menge INTEGER NOT NULL CHECK (menge > 0),
    datum TEXT NOT NULL,
    notiz TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS fleischpreise (
    art TEXT NOT NULL COLLATE NOCASE,
    teil TEXT NOT NULL COLLATE NOCASE,
    preis_kg_cent INTEGER NOT NULL CHECK (preis_kg_cent >= 0),
    PRIMARY KEY (art, teil)
);
CREATE TABLE IF NOT EXISTS wurst_druckauftraege (
    id TEXT PRIMARY KEY,
    produkt_id INTEGER NOT NULL REFERENCES wurstprodukte(id),
    erstellt TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'offen'
);
CREATE TABLE IF NOT EXISTS wurstpakete (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    auftrag TEXT NOT NULL UNIQUE,
    produkt_id INTEGER NOT NULL REFERENCES wurstprodukte(id),
    erstellt TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'entwurf',
    raus TEXT,
    grund TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS bestell_wunsch (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bestellung_id INTEGER NOT NULL REFERENCES bestellungen(id),
    art TEXT NOT NULL,
    teil TEXT NOT NULL,
    menge INTEGER NOT NULL CHECK (menge > 0)
);
CREATE TABLE IF NOT EXISTS vormerkungen (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kunde_id INTEGER REFERENCES kunden(id),
    text TEXT NOT NULL,
    erstellt TEXT NOT NULL,
    erledigt TEXT,
    bestellung_id INTEGER REFERENCES bestellungen(id)
);
CREATE TABLE IF NOT EXISTS chargen (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    produkt_id INTEGER NOT NULL REFERENCES wurstprodukte(id),
    name TEXT NOT NULL,
    beginn TEXT NOT NULL,
    kosten_cent INTEGER CHECK (kosten_cent IS NULL OR kosten_cent >= 0),
    notiz TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS teilstuecke (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    varianten TEXT NOT NULL DEFAULT '',
    erstellt TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS einstellungen (
    schluessel TEXT PRIMARY KEY,
    wert TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS packliste (
    bestellung_id INTEGER PRIMARY KEY REFERENCES bestellungen(id)
);
CREATE INDEX IF NOT EXISTS wurstbewegungen_produkt ON wurstbewegungen(produkt_id);
CREATE INDEX IF NOT EXISTS bestellungen_kunde ON bestellungen(kunde_id, datum);
CREATE INDEX IF NOT EXISTS bestell_fleisch_paket ON bestell_fleisch(paket_id);
"""

HONIG = ["Rapshonig", "Lindenhonig"]

STARTSORTIMENT = [
    ("Salami", "Stück", 1600), ("Jagdwurst", "Stück", 700),
    ("Pfefferbeißer 5er-Pack", "Packung", 500), ("Pfefferbeißer 10er-Pack", "Packung", 1000),
    ("Knacker", "Packung", 1000), ("Bratwurst", "Packung", 700),
]


class ZuNeu(RuntimeError):
    """Die Datenbank wurde von einer neueren App-Version angelegt."""


def _spalten(v, tabelle):
    return [z[1] for z in v.execute(f"PRAGMA table_info({tabelle})")]


def _anweisungen(text):
    for befehl in text.split(";"):
        if befehl.strip():
            yield befehl


def _m001(v, uhr):
    """Stand 2.36: alle Tabellen und Spalten, die bis dahin beim Start nachgezogen wurden."""
    for befehl in _anweisungen(SCHEMA_ETIKETTEN):
        v.execute(befehl)
    if "stueckzahl" not in _spalten(v, "pakete"):
        v.execute("ALTER TABLE pakete ADD COLUMN stueckzahl INTEGER")
    if "datum_art" not in _spalten(v, "pakete"):
        # tag = TT.MM.JJJJ, monat = MM/JJJJ (Rückdatiertes), keins = ohne Datum aufs Etikett
        v.execute("ALTER TABLE pakete ADD COLUMN datum_art TEXT")
    if "preis_cent" not in _spalten(v, "pakete"):
        v.execute("ALTER TABLE pakete ADD COLUMN preis_cent INTEGER")
    for befehl in _anweisungen(SCHEMA_VERKAUF):
        v.execute(befehl)
    if "rabatt_cent" not in _spalten(v, "bestellungen"):
        v.execute("ALTER TABLE bestellungen ADD COLUMN rabatt_cent INTEGER NOT NULL DEFAULT 0")
    jetzt = uhr().isoformat()
    # Startsortiment nur beim allerersten Start, damit Umbenennungen bleiben.
    if v.execute("SELECT COUNT(*) FROM wurstprodukte").fetchone()[0] == 0:
        v.executemany("INSERT INTO wurstprodukte(name, einheit, preis_cent, erstellt) VALUES(?, ?, ?, ?)",
                      [(n, e, p, jetzt) for n, e, p in STARTSORTIMENT])
    # Seit 2.13: Lieferdatum für die Zahlungserinnerung.
    if "ausgeliefert_am" not in _spalten(v, "bestellungen"):
        v.execute("ALTER TABLE bestellungen ADD COLUMN ausgeliefert_am TEXT")
        v.execute("UPDATE bestellungen SET ausgeliefert_am = COALESCE("
                  "(SELECT MAX(a.datum) FROM auslieferungen a WHERE a.bestellung_id = bestellungen.id), "
                  "datum || 'T12:00:00') WHERE status = 'ausgeliefert'")
    if "quittiert" not in _spalten(v, "bestellungen"):
        v.execute("ALTER TABLE bestellungen ADD COLUMN quittiert INTEGER NOT NULL DEFAULT 0")
    if "zaehlbar" not in _spalten(v, "teilstuecke"):
        v.execute("ALTER TABLE teilstuecke ADD COLUMN zaehlbar INTEGER NOT NULL DEFAULT 0")
    # Honig kam später dazu: gleiche Tabelle, Produkte haben eine Kategorie.
    if "kategorie" not in _spalten(v, "wurstprodukte"):
        v.execute("ALTER TABLE wurstprodukte ADD COLUMN kategorie TEXT NOT NULL DEFAULT 'wurst'")
        for name in HONIG:
            if not v.execute("SELECT 1 FROM wurstprodukte WHERE name = ?", (name,)).fetchone():
                v.execute("INSERT INTO wurstprodukte(name, einheit, preis_cent, erstellt, kategorie) "
                          "VALUES(?, 'Glas 500 g', 0, ?, 'honig')", (name, jetzt))


def _m002(v, uhr):
    """2.45: Haltbarkeit je Tüte (verbrauchen_bis) und Merker, wann die Fälligkeit aufs Handy gemeldet wurde."""
    if "verbrauchen_bis" not in _spalten(v, "pakete"):
        v.execute("ALTER TABLE pakete ADD COLUMN verbrauchen_bis TEXT")
    if "haltbar_gemeldet" not in _spalten(v, "pakete"):
        v.execute("ALTER TABLE pakete ADD COLUMN haltbar_gemeldet TEXT")


def _m003(v, uhr):
    """2.50: Eigenbedarf – Packungen und Gläser, die Julius für sich zurücklegt (bleiben im Lager, sind nicht frei)."""
    if "eigen" not in _spalten(v, "wurstprodukte"):
        v.execute("ALTER TABLE wurstprodukte ADD COLUMN eigen INTEGER NOT NULL DEFAULT 0")


MIGRATIONEN = [_m001, _m002, _m003]
ZIEL = len(MIGRATIONEN)


def stand(pfad):
    v = sqlite3.connect(str(pfad), timeout=15)
    try:
        return v.execute("PRAGMA user_version").fetchone()[0]
    finally:
        v.close()


def _hat_daten(v):
    return v.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table'").fetchone()[0] > 0


def sichern(pfad, von, uhr):
    """Kopie vor der Migration nach sicherungen/; ältere als die letzten BEHALTEN werden gelöscht."""
    ordner = os.path.join(os.path.dirname(os.path.abspath(str(pfad))), "sicherungen")
    os.makedirs(ordner, exist_ok=True)
    ziel = os.path.join(ordner, f"vor-migration-v{von}-{uhr().strftime('%Y%m%d-%H%M%S')}.db")
    q, z = sqlite3.connect(str(pfad)), sqlite3.connect(ziel)
    try:
        with z:
            q.backup(z)
    finally:
        q.close()
        z.close()
    for alt in sorted(glob.glob(os.path.join(ordner, "vor-migration-*.db")))[:-BEHALTEN]:
        os.remove(alt)
    return ziel


def aktualisieren(pfad, uhr):
    """Bringt die Datenbank auf den neuesten Stand. Gibt die Liste der gelaufenen Nummern zurück."""
    v = sqlite3.connect(str(pfad), timeout=15, isolation_level=None)
    try:
        v.execute("PRAGMA journal_mode=WAL")
        jetzt = v.execute("PRAGMA user_version").fetchone()[0]
        if jetzt > ZIEL:
            raise ZuNeu(f"Die Datenbank hat Stand {jetzt}, diese App-Version kennt nur bis {ZIEL}. "
                        "Bitte die neuere Wildkammer-Version einspielen oder die Sicherung zurückholen.")
        if jetzt == ZIEL:
            return []
        if _hat_daten(v):
            sichern(pfad, jetzt, uhr)
        gelaufen = []
        v.execute("BEGIN IMMEDIATE")
        try:
            # Ein zweiter Prozess kann inzwischen migriert haben.
            jetzt = v.execute("PRAGMA user_version").fetchone()[0]
            for nummer in range(jetzt + 1, ZIEL + 1):
                MIGRATIONEN[nummer - 1](v, uhr)
                gelaufen.append(nummer)
            v.execute(f"PRAGMA user_version = {ZIEL}")
            v.execute("COMMIT")
        except BaseException:
            v.execute("ROLLBACK")
            raise
        return gelaufen
    finally:
        v.close()
