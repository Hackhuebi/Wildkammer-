import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "wildkammer" / "app"))
from test_verkauf import api, c, uhr  # noqa: F401,E402

import textetikett as te  # noqa: E402
from db import Fehler  # noqa: E402

PAKETE = Path(__file__).parent.parent / "wildkammer" / "pakete"


def _passt(lay):
    """Jede Zeile liegt waagerecht im Rand und senkrecht im Etikett."""
    for e in lay["payload"]:
        b = te.breite(e["value"], e["size"])
        assert e["x"] - b / 2 >= te.RAND - 1 and e["x"] + b / 2 <= lay["breite"] - te.RAND + 1, e
        oben, unten = te._hoehen(e["value"], e["size"])
        assert e["y"] - oben >= te.RAND - 1 and e["y"] + unten <= lay["hoehe"] - te.RAND + 1, e


def test_normal_18_pt_und_nur_kleiner_wenn_noetig():
    assert te.NORMAL == 51 and te.pt(te.NORMAL) == 18
    assert te.layout("42")["groesse"] == te.NORMAL                 # nicht größer als 18 pt
    assert te.layout("Gefroren am", "26.12.2026")["groesse"] == te.NORMAL
    # Zu breit für eine Zeile: erst umbrechen, dann bei 18 pt bleiben
    lay = te.layout("Hübis Wildprodukte")
    assert lay["zeilen"] == ["Hübis", "Wildprodukte"] and lay["groesse"] == te.NORMAL
    # Passt auch umbrochen nicht: kleiner
    assert te.layout("Wildschweinbratwurst mit Knoblauch und Bärlauch")["groesse"] < te.NORMAL
    # Auf Wunsch so groß wie möglich
    zahl = te.layout("42", maximal=True)
    assert zahl["groesse"] == te.GROESSE_MAX and len(zahl["zeilen"]) == 1
    _passt(zahl)


def test_layout_passt():
    for text, dt, fmt in [("Reh Rücken", "", "50x30"), ("Hübis Wildprodukte", "26.12.2026", "50x30"),
                          ("Wildschweinbratwurst mit Knoblauch und Bärlauch", "", "50x30"),
                          ("Äpfel\nBirnen\nQuitten", "26.12.2026", "50x50"), ("1234567890123", "", "50x30")]:
        lay = te.layout(text, dt, fmt)
        _passt(lay)
        assert lay["breite"] == 384 and lay["hoehe"] == {"50x30": 240, "50x50": 400}[fmt]
        if dt:
            assert lay["payload"][-1]["value"] == dt
        assert all(e["anchor"] == "ms" for e in lay["payload"])


def test_wie_getippt_so_gedruckt():
    # Kurzer Text bleibt in einer Zeile, eigene Zeilenumbrüche bleiben erhalten
    assert te.layout("Gefroren am", "26.12.2026")["zeilen"] == ["Gefroren am"]
    assert te.layout("Reh\nRücken")["zeilen"] == ["Reh", "Rücken"]
    # Langer Text wird umbrochen statt winzig
    assert len(te.layout("Wildschweinbratwurst mit Knoblauch und Bärlauch")["zeilen"]) == 3


def test_anschrift_bleibt_in_eigenen_zeilen():
    lay = te.layout("Max Mustermann\nMusterweg 7\n12345 Groß Musterdorf")
    assert lay["zeilen"] == ["Max Mustermann", "Musterweg 7", "12345 Groß Musterdorf"]
    assert te.EIGENE_ZEILEN_MIN <= lay["groesse"] < te.NORMAL
    _passt(lay)


def test_fehler():
    for text, kennwort in [("", "text_fehlt"), ("   \n  ", "text_fehlt"), ("x" * 200, "passt_nicht"),
                           ("Donaudampfschifffahrtsgesellschaftskapitänsmütze" * 2, "passt_nicht")]:
        try:
            te.layout(text)
            raise AssertionError(text)
        except Fehler as f:
            assert f.kennwort == kennwort
    try:
        te.datum_text("tag", "2026-02-30")
        raise AssertionError
    except Fehler as f:
        assert f.kennwort == "tag_ungueltig"
    assert te.datum_text("tag", "2027-03-01") == "01.03.2027"  # auch Zukunft, z. B. „haltbar bis“
    assert te.datum_text("keins") == ""


def test_folge_hochzaehlen():
    assert te.folge("Charge 007", 3, True) == ["Charge 007", "Charge 008", "Charge 009"]
    assert te.folge("Kiste 99 A", 2, True) == ["Kiste 99 A", "Kiste 100 A"]
    assert te.folge("Charge 007", 2, False) == ["Charge 007"] * 2
    assert te.folge("ohne Zahl", 2, True) == ["ohne Zahl"] * 2


