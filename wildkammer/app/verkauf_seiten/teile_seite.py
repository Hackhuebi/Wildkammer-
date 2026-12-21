"""Teilstücke."""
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

    def _teile_einspielen():
        """Sprachbefehle für eigene Teilstücke in Home Assistant aktualisieren. Gibt einen Hinweistext zurück."""
        import einspielen
        try:
            ergebnis = einspielen.einspielen(erzeugt={teile.DATEI: vk.teile_paket()}, nur_erzeugt=True,
                                             melden=lambda *a: None)
        except Exception as fehler:
            return f" Sprachbefehle nicht aktualisiert: {fehler}"
        return {"neu": " Sprachbefehl ist sofort aktiv.", "gleich": "",
                "zurueck": " Home Assistant hat die Sprachbefehle abgelehnt, es gilt die alte Fassung.",
                "aus": " (Sprachbefehle nur im Add-on)"}.get(ergebnis, "")

    @app.route("/teilstuecke", methods=["GET", "POST"])
    def teilstuecke():
        if request.method == "POST":
            f = request.form
            try:
                if f.get("aendern_id"):
                    vk.teilstueck_aendern(int(f["aendern_id"]), f.get("varianten"), f.get("zaehlbar") == "1")
                    return redirect(url_for("teilstuecke", m="Gespeichert." + _teile_einspielen()), 303)
                if f.get("fest"):
                    vk.fest_varianten_setzen(f["fest"], f.get("varianten"))
                    vk.fest_zaehlbar_setzen(f["fest"], f.get("zaehlbar") == "1")
                    return redirect(url_for("teilstuecke", m="Gespeichert." + _teile_einspielen()), 303)
                if f.get("zaehlbar_id"):
                    vk.teilstueck_zaehlbar(int(f["zaehlbar_id"]), f.get("an") == "1")
                    return redirect(url_for("teilstuecke", m="Gespeichert." + _teile_einspielen()), 303)
                if f.get("loeschen"):
                    vk.teilstueck_loeschen(int(f["loeschen"]))
                    return redirect(url_for("teilstuecke", m="Gelöscht." + _teile_einspielen()), 303)
                name = vk.teilstueck_anlegen(f.get("name"), f.get("varianten"), f.get("zaehlbar") == "1")
            except Fehler as e:
                return redirect(url_for("teilstuecke", m=FEHLERTEXT.get(e.kennwort, e.kennwort) + ".", f=1), 303)
            return redirect(url_for("teilstuecke", m=f"„{name}“ angelegt." + _teile_einspielen()), 303)
        eigene = vk.teilstuecke()
        fest = vk.fest_varianten()
        fest_z = vk.fest_zaehlbar()
        eingebaut = dict(teile.EINGEBAUT)
        alle = [dict(name=n, art="fest", varianten=", ".join(x for x in (
                    ", ".join(teile.woerter(n, eingebaut.get(n, ""))[1:]), fest.get(n, "")) if x),
                     extra=fest.get(n, ""), zaehlbar=n in fest_z, id=None) for n in teile.STANDARD]
        alle += [dict(name=x["name"], art="eigen", varianten=x["varianten"], extra=x["varianten"],
                      zaehlbar=bool(x["zaehlbar"]), id=x["id"]) for x in eigene]
        alle.sort(key=lambda x: x["name"].casefold())
        vorlage = vorlage_datei("verkauf/teile_seite_teilstuecke.html")
        return seite(vorlage, "Teilstücke", eigene=eigene, alle=alle)

    # ======================= Notizen =======================

