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

    def je_teil(self):
        try:
            roh = json.loads(self.vk.einstellung("haltbar_teile") or "{}")
        except ValueError:
            roh = {}
        return {k.casefold(): int(v) for k, v in roh.items() if str(v).isdigit() and int(v) > 0}

    def setzen(self, monate, je_teil):
        if not 1 <= int(monate) <= 60:
            raise Fehler("monate_ungueltig", hinweis="1 bis 60 Monate")
        sauber = {}
        for name, wert in je_teil.items():
            wert = str(wert or "").strip()
            if not wert:
                continue
            if not wert.isdigit() or not 1 <= int(wert) <= 60:
                raise Fehler("monate_ungueltig", teil=name, hinweis="1 bis 60 Monate")
            sauber[name] = int(wert)
        self.vk.einstellung_setzen("haltbar_monate", int(monate))
        self.vk.einstellung_setzen("haltbar_teile", json.dumps(sauber, ensure_ascii=False))

    def push(self):
        return self.vk.einstellung("haltbar_push") != "aus"

    # ----- Rechnen -----
    def faellig(self, p, monate=None, je_teil=None):
        """(Datum, Herkunft) – Herkunft: tuete, teil oder allgemein."""
        if p.get("verbrauchen_bis"):
            return date.fromisoformat(p["verbrauchen_bis"]), "tuete"
        monate = self.monate() if monate is None else monate
        je_teil = self.je_teil() if je_teil is None else je_teil
        eigen = je_teil.get(teilname(p.get("teil")))
        return plus_monate(p["datum"], eigen or monate), ("teil" if eigen else "allgemein")

    def info(self, p, heute):
        monate, je_teil = self.monate(), self.je_teil()
        tag, herkunft = self.faellig(p, monate, je_teil)
        n = je_teil.get(teilname(p.get("teil"))) if herkunft == "teil" else monate
        return {"bis": tag.isoformat(), "herkunft": herkunft, "monate": n, "tage": (tag - heute).days}

    def lager(self, heute, bald_tage=BALD_TAGE):
        """Alle Tüten im Lager mit Fälligkeit; zurück: (abgelaufen, bald) jeweils älteste zuerst."""
        monate, je_teil = self.monate(), self.je_teil()
        abgelaufen, bald = [], []
        for p in self.vk.d.liste(status="lager"):
            tag, herkunft = self.faellig(p, monate, je_teil)
            eintrag = dict(p, bis=tag.isoformat(), herkunft=herkunft, tage=(tag - heute).days)
            if tag <= heute:
                abgelaufen.append(eintrag)
            elif tag <= heute + timedelta(days=bald_tage):
                bald.append(eintrag)
        schluessel = lambda e: (e["bis"], e["id"])  # noqa: E731
        return sorted(abgelaufen, key=schluessel), sorted(bald, key=schluessel)

    def uebersicht(self, heute):
        """Alle Tüten im Lager nach Fälligkeit, früheste zuerst, in Gruppen:
        faellig (heute oder früher), bald (≤ 14 Tage), monate (≤ 3 Monate), spaeter."""
        monate, je_teil = self.monate(), self.je_teil()
        gruppen = {"faellig": [], "bald": [], "monate": [], "spaeter": []}
        for p in self.vk.d.liste(status="lager"):
            tag, herkunft = self.faellig(p, monate, je_teil)
            tage = (tag - heute).days
            e = dict(p, bis=tag.isoformat(), herkunft=herkunft, tage=tage)
            gruppen["faellig" if tage <= 0 else "bald" if tage <= BALD_TAGE else "monate" if tage <= 92 else "spaeter"].append(e)
        for liste in gruppen.values():
            liste.sort(key=lambda e: (e["bis"], e["id"]))
        return gruppen

    def markierung(self, pakete, heute):
        """Für Listen: {id: ('abgelaufen'|'bald', bis)} nur für Tüten im Lager, die es betrifft."""
        monate, je_teil = self.monate(), self.je_teil()
        aus = {}
        for p in pakete:
            if p.get("status") != "lager":
                continue
            tag, _ = self.faellig(p, monate, je_teil)
            if tag <= heute:
                aus[p["id"]] = ("abgelaufen", tag.isoformat())
            elif tag <= heute + timedelta(days=BALD_TAGE):
                aus[p["id"]] = ("bald", tag.isoformat())
        return aus


def nachricht(tueten):
    """Text für die Handy-Nachricht."""
    zeilen = [f"{p['art']} {p['teil']} (eingepackt {date.fromisoformat(p['datum'][:10]):%d.%m.%Y})" for p in tueten[:8]]
    if len(tueten) > 8:
        zeilen.append(f"… und {len(tueten) - 8} weitere")
    return "\n".join(zeilen)
