"""Haltbarkeit im Frost: Ab wann eine Tüte verbraucht sein sollte.

Reihenfolge: eigenes Datum an der Tüte („verbrauchen bis“) → Monate fürs Teilstück → allgemeine Monate.
Gezählt wird ab dem Einpackdatum, in echten Kalendermonaten (15.01. + 6 Monate = 15.07.).
"""
import calendar
import json
import re
from datetime import date, timedelta

from db import Fehler

STANDARD_MONATE = 12
BALD_TAGE = 14          # so lange vorher steht eine Tüte als „bald fällig“ auf „Heute“


def plus_monate(tag, monate):
    tag = date.fromisoformat(tag[:10]) if isinstance(tag, str) else tag
    m = tag.month - 1 + monate
    jahr, monat = tag.year + m // 12, m % 12 + 1
    return date(jahr, monat, min(tag.day, calendar.monthrange(jahr, monat)[1]))


def teilname(teil):
    """„4x Schnitzel“ → „schnitzel“ (zum Nachschlagen der Monate je Teilstück)."""
    return re.sub(r"^\d+\s*x\s*", "", str(teil or "").strip(), flags=re.I).casefold()


class Haltbarkeit:
    def __init__(self, vk):
        self.vk = vk

    # ----- Einstellungen -----
    def monate(self):
        try:
            return max(1, int(self.vk.einstellung("haltbar_monate") or STANDARD_MONATE))
        except ValueError:
            return STANDARD_MONATE

    def _karte(self, schluessel):
        try:
            roh = json.loads(self.vk.einstellung(schluessel) or "{}")
        except ValueError:
            roh = {}
        return {k.casefold(): int(v) for k, v in roh.items() if str(v).isdigit() and int(v) > 0}

    def je_teil(self):
        return self._karte("haltbar_teile")

    def je_art(self):
        return self._karte("haltbar_arten")

    @staticmethod
    def _sauber(werte, wo):
        aus = {}
        for name, wert in werte.items():
            wert = str(wert or "").strip()
            if not wert:
                continue
            if not wert.isdigit() or not 1 <= int(wert) <= 60:
                raise Fehler("monate_ungueltig", teil=name, hinweis="1 bis 60 Monate")
            aus[name] = int(wert)
        return aus

    def setzen(self, monate, je_teil, je_art=None):
        if not 1 <= int(monate) <= 60:
            raise Fehler("monate_ungueltig", hinweis="1 bis 60 Monate")
        teile_ = self._sauber(je_teil, "teil")
        arten = self._sauber(je_art or {}, "art")
        self.vk.einstellung_setzen("haltbar_monate", int(monate))
        self.vk.einstellung_setzen("haltbar_teile", json.dumps(teile_, ensure_ascii=False))
        self.vk.einstellung_setzen("haltbar_arten", json.dumps(arten, ensure_ascii=False))

    def push(self):
        return self.vk.einstellung("haltbar_push") != "aus"

    # ----- Rechnen -----
    def regeln(self):
        return self.monate(), self.je_teil(), self.je_art()

    def faellig(self, p, regeln=None):
        """(Datum, Herkunft, Monate) – Herkunft: tuete, teil, art oder allgemein.
        Reihenfolge: eigenes Datum der Tüte → Teilstück → Wildart → allgemein."""
        if p.get("verbrauchen_bis"):
            return date.fromisoformat(p["verbrauchen_bis"]), "tuete", None
        monate, je_teil, je_art = regeln or self.regeln()
        n = je_teil.get(teilname(p.get("teil")))
        if n:
            return plus_monate(p["datum"], n), "teil", n
        n = je_art.get(str(p.get("art") or "").strip().casefold())
        if n:
            return plus_monate(p["datum"], n), "art", n
        return plus_monate(p["datum"], monate), "allgemein", monate

    def info(self, p, heute):
        tag, herkunft, n = self.faellig(p)
        return {"bis": tag.isoformat(), "herkunft": herkunft, "monate": n, "tage": (tag - heute).days}

    def _mit(self, p, heute, regeln):
        tag, herkunft, n = self.faellig(p, regeln)
        return dict(p, bis=tag.isoformat(), herkunft=herkunft, monate=n, tage=(tag - heute).days)

    def lager(self, heute, bald_tage=BALD_TAGE):
        """Alle Tüten im Lager mit Fälligkeit; zurück: (abgelaufen, bald) jeweils älteste zuerst."""
        r = self.regeln()
        alle = [self._mit(p, heute, r) for p in self.vk.d.liste(status="lager")]
        schluessel = lambda e: (e["bis"], e["id"])  # noqa: E731
        abgelaufen = sorted((e for e in alle if e["tage"] <= 0), key=schluessel)
        bald = sorted((e for e in alle if 0 < e["tage"] <= bald_tage), key=schluessel)
        return abgelaufen, bald

    def uebersicht(self, heute):
        """Alle Tüten im Lager nach Fälligkeit, früheste zuerst, in Gruppen:
        faellig (heute oder früher), bald (≤ 14 Tage), monate (≤ 3 Monate), spaeter."""
        r = self.regeln()
        gruppen = {"faellig": [], "bald": [], "monate": [], "spaeter": []}
        for p in self.vk.d.liste(status="lager"):
            e = self._mit(p, heute, r)
            t = e["tage"]
            gruppen["faellig" if t <= 0 else "bald" if t <= BALD_TAGE else "monate" if t <= 92 else "spaeter"].append(e)
        for liste in gruppen.values():
            liste.sort(key=lambda e: (e["bis"], e["id"]))
        return gruppen

    def markierung(self, pakete, heute):
        """Für Listen: {id: ('abgelaufen'|'bald', bis)} nur für Tüten im Lager, die es betrifft."""
        r = self.regeln()
        aus = {}
        for p in pakete:
            if p.get("status") != "lager":
                continue
            tag, _, _ = self.faellig(p, r)
            if tag <= heute:
                aus[p["id"]] = ("abgelaufen", tag.isoformat())
            elif tag <= heute + timedelta(days=BALD_TAGE):
                aus[p["id"]] = ("bald", tag.isoformat())
        return aus


def buendeln(liste):
    """Gleiche Tüten (Wildart, Teilstück, Fälligkeit, Herkunft) zu einer Zeile zusammenfassen."""
    aus, index = [], {}
    for p in liste:
        k = (p["art"], p["teil"], p["bis"], p["herkunft"])
        if k in index:
            aus[index[k]]["tueten"].append(p)
        else:
            index[k] = len(aus)
            aus.append(dict(p, tueten=[p]))
    return aus


def nachricht(tueten):
    """Text für die Handy-Nachricht."""
    zeilen = [f"{p['art']} {p['teil']} (eingepackt {date.fromisoformat(p['datum'][:10]):%d.%m.%Y})" for p in tueten[:8]]
    if len(tueten) > 8:
        zeilen.append(f"… und {len(tueten) - 8} weitere")
    return "\n".join(zeilen)
