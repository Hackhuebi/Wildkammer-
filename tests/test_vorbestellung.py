import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_verkauf import api, c, tuete, uhr, zugang  # noqa: F401,E402


def frei(c, name):
    return {w["produkt"]: w for w in api(c, "bestand")["wurst"]}[name]["frei"]


def test_zurueckstellen_gibt_ware_frei_und_holt_sie_nicht_sofort_zurueck(c):
    zugang(c, "Salami", 2)
    tuete(c, "Schwarzwild Frili", "Keule", 800)
    api(c, "kunde_anlegen", name="Anton")
    a = api(c, "bestellung_anlegen", kunde="Anton",
            positionen=[{"produkt": "Salami", "menge": 2}, {"wildart": "Schwarzwild", "teil": "Keule", "menge": 1}])
    oid = a["angelegt"]["bestellung_id"]
    assert frei(c, "Salami") == 0
    r = c.post(f"/bestellungen/{oid}/zurueckstellen", data={"alles": "1"})
    assert "f=1" not in r.headers["Location"]
    b = api(c, "bestellungen", filter="vorbestellt")["bestellungen"]
    assert [x["bestellung_id"] for x in b] == [oid] and b[0]["status"] == "Vorbestellt"
    assert "1 × Schwarzwild Keule (Vorbestellung, Tüte noch nicht zugeteilt)" in b[0]["positionen"]
    # Ware ist frei, und die nächste Änderung (ein anderer Kunde bestellt) holt sie nicht zurück
    assert frei(c, "Salami") == 2
    api(c, "kunde_anlegen", name="Berta")
    b2 = api(c, "bestellung_anlegen", kunde="Berta", positionen=[{"produkt": "Salami", "menge": 2},
                                                                   {"wildart": "Schwarzwild", "teil": "Keule", "menge": 1}])
    assert b2["ok"], b2
    assert api(c, "bestellungen", filter="vorbestellt")["anzahl"] == 1
    # Nicht in offenen Beträgen oder Umsatz
    assert api(c, "umsatz")["vorbestellt"] == 1
    html = c.get(f"/bestellungen/{oid}").get_data(as_text=True)
    assert "Vorbestellt" in html and "0 von 2 frei" in html and "Als bezahlt markieren" not in html


def test_nie_automatisch_aktiv_nur_hinweis_und_push(c):
    gesendet = []
    import erinnerung
    c.post("/erinnerung", data={"tage": "3", "uhrzeit": "18:00", "ziel": "mobile_app_test"})
    alt = erinnerung._anfrage
    erinnerung._anfrage = lambda url, daten=None: gesendet.append(daten) if daten else None
    try:
        api(c, "kunde_anlegen", name="Anton")
        a = api(c, "bestellung_anlegen", kunde="Anton", vorbestellung=True,
                positionen=[{"produkt": "Salami", "menge": 3}, {"wildart": "Reh", "teil": "Rücken", "menge": 1}])
        oid = a["angelegt"]["bestellung_id"]
        zugang(c, "Salami", 3)
        assert gesendet == []  # Rehrücken fehlt noch
        tuete(c, "Reh Bock", "Rücken", 900)
        assert len(gesendet) == 1 and "#%d Anton" % oid in gesendet[0]["message"]
        # Bleibt Vorbestellung, Ware bleibt frei
        assert api(c, "bestellungen", filter="vorbestellt")["anzahl"] == 1 and frei(c, "Salami") == 3
        zugang(c, "Salami", 1)
        assert len(gesendet) == 1  # nicht nochmal gemeldet
        assert "jetzt lieferbar" in c.get("/").get_data(as_text=True)
        assert "✓ lieferbar" in c.get("/bestellungen?filter=vorbestellt").get_data(as_text=True)
        # Von Hand umwandeln
        r = c.post(f"/bestellungen/{oid}/aktivieren")
        assert "f=1" not in r.headers["Location"]
        x = {b["bestellung_id"]: b for b in api(c, "bestellungen", filter="alle")["bestellungen"]}
        assert x[oid]["status"] == "Offen" and any("Reh Bock Rücken" in p for p in x[oid]["positionen"])
        assert frei(c, "Salami") == 1
    finally:
        erinnerung._anfrage = alt


