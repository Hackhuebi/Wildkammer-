"""Text-Etikett: beliebiger Text (oder eine Zahl), optional mit Datum, ohne QR-Code und ohne Buchung.

Die Wildkammer rechnet das Layout selbst aus (Schriftgröße, Umbruch, Position) und schickt Home Assistant nur
fertige Textzeilen. Gerechnet wird mit den Maßen von Poppins Bold, der Standardschrift der Niimbot-Integration;
die Vorschau im Browser zeichnet mit derselben Schrift und denselben Zahlen.
"""
import json
import re
from datetime import date

from db import Fehler
from schrift_poppins import ZEICHEN

# Der B1 druckt 8 Punkte je mm, der Druckkopf ist 384 Punkte (48 mm) breit.
FORMATE = {"50x30": (384, 240), "50x50": (384, 400)}
RAND = 12               # Punkte rundherum frei, der Drucker schneidet am Rand gern etwas ab
ZEILENABSTAND = 1.16    # Abstand der Grundlinien in Schriftgrößen
DATUM_GROESSE = 30
LUECKE_DATUM = 16       # zwischen Text und Datum
EIGENE_ZEILEN_MIN = 28  # bis hierhin (ca. 10 pt) werden selbst getippte Zeilen nicht umbrochen
GUT_LESBAR = 50         # ab dieser Größe lieber eine Zeile weniger als noch größer
GROESSE_MAX, GROESSE_MIN = 160, 16
NORMAL_PT = 18
PUNKTE_JE_PT = 0.3528 * 8   # 1 pt = 0,3528 mm, 8 Druckpunkte je mm
NORMAL = round(NORMAL_PT * PUNKTE_JE_PT)   # 51 Druckpunkte


def pt(groesse):
    return round(groesse / PUNKTE_JE_PT)
ZEILEN_MAX = 6
TEXT_MAX = 160
ANZAHL_MAX = 20
_ERSATZ = ZEICHEN["M"]  # unbekannte Zeichen lieber zu breit schätzen


def _mass(z):
    return ZEICHEN.get(z, _ERSATZ)


def breite(text, groesse):
    return sum(_mass(z)[0] for z in text) * groesse / 1000


def _hoehen(text, groesse):
    """(über, unter) der Grundlinie in Punkten; für leere Zeilen die Maße von „H“."""
    sichtbar = [z for z in text if z.strip()] or ["H"]
    return (max(_mass(z)[1] for z in sichtbar) * groesse / 1000, max(_mass(z)[2] for z in sichtbar) * groesse / 1000)


def text_sauber(text):
    """Zeilen trimmen, Mehrfach-Leerzeichen und leere Zeilen am Anfang und Ende entfernen."""
    zeilen = [" ".join(z.split()) for z in str(text or "").replace("\r", "").split("\n")]
    while zeilen and not zeilen[0]:
        zeilen.pop(0)
    while zeilen and not zeilen[-1]:
        zeilen.pop()
    return "\n".join(zeilen)


def _umbrechen(text, groesse, platz):
    """Text in Zeilen, die bei dieser Größe in platz passen; None, wenn ein Wort allein zu breit ist."""
    aus = []
    for absatz in text.split("\n"):
        zeile = ""
        for wort in absatz.split(" "):
            probe = f"{zeile} {wort}" if zeile else wort
            if breite(probe, groesse) <= platz:
                zeile = probe
            elif zeile and breite(wort, groesse) <= platz:
                aus.append(zeile)
                zeile = wort
            else:
                return None
        aus.append(zeile)
    return aus


def _block(zeilen, groesse):
    """Höhe des Textblocks und Höhe der ersten Zeile über der Grundlinie."""
    oben = _hoehen(zeilen[0], groesse)[0]
    unten = _hoehen(zeilen[-1], groesse)[1]
    return oben + (len(zeilen) - 1) * ZEILENABSTAND * groesse + unten, oben


