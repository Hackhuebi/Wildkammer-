"""Haltbarkeit im Frost: allgemeine Monate, Monate je Teilstück, Liste der fälligen Tüten."""
import re

from flask import redirect, request, url_for

import haltbar
import teile
from db import Fehler
from verkauf_web import vorlage_datei


def registrieren(g):
    app, d, vk, seite = g.app, g.d, g.vk, g.seite

    def _im_lager():
        return d.liste(status="lager")

    def _teilnamen(lager=None):
        """Standard, eigene Teilstücke und alles, was tatsächlich im Lager liegt (auch frei getippt, z. B. Lachs)."""
        lager = _im_lager() if lager is None else lager
        namen = list(teile.STANDARD) + [t["name"] for t in vk.teilstuecke()]
        namen += [re.sub(r"^\d+\s*x\s*", "", p["teil"], flags=re.I).strip() for p in lager if p.get("teil")]
        eindeutig = {}
        for n in namen:
            eindeutig.setdefault(n.casefold(), n)
        return sorted(eindeutig.values(), key=str.casefold)

    def _artnamen(lager=None):
        lager = _im_lager() if lager is None else lager
        namen = ["Schwarzwild", "Reh", "Rotwild", "Damwild"] + [p["art"].strip() for p in lager if p.get("art")]
        eindeutig = {}
        for n in namen:
            eindeutig.setdefault(n.casefold(), n)
        return sorted(eindeutig.values(), key=str.casefold)

    @app.route("/haltbarkeit", methods=["GET", "POST"])
    def haltbarkeit():
        h = haltbar.Haltbarkeit(vk)
        if request.method == "POST":
            f = request.form
            try:
                monate = int(f.get("monate") or 0)
            except ValueError:
                monate = 0
            je_teil = {n: f.get(f"teil_{i}", "") for i, n in enumerate(_teilnamen())}
            je_art = {n: f.get(f"art_{i}", "") for i, n in enumerate(_artnamen())}
            try:
                h.setzen(monate, je_teil, je_art)
            except Fehler as fe:
                wo = f" bei {fe.info['teil']}" if fe.info.get("teil") else ""
                return redirect(url_for("haltbarkeit", m=f"Bitte 1 bis 60 Monate eingeben{wo}.", f=1, einstellungen=1), 303)
            vk.einstellung_setzen("haltbar_push", "an" if f.get("push") == "1" else "aus")
            return redirect(url_for("haltbarkeit", m="Gespeichert.", einstellungen=1), 303)
        heute = d.uhr().date()
        gruppen = h.uebersicht(heute)
        lager = _im_lager()
        je, je_a = h.je_teil(), h.je_art()
        teil_liste = [dict(name=n, monate=je.get(n.casefold(), "")) for n in _teilnamen(lager)]
        art_liste = [dict(name=n, monate=je_a.get(n.casefold(), "")) for n in _artnamen(lager)]
        buendel = {k: haltbar.buendeln(v) for k, v in gruppen.items()}
        return seite(vorlage_datei("verkauf/haltbarkeit.html"), "Haltbarkeit", monate=h.monate(), teile=teil_liste,
                     arten=art_liste, b=buendel,
                     push=h.push(), ziel=vk.einstellung("erinnerung_ziel"), uhrzeit=vk.einstellung("erinnerung_uhrzeit"),
                     g=gruppen, bald_tage=haltbar.BALD_TAGE, einstellungen_offen=request.args.get("einstellungen") == "1")
