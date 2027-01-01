"""Schnittstelle /api/verkauf für Home Assistant und Claude."""
import re
from flask import abort, jsonify, redirect, render_template_string, request, url_for

from db import Fehler, code
import druck
import erinnerung
import etikett_hand
import textetikett
import haltbar
import teile
import zahlen
from verkauf import GEMISCHT, KATEGORIEN, Verkauf, euro, ist_rohware, wurst_code
from verkauf_web import FEHLERTEXT, TEXT_STATUS, kurz  # noqa: F401


def registrieren(g):
    app, d, vk, kontext = g.app, g.d, g.vk, g.kontext  # noqa: F841
    seite, zurueck, formular = g.seite, g.zurueck, g.formular  # noqa: F841

    def daten():
        d2 = request.get_json(silent=True)
        return d2 if isinstance(d2, dict) else {}

    def bestellnummer(x):
        try:
            return int(str(x.get("bestellung_id", "")).lstrip("#"))
        except ValueError:
            raise Fehler("bestellung_unbekannt")

    def bestand_api(x):
        suche = str(x.get("suche") or "").strip().casefold()
        wurst = [{"produkt": p["name"], "art": KATEGORIEN[p["kategorie"]], "frei": p["frei"], "reserviert": p["reserviert"], "fuer_mich": p["eigen"],
                  "preis": euro(p["preis_cent"]), "einheit": p["einheit"]} for p in vk.produkte()]
        fleisch = [{"wildart": g["art"], "teil": g["teil"], "freie_tueten": g["anzahl"],
                    "kg_gewogen": round(g["gramm"] / 1000, 2), "gewogene_tueten": g["gewogen"],
                    "aelteste_vom": g["aelteste"]} for g in vk.fleisch_frei()]
        # Rohware (z. B. Reh-Hack für die Wurst) ist nicht bestellbar, steht aber mit Gewicht dabei.
        rohware = [{"wildart": g["art"], "teil": g["teil"], "tueten": g["anzahl"],
                    "kg_gewogen": round(g["gramm"] / 1000, 2), "gewogene_tueten": g["gewogen"],
                    "ungewogene_tueten": g["anzahl"] - g["gewogen"], "aelteste_vom": g["aelteste"]} for g in vk.rohware()]
        if suche:
            wurst = [w for w in wurst if suche in w["produkt"].casefold()]
            fleisch = [f for f in fleisch if suche in f"{f['wildart']} {f['teil']}".casefold()]
            rohware = [f for f in rohware if suche in f"{f['wildart']} {f['teil']}".casefold()]
        return {"wurst": wurst, "fleisch": fleisch, "rohware_nicht_verkaeuflich": rohware}

    def nachdrucken_api(x):
        """Etikett einer vorhandenen Tüte (W-…) oder Wurstpackung (P-…) noch einmal drucken, gleiche Nummer."""
        roh = str(x.get("nummer") or x.get("tuete") or "").strip().upper().lstrip("#")
        m = re.fullmatch(r"([WP])?-?\s*0*(\d{1,9})", roh)
        if not m:
            raise Fehler("tuete_unbekannt", hinweis="Nummer vom Etikett, z. B. W-000123 oder P-000045")
        art, nummer = m.group(1) or "W", int(m.group(2))
        if art == "P":
            ok = app.config.get("WURST_DRUCKEN", druck.wurst_drucken)(vk.wurst_etikett(nummer))
            return {"gedruckt": ok, "etikett": wurst_code(nummer)}
        p = d.paket(nummer)
        if not p or p["status"] in ("entwurf", "storniert"):
            raise Fehler("tuete_unbekannt", tuete=code(nummer))
        ok = app.config.get("DRUCKEN", druck.drucken)(d.etikett(nummer))
        return {"gedruckt": ok, "etikett": code(nummer), "wildart": p["art"], "teil": p["teil"]}

    def gewicht_api(x):
        """Gewicht einer Tüte nachtragen oder ändern. Ohne Nummer: die zuletzt gedruckte Tüte."""
        roh = str(x.get("tuete") or "").strip().upper().removeprefix("W-").removeprefix("W").lstrip("#").strip()
        if roh:
            try:
                nummer = int(roh)
            except ValueError:
                raise Fehler("tuete_unbekannt", hinweis="Nummer vom Etikett, z. B. W-000123 oder 123")
        else:
            nummer = int(d.letztes()["nummer"])
        p = d.paket(nummer)
        if not p or p["status"] in ("entwurf", "storniert"):
            raise Fehler("tuete_unbekannt", tuete=code(nummer))
        try:
            gramm = zahlen.gewicht(x.get("gewicht"))
        except ValueError:
            gramm = None
        if not gramm or not 0 < gramm <= 50000:
            raise Fehler("gewicht_ungueltig", hinweis="z. B. 5,2 kg oder 800 g")
        d.gewicht(nummer, gramm)
        return {"tuete": code(nummer), "wildart": p["art"], "teil": p["teil"], "gewicht_g": gramm,
                "vorher_g": p["gewicht_g"], "im_lager": p["status"] == "lager"}

    def bestellung_api(x):
        vor = str(x.get("vorbestellung", "")).lower() in ("true", "1", "ja", "on")
        b = vk.bestellung_anlegen(x.get("positionen"), kunde_id=x.get("kunde_id"), kunde=x.get("kunde"),
                                  notiz=x.get("notiz", ""), vorbestellung=vor)
        return {"angelegt": kurz(b)}

    def bestellungen_api(x):
        kid = x.get("kunde_id")
        if not kid and x.get("kunde"):
            kid = vk._kunde_klaeren(kunde=x.get("kunde"))["id"]
        liste = vk.bestellungen(x.get("filter") or "offen", int(kid) if kid else None)
        aus = {"anzahl": len(liste), "bestellungen": [kurz(b) for b in liste[:50]]}
        if x.get("filter") == "vorbestellt" and not kid and (z := vk.vorbestellungen_zusammen()):
            aus["zusammen"] = {
                "waren": [f"{w['menge']} × {w['ware']} (frei {w['frei']})"
                          + (f" – {'ca. ' if w['geschaetzt'] else ''}{euro(w['summe_cent'])}" if w["summe_cent"] is not None
                             else " – Preis nach Gewicht, keine Schätzung möglich") for w in z["wurst"] + z["fleisch"]],
                "wurst_und_honig": euro(z["wurst_cent"]),
                "fleisch_geschaetzt": euro(z["fleisch_cent"]),
                "gesamt_ca": euro(z["gesamt_cent"]),
                "schon_angezahlt": euro(z["angezahlt_cent"]),
                "hinweis": "Fleisch wird nach Gewicht abgerechnet; geschätzt mit Kilopreis × Durchschnittsgewicht bisheriger Tüten."}
        return aus

    def _notiz_kurz(n):
        return {"notiz_id": n["id"], "kunde": n["kunde"] or "", "text": n["text"], "vom": kontext["de"](n["erstellt"][:10]),
                "erledigt": bool(n["erledigt"])}

    def _ganz_id(wert):
        try:
            return int(float(str(wert).strip().lstrip("#")))
        except ValueError:
            raise Fehler("vormerkung_unbekannt")

    def charge_neu_api(x):
        pid = vk.produkt_finden(x.get("produkt"))["id"]
        cid = vk.charge_neu(pid, x.get("name"), x.get("kosten") or None)
        c = next(c for c in vk.chargen(pid) if c["id"] == cid)
        return {"charge": {"produkt": c["produkt"], "name": c["name"],
                           "kosten": euro(c["kosten_cent"]) if c["kosten_cent"] is not None else ""}}

    def aendern_api(x):
        oid = int(bestellnummer(x))
        mengen, neu = {}, {}
        if x.get("produkt"):
            p = vk.produkt_finden(x["produkt"])
            menge = x.get("menge")
            if menge in (None, ""):
                raise Fehler("menge_ungueltig", hinweis="Neue Gesamtmenge angeben, 0 entfernt die Position")
            pos = [z for z in vk.bestellung(oid)["wurst"] if z["produkt_id"] == p["id"]]
            if pos:
                mengen[pos[0]["id"]] = menge
            else:
                neu[p["id"]] = menge
        b = None
        if mengen or neu or str(x.get("datum") or "").strip():
            b = vk.bestellung_aendern(oid, mengen, neu, datum=str(x.get("datum") or "").strip() or None)
        if x.get("wildart") or x.get("teil"):
            if x.get("menge") in (None, ""):
                raise Fehler("menge_ungueltig", hinweis="Neue Gesamtzahl Tüten angeben, 0 entfernt den Wunsch")
            b = vk.wunsch_setzen(oid, x.get("wildart"), x.get("teil"), x.get("menge"))
        if b is None:
            raise Fehler("nichts_gewaehlt", hinweis="produkt, wildart+teil oder datum angeben")
        return {"geaendert": kurz(b)}

    def wurst_api(x, art):
        p = vk.produkt_finden(x.get("produkt"))
        neu = vk.wurst_buchen(p["id"], x.get("menge"), art, x.get("grund", ""))
        return {"produkt": p["name"], "bestand_jetzt": neu}

    def eigenbedarf_api(x):
        """Für Julius zurücklegen, verbraucht ausbuchen, wieder freigeben oder anzeigen."""
        aktion = str(x.get("aktion") or "anzeigen").strip().lower()
        if aktion == "anzeigen" or not x.get("produkt"):
            liste = [{"produkt": p["name"], "fuer_mich": p["eigen"], "einheit": p["einheit"]} for p in vk.eigenbedarf()]
            sagen = ("Für dich liegt: " + ", ".join(f"{z['fuer_mich']} × {z['produkt']}" for z in liste) + "."
                     if liste else "Für dich ist nichts zurückgelegt.")
            return {"fuer_mich": liste, "sagen": sagen}
        p = vk.produkt_finden(x.get("produkt"))
        try:
            n = int(float(str(x.get("menge") or 1).replace(",", ".")))
        except ValueError:
            raise Fehler("menge_ungueltig")
        if aktion == "zuruecklegen":
            jetzt, text = vk.eigen_zuruecklegen(p["id"], n), "für dich zurückgelegt"
        elif aktion == "verbraucht":
            jetzt, text = vk.eigen_verbraucht(p["id"], n), "als selbst verbraucht ausgebucht"
        elif aktion == "freigeben":
            jetzt, text = vk.eigen_freigeben(p["id"], n), "wieder im Verkauf"
        else:
            raise Fehler("aktion_unbekannt", erlaubt=["anzeigen", "zuruecklegen", "verbraucht", "freigeben"])
        return {"produkt": p["name"], "fuer_mich_jetzt": jetzt,
                "sagen": f"{n} × {p['name']} {text}. Für dich jetzt: {jetzt}."}

    def produkt_preis_api(x):
        p = vk.produkt_finden(x.get("produkt"))
        vk.produkt_aendern(p["id"], p["name"], p["einheit"], x.get("preis"), True)
        return {"produkt": p["name"], "preis": euro(vk.produkt(p["id"])["preis_cent"])}

    def zurueckstellen_api(x):
        oid = int(bestellnummer(x))
        if not x.get("positionen"):
            return {"vorbestellung": kurz(vk.zurueckstellen(oid))}
        b = vk.bestellung(oid)
        wurst, fleisch, vergeben = {}, [], set()
        for pos in vk.positionen_lesen(x["positionen"]):
            menge = _ganz_menge(pos.get("menge", 1))
            if pos.get("produkt"):
                p = vk.produkt_finden(pos["produkt"])
                z = [z for z in b["wurst"] if z["produkt_id"] == p["id"]]
                if not z:
                    raise Fehler("position_unbekannt", ware=p["name"])
                wurst[z[0]["id"]] = wurst.get(z[0]["id"], 0) + menge
            else:
                art, teil = (pos.get("wildart") or "").casefold(), (pos.get("teil") or pos.get("teilstueck") or "").casefold()
                passend = [f["id"] for f in b["fleisch"] if not f["ausgeliefert"] and f["id"] not in vergeben
                           and f["teil"].casefold() == teil
                           and (f["art"].casefold() == art or f["art"].casefold().startswith(art + " "))]
                if len(passend) < menge:
                    raise Fehler("position_unbekannt", ware=f"{pos.get('wildart')} {pos.get('teil')}")
                vergeben.update(passend[:menge])
                fleisch += passend[:menge]
        neu = vk.teil_zurueckstellen(oid, wurst, fleisch)
        aus = {"vorbestellung": kurz(neu)}
        if neu["id"] != oid:
            aus["rest_bestellung"] = kurz(vk.bestellung(oid))
        return aus

    def _ganz_menge(w):
        try:
            return int(float(str(w).strip()))
        except ValueError:
            raise Fehler("menge_ungueltig")

    def umsatz_api(_):
        u = vk.umsatz()
        return {k: (euro(w) if k.endswith("_cent") else w) for k, w in u.items()}

    def _teile_bekannt():
        return list(dict.fromkeys(teile.STANDARD + [t["name"] for t in vk.teilstuecke()]
                                  + list(d.haeufigkeit()["teile"])))

    def fleischpreis_api(x):
        """Kilopreis setzen. Löschen nur ausdrücklich (loeschen=ja), damit ein leerer Aufruf nichts zerstört."""
        art = etikett_hand.wildart_normal(x.get("wildart")).split(" ")[0]  # Preise gelten je Wildart
        teil = etikett_hand.teil_normal(x.get("teil"), _teile_bekannt())
        loeschen = str(x.get("loeschen") or "").strip().lower() in ("ja", "true", "1")
        if not str(x.get("preis_kg") or "").strip() and not loeschen:
            raise Fehler("preis_fehlt", hinweis="Euro pro kg angeben; zum Löschen loeschen=ja")
        vk.fleischpreis_setzen(art, teil, None if loeschen else x.get("preis_kg"))
        neu = next((p["preis_kg_cent"] for p in vk.fleischpreise() if p["art"] == art and p["teil"] == teil), None)
        if loeschen:
            return {"geloescht": f"{art} {teil}"}
        return {"gespeichert": True, "ware": f"{art} {teil}", "kilopreis": etikett_hand.euro(neu) + "/kg"}

    def kilopreise_api(x):
        """Hinterlegte Kilopreise, optional gefiltert (z. B. Reh oder Gulasch)."""
        such = etikett_hand.wildart_normal(x.get("suche")).lower() if str(x.get("suche") or "").strip() else ""
        liste = [f"{p['art']} {p['teil']}: {etikett_hand.euro(p['preis_kg_cent'])}/kg" for p in vk.fleischpreise()
                 if not such or such in f"{p['art']} {p['teil']}".lower()]
        return {"anzahl": len(liste), "kilopreise": liste}

    def haltbarkeit_api(x):
        """Welche Tüten fällig sind oder bald fällig werden (für Sprache und Claude)."""
        heute = d.uhr().date()
        g = haltbar.Haltbarkeit(app.config["VERKAUF"]).uebersicht(heute)

        def kurz(p):
            return {"nummer": code(p["id"]), "art": p["art"], "teil": p["teil"], "eingepackt": p["datum"][:10],
                    "verbrauchen_bis": p["bis"], "tage": p["tage"], "gewicht_g": p.get("gewicht_g")}
        f, b = g["faellig"], g["bald"]
        if not f and not b:
            sagen = "Nichts ist fällig, auch in den nächsten 14 Tagen nicht."
        else:
            teile_ = []
            if f:
                teile_.append(f"{len(f)} {'Tüte ist' if len(f) == 1 else 'Tüten sind'} fällig: "
                              + ", ".join(f"{p['art']} {p['teil']}" for p in f[:5]) + (" und weitere" if len(f) > 5 else ""))
            if b:
                teile_.append(f"{len(b)} in den nächsten 14 Tagen: "
                              + ", ".join(f"{p['art']} {p['teil']}" for p in b[:5]) + (" und weitere" if len(b) > 5 else ""))
            sagen = ". ".join(teile_) + "."
        return {"faellig": [kurz(p) for p in f[:30]], "bald": [kurz(p) for p in b[:30]],
                "anzahl": {k: len(v) for k, v in g.items()}, "sagen": sagen}

    def textetikett_api(x):
        """Etikett mit freiem Text, ohne QR-Code und ohne Buchung (für den Sprachagenten)."""
        heute = d.uhr().date().isoformat()
        roh = str(x.get("datum") or "").strip().lower()
        if roh in ("", "keins", "kein", "ohne", "nein"):
            art, tag = "keins", ""
        elif roh in ("heute", "ja"):
            art, tag = "heute", ""
        else:
            art, tag = "tag", roh
        fmt = str(x.get("format") or "50x30").lower().replace(" ", "").replace("×", "x")
        schrift_gross = str(x.get("schrift") or "").strip().lower() in ("maximal", "gross", "groß")
        ausrichtung = "links" if str(x.get("ausrichtung") or "").strip().lower() in ("links", "linksbündig") else "mitte"
        if str(x.get("vorlage") or "").strip():
            v = textetikett.vorlage_finden(app.config["VERKAUF"], x["vorlage"])
            x = dict(x, text=v["text"])
            art = v.get("datum_art") or "keins"
            tag = v.get("tag") if art == "tag" else ""
            fmt, schrift_gross = v.get("format") or "50x30", v.get("schrift") == "maximal"
            ausrichtung = v.get("ausrichtung") or "mitte"
        w_neu = {"text": str(x.get("text") or "").replace("\\n", "\n"), "datum_art": art, "tag": tag or heute, "format": fmt,
                 "schrift": "maximal" if schrift_gross else "normal", "ausrichtung": ausrichtung}
        name = str(x.get("speichern_als") or "").strip()
        if name and str(x.get("drucken") or "ja").strip().lower() in ("nein", "0", "false"):
            name = textetikett.speichern(app.config["VERKAUF"], w_neu, name)
            return {"gespeichert": name, "gedruckt": 0, "sagen": f"Gespeichert als „{name}“, nicht gedruckt."}
        erg = textetikett.drucken(app.config.get("TEXT_DRUCKEN", druck.text_drucken), str(x.get("text") or "").replace("\\n", "\n"),
                                  art, tag, heute, fmt, etikett_hand.ganz(x.get("anzahl")) or 1,
                                  str(x.get("hochzaehlen") or "").strip().lower() in ("ja", "1", "true"),
                                  schrift_gross, ausrichtung)
        if erg["gedruckt"]:
            textetikett.merken(app.config["VERKAUF"], dict(w_neu, text=erg["texte"][0]))
            if name:
                textetikett.speichern(app.config["VERKAUF"], w_neu, name)
        aus = {"gedruckt": erg["gedruckt"], "texte": erg["texte"], "datum": erg["datum"] or "ohne Datum",
               "sagen": textetikett.antwort(erg)}
        if erg["gedruckt"] < erg["anzahl"]:
            aus["fehler"] = "drucker_fehler"
        return aus

    def fleischetikett_api(x):
        """Fleischetikett frei drucken (wie „Etikett von Hand“), für den Sprachagenten."""
        heute = d.uhr().date().isoformat()
        bekannte = _teile_bekannt()
        art = etikett_hand.wildart_normal(x.get("wildart"))
        teil, stk_im_teil = etikett_hand.teil_und_stueckzahl(x.get("teil"))
        teil = etikett_hand.teil_normal(teil, bekannte)
        gramm = etikett_hand.ganz(x.get("gramm"))
        # Preis: ja / nein / automatisch (Standard). Automatisch heißt: mit Gewicht und keine Rohware -> mit Preis;
        # fehlt dann der Kilopreis, kommt kein_kilopreis zurück und der Agent fragt nach.
        wahl = str(x.get("preis") or "").strip().lower()
        if wahl in ("ja", "true", "1", "on", "mit"):
            preis = True
        elif wahl in ("nein", "false", "0", "off", "ohne"):
            preis = False
        else:
            preis = bool(gramm) and not ist_rohware(art, teil)
        anzahl = etikett_hand.ganz(x.get("anzahl")) or 1
        stk = etikett_hand.ganz(x.get("stueckzahl")) or stk_im_teil
        stk = stk if stk and stk > 1 else None
        roh = str(x.get("datum") or "").strip().lower()
        if roh in ("", "heute"):
            datum_art, monat, tag = "heute", "", ""
        elif roh in ("keins", "kein", "ohne"):
            datum_art, monat, tag = "keins", "", ""
        elif re.fullmatch(r"\d{4}-\d{2}", roh):
            datum_art, monat, tag = "monat", roh, ""
        else:
            datum_art, monat, tag = "tag", "", roh
        erg = etikett_hand.drucken(d, vk, app.config.get("DRUCKEN", druck.drucken), art, teil, gramm, preis, anzahl,
                                   stk, datum_art, monat, tag, heute)
        kilo = next((p["preis_kg_cent"] for p in vk.fleischpreise()
                     if p["art"] in (art.split(" ")[0], art) and p["teil"] == teil), None)
        erg["stueckzahl"] = stk
        aus = {"gedruckt": erg["gedruckt"], "etikett": f"{art} – " + (f"{stk}x " if stk else "") + teil,
               "nummern": [code(n) for n in erg["nummern"]],
               "gewicht": f"{gramm} g" if gramm else "ohne Gewicht",
               "preis": etikett_hand.euro(erg["preis_cent"]) if erg["preis_cent"] is not None else "ohne Preis",
               "sagen": etikett_hand.antwort(erg, art, teil, gramm)}
        if kilo is not None:
            aus["kilopreis"] = etikett_hand.euro(kilo) + "/kg"
        if teil not in bekannte:
            aus["hinweis"] = f"„{teil}“ war bisher kein bekanntes Teilstück."
        if erg["entwurf"]:
            aus["fehler"] = "drucker_fehler"
            aus["nicht_eingebucht"] = code(erg["entwurf"])
        return aus

    def jahresauswertung_api(x):
        from db import gewicht_text
        jagd = str(x.get("jagdjahr", "")).lower() in ("ja", "true", "1", "on")
        heute = d.uhr()
        jahr = x.get("jahr") or heute.year - (1 if jagd and heute.month < 4 else 0)
        try:
            jahr = int(float(str(jahr).replace(",", ".")))
        except ValueError:
            raise Fehler("jahr_ungueltig")
        a = vk.jahresauswertung(jahr, jagd)
        k = a["kennzahlen"]

        def pro(w):
            return "" if w is None else f" ({'+' if w >= 0 else ''}{w} % zu {a['vorjahr_name']})"
        return {
            "zeitraum": f"{'Jagdjahr' if jagd else 'Jahr'} {a['name']} ({a['von']} bis {a['bis']})",
            "umsatz": euro(k["umsatz_cent"]) + pro(k["umsatz_cent_aenderung"]),
            "einnahmen": euro(k["einnahmen_cent"]) + pro(k["einnahmen_cent_aenderung"]),
            "noch_offen": euro(k["offen_cent"]),
            "bestellungen": f"{k['bestellungen']}{pro(k['bestellungen_aenderung'])}",
            "kunden": f"{k['kunden']}{pro(k['kunden_aenderung'])}",
            "fleisch": [f"{w['wildart']}: erfasst {gewicht_text(w['erfasst_g']) or '0 g'}, "
                        f"verkauft {w['tueten']} Tüten / {gewicht_text(w['g']) or '0 g'} für {euro(w['cent'])}"
                        + (f", Ø {euro(w['kilopreis_cent'])}/kg" if w["kilopreis_cent"] else "") for w in a["fleisch"]],
            "wurst_und_honig": [f"{r['name']}: hergestellt {r['hergestellt']}, verkauft {r['menge']} für {euro(r['cent'])}"
                                for r in a["ware"]],
            "summen": {"fleisch": euro(a["fleisch_cent"]), "wurst": euro(a["wurst_cent"]), "honig": euro(a["honig_cent"])},
            "monate": {m["monat"]: euro(m["umsatz_cent"]) for m in a["monate"] if m["umsatz_cent"]},
            "beste_kunden": [f"{c['name']}: {euro(c['umsatz_cent'])}" for c in a["kunden"]],
            "hinweis": "Umsatz nach Bestelldatum, Einnahmen nach Zahlungstag; ohne Stornos und Vorbestellungen.",
        }

    AKTIONEN = {
        "bestand": bestand_api,
        "gewicht": gewicht_api,
        "nachdrucken": nachdrucken_api,
        "kunden_suchen": lambda x: {"treffer": vk.kunden_suchen(x.get("name"))},
        "kunde_anlegen": lambda x: dict(zip(("kunde_id", "neu"), vk.kunde_anlegen(
            x.get("name"), x.get("telefon"), notiz=x.get("notiz")))),
        "bestellung_anlegen": bestellung_api,
        "bestellung_aendern": aendern_api,
        "charge_neu": charge_neu_api,
        "chargen": lambda x: {"chargen": [
            {"produkt": c["produkt"], "charge": c["name"], "eingebucht": c["eingebucht"], "verkauft": c["verkauft"],
             "entnommen": c["entnommen"], "uebrig": c["rest"], "umsatz": euro(c["umsatz_cent"]),
             "rabatte": euro(c["rabatt_cent"]),
             "kosten": euro(c["kosten_cent"]) if c["kosten_cent"] is not None else "",
             "gewinn": euro(c["gewinn_cent"]) if c["gewinn_cent"] is not None else ""}
            for c in vk.chargen(vk.produkt_finden(x["produkt"])["id"] if x.get("produkt") else None)
            if c["eingebucht"] or c["verkauft"] or c["kosten_cent"]]},
        "notiz": lambda x: {"notiz": _notiz_kurz(vk.vormerkung_anlegen(
            x.get("text"), kunde_id=x.get("kunde_id"), kunde=x.get("kunde")))},
        "notizen": lambda x: {"notizen": [_notiz_kurz(n) for n in vk.vormerkungen()]},
        "notiz_erledigt": lambda x: {"notiz": _notiz_kurz(vk.vormerkung_erledigen(_ganz_id(x.get("notiz_id"))))},
        "lieferung_zuruecknehmen": lambda x: {"zurueckgenommen": kurz(vk.lieferung_zuruecknehmen(int(bestellnummer(x))))},
        "bestellungen": bestellungen_api,
        "bezahlt": lambda x: {"bestellung": kurz(
            vk.bezahlt_mit(bestellnummer(x), x.get("betrag"), x.get("methode", ""))
            if str(x.get("rest_erlassen", "")).lower() in ("true", "1", "ja", "on") and x.get("betrag") not in (None, "")
            else vk.zahlung(bestellnummer(x), x.get("betrag"), x.get("methode", "")))},
        "ausgeliefert": lambda x: {"bestellung": kurz(vk.ausliefern(bestellnummer(x)))},
        "stornieren": lambda x: {"bestellung": kurz(vk.stornieren(bestellnummer(x)))},
        "zurueckstellen": zurueckstellen_api,
        "aktivieren": lambda x: {"bestellung": kurz(vk.aktivieren(int(bestellnummer(x))))},
        "wurst_zugang": lambda x: wurst_api(x, "zugang"),
        "wurst_korrektur": lambda x: wurst_api(x, "korrektur"),
        "wurst_entnahme": lambda x: wurst_api(x, "entnahme"),
        "eigenbedarf": eigenbedarf_api,
        "rabatt": lambda x: {"bestellung": kurz(vk.rabatt_setzen(bestellnummer(x), x.get("betrag")))},
        "wurst_preis": produkt_preis_api,
        "fleischpreis": fleischpreis_api,
        "kilopreise": kilopreise_api,
        "umsatz": umsatz_api,
        "jahresauswertung": jahresauswertung_api,
        "fleischetikett": fleischetikett_api,
        "etikett_stornieren": lambda x: {k: v for k, v in etikett_hand.stornieren(d, x.get("nummer"), x.get("anzahl")).items()
                                         if k in ("nummern", "sagen", "art", "teil")},
        "textetikett": textetikett_api,
        "haltbarkeit": haltbarkeit_api,
    }

    @app.post("/api/verkauf/<aktion>")
    def verkauf_api(aktion):
        if aktion not in AKTIONEN:
            raise Fehler("aktion_unbekannt", erlaubt=sorted(AKTIONEN))
        return jsonify(ok=True, **AKTIONEN[aktion](daten()))

    # Wurstetiketten: Jede gedruckte Packung zählt erst nach erfolgreichem Druck.
    @app.post("/api/wurst/druckauftrag")
    def wurst_druckauftrag():
        x = daten()
        p = vk.produkt_finden(x.get("produkt")) if x.get("produkt") else vk.produkt(int(x.get("produkt_id") or 0))
        if not p:
            raise Fehler("produkt_unbekannt")
        return jsonify(ok=True, **vk.druckauftrag(p["id"]))

    @app.post("/api/wurst/gedruckt/<auftrag>")
    def wurst_gedruckt(auftrag):
        return jsonify(ok=True, neu_gebucht=vk.druck_bestaetigen(auftrag))

