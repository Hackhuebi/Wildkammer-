import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_verkauf import api, c, tuete, uhr, zugang  # noqa: F401,E402


def test_nachdruck_fleisch_und_wurst(c):
    fleisch, wurst = [], []
    c.application.config["DRUCKEN"] = lambda e: fleisch.append(e) or True
    c.application.config["WURST_DRUCKEN"] = lambda e: wurst.append(e) or True
    n = tuete(c, "Reh", "Keule", 900)
    r = api(c, "nachdrucken", nummer=f"W-{n:06d}")
    assert r["gedruckt"] and int(fleisch[-1]["nummer"]) == n
    # Wurstpackung anlegen über Druckauftrag
    a = c.post("/api/wurst/druckauftrag", json={"produkt": "Salami"}).get_json()
    c.post(f"/api/wurst/gedruckt/{a['auftrag']}")
    r = api(c, "nachdrucken", nummer=a["code"])
    assert r["gedruckt"] and wurst[-1]["code"] == a["code"] and wurst[-1]["zeile1"] == "Salami"
    html = c.get(f"/w/{a['nummer']}").get_data(as_text=True)
    assert "Etikett nochmal drucken" in html
    assert "f=1" not in c.post(f"/w/{a['nummer']}/drucken").headers["Location"]
    # Suchen öffnet nur, lagert nichts aus
    assert c.get(f"/finden?n=W-{n:06d}").headers["Location"].endswith(f"/s/{n}")
    assert c.get(f"/finden?n={a['code']}").headers["Location"].endswith(f"/w/{a['nummer']}")
    assert "nicht erkannt" in c.get(c.get("/finden?n=xyz").headers["Location"]).get_data(as_text=True)
    assert api(c, "nachdrucken", nummer="W-999999")["ok"] is False
