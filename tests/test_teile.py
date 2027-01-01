import importlib
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "wildkammer" / "app"))
from test_verkauf import api, c, uhr  # noqa: F401,E402


def test_teilstueck_anlegen_und_loeschen(c):
    r = c.post("/teilstuecke", data={"name": "  haxe ", "varianten": "Hachse, Haxen, haxe"})
    assert "f=1" not in r.headers["Location"]
    html = c.get("/teilstuecke").get_data(as_text=True)
    assert "<b>Haxe</b>" in html and "auch: hachse, haxen" in html and "Oberschale" in html
    for name in ("Keule", "keule", "haxe", "Ha(xe)", "x" * 40, ""):
        assert "f=1" in c.post("/teilstuecke", data={"name": name}).headers["Location"], name
    vk = c.application.config["VERKAUF"]
    d = yaml.safe_load(vk.teile_paket())
    a = d["wildkammer_teile"]["automation"][0]
    assert [t["id"] for t in a["triggers"] if t["id"].startswith("Haxe")] == ["Haxe", "Haxe#menge", "Haxe#drucke"]
    haxe = next(x for x in a["triggers"] if x["id"] == "Haxe")
    assert "(drucke|druck) [ein] [etikett] [für] (haxe|hachse|haxen) {gewicht}" in haxe["command"]
    assert a["actions"][3]["action"] == "script.wild_sprache_etikett"
    tid = vk.teilstuecke()[0]["id"]
    c.post("/teilstuecke", data={"loeschen": str(tid)})
    ids = [x["id"] for x in yaml.safe_load(vk.teile_paket())["wildkammer_teile"]["automation"][0]["triggers"]]
    assert not any(i.startswith("Haxe") for i in ids) and "Hack mager" in ids
    # Mit eigenem Teilstück kann die Wildkammer Tüten anlegen
    c.post("/api/wildart", json={"art": "Reh"})
    assert c.post("/api/anlegen", json={"teil": "Haxe"}).get_json()["teil"] == "Haxe"


def test_eingespielt_wird_nur_die_erzeugte_datei(tmp_path, monkeypatch):
    ha = tmp_path / "homeassistant"
    (ha / "packages").mkdir(parents=True)
    (ha / "packages" / "wildetikett.yaml").write_text("bleibt\n")
    monkeypatch.setenv("WILDKAMMER_PAKETE", str(tmp_path / "gibtsnicht"))
    monkeypatch.setenv("WILDKAMMER_HA_PAKETE", str(ha / "packages"))
    monkeypatch.setenv("WILDKAMMER_HA_SICHERUNG", str(ha / "sicherung"))
    import einspielen
    e = importlib.reload(einspielen)
    aufrufe = []
    ha_api = lambda pfad, daten=None: aufrufe.append(pfad) or {"result": "valid"}
    assert e.einspielen(ha_api, lambda *a: None, erzeugt={"wildkammer_teile.yaml": "x: 1\n"}, nur_erzeugt=True) == "neu"
    assert (ha / "packages" / "wildkammer_teile.yaml").read_text() == "x: 1\n"
    assert (ha / "packages" / "wildetikett.yaml").read_text() == "bleibt\n"
    assert aufrufe[-2:] == ["/services/homeassistant/reload_all", "/services/persistent_notification/dismiss"]
    assert e.einspielen(ha_api, lambda *a: None, erzeugt={"wildkammer_teile.yaml": "x: 1\n"}, nur_erzeugt=True) == "gleich"