def test_formular_vorbestellung_und_aktivieren_von_hand(c):

    kid = api(c, "kunde_anlegen", name="Carl")["kunde_id"]
    html = c.get("/bestellungen/neu").get_data(as_text=True)
    assert 'name="vorbestellung"' in html and ">Schwarzwild</option>" in html
    pid = __import__("re").search(r'name="w(\d+)"', html).group(1)
    r = c.post("/bestellungen/neu", data={"kunde": str(kid), "vorbestellung": "1", f"w{pid}": "4",
                                          "x_art0": "Schwarzwild", "x_teil0": "Keule", "x_menge0": "2"})
    assert "Vorbestellung" in __import__("urllib.parse").parse.unquote(r.headers["Location"])
    oid = int(r.headers["Location"].split("/bestellungen/")[1].split("?")[0])
    r = c.post(f"/bestellungen/{oid}/aktivieren")
    assert "f=1" in r.headers["Location"]
    # Ohne Häkchen: Hinweis auf Vorbestellung
    r = c.post("/bestellungen/neu", data={"kunde": str(kid), f"w{pid}": "4"})
    assert "Vorbestellung" in __import__("urllib.parse").parse.unquote(r.headers["Location"])
    html = c.get("/").get_data(as_text=True)
    assert "Vorbestellung wartet" in html


def test_teil_zurueckstellen(c):
    zugang(c, "Salami", 5)
    zugang(c, "Knacker", 2)
    tuete(c, "Schwarzwild", "Keule", 800)
    tuete(c, "Schwarzwild", "Keule", 900)
    api(c, "kunde_anlegen", name="Dora")
    a = api(c, "bestellung_anlegen", kunde="Dora", positionen=[
        {"produkt": "Salami", "menge": 5}, {"produkt": "Knacker", "menge": 2},
        {"wildart": "Schwarzwild", "teil": "Keule", "menge": 2}])
    oid = a["angelegt"]["bestellung_id"]
    html = c.get(f"/bestellungen/{oid}").get_data(as_text=True)
    import re
    salami = re.search(r'name="z(\d+)"[^>]*aria-label="Salami zurückstellen"', html).group(1)
    tuete_id = re.findall(r'name="zf" value="(\d+)"', html)[0]
    r = c.post(f"/bestellungen/{oid}/zurueckstellen", data={f"z{salami}": "2", "zf": tuete_id})
    assert "f=1" not in r.headers["Location"]
    assert frei(c, "Salami") == 2 and frei(c, "Knacker") == 0
    alt = api(c, "bestellungen", filter="alle")["bestellungen"]
    x = {b["bestellung_id"]: b for b in alt}
    assert x[oid]["status"] == "Offen" and "3 × Salami" in x[oid]["positionen"] and len(x[oid]["positionen"]) == 3
    neu = [b for b in alt if b["bestellung_id"] != oid][0]
    assert neu["status"] == "Vorbestellt" and neu["kunde"] == "Dora"
    assert neu["positionen"] == ["2 × Salami", "1 × Schwarzwild Keule (Vorbestellung, Tüte noch nicht zugeteilt)"]
    # Per Claude: Knacker zurückstellen
    r = api(c, "zurueckstellen", bestellung_id=oid, positionen=[{"produkt": "Knacker", "menge": 1}])
    assert r["ok"] and r["vorbestellung"]["positionen"] == ["1 × Knacker"], r
    assert "1 × Knacker" in r["rest_bestellung"]["positionen"]
    # Neue Ware wandelt nicht um
    zugang(c, "Salami", 1)
    tuete(c, "Schwarzwild", "Keule", 700)
    assert {b["status"] for b in api(c, "bestellungen", filter="alle")["bestellungen"]
            if b["bestellung_id"] == neu["bestellung_id"]} == {"Vorbestellt"}
    # Nichts gewählt
    assert "f=1" in c.post(f"/bestellungen/{oid}/zurueckstellen", data={}).headers["Location"]


