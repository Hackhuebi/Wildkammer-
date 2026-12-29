import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "wildkammer" / "app"))
from test_verkauf import c, uhr  # noqa: F401,E402

import kategorien  # noqa: E402


def _tuete(c, art, teil, gramm=None):
    c.post("/api/wildart", json={"art": art})
    t = c.post("/api/anlegen", json={"teil": teil, **({"gewicht_g": gramm} if gramm else {})}).get_json()
    c.post(f"/api/gedruckt/{int(t['nummer'])}")
    return int(t["nummer"])


def test_zuordnung():
    k = kategorien.Kategorien(None)
    liste = kategorien.STANDARD
    for art, gruppe in [("Schwarzwild", "Schwarzwild"), ("Schwarzwild Bache", "Schwarzwild"), ("Frischling", "Schwarzwild"),
                        ("Keiler", "Schwarzwild"), ("Schwein", "Schwarzwild"), ("Reh Bock", "Reh"), ("Ricke", "Reh"),
                        ("Zubereitet", "Zubereitet"), ("Gemischt", "Gemischt"), ("Wildlachs", "Wildlachs"),
                        ("gamswild alt", "Gamswild")]:
        assert k.von(art, liste) == gruppe, art


def test_kacheln_und_kategorieansicht(c):
    _tuete(c, "Schwarzwild Bache", "Keule", 1200)
    _tuete(c, "Schwarzwild Frischling", "Keule", 800)
    _tuete(c, "Frischling", "Rücken")
    _tuete(c, "Reh", "Keule")
    _tuete(c, "Wildlachs", "Lachs")
    _tuete(c, "Zubereitet", "Gulasch")
    html = c.get("/fleisch").get_data(as_text=True)
    assert 'class="kategorien"' in html
    for name in ("Schwarzwild", "Reh", "Wildlachs", "Zubereitet"):
        assert f"<span>{name}</span>" in html
    assert "<b>3</b><span>Schwarzwild</span><small>2,0 kg</small>" in html
    seite = c.get("/fleisch?gruppe=Schwarzwild").get_data(as_text=True)
    assert "<h2>Schwarzwild</h2>" in seite and "Bache 1" in seite and "Frischling" in seite
    assert "Übersicht in Tüten" not in seite
    # Teilstück antippen: nur noch diese Tüten
    seite = c.get("/fleisch?gruppe=Schwarzwild&teil=Keule").get_data(as_text=True)
    assert "Schwarzwild · Keule" in seite and seite.count("W-0000") >= 2 and "Rücken</td>" not in seite


def test_kategorien_bearbeiten(c):
    _tuete(c, "Wildlachs", "Lachs")
    _tuete(c, "Ente", "Brust")
    vk = c.application.config["VERKAUF"]
    seite = c.get("/fleisch/kategorien").get_data(as_text=True)
    assert "Eigene Kacheln ohne Kategorie" in seite and "+ Ente" in seite
    k = kategorien.Kategorien(vk)
    form = {}
    for i, kat in enumerate(k.liste()):
        form[f"name_{i}"] = kat["name"]
        form[f"dazu_{i}"] = ", ".join(kat["dazu"])
    # Neue Kategorie Fisch mit Wildlachs, Zubereitet nach oben schieben
    r = c.post("/fleisch/kategorien", data=dict(form, name_neu="Fisch", dazu_neu="Wildlachs, Forelle", tun="hoch:5"))
    assert r.status_code == 303
    namen = [x["name"] for x in k.liste()]
    assert namen[4] == "Zubereitet" and namen[-1] == "Fisch"
    assert k.von("Wildlachs") == "Fisch"
    # Wildart als eigene Kategorie anlegen
    form = {f"name_{i}": x["name"] for i, x in enumerate(k.liste())} | {f"dazu_{i}": ", ".join(x["dazu"]) for i, x in enumerate(k.liste())}
    c.post("/fleisch/kategorien", data=dict(form, tun="anlegen:Ente"))
    assert k.von("Ente") == "Ente" and "Ente" in [x["name"] for x in k.liste()]
    # Doppelter Name wird abgelehnt
    r = c.post("/fleisch/kategorien", data=dict(form, name_neu="Reh", tun="speichern"))
    assert "f=1" in r.headers["Location"]
    # Zurücksetzen
    c.post("/fleisch/kategorien", data={"tun": "standard"})
    assert [x["name"] for x in k.liste()] == [x["name"] for x in kategorien.STANDARD]