def test_etikett_von_hand(c):
    gedruckt = []
    c.application.config["DRUCKEN"] = lambda e: gedruckt.append(e) or True
    html = c.get("/etikett").get_data(as_text=True)
    assert "Oberschale" in html and 'type="date"' in html
    r = c.post("/etikett", data={"art": "Reh", "teil": "Keule ausgelöst", "datum": "2025-10-03",
                                 "gramm": "900", "anzahl": "2"})
    assert "2+Etiketten" in r.headers["Location"]
    assert [e["datum"] for e in gedruckt] == ["03.10.2025", "03.10.2025"]
    assert gedruckt[0]["teil"] == "Keule ausgelöst" and gedruckt[0]["gewicht_text"] == "900 g"
    # Aktive Wildart der Sprachsteuerung bleibt unberührt
    assert c.get("/api/status").get_json()["art"] == ""
    # Zukunftsdatum abgelehnt
    assert c.post("/etikett", data={"art": "Reh", "teil": "Keule", "datum": "2099-01-01"}).status_code == 200
    # Druckfehler: Rest bleibt als Entwurf, nichts weiter angelegt
    c.application.config["DRUCKEN"] = lambda e: False
    c.post("/etikett", data={"art": "Damwild", "teil": "Hack", "datum": "2025-01-01", "anzahl": "3"})
    html = c.get("/fleisch").get_data(as_text=True)
    assert html.count("Damwild – Hack") == 1 and "Nicht eingebucht" in html
    # Nochmal drucken bucht den Entwurf ein
    c.application.config["DRUCKEN"] = lambda e: True
    nummer = int(gedruckt[-1]["nummer"]) + 1
    assert "eingebucht" in c.post(f"/s/{nummer}/drucken").headers["Location"]


def test_stueckzahl_schnitzel(c):
    c.post("/teilstuecke", data={"name": "Schnitzel"})
    vk = c.application.config["VERKAUF"]
    tid = vk.teilstuecke()[0]["id"]
    ids = lambda: [t["id"] for t in yaml.safe_load(vk.teile_paket())["wildkammer_teile"]["automation"][0]["triggers"]
                   if t["id"].startswith("Schnitzel")]
    assert "Schnitzel#menge" in ids()
    c.post("/teilstuecke", data={"zaehlbar_id": str(tid), "an": "1"})
    assert ids() == ["Schnitzel", "Schnitzel#stueck", "Schnitzel#drucke", "Schnitzel#beides"]
    a = yaml.safe_load(vk.teile_paket())["wildkammer_teile"]["automation"][0]
    assert "#stueck" in a["actions"][3]["data"]["stueckzahl"]
    # Sprachweg: Add-on bekommt stueckzahl und liefert das Etikett „4x Schnitzel“
    c.post("/api/wildart", json={"art": "Reh"})
    e = c.post("/api/anlegen", json={"teil": "Schnitzel", "gewicht_g": 0, "stueckzahl": 4}).get_json()
    assert e["teil"] == "Schnitzel" and e["teil_etikett"] == "4x Schnitzel"
    e = c.post("/api/anlegen", json={"teil": "Hack", "gewicht_g": 0, "stueckzahl": 0}).get_json()
    assert e["teil_etikett"] == "Hack"
    # Von Hand
    c.application.config["DRUCKEN"] = lambda e: e["teil_etikett"] == "5x Schnitzel"
    r = c.post("/etikett", data={"art": "Reh", "teil": "Schnitzel", "datum": "2025-12-01", "stueckzahl": "5"})
    assert "eingebucht" in r.headers["Location"]


