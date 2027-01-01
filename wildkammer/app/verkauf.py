"""Verkauf: Wurstlager, Kunden, Bestellungen, Zahlungen und Auslieferung.

Bestellt werden kann nur, was frei im Lager ist. Wurst wird als Menge reserviert,
Fleisch als einzelne Tüten (die ältesten passenden zuerst).
"""
import difflib
import json
import re
from datetime import datetime, timedelta
import unicodedata

from db import Fehler, code
from migration import HONIG, STARTSORTIMENT  # noqa: F401 (von außen genutzt)


KATEGORIEN = {"wurst": "Wurst", "honig": "Honig"}


# Zählt nur Bestellungen, die nicht storniert und nicht zurückgestellt (Vorbestellung) sind.
RESERVIERT_WURST = """
    SELECT COALESCE(SUM(bp.menge - bp.ausgeliefert), 0) FROM bestellpositionen bp
    JOIN bestellungen b ON b.id = bp.bestellung_id
    WHERE bp.produkt_id = ? AND b.status NOT IN ('storniert', 'zurueckgestellt')
"""
BESTAND_WURST = "SELECT COALESCE(SUM(menge), 0) FROM wurstbewegungen WHERE produkt_id = ?"
# Nicht frei: bestellt (wie RESERVIERT_WURST) plus für den Eigenbedarf zurückgelegt.
GEBUNDEN_WURST = """
    SELECT (SELECT COALESCE(SUM(bp.menge - bp.ausgeliefert), 0) FROM bestellpositionen bp
            JOIN bestellungen b ON b.id = bp.bestellung_id
            WHERE bp.produkt_id = ?1 AND b.status NOT IN ('storniert', 'zurueckgestellt'))
         + COALESCE((SELECT eigen FROM wurstprodukte WHERE id = ?1), 0)
"""
EIGEN_GRUENDE = ("eigenverbrauch", "eigenbedarf")
# Tüten, die schon einer offenen Bestellung gehören.
FLEISCH_VERGEBEN = """
    SELECT bf.paket_id FROM bestell_fleisch bf JOIN bestellungen b ON b.id = bf.bestellung_id
    WHERE b.status NOT IN ('storniert', 'zurueckgestellt')
"""

_ZAHLWORT = {"fünfer": "5er", "fuenfer": "5er", "zehner": "10er", "fünf": "5er", "zehn": "10er"}
_FUELL = {"pack", "packung", "packungen", "packs", "stück", "stueck", "x", "mal", "der", "die", "das", "von"}


def euro(cent):
    if cent is None:
        return "Preis offen"
    return f"{cent / 100:.2f}".replace(".", ",") + " €"


def _flach(text):
    t = unicodedata.normalize("NFKC", str(text or "")).casefold().replace("ß", "ss")
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue")):
        t = t.replace(a, b)
    return t


# Hack einer echten Wildart (Reh, Schwarzwild …) sind große Pakete für die eigene Hackherstellung:
# Rohware für die Wurst, nicht verkäuflich. Fertig abgewogenes Hack läuft unter der Wildart „Gemischt“.
GEMISCHT = "Gemischt"
ROHWARE_TEILE = {"hack", "rippenfleisch", "wurstfleisch"}


def ist_rohware(art, teil):
    """Hack (auch „Hack mager“, „Hack durchwachsen“) Rippenfleisch und Wurstfleisch von Reh, Schwarzwild usw. sind Rohware."""
    return _flach(teil).split(" ")[0] in ROHWARE_TEILE and _flach(art).split(" ")[0] != _flach(GEMISCHT)


def _woerter(text):
    t = _flach(text)
    t = re.sub(r"(\d+)\s*(?:er)?[\s-]*(?:pack|packung)", r"\1er", t)
    w = re.findall(r"[a-z0-9]+", t)
    w = [_ZAHLWORT.get(x, x) for x in w]
    w = [y for x in w for y in ([x[:-5], "honig"] if x.endswith("honig") and len(x) > 6 else [x])]
    w = [{"linde": "linden"}.get(x, x) for x in w]
    w = [x + "er" if x.isdigit() else x for x in w]
    return [x for x in w if x not in _FUELL]


def _cent(wert):
    """Euro als Zahl oder Text in Cent. Leer ergibt None."""
    if wert is None or str(wert).strip() == "":
        return None
    try:
        c = round(float(str(wert).replace("€", "").replace(",", ".").strip()) * 100)
    except ValueError:
        raise Fehler("betrag_ungueltig")
    if c < 0 or c > 10_000_000:
        raise Fehler("betrag_ungueltig")
    return c


def _ganz(wert, feld="menge"):
    # Home Assistant liefert Zahlen aus Eingabefeldern manchmal als "3.0".
    text = str(wert).strip().replace(",", ".")
    try:
        zahl = float(text)
    except (TypeError, ValueError):
        raise Fehler(f"{feld}_ungueltig")
    if not zahl.is_integer() or abs(zahl) > 10**9:
        raise Fehler(f"{feld}_ungueltig")
    return int(zahl)


def _eigen_grund(grund):
    """Entnahme für sich selbst (Eigenverbrauch/Eigenbedarf) nimmt zuerst aus dem Eigenbedarf."""
    return (grund or "").strip().lower().startswith(EIGEN_GRUENDE)


def wurst_code(nummer):
    return f"P-{int(nummer):06d}"


