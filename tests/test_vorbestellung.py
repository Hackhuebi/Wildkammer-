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