def test_etikett_datum_und_preis(c):
    gedruckt = []
    c.application.config["DRUCKEN"] = lambda e: gedruckt.append(e) or True
    c.post("/etikett", data={"art": "Reh", "teil": "Keule", "datum_art": "monat", "monat": "2025-10"})
    assert gedruckt[-1]["datum"] == "10/2025"
    c.post("/etikett", data={"art": "Reh", "teil": "Keule", "datum_art": "keins"})
    assert gedruckt[-1]["datum"] == " " and gedruckt[-1]["preis_text"] == " "
    assert c.post("/etikett", data={"art": "Reh", "teil": "Keule", "datum_art": "monat", "monat": "2099-01"}).status_code == 200
    # Preis: braucht Gewicht und Kilopreis
    assert "Gewicht" in c.post("/etikett", data={"art": "Reh", "teil": "Keule", "preis": "1"}).get_data(as_text=True)
    assert "kein Kilopreis" in c.post("/etikett", data={"art": "Reh", "teil": "Keule", "gramm": "800", "preis": "1"}).get_data(as_text=True)
    c.application.config["VERKAUF"].fleischpreis_setzen("Reh", "Keule", "22,50")
    r = c.post("/etikett", data={"art": "Reh Bock", "teil": "Keule", "gramm": "800", "preis": "1"})
    assert r.status_code == 303 and gedruckt[-1]["preis_text"] == "18,00 €" and gedruckt[-1]["gewicht_text"] == "800 g"
    # Nachdruck behält Preis und Datumsform
    n = int(gedruckt[-1]["nummer"])
    c.post(f"/s/{n}/drucken")
    assert gedruckt[-1]["preis_text"] == "18,00 €"
    assert "Eingepackt 10/2025" in c.get(f"/s/{n - 2}").get_data(as_text=True)


def test_kilopreise_auswahl(c):
    c.post("/teilstuecke", data={"name": "Schnitzel"})
    html = c.get("/preise").get_data(as_text=True)
    assert "<option >Schnitzel</option>" in html.replace("<option  >", "<option >") or ">Schnitzel</option>" in html
    assert ">Oberschale</option>" in html and ">Schwarzwild</option>" in html
    c.post("/preise", data={"art": "Reh", "teil": "Schnitzel", "preis": "29,90"})
    html = c.get("/preise?art=Reh&teil=Schnitzel").get_data(as_text=True)
    assert 'value="29,90"' in html and "selected>Schnitzel" in html


def test_kilopreise_nur_grundarten(c):
    c.post("/api/wildart", json={"art": "Schwarzwild Frili"})
    n = int(c.post("/api/anlegen", json={"teil": "Keule"}).get_json()["nummer"])
    c.post(f"/api/gedruckt/{n}")
    c.application.config["VERKAUF"].fleischpreis_setzen("Schwarzwild Bache", "Keule", "15")
    html = c.get("/preise").get_data(as_text=True)
    assert "<td>Schwarzwild Bache</td>" in html.replace('">Schwarzwild Bache</a>', ">Schwarzwild Bache</td>").replace("<td><a href", "<td><a href") or "Schwarzwild Bache" in html
    html = c.get("/preise").get_data(as_text=True)
    assert ">Schwarzwild</option>" in html and "Frili</option>" not in html and "Muffelwild" not in html


def test_kilopreise_reihenfolge(c):
    vk = c.application.config["VERKAUF"]
    for art in ("Damwild", "Reh", "Schwarzwild", "Rotwild"):
        vk.fleischpreis_setzen(art, "Keule", "10")
    html = c.get("/preise").get_data(as_text=True)
    auswahl = html.split('name="art"')[1].split("</select>")[0]
    assert [auswahl.index(a) for a in (">Schwarzwild<", ">Reh<", ">Rotwild<", ">Damwild<")] == sorted(
        auswahl.index(a) for a in (">Schwarzwild<", ">Reh<", ">Rotwild<", ">Damwild<"))
    tabelle = html.split("<table>")[1]
    pos = [tabelle.index(f">{a}</a>") for a in ("Schwarzwild", "Reh", "Rotwild", "Damwild")]
    assert pos == sorted(pos)


