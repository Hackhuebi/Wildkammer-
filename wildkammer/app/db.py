"""Datenhaltung der Wildkammer: Stücke, Tüten und die aktive Wildart."""
import sqlite3
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import migration

ZONE = ZoneInfo("Europe/Berlin")
SITZUNG_STUNDEN = 12
STORNO_MINUTEN = 60          # alt: nur das gerade gedruckte Etikett
STORNO_LETZTE_STUNDEN = 12   # „die letzten Etiketten“: gedruckt in diesen Stunden (ein Zerlegetag)



def code(nummer):
    return f"W-{int(nummer):06d}"


def gewicht_text(gramm):
    """Kurzform fürs Etikett: 800 g oder 1,25 kg, ohne Gewicht leer."""
    if not gramm:
        return ""
    if gramm < 1000:
        return f"{gramm} g"
    return f"{gramm / 1000:.2f}".rstrip("0").rstrip(".").replace(".", ",") + " kg"


class Fehler(Exception):
    """Fachlicher Fehler mit einem festen Kennwort für Home Assistant."""

    def __init__(self, kennwort, **info):
        super().__init__(kennwort)
        self.kennwort = kennwort
        self.info = info


class Datenbank:
    def __init__(self, pfad, uhr=None):
        self.pfad = str(pfad)
        self.uhr = uhr or (lambda: datetime.now(ZONE))
        migration.aktualisieren(self.pfad, self.uhr)

    def _verbindung(self):
        v = sqlite3.connect(self.pfad, timeout=15, isolation_level=None)
        v.row_factory = sqlite3.Row
        v.execute("PRAGMA foreign_keys=ON")
        return _Transaktion(v)

    def _wert(self, v, schluessel):
        z = v.execute("SELECT wert FROM werte WHERE schluessel=?", (schluessel,)).fetchone()
        return z["wert"] if z else None

    def _setze(self, v, schluessel, wert):
        v.execute(
            "INSERT INTO werte(schluessel, wert) VALUES(?, ?) "
            "ON CONFLICT(schluessel) DO UPDATE SET wert=excluded.wert",
            (schluessel, wert),
        )

    def _aktiv(self, v):
        """Liefert das aktive Stück oder None, wenn nichts gesetzt oder abgelaufen ist."""
        sid, bis = self._wert(v, "stueck_id"), self._wert(v, "aktiv_bis")
        if not sid or not bis or datetime.fromisoformat(bis) < self.uhr():
            return None
        return v.execute("SELECT * FROM stuecke WHERE id=?", (int(sid),)).fetchone()

    def _verlaengern(self, v, stueck_id):
        self._setze(v, "stueck_id", str(stueck_id))
        bis = self.uhr() + timedelta(hours=SITZUNG_STUNDEN)
        self._setze(v, "aktiv_bis", bis.isoformat())

    def _neues_stueck(self, v, art):
        c = v.execute(
            "INSERT INTO stuecke(art, begonnen) VALUES(?, ?)", (art, self.uhr().isoformat())
        )
        self._verlaengern(v, c.lastrowid)
        return c.lastrowid

    def aktiv(self):
        with self._verbindung() as v:
            z = self._aktiv(v)
            return dict(z) if z else None

    def setze_art(self, art):
        with self._verbindung() as v:
            z = self._aktiv(v)
            if z and z["art"] == art:
                self._verlaengern(v, z["id"])
                return {"art": art, "stueck": z["id"], "neu": False}
            return {"art": art, "stueck": self._neues_stueck(v, art), "neu": True}

    def neues_stueck(self):
        with self._verbindung() as v:
            z = self._aktiv(v)
            if not z:
                raise Fehler("wildart_fehlt")
            return {"art": z["art"], "stueck": self._neues_stueck(v, z["art"]), "neu": True}

    def anlegen(self, teil, gewicht_g=None, stueckzahl=None):
        """Reserviert eine Nummer. Im Bestand zählt die Tüte erst nach dem Druck."""
        with self._verbindung() as v:
            z = self._aktiv(v)
            if not z:
                raise Fehler("wildart_fehlt")
            jetzt = self.uhr()
            c = v.execute(
                "INSERT INTO pakete(stueck_id, art, teil, datum, gewicht_g, erstellt, stueckzahl) "
                "VALUES(?, ?, ?, ?, ?, ?, ?)",
                (z["id"], z["art"], teil, jetzt.date().isoformat(), gewicht_g, jetzt.isoformat(), stueckzahl or None),
            )
            self._verlaengern(v, z["id"])
            return self._etikett(v, c.lastrowid)

    def stueck_von_hand(self, art):
        """Eigenes Stück für Etiketten von Hand. Die aktive Wildart der Sprachsteuerung bleibt unberührt."""
        with self._verbindung() as v:
            return v.execute("INSERT INTO stuecke(art, begonnen) VALUES(?, ?)",
                             (art, self.uhr().isoformat())).lastrowid

    def anlegen_von_hand(self, stueck_id, art, teil, datum, gewicht_g=None, stueckzahl=None, datum_art="tag",
                         preis_cent=None):
        """Wie anlegen, aber mit frei gewähltem Datum (z. B. zum Nachetikettieren von Eingefrorenem)."""
        with self._verbindung() as v:
            c = v.execute(
                "INSERT INTO pakete(stueck_id, art, teil, datum, gewicht_g, erstellt, stueckzahl, datum_art, preis_cent) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (stueck_id, art, teil, datum, gewicht_g, self.uhr().isoformat(), stueckzahl or None,
                 None if datum_art == "tag" else datum_art, preis_cent))
            return self._etikett(v, c.lastrowid)

    def etikett(self, nummer):
        with self._verbindung() as v:
            if not v.execute("SELECT 1 FROM pakete WHERE id=?", (nummer,)).fetchone():
                raise Fehler("nicht_gefunden")
            return self._etikett(v, nummer)

    def gedruckt(self, nummer):
        with self._verbindung() as v:
            c = v.execute(
                "UPDATE pakete SET status='lager' WHERE id=? AND status='entwurf'", (nummer,)
            )
            if c.rowcount == 0:
                raise Fehler("nicht_gefunden")
            self._setze(v, "letztes", str(nummer))
            return self._etikett(v, nummer)

    def _etikett(self, v, nummer):
        p = v.execute("SELECT * FROM pakete WHERE id=?", (nummer,)).fetchone()
        j, m, t = p["datum"].split("-")
        datum_art = p["datum_art"] or "tag"
        preis = p["preis_cent"]
        return {
            "nummer": f"{p['id']:06d}",
            "code": code(p["id"]),
            "art": p["art"],
            "teil": p["teil"],
            "stueckzahl": p["stueckzahl"],
            # Fürs Etikett: "4x Schnitzel", wenn eine Stückzahl genannt wurde
            "teil_etikett": f"{p['stueckzahl']}x {p['teil']}" if p["stueckzahl"] else p["teil"],
            # Leerzeichen statt leerem Text, damit das Etikettenfeld gültig bleibt
            "datum": {"monat": f"{m}/{j}", "keins": " "}.get(datum_art, f"{t}.{m}.{j}"),
            "datum_art": datum_art,
            "preis_cent": preis,
            "preis_text": (f"{preis / 100:.2f}".replace(".", ",") + " €") if preis is not None else " ",
            "stueck": p["stueck_id"],
            "gewicht_g": p["gewicht_g"],
            # Bewusst ein Leerzeichen statt leerem Text: So bleibt das Etikettenfeld gültig.
            "gewicht_text": gewicht_text(p["gewicht_g"]) or " ",
        }

    def letztes(self):
        with self._verbindung() as v:
            n = self._wert(v, "letztes")
            if not n:
                raise Fehler("nichts_vorhanden")
            return self._etikett(v, int(n))

    def _vergeben(self, v, nummer):
        """Gehört die Tüte zu einer offenen Bestellung? Dann darf sie nicht per Storno verschwinden."""
        if not v.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='bestell_fleisch'").fetchone():
            return False
        return v.execute(
            "SELECT 1 FROM bestell_fleisch bf JOIN bestellungen b ON b.id = bf.bestellung_id "
            "WHERE bf.paket_id = ? AND b.status NOT IN ('storniert', 'zurueckgestellt')", (nummer,)
        ).fetchone() is not None

    def storno(self, nummer=None, anzahl=None):
        """Nimmt Etiketten wieder heraus (Tüte gilt als nie eingebucht).
        Ohne alles: nur das gerade gedruckte (bis 60 Minuten) – ein doppeltes „Storno“ trifft nichts Zweites.
        Mit anzahl: die zuletzt gedruckten, die noch im Lager sind (aus den letzten Stunden).
        Mit Nummer: genau diese Tüte, wenn sie im Lager liegt. Bestellte Tüten bleiben immer geschützt.
        Liefert die Etiketten-Daten der ersten Tüte plus „nummern“ mit allen stornierten."""
        with self._verbindung() as v:
            if not nummer and not anzahl:
                n = self._wert(v, "letztes")
                p = v.execute("SELECT * FROM pakete WHERE id=?", (n or 0,)).fetchone()
                grenze = self.uhr() - timedelta(minutes=STORNO_MINUTEN)
                if not p or p["status"] != "lager" or datetime.fromisoformat(p["erstellt"]) < grenze \
                        or self._vergeben(v, p["id"]):
                    raise Fehler("nichts_vorhanden")
                nummer = p["id"]
            anzahl = max(1, min(int(anzahl or 1), 20))
            if nummer:
                p = v.execute("SELECT * FROM pakete WHERE id=?", (nummer,)).fetchone()
                if not p or p["status"] != "lager":
                    raise Fehler("nicht_im_lager" if p else "nicht_gefunden")
                if self._vergeben(v, nummer):
                    raise Fehler("tuete_bestellt")
                ids = [p["id"]]
            else:
                grenze = (self.uhr() - timedelta(hours=STORNO_LETZTE_STUNDEN)).isoformat()
                ids = [z["id"] for z in v.execute(
                    "SELECT id FROM pakete WHERE status='lager' AND erstellt >= ? ORDER BY id DESC LIMIT 50", (grenze,))
                    if not self._vergeben(v, z["id"])][:anzahl]
                if not ids:
                    raise Fehler("nichts_vorhanden")
            for i in ids:
                v.execute("UPDATE pakete SET status='storniert' WHERE id=?", (i,))
            if str(self._wert(v, "letztes") or "") in {str(i) for i in ids}:
                self._setze(v, "letztes", "")
            aus = self._etikett(v, ids[0])
            aus["nummern"] = [code(i) for i in ids]
            return aus

    def paket(self, nummer):
        with self._verbindung() as v:
            z = v.execute("SELECT * FROM pakete WHERE id=?", (nummer,)).fetchone()
            return dict(z) if z else None

    def verbrauchen_bis_setzen(self, nummer, datum):
        """Eigenes Warndatum für eine Tüte; None = wieder die allgemeine Haltbarkeit. Meldung darf neu kommen."""
        with self._verbindung() as v:
            return v.execute("UPDATE pakete SET verbrauchen_bis=?, haltbar_gemeldet=NULL WHERE id=?",
                             (datum or None, nummer)).rowcount == 1

    def haltbar_gemeldet_setzen(self, nummern, tag):
        with self._verbindung() as v:
            v.executemany("UPDATE pakete SET haltbar_gemeldet=? WHERE id=?", [(tag, n) for n in nummern])

    def auslagern(self, nummer):
        with self._verbindung() as v:
            c = v.execute(
                "UPDATE pakete SET status='raus', ausgelagert=? WHERE id=? AND status='lager'",
                (self.uhr().isoformat(), nummer),
            )
            return c.rowcount == 1

    def alt_grenze(self, monate=12):
        """Eingepackt an oder vor diesem Tag gilt als alt (gleiche Rechnung wie der Filter „älter als“)."""
        return (self.uhr().date() - timedelta(days=monate * 30)).isoformat()

    def alte_tueten(self, monate=12):
        with self._verbindung() as v:
            return [dict(z) for z in v.execute(
                "SELECT * FROM pakete WHERE status = 'lager' AND datum <= ? ORDER BY datum, id", (self.alt_grenze(monate),))]

    def entwuerfe(self, tage=14):
        """Tüten, deren Druck als fehlgeschlagen gemeldet wurde. Manche wurden trotzdem gedruckt."""
        grenze = (self.uhr() - timedelta(days=tage)).isoformat()
        with self._verbindung() as v:
            return [dict(p) for p in v.execute(
                "SELECT * FROM pakete WHERE status = 'entwurf' AND erstellt >= ? ORDER BY id DESC", (grenze,))]

    def entwurf_verwerfen(self, nummer):
        with self._verbindung() as v:
            return v.execute("DELETE FROM pakete WHERE id = ? AND status = 'entwurf'", (nummer,)).rowcount == 1

    def loeschen(self, nummer):
        """Nimmt die Tüte aus dem Bestand. Sie bleibt als gelöscht auffindbar."""
        with self._verbindung() as v:
            c = v.execute(
                "UPDATE pakete SET status='storniert' WHERE id=? AND status IN ('lager', 'raus')",
                (nummer,),
            )
            return c.rowcount == 1

    def einlagern(self, nummer):
        with self._verbindung() as v:
            c = v.execute(
                "UPDATE pakete SET status='lager', ausgelagert=NULL "
                "WHERE id=? AND status IN ('raus', 'storniert')",
                (nummer,),
            )
            return c.rowcount == 1

    def gewicht(self, nummer, gramm):
        with self._verbindung() as v:
            v.execute("UPDATE pakete SET gewicht_g=? WHERE id=?", (gramm, nummer))

    def umbenennen(self, nummer, art, teil, stueckzahl=None):
        """Wildart, Teilstück und Stück in der Tüte nachträglich ändern (z. B. „2x Rücken“ -> „Rücken halb“)."""
        with self._verbindung() as v:
            v.execute("UPDATE pakete SET art=?, teil=?, stueckzahl=? WHERE id=?",
                      (art, teil, stueckzahl if stueckzahl and stueckzahl > 1 else None, nummer))

    def liste(self, art="", teil="", status="lager", monate=0, jahr=0, ohne_gewicht=False):
        sql, werte = "SELECT * FROM pakete WHERE status != 'entwurf'", []
        if ohne_gewicht:
            sql += " AND gewicht_g IS NULL"
        if status:
            sql += " AND status=?"
            werte.append(status)
        if art:
            sql += " AND art=?"
            werte.append(art)
        if teil:
            sql += " AND teil=?"
            werte.append(teil)
        if monate:
            sql += " AND datum <= ?"
            werte.append((self.uhr().date() - timedelta(days=int(monate) * 30)).isoformat())
        if jahr:
            sql += " AND substr(datum, 1, 4) = ?"
            werte.append(str(jahr))
        with self._verbindung() as v:
            return [dict(z) for z in v.execute(sql + " ORDER BY datum, id", werte)]

    def auswahl(self):
        """Werte für die Filter: alles, was im Datenbestand wirklich vorkommt."""
        with self._verbindung() as v:
            f = "FROM pakete WHERE status != 'entwurf' ORDER BY 1"
            return {
                "arten": [z[0] for z in v.execute(f"SELECT DISTINCT art {f}")],
                "teile": [z[0] for z in v.execute(f"SELECT DISTINCT teil {f}")],
                "jahre": [z[0] for z in v.execute(f"SELECT DISTINCT substr(datum,1,4) {f}")],
            }

    def haeufigkeit(self):
        """Wie oft Wildarten (erstes Wort, z. B. Reh statt Reh Bock) und Teilstücke vorkommen – für die Auswahl."""
        with self._verbindung() as v:
            arten, teile_ = {}, {}
            for art, teil, n in v.execute("SELECT art, teil, COUNT(*) FROM pakete WHERE status != 'entwurf' "
                                          "GROUP BY art, teil"):
                a = (art or "").split(" ")[0]
                if a:
                    arten[a] = arten.get(a, 0) + n
                if teil:
                    teile_[teil] = teile_.get(teil, 0) + n
            return {"arten": arten, "teile": teile_}

    def sicherung(self, ziel):
        q = sqlite3.connect(self.pfad)
        z = sqlite3.connect(str(ziel))
        try:
            with z:
                q.backup(z)
        finally:
            q.close()
            z.close()


class _Transaktion:
    """Hält jede Aktion in einer eigenen, sofort sperrenden Transaktion."""

    def __init__(self, verbindung):
        self.v = verbindung

    def __enter__(self):
        self.v.execute("BEGIN IMMEDIATE")
        return self.v

    def __exit__(self, typ, wert, spur):
        self.v.execute("ROLLBACK" if typ else "COMMIT")
        self.v.close()
        return False