def test_rest_geliefert_dann_ist_alte_bestellung_fertig(c):
    zugang(c, "Salami", 4)
    api(c, "kunde_anlegen", name="Emil")
    oid = api(c, "bestellung_anlegen", kunde="Emil", positionen=[{"produkt": "Salami", "menge": 4}])["angelegt"]["bestellung_id"]
    html = c.get(f"/bestellungen/{oid}").get_data(as_text=True)
    import re
    pos = re.search(r'name="z(\d+)"', html).group(1)
    # Teil liefern geht über die Packliste/ausliefern je Position – hier: 2 liefern
    c.application.config["VERKAUF"].ausliefern(oid, int(pos), 2)
    c.post(f"/bestellungen/{oid}/zurueckstellen", data={f"z{pos}": "2"})
    b = {x["bestellung_id"]: x for x in api(c, "bestellungen", filter="alle")["bestellungen"]}
    assert b[oid]["status"] == "Ausgeliefert" and b[oid]["positionen"] == ["2 × Salami"]


def test_vorbestellung_bleibt_trotz_bestand_bis_neue_ware(c):
    zugang(c, "Salami", 5)
    tuete(c, "Reh", "Keule", 900)
    api(c, "kunde_anlegen", name="Fritz")
    a = api(c, "bestellung_anlegen", kunde="Fritz", vorbestellung="ja", positionen=[{"produkt": "Salami", "menge": 2}])
    oid = a["angelegt"]["bestellung_id"]
    assert a["angelegt"]["status"] == "Vorbestellt" and frei(c, "Salami") == 5
    # Andere Änderungen (Bestellung, Storno, Lieferung) wecken sie nicht
    api(c, "kunde_anlegen", name="Gerd")
    g = api(c, "bestellung_anlegen", kunde="Gerd", positionen=[{"wildart": "Reh", "teil": "Keule", "menge": 1}])
    api(c, "stornieren", bestellung_id=g["angelegt"]["bestellung_id"])
    c.post("/erinnerung", data={"tage": "0"})
    assert api(c, "bestellungen", filter="vorbestellt")["anzahl"] == 1
    # Auch neue Ware wandelt nicht um
    zugang(c, "Salami", 1)
    assert api(c, "bestellungen", filter="vorbestellt")["anzahl"] == 1
    assert frei(c, "Salami") == 6


def test_umwandeln_direkt_in_der_liste(c):
    zugang(c, "Salami", 3)
    api(c, "kunde_anlegen", name="Hans")
    oid = api(c, "bestellung_anlegen", kunde="Hans", vorbestellung="ja",
              positionen=[{"produkt": "Salami", "menge": 2}])["angelegt"]["bestellung_id"]
    html = c.get("/bestellungen?filter=vorbestellt").get_data(as_text=True)
    assert f"/bestellungen/{oid}/aktivieren" in html and "umwandeln</button>" in html
    r = c.post(f"/bestellungen/{oid}/aktivieren", data={"zurueck": "/bestellungen?filter=vorbestellt"})
    assert r.headers["Location"].startswith("/bestellungen?filter=vorbestellt&m=") and "f=1" not in r.headers["Location"]
    assert frei(c, "Salami") == 1


def test_vorbestellung_bezahlen(c):
    api(c, "kunde_anlegen", name="Ida")
    oid = api(c, "bestellung_anlegen", kunde="Ida", vorbestellung="ja",
              positionen=[{"produkt": "Salami", "menge": 2}])["angelegt"]["bestellung_id"]
    html = c.get(f"/bestellungen/{oid}").get_data(as_text=True)
    assert "Vorauszahlung" in html and "Bezahlt (" in html
    c.post(f"/bestellungen/{oid}/bezahlt")
    assert "✓ Bezahlt" in c.get(f"/bestellungen/{oid}").get_data(as_text=True)
    assert "✓ bezahlt" in c.get("/bestellungen?filter=vorbestellt").get_data(as_text=True)
    # Mit Fleischwunsch: nur Betrag erfassen
    p = api(c, "bestellung_anlegen", kunde="Ida", vorbestellung="ja",
            positionen=[{"wildart": "Reh", "teil": "Keule", "menge": 1}])["angelegt"]["bestellung_id"]
    c.post(f"/bestellungen/{p}/erhalten", data={"betrag": "25", "art": "teil"})
    html = c.get(f"/bestellungen/{p}").get_data(as_text=True)
    assert "25,00 € bezahlt" in html.replace("\xa0", " ")


