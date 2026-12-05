"""Hack: Reh-/Schwarzwild-Hack ist Rohware für die Wurst, verkauft wird nur „Gemischt Hack“."""
from test_verkauf import api, c, tuete, uhr  # noqa: F401


def test_rohware_hack_nicht_bestellbar(c):
    roh = tuete(c, "Reh", "Hack")
    tuete(c, "Schwarzwild Frili", "Hack", 4200)
    fertig = tuete(c, "Gemischt", "Hack", 500)
    api(c, "kunde_anlegen", name="Lutz Feld")
    b = api(c, "bestand", suche="hack")
    assert b["fleisch"] == [{"wildart": "Gemischt", "teil": "Hack", "freie_tueten": 1, "kg_gewogen": 0.5,
                             "gewogene_tueten": 1, "aelteste_vom": "2026-11-08"}]
    assert {(r["wildart"], r["tueten"], r["kg_gewogen"], r["ungewogene_tueten"])
            for r in b["rohware_nicht_verkaeuflich"]} == {("Reh", 1, 0.0, 1), ("Schwarzwild Frili", 1, 4.2, 0)}
    for art in ("Reh", "Schwarzwild"):
        f = api(c, "bestellung_anlegen", kunde="Lutz Feld", positionen=[{"wildart": art, "teil": "Hack"}])
        assert f["fehler"] == "rohware_nicht_verkaeuflich"
        v = api(c, "bestellung_anlegen", kunde="Lutz Feld", vorbestellung="ja",
                positionen=[{"wildart": art, "teil": "Hack"}])
        assert v["fehler"] == "rohware_nicht_verkaeuflich"
    api(c, "fleischpreis", wildart="Gemischt", teil="Hack", preis_kg="16")
    o = api(c, "bestellung_anlegen", kunde="Lutz Feld", positionen=[{"wildart": "gemischt", "teil": "hack"}])
    assert o["ok"] and f"W-{fertig:06d}" in o["angelegt"]["positionen"][0] and o["angelegt"]["summe"] == "8,00 €"
    assert f"W-{roh:06d}" not in str(o)


def test_gewicht_nachtragen(c):
    roh = tuete(c, "Reh", "Hack")
    letzte = tuete(c, "Schwarzwild", "Hack")
    g = api(c, "gewicht", tuete=f"W-{roh:06d}", gewicht="5,2 kg")
    assert g["ok"] and g["gewicht_g"] == 5200 and g["vorher_g"] is None
    assert api(c, "gewicht", gewicht="3 kilo 400")["tuete"] == f"W-{letzte:06d}"
    assert api(c, "gewicht", tuete=str(roh), gewicht="5300 g")["vorher_g"] == 5200
    assert api(c, "gewicht", tuete="W-999999", gewicht="1 kg")["fehler"] == "tuete_unbekannt"
    assert api(c, "gewicht", tuete=str(roh), gewicht="viel")["fehler"] == "gewicht_ungueltig"
    roh_bestand = {r["wildart"]: r["kg_gewogen"] for r in api(c, "bestand")["rohware_nicht_verkaeuflich"]}
    assert roh_bestand == {"Reh": 5.3, "Schwarzwild": 3.4}


def test_rohware_auf_fleischseite(c):
    c.post("/api/wildart", json={"art": "Reh"})
    n = int(c.post("/api/anlegen", json={"teil": "Hack", "gewicht_g": 5200}).get_json()["nummer"])
    c.post(f"/api/gedruckt/{n}")
    m = int(c.post("/api/anlegen", json={"teil": "Hack"}).get_json()["nummer"])
    c.post(f"/api/gedruckt/{m}")
    html = c.get("/fleisch").get_data(as_text=True)
    assert "Rohware für die Wurst" in html and "2 Tüten · 5,2 kg gewogen" in html and "1 ohne Gewicht" in html
    assert "Bitte wiegen" in c.get(f"/s/{m}").get_data(as_text=True)


def test_filter_kennt_gemischt_und_hack(c):
    html = c.get("/fleisch").get_data(as_text=True)
    filt = html.split('name="art"')[1].split("</select>")[0]
    assert ">Gemischt</option>" in filt
    assert ">Hack</option>" in html.split('name="teil"')[1].split("</select>")[0]
    assert c.get("/fleisch?art=Gemischt&teil=Hack").status_code == 200


def test_wiegen_liste_und_ruecksprung(c):
    c.post("/api/wildart", json={"art": "Schwarzwild"})
    nummern = []
    for teil in ("Hack", "Hack", "Hack mager"):
        n = int(c.post("/api/anlegen", json={"teil": teil}).get_json()["nummer"])
        c.post(f"/api/gedruckt/{n}")
        nummern.append(n)
    html = c.get("/fleisch").get_data(as_text=True)
    assert "/wiegen?art=Schwarzwild&amp;teil=Hack" in html and "Schwarzwild Hack mager" in html
    html = c.get("/wiegen?art=Schwarzwild&teil=Hack").get_data(as_text=True)
    assert html.count('name="g') == 2
    # Tüte öffnen und zurück
    html = c.get(f"/s/{nummern[0]}?zurueck=/wiegen?art%3DSchwarzwild%26teil%3DHack").get_data(as_text=True)
    assert "Zurück zur Liste" in html
    r = c.post(f"/s/{nummern[0]}/gewicht", data={"gramm": "4200", "zurueck": "/wiegen?art=Schwarzwild&teil=Hack"})
    assert r.headers["Location"].startswith("/wiegen?art=Schwarzwild&teil=Hack&m=")
    assert c.post(f"/s/{nummern[0]}/gewicht", data={"gramm": "1", "zurueck": "//boese.de"}).headers["Location"].startswith("/s/")
    # Mehrere auf einmal
    c.post("/wiegen", data={"art": "Schwarzwild", "teil": "Hack", f"g{nummern[1]}": "3900"})
    assert "Alle Tüten" in c.get("/wiegen?art=Schwarzwild&teil=Hack").get_data(as_text=True)
    # Hack mager ist auch Rohware, Gemischt Hack mager nicht
    from verkauf import ist_rohware
    assert ist_rohware("Reh", "Hack mager") and not ist_rohware("Gemischt", "Hack durchwachsen")
    assert "nur ohne Gewicht" in c.get("/fleisch?ohne_gewicht=1").get_data(as_text=True)
