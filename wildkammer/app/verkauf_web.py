"""Seiten und Schnittstelle für Wurst, Kunden und Bestellungen."""
import os
import re
from flask import abort, jsonify, redirect, render_template_string, request, url_for

from db import Fehler, code
import druck
import erinnerung
import teile
import zahlen
from verkauf import GEMISCHT, KATEGORIEN, Verkauf, euro, wurst_code

FEHLERTEXT = {
    "wildart_fehlt": "Wildart fehlt",
    "teil_fehlt": "Teilstück fehlt",
    "gewicht_fehlt": "Für den Preis fehlt das Gewicht",
    "kein_kilopreis": "Kein Kilopreis hinterlegt",
    "gewicht_ungueltig": "Gewicht ungültig",
    "anzahl_ungueltig": "Anzahl ungültig",
    "stueckzahl_ungueltig": "Stückzahl ungültig",
    "monat_ungueltig": "Monat ungültig",
    "tag_ungueltig": "Tag ungültig",
    "jahr_ungueltig": "Jahr ungültig",
    "bestand_nicht_ausreichend": "Nicht genug frei im Lager",
    "kunde_unklar": "Kunde nicht eindeutig",
    "produkt_unklar": "Produkt nicht eindeutig",
    "produkt_unbekannt": "Produkt unbekannt",
    "betrag_zu_hoch": "Betrag ist höher als der offene Betrag",
    "betrag_ungueltig": "Betrag ungültig",
    "nichts_offen": "Es ist nichts mehr offen",
    "schon_ausgeliefert": "Schon ausgeliefert, Stornieren nicht möglich",
    "reservierung_unterschritten": "Der Bestand darf nicht unter die reservierte Menge fallen",
    "grund_fehlt": "Für eine Korrektur bitte einen Grund angeben",
    "menge_ungueltig": "Menge ungültig",
    "produkt_existiert": "Dieses Produkt gibt es schon",
    "preis_offen": "Für Fleisch ohne Kilopreis bitte den Betrag eingeben",
    "name_ungueltig": "Bitte einen Namen eingeben",
    "bestellung_nicht_offen": "Diese Bestellung ist nicht mehr offen",
    "rabatt_zu_hoch": "Der Rabatt ist höher als der Bestellwert",
    "position_unbekannt": "Position nicht gefunden",
    "nichts_gewaehlt": "Bitte etwas zum Zurückstellen auswählen",
    "datum_ungueltig": "Datum ungültig",
    "bestellung_leer": "Die Bestellung wäre leer. Bitte stattdessen stornieren",
    "bestellung_storniert": "Die Bestellung ist storniert",
    "teilweise_geliefert": "Es wurde schon ein Teil geliefert. Bitte erst die Lieferung zurücknehmen",
    "erst_stornieren": "Nur stornierte Bestellungen können gelöscht werden",
    "keine_vorbestellung": "Das ist keine Vorbestellung",
    "rohware_nicht_verkaeuflich": "Das ist Rohware für die Wurst, nicht verkäuflich (Hack verkaufen als Wildart Gemischt)",
    "tuete_unbekannt": "Tüte nicht gefunden",
    "gewicht_ungueltig": "Gewicht ungültig",
    "packung_unbekannt": "Packung nicht gefunden",
    "gleicher_kunde": "Bitte einen anderen Kunden wählen",
    "kunde_unbekannt": "Kunde unbekannt",
    "packung_unbekannt": "Diese Packung gibt es nicht",
    "packung_schon_raus": "Diese Packung wurde schon ausgebucht",
    "packung_nicht_raus": "Diese Packung ist noch im Lager",
    "charge_unbekannt": "Charge nicht gefunden",
    "name_fehlt": "Bitte einen Namen eingeben",
    "teil_ungueltig": "Bitte nur Buchstaben, Leerzeichen und Bindestrich verwenden (höchstens 30 Zeichen)",
    "teil_gibt_es": "Dieses Teilstück gibt es schon",
    "text_fehlt": "Bitte einen Text eingeben",
    "vorlage_unbekannt": "Kein gespeichertes Etikett mit diesem Namen",
    "vorlage_mehrdeutig": "Mehrere gespeicherte Etiketten passen – welches?",
    "passt_nicht": "Der Text passt nicht aufs Etikett – kürzer fassen oder 50 × 50 mm nehmen",
    "format_ungueltig": "Etikettgröße 50x30 oder 50x50",
    "text_zu_lang": "Der Text ist zu lang (höchstens 500 Zeichen)",
    "vormerkung_unbekannt": "Notiz nicht gefunden",
    "nichts_gewaehlt": "Bitte bei mindestens einem Produkt eine Anzahl wählen",
    "art_ungueltig": "Bitte Entnahme oder Zugang wählen",
    "kunde_hat_bestellungen": "Der Kunde hat Bestellungen. Bitte zusammenführen statt löschen",
}