def _flaeche(format_, mit_datum):
    w, h = FORMATE[format_]
    unten = RAND
    if mit_datum:
        ueber, unter = _hoehen("0123456789.", DATUM_GROESSE)
        unten += ueber + unter + LUECKE_DATUM
    return w - 2 * RAND, h - RAND - unten


def _groesse_bis(text, platz_w, platz_h, zeilen_max, oben=GROESSE_MAX):
    for g in range(oben, GROESSE_MIN - 1, -1):
        zeilen = _umbrechen(text, g, platz_w)
        if zeilen and len(zeilen) <= zeilen_max and _block(zeilen, g)[0] <= platz_h:
            return g
    return None


def beste_groesse(text, format_="50x30", mit_datum=False, maximal=False):
    """Schriftgröße fürs Etikett, oder None, wenn der Text nicht passt.
    Normal sind 18 pt; kleiner nur, wenn es sonst nicht passt. maximal: so groß wie das Etikett erlaubt.
    Wie getippt, so gedruckt: Umgebrochen wird nur, wenn der Text sonst deutlich kleiner würde."""
    oben = GROESSE_MAX if maximal else NORMAL
    platz_w, platz_h = _flaeche(format_, mit_datum)
    eigene = text.count("\n") + 1
    je = {n: _groesse_bis(text, platz_w, platz_h, n, oben) for n in range(eigene, ZEILEN_MAX + 1)}
    groesste = max((g for g in je.values() if g), default=None)
    if groesste is None:
        return None
    # Mehrere eigene Zeilen (z. B. eine Anschrift): die Zeilen bleiben, wie getippt, solange es lesbar bleibt
    if eigene > 1 and je[eigene] and je[eigene] >= EIGENE_ZEILEN_MIN:
        return je[eigene]
    for n in sorted(je):
        if je[n] and (je[n] >= min(GUT_LESBAR, oben) or je[n] >= 0.9 * groesste):
            return je[n]
    return groesste


def pruefen(text, format_="50x30", mit_datum=False):
    text = text_sauber(text)
    if not text:
        raise Fehler("text_fehlt", hinweis="Text eingeben")
    if len(text) > TEXT_MAX:
        raise Fehler("passt_nicht", hinweis=f"höchstens {TEXT_MAX} Zeichen")
    if format_ not in FORMATE:
        raise Fehler("format_ungueltig", erlaubt=sorted(FORMATE))
    if beste_groesse(text, format_, mit_datum) is None:
        raise Fehler("passt_nicht", hinweis="kürzer fassen oder 50x50 nehmen")
    return text


def layout(text, datum_text="", format_="50x30", groesse=None, maximal=False, ausrichtung="mitte"):
    """Fertiges Etikett: Breite, Höhe und die Textzeilen für niimbot.print.
    mitte: jede Zeile mittig (Anker „ms“). links: Zeilen linksbündig untereinander (Anker „ls“), der Block als
    Ganzes mittig auf dem Etikett – wie eine Anschrift auf einem Umschlag."""
    text = pruefen(text, format_, bool(datum_text))
    w, h = FORMATE[format_]
    platz_w, platz_h = _flaeche(format_, bool(datum_text))
    g = groesse or beste_groesse(text, format_, bool(datum_text), maximal)
    zeilen = _umbrechen(text, g, platz_w)
    hoehe, oben = _block(zeilen, g)
    # Text und Datum gehören zusammen: beide als Gruppe senkrecht mittig, nicht das Datum am unteren Rand
    datum_hoch = datum_tief = 0
    if datum_text:
        datum_hoch, datum_tief = _hoehen(datum_text, DATUM_GROESSE)
    gruppe = hoehe + ((LUECKE_DATUM + datum_hoch + datum_tief) if datum_text else 0)
    start = RAND + (h - 2 * RAND - gruppe) / 2
    grund = start + oben
    if ausrichtung == "links":
        breitest = max([breite(z, g) for z in zeilen] + ([breite(datum_text, DATUM_GROESSE)] if datum_text else []))
        x, anker = round(max(RAND, (w - breitest) / 2)), "ls"
    else:
        x, anker = w // 2, "ms"
    payload = []
    for i, z in enumerate(zeilen):
        if z:
            payload.append({"type": "text", "value": z, "x": x, "y": round(grund + i * ZEILENABSTAND * g),
                            "size": g, "anchor": anker})
    if datum_text:
        payload.append({"type": "text", "value": datum_text, "x": x,
                        "y": round(start + hoehe + LUECKE_DATUM + datum_hoch), "size": DATUM_GROESSE, "anchor": anker})
    return {"breite": w, "hoehe": h, "groesse": g, "zeilen": zeilen, "payload": payload}


