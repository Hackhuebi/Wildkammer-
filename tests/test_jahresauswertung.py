import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).parent))
from test_verkauf import api, c, tuete, uhr, zugang  # noqa: F401,E402

BERLIN = ZoneInfo("Europe/Berlin")


def am(uhr, j, m, t):
    uhr.t = datetime(j, m, t, 12, 0, tzinfo=BERLIN)


def daten(c, uhr):
    api(c, "kunde_anlegen", name="Anna")
    api(c, "kunde_anlegen", name="Bernd")
    api(c, "fleischpreis", wildart="Reh", teil="Rücken", preis_kg="40")
    api(c, "fleischpreis", wildart="Schwarzwild", teil="Keule", preis_kg="20")
    # Vorjahr: 1 Bestellung Salami
    am(uhr, 2025, 6, 1)
    zugang(c, "Salami", 4)
    api(c, "bestellung_anlegen", kunde="Anna", positionen=[{"produkt": "Salami", "menge": 1}])
    # Dieses Jahr (März = Jagdjahr 2025/26, Mai = Jagdjahr 2026/27)
    am(uhr, 2026, 3, 10)
    tuete(c, "Reh Bock", "Rücken", 800)
    api(c, "bestellung_anlegen", kunde="Bernd", positionen=[{"wildart": "Reh", "teil": "Rücken", "menge": 1}])
    am(uhr, 2026, 5, 20)
    tuete(c, "Schwarzwild", "Keule", 1500)
    tuete(c, "Schwarzwild", "Keule", 1000)
    zugang(c, "Rapshonig", 3)
    o = api(c, "bestellung_anlegen", kunde="Anna", positionen=[
        {"wildart": "Schwarzwild", "teil": "Keule", "menge": 1}, {"produkt": "Salami", "menge": 2},
        {"produkt": "Rapshonig", "menge": 1}])["angelegt"]["bestellung_id"]
    api(c, "bezahlt", bestellung_id=o, betrag="20")
    storno = api(c, "bestellung_anlegen", kunde="Bernd", positionen=[{"produkt": "Salami", "menge": 1}])
    api(c, "stornieren", bestellung_id=storno["angelegt"]["bestellung_id"])
    api(c, "bestellung_anlegen", kunde="Bernd", vorbestellung=True, positionen=[{"produkt": "Salami", "menge": 9}])
    am(uhr, 2026, 11, 8)


def test_kalenderjahr(c, uhr):
    daten(c, uhr)
    vk = c.application.config["VERKAUF"]
    a = vk.jahresauswertung(2026)
    k = a["kennzahlen"]
    # Reh 800 g × 40 € = 32 €; Schwarzwild: älteste Tüte (1,5 kg) × 20 € = 30 €; 2 Salami à 16 € + Honig (Preis 0)
    assert k["bestellungen"] == 2 and k["kunden"] == 2
    assert k["umsatz_cent"] == 3200 + 3000 + 3200
    assert k["einnahmen_cent"] == 2000 and k["fleisch_g"] == 2300
    assert a["vorjahr"]["umsatz_cent"] == 1600 and k["umsatz_cent_aenderung"] == round((9400 - 1600) * 100 / 1600)
    w = {x["wildart"]: x for x in a["fleisch"]}
    assert w["Reh"]["stuecke"] == 1 and w["Reh"]["erfasst_g"] == 800 and w["Reh"]["kilopreis_cent"] == 4000
    assert w["Schwarzwild"]["erfasst_tueten"] == 2 and w["Schwarzwild"]["tueten"] == 1 and w["Schwarzwild"]["g"] == 1500
    assert w["Schwarzwild"]["teile"][0] == {"teil": "Keule", "tueten": 1, "g": 1500, "cent": 3000, "kilopreis_cent": 2000}
    ware = {r["name"]: r for r in a["ware"]}
    assert ware["Salami"]["menge"] == 2 and ware["Salami"]["hergestellt"] == 0
    assert ware["Rapshonig"]["hergestellt"] == 3 and ware["Rapshonig"]["kategorie"] == "honig"
    assert [m["monat"] for m in a["monate"]][0] == "2026-01" and len(a["monate"]) == 12
    assert a["monate"][4]["umsatz_cent"] == 6200 and a["monat_max_cent"] == 6200
    assert a["kunden"][0]["name"] == "Anna"


def test_jagdjahr(c, uhr):
    daten(c, uhr)
    vk = c.application.config["VERKAUF"]
    a = vk.jahresauswertung(2026, jagdjahr=True)
    assert (a["von"], a["bis"], a["name"]) == ("2026-04-01", "2027-03-31", "2026/27")
    assert a["kennzahlen"]["bestellungen"] == 1 and [w["wildart"] for w in a["fleisch"]] == ["Schwarzwild"]
    vor = vk.jahresauswertung(2025, jagdjahr=True)
    assert vor["kennzahlen"]["bestellungen"] == 2 and vor["monate"][0]["monat"] == "2025-04"


def test_seite_und_api(c, uhr):
    daten(c, uhr)
    html = c.get("/auswertung/jahr?jahr=2026").get_data(as_text=True)
    assert "Jahr 2026" in html and "Schwarzwild" in html and "Beste Kunden" in html and "2025" in html
    assert "▲ +" in html
    assert "Jahresauswertung ›" in c.get("/auswertung").get_data(as_text=True)
    assert c.get("/auswertung/jahr?jahr=1800").status_code == 303
    r = api(c, "jahresauswertung", jahr="2026.0", jagdjahr="nein")
    assert r["ok"] and r["umsatz"].startswith("94,00 €") and "zu 2025" in r["umsatz"], r
    assert any(x.startswith("Reh: 1 Stück erfasst (800 g)") for x in r["fleisch"]), r
    assert not api(c, "jahresauswertung", jahr="abc")["ok"]
    assert api(c, "jahresauswertung", jagdjahr="ja")["zeitraum"].startswith("Jagdjahr 2026/27")