# Stand 09.11.2026 aus der vollständigen Übersicht: (Kunde, Positionen, Rabatt in Cent, bezahlt in Cent, geliefert)


STIL_EXTRA = """
.raster { display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:12px; }
.form-zeile { display:flex; gap:10px; flex-wrap:wrap; align-items:end; }
.form-zeile label { flex:1; min-width:120px; }
.inline { display:inline; margin:0; }
button.klein { padding:6px 12px; min-height:36px; font-size:.9rem; }
.ok { color:var(--gut); font-weight:700; }
.reiter { display:flex; gap:8px; overflow-x:auto; margin:0 -16px 12px; padding:2px 16px; scrollbar-width:none; }
.reiter::-webkit-scrollbar { display:none; }
.reiter a { flex:none; min-height:38px; display:inline-flex; align-items:center; padding:0 16px; border-radius:999px; text-decoration:none; font-weight:600; font-size:.92rem;
  background:transparent; color:var(--text); border:1px solid var(--linie); }
.reiter a.an { background:var(--text); color:var(--grund); border-color:var(--text); }
.posten { margin:0; padding-left:18px; }
td.zahl, th.zahl { text-align:right; }
td.umbruch { white-space:normal; min-width:110px; }
.status { display:flex; flex-direction:column; gap:6px; align-items:flex-start; }
.status form { margin:0; }
.status button { min-width:92px; }
button svg { width:18px; height:18px; display:block; color:var(--warn); }
table.knapp th, table.knapp td { padding:7px 6px; }
label.haken { flex-direction:row; gap:10px; align-items:center; font-size:1rem; color:inherit; margin:6px 0; }
label.haken input { width:22px; height:22px; margin:0; flex:none; }
details.karte summary { cursor:pointer; }
.stepper { display:inline-flex; align-items:center; gap:6px; }
.stepper input { width:52px; height:44px; padding:0; text-align:center; font-size:1.1rem; font-weight:700;
  -moz-appearance:textfield; appearance:textfield; }
.stepper input::-webkit-outer-spin-button, .stepper input::-webkit-inner-spin-button { -webkit-appearance:none; margin:0; }
.stepper { background:var(--flaeche2); border-radius:14px; padding:2px; gap:0; }
.stepper input { background:transparent; border:0; font-family:var(--titel); }
button.st { width:44px; height:44px; padding:0; border-radius:12px; font-size:1.4rem; font-weight:600; line-height:1;
  display:inline-flex; align-items:center; justify-content:center; touch-action:manipulation; background:transparent; border-color:transparent; }
button.st.minus { color:var(--text); }
button.st.plus { color:var(--akzent); }
button.st:disabled { opacity:.25; }
.feld { display:flex; flex-direction:column; gap:3px; font-size:.85rem; color:var(--leise); }
.modus { display:flex; gap:0; margin:0 0 12px; border:1px solid var(--linie); border-radius:12px; overflow:hidden; }
.modus label { flex:1; flex-direction:row; justify-content:center; align-items:center; gap:0; padding:10px;
  font-size:1rem; font-weight:700; color:var(--text, inherit); cursor:pointer; }
.modus input { position:absolute; opacity:0; width:1px; height:1px; }
.modus label:has(input:checked).rot { background:var(--warn); color:var(--warn-text); }
.modus label:has(input:checked).gruen { background:var(--knopf); color:var(--knopf-text); }
.modus { border-radius:16px; background:var(--flaeche); }
tr.gruppe th { padding-top:18px; font-size:.8rem; color:var(--text); }
.karte.notiz { background:var(--gelb-hell); border-color:transparent; }
span.posten { display:block; font-size:.86rem; line-height:1.35; margin:2px 0; white-space:normal; }
tr.summe td { border-top:2px solid var(--linie); }
tr.weniger td { background:color-mix(in srgb, var(--warn) 10%, transparent); }
tr.gewaehlt td { background:color-mix(in srgb, var(--akzent) 12%, transparent); }
button.rot { background:var(--warn); border-color:var(--warn); color:var(--warn-text); }
"""