def datum_text(art, tag="", heute=None):
    """art: keins / heute / tag (tag als JJJJ-MM-TT, auch in der Zukunft, z. B. für „haltbar bis“)."""
    if art in ("", "keins", "kein", "ohne", None):
        return ""
    if art == "heute":
        tag = (heute or date.today().isoformat())
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", tag or ""):
        raise Fehler("tag_ungueltig", hinweis="Datum als JJJJ-MM-TT")
    try:
        d = date.fromisoformat(tag)
    except ValueError:
        raise Fehler("tag_ungueltig", hinweis="Datum als JJJJ-MM-TT") from None
    return d.strftime("%d.%m.%Y")


def hat_zahl(text):
    return re.search(r"\d+(?=\D*$)", text or "") is not None


def folge(text, anzahl, hochzaehlen=False):
    """Die Texte für anzahl Etiketten. Mit hochzaehlen wird die letzte Zahl im Text weitergezählt,
    führende Nullen bleiben (007, 008 …)."""
    m = re.search(r"(\d+)(\D*)$", text) if hochzaehlen else None
    if not m:
        return [text] * anzahl
    start, stellen = int(m.group(1)), len(m.group(1))
    return [text[:m.start(1)] + str(start + i).zfill(stellen) + m.group(2) for i in range(anzahl)]


def drucken(drucker, text, art="keins", tag="", heute=None, format_="50x30", anzahl=1, hochzaehlen=False,
            maximal=False, ausrichtung="mitte"):
    """Prüft alles, druckt dann. Alle Etiketten einer Folge bekommen dieselbe Schriftgröße.
    Ergebnis: gedruckt, anzahl, texte, groesse."""
    if not 1 <= anzahl <= ANZAHL_MAX:
        raise Fehler("anzahl_ungueltig", hinweis=f"1 bis {ANZAHL_MAX}")
    dt = datum_text(art, tag, heute)
    text = pruefen(text, format_, bool(dt))
    texte = folge(text, anzahl, hochzaehlen)
    for t in texte:
        pruefen(t, format_, bool(dt))
    g = min(beste_groesse(t, format_, bool(dt), maximal) for t in texte)
    gedruckt = 0
    if anzahl > 1 and len(set(texte)) == 1:
        # Gleiche Etiketten in einem Druckauftrag (Kopien): kein neuer Verbindungsaufbau je Etikett
        lay = layout(texte[0], dt, format_, g, ausrichtung=ausrichtung)
        lay["kopien"] = anzahl
        if drucker(lay):
            return {"gedruckt": anzahl, "anzahl": anzahl, "texte": texte, "groesse": g, "pt": pt(g), "datum": dt,
                    "kopien": True}
    for t in texte:
        if not drucker(layout(t, dt, format_, g, ausrichtung=ausrichtung)):
            break
        gedruckt += 1
    return {"gedruckt": gedruckt, "anzahl": anzahl, "texte": texte, "groesse": g, "pt": pt(g), "datum": dt}


