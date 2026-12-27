"""Haltbarkeit im Frost: allgemeine Monate, Monate je Teilstück, Liste der fälligen Tüten."""
from flask import redirect, request, url_for

import haltbar
import teile
from db import Fehler
from verkauf_web import vorlage_datei


def registrieren(g):
    app, d, vk, seite = g.app, g.d, g.vk, g.seite

    def _teilnamen():
        namen = list(teile.STANDARD) + [t["name"] for t in vk.teilstuecke()]
        return sorted(set(namen), key=str.casefold)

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
            try:
                h.setzen(monate, je_teil)
            except Fehler as fe:
                wo = f" bei {fe.info['teil']}" if fe.info.get("teil") else ""
                return redirect(url_for("haltbarkeit", m=f"Bitte 1 bis 60 Monate eingeben{wo}.", f=1, einstellungen=1), 303)
            vk.einstellung_setzen("haltbar_push", "an" if f.get("push") == "1" else "aus")
            return redirect(url_for("haltbarkeit", m="Gespeichert.", einstellungen=1), 303)
        heute = d.uhr().date()
        gruppen = h.uebersicht(heute)
        je = h.je_teil()
        teil_liste = [dict(name=n, monate=je.get(n.casefold(), "")) for n in _teilnamen()]
        return seite(vorlage_datei("verkauf/haltbarkeit.html"), "Haltbarkeit", monate=h.monate(), teile=teil_liste,
                     push=h.push(), ziel=vk.einstellung("erinnerung_ziel"), uhrzeit=vk.einstellung("erinnerung_uhrzeit"),
                     g=gruppen, bald_tage=haltbar.BALD_TAGE, einstellungen_offen=request.args.get("einstellungen") == "1")
