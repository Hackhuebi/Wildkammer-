"""Auswertung nach Zeitraum."""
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

    @app.get("/auswertung")
    def auswertung():
        from datetime import date, timedelta
        heute = d.uhr().date()
        monat1 = heute.replace(day=1)
        vormonat_ende = monat1 - timedelta(days=1)
        zeitraeume = [
            ("Dieser Monat", monat1, heute),
            ("Letzter Monat", vormonat_ende.replace(day=1), vormonat_ende),
            ("Dieses Jahr", heute.replace(month=1, day=1), heute),
            ("Letztes Jahr", date(heute.year - 1, 1, 1), date(heute.year - 1, 12, 31)),
            ("Alles", date(2000, 1, 1), heute),
        ]
        von = request.args.get("von") or monat1.isoformat()
        bis = request.args.get("bis") or heute.isoformat()
        produkt = request.args.get("produkt", "")
        try:
            a = vk.auswertung(von, bis, produkt)
        except Fehler:
            return redirect(url_for("auswertung", m="Datum ungültig.", f=1), 303)
        vorlage = vorlage_datei("verkauf/auswertung_auswertung.html")
        chargen = [c for c in vk.chargen() if (c["eingebucht"] or c["verkauft"] or c["kosten_cent"]) and (
            not produkt or c["kategorie"] == produkt or produkt == f"p:{c['produkt_id']}")]
        return seite(vorlage, "Auswertung", a=a, von=von, bis=bis, produkt=produkt, zeitraeume=zeitraeume,
                     chargen=chargen, zeige_produkt=True,
                     produkte=vk.produkte(nur_aktiv=False))

    # ======================= Teilstücke =======================

    @app.get("/auswertung/jahr")
    def jahresauswertung():
        from db import gewicht_text
        jagd = request.args.get("jagd") == "1"
        jahr = request.args.get("jahr") or str(d.uhr().year - (1 if jagd and d.uhr().month < 4 else 0))
        try:
            a = vk.jahresauswertung(jahr, jagd)
        except (Fehler, ValueError):
            return redirect(url_for("jahresauswertung", m="Jahr ungültig.", f=1), 303)
        jahre = vk.jahre()
        if str(a["jahr"]) not in jahre:
            jahre = sorted(jahre + [str(a["jahr"])], reverse=True)
        return seite(vorlage_datei("verkauf/auswertung_jahr.html"), f"Jahr {a['name']}", a=a, jahre=jahre,
                     kg=gewicht_text)

