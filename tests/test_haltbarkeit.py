import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "wildkammer" / "app"))
from test_verkauf import c, uhr  # noqa: F401,E402

import erinnerung  # noqa: E402
import haltbar  # noqa: E402


def _tuete(c, art, teil):
    c.post("/api/wildart", json={"art": art})
    t = c.post("/api/anlegen", json={"teil": teil}).get_json()
    c.post(f"/api/gedruckt/{int(t['nummer'])}")
    return int(t["nummer"])


def test_plus_monate():
    assert haltbar.plus_monate("2026-01-31", 1) == date(2026, 2, 28)
    assert haltbar.plus_monate("2026-11-08", 12) == date(2027, 11, 8)
    assert haltbar.plus_monate("2026-08-15", 6) == date(2027, 2, 15)
    assert haltbar.teilname("4x Schnitzel") == "schnitzel"


def test_allgemein_je_teil_und_je_tuete(c, uhr):
    vk = c.application.config["VERKAUF"]
    keule = _tuete(c, "Reh", "Keule")       # eingepackt 08.11.2026
    hack = _tuete(c, "Reh", "Hack")
    ruecken = _tuete(c, "Reh", "Rücken")
    h = haltbar.Haltbarkeit(vk)
    assert h.monate() == 12 and h.push()
    # Einstellungen: allgemein 9, Hack 4
    r = c.post("/haltbarkeit", data={"monate": "9", "push": "1",
                                    **{f"teil_{i}": ("4" if n == "Hack" else "") for i, n in enumerate(
                                        sorted(set(__import__("teile").STANDARD), key=str.casefold))}})
    assert r.status_code == 303 and "f=1" not in r.headers["Location"]
    assert h.monate() == 9 and h.je_teil() == {"hack": 4}
    heute = uhr().date()
    assert h.info(vk.d.paket(keule), heute)["bis"] == "2027-08-08"
    assert h.info(vk.d.paket(hack), heute) == {"bis": "2027-03-08", "herkunft": "teil", "monate": 4, "tage": 120}
    # Eigenes Datum an der Tüte geht vor
    c.post(f"/s/{ruecken}/haltbar", data={"bis": "2026-12-01"})
    assert h.info(vk.d.paket(ruecken), heute)["herkunft"] == "tuete"
    html = c.get(f"/s/{ruecken}").get_data(as_text=True)
    assert "Verbrauchen bis" in html and "01.12.2026" in html and "eigenes Datum" in html
    # Schnellwahl: 3 Monate ab Einpackdatum
    c.post(f"/s/{keule}/haltbar", data={"plus": "3"})
    assert vk.d.paket(keule)["verbrauchen_bis"] == "2027-02-08"
    c.post(f"/s/{keule}/haltbar", data={"standard": "1"})
    assert vk.d.paket(keule)["verbrauchen_bis"] is None
    # 20 Tage später: Rücken ist fällig, der Rest nicht
    uhr.t += timedelta(days=30)
    abgelaufen, bald = h.lager(uhr().date())
    assert [p["id"] for p in abgelaufen] == [ruecken] and bald == []
    html = c.get("/").get_data(as_text=True)
    assert "1</span>" in html and "Tüte über der Haltbarkeit" in html
    assert ">fällig</span>" in c.get("/fleisch").get_data(as_text=True)
    seite = c.get("/haltbarkeit").get_data(as_text=True)
    assert "Fällig (1)" in seite and "Rücken" in seite and 'value="4"' in seite
    # Hack wird in 14 Tagen fällig → „bald“
    uhr.t = uhr.t.replace(year=2027, month=2, day=25)
    abgelaufen, bald = h.lager(uhr().date())
    assert hack in [p["id"] for p in bald]


def test_ungueltige_monate(c):
    r = c.post("/haltbarkeit", data={"monate": "0"})
    assert "f=1" in r.headers["Location"]


