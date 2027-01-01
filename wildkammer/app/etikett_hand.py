"""Fleischetikett von Hand: eine Logik für die Seite „Etikett von Hand“ und das Sprachwerkzeug.

Prüft alles vor dem ersten Druck, druckt dann die Etiketten und bucht jede gedruckte Tüte ein.
Fachliche Fehler kommen als db.Fehler mit festem Kennwort zurück, damit Seite und Sprachagent
passend reagieren können (z. B. nach dem Kilopreis fragen).
"""
import re

from db import Fehler, code

# Was man so sagt -> Wildart in der Wildkammer (Kilopreise gelten je Wildart)
WILDART_SYNONYME = {
    "reh": "Reh", "rehwild": "Reh", "reh wild": "Reh", "rewild": "Reh", "re wild": "Reh", "rehbock": "Reh Bock", "ricke": "Reh Ricke", "kitz": "Reh Kitz",
    "schwarzwild": "Schwarzwild", "wildschwein": "Schwarzwild", "sau": "Schwarzwild", "keiler": "Schwarzwild Keiler",
    "bache": "Schwarzwild Bache", "frischling": "Schwarzwild Frischling", "überläufer": "Schwarzwild Überläufer",
    "rotwild": "Rotwild", "hirsch": "Rotwild", "rothirsch": "Rotwild",
    "damwild": "Damwild", "damhirsch": "Damwild",
    "gemischt": "Gemischt", "gemischtes": "Gemischt", "mischung": "Gemischt",
    "zubereitet": "Zubereitet", "gericht": "Zubereitet", "fertiggericht": "Zubereitet", "fertiges gericht": "Zubereitet",
}
DATUM_ARTEN = ("heute", "monat", "tag", "keins")


def wildart_normal(text):
    t = " ".join((text or "").split())
    return WILDART_SYNONYME.get(t.lower(), t[:1].upper() + t[1:] if t else t)


def teil_normal(text, bekannte):
    """Groß-/Kleinschreibung an bekannte Teilstücke anpassen (gulasch -> Gulasch)."""
    t = " ".join((text or "").split())
    for b in bekannte:
        if b.lower() == t.lower():
            return b
    return t[:1].upper() + t[1:] if t else t


_ZAHLWOERTER = {"ein": 1, "eins": 1, "einen": 1, "eine": 1, "zwei": 2, "zwo": 2, "drei": 3, "vier": 4, "fünf": 5,
                "fuenf": 5, "sechs": 6, "sieben": 7, "acht": 8, "neun": 9, "zehn": 10, "elf": 11, "zwölf": 12}
_ZAHL = r"(\d{1,2}|" + "|".join(sorted(_ZAHLWOERTER, key=len, reverse=True)) + r")"


def _zahl(w):
    return int(w) if w.isdigit() else _ZAHLWOERTER[w.lower()]


def teil_und_stueckzahl(text):
    """„2x Filet“, „Filet x2“, „Filet mal 2“, „zwei mal Filet“ -> ("Filet", 2). Sonst (text, None)."""
    t = " ".join((text or "").split())
    for muster, gruppe_zahl, gruppe_teil in (
            (r"(?i)^" + _ZAHL + r"\s*(?:x|×|mal)\s*(.+)$", 1, 2),
            (r"(?i)^(.+?)\s*(?:x|×|mal)\s*" + _ZAHL + r"$", 2, 1)):
        m = re.match(muster, t)
        if m:
            n = _zahl(m.group(gruppe_zahl))
            if 1 < n <= 50:
                return m.group(gruppe_teil).strip(), n
    return t, None


def storno_auftrag(nummer=None, anzahl=None):
    """Gesprochenes in (nummer, anzahl) übersetzen: „W-000123“, „W 123“, „123“ -> Nummer;
    „das letzte“/leer -> None; „drei“/„3“ -> anzahl."""
    roh = " ".join(str(nummer or "").split()).lower()
    n = None
    ziffern = re.sub(r"\D", "", roh)
    if ziffern and "letzt" not in roh:
        n = int(ziffern)
        if not 0 < n < 10 ** 9:
            raise Fehler("tuete_unbekannt")
    a = (str(anzahl or "").strip().lower().split() or [""])[0]
    a = _zahl(a) if a in _ZAHLWOERTER or a.isdigit() else None
    return n, (max(1, min(a, 20)) if a else None)


def stornieren(d, nummer=None, anzahl=None):
    """Storno per Sprache oder KI, mit Satz zum Vorlesen."""
    n, a = storno_auftrag(nummer, anzahl)
    r = d.storno(n, a)
    k = len(r["nummern"])
    r["sagen"] = (f"{r['nummern'][0]} storniert. Etikett wegwerfen." if k == 1 else
                  f"{k} Etiketten storniert: {', '.join(r['nummern'])}. Etiketten wegwerfen.")
    if a and k < a:
        r["sagen"] += f" Mehr als {k} frisch gedruckte gab es nicht."
    return r