def test_erneut_drucken_und_letzte(c):
    c.application.config["DRUCKEN"] = lambda e: False
    r = c.post("/etikett", data={"art": "Schwarzwild", "teil": "Keule", "datum_art": "monat", "monat": "2025-10",
                                 "gramm": "800", "anzahl": "3"})
    ziel = r.headers["Location"]
    assert "nicht=" in ziel and "rest=2" in ziel
    html = c.get(ziel).get_data(as_text=True)
    assert "Erneut drucken" in html and "Danach noch 2 offen" in html and 'value="800"' in html
    nummer = int(ziel.split("nicht=")[1].split("&")[0])
    c.application.config["DRUCKEN"] = lambda e: True
    r = c.post(f"/s/{nummer}/drucken", data={"zurueck": "etikett", "rest": "2"})
    html = c.get(r.headers["Location"]).get_data(as_text=True)
    assert "Noch 2 offen" in html and 'name="anzahl" type="number" inputmode="numeric" min="1" max="20" value="2"' in html
    # Zuletzt: gleiche Eingabe mit anderem Gewicht nur einmal, neueste oben
    c.post("/etikett", data={"art": "Schwarzwild", "teil": "Keule", "datum_art": "monat", "monat": "2025-10", "gramm": "650"})
    c.post("/etikett", data={"art": "Reh", "teil": "Rücken", "datum_art": "keins"})
    html = c.get("/etikett").get_data(as_text=True)
    zuletzt = html.split("Zuletzt")[1].split("<h2>Etikett")[0]
    assert zuletzt.count("Schwarzwild – Keule") == 1 and zuletzt.index("Reh – Rücken") < zuletzt.index("Schwarzwild")
    assert "650 g" in zuletzt and "10/2025" in zuletzt
    html = c.get("/etikett?v=1").get_data(as_text=True)
    assert 'value="650"' in html and 'value="2025-10"' in html and '<option value="monat" selected' in html


def _zahlen(satz, gewicht=""):
    import jinja2
    import teile
    vorlage = teile.AKTIONEN[0]["variables"]["zahlen"]
    return jinja2.Environment().from_string(vorlage).render(
        trigger={"sentence": satz, "slots": {"gewicht": gewicht} if gewicht else {}})


def test_zahlen_aus_dem_satz():
    assert _zahlen("Drucke Etikett 5 mal Schnitzel") == "[5]"
    assert _zahlen("drucke etikett 5-mal schnitzel") == "[5]"
    assert _zahlen("fünfmal Schnitzel") == "[5]"
    assert _zahlen("5x Haxe") == "[5]"
    assert _zahlen("drucke vier Etiketten 5 mal Schnitzel 800 Gramm", "800 Gramm") == "[4, 5]"
    assert _zahlen("Hack mager 500 Gramm", "500 Gramm") == "[]"


def test_sprachmuster_fuer_schnitzel():
    """Die neuen Sätze müssen auf das Muster passen (geprüft mit hassil, wie Home Assistant)."""
    import pytest
    hassil = pytest.importorskip("hassil")
    import teile
    from hassil import Intents
    from hassil.recognize import recognize
    trig = {x["id"]: x["command"] for x in teile._ausloeser("Schnitzel", ["schnitzel"], True)}
    for tid, saetze in {"Schnitzel#stueck": ["drucke Etikett 5 mal Schnitzel", "5 mal Schnitzel", "fünfmal Schnitzel"],
                        "Schnitzel#beides": ["drucke 4 Etiketten 5 mal Schnitzel"]}.items():
        intents = Intents.from_dict({"language": "de", "intents": {"x": {"data": [{"sentences": trig[tid]}]}}})
        for s in saetze:
            assert recognize(s, intents) is not None, (tid, s)


