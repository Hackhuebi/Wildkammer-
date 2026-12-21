"""Kunden."""
import re
from flask import abort, jsonify, redirect, render_template_string, request, url_for

from db import Fehler, code
import druck
import erinnerung
import teile
import zahlen
from verkauf import GEMISCHT, KATEGORIEN, Verkauf, euro, wurst_code
from verkauf_web import FEHLERTEXT, TEXT_STATUS, kurz, vorlage_datei  # noqa: F401


def registrieren(g):
    app, d, vk, kontext = g.app, g.d, g.vk, g.kontext  # noqa: F841
    seite, zurueck, formular = g.seite, g.zurueck, g.formular  # noqa: F841

    @app.get("/kunden")
    def kunden():
        vorlage = vorlage_datei("verkauf/kunden_kunden.html")
        return seite(vorlage, "Kunden", kunden=vk.kunden())

    @app.post("/kunden/neu")
    def kunde_neu():
        f = request.form

        def anlegen():
            kid, neu = vk.kunde_anlegen(f.get("name"), f.get("telefon"))
            return "Kunde angelegt." if neu else "Diesen Kunden gibt es schon."
        return formular(("kunden", {}), anlegen)

    @app.route("/kunden/<int:kid>", methods=["GET", "POST"])
    def kunde(kid):
        k = vk.kunde(kid)
        if not k:
            abort(404)
        if request.method == "POST":
            f = request.form
            return formular(("kunde", {"kid": kid}), lambda: (vk.kunde_aendern(
                kid, f.get("name"), f.get("telefon"), f.get("email"), f.get("adresse"), f.get("notiz")),
                "Gespeichert.")[1])
        vorlage = vorlage_datei("verkauf/kunden_kunde.html")
        return seite(vorlage, k["name"], k=k,
                     bestellungen=vk.bestellungen("alle", kid), zurueck_zu=url_for("kunde", kid=kid),
                     lieferbar_ids=[b["id"] for b in vk.lieferbare_vorbestellungen()],
                     andere=[a for a in vk.kunden() if a["id"] != kid],
                     notizen=vk.vormerkungen(kunde_id=kid), notiz_zurueck=f"kunde:{kid}",
                     h=vk.kunden_historie(kid))

    @app.post("/kunden/<int:kid>/zusammenfuehren")
    def kunde_zusammenfuehren(kid):
        try:
            nach = int(request.form.get("nach", 0))
            vk.kunden_zusammenfuehren(kid, nach)
        except ValueError:
            return zurueck(("kunde", {"kid": kid}), "Bitte einen Kunden wählen.", True)
        except Fehler as e:
            return zurueck(("kunde", {"kid": kid}), FEHLERTEXT.get(e.kennwort, e.kennwort) + ".", True)
        return zurueck(("kunde", {"kid": nach}), "Kunden zusammengeführt.")

    @app.post("/kunden/<int:kid>/loeschen")
    def kunde_loeschen(kid):
        try:
            vk.kunde_loeschen(kid)
        except Fehler as e:
            return zurueck(("kunde", {"kid": kid}), FEHLERTEXT.get(e.kennwort, e.kennwort) + ".", True)
        return zurueck(("kunden", {}), "Kunde gelöscht.")