def test_push_einmal_je_tuete(c, uhr):
    vk = c.application.config["VERKAUF"]
    nummer = _tuete(c, "Schwarzwild", "Keule")
    vk.einstellung_setzen("erinnerung_ziel", "mobile_app_test")
    gesendet = []
    anfrage = lambda url, daten=None: gesendet.append(daten)  # noqa: E731
    uhr.t += timedelta(days=400)
    uhr.t = uhr.t.replace(hour=19)
    assert erinnerung.haltbar_warnen(vk, anfrage=anfrage) == 1
    assert "1 Tüte über der Haltbarkeit" in gesendet[0]["title"] and "Schwarzwild Keule" in gesendet[0]["message"]
    # Am selben Tag nicht nochmal, am nächsten Tag nicht für dieselbe Tüte
    assert erinnerung.haltbar_warnen(vk, anfrage=anfrage) is None
    uhr.t += timedelta(days=1)
    assert erinnerung.haltbar_warnen(vk, anfrage=anfrage) == 0 and len(gesendet) == 1
    # Neues Datum gesetzt und wieder abgelaufen: darf erneut gemeldet werden
    vk.d.verbrauchen_bis_setzen(nummer, (uhr().date() - timedelta(days=1)).isoformat())
    uhr.t += timedelta(days=1)
    assert erinnerung.haltbar_warnen(vk, anfrage=anfrage) == 1
    # Abgeschaltet: keine Nachricht
    c.post("/haltbarkeit", data={"monate": "12"})
    assert not haltbar.Haltbarkeit(vk).push()
    uhr.t += timedelta(days=1)
    assert erinnerung.haltbar_warnen(vk, anfrage=anfrage) is None


def test_uebersicht_kacheln_und_api(c, uhr):
    import sys as _s
    from pathlib import Path as _P
    _s.path.insert(0, str(_P(__file__).parent))
    from test_verkauf import api
    vk = c.application.config["VERKAUF"]
    a = _tuete(c, "Reh", "Keule")
    b = _tuete(c, "Reh", "Hack")
    _tuete(c, "Reh", "Rücken")
    vk.d.verbrauchen_bis_setzen(a, "2026-11-01")                     # schon fällig
    vk.d.verbrauchen_bis_setzen(b, "2026-11-15")                     # in 7 Tagen
    html = c.get("/fleisch").get_data(as_text=True)
    assert "haltbar-balken" in html and "<b>1</b> <span class=\"leise\">fällig</span>" in html and "<b>1</b> <span class=\"leise\">in Ordnung</span>" in html
    seite = c.get("/haltbarkeit").get_data(as_text=True)
    assert "Fällig (1)" in seite and "In den nächsten 14 Tagen (1)" in seite and "Später (1)" in seite
    assert "in 7 Tagen" in seite and "seit 7 Tagen" in seite
    r = api(c, "haltbarkeit")
    assert r["ok"] and r["anzahl"] == {"faellig": 1, "bald": 1, "monate": 0, "spaeter": 1}
    assert r["faellig"][0]["teil"] == "Keule" and r["sagen"].startswith("1 Tüte ist fällig: Reh Keule")


def test_frei_getippt_lachs_wildart_und_buendel(c, uhr):
    vk = c.application.config["VERKAUF"]
    lachs = [_tuete(c, "Wildlachs", "Lachs") for _ in range(3)]
    _tuete(c, "Reh", "Keule")
    seite = c.get("/haltbarkeit?einstellungen=1").get_data(as_text=True)
    assert ">Lachs</span>" in seite and ">Wildlachs</span>" in seite          # stehen in den Einstellungen
    assert "3 Tüten" in seite                                                # gleiche Tüten als eine Zeile
    # Wildart Wildlachs: 3 Monate
    import re
    arten = re.findall(r'name="(art_\d+)"[^>]*aria-label="([^:"]+):', seite)
    feld = next(n for n, name in arten if name == "Wildlachs")
    c.post("/haltbarkeit", data={"monate": "12", feld: "3"})
    h = haltbar.Haltbarkeit(vk)
    info = h.info(vk.d.paket(lachs[0]), uhr().date())
    assert info["herkunft"] == "art" and info["monate"] == 3 and info["bis"] == "2027-02-08"
    assert h.info(vk.d.paket(lachs[0]) | {"art": "Reh"}, uhr().date())["herkunft"] == "allgemein"
    # Teilstück geht vor Wildart, eigenes Datum vor allem
    teile_ = re.findall(r'name="(teil_\d+)"[^>]*aria-label="([^:"]+):', c.get("/haltbarkeit").get_data(as_text=True))
    c.post("/haltbarkeit", data={"monate": "12", feld: "3", next(n for n, name in teile_ if name == "Lachs"): "2"})
    assert h.info(vk.d.paket(lachs[0]), uhr().date())["herkunft"] == "teil"
    c.post(f"/s/{lachs[1]}/haltbar", data={"bis": "2027-06-01"})
    assert h.info(vk.d.paket(lachs[1]), uhr().date())["herkunft"] == "tuete"
    seite = c.get("/haltbarkeit").get_data(as_text=True)
    assert "2 Tüten" in seite and "eigenes Datum" in seite
    assert "2 Monate (Lachs)" in c.get(f"/s/{lachs[0]}").get_data(as_text=True)