def test_seite_drucken_und_zuletzt(c):
    gedruckt = []
    c.application.config["TEXT_DRUCKEN"] = lambda l: gedruckt.append(l) or True
    html = c.get("/text").get_data(as_text=True)
    assert "Text-Etikett" in html and "poppins-bold.ttf" in html
    assert "Text-Etikett</a>" in c.get("/mehr").get_data(as_text=True)
    assert "/text" in c.get("/etikett").get_data(as_text=True)
    r = c.post("/text", data={"text": "Kiste 9", "datum_art": "heute", "format": "50x30", "anzahl": "2", "hochzaehlen": "1"})
    assert r.status_code == 303
    assert [l["payload"][0]["value"] for l in gedruckt] == ["Kiste 9", "Kiste 10"]
    assert gedruckt[0]["groesse"] == gedruckt[1]["groesse"]           # gleiche Schrift für die ganze Folge
    assert gedruckt[0]["payload"][-1]["value"] == "08.11.2026"         # Datum von heute (Testuhr)
    html = c.get(r.headers["Location"]).get_data(as_text=True)
    assert "Gedruckt" in html and "Zuletzt" in html and "Kiste 9" in html
    # Zu langer Text: nichts gedruckt, Meldung, Eingabe bleibt stehen
    n = len(gedruckt)
    html = c.post("/text", data={"text": "x" * 120, "datum_art": "keins", "format": "50x30", "anzahl": "1"}).get_data(as_text=True)
    assert len(gedruckt) == n and "Passt nicht aufs Etikett" in html and "x" * 120 in html
    # Drucker streikt
    c.application.config["TEXT_DRUCKEN"] = lambda l: False
    html = c.post("/text", data={"text": "Test", "datum_art": "keins", "format": "50x30", "anzahl": "1"}).get_data(as_text=True)
    assert "nicht gedruckt" in html


def test_vorschau(c):
    a = c.post("/text/vorschau", json={"text": "Charge 007", "anzahl": "3", "hochzaehlen": "ja", "datum_art": "keins"}).get_json()
    assert a["ok"] and a["layout"]["payload"][0]["value"] == "Charge 007" and "Charge 009" in a["hinweis"]
    assert "18 pt" in a["hinweis"] and a["layout"]["groesse"] == te.NORMAL
    a = c.post("/text/vorschau", json={"text": "Charge 007", "schrift": "maximal"}).get_json()
    assert a["layout"]["groesse"] > te.NORMAL
    a = c.post("/text/vorschau", json={"text": "Wildschweinbratwurst mit Knoblauch und Bärlauch"}).get_json()
    assert "kleiner als 18 pt" in a["hinweis"]
    a = c.post("/text/vorschau", json={"text": ""}).get_json()
    assert not a["ok"] and a["fehler"] == "text_fehlt"


def test_textetikett_per_sprache(c):
    gedruckt = []
    c.application.config["TEXT_DRUCKEN"] = lambda l: gedruckt.append(l) or True
    r = api(c, "textetikett", text="Für Oma")
    assert r["ok"] and r["sagen"] == "Gedruckt: „Für Oma“." and r["datum"] == "ohne Datum"
    assert len(gedruckt[0]["payload"]) == 1 and gedruckt[0]["groesse"] == te.NORMAL
    api(c, "textetikett", text="12", schrift="maximal")
    assert gedruckt[-1]["groesse"] > te.NORMAL
    r = api(c, "textetikett", text="Charge 7", anzahl="3", hochzaehlen="ja", datum="heute")
    assert r["texte"] == ["Charge 7", "Charge 8", "Charge 9"] and r["sagen"] == "Gedruckt: „Charge 7“ bis „Charge 9“."
    r = api(c, "textetikett", text="Gefroren\\nam", datum="2026-12-24", format="50x50")
    assert gedruckt[-1]["zeilen"] == ["Gefroren", "am"] and gedruckt[-1]["hoehe"] == 400
    assert "Gefroren · am" in c.get("/text").get_data(as_text=True)    # per Sprache gedruckt steht unter „Zuletzt“
    r = api(c, "textetikett", text="x" * 300)
    assert not r["ok"] and r["fehler"] == "passt_nicht"
    c.application.config["TEXT_DRUCKEN"] = lambda l: False
    r = api(c, "textetikett", text="Test")
    assert r["ok"] and r["gedruckt"] == 0 and r["fehler"] == "drucker_fehler"


def test_ha_skript_und_werkzeug():
    paket = yaml.safe_load((PAKETE / "wildetikett.yaml").read_text(encoding="utf-8"))
    skript = paket["wildetikett"]["script"]["wildkammer_text_rendern"]
    assert "from_json" in skript["sequence"][0]["variables"]["l"]
    druck = skript["sequence"][1]["else"][0]
    assert druck["action"] == "niimbot.print" and druck["data"]["payload"] == "{{ l.payload }}"
    verkauf = (PAKETE / "wildkammer_verkauf.yaml").read_text(encoding="utf-8")
    assert "wildkammer_textetikett:" in verkauf and "Wildkammer Textetikett drucken" in verkauf


