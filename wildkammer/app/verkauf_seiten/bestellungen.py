"""Bestellungen: Liste, neu, Detail, Aktionen."""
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


    @app.get("/bestellungen")
    def bestellungen():
        f = request.args.get("filter", "offen")
        if f not in ("offen", "unbezahlt", "nicht_ausgeliefert", "abgeschlossen", "vorbestellt", "alle"):
            f = "offen"
        vorlage = vorlage_datei("verkauf/bestellungen_bestellungen.html")
        def rang(b):
            # Oben: nur noch eins offen (geliefert, aber unbezahlt – oder bezahlt, aber nicht geliefert).
            # Dann: beides offen. Unten: erledigt und storniert. Innerhalb bleibt die bisherige Reihenfolge.
            if b["status"] == "storniert":
                return 3
            if b["status"] == "zurueckgestellt":
                return 2
            geliefert = b["status"] == "ausgeliefert"
            if geliefert != b["bezahlt"]:
                return 0
            return 2 if geliefert else 1
        liste = sorted(vk.bestellungen(f), key=rang)  # sorted ist stabil
        lieferbar = [b["id"] for b in vk.lieferbare_vorbestellungen()] if any(b["status"] == "zurueckgestellt" for b in liste) else []
        return seite(vorlage, "Bestellungen", anzahl_notizen=len(vk.vormerkungen()), u=vk.umsatz(), bestellungen=liste, filter=f,
                     lieferbar_ids=lieferbar, zus=vk.vorbestellungen_zusammen() if f == "vorbestellt" else None,
                     zurueck_zu=url_for("bestellungen", filter=f))

    @app.route("/bestellungen/neu", methods=["GET", "POST"])
    def bestellung_neu():
        if request.method == "POST":
            f = request.form
            positionen = []
            for p in vk.produkte():
                n = f.get(f"w{p['id']}", "").strip()
                if n and n != "0":
                    positionen.append({"produkt_id": p["id"], "menge": n})
            for schluessel, n in f.items():
                # Feldname "f:<Wildart>:<Teilstück>" bleibt stabil, auch wenn sich das Lager inzwischen ändert.
                if schluessel.startswith("f:") and n.strip() not in ("", "0") and schluessel.count(":") >= 2:
                    _, art, teil = schluessel.split(":", 2)
                    positionen.append({"wildart": art, "teil": teil, "menge": n.strip()})
            vorbestellung = f.get("vorbestellung") == "1"
            if vorbestellung:
                for i in range(3):
                    art, teil, n = (f.get(f"x_art{i}", "").strip(), f.get(f"x_teil{i}", "").strip(),
                                    f.get(f"x_menge{i}", "").strip())
                    if art and teil and n not in ("", "0"):
                        positionen.append({"wildart": art, "teil": teil, "menge": n})
            if not positionen:
                return zurueck(("bestellung_neu", {}), "Bitte mindestens eine Menge eingeben.", True)
            try:
                kid = f.get("kunde")
                if kid == "neu":
                    kid, _ = vk.kunde_anlegen(f.get("neuer_kunde"))
                b = vk.bestellung_anlegen(positionen, kunde_id=kid, vorbestellung=vorbestellung)
            except Fehler as e:
                text = FEHLERTEXT.get(e.kennwort, e.kennwort)
                if "ware" in e.info:
                    text += f": {e.info['ware']} (frei: {e.info.get('frei', '?')})"
                if e.kennwort == "bestand_nicht_ausreichend":
                    text += " Tipp: oben „Vorbestellung“ anhaken"
                return zurueck(("bestellung_neu", {}), text + ".", True)
            if vorbestellung:
                return redirect(url_for("bestellung", oid=b["id"], m="Als Vorbestellung gespeichert."), 303)
            return redirect(url_for("bestellung", oid=b["id"], m="Bestellung angelegt."), 303)
        vorlage = vorlage_datei("verkauf/bestellungen_bestellung_neu.html")
        try:
            vor = int(request.args.get("kunde", 0))
        except ValueError:
            vor = 0
        return seite(vorlage, "Neue Bestellung", kunden=vk.kunden(), produkte=vk.produkte(),
                     fleisch=vk.fleisch_frei(), vorauswahl=vor, **_fleischwahl())

    @app.get("/bestellungen/<int:oid>")
    def bestellung(oid):
        try:
            b = vk.bestellung(oid)
        except Fehler:
            abort(404)
        vorlage = vorlage_datei("verkauf/bestellungen_bestellung.html")
        geliefert_teil = b["status"] == "offen" and (any(z["ausgeliefert"] for z in b["wurst"])
                                                      or any(f["ausgeliefert"] for f in b["fleisch"]))
        paypal_name = vk.einstellung("paypal") or ""
        betrag = b["offen_cent"] if b["offen_cent"] > 0 and not b["preis_offen"] else 0
        link = (f"https://paypal.me/{paypal_name}" + (f"/{betrag // 100}.{betrag % 100:02d}EUR" if betrag else "")
                if paypal_name else "")
        vorname = b["kunde"].split(" ")[0]
        posten = ", ".join([f"{z['menge']}× {z['produktname']}" for z in b["wurst"]]
                           + [f"{f['art']} {f['teil']}" for f in b["fleisch"]]
                           + [f"{w['menge']}× {w['art']} {w['teil']}" for w in b.get("wunsch", [])])
        paypal_text = (f"Hallo {vorname}, für deine Bestellung ({posten}) sind noch {euro(betrag) if betrag else '… €'} offen. "
                       f"Du kannst gern per PayPal zahlen: {link} Danke!") if link else ""
        paypal_betrag = f"{betrag / 100:.2f}".replace(".", ",") if betrag else ""
        return seite(vorlage, f"Bestellung {oid}", b=b, geliefert_teil=geliefert_teil,
                     paypal_link=link, paypal_text=paypal_text, paypal_name=paypal_name, paypal_betrag=paypal_betrag, bedarf=(bed := _bedarf(b) if b["status"] == "zurueckgestellt" else []),
                     bedarf_ok=all(z["frei"] >= z["braucht"] for z in bed),
                     push=bool(vk.einstellung("erinnerung_ziel")),
                     produkte=vk.produkte() if b["status"] in ("offen", "zurueckgestellt") else [],
                     fleisch=vk.fleisch_frei() if b["status"] == "offen" else [],
                     **(_fleischwahl() if b["status"] == "zurueckgestellt" else {"arten": [], "teilliste": []}))

    def _fleischwahl():
        """Wildarten und Teilstücke für Fleischwünsche (Vorbestellungen)."""
        arten = ["Schwarzwild", "Reh", "Rotwild", "Damwild", GEMISCHT]
        for g in vk.fleisch_frei():
            if g["art"].split(" ")[0] not in arten:
                arten.append(g["art"].split(" ")[0])
        teilliste = list(dict.fromkeys(teile.STANDARD + [x["name"] for x in vk.teilstuecke()]))
        return {"arten": arten, "teilliste": teilliste}

    def _bedarf(b):
        """Was eine Vorbestellung braucht und was davon gerade frei ist."""
        frei_wurst = {p["id"]: p["frei"] for p in vk.produkte(nur_aktiv=False)}
        aus = [{"ware": f"{z['menge']}× {z['produktname']}", "braucht": z["menge"], "frei": max(frei_wurst.get(z["produkt_id"], 0), 0)}
               for z in b["wurst"]]
        tueten = vk.fleisch_frei()
        for w in b["wunsch"]:
            a, t_ = w["art"].casefold(), w["teil"].casefold()
            frei = sum(g["anzahl"] for g in tueten if g["teil"].casefold() == t_
                       and (g["art"].casefold() == a or g["art"].casefold().startswith(a + " ")))
            aus.append({"ware": f"{w['menge']}× {w['art']} {w['teil']}", "braucht": w["menge"], "frei": frei})
        return aus

    @app.post("/bestellungen/<int:oid>/zurueckstellen")
    def bestellung_zurueckstellen(oid):
        f = request.form
        if f.get("alles") == "1":
            return _aktion(oid, lambda: vk.zurueckstellen(oid), f"#{oid} zurückgestellt – die Ware ist wieder frei.")
        wurst = {int(k[1:]): n for k, n in f.items() if re.fullmatch(r"z\d+", k) and n.strip() not in ("", "0")}
        try:
            neu = vk.teil_zurueckstellen(oid, wurst, f.getlist("zf"))
        except Fehler as e:
            return _mit_meldung(url_for("bestellung", oid=oid), FEHLERTEXT.get(e.kennwort, e.kennwort) + ".", True)
        if neu["id"] == oid:
            return _mit_meldung(url_for("bestellung", oid=oid), f"#{oid} zurückgestellt – die Ware ist wieder frei.")
        return _mit_meldung(url_for("bestellung", oid=oid), f"Auswahl ist jetzt Vorbestellung #{neu['id']}, die Ware ist frei.")

    @app.post("/bestellungen/<int:oid>/aktivieren")
    def bestellung_aktivieren(oid):
        ziel = _ziel_nach(oid)
        try:
            b = vk.aktivieren(oid)
        except Fehler as e:
            text = FEHLERTEXT.get(e.kennwort, e.kennwort)
            if "ware" in e.info:
                text += f": {e.info['ware']} (frei: {e.info.get('frei', '?')})"
            return _mit_meldung(ziel, text + ".", True)
        return _mit_meldung(ziel, f"{b['kunde']}: umgewandelt – die Ware ist jetzt reserviert.")

    def _ziel_nach(oid):
        z = request.form.get("zurueck", "")
        # Nur eigene Seiten als Rücksprung zulassen.
        if z.startswith(request.script_root + "/") and "//" not in z and "\\" not in z:
            return z
        return url_for("bestellung", oid=oid)

    def _mit_meldung(adresse, text, fehler=False):
        trenn = "&" if "?" in adresse else "?"
        from urllib.parse import quote
        return redirect(f"{adresse}{trenn}m={quote(text)}" + ("&f=1" if fehler else ""), 303)

    def _aktion(oid, tun, ok_text):
        ziel = _ziel_nach(oid)
        try:
            tun()
            return _mit_meldung(ziel, ok_text)
        except Fehler as e:
            return _mit_meldung(ziel, FEHLERTEXT.get(e.kennwort, e.kennwort) + ".", True)

    @app.post("/bestellungen/<int:oid>/bezahlt")
    def bestellung_bezahlt(oid):
        f = request.form
        return _aktion(oid, lambda: vk.zahlung(oid, f.get("betrag") or None, f.get("methode", "")),
                       f"Zahlung für #{oid} gebucht.")

    @app.post("/bestellungen/<int:oid>/erhalten")
    def bestellung_erhalten(oid):
        f = request.form
        if f.get("art") == "teil":
            return _aktion(oid, lambda: vk.zahlung(oid, f.get("betrag"), f.get("methode", "")),
                           f"Teilzahlung für #{oid} gebucht.")
        return _aktion(oid, lambda: vk.bezahlt_mit(oid, f.get("betrag"), f.get("methode", "")),
                       f"#{oid} ist bezahlt.")

    @app.post("/bestellungen/<int:oid>/ausgeliefert")
    def bestellung_ausgeliefert(oid):
        return _aktion(oid, lambda: vk.ausliefern(oid), f"#{oid} ausgeliefert.")

    @app.post("/bestellungen/<int:oid>/rabatt")
    def bestellung_rabatt(oid):
        return _aktion(oid, lambda: vk.rabatt_setzen(oid, request.form.get("rabatt")), "Rabatt gespeichert.")

    @app.post("/bestellungen/<int:oid>/zahlung/<int:zid>/loeschen")
    def zahlung_loeschen(oid, zid):
        return _aktion(oid, lambda: vk.zahlung_loeschen(oid, zid), "Zahlung gelöscht.")

    @app.post("/bestellungen/<int:oid>/aendern")
    def bestellung_aendern(oid):
        f = request.form
        mengen = {}
        for schluessel, wert in f.items():
            if schluessel.startswith("m") and schluessel[1:].isdigit() and wert.strip() != "":
                mengen[int(schluessel[1:])] = wert.strip()
        neu = {}
        if f.get("neu_produkt") and f.get("neu_menge", "").strip():
            neu[int(f["neu_produkt"])] = f["neu_menge"].strip()
        fleisch_neu = []
        if f.get("neu_fleisch") and f.get("neu_tueten", "").strip() and ":" in f["neu_fleisch"]:
            art, teil = f["neu_fleisch"].split(":", 1)
            fleisch_neu.append((art, teil, f["neu_tueten"].strip()))
        weg = [int(x) for x in f.getlist("weg") if x.isdigit()]
        wunsch = {int(k[1:]): w.strip() for k, w in f.items() if k.startswith("u") and k[1:].isdigit() and w.strip() != ""}
        if f.get("x_art") and f.get("x_teil") and f.get("x_menge", "").strip() not in ("", "0"):
            fleisch_neu.append((f["x_art"], f["x_teil"], f["x_menge"].strip()))

        ziel = _ziel_nach(oid)
        try:
            vk.bestellung_aendern(oid, mengen, neu, weg, fleisch_neu, f.get("datum") or None, wunsch_mengen=wunsch)
        except Fehler as e:
            text = FEHLERTEXT.get(e.kennwort, e.kennwort)
            if "ware" in e.info:
                text += f": {e.info['ware']} (frei: {e.info.get('frei', '?')})"
            return _mit_meldung(ziel, text + ".", True)
        vor = vk.bestellung(oid)["status"] == "zurueckgestellt"
        return _mit_meldung(ziel, "Vorbestellung geändert." if vor else "Bestellung geändert.")

    @app.post("/bestellungen/<int:oid>/zuruecknehmen")
    def bestellung_zuruecknehmen(oid):
        return _aktion(oid, lambda: vk.lieferung_zuruecknehmen(oid), f"Lieferung von #{oid} zurückgenommen.")

    @app.post("/bestellungen/<int:oid>/frueher")
    def bestellung_frueher(oid):
        return _aktion(oid, lambda: vk.frueher_geliefert(oid), f"#{oid} als früher geliefert markiert.")

    @app.post("/bestellungen/<int:oid>/loeschen")
    def bestellung_loeschen(oid):
        try:
            vk.bestellung_loeschen(oid)
        except Fehler as e:
            return _mit_meldung(url_for("bestellung", oid=oid), FEHLERTEXT.get(e.kennwort, e.kennwort) + ".", True)
        return _mit_meldung(url_for("bestellungen", filter="alle"), f"#{oid} gelöscht.")

    @app.post("/bestellungen/<int:oid>/storno")
    def bestellung_storno(oid):
        return _aktion(oid, lambda: vk.stornieren(oid), f"#{oid} storniert.")

    # ======================= Schnittstelle für Home Assistant und Claude =======================

    g._mit_meldung = _mit_meldung
