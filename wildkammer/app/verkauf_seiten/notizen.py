"""Notizen/Vormerkungen."""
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


    @app.get("/notizen")
    def notizen():
        vorlage = vorlage_datei("verkauf/notizen_notizen.html")
        return seite(vorlage, "Notizen", notizen=vk.vormerkungen(), erledigt=vk.vormerkungen(offen=False, anzahl=20),
                     kunden=vk.kunden())

    @app.post("/notizen/neu")
    def notiz_neu():
        f = request.form

        def tun():
            kid = f.get("kunde") or None
            if kid == "neu":
                kid, _ = vk.kunde_anlegen(f.get("neuer_kunde"))
            vk.vormerkung_anlegen(f.get("text"), kunde_id=kid)
            return "Notiz gespeichert."
        return formular(("notizen", {}), tun)

    @app.post("/notizen/<int:vid>/erledigt")
    def notiz_erledigt(vid):
        try:
            vk.vormerkung_erledigen(vid)
        except Fehler:
            pass
        ziel = request.form.get("zurueck", "")
        if ziel == "heute":
            return redirect(url_for("heute", m="Notiz erledigt."), 303)
        if ziel.startswith("kunde:") and ziel[6:].isdigit():
            return redirect(url_for("kunde", kid=int(ziel[6:]), m="Notiz erledigt."), 303)
        return redirect(url_for("notizen", m="Erledigt."), 303)

    @app.post("/notizen/<int:vid>/loeschen")
    def notiz_loeschen(vid):
        vk.vormerkung_loeschen(vid)
        return redirect(url_for("notizen", m="Gelöscht."), 303)

    # ======================= Packliste =======================