# Macht aus jedem <input data-stepper> ein Feld mit großem Minus (rot) und Plus (grün) für das Handy.
SKRIPT = """<script>
(function () {
  function grenze(i, w, d) { return i.getAttribute(w) === null || i.getAttribute(w) === "" ? d : Number(i.getAttribute(w)); }
  function knopf(text, klasse, schritt, i) {
    var b = document.createElement("button");
    b.type = "button"; b.className = "st " + klasse; b.textContent = text;
    b.setAttribute("aria-label", (schritt < 0 ? "weniger " : "mehr ") + (i.getAttribute("aria-label") || ""));
    b.addEventListener("click", function () {
      var v = parseInt(i.value || "0", 10) || 0;
      v = Math.min(grenze(i, "max", Infinity), Math.max(grenze(i, "min", 0), v + schritt));
      i.value = (v === 0 && i.hasAttribute("data-leer")) ? "" : v;
      i.dispatchEvent(new Event("input", { bubbles: true }));
    });
    return b;
  }
  function ruesten(i) {
    if (i.dataset.fertig) return; i.dataset.fertig = "1";
    var h = document.createElement("span"); h.className = "stepper";
    i.parentNode.insertBefore(h, i);
    var minus = knopf("\u2212", "minus", -1, i), plus = knopf("+", "plus", 1, i);
    h.appendChild(minus); h.appendChild(i); h.appendChild(plus);
    function pruefen() {
      var v = parseInt(i.value || "0", 10) || 0;
      minus.disabled = i.disabled || v <= grenze(i, "min", 0);
      plus.disabled = i.disabled || v >= grenze(i, "max", Infinity);
    }
    i.addEventListener("input", pruefen); i.addEventListener("grenze", pruefen); pruefen();
  }
  window.wkStepper = function () { document.querySelectorAll("input[data-stepper]").forEach(ruesten); };
  window.wkStepper();
})();
</script>"""

TEXT_STATUS = {"offen": "Offen", "ausgeliefert": "Ausgeliefert", "storniert": "Storniert", "zurueckgestellt": "Vorbestellt"}


_VORLAGEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")
_cache = {}


def vorlage_datei(name):
    """HTML-Vorlage aus templates/ als Text (für seite()); {% include %} darin findet Flask selbst."""
    if name not in _cache:
        with open(os.path.join(_VORLAGEN, name), encoding="utf-8") as f:
            _cache[name] = f.read()
    return _cache[name]


def kurz(b):
    """Knappe Fassung einer Bestellung, z. B. für Claude."""
    posten = [f"{z['menge']} × {z['produktname']}" for z in b["wurst"]]
    posten += [f"{f['art']} {f['teil']} ({f['code']}"
               + (f", {f['gewicht_g']} g" if f["gewicht_g"] else "") + ")" for f in b["fleisch"]]
    posten += [f"{w['menge']} × {w['art']} {w['teil']} (Vorbestellung, Tüte noch nicht zugeteilt)" for w in b.get("wunsch", [])]
    return {
        "bestellung_id": b["id"], "kunde": b["kunde"], "datum": b["datum"],
        "status": TEXT_STATUS.get(b["status"], b["status"]), "positionen": posten,
        "summe": euro(b["summe_cent"]) + (" (Fleischpreis teils offen)" if b["preis_offen"] else ""),
        "rabatt": euro(b["rabatt_cent"]) if b["rabatt_cent"] else "",
        "bezahlt": euro(b["bezahlt_cent"]), "offen": euro(b["offen_cent"]),
        "vollstaendig_bezahlt": b["bezahlt"], "ausgeliefert": b["status"] == "ausgeliefert",
        "paypal_link": b.get("paypal_link", ""),
    }


def registrieren(app, d, rahmen, ende, kontext):
    vk = Verkauf(d)
    app.config["VERKAUF"] = vk
    rahmen = rahmen.replace("<style>{{ stil|safe }}", "<style>{{ stil|safe }}" + STIL_EXTRA)

    def seite(vorlage, titel, **werte):
        meldung = request.args.get("m")
        fehler = request.args.get("f") == "1"
        return render_template_string(rahmen + vorlage + SKRIPT + ende, titel=titel, meldung=meldung, fehler=fehler,
                                      euro=euro, status_text=TEXT_STATUS, kategorien=KATEGORIEN, **kontext, **werte)

    def zurueck(ziel, meldung, fehler=False):
        return redirect(url_for(ziel[0], **ziel[1], m=meldung, **({"f": "1"} if fehler else {})), 303)

    def formular(ziel, aktion):
        """Führt eine Formularaktion aus und meldet Fehler verständlich auf der Seite."""
        try:
            text = aktion()
            return zurueck(ziel, text)
        except Fehler as f:
            info = f.info
            text = FEHLERTEXT.get(f.kennwort, f.kennwort)
            if "ware" in info:
                text += f": {info['ware']}" + (f" (frei: {info['frei']})" if "frei" in info else "")
            return zurueck(ziel, text + ".", True)

    # ======================= Seiten =======================

    # ======================= Seiten (je Bereich ein Modul) =======================
    from types import SimpleNamespace
    from verkauf_seiten import (api, auswertung, bestellungen, haltbarkeit, kunden, notizen, packliste, start, teile_seite,
                                wurst, wurstdetail)
    g = SimpleNamespace(app=app, d=d, vk=vk, kontext=kontext, seite=seite, zurueck=zurueck, formular=formular)
    for bereich in (wurst, notizen, packliste, bestellungen, wurstdetail, start, auswertung, teile_seite, kunden, haltbarkeit, api):
        bereich.registrieren(g)