def test_uebersicht_alle_teilstuecke_bearbeiten(c):
    c.post("/teilstuecke", data={"name": "Schnitzel"})
    vk = c.application.config["VERKAUF"]
    html = c.get("/teilstuecke").get_data(as_text=True)
    assert "Alle Teilstücke" in html and "<b>Rücken</b>" in html and "<b>Schnitzel</b>" in html and "<b>Hack mager</b>" in html
    tid = vk.teilstuecke()[0]["id"]
    c.post("/teilstuecke", data={"aendern_id": str(tid), "varianten": "Schnitzelchen", "zaehlbar": "1"})
    t = vk.teilstuecke()[0]
    assert t["zaehlbar"] == 1 and t["varianten"] == "schnitzelchen"
    c.post("/teilstuecke", data={"fest": "Rücken", "varianten": "Rücke, Ziemer"})
    trig = yaml.safe_load(vk.teile_paket())["wildkammer_teile"]["automation"][0]["triggers"]
    ruecken = next(x for x in trig if x["id"] == "Rücken")
    assert "[etikett] (rücke|ziemer)" in ruecken["command"]
    assert "f=1" in c.post("/teilstuecke", data={"fest": "Gibtsnicht", "varianten": "x"}).headers["Location"]


def test_stueckzahl_fuer_feste_teilstuecke(c):
    vk = c.application.config["VERKAUF"]
    c.post("/teilstuecke", data={"fest": "Rücken", "varianten": "", "zaehlbar": "1"})
    assert vk.ist_zaehlbar("Rücken") and not vk.ist_zaehlbar("Keule")
    e = c.post("/api/eingabe", json={"menge": "4", "teil": "Rücken", "modus": "menge"}).get_json()
    assert e["anzahl"] == 1 and e["stueckzahl"] == 4
    e = c.post("/api/eingabe", json={"menge": "4", "teil": "Rücken", "modus": "drucke"}).get_json()
    assert e["anzahl"] == 4 and e["stueckzahl"] == 0
    e = c.post("/api/eingabe", json={"menge": "4", "teil": "Keule", "modus": "menge"}).get_json()
    assert e["anzahl"] == 4 and e["stueckzahl"] == 0
    ids = [x["id"] for x in yaml.safe_load(vk.teile_paket())["wildkammer_teile"]["automation"][0]["triggers"]]
    assert "Rücken#stueck" in ids and "Rücken#beides" in ids and "Rücken" not in ids
    c.post("/teilstuecke", data={"fest": "Hack mager", "zaehlbar": "1"})
    ids = [x["id"] for x in yaml.safe_load(vk.teile_paket())["wildkammer_teile"]["automation"][0]["triggers"]]
    assert "Hack mager#stueck" in ids and "Hack mager#menge" not in ids
    assert "checked" in c.get("/teilstuecke").get_data(as_text=True)
    c.post("/teilstuecke", data={"fest": "Rücken", "varianten": ""})
    assert not vk.ist_zaehlbar("Rücken")


def test_etikett_von_hand_auswahl_und_preis(c):
    import json
    import re
    gedruckt = []
    c.application.config["DRUCKEN"] = lambda e: gedruckt.append(e) or True
    vk = c.application.config["VERKAUF"]
    c.post("/preise", data={"art": "Reh", "teil": "Keule", "preis": "30"})
    html = c.get("/etikett").get_data(as_text=True)
    # Wildarten und Teilstücke zum Antippen, kein datalist mehr (auf dem iPhone kaum bedienbar)
    assert 'name="art_wahl" value="Schwarzwild"' in html and 'name="teil_wahl" value="Keule"' in html
    assert "<datalist" not in html
    kilo = json.loads(re.search(r"var kilo = (\{.*?\}),", html).group(1))
    assert kilo.get("Reh|Keule") == 3000, kilo
    # Chips gewählt, mit Preis
    r = c.post("/etikett", data={"art_wahl": "Reh", "teil_wahl": "Keule", "gramm": "1400", "preis": "1",
                                 "datum_art": "heute", "anzahl": "1"})
    assert "mit+Preis+42,00" in r.headers["Location"], r.headers["Location"]
    assert gedruckt[-1]["art"] == "Reh" and gedruckt[-1]["teil"] == "Keule" and gedruckt[-1]["preis_text"] == "42,00 €"
    # Freitext geht vor dem Chip; ohne Haken: ohne Preis
    r = c.post("/etikett", data={"art_wahl": "Reh", "art": "Ente", "teil_wahl": "Keule", "teil": "Ganz",
                                 "datum_art": "heute", "anzahl": "1"})
    assert "ohne+Preis" in r.headers["Location"]
    assert (gedruckt[-1]["art"], gedruckt[-1]["teil"], gedruckt[-1]["preis_text"]) == ("Ente", "Ganz", " ")
    # Tütenseite zeigt, ob ein Preis draufsteht; häufig genutzte Wildart erscheint als Chip
    assert "Preis auf dem Etikett: <b>42,00 €</b>" in c.get(f"/s/{gedruckt[0]['nummer']}").get_data(as_text=True)
    assert "Etikett ohne Preis" in c.get(f"/s/{gedruckt[1]['nummer']}").get_data(as_text=True)
    assert 'name="art_wahl" value="Ente"' in c.get("/etikett").get_data(as_text=True)
    # Ohne Wildart: Fehler
    assert c.post("/etikett", data={"teil_wahl": "Keule", "datum_art": "heute"}).status_code == 200


