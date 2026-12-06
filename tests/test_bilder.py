import base64
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "wildkammer" / "app"))
import bilder  # noqa: E402
import zugang  # noqa: E402

VORLAGEN = Path(__file__).parent.parent / "wildkammer" / "bilder"
PNG = (VORLAGEN / "huebijagd.png").read_bytes()
B64 = base64.b64encode(PNG).decode()
LAN = {"REMOTE_ADDR": "192.168.178.23"}


def test_name_pruefen():
    assert bilder.name_pruefen("Hübijagd") == "huebijagd"
    assert bilder.name_pruefen("Tüten Aufkleber") == "tueten-aufkleber"
    for falsch in ("", "../geheim", "a/b", "x" * 41, ".versteckt"):
        with pytest.raises(bilder.BildFehler):
            bilder.name_pruefen(falsch)


def test_speichern_laden_liste(tmp_path):
    assert bilder.speichern(tmp_path, "Logo", B64) == "logo"
    assert bilder.speichern(tmp_path, "logo2", "data:image/png;base64," + B64) == "logo2"
    assert bilder.liste(tmp_path) == ["logo", "logo2"]
    assert bilder.laden(tmp_path, "logo") == "data:image/png;base64," + B64
    with pytest.raises(bilder.BildFehler, match="bild_unbekannt"):
        bilder.laden(tmp_path, "fehlt")


def test_kein_bild_und_zu_gross(tmp_path):
    for daten in ("", "kein base64!", base64.b64encode(b"<svg></svg>").decode()):
        with pytest.raises(bilder.BildFehler, match="kein_bild"):
            bilder.speichern(tmp_path, "x", daten)
    gross = base64.b64encode(PNG[:8] + b"0" * (bilder.GROESSE_MAX + 1)).decode()
    with pytest.raises(bilder.BildFehler, match="zu_gross"):
        bilder.speichern(tmp_path, "x", gross)


def test_vorlagen_ueberschreiben_eigene_nicht(tmp_path):
    ziel = tmp_path / "bilder"
    assert bilder.vorlagen_einspielen(VORLAGEN, ziel) == ["huebijagd", "huebis-klassisch-quadrat", "huebis-klassisch-quer", "huebis-modern-quadrat", "huebis-modern-quer"]
    (ziel / "huebijagd.png").write_bytes(PNG + b"eigen")
    assert bilder.vorlagen_einspielen(VORLAGEN, ziel) == []
    assert (ziel / "huebijagd.png").read_bytes().endswith(b"eigen")


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("WILDKAMMER_ZUGANG", "an")
    monkeypatch.setenv("WILDKAMMER_BILDER_VORLAGEN", str(VORLAGEN))
    from web import erstelle_app
    return erstelle_app(tmp_path / "z.db")


def test_api_mit_schluessel(app):
    c = app.test_client()
    kopf = {zugang.KOPF: app.config["SCHLUESSEL"]}
    assert c.get("/api/bilder", headers=kopf, environ_base=LAN).get_json() == {"ok": True, "bilder": ["huebijagd", "huebis-klassisch-quadrat", "huebis-klassisch-quer", "huebis-modern-quadrat", "huebis-modern-quer"]}
    r = c.post("/api/bild", json={"name": "Neu", "daten": B64}, headers=kopf, environ_base=LAN).get_json()
    assert r == {"ok": True, "name": "neu"}
    r = c.get("/api/bild/neu", headers=kopf, environ_base=LAN).get_json()
    assert r["ok"] and r["daten"].startswith("data:image/png;base64,")
    r = c.get("/api/bild/fehlt", headers=kopf, environ_base=LAN).get_json()
    assert r["fehler"] == "bild_unbekannt" and r["bilder"] == ["huebijagd", "huebis-klassisch-quadrat", "huebis-klassisch-quer", "huebis-modern-quadrat", "huebis-modern-quer", "neu"]


def test_api_ohne_schluessel_gesperrt(app):
    c = app.test_client()
    assert c.get("/api/bild/huebijagd", environ_base=LAN).status_code == 401
    assert c.post("/api/bild", json={"name": "x", "daten": B64}, environ_base=LAN).status_code == 401


