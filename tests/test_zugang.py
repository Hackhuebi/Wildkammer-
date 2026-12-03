import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "wildkammer" / "app"))
import zugang  # noqa: E402

INGRESS = {"REMOTE_ADDR": zugang.INGRESS}
LAN = {"REMOTE_ADDR": "192.168.178.23"}


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("WILDKAMMER_ZUGANG", "an")
    from web import erstelle_app
    return erstelle_app(tmp_path / "z.db")


def pin(app):
    c = app.test_client()
    html = c.get("/zugang", environ_base=INGRESS).get_data(as_text=True)
    import re
    return re.search(r"letter-spacing:.3em;margin:8px 0\"><b>(\d+)</b>", html).group(1)


def test_ingress_frei_lan_braucht_pin(app):
    c = app.test_client()
    assert c.get("/bestellungen", environ_base=INGRESS).status_code == 200
    r = c.get("/s/1", environ_base=LAN)
    assert r.status_code == 303 and "/anmelden?weiter=/s/1" in r.headers["Location"]
    assert c.get("/kunden", environ_base=LAN).status_code == 303
    # API ohne Schlüssel: abgewiesen, auch Schreiben
    r = c.post("/api/verkauf/kunde_anlegen", json={"name": "Eindringling"}, environ_base=LAN)
    assert r.status_code == 401 and r.get_json()["fehler"] == "nicht_angemeldet"
    # PIN-Seite nur in der App
    assert c.get("/zugang", environ_base=LAN).status_code in (303, 403)


def test_schluessel_fuer_home_assistant(app):
    c = app.test_client()
    kopf = {zugang.KOPF: app.config["SCHLUESSEL"]}
    r = c.post("/api/verkauf/kunde_anlegen", json={"name": "Anna"}, headers=kopf, environ_base=LAN)
    assert r.get_json()["ok"]
    r = c.post("/api/verkauf/kunde_anlegen", json={"name": "X"}, headers={zugang.KOPF: "falsch"}, environ_base=LAN)
    assert r.status_code == 401


def test_pin_cookie_und_abmelden(app):
    c = app.test_client()
    p = pin(app)
    r = c.post("/anmelden", data={"pin": "000000" if p != "000000" else "111111", "weiter": "/s/1"}, environ_base=LAN)
    assert "stimmt nicht" in r.get_data(as_text=True)
    r = c.post("/anmelden", data={"pin": p, "weiter": "/kunden"}, environ_base=LAN)
    assert r.status_code == 303 and r.headers["Location"] == "/kunden"
    assert c.get("/kunden", environ_base=LAN).status_code == 200
    # Fremde Weiterleitung wird ignoriert
    r = c.post("/anmelden", data={"pin": p, "weiter": "//boese.example"}, environ_base=LAN)
    assert r.headers["Location"] == "/"
    # Alle abmelden
    app.test_client().post("/zugang", data={"abmelden": "1"}, environ_base=INGRESS)
    assert c.get("/kunden", environ_base=LAN).status_code == 303


def test_neue_pin_und_sperre(app):
    c = app.test_client()
    r = c.post("/zugang", data={"pin": "12"}, environ_base=INGRESS)
    assert "4 bis 8 Ziffern" in r.get_data(as_text=True)
    c.post("/zugang", data={"pin": "4711"}, environ_base=INGRESS)
    assert pin(app) == "4711"
    for _ in range(5):
        c.post("/anmelden", data={"pin": "0000"}, environ_base=LAN)
    r = c.post("/anmelden", data={"pin": "4711"}, environ_base=LAN)
    assert "Zu viele" in r.get_data(as_text=True)


def test_kopf_einfuegen():
    text = ('  rest_command:\n    wild_art:\n      url: http://192.168.178.60:8099/api/wildart\n      method: POST\n'
            '    fremd:\n      url: http://example.org/x\n')
    neu = zugang.kopf_einfuegen(text, "abc")
    import yaml
    d = yaml.safe_load(neu)
    assert d["rest_command"]["wild_art"]["headers"] == {"X-Wildkammer-Schluessel": "abc"}
    assert "headers" not in d["rest_command"]["fremd"]


def test_echte_pakete_bekommen_kopf():
    import yaml
    for name in ("wildetikett.yaml", "wildkammer_verkauf.yaml"):
        pfad = Path(__file__).parent.parent / "wildkammer" / "pakete" / name
        d = yaml.safe_load(zugang.kopf_einfuegen(pfad.read_text(encoding="utf-8"), "s3cr3t"))
        paket = next(iter(d.values()))
        for nm, rc in paket["rest_command"].items():
            assert rc["headers"]["X-Wildkammer-Schluessel"] == "s3cr3t", nm


def test_schluessel_bleibt(tmp_path):
    a = zugang.schluessel_laden(tmp_path / "k")
    assert a == zugang.schluessel_laden(tmp_path / "k") and len(a) == 64