def test_fleischetikett_per_sprache(c):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent))
    from test_verkauf import api
    gedruckt = []
    c.application.config["DRUCKEN"] = lambda e: gedruckt.append(e) or True
    # Rehwild wird zu Reh, gulasch zu Gulasch; ausdrücklich ohne Preis geht sofort
    r = api(c, "fleischetikett", wildart="Rehwild", teil="gulasch", gramm="1400", preis="nein")
    assert r["ok"] and r["etikett"] == "Reh – Gulasch" and r["preis"] == "ohne Preis", r
    assert r["sagen"] == "Gedruckt: 1 × Reh – Gulasch, 1400 g, ohne Preis." and r["nummern"][0].startswith("W-")
    # Mit Preis, aber kein Kilopreis: Fehler zum Nachfragen, nichts gedruckt
    n = len(gedruckt)
    r = api(c, "fleischetikett", wildart="Reh", teil="Gulasch", gramm="1400", preis="ja")
    assert not r["ok"] and r["fehler"] == "kein_kilopreis" and r["wildart"] == "Reh" and r["teil"] == "Gulasch"
    assert "Kilopreis" in r["hinweis"] and len(gedruckt) == n
    # Mit Preis, ohne Gewicht
    r = api(c, "fleischetikett", wildart="Reh", teil="Gulasch", preis="ja")
    assert not r["ok"] and r["fehler"] == "gewicht_fehlt"
    # Kilopreis setzen, dann klappt es
    assert api(c, "fleischpreis", wildart="Reh", teil="Gulasch", preis_kg="18")["ok"]
    r = api(c, "fleischetikett", wildart="Rehbock", teil="Gulasch", gramm="1400.0", preis="ja", anzahl="2")
    assert r["ok"] and r["gedruckt"] == 2 and r["preis"] == "25,20 €" and r["kilopreis"] == "18,00 €/kg", r
    assert gedruckt[-1]["art"] == "Reh Bock" and gedruckt[-1]["preis_text"] == "25,20 €"
    # Gemischt, Monat als Datum, unbekanntes Teilstück wird gemeldet
    r = api(c, "fleischetikett", wildart="gemischt", teil="Schinkenspeck", datum="2026-10")
    assert r["ok"] and r["etikett"] == "Gemischt – Schinkenspeck" and "bisher kein bekanntes" in r["hinweis"]
    assert gedruckt[-1]["datum"] == "10/2026"
    # Druckerfehler: Rückmeldung mit Nummer, die nicht eingebucht ist
    c.application.config["DRUCKEN"] = lambda e: False
    r = api(c, "fleischetikett", wildart="Wildschwein", teil="Keule")
    assert r["ok"] and r["gedruckt"] == 0 and r["fehler"] == "drucker_fehler" and r["nicht_eingebucht"].startswith("W-")
    assert "nicht eingebucht" in r["sagen"] and r["etikett"] == "Schwarzwild – Keule"


