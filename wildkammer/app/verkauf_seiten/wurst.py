"""Wurst- und Honigliste, neues Produkt."""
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

    @app.get("/wurst")
    def wurst():
        vorlage = vorlage_datei("verkauf/wurst_wurst.html")
        produkte = vk.produkte()
        gesamt = sum(max(p["bestand"], 0) * p["preis_cent"] for p in produkte)
        bestellt = sum(max(min(p["reserviert"], p["bestand"]), 0) * p["preis_cent"] for p in produkte)
        gruppen = {}
        for p in produkte:
            g = gruppen.setdefault(p["kategorie"], {"stueck": 0, "gesamt": 0})
            g["stueck"] += max(p["bestand"], 0)
            g["gesamt"] += max(p["bestand"], 0) * p["preis_cent"]
        lagerwert = {"stueck": sum(max(p["bestand"], 0) for p in produkte), "gesamt": gesamt,
                     "bestellt": bestellt, "frei": gesamt - bestellt, "gruppen": gruppen}
        return seite(vorlage, "Lager", produkte=produkte, bewegungen=vk.bewegungen(anzahl=20), lagerwert=lagerwert)

    @app.post("/wurst/neu")
    def wurst_neu():
        f = request.form
        return formular(("wurst", {}), lambda: (vk.produkt_anlegen(f.get("name"), f.get("einheit"), f.get("preis"), f.get("kategorie", "wurst")),
                                                "Produkt angelegt.")[1])

    # ======================= Heute =======================
    KNAPP = 5  # ab weniger freien Packungen oder Gläsern gilt eine Ware als knapp

    @app.after_request
    def _vorbestellungen_nach_zugang(antwort):
        # Nach jeder Änderung (auch per Sprache/Claude, die laufen über die API) schauen, ob Vorbestellungen jetzt passen
        if request.method == "POST" and not app.config.get("VORBESTELLUNG_AUS"):
            try:
                erinnerung.vorbestellungen(vk)
            except Exception as fehler:
                print("Wildkammer: Vorbestellungen prüfen fehlgeschlagen:", fehler)
        return antwort

    g.KNAPP = KNAPP