def antwort(erg):
    """Kurze Rückmeldung zum Vorlesen."""
    n, soll = erg["gedruckt"], erg["anzahl"]
    was = f"„{erg['texte'][0]}“" if len(set(erg["texte"])) == 1 else f"„{erg['texte'][0]}“ bis „{erg['texte'][-1]}“"
    was = was.replace("\n", " ")
    if n == soll:
        return f"Gedruckt: {n} × {was}." if soll > 1 and len(set(erg["texte"])) == 1 else f"Gedruckt: {was}."
    if n == 0:
        return "Der Drucker hat nicht gedruckt. Ist er an und in der Nähe?"
    return f"Nur {n} von {soll} gedruckt, dann kam ein Druckerfehler."


AUSRICHTUNGEN = ("mitte", "links")
_FELDER = ("text", "datum_art", "tag", "format", "schrift", "ausrichtung")


def letzte(vk):
    """Die zuletzt gedruckten Text-Etiketten (höchstens 6), egal ob über die Seite oder per Sprache."""
    try:
        return json.loads(vk.einstellung("textetikett_letzte") or "[]")
    except ValueError:
        return []


def merken(vk, w):
    neu = {k: w.get(k, "") for k in _FELDER}
    neu["text"] = text_sauber(neu["text"])
    schluessel = (neu["text"], neu["datum_art"], neu["format"], neu["ausrichtung"] or "mitte")
    liste = [neu] + [e for e in letzte(vk)
                     if (e.get("text"), e.get("datum_art"), e.get("format"), e.get("ausrichtung") or "mitte") != schluessel]
    vk.einstellung_setzen("textetikett_letzte", json.dumps(liste[:6], ensure_ascii=False))


# ---------- Gespeicherte Text-Etiketten (Vorlagen), z. B. die eigene Anschrift ----------
VORLAGEN_MAX = 30


def gespeichert(vk):
    try:
        return json.loads(vk.einstellung("textetikett_gespeichert") or "[]")
    except ValueError:
        return []


def speichern(vk, w, name=""):
    """Legt eine Vorlage an oder überschreibt die mit gleichem Namen. Gibt den Namen zurück."""
    text = pruefen(w.get("text", ""), w.get("format") or "50x30", w.get("datum_art") not in ("", "keins", None))
    name = " ".join(str(name or "").split())[:40] or text.split("\n")[0][:40]
    neu = {k: w.get(k, "") for k in _FELDER}
    neu.update(text=text, name=name)
    liste = [e for e in gespeichert(vk) if e.get("name", "").casefold() != name.casefold()]
    if len(liste) >= VORLAGEN_MAX:
        raise Fehler("zu_viele_vorlagen", hinweis=f"höchstens {VORLAGEN_MAX}")
    liste.append(neu)
    liste.sort(key=lambda e: e.get("name", "").casefold())
    vk.einstellung_setzen("textetikett_gespeichert", json.dumps(liste, ensure_ascii=False))
    return name


def vorlage_loeschen(vk, name):
    liste = gespeichert(vk)
    rest = [e for e in liste if e.get("name", "").casefold() != str(name).casefold()]
    vk.einstellung_setzen("textetikett_gespeichert", json.dumps(rest, ensure_ascii=False))
    return len(rest) < len(liste)


def vorlage_finden(vk, name):
    """Nach Namen: erst genau, dann enthalten (für die Sprache: „Anschrift“ findet „Meine Anschrift“)."""
    such = " ".join(str(name or "").split()).casefold()
    liste = gespeichert(vk)
    for e in liste:
        if e.get("name", "").casefold() == such:
            return e
    treffer = [e for e in liste if such and (such in e.get("name", "").casefold() or such in e.get("text", "").casefold())]
    if len(treffer) == 1:
        return treffer[0]
    raise Fehler("vorlage_unbekannt" if not treffer else "vorlage_mehrdeutig",
                 vorlagen=[e["name"] for e in (treffer or liste)])
