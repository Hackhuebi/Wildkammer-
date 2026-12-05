"""Eigene Teilstücke: Die Wildkammer erzeugt daraus ein Home-Assistant-Paket mit den passenden Sprachbefehlen
für Etiketten, genau wie bei den mitgelieferten Teilstücken in wildetikett.yaml."""
import json
import re

# Mitgelieferte Teilstücke (stehen fest in wildetikett.yaml)
STANDARD = ["Braten", "Keule", "Rücken", "Filet", "Blatt", "Nacken", "Rippen", "Gulasch", "Ragout", "Hack",
            "Wurstfleisch", "Knochen", "Leber", "Herz", "Bauch", "Oberschale", "Unterschale", "Nuss", "Hüfte"]
# Mitgeliefert, aber über dieses Paket gesprochen (nicht in wildetikett.yaml): Name, gesprochene Formen
EINGEBAUT = [("Hack mager", "mageres Hack, mager Hack, Hack mager, Magerhack"),
             ("Hack durchwachsen", "durchwachsenes Hack, durchwachsen Hack, Hack durchwachsen")]
STANDARD += [n for n, _ in EINGEBAUT]
ERLAUBT = re.compile(r"[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß \-]{0,29}")
DATEI = "wildkammer_teile.yaml"

_w = "zwei drei vier fünf sechs sieben acht neun zehn".split()
_z = [str(i) for i in range(2, 11)]
MENGE = "(" + "|".join(_z + [z + "x" for z in _z] + [z + "mal" for z in _z] + [z + "-mal" for z in _z]
                       + _w + [w + "mal" for w in _w]) + ") [mal]"
VORSATZ = "[drucke|druck] [ein] [etikett|etiketten] [für|mit] "
ANZAHL = "(" + "|".join(_z + _w) + ")"


def name_pruefen(name):
    name = " ".join((name or "").split())
    if not ERLAUBT.fullmatch(name):
        return None
    return name[0].upper() + name[1:]


def woerter(name, varianten=""):
    """Gesprochene Formen: der Name und die Varianten, klein geschrieben, ohne Dopplungen."""
    alle = [name] + [v for v in re.split(r"[,;/]", varianten or "")]
    sauber = []
    for w in alle:
        w = " ".join(w.split()).lower()
        if w and ERLAUBT.fullmatch(w) and w not in sauber:
            sauber.append(w)
    return sauber


def _ausloeser(name, formen, zaehlbar=False):
    """zaehlbar: „4 mal Schnitzel“ heißt dann ein Etikett „4x Schnitzel“ statt vier Etiketten."""
    w = "(" + "|".join(formen) + ")" if len(formen) > 1 else formen[0]
    return [
        {"trigger": "conversation", "id": name, "command": [
            f"[etikett] {w}", f"[etikett] {w} {{gewicht}}",
            f"(drucke|druck) [ein] [etikett] [für] {w}", f"(drucke|druck) [ein] [etikett] [für] {w} {{gewicht}}"]},
        # „5 mal Schnitzel“, auch „drucke Etikett 5 mal Schnitzel“
        {"trigger": "conversation", "id": f"{name}#{'stueck' if zaehlbar else 'menge'}",
         "command": [f"{VORSATZ}{MENGE} {w}", f"{VORSATZ}{MENGE} {w} {{gewicht}}"]},
        {"trigger": "conversation", "id": f"{name}#drucke", "command": [
            f"(drucke|druck) {ANZAHL} (etikett|etiketten) [für] {w}",
            f"(drucke|druck) {ANZAHL} (etikett|etiketten) [für] {w} {{gewicht}}"]},
    ] + ([
        # „drucke 4 Etiketten 5 mal Schnitzel“: vier Etiketten mit je „5x Schnitzel“
        {"trigger": "conversation", "id": f"{name}#beides", "command": [
            f"(drucke|druck) {ANZAHL} (etikett|etiketten) [für|mit|je|à] {MENGE} {w}",
            f"(drucke|druck) {ANZAHL} (etikett|etiketten) [für|mit|je|à] {MENGE} {w} {{gewicht}}"]},
    ] if zaehlbar else [])


# Alle gesprochenen Zahlen vor dem Gewicht, z. B. „drucke 4 Etiketten 5 mal Schnitzel 800 Gramm“ -> [4, 5]
_ZAHLEN = (
    "{% set zw = {'zwei': 2, 'drei': 3, 'vier': 4, 'fünf': 5, 'fuenf': 5, 'sechs': 6, 'sieben': 7, 'acht': 8,"
    " 'neun': 9, 'zehn': 10} %}"
    "{% set s = trigger.sentence | lower %}{% set g = trigger.slots.gewicht | default('') | string | lower | trim %}"
    "{% if g and g in s %}{% set s = s[:s.rfind(g)] %}{% endif %}"
    "{% set ns = namespace(n=[]) %}"
    "{% for t in s.replace('-', ' ').replace(',', ' ').replace('.', ' ').split() %}"
    "{% set k = t %}{% if k.endswith('mal') and k | length > 3 %}{% set k = k[:-3] %}"
    "{% elif k.endswith('x') and k | length > 1 and (k[:-1].isdigit() or k[:-1] in zw) %}{% set k = k[:-1] %}{% endif %}"
    "{% if k.isdigit() %}{% set ns.n = ns.n + [k | int] %}{% elif k in zw %}{% set ns.n = ns.n + [zw[k]] %}{% endif %}"
    "{% endfor %}{{ ns.n }}")