def test_bezahlte_bestellung_teilen_uebertraegt_zahlung(c):
    zugang(c, "Salami", 4)
    api(c, "kunde_anlegen", name="Jan")
    oid = api(c, "bestellung_anlegen", kunde="Jan", positionen=[{"produkt": "Salami", "menge": 4}])["angelegt"]["bestellung_id"]
    c.post(f"/bestellungen/{oid}/bezahlt")
    r = api(c, "zurueckstellen", bestellung_id=oid, positionen=[{"produkt": "Salami", "menge": 1}])
    vk = c.application.config["VERKAUF"]
    alt, neu = vk.bestellung(oid), vk.bestellung(r["vorbestellung"]["bestellung_id"])
    assert alt["bezahlt"] and alt["bezahlt_cent"] == alt["summe_cent"]
    assert neu["bezahlt"] and neu["zahlungen"][0]["notiz"] == f"übertragen von #{oid}"


def test_vorbestellung_aendern_ohne_lager(c):
    import re
    api(c, "kunde_anlegen", name="Dora")
    a = api(c, "bestellung_anlegen", kunde="Dora", vorbestellung=True,
            positionen=[{"produkt": "Salami", "menge": 2}, {"wildart": "Reh", "teil": "Rücken", "menge": 1}])
    oid = a["angelegt"]["bestellung_id"]
    html = c.get(f"/bestellungen/{oid}").get_data(as_text=True)
    assert "Vorbestellung ändern" in html and ">Reh</option>" in html
    b = api(c, "bestellungen", filter="vorbestellt")["bestellungen"][0]
    pos = re.search(r'name="m(\d+)"', html).group(1)
    wid = re.search(r'name="u(\d+)"', html).group(1)
    pid = re.search(r'<option value="(\d+)" data-frei="100">Landjäger', html)
    pid = pid.group(1) if pid else re.findall(r'<option value="(\d+)" data-frei="100">', html)[1]
    # Salami auf 5 (kein Lager nötig), Rehrücken auf 2, neues Produkt und neues Fleisch dazu
    r = c.post(f"/bestellungen/{oid}/aendern", data={f"m{pos}": "5", f"u{wid}": "2", "neu_produkt": pid, "neu_menge": "3",
                                                     "x_art": "Schwarzwild", "x_teil": "Keule", "x_menge": "1"})
    assert "f=1" not in r.headers["Location"], r.headers["Location"]
    b = {x["bestellung_id"]: x for x in api(c, "bestellungen", filter="vorbestellt")["bestellungen"]}[oid]
    text = " | ".join(b["positionen"])
    assert "5 × Salami" in text and "2 × Reh Rücken" in text and "1 × Schwarzwild Keule" in text
    assert len(b["positionen"]) == 4
    # Gleiches Fleisch nochmal: wird zusammengezählt; Rohware geht nicht
    c.post(f"/bestellungen/{oid}/aendern", data={"x_art": "Schwarzwild", "x_teil": "Keule", "x_menge": "2"})
    b = {x["bestellung_id"]: x for x in api(c, "bestellungen", filter="vorbestellt")["bestellungen"]}[oid]
    assert "3 × Schwarzwild Keule" in " | ".join(b["positionen"])
    assert "f=1" in c.post(f"/bestellungen/{oid}/aendern",
                           data={"x_art": "Schwarzwild", "x_teil": "Hack", "x_menge": "1"}).headers["Location"]
    # Entfernen mit 0; Status bleibt Vorbestellung, nichts reserviert
    html = c.get(f"/bestellungen/{oid}").get_data(as_text=True)
    weg = {f"m{p}": "0" for p in re.findall(r'name="m(\d+)"', html)}
    c.post(f"/bestellungen/{oid}/aendern", data=weg)
    b = {x["bestellung_id"]: x for x in api(c, "bestellungen", filter="vorbestellt")["bestellungen"]}[oid]
    assert all("Salami" not in p for p in b["positionen"]) and frei(c, "Salami") == 0
    # Alles entfernen geht nicht
    html = c.get(f"/bestellungen/{oid}").get_data(as_text=True)
    alles = {f"u{w}": "0" for w in re.findall(r'name="u(\d+)"', html)}
    assert "f=1" in c.post(f"/bestellungen/{oid}/aendern", data=alles).headers["Location"]


