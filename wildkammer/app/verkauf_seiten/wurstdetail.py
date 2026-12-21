"""Wurstpakete (QR), Wurstbuchungen, Produkt, Chargen, Preise."""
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

    @app.get("/w/<int:nummer>")
    def wurstpaket(nummer):
        w = vk.wurstpaket(nummer)
        if not w:
            abort(404)
        vorlage = vorlage_datei("verkauf/wurstdetail_wurstpaket.html")
        return seite(vorlage, wurst_code(nummer), w=w, pcode=wurst_code(nummer))

    @app.post("/w/<int:nummer>/drucken")
    def wurstpaket_drucken(nummer):
        ok = app.config.get("WURST_DRUCKEN", druck.wurst_drucken)(vk.wurst_etikett(nummer))
        return g._mit_meldung(url_for("wurstpaket", nummer=nummer),
                            "Gedruckt." if ok else "Der Drucker hat einen Fehler gemeldet.", not ok)

    @app.post("/w/<int:nummer>/aus")
    def wurstpaket_aus(nummer):
        return formular(("wurstpaket", {"nummer": nummer}),
                        lambda: (vk.wurstpaket_entnehmen(nummer, request.form.get("grund")), "Ausgebucht.")[1])

    @app.post("/w/<int:nummer>/zurueck")
    def wurstpaket_zurueck(nummer):
        return formular(("wurstpaket", {"nummer": nummer}),
                        lambda: (vk.wurstpaket_zurueck(nummer), "Wieder im Lager.")[1])

    @app.post("/wurst/aendern")
    def wurst_aendern_mehrere():
        f = request.form
        posten = {int(k[1:]): v.strip() for k, v in f.items() if k[:1] == "n" and k[1:].isdigit() and v.strip()}

        def tun():
            rein, raus = vk.wurst_aenderungen(posten, f.get("grund"))
            teile = ([f"{rein} eingebucht"] if rein else []) + ([f"{raus} entnommen"] if raus else [])
            return "Stück: " + ", ".join(teile) + "."
        return formular(("wurst", {}), tun)

    @app.post("/wurst/buchen")
    def wurst_buchen():
        f = request.form
        art = f.get("art")
        posten = {int(k[1:]): v.strip() for k, v in f.items() if k[:1] == "n" and k[1:].isdigit() and v.strip()}

        def tun():
            n = vk.wurst_buchen_mehrere(posten, art, f.get("grund"))
            return f"{n} {'Packung' if n == 1 else 'Packungen'} " + ("eingebucht." if art == "zugang" else "entnommen.")
        return formular(("wurst", {}), tun)

    @app.post("/wurst/entnahme")
    def wurst_entnahme():
        f = request.form

        def tun():
            try:
                pid = int(f.get("produkt", ""))
            except ValueError:
                raise Fehler("produkt_unbekannt")
            neu = vk.wurst_buchen(pid, f.get("menge"), "entnahme", f.get("grund"))
            return f"Entnommen. Neuer Bestand: {neu}."
        return formular(("wurst", {}), tun)

    @app.post("/wurst/<int:pid>/zugang")
    def wurst_zugang(pid):
        return formular(("wurst", {}), lambda: f"Neuer Bestand: {vk.wurst_buchen(pid, request.form.get('menge'), 'zugang')}.")



    @app.get("/wurst/<int:pid>")
    def wurst_produkt(pid):
        p = vk.produkt(pid)
        if not p:
            abort(404)
        vorlage = vorlage_datei("verkauf/wurstdetail_wurst_produkt.html")
        return seite(vorlage, p["name"], p=p, bewegungen=vk.bewegungen(pid, 50), chargen=vk.chargen(pid),
                     zeige_produkt=False, monat=f"{d.uhr():%m/%Y}")

    @app.post("/wurst/<int:pid>/charge")
    def charge_neu(pid):
        f = request.form
        return formular(("wurst_produkt", {"pid": pid}),
                        lambda: (vk.charge_neu(pid, f.get("name"), f.get("kosten")), "Neue Charge begonnen.")[1])

    @app.post("/wurst/<int:pid>/charge/<int:cid>")
    def charge_aendern(pid, cid):
        f = request.form
        return formular(("wurst_produkt", {"pid": pid}),
                        lambda: (vk.charge_aendern(cid, f.get("name"), f.get("kosten")), "Charge gespeichert.")[1])

    @app.post("/wurst/<int:pid>/aendern")
    def wurst_aendern(pid):
        f = request.form
        return formular(("wurst_produkt", {"pid": pid}), lambda: (vk.produkt_aendern(
            pid, f.get("name"), f.get("einheit"), f.get("preis"), f.get("aktiv") == "1", f.get("kategorie")),
            "Gespeichert.")[1])

    @app.post("/wurst/<int:pid>/korrektur")
    def wurst_korrektur(pid):
        f = request.form
        return formular(("wurst_produkt", {"pid": pid}),
                        lambda: f"Neuer Bestand: {vk.wurst_buchen(pid, f.get('menge'), 'korrektur', f.get('grund'))}.")

    @app.route("/preise", methods=["GET", "POST"])
    def preise():
        if request.method == "POST":
            f = request.form
            return formular(("preise", {}), lambda: (vk.fleischpreis_setzen(
                f.get("art"), f.get("teil"), f.get("preis")), "Kilopreis gespeichert.")[1])
        vorlage = vorlage_datei("verkauf/wurstdetail_preise.html")
        # Alles, was es schon gibt: feste Wildarten und Teilstücke, eigene Teilstücke, Bestand und vorhandene Preise
        preisliste = vk.fleischpreise()
        wahl = d.auswahl()
        # Preise gelten je Wildart, nicht je Bock/Bache/Frischling: nur die Grundart zur Auswahl.
        arten = ["Schwarzwild", "Reh", "Rotwild", "Damwild", GEMISCHT]
        for a in wahl["arten"] + [p["art"] for p in preisliste]:
            x = a.split(" ")[0]
            if x.lower() not in [y.lower() for y in arten]:
                arten.append(x)
        teilliste = list(teile.STANDARD) + [t["name"] for t in vk.teilstuecke()]
        for x in wahl["teile"] + [p["teil"] for p in preisliste]:
            if x.lower() not in [y.lower() for y in teilliste]:
                teilliste.append(x)
        wahl_art, wahl_teil = request.args.get("art", ""), request.args.get("teil", "")
        vorhanden = next((p for p in preisliste if p["art"].lower() == wahl_art.lower()
                          and p["teil"].lower() == wahl_teil.lower()), None)
        wahl_preis = f"{vorhanden['preis_kg_cent'] / 100:.2f}".replace(".", ",") if vorhanden else ""
        rang = {a.lower(): i for i, a in enumerate(arten)}
        preisliste.sort(key=lambda p: (rang.get(p["art"].split(" ")[0].lower(), 99), " " in p["art"], p["art"].lower(), p["teil"].lower()))
        return seite(vorlage, "Kilopreise", preise=preisliste, arten=arten, teile=teilliste,
                     wahl_art=next((a for a in arten if a.lower() == wahl_art.lower()), ""),
                     wahl_teil=next((x for x in teilliste if x.lower() == wahl_teil.lower()), ""), wahl_preis=wahl_preis)

