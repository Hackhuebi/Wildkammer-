"""Packliste, Kalender, Ausliefern."""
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

    def _packliste(ids):
        """Ausgewählte offene Bestellungen mit dem, was noch zu liefern ist, und die Gesamtmengen."""
        liste, wurst, fleisch = [], {}, {}
        for oid in ids:
            try:
                b = vk.bestellung(oid)
            except Fehler:
                continue
            if b["status"] != "offen":
                continue
            b["rest_wurst"] = [(z["produktname"], z["menge"] - z["ausgeliefert"]) for z in b["wurst"]
                               if z["menge"] > z["ausgeliefert"]]
            b["rest_fleisch"] = [f for f in b["fleisch"] if not f["ausgeliefert"]]
            for name, n in b["rest_wurst"]:
                wurst[name] = wurst.get(name, 0) + n
            for f in b["rest_fleisch"]:
                k = f"{f['art']} {f['teil']}"
                fleisch[k] = fleisch.get(k, 0) + 1
            liste.append(b)
        return liste, sorted(wurst.items()), sorted(fleisch.items())

    def _packtext(liste, wurst, fleisch):
        text = ["GESAMT"] + [f"{n} × {name}" for name, n in wurst] + [f"{n} Tüte(n) {name}" for name, n in fleisch]
        for b in liste:
            text += ["", f"{b['kunde']} (#{b['id']})"
                     + (f" – kassieren {euro(b['offen_cent'])}" if b["offen_cent"] else " – bezahlt")]
            text += [f"  {n} × {name}" for name, n in b["rest_wurst"]]
            text += [f"  {f['art']} {f['teil']} {f['code']}" for f in b["rest_fleisch"]]
        return "\n".join(text)

    def _gewaehlt():
        return [int(x) for x in request.values.getlist("b") if str(x).isdigit()]

    @app.post("/packliste/speichern")
    def packliste_speichern():
        ids = vk.packliste_setzen(_gewaehlt())
        if not ids:
            return redirect(url_for("packliste", neu=1, m="Bitte mindestens eine Bestellung wählen.", f=1), 303)
        return redirect(url_for("packliste", m="Packliste gespeichert. Sie steht jetzt auch auf „Heute“."), 303)

    @app.post("/packliste/leeren")
    def packliste_leeren():
        vk.packliste_setzen([])
        return redirect(url_for("packliste", neu=1, m="Packliste gelöscht."), 303)

    @app.get("/packliste")
    def packliste():
        ids = _gewaehlt()
        gespeichert = vk.packliste_ids()
        if not ids and not request.args.get("neu"):
            ids = gespeichert
        if not ids:
            vorlage = vorlage_datei("verkauf/packliste_auswahl.html")
            offen = vk.bestellungen("nicht_ausgeliefert")
            for b in offen:
                teile = [f"{z['menge'] - z['ausgeliefert']} × {z['produktname']}" for z in b["wurst"] if z["menge"] > z["ausgeliefert"]]
                teile += [f"{f['art']} {f['teil']}" for f in b["fleisch"] if not f["ausgeliefert"]]
                b["posten"] = ", ".join(teile)
            offen.sort(key=lambda b: b["kunde"].casefold())
            return seite(vorlage, "Packliste", offen=offen, gespeichert=gespeichert)
        liste, wurst, fleisch = _packliste(ids)
        vorlage = vorlage_datei("verkauf/packliste_packliste.html")
        return seite(vorlage, "Packliste", liste=liste, wurst=wurst, fleisch=fleisch, heute=vk._heute(),
                     gespeichert_ist=sorted(ids) == sorted(gespeichert),
                     packtext=_packtext(liste, wurst, fleisch))

    def _ics_text(t):
        return t.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")

    def _falten(zeile):
        """Kalenderzeilen dürfen höchstens 75 Byte lang sein."""
        teile, rest = [], zeile.encode("utf-8")
        while len(rest) > (75 if not teile else 74):
            n = 75 if not teile else 74
            while (rest[n] & 0xC0) == 0x80:  # kein UTF-8-Zeichen zerteilen
                n -= 1
            teile.append(rest[:n].decode("utf-8"))
            rest = rest[n:]
        teile.append(rest.decode("utf-8"))
        return "\r\n ".join(teile)

    @app.get("/packliste.ics")
    def packliste_ics():
        import re as _re
        from datetime import datetime, timedelta, timezone
        from flask import Response
        liste, wurst, fleisch = _packliste(_gewaehlt())
        datum, zeit = request.args.get("datum", ""), request.args.get("zeit", "17:00")
        if not _re.fullmatch(r"\d{4}-\d{2}-\d{2}", datum) or not _re.fullmatch(r"\d{2}:\d{2}", zeit):
            abort(400)
        try:
            dauer = max(15, min(600, int(request.args.get("dauer") or 60)))
            start = datetime.strptime(f"{datum} {zeit}", "%Y-%m-%d %H:%M")
        except ValueError:
            abort(400)
        ende = start + timedelta(minutes=dauer)
        text = _packtext(liste, wurst, fleisch).split("\n")
        kunden = ", ".join(b["kunde"] for b in liste)
        zeilen = [
            "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Wildkammer//Packliste//DE", "CALSCALE:GREGORIAN",
            "BEGIN:VEVENT",
            f"UID:packliste-{start:%Y%m%d%H%M}-{'-'.join(str(b['id']) for b in liste)}@wildkammer",
            f"DTSTAMP:{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}",
            f"DTSTART:{start:%Y%m%dT%H%M%S}", f"DTEND:{ende:%Y%m%dT%H%M%S}",
            "SUMMARY:" + _ics_text(f"Wurst ausliefern: {kunden}" if len(kunden) <= 60 else f"Wurst ausliefern ({len(liste)} Bestellungen)"),
            "DESCRIPTION:" + _ics_text("\n".join(text)),
            "END:VEVENT", "END:VCALENDAR",
        ]
        inhalt = "\r\n".join(_falten(z) for z in zeilen) + "\r\n"
        return Response(inhalt.encode("utf-8"), content_type="text/calendar; charset=utf-8",
                        headers={"Content-Disposition": f"attachment; filename=packliste-{datum}.ics"})

    @app.post("/packliste/ausliefern")
    def packliste_ausliefern():
        ids, ok, fehler = _gewaehlt(), 0, []
        for oid in ids:
            try:
                vk.ausliefern(oid)
                ok += 1
            except Fehler as e:
                fehler.append(f"#{oid}: {FEHLERTEXT.get(e.kennwort, e.kennwort)}")
        text = f"{ok} Bestellung{'en' if ok != 1 else ''} ausgeliefert." + (" " + "; ".join(fehler) + "." if fehler else "")
        return redirect(url_for("bestellungen", filter="alle", m=text, **({"f": "1"} if fehler else {})), 303)

    g._packliste = _packliste
