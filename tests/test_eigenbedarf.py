"""Eigenbedarf: Wurst und Honig für Julius selbst – im Lager, aber nicht frei."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_verkauf import api, c, uhr, zugang  # noqa: E402,F401


def eigen(c, **daten):
    return c.post("/api/verkauf/eigenbedarf", json=daten).get_json()


def salami(c):
    return next(w for w in api(c, "bestand", suche="salami")["wurst"] if w["produkt"] == "Salami")


def test_zuruecklegen_macht_ware_unbestellbar(c):
    zugang(c, "Salami", 5)
    r = eigen(c, aktion="zuruecklegen", produkt="Salami", menge=3)
    assert r["ok"] and r["fuer_mich_jetzt"] == 3 and "zurückgelegt" in r["sagen"], r
    s = salami(c)
    assert (s["frei"], s["fuer_mich"]) == (2, 3)
    # Bestellen geht nur noch aus den 2 freien
    kid = api(c, "kunde_anlegen", name="Test Kunde")["kunde_id"]
    r = api(c, "bestellung_anlegen", kunde_id=kid, positionen=[{"produkt": "Salami", "menge": 3}])
    assert not r["ok"] and r["fehler"] == "bestand_nicht_ausreichend", r
    assert api(c, "bestellung_anlegen", kunde_id=kid, positionen=[{"produkt": "Salami", "menge": 2}])["ok"]
    # Mehr zurücklegen als frei geht nicht (2 sind jetzt bestellt)
    assert eigen(c, aktion="zuruecklegen", produkt="Salami", menge=1)["fehler"] == "bestand_nicht_ausreichend"


def test_verbraucht_und_freigeben(c):
    zugang(c, "Salami", 5)
    eigen(c, aktion="zuruecklegen", produkt="Salami", menge=3)
    r = eigen(c, aktion="verbraucht", produkt="Salami", menge=1)
    assert r["ok"] and r["fuer_mich_jetzt"] == 2
    s = salami(c)
    assert (s["frei"], s["fuer_mich"]) == (2, 2)          # Lager 4: 2 frei, 2 für mich
    assert eigen(c, aktion="freigeben", produkt="Salami", menge=1)["fuer_mich_jetzt"] == 1
    assert (salami(c)["frei"], salami(c)["fuer_mich"]) == (3, 1)
    assert eigen(c, aktion="verbraucht", produkt="Salami", menge=5)["fehler"] == "menge_ungueltig"
    r = eigen(c)
    assert r["fuer_mich"] == [{"produkt": "Salami", "fuer_mich": 1, "einheit": r["fuer_mich"][0]["einheit"]}]
    assert "1 × Salami" in r["sagen"]


def test_eigenverbrauch_nimmt_zuerst_vom_eigenbedarf(c):
    zugang(c, "Salami", 5)
    eigen(c, aktion="zuruecklegen", produkt="Salami", menge=2)
    api(c, "wurst_entnahme", produkt="Salami", menge=1)                      # Standard: Eigenverbrauch
    assert (salami(c)["frei"], salami(c)["fuer_mich"]) == (3, 1)
    api(c, "wurst_entnahme", produkt="Salami", menge=1, grund="Geschenk")    # Geschenk: aus dem Freien
    assert (salami(c)["frei"], salami(c)["fuer_mich"]) == (2, 1)
    api(c, "wurst_entnahme", produkt="Salami", menge=3, grund="Verdorben")   # reicht nicht: Rest vom Eigenbedarf
    assert (salami(c)["frei"], salami(c)["fuer_mich"]) == (0, 0)


def test_seite_fuer_mich(c):
    zugang(c, "Salami", 5)
    laden = c.get("/wurst").text
    assert "Für mich" in laden and 'class="reiter"' in laden
    seite = c.get("/wurst/fuer-mich").text
    assert "Noch nichts für dich zurückgelegt" in seite
    pid = re.search(r'<option value="(\d+)">Salami \(5 frei\)', seite).group(1)
    r = c.post("/wurst/fuer-mich", data={"pid": pid, "menge": "2"})
    assert r.status_code == 303 and "zur%C3%BCckgelegt" in r.headers["Location"] or "zurückgelegt" in r.headers["Location"]
    seite = c.get("/wurst/fuer-mich").text
    assert "Gegessen" in seite and "In den Verkauf" in seite and 'class="marke-zahl">2<' in seite
    assert "2 für mich" in c.get("/wurst").text
    c.post(f"/wurst/fuer-mich/{pid}", data={"menge": "1", "aktion": "verbraucht"})
    seite = c.get("/wurst/fuer-mich").text
    assert "Zuletzt selbst verbraucht" in seite and 'class="marke-zahl">1<' in seite
    c.post(f"/wurst/fuer-mich/{pid}", data={"menge": "1", "aktion": "freigeben"})
    assert "Noch nichts für dich zurückgelegt" in c.get("/wurst/fuer-mich").text
    assert salami(c)["frei"] == 4