class Verkauf:
    def __init__(self, datenbank):
        # Tabellen legt die Datenbank selbst an (migration.py).
        self.d = datenbank

    def _jetzt(self):
        return self.d.uhr().isoformat()

    def _heute(self):
        return self.d.uhr().date().isoformat()

    # ---------------- Wurst ----------------
    def produkte(self, nur_aktiv=True):
        with self.d._verbindung() as v:
            sql = "SELECT * FROM wurstprodukte" + (" WHERE aktiv = 1" if nur_aktiv else "")
            aus = []
            # Wurst zuerst, dann Honig
            for p in v.execute(sql + " ORDER BY aktiv DESC, kategorie = 'honig', name"):
                p = dict(p)
                p["bestand"] = v.execute(BESTAND_WURST, (p["id"],)).fetchone()[0]
                p["reserviert"] = v.execute(RESERVIERT_WURST, (p["id"],)).fetchone()[0]
                p["eigen"] = p.get("eigen") or 0
                p["frei"] = p["bestand"] - p["reserviert"] - p["eigen"]
                aus.append(p)
            return aus

    def produkt(self, pid):
        return next((p for p in self.produkte(False) if p["id"] == pid), None)

    def produkt_finden(self, text):
        """Findet ein Wurstprodukt aus freier Sprache, z. B. "10er Pfefferbeißer"."""
        with self.d._verbindung() as v:
            alle = [dict(p) for p in v.execute("SELECT * FROM wurstprodukte WHERE aktiv = 1")]
        frage = set(_woerter(text))
        if not frage:
            raise Fehler("produkt_unklar", eingabe=str(text), auswahl=[p["name"] for p in alle])
        gleich = [p for p in alle if set(_woerter(p["name"])) == frage]
        if len(gleich) == 1:
            return gleich[0]
        teil = [p for p in alle if frage <= set(_woerter(p["name"]))]
        if len(teil) == 1:
            return teil[0]
        if len(teil) > 1:
            raise Fehler("produkt_unklar", eingabe=str(text), auswahl=[p["name"] for p in teil])
        # Tippfehler oder Verhörer: nur ein eindeutiger, sehr ähnlicher Treffer zählt.
        f = " ".join(sorted(frage))
        werte = sorted(
            ((difflib.SequenceMatcher(None, f, " ".join(sorted(_woerter(p["name"])))).ratio(), p) for p in alle),
            key=lambda x: -x[0],
        )
        if werte and werte[0][0] >= 0.8 and (len(werte) == 1 or werte[1][0] < werte[0][0] - 0.1):
            return werte[0][1]
        raise Fehler("produkt_unbekannt", eingabe=str(text), auswahl=[p["name"] for p in alle])

    def produkt_anlegen(self, name, einheit, preis, kategorie="wurst"):
        name, einheit = (name or "").strip(), (einheit or "").strip() or "Stück"
        kategorie = kategorie if kategorie in KATEGORIEN else "wurst"
        if not name or len(name) > 60:
            raise Fehler("name_ungueltig")
        with self.d._verbindung() as v:
            if v.execute("SELECT 1 FROM wurstprodukte WHERE name = ?", (name,)).fetchone():
                raise Fehler("produkt_existiert")
            c = v.execute(
                "INSERT INTO wurstprodukte(name, einheit, preis_cent, erstellt, kategorie) VALUES(?, ?, ?, ?, ?)",
                (name, einheit, _cent(preis) or 0, self._jetzt(), kategorie),
            )
            return c.lastrowid

    def produkt_aendern(self, pid, name, einheit, preis, aktiv, kategorie=None):
        name, einheit = (name or "").strip(), (einheit or "").strip()
        if not name or not einheit:
            raise Fehler("name_ungueltig")
        with self.d._verbindung() as v:
            if v.execute("SELECT 1 FROM wurstprodukte WHERE name = ? AND id != ?", (name, pid)).fetchone():
                raise Fehler("produkt_existiert")
            v.execute(
                "UPDATE wurstprodukte SET name = ?, einheit = ?, preis_cent = ?, aktiv = ? WHERE id = ?",
                (name, einheit, _cent(preis) or 0, 1 if aktiv else 0, pid),
            )
            if kategorie in KATEGORIEN:
                v.execute("UPDATE wurstprodukte SET kategorie = ? WHERE id = ?", (kategorie, pid))

    def wurst_buchen(self, pid, menge, art, grund=""):
        """Zugang, Entnahme ohne Kunde (z. B. Eigenverbrauch) oder Inventurkorrektur mit Grund."""
        menge = _ganz(menge)
        if art in ("zugang", "entnahme") and not 0 < menge <= 10000:
            raise Fehler("menge_ungueltig")
        if art == "entnahme":
            menge, grund = -menge, (grund or "").strip() or "Eigenverbrauch"
        if art == "korrektur" and (menge == 0 or not (grund or "").strip()):
            raise Fehler("grund_fehlt")
        if art not in ("zugang", "korrektur", "entnahme"):
            raise Fehler("art_ungueltig")
        with self.d._verbindung() as v:
            return self._buchen(v, pid, menge, art, grund, eigen_zuerst=_eigen_grund(grund))

    def _buchen(self, v, pid, menge, art, grund, eigen_zuerst=False):
        """Bucht eine Bewegung. Weniger Ware nimmt erst das Freie, dann den Eigenbedarf;
        bei eigen_zuerst (Entnahme für Eigenverbrauch) erst den Eigenbedarf. Bestelltes bleibt geschützt."""
        p = v.execute("SELECT name, eigen FROM wurstprodukte WHERE id = ?", (pid,)).fetchone()
        if not p:
            raise Fehler("produkt_unbekannt")
        bestand = v.execute(BESTAND_WURST, (pid,)).fetchone()[0]
        reserviert = v.execute(RESERVIERT_WURST, (pid,)).fetchone()[0]
        eigen = p["eigen"] or 0
        if menge < 0 and eigen:
            frei = max(bestand - reserviert - eigen, 0)
            aus_eigen = min(eigen, -menge) if eigen_zuerst else min(eigen, max(-menge - frei, 0))
            if aus_eigen:
                eigen -= aus_eigen
                v.execute("UPDATE wurstprodukte SET eigen = ? WHERE id = ?", (eigen, pid))
        if bestand + menge < reserviert + eigen:
            raise Fehler("reservierung_unterschritten", ware=p["name"], frei=max(bestand - reserviert - eigen, 0),
                         reserviert=reserviert, bestand=bestand)
        v.execute(
            "INSERT INTO wurstbewegungen(produkt_id, menge, art, grund, erstellt) VALUES(?, ?, ?, ?, ?)",
            (pid, menge, art, (grund or "").strip(), self._jetzt()),
        )
        return bestand + menge

    def wurst_aenderungen(self, posten, grund=""):
        """Plus bucht Zugang, Minus Entnahme, für mehrere Produkte auf einmal: alles oder nichts.
        posten: {produkt_id: +/-menge}. Liefert (eingebucht, entnommen)."""
        posten = {int(pid): _ganz(m) for pid, m in posten.items()}
        posten = {pid: m for pid, m in posten.items() if m}
        if not posten:
            raise Fehler("nichts_gewaehlt")
        if any(abs(m) > 10000 for m in posten.values()):
            raise Fehler("menge_ungueltig")
        grund = (grund or "").strip() or "Eigenverbrauch"
        with self.d._verbindung() as v:
            for pid, m in posten.items():
                self._buchen(v, pid, m, "zugang" if m > 0 else "entnahme", "" if m > 0 else grund,
                             eigen_zuerst=_eigen_grund(grund))
        return (sum(m for m in posten.values() if m > 0), -sum(m for m in posten.values() if m < 0))

    def wurst_buchen_mehrere(self, posten, art, grund=""):
        """Bucht Zugang oder Entnahme für mehrere Produkte auf einmal: alles oder nichts.
        posten: {produkt_id: menge}. Liefert die Gesamtzahl der gebuchten Packungen."""
        if art not in ("zugang", "entnahme"):
            raise Fehler("art_ungueltig")
        posten = {int(pid): _ganz(m) for pid, m in posten.items()}
        posten = {pid: m for pid, m in posten.items() if m}
        if not posten:
            raise Fehler("nichts_gewaehlt")
        if any(not 0 < m <= 10000 for m in posten.values()):
            raise Fehler("menge_ungueltig")
        grund = (grund or "").strip() or ("Eigenverbrauch" if art == "entnahme" else "")
        with self.d._verbindung() as v:
            for pid, m in posten.items():
                self._buchen(v, pid, -m if art == "entnahme" else m, art, grund,
                             eigen_zuerst=art == "entnahme" and _eigen_grund(grund))
        return sum(posten.values())

    # ---------------- Eigenbedarf ----------------
    def eigenbedarf(self):
        """Alles, was für Julius zurückgelegt ist (Wurst und Honig)."""
        return [p for p in self.produkte(nur_aktiv=False) if p["eigen"] > 0]

    def eigen_zuruecklegen(self, pid, menge):
        """Freie Ware für den Eigenbedarf zurücklegen. Bestelltes kann nicht zurückgelegt werden."""
        menge = _ganz(menge)
        if not 0 < menge <= 10000:
            raise Fehler("menge_ungueltig")
        with self.d._verbindung() as v:
            p = v.execute("SELECT name, eigen FROM wurstprodukte WHERE id = ?", (pid,)).fetchone()
            if not p:
                raise Fehler("produkt_unbekannt")
            frei = v.execute(BESTAND_WURST, (pid,)).fetchone()[0] - v.execute(GEBUNDEN_WURST, (pid,)).fetchone()[0]
            if frei < menge:
                raise Fehler("bestand_nicht_ausreichend", ware=p["name"], frei=max(frei, 0), gewuenscht=menge)
            v.execute("UPDATE wurstprodukte SET eigen = eigen + ? WHERE id = ?", (menge, pid))
            return (p["eigen"] or 0) + menge

    def eigen_freigeben(self, pid, menge):
        """Zurückgelegte Ware wieder in den Verkauf geben (bleibt im Lager)."""
        menge = _ganz(menge)
        with self.d._verbindung() as v:
            p = v.execute("SELECT name, eigen FROM wurstprodukte WHERE id = ?", (pid,)).fetchone()
            if not p:
                raise Fehler("produkt_unbekannt")
            if not 0 < menge <= (p["eigen"] or 0):
                raise Fehler("menge_ungueltig", ware=p["name"])
            v.execute("UPDATE wurstprodukte SET eigen = eigen - ? WHERE id = ?", (menge, pid))
            return p["eigen"] - menge

    def eigen_verbraucht(self, pid, menge, grund="Eigenbedarf"):
        """Zurückgelegte Ware ist gegessen oder verschenkt: verlässt das Lager und den Eigenbedarf."""
        menge = _ganz(menge)
        with self.d._verbindung() as v:
            p = v.execute("SELECT name, eigen FROM wurstprodukte WHERE id = ?", (pid,)).fetchone()
            if not p:
                raise Fehler("produkt_unbekannt")
            if not 0 < menge <= (p["eigen"] or 0):
                raise Fehler("menge_ungueltig", ware=p["name"])
            self._buchen(v, pid, -menge, "entnahme", grund or "Eigenbedarf", eigen_zuerst=True)
            return p["eigen"] - menge

    def bewegungen(self, pid=None, anzahl=40):
        sql = ("SELECT w.*, p.name FROM wurstbewegungen w JOIN wurstprodukte p ON p.id = w.produkt_id"
               + (" WHERE w.produkt_id = ?" if pid else "") + " ORDER BY w.id DESC LIMIT ?")
        with self.d._verbindung() as v:
            return [dict(z) for z in v.execute(sql, ((pid, anzahl) if pid else (anzahl,)))]

    def druckauftrag(self, pid):
        import uuid
        with self.d._verbindung() as v:
            p = v.execute("SELECT * FROM wurstprodukte WHERE id = ? AND aktiv = 1", (pid,)).fetchone()
            if not p:
                raise Fehler("produkt_unbekannt")
            token = uuid.uuid4().hex
            v.execute("INSERT INTO wurst_druckauftraege(id, produkt_id, erstellt) VALUES(?, ?, ?)",
                      (token, pid, self._jetzt()))
            # Jede Packung bekommt eine kurze Nummer für den QR-Code. Sie zählt erst nach dem Druck.
            nummer = v.execute("INSERT INTO wurstpakete(auftrag, produkt_id, erstellt) VALUES(?, ?, ?)",
                               (token, pid, self._jetzt())).lastrowid
            j, m, t = self._heute().split("-")
            name = p["name"]
            teile = name.split(" ", 1)
            return {"auftrag": token, "produkt": name, "datum": f"{t}.{m}.{j}", "nummer": nummer,
                    "code": wurst_code(nummer), "zeile1": teile[0], "zeile2": teile[1] if len(teile) > 1 else ""}

    def druck_bestaetigen(self, token):
        """Erst nach erfolgreichem Druck zählt die Packung. Doppelte Meldungen zählen nicht doppelt."""
        with self.d._verbindung() as v:
            a = v.execute("SELECT * FROM wurst_druckauftraege WHERE id = ?", (token,)).fetchone()
            if not a:
                raise Fehler("auftrag_unbekannt")
            if a["status"] == "gedruckt":
                return False
            v.execute("UPDATE wurst_druckauftraege SET status = 'gedruckt' WHERE id = ?", (token,))
            v.execute("UPDATE wurstpakete SET status = 'lager' WHERE auftrag = ? AND status = 'entwurf'", (token,))
            v.execute(
                "INSERT INTO wurstbewegungen(produkt_id, menge, art, grund, erstellt, referenz) "
                "VALUES(?, 1, 'zugang', 'Etikett gedruckt', ?, ?)",
                (a["produkt_id"], self._jetzt(), "druck:" + token),
            )
            return True

    def wurstpaket(self, nummer):
        with self.d._verbindung() as v:
            z = v.execute("SELECT w.*, p.name, p.einheit FROM wurstpakete w JOIN wurstprodukte p ON p.id = w.produkt_id "
                          "WHERE w.id = ? AND w.status != 'entwurf'", (nummer,)).fetchone()
            return dict(z) if z else None

    def wurst_etikett(self, nummer):
        """Daten für einen Nachdruck: gleiche Nummer, Herstellungsdatum der Packung."""
        w = self.wurstpaket(nummer)
        if not w:
            raise Fehler("packung_unbekannt")
        j, m, t = w["erstellt"][:10].split("-")
        teile = w["name"].split(" ", 1)
        return {"auftrag": "", "produkt": w["name"], "datum": f"{t}.{m}.{j}", "nummer": nummer,
                "code": wurst_code(nummer), "zeile1": teile[0], "zeile2": teile[1] if len(teile) > 1 else ""}

    def wurstpaket_entnehmen(self, nummer, grund=""):
        """Gescannte Packung verlässt das Lager ohne Kunde. Bestellte Ware bleibt geschützt."""
        grund = (grund or "").strip() or "Eigenverbrauch"
        with self.d._verbindung() as v:
            z = v.execute("SELECT * FROM wurstpakete WHERE id = ? AND status != 'entwurf'", (nummer,)).fetchone()
            if not z:
                raise Fehler("packung_unbekannt")
            if z["status"] != "lager":
                raise Fehler("packung_schon_raus")
            self._buchen(v, z["produkt_id"], -1, "entnahme", f"{grund} ({wurst_code(nummer)})",
                         eigen_zuerst=_eigen_grund(grund))
            v.execute("UPDATE wurstpakete SET status = 'raus', raus = ?, grund = ? WHERE id = ?",
                      (self._jetzt(), grund, nummer))

    def wurstpaket_zurueck(self, nummer):
        """Macht eine versehentliche Entnahme per Scan rückgängig."""
        with self.d._verbindung() as v:
            z = v.execute("SELECT * FROM wurstpakete WHERE id = ?", (nummer,)).fetchone()
            if not z or z["status"] != "raus":
                raise Fehler("packung_nicht_raus")
            self._buchen(v, z["produkt_id"], 1, "korrektur", f"Scan rückgängig ({wurst_code(nummer)})")
            v.execute("UPDATE wurstpakete SET status = 'lager', raus = NULL, grund = '' WHERE id = ?", (nummer,))

    # ---------------- Fleisch ----------------
    def fleisch_frei(self):
        """Freie Tüten im Lager, gruppiert nach Wildart und Teilstück."""
        with self.d._verbindung() as v:
            zeilen = v.execute(f"""
                SELECT art, teil, COUNT(*) AS anzahl, MIN(datum) AS aelteste,
                       COALESCE(SUM(gewicht_g), 0) AS gramm, COUNT(gewicht_g) AS gewogen
                FROM pakete WHERE status = 'lager' AND id NOT IN ({FLEISCH_VERGEBEN})
                GROUP BY art, teil ORDER BY art, teil""").fetchall()
            return [dict(z) for z in zeilen if not ist_rohware(z["art"], z["teil"])]

    def rohware(self):
        """Rohware im Lager (z. B. Reh-Hack für die Wurst), nach Wildart und Teilstück, mit gewogenem Gewicht."""
        with self.d._verbindung() as v:
            zeilen = v.execute("""
                SELECT art, teil, COUNT(*) AS anzahl, MIN(datum) AS aelteste,
                       COALESCE(SUM(gewicht_g), 0) AS gramm, COUNT(gewicht_g) AS gewogen
                FROM pakete WHERE status = 'lager'
                GROUP BY art, teil ORDER BY art, teil""").fetchall()
            return [dict(z) for z in zeilen if ist_rohware(z["art"], z["teil"])]

    def fleisch_vergeben(self):
        """Tüten im Lager, die einer Bestellung gehören: paket_id -> Bestellnummer."""
        with self.d._verbindung() as v:
            return {z[0]: z[1] for z in v.execute("""
                SELECT bf.paket_id, bf.bestellung_id FROM bestell_fleisch bf
                JOIN bestellungen b ON b.id = bf.bestellung_id
                WHERE b.status != 'storniert' AND bf.ausgeliefert = 0""")}

    def _fleisch_auswahl(self, v, art, teil, menge, ausgeschlossen=()):
        art, teil = (art or "").strip(), (teil or "").strip()
        if not art or not teil:
            raise Fehler("fleisch_unklar", hinweis="Wildart und Teilstück angeben")
        if ist_rohware(art, teil):
            raise Fehler("rohware_nicht_verkaeuflich", ware=f"{art} {teil}",
                         hinweis=f"{art} {teil} ist Rohware für die Wurst. Verkauft wird Hack als Wildart {GEMISCHT}.")
        frei = [p for p in v.execute(f"""
            SELECT * FROM pakete WHERE status = 'lager' AND id NOT IN ({FLEISCH_VERGEBEN})
            ORDER BY datum, id""").fetchall() if not ist_rohware(p["art"], p["teil"])]
        # "Reh" passt auch auf "Reh Bock"; das Teilstück muss genau passen.
        passend = [p for p in frei if p["id"] not in ausgeschlossen
                   and (_flach(p["art"]) == _flach(art) or _flach(p["art"]).startswith(_flach(art) + " "))
                   and _flach(p["teil"]) == _flach(teil)]
        if len(passend) < menge:
            vorhanden = sorted({f"{p['art']} {p['teil']}" for p in frei})
            raise Fehler("bestand_nicht_ausreichend", ware=f"{art} {teil}", frei=len(passend),
                         gewuenscht=menge, im_lager=vorhanden[:40])
        return passend[:menge]

    def fleischpreise(self):
        with self.d._verbindung() as v:
            return [dict(z) for z in v.execute("SELECT * FROM fleischpreise ORDER BY art, teil")]

    def fleischpreis_setzen(self, art, teil, preis_kg):
        art, teil = (art or "").strip(), (teil or "").strip()
        if not art or not teil:
            raise Fehler("fleisch_unklar")
        cent = _cent(preis_kg)
        with self.d._verbindung() as v:
            if cent is None:
                v.execute("DELETE FROM fleischpreise WHERE art = ? AND teil = ?", (art, teil))
            else:
                v.execute(
                    "INSERT INTO fleischpreise(art, teil, preis_kg_cent) VALUES(?, ?, ?) "
                    "ON CONFLICT(art, teil) DO UPDATE SET preis_kg_cent = excluded.preis_kg_cent",
                    (art, teil, cent),
                )

    def tuetenpreis(self, art, teil, gewicht_g):
        with self.d._verbindung() as v:
            return self._tuetenpreis(v, {"art": art, "teil": teil, "gewicht_g": gewicht_g})

    def _tuetenpreis(self, v, paket):
        """Kilopreis mal Gewicht. Ohne Kilopreis oder Gewicht bleibt der Preis offen."""
        if not paket["gewicht_g"]:
            return None
        # Preise gelten je Wildart (Schwarzwild, Reh …), nicht je Bache/Bock. Alte Einträge mit Zusatz nur als Notnagel.
        for art in (paket["art"].split(" ")[0], paket["art"]):
            z = v.execute("SELECT preis_kg_cent FROM fleischpreise WHERE art = ? AND teil = ?",
                          (art, paket["teil"])).fetchone()
            if z:
                return round(z[0] * paket["gewicht_g"] / 1000)
        return None

    # ---------------- Kunden ----------------
    def kunden(self):
        with self.d._verbindung() as v:
            aus = []
            for k in v.execute("SELECT * FROM kunden WHERE aktiv = 1 ORDER BY name COLLATE NOCASE"):
                k = dict(k)
                k["offen_cent"] = sum(
                    b["offen_cent"] for b in self._bestellungen(v, kunde_id=k["id"], filter="alle"))
                aus.append(k)
            return aus

    def kunde(self, kid):
        with self.d._verbindung() as v:
            z = v.execute("SELECT * FROM kunden WHERE id = ?", (kid,)).fetchone()
            return dict(z) if z else None

    def kunden_suchen(self, name):
        """Ähnliche Kunden, beste zuerst. Erkennt auch Vor- oder Nachnamen allein."""
        q = _flach(name).strip()
        if not q:
            return []
        with self.d._verbindung() as v:
            alle = [dict(k) for k in v.execute("SELECT id, name FROM kunden WHERE aktiv = 1")]
        treffer = []
        for k in alle:
            n = _flach(k["name"])
            teile = n.split()
            wert = max([difflib.SequenceMatcher(None, q, n).ratio()]
                       + [difflib.SequenceMatcher(None, q, t).ratio() for t in teile])
            if q == n:
                wert = 2.0
            elif q in teile or all(w in teile for w in q.split()):
                wert = max(wert, 1.0)
            if wert >= 0.6:
                treffer.append({"id": k["id"], "name": k["name"], "aehnlichkeit": round(min(wert, 1.0), 2),
                                "genau": q == n})
        return sorted(treffer, key=lambda t: (not t["genau"], -t["aehnlichkeit"]))[:6]

    def kunde_anlegen(self, name, telefon="", email="", adresse="", notiz=""):
        name = " ".join((name or "").split())
        if not name or len(name) > 80:
            raise Fehler("name_ungueltig")
        with self.d._verbindung() as v:
            z = v.execute("SELECT id FROM kunden WHERE name = ? COLLATE NOCASE AND aktiv = 1", (name,)).fetchone()
            if z:
                return z[0], False
            c = v.execute(
                "INSERT INTO kunden(name, telefon, email, adresse, notiz, erstellt) VALUES(?, ?, ?, ?, ?, ?)",
                (name, telefon or "", email or "", adresse or "", notiz or "", self._jetzt()),
            )
            return c.lastrowid, True

    def kunde_aendern(self, kid, name, telefon, email, adresse, notiz):
        name = " ".join((name or "").split())
        if not name:
            raise Fehler("name_ungueltig")
        with self.d._verbindung() as v:
            v.execute("UPDATE kunden SET name = ?, telefon = ?, email = ?, adresse = ?, notiz = ? WHERE id = ?",
                      (name, telefon or "", email or "", adresse or "", notiz or "", kid))

    def _kunde_klaeren(self, kunde_id=None, kunde=None):
        if kunde_id not in (None, "", 0, "0"):
            k = self.kunde(_ganz(kunde_id, "kunde"))
            if not k or not k["aktiv"]:
                raise Fehler("kunde_unbekannt")
            return k
        treffer = self.kunden_suchen(kunde or "")
        genau = [t for t in treffer if t["genau"]]
        if len(genau) == 1:
            return self.kunde(genau[0]["id"])
        # Bewusst keine automatische Neuanlage: Ein Verhörer würde sonst einen zweiten Kunden erzeugen.
        raise Fehler("kunde_unklar", eingabe=str(kunde or ""), vorschlaege=treffer)

    # ---------------- Bestellungen ----------------
    @staticmethod
    def positionen_lesen(roh):
        """Akzeptiert eine Liste oder einen JSON-Text mit Positionen."""
        if isinstance(roh, str):
            try:
                roh = json.loads(roh) if roh.strip() else []
            except ValueError:
                raise Fehler("positionen_ungueltig", hinweis='JSON-Liste, z. B. [{"produkt": "Salami", "menge": 2}]')
        if isinstance(roh, dict):
            roh = [roh]
        if not isinstance(roh, list) or not roh or not all(isinstance(x, dict) for x in roh):
            raise Fehler("positionen_ungueltig", hinweis='JSON-Liste, z. B. [{"produkt": "Salami", "menge": 2}]')
        return roh

    def bestellung_anlegen(self, positionen, kunde_id=None, kunde=None, notiz="", vorbestellung=False):
        """vorbestellung=True: ohne Lagerprüfung als zurückgestellte Bestellung speichern. Sie reserviert nichts
        und wird nur von Hand umgewandelt (aktivieren); bei neuer Ware gibt es einen Hinweis, wenn sie passt."""
        k = self._kunde_klaeren(kunde_id, kunde)
        positionen = self.positionen_lesen(positionen)
        wurst, fleisch = {}, []
        for pos in positionen:
            menge = _ganz(pos.get("menge", 1))
            if not 0 < menge <= 100:
                raise Fehler("menge_ungueltig")
            if pos.get("produkt_id") or pos.get("produkt"):
                if pos.get("produkt_id"):
                    p = self.produkt(_ganz(pos["produkt_id"], "produkt"))
                    if not p or not p["aktiv"]:
                        raise Fehler("produkt_unbekannt")
                else:
                    p = self.produkt_finden(pos["produkt"])
                wurst[p["id"]] = wurst.get(p["id"], 0) + menge
            elif pos.get("wildart") or pos.get("teil") or pos.get("teilstueck"):
                art, teil = pos.get("wildart"), pos.get("teil") or pos.get("teilstueck")
                if art and teil and ist_rohware(art, teil):
                    raise Fehler("rohware_nicht_verkaeuflich", ware=f"{art} {teil}",
                                 hinweis=f"{art} {teil} ist Rohware für die Wurst. Verkauft wird Hack als Wildart {GEMISCHT}.")
                fleisch.append((art, teil, menge))
            else:
                raise Fehler("positionen_ungueltig", hinweis="Jede Position braucht produkt oder wildart und teil")
        if vorbestellung:
            return self._vorbestellung_anlegen(k, wurst, fleisch, notiz)
        with self.d._verbindung() as v:
            # Alles wird in einer Sperre geprüft und gebucht: entweder die ganze Bestellung oder nichts.
            gewaehlt = []
            for pid, menge in wurst.items():
                p = v.execute("SELECT * FROM wurstprodukte WHERE id = ?", (pid,)).fetchone()
                frei = v.execute(BESTAND_WURST, (pid,)).fetchone()[0] - v.execute(GEBUNDEN_WURST, (pid,)).fetchone()[0]
                if frei < menge:
                    raise Fehler("bestand_nicht_ausreichend", ware=p["name"], frei=max(frei, 0), gewuenscht=menge)
            for art, teil, menge in fleisch:
                # Dieselbe Ware zweimal genannt: keine Tüte doppelt vergeben.
                gewaehlt += self._fleisch_auswahl(v, art, teil, menge, {g["id"] for g in gewaehlt})
            c = v.execute("INSERT INTO bestellungen(kunde_id, datum, notiz, erstellt) VALUES(?, ?, ?, ?)",
                          (k["id"], self._heute(), (notiz or "")[:200], self._jetzt()))
            oid = c.lastrowid
            for pid, menge in wurst.items():
                p = v.execute("SELECT * FROM wurstprodukte WHERE id = ?", (pid,)).fetchone()
                v.execute(
                    "INSERT INTO bestellpositionen(bestellung_id, produkt_id, produktname, einheit, menge, "
                    "einzelpreis_cent) VALUES(?, ?, ?, ?, ?, ?)",
                    (oid, pid, p["name"], p["einheit"], menge, p["preis_cent"]),
                )
            for paket in gewaehlt:
                v.execute("INSERT INTO bestell_fleisch(bestellung_id, paket_id, preis_cent) VALUES(?, ?, ?)",
                          (oid, paket["id"], self._tuetenpreis(v, paket)))
        return self.bestellung(oid)

    def _vorbestellung_anlegen(self, k, wurst, fleisch, notiz):
        with self.d._verbindung() as v:
            c = v.execute("INSERT INTO bestellungen(kunde_id, datum, notiz, erstellt, status) VALUES(?, ?, ?, ?, ?)",
                          (k["id"], self._heute(), (notiz or "")[:200], self._jetzt(), "zurueckgestellt"))
            oid = c.lastrowid
            for pid, menge in wurst.items():
                p = v.execute("SELECT * FROM wurstprodukte WHERE id = ?", (pid,)).fetchone()
                v.execute("INSERT INTO bestellpositionen(bestellung_id, produkt_id, produktname, einheit, menge, "
                          "einzelpreis_cent) VALUES(?, ?, ?, ?, ?, ?)",
                          (oid, pid, p["name"], p["einheit"], menge, p["preis_cent"]))
            self._wuensche_speichern(v, oid, fleisch)
            stand = self._lagerstand(v)
        # Erst neue Ware weckt die Vorbestellung, auch wenn jetzt schon genug da wäre
        self.einstellung_setzen("vorbestellung_lagerstand", stand)
        return self.bestellung(oid)

    def _wuensche_speichern(self, v, oid, fleisch):
        summe = {}
        for art, teil, menge in fleisch:
            art, teil = " ".join((art or "").split()), " ".join((teil or "").split())
            if not art or not teil:
                raise Fehler("fleisch_unklar", hinweis="Wildart und Teilstück angeben")
            schluessel = (_flach(art), _flach(teil))
            alt = summe.get(schluessel)
            summe[schluessel] = (art, teil, (alt[2] if alt else 0) + menge)
        for art, teil, menge in summe.values():
            v.execute("INSERT INTO bestell_wunsch(bestellung_id, art, teil, menge) VALUES(?, ?, ?, ?)",
                      (oid, art, teil, menge))

    def zurueckstellen(self, oid):
        """Offene Bestellung in die Vorbestellungen schieben: Die Ware wird wieder frei für andere.
        Aus den reservierten Tüten wird ein Wunsch (Wildart, Teilstück, Anzahl)."""
        with self.d._verbindung() as v:
            self._offen(v, oid)
            geliefert = v.execute("SELECT COALESCE(SUM(ausgeliefert), 0) FROM bestellpositionen WHERE bestellung_id = ?",
                                  (oid,)).fetchone()[0]
            geliefert += v.execute("SELECT COALESCE(SUM(ausgeliefert), 0) FROM bestell_fleisch WHERE bestellung_id = ?",
                                   (oid,)).fetchone()[0]
            if geliefert:
                raise Fehler("schon_ausgeliefert")
            tueten = v.execute("SELECT p.art, p.teil FROM bestell_fleisch bf JOIN pakete p ON p.id = bf.paket_id "
                               "WHERE bf.bestellung_id = ?", (oid,)).fetchall()
            # Wunsch nach Grundart: "Schwarzwild Frili" -> "Schwarzwild", damit später jede passende Tüte reicht
            self._wuensche_speichern(v, oid, [(z["art"].split(" ")[0], z["teil"], 1) for z in tueten])
            v.execute("DELETE FROM bestell_fleisch WHERE bestellung_id = ?", (oid,))
            v.execute("UPDATE bestellungen SET status = 'zurueckgestellt' WHERE id = ?", (oid,))
            stand = self._lagerstand(v)
        self.einstellung_setzen("vorbestellung_lagerstand", stand)
        return self.bestellung(oid)

    def teil_zurueckstellen(self, oid, wurst=None, fleisch=()):
        """Nur einen Teil einer offenen Bestellung zurückstellen.
        wurst: {position_id: Anzahl}, fleisch: Zeilen-IDs (bestell_fleisch) der Tüten.
        Der Teil wird eine neue Vorbestellung für denselben Kunden; der Rest bleibt in der Bestellung.
        Wird alles gewählt, was noch nicht geliefert ist, und ist nichts geliefert, wird die ganze Bestellung zurückgestellt."""
        wurst = {int(k): _ganz(n) for k, n in (wurst or {}).items() if _ganz(n) > 0}
        fleisch = [int(x) for x in fleisch]
        if not wurst and not fleisch:
            raise Fehler("nichts_gewaehlt")
        with self.d._verbindung() as v:
            b = self._offen(v, oid)
            pos = {z["id"]: z for z in v.execute("SELECT * FROM bestellpositionen WHERE bestellung_id = ?", (oid,))}
            tueten = {z["id"]: z for z in v.execute(
                "SELECT bf.*, p.art, p.teil FROM bestell_fleisch bf JOIN pakete p ON p.id = bf.paket_id "
                "WHERE bf.bestellung_id = ?", (oid,))}
            for pid, n in wurst.items():
                if pid not in pos or n > pos[pid]["menge"] - pos[pid]["ausgeliefert"]:
                    raise Fehler("menge_ungueltig", ware=pos[pid]["produktname"] if pid in pos else "?")
            for fid in fleisch:
                if fid not in tueten or tueten[fid]["ausgeliefert"]:
                    raise Fehler("position_unbekannt")
            alles = (all(wurst.get(i, 0) == z["menge"] - z["ausgeliefert"] for i, z in pos.items())
                     and set(fleisch) == {i for i, z in tueten.items() if not z["ausgeliefert"]})
            geliefert = any(z["ausgeliefert"] for z in pos.values()) or any(z["ausgeliefert"] for z in tueten.values())
        if alles and not geliefert:
            return self.zurueckstellen(oid)
        with self.d._verbindung() as v:
            c = v.execute("INSERT INTO bestellungen(kunde_id, datum, notiz, erstellt, status) VALUES(?, ?, ?, ?, ?)",
                          (b["kunde_id"], self._heute(), f"Rest aus #{oid}", self._jetzt(), "zurueckgestellt"))
            neu = c.lastrowid
            for pid, n in wurst.items():
                z = pos[pid]
                v.execute("INSERT INTO bestellpositionen(bestellung_id, produkt_id, produktname, einheit, menge, "
                          "einzelpreis_cent) VALUES(?, ?, ?, ?, ?, ?)",
                          (neu, z["produkt_id"], z["produktname"], z["einheit"], n, z["einzelpreis_cent"]))
                if z["menge"] - n == 0:
                    v.execute("DELETE FROM bestellpositionen WHERE id = ?", (pid,))
                else:
                    v.execute("UPDATE bestellpositionen SET menge = menge - ? WHERE id = ?", (n, pid))
            self._wuensche_speichern(v, neu, [(tueten[f]["art"].split(" ")[0], tueten[f]["teil"], 1) for f in fleisch])
            for fid in fleisch:
                v.execute("DELETE FROM bestell_fleisch WHERE id = ?", (fid,))
            # Ist danach nur noch Geliefertes übrig, ist die alte Bestellung fertig ausgeliefert
            rest = v.execute("SELECT COUNT(*) FROM bestellpositionen WHERE bestellung_id = ? AND ausgeliefert < menge",
                             (oid,)).fetchone()[0]
            rest += v.execute("SELECT COUNT(*) FROM bestell_fleisch WHERE bestellung_id = ? AND ausgeliefert = 0",
                              (oid,)).fetchone()[0]
            if rest == 0:
                v.execute("UPDATE bestellungen SET status = 'ausgeliefert', ausgeliefert_am = ? WHERE id = ?",
                          (self._jetzt(), oid))
            stand = self._lagerstand(v)
        self.einstellung_setzen("vorbestellung_lagerstand", stand)
        self._ueberzahlung_uebertragen(oid, neu)
        return self.bestellung(neu)

    def _ueberzahlung_uebertragen(self, von, nach):
        """War die alte Bestellung schon bezahlt, wandert das jetzt zu viel Bezahlte zur abgespaltenen Vorbestellung."""
        b = self.bestellung(von)
        zu_viel = b["bezahlt_cent"] - b["summe_cent"]
        if b["preis_offen"] or zu_viel <= 0:
            return
        with self.d._verbindung() as v:
            for z in v.execute("SELECT * FROM zahlungen WHERE bestellung_id = ? ORDER BY id DESC", (von,)).fetchall():
                if zu_viel <= 0:
                    break
                teil = min(zu_viel, z["betrag_cent"])
                if teil == z["betrag_cent"]:
                    v.execute("DELETE FROM zahlungen WHERE id = ?", (z["id"],))
                else:
                    v.execute("UPDATE zahlungen SET betrag_cent = betrag_cent - ? WHERE id = ?", (teil, z["id"]))
                v.execute("INSERT INTO zahlungen(bestellung_id, betrag_cent, datum, methode, notiz) VALUES(?, ?, ?, ?, ?)",
                          (nach, teil, z["datum"], z["methode"], f"übertragen von #{von}"))
                zu_viel -= teil

    def _aktivieren(self, v, oid):
        b = v.execute("SELECT * FROM bestellungen WHERE id = ?", (oid,)).fetchone()
        if not b:
            raise Fehler("bestellung_unbekannt")
        if b["status"] != "zurueckgestellt":
            raise Fehler("keine_vorbestellung", status=b["status"])
        for z in v.execute("SELECT * FROM bestellpositionen WHERE bestellung_id = ?", (oid,)).fetchall():
            frei = (v.execute(BESTAND_WURST, (z["produkt_id"],)).fetchone()[0]
                    - v.execute(GEBUNDEN_WURST, (z["produkt_id"],)).fetchone()[0])
            if frei < z["menge"] - z["ausgeliefert"]:
                raise Fehler("bestand_nicht_ausreichend", ware=z["produktname"], frei=max(frei, 0),
                             gewuenscht=z["menge"])
        gewaehlt = []
        for w in v.execute("SELECT * FROM bestell_wunsch WHERE bestellung_id = ?", (oid,)).fetchall():
            gewaehlt += self._fleisch_auswahl(v, w["art"], w["teil"], w["menge"], {g["id"] for g in gewaehlt})
        for paket in gewaehlt:
            v.execute("INSERT INTO bestell_fleisch(bestellung_id, paket_id, preis_cent) VALUES(?, ?, ?)",
                      (oid, paket["id"], self._tuetenpreis(v, paket)))
        v.execute("DELETE FROM bestell_wunsch WHERE bestellung_id = ?", (oid,))
        v.execute("UPDATE bestellungen SET status = 'offen' WHERE id = ?", (oid,))

    def aktivieren(self, oid):
        """Vorbestellung jetzt aktiv machen. Fehler 'bestand_nicht_ausreichend' sagt, was noch fehlt."""
        with self.d._verbindung() as v:
            self._aktivieren(v, oid)
        return self.bestellung(oid)

    def _lieferbar(self, v, oid):
        """Würde die Vorbestellung jetzt komplett passen? Ändert nichts."""
        for z in v.execute("SELECT * FROM bestellpositionen WHERE bestellung_id = ?", (oid,)).fetchall():
            frei = (v.execute(BESTAND_WURST, (z["produkt_id"],)).fetchone()[0]
                    - v.execute(GEBUNDEN_WURST, (z["produkt_id"],)).fetchone()[0])
            if frei < z["menge"] - z["ausgeliefert"]:
                return False
        gewaehlt = []
        try:
            for w in v.execute("SELECT * FROM bestell_wunsch WHERE bestellung_id = ?", (oid,)).fetchall():
                gewaehlt += self._fleisch_auswahl(v, w["art"], w["teil"], w["menge"], {g["id"] for g in gewaehlt})
        except Fehler:
            return False
        return True

    def lieferbare_vorbestellungen(self):
        """Vorbestellungen, deren Ware jetzt komplett frei ist (jede für sich betrachtet), älteste zuerst.
        Umgewandelt wird nur von Hand."""
        with self.d._verbindung() as v:
            ids = [z[0] for z in v.execute("SELECT id FROM bestellungen WHERE status = 'zurueckgestellt' ORDER BY id")]
            ids = [oid for oid in ids if self._lieferbar(v, oid)]
        return [self.bestellung(oid) for oid in ids]

    def vorbestellungen_zusammen(self):
        """Alle Vorbestellungen zusammengezählt: Ware, Menge, was frei ist, und was es kostet.
        Wurst/Honig zum gespeicherten Einzelpreis. Fleisch wird nach Gewicht abgerechnet, daher nur geschätzt:
        Kilopreis mal Durchschnittsgewicht bisher gewogener Tüten dieser Wildart und dieses Teilstücks."""
        frei_wurst = {p["id"]: max(p["frei"], 0) for p in self.produkte(nur_aktiv=False)}
        with self.d._verbindung() as v:
            ids = [z[0] for z in v.execute("SELECT id FROM bestellungen WHERE status = 'zurueckgestellt'")]
            if not ids:
                return None
            platz = ",".join("?" * len(ids))
            wurst = []
            for z in v.execute(f"""SELECT p.id, p.name, p.kategorie, SUM(bp.menge) AS menge,
                                          SUM(bp.menge * bp.einzelpreis_cent) AS summe_cent
                                   FROM bestellpositionen bp JOIN wurstprodukte p ON p.id = bp.produkt_id
                                   WHERE bp.bestellung_id IN ({platz})
                                   GROUP BY p.id ORDER BY p.kategorie, p.name""", ids):
                wurst.append({"ware": z["name"], "menge": z["menge"], "frei": frei_wurst.get(z["id"], 0),
                              "summe_cent": z["summe_cent"], "geschaetzt": False})
            gruppen = {}
            for w in v.execute(f"SELECT art, teil, menge FROM bestell_wunsch WHERE bestellung_id IN ({platz})", ids):
                art = w["art"].split(" ")[0]
                schluessel = (_flach(art), _flach(w["teil"]))
                g = gruppen.setdefault(schluessel, {"art": art, "teil": w["teil"], "menge": 0})
                g["menge"] += w["menge"]
            tueten = []
            for z in v.execute(f"""SELECT art, teil FROM pakete WHERE status = 'lager'
                                   AND id NOT IN ({FLEISCH_VERGEBEN})"""):
                tueten.append((_flach(z["art"].split(" ")[0]), _flach(z["teil"])))
            fleisch = []
            for (a, t), g in sorted(gruppen.items()):
                schnitt = v.execute("""SELECT AVG(gewicht_g), COUNT(*) FROM pakete
                                       WHERE gewicht_g > 0 AND (LOWER(art) = ? OR LOWER(art) LIKE ?) AND LOWER(teil) = ?""",
                                    (g["art"].lower(), g["art"].lower() + " %", g["teil"].lower())).fetchone()
                kilo = v.execute("SELECT preis_kg_cent FROM fleischpreise WHERE art = ? AND teil = ?",
                                 (g["art"], g["teil"])).fetchone()
                summe = None
                if kilo and schnitt[0]:
                    summe = round(g["menge"] * schnitt[0] * kilo[0] / 1000)
                fleisch.append({"ware": f"{g['art']} {g['teil']}", "menge": g["menge"],
                                "frei": sum(1 for x in tueten if x == (a, t)),
                                "summe_cent": summe, "geschaetzt": True,
                                "kilopreis_cent": kilo[0] if kilo else None,
                                "schnitt_g": round(schnitt[0]) if schnitt[0] else None})
            angezahlt = v.execute(f"SELECT COALESCE(SUM(betrag_cent), 0) FROM zahlungen WHERE bestellung_id IN ({platz})",
                                  ids).fetchone()[0]
        wurst_cent = sum(z["summe_cent"] for z in wurst)
        fleisch_cent = sum(z["summe_cent"] for z in fleisch if z["summe_cent"] is not None)
        return {"anzahl": len(ids), "wurst": wurst, "fleisch": fleisch,
                "wurst_cent": wurst_cent, "fleisch_cent": fleisch_cent,
                "fleisch_ohne_schaetzung": [z["ware"] for z in fleisch if z["summe_cent"] is None],
                "gesamt_cent": wurst_cent + fleisch_cent, "angezahlt_cent": angezahlt}

    def _lagerstand(self, v):
        """Fingerabdruck für neue Ware: ändert sich nur bei Wurstzugang (auch Plus-Korrektur) und neu eingebuchten Tüten.
        Vorbestellungen warten auf neue Ware – Stornos, Lieferungen oder schon vorhandener Bestand wecken sie nicht."""
        z = v.execute("""SELECT (SELECT COALESCE(MAX(id), 0) FROM wurstbewegungen WHERE menge > 0),
                                (SELECT COALESCE(MAX(id), 0) FROM pakete WHERE status IN ('lager', 'raus'))""").fetchone()
        return "|".join(str(x) for x in z)

    def vorbestellungen_bei_zugang(self):
        """Nach neuer Ware: welche Vorbestellungen sind jetzt neu lieferbar (für die Nachricht aufs Handy)?
        Jede wird nur einmal gemeldet, solange sie lieferbar bleibt."""
        with self.d._verbindung() as v:
            if not v.execute("SELECT 1 FROM bestellungen WHERE status = 'zurueckgestellt' LIMIT 1").fetchone():
                return []
            stand = self._lagerstand(v)
        if stand == self.einstellung("vorbestellung_lagerstand"):
            return []
        lieferbar = self.lieferbare_vorbestellungen()
        gemeldet = {int(x) for x in (self.einstellung("vorbestellung_gemeldet") or "").split(",") if x.strip().isdigit()}
        neu = [b for b in lieferbar if b["id"] not in gemeldet]
        self.einstellung_setzen("vorbestellung_gemeldet", ",".join(str(b["id"]) for b in lieferbar))
        self.einstellung_setzen("vorbestellung_lagerstand", stand)
        return neu

    def _bestellungen(self, v, kunde_id=None, filter="offen"):
        sql = "SELECT b.*, k.name AS kunde FROM bestellungen b JOIN kunden k ON k.id = b.kunde_id"
        bed, werte = [], []
        if kunde_id:
            bed.append("b.kunde_id = ?")
            werte.append(kunde_id)
        if filter in ("offen", "unbezahlt", "nicht_ausgeliefert", "abgeschlossen"):
            bed.append("b.status NOT IN ('storniert', 'zurueckgestellt')")
        if filter == "vorbestellt":
            bed.append("b.status = 'zurueckgestellt'")
        sql += (" WHERE " + " AND ".join(bed) if bed else "") + " ORDER BY b.id DESC"
        aus = []
        for b in v.execute(sql, werte):
            b = self._zusammenfassen(v, dict(b))
            if filter == "offen" and b["bezahlt"] and b["status"] == "ausgeliefert":
                continue
            if filter == "unbezahlt" and (b["bezahlt"] or b["status"] == "storniert"):
                continue
            if filter == "nicht_ausgeliefert" and b["status"] != "offen":
                continue
            if filter == "abgeschlossen" and not (b["bezahlt"] and b["status"] == "ausgeliefert"):
                continue
            aus.append(b)
        return aus

    def _zusammenfassen(self, v, b):
        oid = b["id"]
        b["wurst"] = [dict(z) for z in v.execute("SELECT * FROM bestellpositionen WHERE bestellung_id = ?", (oid,))]
        b["fleisch"] = [dict(z) for z in v.execute("""
            SELECT bf.*, p.art, p.teil, p.datum AS eingepackt, p.gewicht_g FROM bestell_fleisch bf
            JOIN pakete p ON p.id = bf.paket_id WHERE bf.bestellung_id = ? ORDER BY p.datum, p.id""", (oid,))]
        for f in b["fleisch"]:
            f["code"] = code(f["paket_id"])
        b["wunsch"] = [dict(z) for z in v.execute("SELECT * FROM bestell_wunsch WHERE bestellung_id = ? ORDER BY id",
                                                  (oid,))]
        summe = sum(z["menge"] * z["einzelpreis_cent"] for z in b["wurst"])
        summe += sum(f["preis_cent"] or 0 for f in b["fleisch"])
        b["positionen_cent"] = summe
        b["rabatt_cent"] = b.get("rabatt_cent") or 0
        summe = max(summe - b["rabatt_cent"], 0)
        # Gewünschte Tüten einer Vorbestellung haben noch kein Gewicht, also noch keinen Preis
        b["preis_offen"] = any(f["preis_cent"] is None for f in b["fleisch"]) or bool(b["wunsch"])
        b["summe_cent"] = summe
        b["bezahlt_cent"] = v.execute("SELECT COALESCE(SUM(betrag_cent), 0) FROM zahlungen WHERE bestellung_id = ?",
                                      (oid,)).fetchone()[0]
        b["offen_cent"] = 0 if b["status"] in ("storniert", "zurueckgestellt") else max(summe - b["bezahlt_cent"], 0)
        # 0-€-Bestellungen gelten erst als bezahlt, wenn jemand "bezahlt" getippt hat (vergessener Preis fällt sonst nicht auf)
        b["bezahlt"] = (b["status"] != "storniert" and b["bezahlt_cent"] >= summe and not b["preis_offen"]
                        and (summe > 0 or bool(b.get("quittiert"))))
        name = v.execute("SELECT wert FROM einstellungen WHERE schluessel = 'paypal'").fetchone()
        b["paypal_link"] = (f"https://paypal.me/{name[0]}/{b['offen_cent'] // 100}.{b['offen_cent'] % 100:02d}EUR"
                            if name and name[0] and b["offen_cent"] > 0 and not b["preis_offen"] else "")
        b["zahlungen"] = [dict(z) for z in v.execute(
            "SELECT * FROM zahlungen WHERE bestellung_id = ? ORDER BY id", (oid,))]
        return b

    def bestellungen(self, filter="offen", kunde_id=None):
        with self.d._verbindung() as v:
            return self._bestellungen(v, kunde_id=kunde_id, filter=filter)

    def bestellung(self, oid):
        with self.d._verbindung() as v:
            b = v.execute("SELECT b.*, k.name AS kunde FROM bestellungen b JOIN kunden k ON k.id = b.kunde_id "
                          "WHERE b.id = ?", (oid,)).fetchone()
            if not b:
                raise Fehler("bestellung_unbekannt")
            return self._zusammenfassen(v, dict(b))

    def zahlung(self, oid, betrag=None, methode="", notiz=""):
        """Ohne Betrag wird der ganze offene Rest gebucht."""
        b = self.bestellung(oid)
        if b["status"] == "storniert":
            raise Fehler("bestellung_storniert")
        cent = _cent(betrag)
        offen = b["summe_cent"] - b["bezahlt_cent"]
        if cent is None:
            if b["preis_offen"]:
                raise Fehler("preis_offen", hinweis="Für Fleisch ohne Kilopreis den Betrag nennen")
            cent = offen
        if cent <= 0 and b["summe_cent"] == 0 and not b["preis_offen"]:
            return self._quittieren(oid)
        if cent <= 0:
            raise Fehler("nichts_offen")
        if cent > offen and not b["preis_offen"]:
            raise Fehler("betrag_zu_hoch", offen=offen)
        with self.d._verbindung() as v:
            v.execute("INSERT INTO zahlungen(bestellung_id, betrag_cent, datum, methode, notiz) VALUES(?, ?, ?, ?, ?)",
                      (oid, cent, self._jetzt(), (methode or "")[:40], (notiz or "")[:200]))
        return self.bestellung(oid)

    def _quittieren(self, oid):
        """Bestellung ohne Betrag (z. B. geschenkt) bewusst als erledigt abhaken."""
        with self.d._verbindung() as v:
            v.execute("UPDATE bestellungen SET quittiert = 1 WHERE id = ?", (oid,))
        return self.bestellung(oid)

    def bezahlt_mit(self, oid, betrag, methode=""):
        """Der Kunde hat diesen Betrag gegeben und damit ist die Bestellung erledigt:
        Was zum offenen Rest fehlt, wird als Rabatt erlassen. Kein Rabatt von Hand nötig."""
        b = self.bestellung(oid)
        if b["status"] == "storniert":
            raise Fehler("bestellung_storniert")
        cent = _cent(betrag)
        if cent is None or cent < 0:
            raise Fehler("betrag_ungueltig")
        if b["preis_offen"]:
            # Ohne vollständigen Preis gibt es keinen Rest, der erlassen werden könnte
            return self.zahlung(oid, betrag, methode) if cent else b
        offen = b["summe_cent"] - b["bezahlt_cent"]
        if b["summe_cent"] == 0 and cent == 0:
            return self._quittieren(oid)
        if offen <= 0:
            raise Fehler("nichts_offen")
        if cent > offen:
            raise Fehler("betrag_zu_hoch", offen=offen)
        with self.d._verbindung() as v:
            if offen - cent:
                v.execute("UPDATE bestellungen SET rabatt_cent = rabatt_cent + ? WHERE id = ?", (offen - cent, oid))
            if cent:
                v.execute("INSERT INTO zahlungen(bestellung_id, betrag_cent, datum, methode, notiz) VALUES(?, ?, ?, ?, ?)",
                          (oid, cent, self._jetzt(), (methode or "")[:40], ""))
        return self.bestellung(oid)

    def rabatt_setzen(self, oid, betrag):
        """Rabatt in Euro für die ganze Bestellung. 0 oder leer entfernt ihn."""
        b = self.bestellung(oid)
        if b["status"] == "storniert":
            raise Fehler("bestellung_storniert")
        cent = _cent(betrag) or 0
        if cent > b["positionen_cent"]:
            raise Fehler("rabatt_zu_hoch", positionen=euro(b["positionen_cent"]))
        with self.d._verbindung() as v:
            v.execute("UPDATE bestellungen SET rabatt_cent = ? WHERE id = ?", (cent, oid))
        return self.bestellung(oid)

    def bestellung_abgeschlossen(self, kunde_id, wurst, notiz="", rabatt_cent=0):
        """Trägt einen früheren, schon gelieferten Verkauf nach. Der Bestand bleibt dabei unverändert,
        weil die Ware die Kammer längst verlassen hat."""
        with self.d._verbindung() as v:
            c = v.execute("INSERT INTO bestellungen(kunde_id, datum, status, notiz, erstellt, rabatt_cent, ausgeliefert_am) "
                          "VALUES(?, ?, 'ausgeliefert', ?, ?, ?, ?)",
                          (kunde_id, self._heute(), notiz, self._jetzt(), rabatt_cent, self._jetzt()))
            oid = c.lastrowid
            for name, menge in wurst.items():
                p = v.execute("SELECT * FROM wurstprodukte WHERE name = ?", (name,)).fetchone()
                if not p:
                    raise Fehler("produkt_unbekannt", eingabe=name)
                v.execute(
                    "INSERT INTO bestellpositionen(bestellung_id, produkt_id, produktname, einheit, menge, "
                    "einzelpreis_cent, ausgeliefert) VALUES(?, ?, ?, ?, ?, ?, ?)",
                    (oid, p["id"], p["name"], p["einheit"], menge, p["preis_cent"], menge))
        return self.bestellung(oid)

    def bestellungen_mit_notiz_entfernen(self, notiz):
        """Entfernt eine frühere Übernahme komplett, solange davon nichts ausgeliefert wurde."""
        with self.d._verbindung() as v:
            ids = [z[0] for z in v.execute("SELECT id FROM bestellungen WHERE notiz = ?", (notiz,))]
            for oid in ids:
                geliefert = v.execute("SELECT COUNT(*) FROM auslieferungen WHERE bestellung_id = ?", (oid,)).fetchone()[0]
                geliefert += v.execute("SELECT COUNT(*) FROM bestell_fleisch WHERE bestellung_id = ? AND ausgeliefert = 1",
                                       (oid,)).fetchone()[0]
                if geliefert:
                    raise Fehler("schon_ausgeliefert", bestellung_id=oid)
            for oid in ids:
                for tabelle in ("zahlungen", "auslieferungen", "bestellpositionen", "bestell_fleisch", "bestell_wunsch"):
                    v.execute(f"DELETE FROM {tabelle} WHERE bestellung_id = ?", (oid,))
                v.execute("DELETE FROM bestellungen WHERE id = ?", (oid,))
            return len(ids)

    # ---------------- Vormerkungen ----------------
    # Notizen wie "wenn du mal Schwein hast, ein ganzes": keine Bestellung, keine Reservierung, kein Betrag.
    # Ein Kunde ist freiwillig.
    def vormerkung_anlegen(self, text, kunde_id=None, kunde=None):
        text = (text or "").strip()
        if not text:
            raise Fehler("text_fehlt")
        if len(text) > 500:
            raise Fehler("text_zu_lang")
        k = self._kunde_klaeren(kunde_id, kunde) if (kunde_id not in (None, "", 0, "0") or (kunde or "").strip()) else None
        with self.d._verbindung() as v:
            vid = v.execute("INSERT INTO vormerkungen(kunde_id, text, erstellt) VALUES(?, ?, ?)",
                            (k["id"] if k else None, text, self._jetzt())).lastrowid
        return self.vormerkung(vid)

    def vormerkung(self, vid):
        with self.d._verbindung() as v:
            z = v.execute("SELECT m.*, k.name AS kunde FROM vormerkungen m LEFT JOIN kunden k ON k.id = m.kunde_id "
                          "WHERE m.id = ?", (vid,)).fetchone()
        if not z:
            raise Fehler("vormerkung_unbekannt")
        return dict(z)

    def vormerkungen(self, offen=True, kunde_id=None, anzahl=50):
        sql = ("SELECT m.*, k.name AS kunde FROM vormerkungen m LEFT JOIN kunden k ON k.id = m.kunde_id WHERE "
               + ("m.erledigt IS NULL" if offen else "m.erledigt IS NOT NULL"))
        werte = []
        if kunde_id:
            sql += " AND m.kunde_id = ?"
            werte.append(int(kunde_id))
        sql += " ORDER BY m.erstellt" if offen else " ORDER BY m.erledigt DESC"
        with self.d._verbindung() as v:
            return [dict(z) for z in v.execute(sql + f" LIMIT {int(anzahl)}", werte)]

    def vormerkung_erledigen(self, vid, bestellung_id=None):
        self.vormerkung(vid)
        with self.d._verbindung() as v:
            v.execute("UPDATE vormerkungen SET erledigt = ?, bestellung_id = ? WHERE id = ? AND erledigt IS NULL",
                      (self._jetzt(), bestellung_id, vid))
        return self.vormerkung(vid)

    def vormerkung_loeschen(self, vid):
        with self.d._verbindung() as v:
            v.execute("DELETE FROM vormerkungen WHERE id = ?", (vid,))

    # ---------------- Chargen ----------------
    # Eine Charge beginnt zu einem Zeitpunkt: Alles, was danach eingebucht wird, gehört zu ihr, bis die nächste
    # beginnt. Verkauft und entnommen wird rechnerisch immer aus der ältesten Charge mit Restbestand.
    def _startcharge(self, v, pid, name):
        if not v.execute("SELECT 1 FROM chargen WHERE produkt_id = ?", (pid,)).fetchone():
            v.execute("INSERT INTO chargen(produkt_id, name, beginn) VALUES(?, ?, '0000-00-00')", (pid, f"{name} Start"))

    def charge_neu(self, pid, name="", kosten=None):
        p = self.produkt(pid)
        if not p:
            raise Fehler("produkt_unbekannt")
        jetzt = self.d.uhr()
        name = (name or "").strip() or f"{p['name']} {jetzt:%m/%Y}"
        with self.d._verbindung() as v:
            self._startcharge(v, pid, p["name"])
            basis, n = name, 2
            while v.execute("SELECT 1 FROM chargen WHERE produkt_id = ? AND name = ?", (pid, name)).fetchone():
                name, n = f"{basis} ({n})", n + 1
            cid = v.execute("INSERT INTO chargen(produkt_id, name, beginn, kosten_cent) VALUES(?, ?, ?, ?)",
                            (pid, name[:80], jetzt.isoformat(), _cent(kosten))).lastrowid
        return cid

    def charge_aendern(self, cid, name, kosten):
        name = (name or "").strip()
        if not name:
            raise Fehler("name_fehlt")
        with self.d._verbindung() as v:
            if not v.execute("UPDATE chargen SET name = ?, kosten_cent = ? WHERE id = ?",
                             (name[:80], _cent(kosten), cid)).rowcount:
                raise Fehler("charge_unbekannt")

    def chargen(self, pid=None):
        """Chargen mit rechnerischer Zuordnung: eingebucht, verkauft, entnommen, Rest, Umsatz nach Rabatt,
        Rabattanteil, Kosten und Gewinn."""
        with self.d._verbindung() as v:
            produkte = [dict(p) for p in v.execute(
                "SELECT id, name, preis_cent, kategorie FROM wurstprodukte" + (" WHERE id = ?" if pid else "")
                + " ORDER BY kategorie = 'honig', name", (pid,) if pid else ())]
            for p in produkte:
                self._startcharge(v, p["id"], p["name"])
            alle_chargen = [dict(c) for c in v.execute("SELECT * FROM chargen ORDER BY produkt_id, beginn, id")]
            bewegungen = [dict(b) for b in v.execute("SELECT * FROM wurstbewegungen ORDER BY erstellt, id")]
        bestellungen = {}

        def stueckpreis(oid, produkt_id):
            if oid not in bestellungen:
                try:
                    bestellungen[oid] = self.bestellung(oid)
                except Fehler:
                    bestellungen[oid] = None
            b = bestellungen[oid]
            if not b:
                return 0, 0
            z = next((z for z in b["wurst"] if z["produkt_id"] == produkt_id), None)
            if not z:
                return 0, 0
            anteil = z["einzelpreis_cent"] * b["rabatt_cent"] / b["positionen_cent"] if b["positionen_cent"] else 0
            return z["einzelpreis_cent"], anteil

        ergebnis = []
        for p in produkte:
            ch = [c for c in alle_chargen if c["produkt_id"] == p["id"]]
            for c in ch:
                c.update(eingebucht=0, verkauft=0, entnommen=0, rest=0, umsatz=0.0, rabatt=0.0)
            verbrauch = {}
            for b in (b for b in bewegungen if b["produkt_id"] == p["id"]):
                oid = int(b["grund"][len("Bestellung #"):]) if b["grund"].startswith("Bestellung #") else None
                if b["menge"] > 0 and b["art"] == "ruecknahme" and oid in verbrauch:
                    rest = b["menge"]
                    while rest and verbrauch[oid]:
                        c, q, preis, anteil = verbrauch[oid].pop()
                        n = min(q, rest)
                        c["rest"] += n; c["verkauft"] -= n
                        c["umsatz"] -= n * (preis - anteil); c["rabatt"] -= n * anteil
                        if q > n:
                            verbrauch[oid].append((c, q - n, preis, anteil))
                        rest -= n
                    continue
                if b["menge"] > 0:
                    c = [c for c in ch if c["beginn"] <= b["erstellt"]][-1]
                    c["eingebucht"] += b["menge"]; c["rest"] += b["menge"]
                    continue
                offen = -b["menge"]
                preis, anteil = stueckpreis(oid, p["id"]) if b["art"] == "auslieferung" and oid else (0, 0)
                while offen:
                    c = next((c for c in ch if c["rest"] > 0), ch[-1])
                    n = min(offen, c["rest"]) if c["rest"] > 0 else offen
                    c["rest"] -= n
                    if b["art"] == "auslieferung":
                        c["verkauft"] += n; c["umsatz"] += n * (preis - anteil); c["rabatt"] += n * anteil
                        verbrauch.setdefault(oid, []).append((c, n, preis, anteil))
                    else:
                        c["entnommen"] += n
                    offen -= n
            for c in ch:
                umsatz, rabatt = round(c.pop("umsatz")), round(c.pop("rabatt"))
                ergebnis.append({**c, "produkt": p["name"], "kategorie": p["kategorie"], "umsatz_cent": umsatz,
                                 "rabatt_cent": rabatt, "lagerwert_cent": max(c["rest"], 0) * p["preis_cent"],
                                 "gewinn_cent": None if c["kosten_cent"] is None else umsatz - c["kosten_cent"]})
        return ergebnis

    # ---------------- Eigene Teilstücke ----------------
    def teilstuecke(self):
        with self.d._verbindung() as v:
            return [dict(z) for z in v.execute("SELECT * FROM teilstuecke ORDER BY name")]

    def teilstueck_zaehlbar(self, tid, an):
        with self.d._verbindung() as v:
            v.execute("UPDATE teilstuecke SET zaehlbar = ? WHERE id = ?", (1 if an else 0, tid))

    def teilstueck_anlegen(self, name, varianten="", zaehlbar=False):
        import teile
        name = teile.name_pruefen(name)
        if not name:
            raise Fehler("teil_ungueltig")
        if name.lower() in [t.lower() for t in teile.STANDARD]:
            raise Fehler("teil_gibt_es")
        varianten = ", ".join(teile.woerter(name, varianten)[1:])
        with self.d._verbindung() as v:
            if v.execute("SELECT 1 FROM teilstuecke WHERE name = ?", (name,)).fetchone():
                raise Fehler("teil_gibt_es")
            v.execute("INSERT INTO teilstuecke(name, varianten, erstellt, zaehlbar) VALUES(?, ?, ?, ?)",
                      (name, varianten, self._jetzt(), 1 if zaehlbar else 0))
        return name

    def teilstueck_aendern(self, tid, varianten, zaehlbar):
        import teile
        with self.d._verbindung() as v:
            z = v.execute("SELECT name FROM teilstuecke WHERE id = ?", (tid,)).fetchone()
            if not z:
                raise Fehler("teil_ungueltig")
            v.execute("UPDATE teilstuecke SET varianten = ?, zaehlbar = ? WHERE id = ?",
                      (", ".join(teile.woerter(z["name"], varianten)[1:]), 1 if zaehlbar else 0, tid))

    def fest_varianten(self):
        import json
        try:
            return json.loads(self.einstellung("fest_varianten") or "{}")
        except ValueError:
            return {}

    def fest_varianten_setzen(self, name, varianten):
        import json
        import teile
        if name not in teile.STANDARD:
            raise Fehler("teil_ungueltig")
        alle = self.fest_varianten()
        extra = ", ".join(teile.woerter(name, varianten)[1:])
        if extra:
            alle[name] = extra
        else:
            alle.pop(name, None)
        self.einstellung_setzen("fest_varianten", json.dumps(alle, ensure_ascii=False))

    def fest_zaehlbar(self):
        import json
        try:
            return set(json.loads(self.einstellung("fest_zaehlbar") or "[]"))
        except ValueError:
            return set()

    def fest_zaehlbar_setzen(self, name, an):
        import json
        import teile
        if name not in teile.STANDARD:
            raise Fehler("teil_ungueltig")
        alle = self.fest_zaehlbar()
        (alle.add if an else alle.discard)(name)
        self.einstellung_setzen("fest_zaehlbar", json.dumps(sorted(alle), ensure_ascii=False))

    def ist_zaehlbar(self, teil):
        """Druckt „4 mal <teil>“ ein Etikett „4x <teil>“? Feste und eigene Teilstücke."""
        flach = (teil or "").strip().casefold()
        if any(n.casefold() == flach for n in self.fest_zaehlbar()):
            return True
        return any(x["name"].casefold() == flach and x["zaehlbar"] for x in self.teilstuecke())

    def teilstueck_loeschen(self, tid):
        with self.d._verbindung() as v:
            v.execute("DELETE FROM teilstuecke WHERE id = ?", (tid,))

    def teile_paket(self):
        import teile
        return teile.paket([(t["name"], t["varianten"], t["zaehlbar"]) for t in self.teilstuecke()], self.fest_varianten(),
                           self.fest_zaehlbar())

    # ---------------- Einstellungen und Zahlungserinnerung ----------------
    STANDARD = {"paypal": "", "erinnerung_tage": "3", "erinnerung_uhrzeit": "18:00", "erinnerung_ziel": "", "erinnerung_zuletzt": ""}

    def einstellung(self, schluessel):
        with self.d._verbindung() as v:
            z = v.execute("SELECT wert FROM einstellungen WHERE schluessel = ?", (schluessel,)).fetchone()
        return z[0] if z else self.STANDARD.get(schluessel, "")

    def einstellung_setzen(self, schluessel, wert):
        with self.d._verbindung() as v:
            v.execute("INSERT INTO einstellungen(schluessel, wert) VALUES(?, ?) "
                      "ON CONFLICT(schluessel) DO UPDATE SET wert = excluded.wert", (schluessel, str(wert)))

    def ueberfaellig(self, tage=None):
        """Geliefert, aber seit mindestens `tage` Tagen nicht (ganz) bezahlt."""
        tage = int(self.einstellung("erinnerung_tage") if tage is None else tage)
        grenze = (self.d.uhr() - timedelta(days=tage)).isoformat()
        with self.d._verbindung() as v:
            ids = [z[0] for z in v.execute(
                "SELECT id FROM bestellungen WHERE status = 'ausgeliefert' AND ausgeliefert_am <= ? "
                "ORDER BY ausgeliefert_am", (grenze,))]
        heute = self.d.uhr().date()
        liste = []
        for oid in ids:
            b = self.bestellung(oid)
            if b["offen_cent"] > 0:
                b["tage"] = (heute - datetime.fromisoformat(b["ausgeliefert_am"]).date()).days
                liste.append(b)
        return liste

    # ---------------- Packliste ----------------
    def packliste_ids(self):
        """Gespeicherte Packliste. Gelieferte oder stornierte Bestellungen fallen von selbst heraus."""
        with self.d._verbindung() as v:
            v.execute("DELETE FROM packliste WHERE bestellung_id NOT IN "
                      "(SELECT id FROM bestellungen WHERE status = 'offen')")
            return [z[0] for z in v.execute(
                "SELECT p.bestellung_id FROM packliste p JOIN bestellungen b ON b.id = p.bestellung_id ORDER BY b.id")]

    def packliste_setzen(self, ids):
        with self.d._verbindung() as v:
            v.execute("DELETE FROM packliste")
            v.executemany("INSERT OR IGNORE INTO packliste(bestellung_id) SELECT id FROM bestellungen "
                          "WHERE id = ? AND status = 'offen'", [(int(i),) for i in ids])
        return self.packliste_ids()

    # ---------------- Korrekturen ----------------
    def _offen(self, v, oid):
        b = v.execute("SELECT * FROM bestellungen WHERE id = ?", (oid,)).fetchone()
        if not b:
            raise Fehler("bestellung_unbekannt")
        if b["status"] != "offen":
            raise Fehler("bestellung_nicht_offen", status=b["status"])
        return b

    def bestellung_aendern(self, oid, mengen=None, neu=None, fleisch_weg=(), fleisch_neu=None, datum=None,
                           wunsch_mengen=None):
        """Ändert eine offene Bestellung oder eine Vorbestellung in einem Schritt.
        mengen: {position_id: neue Menge} (0 entfernt), neu: {produkt_id: Menge},
        fleisch_weg: Zeilen-IDs der Tüten, fleisch_neu: [(Wildart, Teilstück, Anzahl)].
        Vorbestellung: nichts wird reserviert, also keine Lagerprüfung; fleisch_neu wird zum Wunsch (Anzahl kommt dazu),
        wunsch_mengen: {wunsch_id: neue Anzahl} (0 entfernt)."""
        with self.d._verbindung() as v:
            b = v.execute("SELECT * FROM bestellungen WHERE id = ?", (oid,)).fetchone()
            vor = bool(b) and b["status"] == "zurueckgestellt"
            if not vor:
                self._offen(v, oid)
            for pos_id, menge in (mengen or {}).items():
                menge = _ganz(menge)
                z = v.execute("SELECT * FROM bestellpositionen WHERE id = ? AND bestellung_id = ?",
                              (pos_id, oid)).fetchone()
                if not z:
                    raise Fehler("position_unbekannt")
                if menge == z["menge"]:
                    continue
                if menge < z["ausgeliefert"] or menge < 0 or menge > 1000:
                    raise Fehler("menge_ungueltig", ware=z["produktname"])
                if menge > z["menge"] and not vor:
                    frei = (v.execute(BESTAND_WURST, (z["produkt_id"],)).fetchone()[0]
                            - v.execute(GEBUNDEN_WURST, (z["produkt_id"],)).fetchone()[0])
                    if frei < menge - z["menge"]:
                        raise Fehler("bestand_nicht_ausreichend", ware=z["produktname"], frei=max(frei, 0))
                if menge == 0:
                    v.execute("DELETE FROM bestellpositionen WHERE id = ?", (pos_id,))
                else:
                    v.execute("UPDATE bestellpositionen SET menge = ? WHERE id = ?", (menge, pos_id))
            for pid, menge in (neu or {}).items():
                menge = _ganz(menge)
                if menge <= 0:
                    continue
                p = v.execute("SELECT * FROM wurstprodukte WHERE id = ? AND aktiv = 1", (pid,)).fetchone()
                if not p:
                    raise Fehler("produkt_unbekannt")
                if menge > 100:
                    raise Fehler("menge_ungueltig", ware=p["name"])
                frei = v.execute(BESTAND_WURST, (pid,)).fetchone()[0] - v.execute(GEBUNDEN_WURST, (pid,)).fetchone()[0]
                if frei < menge and not vor:
                    raise Fehler("bestand_nicht_ausreichend", ware=p["name"], frei=max(frei, 0))
                z = v.execute("SELECT id FROM bestellpositionen WHERE bestellung_id = ? AND produkt_id = ?",
                              (oid, pid)).fetchone()
                if z:
                    v.execute("UPDATE bestellpositionen SET menge = menge + ? WHERE id = ?", (menge, z[0]))
                else:
                    v.execute("INSERT INTO bestellpositionen(bestellung_id, produkt_id, produktname, einheit, menge, "
                              "einzelpreis_cent) VALUES(?, ?, ?, ?, ?, ?)",
                              (oid, pid, p["name"], p["einheit"], menge, p["preis_cent"]))
            for zid in fleisch_weg:
                v.execute("DELETE FROM bestell_fleisch WHERE id = ? AND bestellung_id = ? AND ausgeliefert = 0",
                          (zid, oid))
            if vor:
                for wid, menge in (wunsch_mengen or {}).items():
                    menge = _ganz(menge)
                    z = v.execute("SELECT * FROM bestell_wunsch WHERE id = ? AND bestellung_id = ?", (wid, oid)).fetchone()
                    if not z:
                        raise Fehler("position_unbekannt")
                    if not 0 <= menge <= 100:
                        raise Fehler("menge_ungueltig", ware=f"{z['art']} {z['teil']}")
                    if menge == 0:
                        v.execute("DELETE FROM bestell_wunsch WHERE id = ?", (wid,))
                    else:
                        v.execute("UPDATE bestell_wunsch SET menge = ? WHERE id = ?", (menge, wid))
                for art, teil, menge in (fleisch_neu or []):
                    self._wunsch_dazu(v, oid, art, teil, _ganz(menge))
            else:
                gewaehlt = []
                for art, teil, menge in (fleisch_neu or []):
                    gewaehlt += self._fleisch_auswahl(v, art, teil, _ganz(menge), {g["id"] for g in gewaehlt})
                for paket in gewaehlt:
                    v.execute("INSERT INTO bestell_fleisch(bestellung_id, paket_id, preis_cent) VALUES(?, ?, ?)",
                              (oid, paket["id"], self._tuetenpreis(v, paket)))
            if datum:
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", datum):
                    raise Fehler("datum_ungueltig")
                v.execute("UPDATE bestellungen SET datum = ? WHERE id = ?", (datum, oid))
            rest = v.execute("SELECT COUNT(*) FROM bestellpositionen WHERE bestellung_id = ?", (oid,)).fetchone()[0]
            rest += v.execute("SELECT COUNT(*) FROM bestell_fleisch WHERE bestellung_id = ?", (oid,)).fetchone()[0]
            rest += v.execute("SELECT COUNT(*) FROM bestell_wunsch WHERE bestellung_id = ?", (oid,)).fetchone()[0]
            if rest == 0:
                raise Fehler("bestellung_leer")
        return self.bestellung(oid)

    def _wunsch_dazu(self, v, oid, art, teil, menge, gesamt=False):
        """Fleischwunsch einer Vorbestellung ergänzen. Gleiche Ware wird zusammengezählt;
        gesamt=True setzt die Anzahl stattdessen (0 entfernt)."""
        art, teil = " ".join((art or "").split()), " ".join((teil or "").split())
        if not art or not teil:
            raise Fehler("fleisch_unklar", hinweis="Wildart und Teilstück angeben")
        if ist_rohware(art, teil):
            raise Fehler("rohware_nicht_verkaeuflich", ware=f"{art} {teil}",
                         hinweis=f"{art} {teil} ist Rohware für die Wurst. Verkauft wird Hack als Wildart {GEMISCHT}.")
        if not 0 <= menge <= 100 or (menge == 0 and not gesamt):
            raise Fehler("menge_ungueltig", ware=f"{art} {teil}")
        da = [z for z in v.execute("SELECT * FROM bestell_wunsch WHERE bestellung_id = ?", (oid,))
              if _flach(z["art"]) == _flach(art) and _flach(z["teil"]) == _flach(teil)]
        if da:
            neu = menge if gesamt else da[0]["menge"] + menge
            if neu > 100:
                raise Fehler("menge_ungueltig", ware=f"{art} {teil}")
            if neu == 0:
                v.execute("DELETE FROM bestell_wunsch WHERE id = ?", (da[0]["id"],))
            else:
                v.execute("UPDATE bestell_wunsch SET menge = ? WHERE id = ?", (neu, da[0]["id"]))
        elif menge:
            v.execute("INSERT INTO bestell_wunsch(bestellung_id, art, teil, menge) VALUES(?, ?, ?, ?)",
                      (oid, art, teil, menge))

    def wunsch_setzen(self, oid, art, teil, menge):
        """Gesamtzahl Tüten eines Fleischwunsches in einer Vorbestellung setzen (0 entfernt). Für Sprache/Claude."""
        with self.d._verbindung() as v:
            b = v.execute("SELECT * FROM bestellungen WHERE id = ?", (oid,)).fetchone()
            if not b:
                raise Fehler("bestellung_unbekannt")
            if b["status"] != "zurueckgestellt":
                raise Fehler("keine_vorbestellung", status=b["status"],
                             hinweis="Fleisch in offenen Bestellungen wird über Tüten aus dem Lager geändert")
            self._wunsch_dazu(v, oid, art, teil, _ganz(menge), gesamt=True)
            rest = sum(v.execute(f"SELECT COUNT(*) FROM {t} WHERE bestellung_id = ?", (oid,)).fetchone()[0]
                       for t in ("bestellpositionen", "bestell_wunsch"))
            if rest == 0:
                raise Fehler("bestellung_leer")
        return self.bestellung(oid)

    def lieferung_zuruecknehmen(self, oid):
        """Macht eine Auslieferung rückgängig. Gebuchte Wurst kommt zurück ins Lager, Tüten zurück ins Fach."""
        with self.d._verbindung() as v:
            b = v.execute("SELECT * FROM bestellungen WHERE id = ?", (oid,)).fetchone()
            if not b:
                raise Fehler("bestellung_unbekannt")
            if b["status"] == "storniert":
                raise Fehler("bestellung_storniert")
            jetzt = self._jetzt()
            for a in v.execute("SELECT a.*, p.produkt_id FROM auslieferungen a JOIN bestellpositionen p "
                               "ON p.id = a.position_id WHERE a.bestellung_id = ?", (oid,)).fetchall():
                v.execute("INSERT INTO wurstbewegungen(produkt_id, menge, art, grund, erstellt) "
                          "VALUES(?, ?, 'ruecknahme', ?, ?)", (a["produkt_id"], a["menge"], f"Bestellung #{oid}", jetzt))
            v.execute("DELETE FROM auslieferungen WHERE bestellung_id = ?", (oid,))
            # Früher gelieferte, nachgetragene Bestellungen hatten keine Lagerbewegung; dann bleibt auch das Lager gleich.
            v.execute("UPDATE bestellpositionen SET ausgeliefert = 0 WHERE bestellung_id = ?", (oid,))
            for f in v.execute("SELECT * FROM bestell_fleisch WHERE bestellung_id = ? AND ausgeliefert = 1", (oid,)).fetchall():
                v.execute("UPDATE pakete SET status = 'lager', ausgelagert = NULL WHERE id = ? AND status = 'raus'",
                          (f["paket_id"],))
            v.execute("UPDATE bestell_fleisch SET ausgeliefert = 0 WHERE bestellung_id = ?", (oid,))
            v.execute("UPDATE bestellungen SET status = 'offen', ausgeliefert_am = NULL WHERE id = ?", (oid,))
        return self.bestellung(oid)

    def frueher_geliefert(self, oid):
        """Markiert eine offene Bestellung als schon früher geliefert, ohne den Wurstbestand zu ändern.
        Für Lieferungen, die vor dem Eintragen des Bestands passiert sind."""
        with self.d._verbindung() as v:
            self._offen(v, oid)
            if v.execute("SELECT COUNT(*) FROM auslieferungen WHERE bestellung_id = ?", (oid,)).fetchone()[0]:
                raise Fehler("teilweise_geliefert")
            v.execute("UPDATE bestellpositionen SET ausgeliefert = menge WHERE bestellung_id = ?", (oid,))
            for f in v.execute("SELECT * FROM bestell_fleisch WHERE bestellung_id = ?", (oid,)).fetchall():
                v.execute("UPDATE pakete SET status = 'raus', ausgelagert = ? WHERE id = ? AND status = 'lager'",
                          (self._jetzt(), f["paket_id"]))
            v.execute("UPDATE bestell_fleisch SET ausgeliefert = 1 WHERE bestellung_id = ?", (oid,))
            v.execute("UPDATE bestellungen SET status = 'ausgeliefert', ausgeliefert_am = ? WHERE id = ?",
                      (self._jetzt(), oid))
        return self.bestellung(oid)

    def bestellung_loeschen(self, oid):
        """Löscht eine stornierte Bestellung endgültig, z. B. einen Irrtum."""
        with self.d._verbindung() as v:
            b = v.execute("SELECT * FROM bestellungen WHERE id = ?", (oid,)).fetchone()
            if not b:
                raise Fehler("bestellung_unbekannt")
            if b["status"] != "storniert":
                raise Fehler("erst_stornieren")
            for tabelle in ("zahlungen", "auslieferungen", "bestellpositionen", "bestell_fleisch"):
                v.execute(f"DELETE FROM {tabelle} WHERE bestellung_id = ?", (oid,))
            v.execute("DELETE FROM bestellungen WHERE id = ?", (oid,))

    def kunden_zusammenfuehren(self, von, nach):
        """Hängt alle Bestellungen von einem doppelten Kunden an den richtigen und blendet den doppelten aus."""
        if int(von) == int(nach):
            raise Fehler("gleicher_kunde")
        with self.d._verbindung() as v:
            if not v.execute("SELECT 1 FROM kunden WHERE id = ? AND aktiv = 1", (nach,)).fetchone():
                raise Fehler("kunde_unbekannt")
            v.execute("UPDATE bestellungen SET kunde_id = ? WHERE kunde_id = ?", (nach, von))
            v.execute("UPDATE vormerkungen SET kunde_id = ? WHERE kunde_id = ?", (nach, von))
            v.execute("UPDATE kunden SET aktiv = 0 WHERE id = ?", (von,))

    def kunde_loeschen(self, kid):
        with self.d._verbindung() as v:
            if v.execute("SELECT COUNT(*) FROM bestellungen WHERE kunde_id = ?", (kid,)).fetchone()[0]:
                raise Fehler("kunde_hat_bestellungen")
            v.execute("UPDATE kunden SET aktiv = 0 WHERE id = ?", (kid,))

    def zahlung_loeschen(self, oid, zid):
        """Für versehentlich gebuchte Zahlungen."""
        with self.d._verbindung() as v:
            c = v.execute("DELETE FROM zahlungen WHERE id = ? AND bestellung_id = ?", (zid, oid))
            if c.rowcount != 1:
                raise Fehler("zahlung_unbekannt")
        return self.bestellung(oid)

    def ausliefern(self, oid, position_id=None, menge=None):
        """Ohne Angabe wird alles Offene ausgeliefert. Wurst verlässt dann das Lager, Fleisch wird ausgelagert."""
        with self.d._verbindung() as v:
            b = v.execute("SELECT * FROM bestellungen WHERE id = ?", (oid,)).fetchone()
            if not b:
                raise Fehler("bestellung_unbekannt")
            if b["status"] != "offen":
                raise Fehler("bestellung_nicht_offen", status=b["status"])
            jetzt = self._jetzt()
            positionen = v.execute(
                "SELECT * FROM bestellpositionen WHERE bestellung_id = ? AND ausgeliefert < menge"
                + (" AND id = ?" if position_id else ""), (oid, position_id) if position_id else (oid,)).fetchall()
            for p in positionen:
                n = p["menge"] - p["ausgeliefert"] if menge is None else _ganz(menge)
                if not 0 < n <= p["menge"] - p["ausgeliefert"]:
                    raise Fehler("menge_ungueltig")
                if v.execute(BESTAND_WURST, (p["produkt_id"],)).fetchone()[0] < n:
                    raise Fehler("bestand_nicht_ausreichend", ware=p["produktname"])
                v.execute("UPDATE bestellpositionen SET ausgeliefert = ausgeliefert + ? WHERE id = ?", (n, p["id"]))
                v.execute("INSERT INTO wurstbewegungen(produkt_id, menge, art, grund, erstellt) "
                          "VALUES(?, ?, 'auslieferung', ?, ?)", (p["produkt_id"], -n, f"Bestellung #{oid}", jetzt))
                v.execute("INSERT INTO auslieferungen(bestellung_id, position_id, menge, datum) VALUES(?, ?, ?, ?)",
                          (oid, p["id"], n, jetzt))
            if not position_id:
                for f in v.execute("SELECT * FROM bestell_fleisch WHERE bestellung_id = ? AND ausgeliefert = 0",
                                   (oid,)).fetchall():
                    v.execute("UPDATE bestell_fleisch SET ausgeliefert = 1 WHERE id = ?", (f["id"],))
                    v.execute("UPDATE pakete SET status = 'raus', ausgelagert = ? WHERE id = ? AND status = 'lager'",
                              (jetzt, f["paket_id"]))
            rest = v.execute("SELECT COUNT(*) FROM bestellpositionen WHERE bestellung_id = ? AND ausgeliefert < menge",
                             (oid,)).fetchone()[0]
            rest += v.execute("SELECT COUNT(*) FROM bestell_fleisch WHERE bestellung_id = ? AND ausgeliefert = 0",
                              (oid,)).fetchone()[0]
            if rest == 0:
                v.execute("UPDATE bestellungen SET status = 'ausgeliefert', ausgeliefert_am = ? WHERE id = ?",
                      (self._jetzt(), oid))
        return self.bestellung(oid)

    def stornieren(self, oid):
        with self.d._verbindung() as v:
            b = v.execute("SELECT * FROM bestellungen WHERE id = ?", (oid,)).fetchone()
            if not b:
                raise Fehler("bestellung_unbekannt")
            geliefert = v.execute("SELECT COALESCE(SUM(ausgeliefert), 0) FROM bestellpositionen WHERE bestellung_id = ?",
                                  (oid,)).fetchone()[0]
            geliefert += v.execute("SELECT COALESCE(SUM(ausgeliefert), 0) FROM bestell_fleisch WHERE bestellung_id = ?",
                                   (oid,)).fetchone()[0]
            if geliefert:
                raise Fehler("schon_ausgeliefert")
            v.execute("UPDATE bestellungen SET status = 'storniert' WHERE id = ?", (oid,))
        return self.bestellung(oid)

    def auswertung(self, von, bis, produkt=""):
        """Umsatz nach Bestelldatum, Einnahmen nach Zahlungsdatum, jeweils von–bis einschließlich.
        produkt: "" (alles), "wurst", "honig", "fleisch" oder "p:<produkt_id>"."""
        for tag in (von, bis):
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", tag or ""):
                raise Fehler("datum_ungueltig")
        art = {p["id"]: p["kategorie"] for p in self.produkte(nur_aktiv=False)}
        with self.d._verbindung() as v:
            alle = [b for b in self._bestellungen(v, filter="alle")
                    if b["status"] not in ("storniert", "zurueckgestellt") and von <= b["datum"] <= bis]
            zahlungen = v.execute(
                "SELECT z.datum, z.betrag_cent FROM zahlungen z JOIN bestellungen b ON b.id = z.bestellung_id "
                "WHERE b.status != 'storniert' AND substr(z.datum, 1, 10) BETWEEN ? AND ?", (von, bis)).fetchall()

        def passt(kategorie, pid=None):
            if not produkt:
                return True
            if produkt.startswith("p:"):
                return pid is not None and str(pid) == produkt[2:]
            return kategorie == produkt

        zeilen, monate, preis_offen = {}, {}, 0
        for b in alle:
            m = monate.setdefault(b["datum"][:7], {"umsatz_cent": 0, "einnahmen_cent": 0})
            if not produkt:
                m["umsatz_cent"] += b["summe_cent"]
            for z in b["wurst"]:
                k = art.get(z["produkt_id"], "wurst")
                if not passt(k, z["produkt_id"]):
                    continue
                r = zeilen.setdefault(("p", z["produkt_id"]), {"name": z["produktname"], "kategorie": k,
                                                               "menge": 0, "cent": 0, "einheit": z["einheit"]})
                r["menge"] += z["menge"]
                r["cent"] += z["menge"] * z["einzelpreis_cent"]
                if produkt:
                    m["umsatz_cent"] += z["menge"] * z["einzelpreis_cent"]
            for f in b["fleisch"]:
                if not passt("fleisch"):
                    continue
                r = zeilen.setdefault(("f", f["art"], f["teil"]), {"name": f"{f['art']} {f['teil']}", "kategorie": "fleisch",
                                                                  "menge": 0, "cent": 0, "einheit": "Tüte"})
                r["menge"] += 1
                r["cent"] += f["preis_cent"] or 0
                preis_offen += f["preis_cent"] is None
                if produkt:
                    m["umsatz_cent"] += f["preis_cent"] or 0
        for datum, cent in zahlungen:
            monate.setdefault(datum[:7], {"umsatz_cent": 0, "einnahmen_cent": 0})["einnahmen_cent"] += cent
        reihenfolge = {"wurst": 0, "honig": 1, "fleisch": 2}
        liste = sorted(zeilen.values(), key=lambda r: (reihenfolge.get(r["kategorie"], 9), -r["cent"], r["name"]))
        return {
            "zeilen": liste,
            "brutto_cent": sum(r["cent"] for r in liste),
            "rabatt_cent": sum(b["rabatt_cent"] for b in alle),
            "umsatz_cent": sum(b["summe_cent"] for b in alle) if not produkt else sum(r["cent"] for r in liste),
            "einnahmen_cent": sum(c for _, c in zahlungen),
            "bestellungen": len(alle) if not produkt else len({b["id"] for b in alle if any(
                passt(art.get(z["produkt_id"], "wurst"), z["produkt_id"]) for z in b["wurst"]) or (
                passt("fleisch") and b["fleisch"])}),
            "monate": sorted(monate.items()),
            "preis_offen": preis_offen,
        }

    @staticmethod
    def zeitraum_jahr(jahr, jagdjahr=False):
        """Kalenderjahr 1.1.–31.12. oder Jagdjahr 1.4.–31.3. (Jagdjahr 2026 = 2026/27)."""
        jahr = int(jahr)
        if not 2000 <= jahr <= 2100:
            raise Fehler("jahr_ungueltig")
        if jagdjahr:
            return f"{jahr}-04-01", f"{jahr + 1}-03-31", f"{jahr}/{str(jahr + 1)[2:]}"
        return f"{jahr}-01-01", f"{jahr}-12-31", str(jahr)

    def jahre(self):
        """Jahre, in denen es Bestellungen oder erfasste Tüten gibt (neueste zuerst)."""
        with self.d._verbindung() as v:
            j = {z[0] for z in v.execute("SELECT DISTINCT substr(datum, 1, 4) FROM bestellungen")}
            j |= {z[0] for z in v.execute("SELECT DISTINCT substr(datum, 1, 4) FROM pakete WHERE status IN ('lager', 'raus')")}
        j.add(str(self.d.uhr().year))
        return sorted((x for x in j if x and x.isdigit()), reverse=True)

    def jahresauswertung(self, jahr, jagdjahr=False):
        """Ein Jahr auf einen Blick, mit Vorjahr zum Vergleich: Verkauf (nach Bestelldatum), Einnahmen
        (nach Zahlungstag), Fleisch je Wildart und Teilstück (erfasst nach Einpackdatum, verkauft mit kg und
        Ø €/kg), Wurst und Honig (hergestellt = Zugänge, verkauft), Monate und beste Kunden."""
        von, bis, name = self.zeitraum_jahr(jahr, jagdjahr)
        art_von = {p["id"]: p for p in self.produkte(nur_aktiv=False)}
        with self.d._verbindung() as v:
            alle = [b for b in self._bestellungen(v, filter="alle") if b["status"] not in ("storniert", "zurueckgestellt")]
            zahlungen = v.execute(
                "SELECT substr(z.datum, 1, 10) AS tag, z.betrag_cent FROM zahlungen z "
                "JOIN bestellungen b ON b.id = z.bestellung_id WHERE b.status != 'storniert'").fetchall()
            erfasst = v.execute("SELECT art, teil, stueck_id, gewicht_g, datum FROM pakete "
                                "WHERE status IN ('lager', 'raus')").fetchall()
            zugaenge = v.execute("SELECT produkt_id, menge, substr(erstellt, 1, 10) AS tag FROM wurstbewegungen "
                                 "WHERE art = 'zugang'").fetchall()

        def kennzahlen(a, b):
            im = [x for x in alle if a <= x["datum"] <= b]
            kg = sum(f["gewicht_g"] or 0 for x in im for f in x["fleisch"])
            return {"umsatz_cent": sum(x["summe_cent"] for x in im), "bestellungen": len(im),
                    "kunden": len({x["kunde_id"] for x in im}),
                    "einnahmen_cent": sum(c for t, c in zahlungen if a <= t <= b),
                    "rabatt_cent": sum(x["rabatt_cent"] for x in im), "fleisch_g": kg,
                    "offen_cent": sum(x["offen_cent"] for x in im)}

        vj = int(jahr) - 1
        vvon, vbis, vname = self.zeitraum_jahr(vj, jagdjahr)
        jetzt, vorjahr = kennzahlen(von, bis), kennzahlen(vvon, vbis)
        for k in ("umsatz_cent", "bestellungen", "kunden", "einnahmen_cent", "fleisch_g"):
            alt = vorjahr[k]
            jetzt[k + "_aenderung"] = None if not alt else round((jetzt[k] - alt) * 100 / alt)

        im = [x for x in alle if von <= x["datum"] <= bis]
        wildarten = {}

        def wa(art):
            w = art.split(" ")[0] or art
            return wildarten.setdefault(w, {"wildart": w, "stuecke": set(), "erfasst_tueten": 0, "erfasst_g": 0,
                                            "tueten": 0, "g": 0, "cent": 0, "g_mit_preis": 0, "cent_mit_gewicht": 0,
                                            "teile": {}})
        for z in erfasst:
            if von <= z["datum"] <= bis:
                w = wa(z["art"])
                w["stuecke"].add(z["stueck_id"])
                w["erfasst_tueten"] += 1
                w["erfasst_g"] += z["gewicht_g"] or 0
        for b in im:
            for f in b["fleisch"]:
                w = wa(f["art"])
                t = w["teile"].setdefault(_flach(f["teil"]), {"teil": f["teil"], "tueten": 0, "g": 0, "cent": 0,
                                                             "g_mit_preis": 0, "cent_mit_gewicht": 0})
                for r in (w, t):
                    r["tueten"] += 1
                    r["g"] += f["gewicht_g"] or 0
                    r["cent"] += f["preis_cent"] or 0
                    if f["gewicht_g"] and f["preis_cent"] is not None:
                        r["g_mit_preis"] += f["gewicht_g"]
                        r["cent_mit_gewicht"] += f["preis_cent"]

        def kilo(r):
            return round(r["cent_mit_gewicht"] * 1000 / r["g_mit_preis"]) if r["g_mit_preis"] else None
        fleisch = []
        for w in sorted(wildarten.values(), key=lambda w: (-w["cent"], -w["erfasst_g"], w["wildart"])):
            teile_liste = sorted(w["teile"].values(), key=lambda t: (-t["cent"], -t["tueten"], t["teil"]))
            fleisch.append({"wildart": w["wildart"], "stuecke": len(w["stuecke"]), "erfasst_tueten": w["erfasst_tueten"],
                            "erfasst_g": w["erfasst_g"], "tueten": w["tueten"], "g": w["g"], "cent": w["cent"],
                            "kilopreis_cent": kilo(w),
                            "teile": [{"teil": t["teil"], "tueten": t["tueten"], "g": t["g"], "cent": t["cent"],
                                       "kilopreis_cent": kilo(t)} for t in teile_liste]})

        ware = {}
        for b in im:
            for z in b["wurst"]:
                p = art_von.get(z["produkt_id"], {})
                r = ware.setdefault(z["produkt_id"], {"name": z["produktname"], "kategorie": p.get("kategorie", "wurst"),
                                                      "einheit": z["einheit"], "hergestellt": 0, "menge": 0, "cent": 0})
                r["menge"] += z["menge"]
                r["cent"] += z["menge"] * z["einzelpreis_cent"]
        for z in zugaenge:
            if von <= z["tag"] <= bis and z["produkt_id"] in art_von:
                p = art_von[z["produkt_id"]]
                r = ware.setdefault(z["produkt_id"], {"name": p["name"], "kategorie": p["kategorie"],
                                                      "einheit": p["einheit"], "hergestellt": 0, "menge": 0, "cent": 0})
                r["hergestellt"] += z["menge"]
        reihenfolge = {"wurst": 0, "honig": 1}
        ware_liste = sorted(ware.values(), key=lambda r: (reihenfolge.get(r["kategorie"], 9), -r["cent"], r["name"]))

        monate = []
        m = von[:7]
        while m <= bis[:7]:
            monate.append({"monat": m, "umsatz_cent": sum(x["summe_cent"] for x in im if x["datum"][:7] == m)})
            j, mo = int(m[:4]), int(m[5:]) + 1
            m = f"{j + (mo > 12)}-{(mo - 1) % 12 + 1:02d}"
        kunden = {}
        for b in im:
            k = kunden.setdefault(b["kunde_id"], {"kunde_id": b["kunde_id"], "name": b["kunde"], "bestellungen": 0,
                                                  "umsatz_cent": 0})
            k["bestellungen"] += 1
            k["umsatz_cent"] += b["summe_cent"]
        return {
            "jahr": int(jahr), "jagdjahr": bool(jagdjahr), "name": name, "von": von, "bis": bis,
            "vorjahr_name": vname, "kennzahlen": jetzt, "vorjahr": vorjahr, "fleisch": fleisch,
            "ware": ware_liste, "wurst_cent": sum(r["cent"] for r in ware_liste if r["kategorie"] == "wurst"),
            "honig_cent": sum(r["cent"] for r in ware_liste if r["kategorie"] == "honig"),
            "fleisch_cent": sum(w["cent"] for w in fleisch),
            "preis_offen": sum(1 for b in im for f in b["fleisch"] if f["preis_cent"] is None),
            "monate": monate, "monat_max_cent": max((x["umsatz_cent"] for x in monate), default=0),
            "kunden": sorted(kunden.values(), key=lambda k: (-k["umsatz_cent"], k["name"]))[:5],
        }

    def kunden_historie(self, kid):
        """Was hat der Kunde wann gekauft: Kennzahlen, Produkte gesamt und Summen je Jahr (ohne Stornos)."""
        with self.d._verbindung() as v:
            liste = [b for b in self._bestellungen(v, filter="alle", kunde_id=kid)
                     if b["status"] not in ("storniert", "zurueckgestellt")]
        produkte, jahre = {}, {}
        for b in liste:
            j = jahre.setdefault(b["datum"][:4], {"anzahl": 0, "umsatz_cent": 0})
            j["anzahl"] += 1
            j["umsatz_cent"] += b["summe_cent"]
            for z in b["wurst"]:
                r = produkte.setdefault(z["produktname"], {"menge": 0, "cent": 0, "einheit": z["einheit"]})
                r["menge"] += z["menge"]
                r["cent"] += z["menge"] * z["einzelpreis_cent"]
            for f in b["fleisch"]:
                r = produkte.setdefault(f"{f['art']} {f['teil']}", {"menge": 0, "cent": 0, "einheit": "Tüte"})
                r["menge"] += 1
                r["cent"] += f["preis_cent"] or 0
        daten = sorted(b["datum"] for b in liste)
        return {
            "anzahl": len(liste),
            "umsatz_cent": sum(b["summe_cent"] for b in liste),
            "bezahlt_cent": sum(min(b["bezahlt_cent"], b["summe_cent"]) for b in liste),
            "offen_cent": sum(b["offen_cent"] for b in liste),
            "rabatt_cent": sum(b["rabatt_cent"] for b in liste),
            "erste": daten[0] if daten else "",
            "letzte": daten[-1] if daten else "",
            "produkte": sorted(produkte.items(), key=lambda x: (-x[1]["menge"], x[0])),
            "jahre": sorted(jahre.items(), reverse=True),
        }

    def umsatz(self):
        with self.d._verbindung() as v:
            alle = self._bestellungen(v, filter="alle")
        gueltig = [b for b in alle if b["status"] not in ("storniert", "zurueckgestellt")]
        return {
            "bestellungen": len(gueltig),
            "umsatz_cent": sum(b["summe_cent"] for b in gueltig),
            "bezahlt_cent": sum(min(b["bezahlt_cent"], b["summe_cent"]) for b in gueltig),
            "offen_cent": sum(b["offen_cent"] for b in gueltig),
            "nicht_ausgeliefert": sum(1 for b in gueltig if b["status"] == "offen"),
            "preis_offen": sum(1 for b in gueltig if b["preis_offen"]),
            "vorbestellt": sum(1 for b in alle if b["status"] == "zurueckgestellt"),
        }