def test_seite_sprachassistent_ki(c):
    html = c.get("/sprache/ki").get_data(as_text=True)
    assert "Wildkammer Fleischetikett drucken" in html and "Text kopieren" in html and "kein_kilopreis" in html
    assert "Sprachassistent mit KI" in c.get("/mehr").get_data(as_text=True)


def test_kilopreis_per_sprache_sicher(c):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent))
    from test_verkauf import api
    r = api(c, "fleischpreis", wildart="Rehwild", teil="gulasch", preis_kg="18,50")
    assert r["ok"] and r["ware"] == "Reh Gulasch" and r["kilopreis"] == "18,50 €/kg", r
    # Leer heißt nicht mehr löschen
    r = api(c, "fleischpreis", wildart="Reh", teil="Gulasch")
    assert not r["ok"] and r["fehler"] == "preis_fehlt"
    assert api(c, "kilopreise", suche="Reh")["kilopreise"] == ["Reh Gulasch: 18,50 €/kg"]
    assert api(c, "fleischpreis", wildart="Reh", teil="Gulasch", loeschen="ja")["geloescht"] == "Reh Gulasch"
    assert api(c, "kilopreise")["anzahl"] == 0


def test_spracherkennung_verhoert_rehwild():
    import etikett_hand
    assert etikett_hand.wildart_normal("rewild") == "Reh" and etikett_hand.wildart_normal("Reh Wild") == "Reh"



def test_fleischetikett_preis_automatisch(c):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent))
    from test_verkauf import api
    gedruckt = []
    c.application.config["DRUCKEN"] = lambda e: gedruckt.append(e) or True
    # Mit Gewicht, ohne Kilopreis: Rückfrage statt still ohne Preis
    r = api(c, "fleischetikett", wildart="Reh", teil="Gulasch", gramm="550")
    assert not r["ok"] and r["fehler"] == "kein_kilopreis" and "Wie viel Euro pro Kilo" in r["hinweis"] and not gedruckt
    api(c, "fleischpreis", wildart="Reh", teil="Gulasch", preis_kg="20")
    r = api(c, "fleischetikett", wildart="Reh", teil="Gulasch", gramm="550")
    assert r["ok"] and r["preis"] == "11,00 €", r
    # Ohne Gewicht: ohne Preis, keine Rückfrage
    assert api(c, "fleischetikett", wildart="Reh", teil="Gulasch")["preis"] == "ohne Preis"
    # Rohware (Hack für die Wurst): nie automatisch mit Preis
    r = api(c, "fleischetikett", wildart="Schwarzwild", teil="Hack", gramm="3000")
    assert r["ok"] and r["preis"] == "ohne Preis", r
    # Ausdrücklich ohne Preis
    assert api(c, "fleischetikett", wildart="Reh", teil="Gulasch", gramm="550", preis="nein")["preis"] == "ohne Preis"


def test_doppelt_abgeschickt_wird_nur_einmal_gedruckt(c):
    gedruckt = []
    c.application.config["DRUCKEN"] = lambda e: gedruckt.append(e) or True
    daten = {"art_wahl": "Reh", "teil_wahl": "Keule", "datum_art": "heute", "anzahl": "1", "_einmal": "abc-123"}
    r1 = c.post("/etikett", data=daten)
    r2 = c.post("/etikett", data=daten, headers={"Referer": "http://localhost/etikett?v=0"})
    assert len(gedruckt) == 1
    assert r1.status_code == 303 and "gedruckt" in r1.headers["Location"]
    assert r2.status_code == 303 and "Doppelt+getippt" in r2.headers["Location"]
    # Neue Seite = neue Kennung: bewusstes Nachdrucken geht
    c.post("/etikett", data=dict(daten, _einmal="xyz-456"))
    assert len(gedruckt) == 2
    # Ohne Kennung (alte Seite, Home Assistant) wie bisher
    c.post("/etikett", data={k: v for k, v in daten.items() if k != "_einmal"})
    assert len(gedruckt) == 3