AKTIONEN = [
    {"variables": {"zahlen": _ZAHLEN}},
    {"action": "rest_command.wild_eingabe",
     "data": {"gewicht": "{{ trigger.slots.gewicht | default('') }}",
              "menge": "{{ zahlen[0] if ('#' in trigger.id and zahlen | length > 0) else '' }}"},
     "response_variable": "eingabe"},
    {"if": "{{ not eingabe.content.ok }}", "then": [
        {"set_conversation_response": "{% if eingabe.content.fehler == 'gewicht_ungueltig' %}Das Gewicht habe ich "
                                      "nicht verstanden.{% elif eingabe.content.fehler == 'menge_ungueltig' %}Die Menge "
                                      "habe ich nicht verstanden.{% else %}Die Wildkammer hat einen Fehler gemeldet."
                                      "{% endif %} Es wurde nichts gedruckt."},
        {"stop": "Eingabe nicht verstanden"}]},
    {"action": "script.wild_sprache_etikett",
     "data": {"teil": "{{ trigger.id.split('#')[0] }}", "gewicht_g": "{{ eingabe.content.gewicht_g }}",
              "anzahl": "{{ 1 if '#stueck' in trigger.id else eingabe.content.anzahl }}",
              "stueckzahl": "{{ eingabe.content.anzahl if '#stueck' in trigger.id"
                            " else (zahlen[1] if '#beides' in trigger.id and zahlen | length > 1 else 0) }}"},
     "response_variable": "r"},
    {"set_conversation_response":
        "{% if r.ok %}{% if '#beides' in trigger.id %}{{ eingabe.content.anzahl }} Etiketten mit je "
        "{{ zahlen[1] if zahlen | length > 1 else '' }} Stück "
        "{% elif '#stueck' in trigger.id %}{{ eingabe.content.anzahl }} Stück "
        "{% elif eingabe.content.anzahl > 1 %}{{ eingabe.content.anzahl }} mal {% endif %}"
        "{{ trigger.id.split('#')[0] }}{% set g = eingabe.content.gewicht_g %}"
        "{% if g and g < 1000 %}, {{ g }} Gramm{% elif g %}, {{ (g / 1000) | string | replace('.', ',') }} Kilo{% endif %}"
        ", {{ r.art }}.{% if r.druck_unsicher %} Der Drucker hat einen Fehler gemeldet, eingebucht ist es trotzdem. "
        "Kam kein Etikett, sag Storno.{% endif %}"
        "{% elif r.fehler == 'wildart_fehlt' %}Erst die Wildart sagen."
        "{% elif r.fehler == 'druck' %}Der Drucker hat nicht gedruckt. Bitte prüfen und noch einmal sagen."
        "{% else %}Das hat nicht geklappt.{% endif %}"},
]


def _fest_stueck(name, formen):
    """Feste Teilstücke mit Stückzahl: „4 mal Rücken“ ohne Vorsatz erkennt schon wildetikett.yaml (die Wildkammer
    macht daraus per Einstellung ein Etikett „4x Rücken“). Hier nur die Sätze mit „Etikett“ davor, damit sich nichts doppelt."""
    w = "(" + "|".join(formen) + ")" if len(formen) > 1 else formen[0]
    vorsatz = "[drucke|druck] [ein] (etikett|etiketten) [für|mit] "
    return [
        {"trigger": "conversation", "id": f"{name}#stueck", "command": [f"{vorsatz}{MENGE} {w}", f"{vorsatz}{MENGE} {w} {{gewicht}}"]},
        {"trigger": "conversation", "id": f"{name}#beides", "command": [
            f"(drucke|druck) {ANZAHL} (etikett|etiketten) [für|mit|je|à] {MENGE} {w}",
            f"(drucke|druck) {ANZAHL} (etikett|etiketten) [für|mit|je|à] {MENGE} {w} {{gewicht}}"]},
    ]


def paket(eigene, fest_extra=None, fest_zaehlbar=()):
    """eigene: [(name, varianten[, zaehlbar])] -> Inhalt von wildkammer_teile.yaml (JSON ist gültiges YAML)."""
    kopf = ("# Wird von der Wildkammer erzeugt (Mehr → Teilstücke) und bei jeder Änderung überschrieben.\n"
            "# Eigene Änderungen bitte nicht hier machen.\n")
    """fest_extra: {Name eines festen Teilstücks: zusätzliche Aussprachen}."""
    fest_extra = dict(fest_extra or {})
    eingebaut = {n for n, _ in EINGEBAUT}
    ausloeser = []
    for name in sorted(fest_zaehlbar or ()):
        if name in eingebaut:
            continue  # die eingebauten laufen unten wie eigene, mit Stückzahl
        formen = woerter(name, fest_extra.get(name, ""))
        if formen:
            ausloeser += _fest_stueck(name, formen)
    for name, varianten, *rest in [(n, v, n in set(fest_zaehlbar or ())) for n, v in EINGEBAUT] + list(eigene):
        if name in fest_extra:
            varianten = ", ".join(x for x in (varianten, fest_extra.pop(name)) if x)
        formen = woerter(name, varianten)
        if formen:
            ausloeser += _ausloeser(name, formen, bool(rest and rest[0]))
    # Feste Teilstücke aus wildetikett.yaml: nur die zusätzlichen Aussprachen, der Name selbst steht schon dort
    for name, varianten in fest_extra.items():
        formen = woerter(name, varianten)[1:]
        if formen:
            ausloeser += _ausloeser(name, formen)
    if not ausloeser:
        return kopf + "wildkammer_teile:\n  automation: []\n"
    automation = [{"id": "wild_sprache_eigene_teile", "alias": "Wild-Sprache: Etikett (eigene Teilstücke)",
                   "mode": "queued", "max": 20, "triggers": ausloeser, "actions": AKTIONEN}]
    return kopf + "wildkammer_teile:\n  automation: " + json.dumps(automation, ensure_ascii=False, indent=2).replace("\n", "\n  ") + "\n"