def test_paket_hat_bildskripte():
    import yaml
    text = (Path(__file__).parent.parent / "wildkammer" / "pakete" / "wildetikett.yaml").read_text(encoding="utf-8")
    paket = yaml.safe_load(text)["wildetikett"]
    assert {"wildkammer_bild_drucken", "wildkammer_bild_rendern", "wildkammer_bilder"} <= set(paket["script"])
    druck = paket["script"]["wildkammer_bild_rendern"]["sequence"][1]["repeat"]["sequence"][0]
    assert druck["action"] == "niimbot.print" and druck["data"]["payload"][0]["type"] == "dlimg"


def test_bilder_seite_drucken_hochladen_loeschen(tmp_path, monkeypatch):
    import io
    monkeypatch.setenv("WILDKAMMER_BILDER_VORLAGEN", str(Path(__file__).parent.parent / "wildkammer" / "bilder"))
    from web import erstelle_app
    app = erstelle_app(tmp_path / "b.db")
    gedruckt = []
    app.config["BILD_DRUCKEN"] = lambda name, n, b, h, d: gedruckt.append((name, n, b, h, d)) or n
    c = app.test_client()
    html = c.get("/bilder").get_data(as_text=True)
    assert "huebijagd" in html and "Drucken" in html and "data-stepper" in html
    assert c.get("/bilder/huebijagd/vorschau").mimetype == "image/png"
    assert "Bilder &amp; Aufkleber" in c.get("/mehr").get_data(as_text=True)
    r = c.post("/bilder", data={"bild": "huebijagd", "anzahl": "3"})
    assert gedruckt == [("huebijagd", 3, 50, 50, 3)] and "f=1" not in r.headers["Location"]
    app.config["BILD_DRUCKEN"] = lambda *a: 0
    assert "f=1" in c.post("/bilder", data={"bild": "huebijagd"}).headers["Location"]
    png = (Path(__file__).parent.parent / "wildkammer" / "bilder" / "huebijagd.png").read_bytes()
    r = c.post("/bilder", data={"datei": (io.BytesIO(png), "Mein Logo.png")}, content_type="multipart/form-data")
    assert "mein-logo" in c.get(r.headers["Location"]).get_data(as_text=True)
    r = c.post("/bilder", data={"datei": (io.BytesIO(b"kein bild"), "x.png")}, content_type="multipart/form-data")
    assert "f=1" in r.headers["Location"]
    c.post("/bilder", data={"loeschen": "mein-logo"})
    assert "mein-logo" not in c.get("/bilder").get_data(as_text=True)


def test_format_aus_bildgroesse(tmp_path):
    import struct, zlib
    def png(b, h):
        kopf = struct.pack(">IIBBBBB", b, h, 1, 0, 0, 0, 0)
        return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + kopf + struct.pack(">I", zlib.crc32(b"IHDR" + kopf))
    (tmp_path / "quer.png").write_bytes(png(400, 240))
    (tmp_path / "rund.png").write_bytes(png(400, 400))
    (tmp_path / "klein.png").write_bytes(png(160, 80))
    assert bilder.format_mm(str(tmp_path), "quer") == (50, 30)
    assert bilder.format_mm(str(tmp_path), "rund") == (50, 50)
    assert bilder.format_mm(str(tmp_path), "klein") == (20, 10)
    assert bilder.format_mm(VORLAGEN, "huebis-modern-quer") == (50, 30)


def test_vorlage_wird_aktualisiert_eigene_nicht(tmp_path):
    quelle, ziel = tmp_path / "q", tmp_path / "z"
    quelle.mkdir()
    png = (VORLAGEN / "huebijagd.png").read_bytes()
    (quelle / "logo.png").write_bytes(png)
    (quelle / "fremd.png").write_bytes(png)
    assert bilder.vorlagen_einspielen(str(quelle), str(ziel)) == ["fremd", "logo"]
    assert bilder.vorlagen_einspielen(str(quelle), str(ziel)) == []
    # Nutzer ersetzt "fremd" durch ein eigenes Bild, dann kommt eine neue Fassung beider Vorlagen
    eigen = (VORLAGEN / "huebis-modern-quer.png").read_bytes()
    (ziel / "fremd.png").write_bytes(eigen)
    neu = (VORLAGEN / "huebis-modern-quadrat.png").read_bytes()
    (quelle / "logo.png").write_bytes(neu)
    (quelle / "fremd.png").write_bytes(neu)
    assert bilder.vorlagen_einspielen(str(quelle), str(ziel)) == ["logo"]
    assert (ziel / "logo.png").read_bytes() == neu and (ziel / "fremd.png").read_bytes() == eigen