def ganz(wert):
    try:
        return int(str(wert).strip().replace(",", ".").split(".")[0])
    except (TypeError, ValueError):
        return 0


def pruefen(vk, art, teil, gramm=None, preis=False, anzahl=1, stueckzahl=None, datum_art="heute", monat="",
            datum="", heute=""):
    """Alles prüfen, nichts drucken. Gibt den Tütenpreis in Cent zurück (oder None ohne Preis)."""
    if not 0 < len(art) <= 24:
        raise Fehler("wildart_fehlt", hinweis="Wildart angeben, höchstens 24 Zeichen")
    if not 0 < len(teil) <= 18:
        raise Fehler("teil_fehlt", hinweis="Teilstück angeben, höchstens 18 Zeichen")
    if datum_art not in DATUM_ARTEN:
        raise Fehler("datum_ungueltig", hinweis="heute, monat, tag oder keins")
    if datum_art == "monat" and (not re.fullmatch(r"\d{4}-\d{2}", monat or "") or not "2000-01" <= monat <= heute[:7]):
        raise Fehler("monat_ungueltig", hinweis="Monat als JJJJ-MM, nicht in der Zukunft")
    if datum_art == "tag" and (not re.fullmatch(r"\d{4}-\d{2}-\d{2}", datum or "") or not "2000-01-01" <= datum <= heute):
        raise Fehler("tag_ungueltig", hinweis="Tag als JJJJ-MM-TT, nicht in der Zukunft")
    if gramm and not 0 < gramm <= 50000:
        raise Fehler("gewicht_ungueltig", hinweis="1 bis 50000 Gramm")
    if stueckzahl and not 1 <= stueckzahl <= 50:
        raise Fehler("stueckzahl_ungueltig", hinweis="1 bis 50 Stück in der Tüte")
    if not 1 <= anzahl <= 20:
        raise Fehler("anzahl_ungueltig", hinweis="1 bis 20 Etiketten")
    if not preis:
        return None
    if not gramm:
        raise Fehler("gewicht_fehlt", ware=f"{art} – {teil}",
                     hinweis="Für den Preis braucht es das Gewicht in Gramm. Danach fragen.")
    cent = vk.tuetenpreis(art, teil, gramm) if vk else None
    if cent is None:
        raise Fehler("kein_kilopreis", wildart=art.split(" ")[0], teil=teil,
                     hinweis=f"Für {art.split(' ')[0]} {teil} ist kein Kilopreis hinterlegt. Fragen: „Wie viel Euro pro "
                             "Kilo? Oder ohne Preis drucken?“ Kilopreis nach Bestätigung mit dem Werkzeug Kilopreis Fleisch "
                             "speichern und erneut drucken, sonst mit preis=nein drucken.")
    return cent


def drucken(d, vk, drucker, art, teil, gramm=None, preis=False, anzahl=1, stueckzahl=None, datum_art="heute",
            monat="", datum="", heute=""):
    """Prüfen, dann drucken und einbuchen. Ergebnis: dict mit gedruckt, nummern, preis_cent, entwurf (Nummer der
    Tüte, deren Druck fehlschlug; sie bleibt als Entwurf), rest (danach nicht mehr versucht)."""
    cent = pruefen(vk, art, teil, gramm, preis, anzahl, stueckzahl, datum_art, monat, datum, heute)
    sid = d.stueck_von_hand(art)
    tag = {"monat": f"{monat}-01", "tag": datum}.get(datum_art, heute)
    nummern = []
    for i in range(anzahl):
        e = d.anlegen_von_hand(sid, art, teil, tag, gramm or None, stueckzahl if stueckzahl and stueckzahl > 1 else None,
                               "tag" if datum_art == "heute" else datum_art, cent)
        if not drucker(e):
            return {"gedruckt": len(nummern), "nummern": nummern, "preis_cent": cent, "entwurf": int(e["nummer"]),
                    "rest": anzahl - len(nummern) - 1}
        d.gedruckt(int(e["nummer"]))
        nummern.append(int(e["nummer"]))
    return {"gedruckt": len(nummern), "nummern": nummern, "preis_cent": cent, "entwurf": None, "rest": 0}


def euro(cent):
    return f"{cent / 100:.2f}".replace(".", ",") + " €"


def antwort(ergebnis, art, teil, gramm, kilo_cent=None):
    """Kurze Rückmeldung zum Vorlesen."""
    n = ergebnis["gedruckt"]
    stk = ergebnis.get("stueckzahl")
    ware = f"{art} – " + (f"{stk}x " if stk else "") + teil + (f", {gramm} g" if gramm else "")
    preis = f", {euro(ergebnis['preis_cent'])}" if ergebnis["preis_cent"] is not None else ", ohne Preis"
    if ergebnis["entwurf"]:
        return (f"Drucker hat nicht gedruckt. {n} von {n + 1 + ergebnis['rest']} gedruckt: {ware}{preis}. "
                f"{code(ergebnis['entwurf'])} ist nicht eingebucht – Drucker prüfen und nochmal drucken.")
    return f"Gedruckt: {n} × {ware}{preis}."