def test_vorbestellung_aendern_per_api(c):
    api(c, "kunde_anlegen", name="Ede")
    oid = api(c, "bestellung_anlegen", kunde="Ede", vorbestellung=True,
              positionen=[{"wildart": "Reh", "teil": "Keule", "menge": 1}])["angelegt"]["bestellung_id"]
    r = api(c, "bestellung_aendern", bestellung_id=oid, produkt="Salami", menge=4)
    assert r["ok"], r
    r = api(c, "bestellung_aendern", bestellung_id=oid, wildart="Reh", teil="Keule", menge=3)
    assert r["ok"] and any("3 × Reh Keule" in p for p in r["geaendert"]["positionen"]), r
    r = api(c, "bestellung_aendern", bestellung_id=oid, wildart="Reh", teil="Keule", menge=0)
    assert r["ok"] and all("Reh" not in p for p in r["geaendert"]["positionen"]), r
    # Bei offenen Bestellungen kein Fleischwunsch
    zugang(c, "Salami", 1)
    oid2 = api(c, "bestellung_anlegen", kunde="Ede", positionen=[{"produkt": "Salami", "menge": 1}])["angelegt"]["bestellung_id"]
    r = api(c, "bestellung_aendern", bestellung_id=oid2, wildart="Reh", teil="Keule", menge=1)
    assert not r["ok"]


def test_vorbestellungen_zusammen(c):
    zugang(c, "Salami", 1)
    api(c, "fleischpreis", wildart="Reh", teil="Rücken", preis_kg="30")
    tuete(c, "Reh Bock", "Rücken", 800)
    tuete(c, "Reh Ricke", "Rücken", 600)
    api(c, "kunde_anlegen", name="Fritz")
    api(c, "kunde_anlegen", name="Gerda")
    a = api(c, "bestellung_anlegen", kunde="Fritz", vorbestellung=True,
            positionen=[{"produkt": "Salami", "menge": 2}, {"wildart": "Reh", "teil": "Rücken", "menge": 1}])
    api(c, "bestellung_anlegen", kunde="Gerda", vorbestellung=True,
        positionen=[{"produkt": "Salami", "menge": 1}, {"wildart": "Reh", "teil": "Rücken", "menge": 2},
                    {"wildart": "Damwild", "teil": "Keule", "menge": 1}])
    assert api(c, "bezahlt", bestellung_id=a["angelegt"]["bestellung_id"], betrag="10")["ok"]
    z = api(c, "bestellungen", filter="vorbestellt")["zusammen"]
    assert any(w.startswith("3 × Salami (frei 1)") for w in z["waren"]), z
    # 3 Tüten × Ø 700 g × 30 €/kg = 63 €
    assert "3 × Reh Rücken (frei 2) – ca. 63,00" in " | ".join(z["waren"]), z
    assert "Damwild Keule" in " | ".join(z["waren"]) and z["schon_angezahlt"].startswith("10,00")
    html = c.get("/bestellungen?filter=vorbestellt").get_data(as_text=True)
    assert "Alle 2 Vorbestellungen zusammen" in html and "Ø 700 g je Tüte" in html and "kein Kilopreis hinterlegt" in html
    assert "Vorbestellungen zusammen" not in c.get("/bestellungen").get_data(as_text=True)