def test_vorlagen_speichern_drucken_loeschen(c):
    gedruckt = []
    c.application.config["TEXT_DRUCKEN"] = lambda l: gedruckt.append(l) or True
    anschrift = "Max Mustermann\nMusterweg 7\n12345 Musterdorf"
    c.post("/text", data={"text": anschrift, "datum_art": "keins", "format": "50x30", "anzahl": "1"})
    # Aus „Zuletzt“ speichern: Name = erste Zeile
    r = c.post("/text/speichern", data={"v": "0"})
    assert "Max+Mustermann" in r.headers["Location"] or "Max%20Mustermann" in r.headers["Location"]
    html = c.get("/text").get_data(as_text=True)
    assert "Gespeichert" in html and "★" in html
    # Umbenennen über das Formular einer geladenen Vorlage
    c.post("/text/speichern", data={"text": anschrift, "datum_art": "keins", "format": "50x30", "schrift": "normal",
                                    "name": "Meine Anschrift", "alter_name": "Max Mustermann"})
    vk = c.application.config["VERKAUF"]
    assert [e["name"] for e in te.gespeichert(vk)] == ["Meine Anschrift"]
    html = c.get("/text?g=Meine+Anschrift").get_data(as_text=True)
    assert "Vorlage „Meine Anschrift“ löschen" in html and "Musterweg 7" in html
    # Mit einem Tipp drucken
    n = len(gedruckt)
    r = c.post("/text/vorlage/drucken", data={"name": "Meine Anschrift"})
    assert r.status_code == 303 and len(gedruckt) == n + 1 and gedruckt[-1]["zeilen"][1] == "Musterweg 7"
    # Per Sprache über den Namen (auch Teil des Namens)
    r = api(c, "textetikett", vorlage="anschrift", anzahl="2")
    assert r["ok"] and r["gedruckt"] == 2 and gedruckt[-1]["zeilen"][0] == "Max Mustermann"
    r = api(c, "textetikett", vorlage="Oma")
    assert not r["ok"] and r["fehler"] == "vorlage_unbekannt" and r["vorlagen"] == ["Meine Anschrift"]
    # Löschen
    c.post("/text/vorlage/loeschen", data={"name": "Meine Anschrift"})
    assert te.gespeichert(vk) == []


def test_linksbuendig(c):
    lay = te.layout("Max Mustermann\nMusterweg 7\n12345 Musterdorf", ausrichtung="links")
    xs = {e["x"] for e in lay["payload"]}
    assert len(xs) == 1 and all(e["anchor"] == "ls" for e in lay["payload"])
    breitest = max(te.breite(z, lay["groesse"]) for z in lay["zeilen"])
    x = xs.pop()
    assert x >= te.RAND and abs((x + breitest / 2) - lay["breite"] / 2) <= 1     # Block mittig, Zeilen links
    # Seite und Vorschau
    a = c.post("/text/vorschau", json={"text": "Max\nMusterweg 7", "ausrichtung": "links"}).get_json()
    assert a["layout"]["payload"][0]["anchor"] == "ls"
    gedruckt = []
    c.application.config["TEXT_DRUCKEN"] = lambda l: gedruckt.append(l) or True
    c.post("/text", data={"text": "Max\nMusterweg 7", "datum_art": "keins", "format": "50x30", "anzahl": "1",
                          "ausrichtung": "links"})
    assert gedruckt[-1]["payload"][0]["anchor"] == "ls"
    assert "linksbündig" in c.get("/text").get_data(as_text=True)
    # Per Sprache/Claude nur speichern, nicht drucken – die Vorlage behält die Ausrichtung
    n = len(gedruckt)
    r = api(c, "textetikett", text="Max\\nMusterweg 7", ausrichtung="links", speichern_als="Anschrift", drucken="nein")
    assert r["ok"] and r["gespeichert"] == "Anschrift" and len(gedruckt) == n
    api(c, "textetikett", vorlage="Anschrift")
    assert gedruckt[-1]["payload"][0]["anchor"] == "ls" and gedruckt[-1]["zeilen"] == ["Max", "Musterweg 7"]


def test_gleiche_etiketten_als_kopien(c):
    auftraege = []
    c.application.config["TEXT_DRUCKEN"] = lambda l: auftraege.append(l) or True
    api(c, "textetikett", text="Für Oma", anzahl="5")
    assert len(auftraege) == 1 and auftraege[0]["kopien"] == 5
    # Fortlaufende Zahlen: einzeln
    auftraege.clear()
    api(c, "textetikett", text="Kiste 1", anzahl="3", hochzaehlen="ja")
    assert len(auftraege) == 3 and not any(a.get("kopien") for a in auftraege)
    # Kann der Drucker keine Kopien: Rückfall auf Einzeldruck
    auftraege.clear()
    c.application.config["TEXT_DRUCKEN"] = lambda l: auftraege.append(l) or not l.get("kopien")
    r = api(c, "textetikett", text="Für Oma", anzahl="3")
    assert r["gedruckt"] == 3 and len(auftraege) == 4 and auftraege[0]["kopien"] == 3


def test_skript_kann_kopien():
    paket = yaml.safe_load((PAKETE / "wildetikett.yaml").read_text(encoding="utf-8"))
    schritt = paket["wildetikett"]["script"]["wildkammer_text_rendern"]["sequence"][1]
    assert "kopien" in schritt["if"] and schritt["then"][0]["data"]["copies"] == "{{ l.kopien | int(1) }}"
    assert "copies" not in schritt["else"][0]["data"]
