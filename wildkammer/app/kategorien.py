"""Oberkategorien fürs Fleischlager: Schwarzwild (mit Frischling, Bache, Keiler …), Reh, Zubereitet usw.

Eine Kategorie hat einen Namen und Bezeichnungen, die dazugehören. Eine Tüte gehört zur ersten Kategorie, bei der
ihre ganze Wildart oder eines ihrer Wörter passt („Schwarzwild Bache“, „Bache“ und „Frischling“ → Schwarzwild).
Wildarten, die zu keiner Kategorie passen, bekommen automatisch eine eigene (nach dem ersten Wort, z. B. Wildlachs).
"""
import json

from db import Fehler

STANDARD = [
    {"name": "Schwarzwild", "dazu": ["Schwarzwild", "Wildschwein", "Schwein", "Frischling", "Bache", "Keiler", "Überläufer", "Sau"]},
    {"name": "Reh", "dazu": ["Reh", "Rehwild", "Bock", "Ricke", "Kitz"]},
    {"name": "Rotwild", "dazu": ["Rotwild", "Hirsch", "Rothirsch"]},
    {"name": "Damwild", "dazu": ["Damwild", "Damhirsch"]},
    {"name": "Gemischt", "dazu": ["Gemischt"]},
    {"name": "Zubereitet", "dazu": ["Zubereitet", "Gericht", "Fertiggericht"]},
]
NAME_MAX = 24


def _sauber(text):
    return " ".join(str(text or "").split())


class Kategorien:
    def __init__(self, vk):
        self.vk = vk

    def liste(self):
        roh = self.vk.einstellung("fleisch_kategorien") if self.vk else ""
        try:
            daten = json.loads(roh) if roh else STANDARD
        except ValueError:
            daten = STANDARD
        aus = []
        for k in daten:
            name = _sauber(k.get("name"))[:NAME_MAX]
            if name:
                dazu = [_sauber(x) for x in k.get("dazu", []) if _sauber(x)]
                if name.casefold() not in (x.casefold() for x in dazu):
                    dazu.insert(0, name)
                aus.append({"name": name, "dazu": dazu})
        return aus

    def speichern(self, liste):
        namen = set()
        sauber = []
        for k in liste:
            name = _sauber(k.get("name"))[:NAME_MAX]
            if not name:
                continue
            if name.casefold() in namen:
                raise Fehler("kategorie_doppelt", name=name)
            namen.add(name.casefold())
            dazu = list(dict.fromkeys(_sauber(x) for x in k.get("dazu", []) if _sauber(x)))
            sauber.append({"name": name, "dazu": dazu})
        self.vk.einstellung_setzen("fleisch_kategorien", json.dumps(sauber, ensure_ascii=False))
        return sauber

    def zuruecksetzen(self):
        self.vk.einstellung_setzen("fleisch_kategorien", "")

    # ----- Zuordnen -----
    def von(self, art, liste=None):
        """Name der Kategorie für eine Wildart."""
        art = _sauber(art)
        if not art:
            return "Ohne Wildart"
        liste = self.liste() if liste is None else liste
        ganz = art.casefold()
        woerter = [w.casefold() for w in art.replace("(", " ").replace(")", " ").replace("-", " ").split()]
        for k in liste:
            dazu = {x.casefold() for x in k["dazu"]}
            if ganz in dazu:
                return k["name"]
        for k in liste:
            dazu = {x.casefold() for x in k["dazu"]}
            if woerter and woerter[0] in dazu:
                return k["name"]
        for k in liste:
            dazu = {x.casefold() for x in k["dazu"]}
            if any(w in dazu for w in woerter):
                return k["name"]
        return art.split()[0][:1].upper() + art.split()[0][1:]

    def uebersicht(self, pakete):
        """Kacheln: [{name, anzahl, gramm}] in der festgelegten Reihenfolge, danach automatische; nur mit Tüten."""
        liste = self.liste()
        zahl = {}
        for p in pakete:
            n = self.von(p.get("art"), liste)
            z = zahl.setdefault(n, {"name": n, "anzahl": 0, "gramm": 0, "eigen": False})
            z["anzahl"] += 1
            z["gramm"] += p.get("gewicht_g") or 0
        reihe = [k["name"] for k in liste]
        fest = [zahl[n] for n in reihe if n in zahl]
        auto = sorted((z for n, z in zahl.items() if n not in reihe), key=lambda z: z["name"].casefold())
        for z in auto:
            z["eigen"] = True
        return fest + auto

    def ohne(self, arten):
        """Wildarten, die keiner festgelegten Kategorie zugeordnet sind (bekommen automatisch eine eigene)."""
        liste = self.liste()
        reihe = {k["name"] for k in liste}
        return sorted({a for a in arten if a and self.von(a, liste) not in reihe}, key=str.casefold)