def test_fleischetikett_filet_mal_zwei_ist_ein_etikett_2x(c):
    """„Etikett Filet mal 2“: ein Etikett „2x Filet“, auch wenn die Zahl im Teilstück steckt."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent))
    from test_verkauf import api
    import etikett_hand
    assert etikett_hand.teil_und_stueckzahl("Filet mal 2") == ("Filet", 2)
    assert etikett_hand.teil_und_stueckzahl("2x Filet") == ("Filet", 2)
    assert etikett_hand.teil_und_stueckzahl("zwei mal Rücken") == ("Rücken", 2)
    assert etikett_hand.teil_und_stueckzahl("Filet x 3") == ("Filet", 3)
    assert etikett_hand.teil_und_stueckzahl("Rücken halb") == ("Rücken halb", None)
    assert etikett_hand.teil_und_stueckzahl("Max") == ("Max", None)
    gedruckt = []
    c.application.config["DRUCKEN"] = lambda e: gedruckt.append(e) or True
    r = api(c, "fleischetikett", wildart="Schwarzwild", teil="Filet mal 2")
    assert r["ok"] and r["gedruckt"] == 1 and r["etikett"] == "Schwarzwild – 2x Filet", r
    assert "2x Filet" in r["sagen"]
    r = api(c, "fleischetikett", wildart="Schwarzwild", teil="Filet", stueckzahl="2")
    assert r["ok"] and r["gedruckt"] == 1 and r["etikett"] == "Schwarzwild – 2x Filet", r
    import re
    nr = int(re.sub(r"\D", "", r["nummern"][0]))
    assert "Schwarzwild – 2x Filet" in c.get(f"/s/{nr}").text


def test_rippenfleisch_ist_rohware():
    from verkauf import ist_rohware
    assert ist_rohware("Schwarzwild", "Rippenfleisch") and ist_rohware("Reh", "Hack") and ist_rohware("Reh", "Wurstfleisch")
    assert not ist_rohware("Schwarzwild", "Rippen") and not ist_rohware("Gemischt", "Rippenfleisch")


def test_tuete_umbenennen_und_zurueck_zur_liste(c):
    c.post("/api/wildart", json={"art": "Schwarzwild"})
    n = c.post("/api/anlegen", json={"teil": "Rücken", "stueckzahl": 2}).get_json()["nummer"]
    c.post(f"/api/gedruckt/{n}")
    liste = "/fleisch?gruppe=Schwarzwild"
    seite = c.get(f"/s/{n}?zurueck={liste}").text
    assert "Bezeichnung" in seite and 'value="Rücken"' in seite
    r = c.post(f"/s/{n}/umbenennen", data={"art": "Schwarzwild", "teil": "Rücken halb", "stueckzahl": "", "zurueck": liste})
    assert r.status_code == 303 and "zurueck=" in r.headers["Location"]
    seite = c.get(f"/s/{n}").text
    assert "Schwarzwild – Rücken halb" in seite and "2x" not in seite.split('class="etikett"')[1][:80]
    # Gewicht speichern führt direkt zurück an die Liste
    r = c.post(f"/s/{n}/gewicht", data={"gramm": "900", "zurueck": liste})
    assert r.headers["Location"].startswith(liste + "&m=")
    # Leeres Teilstück wird abgelehnt
    c.post(f"/s/{n}/umbenennen", data={"art": "Schwarzwild", "teil": " "})
    assert "Schwarzwild – Rücken halb" in c.get(f"/s/{n}").text
    # Liste verlinkt die Tüte mit Rücksprung und zeigt 2x
    assert f"/s/{int(n)}?zurueck=/fleisch" in c.get("/fleisch").text
