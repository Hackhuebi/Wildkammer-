"""Erzeugt wildkammer/pakete/wildkammer_verkauf.yaml (Werkzeuge für Claude und Assist in Home Assistant).

Die YAML-Datei nie von Hand ändern, sondern hier und dann:
    python werkzeuge/verkauf_paket.py            # Datei neu schreiben
    python werkzeuge/verkauf_paket.py --pruefen  # nur prüfen (läuft auch in den Tests)

Ein Werkzeug ruft POST /api/verkauf/<aktion> mit allen Feldern auf; die Aktion muss in
verkauf_web.AKTIONEN stehen (prüft tests/test_verkauf_paket.py).
"""
import os
import sys
from dataclasses import dataclass, field

import yaml

ZIEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "wildkammer", "pakete", "wildkammer_verkauf.yaml")

KOPF = '# Wird vom Wildkammer-Add-on verwaltet und bei jedem Update überschrieben.\n# Eigene Änderungen bitte nicht hier, sondern in einer anderen Datei machen.\n# =====================================================================\n# Wildkammer Verkauf: Werkzeuge für Claude (und Assist) über Home Assistant\n# Ablegen unter /config/packages/wildkammer_verkauf.yaml\n# Eingetragen sind die IP 192.168.178.60 und dein Drucker. Siehe ANLEITUNG-VERKAUF.md.\n# Nicht zusammen mit fleischmeister_wurst.yaml aus der ChatGPT-Version verwenden.\n# =====================================================================\n'

TEXT = {"text": None}
MEHRZEILIG = {"text": {"multiline": True}}


def zahl(von, bis):
    return {"number": {"min": von, "max": bis, "mode": "box"}}


def auswahl(optionen):
    return {"select": {"options": list(optionen)}}


@dataclass
class Feld:
    name: str
    beschreibung: str
    pflicht: bool
    selector: dict


@dataclass
class Werkzeug:
    name: str          # Skript heißt wildkammer_<name>
    aktion: str        # /api/verkauf/<aktion>
    alias: str
    beschreibung: str
    felder: list = field(default_factory=list)

    def skript(self):
        daten = "{{ {" + ", ".join(f"'{f.name}': {f.name} | default('')" for f in self.felder) + "} }}"
        s = {"alias": self.alias, "description": self.beschreibung, "mode": "queued", "max": 20}
        s["fields"] = {f.name: {"name": f.name, "description": f.beschreibung, "required": f.pflicht,
                                "selector": f.selector} for f in self.felder}
        s["sequence"] = [
            {"action": "rest_command.wildkammer_verkauf", "data": {"aktion": self.aktion, "daten": daten},
             "response_variable": "antwort"},
            {"variables": {"ergebnis": "{{ antwort.content }}"}},
            {"stop": "Fertig", "response_variable": "ergebnis"},
        ]
        return s


WERKZEUGE = [
    Werkzeug('bestand', 'bestand', 'Wildkammer Bestand',
             'Zeigt den freien Bestand der Wildkammer: Wurst und Honig (Feld art) mit Preis, Fleisch als Tüten nach Wildart und Teilstück. Frei heißt im Lager und noch nicht bestellt.',
             [
        Feld('suche', "Optionaler Suchbegriff, z. B. 'Salami' oder 'Reh'", False, TEXT),
             ]),
    Werkzeug('kunden_suchen', 'kunden_suchen', 'Wildkammer Kunden suchen',
             'Sucht Kunden nach Namen, auch bei Tippfehlern oder nur Vor- oder Nachnamen. Vor jeder Bestellung zuerst den Kunden suchen.',
             [
        Feld('name', 'Name oder Namensteil', True, TEXT),
             ]),
    Werkzeug('kunde_anlegen', 'kunde_anlegen', 'Wildkammer Kunde anlegen',
             'Legt einen neuen Kunden an. Nur verwenden, wenn die Kundensuche keinen passenden Kunden findet und der Nutzer bestätigt hat, dass es ein neuer Kunde ist.',
             [
        Feld('name', 'Vollständiger Name', True, TEXT),
        Feld('telefon', 'Telefonnummer, optional', False, TEXT),
        Feld('notiz', 'Notiz, optional', False, TEXT),
             ]),
    Werkzeug('bestellung_anlegen', 'bestellung_anlegen', 'Wildkammer Bestellung anlegen',
             'Legt eine Bestellung an und reserviert die Ware. Bestellt werden kann nur, was frei im Lager ist; die ganze Bestellung wird gebucht oder gar nichts. Pfefferbeißer gibt es als 5er-Pack und 10er-Pack, das muss immer klar sein. Honig gibt es als Rapshonig und Lindenhonig im 500-g-Glas, er wird wie Wurst mit produkt bestellt. Fleisch wird in Tüten bestellt (die ältesten passenden zuerst). Will der Nutzer vorbestellen (z. B. für die nächste Charge) oder ist nicht alles da: vorbestellung auf ja. Dann wird nichts reserviert, auch wenn Ware da ist. Umgewandelt wird nur auf ausdrücklichen Wunsch des Nutzers (Werkzeug Vorbestellung umwandeln).',
             [
        Feld('kunde_id', 'Kundennummer aus der Kundensuche (bevorzugt)', False, zahl(1, 100000)),
        Feld('kunde', 'Kundenname, nur wenn er exakt einem Kunden entspricht', False, TEXT),
        Feld('positionen', 'JSON-Liste. Wurst: {"produkt": "Salami", "menge": 2}. Fleisch: {"wildart": "Reh", "teil": "Rücken", "menge": 1}. Beispiel: [{"produkt": "Pfefferbeißer 10er-Pack", "menge": 1}, {"wildart": "Schwarzwild", "teil": "Keule", "menge": 2}]', True, MEHRZEILIG),
        Feld('notiz', 'Notiz zur Bestellung, optional', False, TEXT),
        Feld('vorbestellung', 'ja = Vorbestellung ohne Lagerprüfung (Ware fehlt noch)', False, auswahl(['nein', 'ja'])),
             ]),
    Werkzeug('bestellungen', 'bestellungen', 'Wildkammer Bestellungen',
             'Listet Bestellungen mit Positionen, Summe, bezahlt und offen. Filter: offen (Standard, alles was noch nicht bezahlt oder nicht ausgeliefert ist), unbezahlt, nicht_ausgeliefert, vorbestellt (wartet auf Ware), abgeschlossen oder alle.',
             [
        Feld('filter', 'offen, unbezahlt, nicht_ausgeliefert, vorbestellt, abgeschlossen (bezahlt und geliefert) oder alle', False, auswahl(['offen', 'unbezahlt', 'nicht_ausgeliefert', 'vorbestellt', 'abgeschlossen', 'alle'])),
        Feld('kunde', 'Nur Bestellungen dieses Kunden, optional', False, TEXT),
             ]),
    Werkzeug('bezahlt', 'bezahlt', 'Wildkammer Zahlung buchen',
             'Bucht eine Zahlung. Ohne Betrag wird der ganze offene Rest als bezahlt gebucht. Hat der Kunde einen anderen Betrag gegeben und ist die Sache damit erledigt (z. B. 50 statt 54 Euro), betrag nennen und rest_erlassen auf ja setzen: Die Differenz wird als Rabatt gebucht. Ohne rest_erlassen ist es eine Teilzahlung und der Rest bleibt offen. Im Zweifel nachfragen. Hat jemand mehrere offene Bestellungen, vorher mit den Bestellungen klären, welche gemeint ist.',
             [
        Feld('bestellung_id', 'Bestellnummer', True, zahl(1, 100000)),
        Feld('betrag', 'Erhaltener Betrag in Euro, optional', False, TEXT),
        Feld('rest_erlassen', 'ja, wenn die Bestellung mit diesem Betrag erledigt ist', False, auswahl(['nein', 'ja'])),
        Feld('methode', 'Bar, Überweisung, PayPal …, optional', False, TEXT),
             ]),
    Werkzeug('ausgeliefert', 'ausgeliefert', 'Wildkammer Auslieferung buchen',
             'Markiert eine Bestellung als komplett ausgeliefert. Die Wurst verlässt das Lager, die Fleischtüten werden ausgelagert.',
             [
        Feld('bestellung_id', 'Bestellnummer', True, zahl(1, 100000)),
             ]),
    Werkzeug('stornieren', 'stornieren', 'Wildkammer Bestellung stornieren',
             'Storniert eine noch nicht ausgelieferte BESTELLUNG eines Kunden und gibt die Ware wieder frei. Nur nach ausdrücklicher Bestätigung des Nutzers. Nicht für Etiketten oder Tüten – dafür Wildkammer Etikett stornieren.',
             [
        Feld('bestellung_id', 'Bestellnummer', True, zahl(1, 100000)),
             ]),
    Werkzeug('etikett_stornieren', 'etikett_stornieren', 'Wildkammer Etikett stornieren',
             'Nimmt gedruckte Fleischetiketten (Tüten, Nummer W-…) wieder aus dem Lager, z. B. wenn zu viele oder falsche gedruckt wurden: „storniere das letzte Etikett“, „storniere die letzten drei“, „storniere Etikett W-000123“. Ohne nummer: die zuletzt gedruckten (anzahl, nur von heute). Mit nummer: genau diese Tüte; ist sie nicht gerade eben gedruckt worden, vorher kurz bestätigen lassen. Tüten in einer offenen Bestellung werden nicht storniert (Fehler tuete_bestellt). Nicht für Bestellungen. Den Text aus „sagen“ vorlesen.',
             [
        Feld('nummer', 'Nummer vom Etikett, z. B. W-000123 oder 123; leer für das zuletzt gedruckte', False, TEXT),
        Feld('anzahl', 'Wie viele der zuletzt gedruckten, Standard 1', False, zahl(1, 20)),
             ]),
    Werkzeug('etikett_nachdrucken', 'nachdrucken', 'Wildkammer Etikett nachdrucken',
             'Druckt das Etikett einer vorhandenen Fleischtüte (W-Nummer) oder Wurst-/Honigpackung (P-Nummer) noch einmal, z. B. wenn es beschädigt ist. Gleiche Nummer, gleicher QR-Code, am Bestand ändert sich nichts.',
             [
        Feld('nummer', 'Nummer vom Etikett, z. B. W-000123, P-000045 oder nur 123 (dann Fleischtüte)', True, TEXT),
             ]),
    Werkzeug('zurueckstellen', 'zurueckstellen', 'Wildkammer Bestellung zurückstellen',
             'Stellt eine offene Bestellung ganz oder teilweise zurück: Die reservierte Ware wird für andere frei, das Zurückgestellte wartet als Vorbestellung, bis der Nutzer sie wieder umwandelt. Ohne positionen die ganze Bestellung (nur wenn noch nichts geliefert ist). Mit positionen nur dieser Teil; er wird eine eigene Vorbestellung für denselben Kunden, der Rest bleibt in der Bestellung. Nur nach Bestätigung des Nutzers.',
             [
        Feld('bestellung_id', 'Bestellnummer', True, zahl(1, 100000)),
        Feld('positionen', 'Optional, JSON-Liste des Teils, der warten soll, z. B. [{"produkt": "Salami", "menge": 2}, {"wildart": "Schwarzwild", "teil": "Keule", "menge": 1}]', False, MEHRZEILIG),
             ]),
    Werkzeug('aktivieren', 'aktivieren', 'Wildkammer Vorbestellung umwandeln',
             'Wandelt eine Vorbestellung in eine normale Bestellung um und reserviert die Ware, wenn alles frei ist. Sonst kommt zurück, was fehlt. Nur auf ausdrücklichen Wunsch des Nutzers, nie von selbst.',
             [
        Feld('bestellung_id', 'Bestellnummer', True, zahl(1, 100000)),
             ]),
    Werkzeug('wurst_zugang', 'wurst_zugang', 'Wildkammer Wurst einbuchen',
             'Bucht fertige Wurst oder abgefüllten Honig ins Lager, z. B. nach der Produktion oder dem Abfüllen.',
             [
        Feld('produkt', "Produkt, z. B. 'Salami' oder 'Pfefferbeißer 5er-Pack'", True, TEXT),
        Feld('menge', 'Anzahl Packungen, Stück oder Gläser', True, zahl(1, 100000)),
             ]),
    Werkzeug('wurst_korrektur', 'wurst_korrektur', 'Wildkammer Inventur korrigieren',
             'Korrigiert den Bestand von Wurst oder Honig nach einer Zählung. Menge ist die Abweichung, z. B. -2. Grund ist Pflicht.',
             [
        Feld('produkt', 'Produkt', True, TEXT),
        Feld('menge', 'Abweichung, positiv oder negativ', True, zahl(-10000, 10000)),
        Feld('grund', 'Grund der Korrektur', True, TEXT),
             ]),
    Werkzeug('wurst_entnahme', 'wurst_entnahme', 'Wildkammer Wurst entnehmen',
             'Nimmt Wurst oder Honig ohne Kunde aus dem Lager, z. B. für Eigenverbrauch, als Geschenk, Probe oder weil sie verdorben ist. Bestellte (reservierte) Ware kann nicht entnommen werden.',
             [
        Feld('produkt', 'Produkt', True, TEXT),
        Feld('menge', 'Anzahl Packungen, Stück oder Gläser', True, zahl(1, 100000)),
        Feld('grund', 'Eigenverbrauch, Geschenk, Probe, Verdorben oder Sonstiges; Standard Eigenverbrauch', False, TEXT),
             ]),
    Werkzeug('eigenbedarf', 'eigenbedarf', 'Wildkammer Eigenbedarf',
             'Wurst und Honig, die Julius für sich selbst behält („für mich“). Zurückgelegte Ware bleibt im Lager, ist aber nicht frei und kann nicht bestellt werden. aktion: zuruecklegen (aus freier Ware, z. B. „leg 2 Salami für mich zurück“), verbraucht (selbst gegessen, verlässt das Lager), freigeben (wieder in den Verkauf) oder anzeigen (was liegt für mich?). Den Text aus „sagen“ vorlesen.',
             [
        Feld('aktion', 'anzeigen, zuruecklegen, verbraucht oder freigeben; Standard anzeigen', False, auswahl(['anzeigen', 'zuruecklegen', 'verbraucht', 'freigeben'])),
        Feld('produkt', 'Produkt, z. B. Salami oder Lindenhonig; leer bei anzeigen', False, TEXT),
        Feld('menge', 'Anzahl Packungen oder Gläser, Standard 1', False, zahl(1, 10000)),
             ]),
    Werkzeug('rabatt', 'rabatt', 'Wildkammer Rabatt',
             'Setzt einen Rabatt in Euro auf eine ganze Bestellung, z. B. wenn ein niedrigerer Preis vereinbart wurde. 0 entfernt den Rabatt. Den Rabatt aus der Differenz zum vereinbarten Betrag errechnen lassen, indem erst die Bestellung abgefragt wird.',
             [
        Feld('bestellung_id', 'Bestellnummer', True, zahl(1, 100000)),
        Feld('betrag', 'Rabatt in Euro', True, TEXT),
             ]),
    Werkzeug('bestellung_aendern', 'bestellung_aendern', 'Wildkammer Bestellung ändern',
             'Ändert eine offene Bestellung oder eine Vorbestellung: setzt die neue Gesamtmenge eines Wurst- oder Honigprodukts (0 entfernt es, ein neues Produkt wird ergänzt; bei offenen Bestellungen mehr nur aus freiem Lager, Vorbestellungen reservieren nichts) und/oder das Bestelldatum (JJJJ-MM-TT). Nur bei Vorbestellungen: wildart und teil mit menge setzen die Gesamtzahl Tüten dieses Fleischwunsches (0 entfernt ihn). Erst die Bestellung abfragen, um die Nummer zu kennen.',
             [
        Feld('bestellung_id', 'Bestellnummer', True, zahl(1, 100000)),
        Feld('produkt', 'Wurst- oder Honigprodukt', False, TEXT),
        Feld('menge', 'Neue Gesamtmenge', False, zahl(0, 1000)),
        Feld('datum', 'Neues Bestelldatum JJJJ-MM-TT', False, TEXT),
        Feld('wildart', 'Nur Vorbestellung – Wildart des Fleischwunsches, z. B. Reh', False, TEXT),
        Feld('teil', 'Nur Vorbestellung – Teilstück des Fleischwunsches, z. B. Rücken', False, TEXT),
             ]),
    Werkzeug('notiz', 'notiz', 'Wildkammer Notiz anlegen',
             'Speichert eine Notiz, z. B. einen Wunsch für Ware, die gerade nicht da ist ("wenn du mal Schwein hast, ein ganzes"). Das ist keine Bestellung und reserviert nichts. Kunde ist freiwillig; bei Kunden erst die Kundensuche nutzen und die kunde_id nehmen.',
             [
        Feld('text', 'Notiztext', True, TEXT),
        Feld('kunde_id', 'Kundennummer, optional', False, zahl(1, 100000)),
        Feld('kunde', 'Kundenname, optional, nur wenn eindeutig', False, TEXT),
             ]),
    Werkzeug('notizen', 'notizen', 'Wildkammer Notizen',
             'Listet die offenen Notizen und Wünsche mit Kunde und Datum.',
             [
             ]),
    Werkzeug('notiz_erledigt', 'notiz_erledigt', 'Wildkammer Notiz erledigt',
             'Hakt eine Notiz als erledigt ab. Erst die Notizen abfragen, um die notiz_id zu kennen.',
             [
        Feld('notiz_id', 'Nummer der Notiz', True, zahl(1, 100000)),
             ]),
    Werkzeug('charge_neu', 'charge_neu', 'Wildkammer neue Charge',
             'Beginnt eine neue Charge für ein Wurst- oder Honigprodukt, z. B. wenn neue Salami kommt, obwohl noch alte da ist. Alles, was danach eingebucht wird, gehört zur neuen Charge. Danach die Menge mit Wurst einbuchen buchen. Kosten der Charge in Euro, wenn genannt.',
             [
        Feld('produkt', 'Wurst- oder Honigprodukt', True, TEXT),
        Feld('name', 'Name der Charge, optional', False, TEXT),
        Feld('kosten', 'Gesamtkosten der Charge in Euro, optional', False, TEXT),
             ]),
    Werkzeug('chargen', 'chargen', 'Wildkammer Chargen',
             'Zeigt je Charge eingebucht, verkauft, entnommen, übrig, Umsatz nach Rabatt, Rabatte, Kosten und Gewinn.',
             [
        Feld('produkt', 'Wurst- oder Honigprodukt, optional', False, TEXT),
             ]),
    Werkzeug('lieferung_zuruecknehmen', 'lieferung_zuruecknehmen', 'Wildkammer Lieferung zurücknehmen',
             'Macht eine versehentlich gebuchte Auslieferung rückgängig. Die Ware kommt zurück ins Lager, die Bestellung ist wieder offen. Nur nach ausdrücklicher Bestätigung des Nutzers.',
             [
        Feld('bestellung_id', 'Bestellnummer', True, zahl(1, 100000)),
             ]),
    Werkzeug('wurst_preis', 'wurst_preis', 'Wildkammer Wurstpreis ändern',
             'Ändert den Preis eines Wurst- oder Honigprodukts. Gilt nur für neue Bestellungen.',
             [
        Feld('produkt', 'Produkt', True, TEXT),
        Feld('preis', 'Neuer Preis in Euro', True, TEXT),
             ]),
    Werkzeug('fleischpreis', 'fleischpreis', 'Wildkammer Kilopreis Fleisch',
             'Setzt den Kilopreis für eine Wildart und ein Teilstück (gilt für die ganze Wildart, z. B. Reh, nicht nur Reh Bock). Nur nach ausdrücklicher Bestätigung. Löschen nur mit loeschen=ja.',
             [
        Feld('wildart', 'z. B. Reh oder Schwarzwild', True, TEXT),
        Feld('teil', 'z. B. Rücken', True, TEXT),
        Feld('preis_kg', 'Euro pro kg, z. B. 18 oder 18,50', False, TEXT),
        Feld('loeschen', 'ja = Kilopreis löschen statt setzen', False, auswahl(['nein', 'ja'])),
             ]),
    Werkzeug('kilopreise', 'kilopreise', 'Wildkammer Kilopreise anzeigen',
             'Zeigt die hinterlegten Kilopreise für Fleisch, optional gefiltert nach Wildart oder Teilstück.',
             [
        Feld('suche', 'z. B. Reh oder Gulasch', False, TEXT),
             ]),
    Werkzeug('umsatz', 'umsatz', 'Wildkammer Umsatz',
             'Gesamtumsatz aller nicht stornierten Bestellungen, davon bezahlt und offen.',
             [
             ]),
    Werkzeug('jahresauswertung', 'jahresauswertung', 'Wildkammer Jahresauswertung',
             'Jahresauswertung mit Vergleich zum Vorjahr: Umsatz, Einnahmen, Bestellungen, Kunden, Fleisch je Wildart (erfasste Stücke und kg, verkaufte Tüten, kg, Umsatz, Ø €/kg), Wurst und Honig (hergestellt, verkauft), Umsatz je Monat und beste Kunden. Alle Zahlen liefert die Wildkammer, nicht selbst rechnen.',
             [
        Feld('jahr', 'Jahr, z. B. 2026; leer = aktuelles Jahr. Beim Jagdjahr das Startjahr (2026 = 1.4.2026–31.3.2027).', False, zahl(2000, 2100)),
        Feld('jagdjahr', 'ja = Jagdjahr 1.4.–31.3. statt Kalenderjahr', False, auswahl(['nein', 'ja'])),
             ]),
    Werkzeug('fleischetikett', 'fleischetikett', 'Wildkammer Fleischetikett drucken',
             'Druckt Fleischetiketten auf dem Niimbot und bucht die Tüten ins Lager (wie „Etikett von Hand“). Wildart so übergeben, wie gesagt (Rehwild, Wildschwein … werden erkannt); „Gemischt“ ist eine eigene Wildart für mehrere Wildarten zusammen – bei „gemischtes Reh“ o. ä. nachfragen. Preis: ohne Angabe automatisch – mit Gewicht kommt der Preis (Kilopreis × Gewicht) aufs Etikett, außer bei Rohware; preis=nein nur, wenn Julius ohne Preis sagt. Fehler kein_kilopreis → fragen „Wie viel Euro pro Kilo? Oder ohne Preis drucken?“, Kilopreis nach Bestätigung mit Wildkammer Kilopreis Fleisch speichern und erneut drucken; Fehler gewicht_fehlt (nur bei preis=ja) → nach den Gramm fragen. „2x Filet“, „Filet mal 2“, „zwei mal Rücken“ auf EINEM Etikett heißt stueckzahl=2 und anzahl=1 (zwei Stück in einer Tüte); anzahl ist nur die Zahl der Etiketten bzw. Tüten. Ist unklar, ob zwei Etiketten oder ein Etikett mit 2x gemeint sind, nachfragen und bei „ein Etikett“ stueckzahl setzen. Nach dem Druck den Text aus „sagen“ vorlesen. Fehler drucker_fehler: Drucker prüfen lassen, dann Wildkammer Etikett nachdrucken mit der Nummer aus nicht_eingebucht.',
             [
        Feld('wildart', 'z. B. Reh, Schwarzwild, Rotwild, Damwild, Gemischt, Ente; auch Reh Bock', True, TEXT),
        Feld('teil', 'Teilstück, z. B. Gulasch, Rücken, Keule', True, TEXT),
        Feld('gramm', 'Gewicht in Gramm (1,4 kg = 1400); nötig für den Preis', False, zahl(1, 50000)),
        Feld('preis', 'leer = automatisch (mit Gewicht: mit Preis); nein = ohne Preis; ja = Preis erzwingen', False, auswahl(['automatisch', 'nein', 'ja'])),
        Feld('anzahl', 'Anzahl Etiketten bzw. Tüten, Standard 1', False, zahl(1, 20)),
        Feld('stueckzahl', 'Stück in einer Tüte, steht als „2x“ auf dem Etikett, z. B. 2 für „2x Filet“', False, zahl(1, 50)),
        Feld('datum', 'leer/heute, JJJJ-MM (nur Monat), JJJJ-MM-TT oder keins', False, TEXT),
             ]),
    Werkzeug('haltbarkeit', 'haltbarkeit', 'Wildkammer Haltbarkeit',
             'Zeigt, welche Tüten Fleisch im Lager über der Haltbarkeit (fällig) sind und welche in den nächsten 14 Tagen fällig werden – je Tüte mit Nummer, Wildart, Teilstück, Einpackdatum und „verbrauchen bis“. Für Fragen wie „Was muss weg?“ oder „Was ist fällig?“. Den Text aus „sagen“ vorlesen.',
             []),
    Werkzeug('textetikett', 'textetikett', 'Wildkammer Textetikett drucken',
             'Druckt ein Etikett mit freiem Text oder einer Zahl auf dem Niimbot – ohne QR-Code, ohne Nummer, wird nicht eingebucht. Für alles, was kein Fleischetikett ist: Namen, Zahlen, „Gefroren am“, Hinweise. Schrift normal 18 pt, kleiner nur wenn nötig; schrift=maximal nur, wenn Julius es groß haben will (z. B. eine Zahl für eine Kiste). Text genau so übergeben, wie Julius ihn sagt (Zahlen als Ziffern). Datum nur, wenn Julius es will. Mehrere Etiketten mit fortlaufender Zahl: anzahl und hochzaehlen=ja (zählt die letzte Zahl im Text weiter). Fehler passt_nicht → Julius um einen kürzeren Text bitten oder format 50x50 anbieten. Gespeicherte Etiketten (z. B. „drucke meine Anschrift“) mit vorlage drucken, dann bleiben Datum, Größe und Schrift wie gespeichert. Nach dem Druck den Text aus „sagen“ vorlesen.',
             [
        Feld('text', 'Der Text fürs Etikett; neue Zeile mit \\n. Leer lassen, wenn vorlage gesetzt ist', False, TEXT),
        Feld('vorlage', 'Name eines gespeicherten Etiketts, z. B. Anschrift. Bei Fehler vorlage_unbekannt die Namen aus vorlagen vorlesen', False, TEXT),
        Feld('datum', 'leer/keins = ohne Datum, heute, oder JJJJ-MM-TT', False, TEXT),
        Feld('anzahl', 'Anzahl Etiketten, Standard 1', False, zahl(1, 20)),
        Feld('hochzaehlen', 'ja = letzte Zahl im Text je Etikett weiterzählen (007, 008 …)', False, auswahl(['nein', 'ja'])),
        Feld('format', 'Etikettgröße, Standard 50x30', False, auswahl(['50x30', '50x50'])),
        Feld('schrift', 'normal = 18 pt (Standard), maximal = so groß wie möglich', False, auswahl(['normal', 'maximal'])),
        Feld('ausrichtung', 'mitte (Standard) oder links (z. B. für eine Anschrift)', False, auswahl(['mitte', 'links'])),
        Feld('speichern_als', 'Als gespeichertes Etikett unter diesem Namen ablegen (überschreibt gleichen Namen)', False, TEXT),
        Feld('drucken', 'nein = nur speichern, nicht drucken (nur zusammen mit speichern_als)', False, auswahl(['ja', 'nein'])),
             ]),
]

# Teile, die nicht dem Schema „Feld rein, Wildkammer-API, Antwort raus“ folgen: Wurstetiketten per Sprache,
# REST-Aufrufe und die beiden Druckskripte. Als YAML, damit sie lesbar bleiben.
AUTOMATION = """
- id: wildkammer_wurst_sprache
  alias: 'Wildkammer: Wurstetiketten per Sprache'
  mode: queued
  max: 5
  triggers:
  - trigger: conversation
    id: Salami
    command:
    - (drucke|druck) (ein|eine|einen|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf|fünfzehn|zwanzig|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16|17|18|19|20|21|22|23|24|25|26|27|28|29|30|31|32|33|34|35|36|37|38|39|40|41|42|43|44|45|46|47|48|49|50) (etikett|etiketten|wurstetikett|wurstetiketten) [für] salami
    - (drucke|druck) [ein] (etikett|etiketten|wurstetikett|wurstetiketten) [für] salami
  - trigger: conversation
    id: Jagdwurst
    command:
    - (drucke|druck) (ein|eine|einen|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf|fünfzehn|zwanzig|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16|17|18|19|20|21|22|23|24|25|26|27|28|29|30|31|32|33|34|35|36|37|38|39|40|41|42|43|44|45|46|47|48|49|50) (etikett|etiketten|wurstetikett|wurstetiketten) [für] (jagdwurst|jagd wurst)
    - (drucke|druck) [ein] (etikett|etiketten|wurstetikett|wurstetiketten) [für] (jagdwurst|jagd wurst)
  - trigger: conversation
    id: Knacker
    command:
    - (drucke|druck) (ein|eine|einen|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf|fünfzehn|zwanzig|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16|17|18|19|20|21|22|23|24|25|26|27|28|29|30|31|32|33|34|35|36|37|38|39|40|41|42|43|44|45|46|47|48|49|50) (etikett|etiketten|wurstetikett|wurstetiketten) [für] knacker
    - (drucke|druck) [ein] (etikett|etiketten|wurstetikett|wurstetiketten) [für] knacker
  - trigger: conversation
    id: Bratwurst
    command:
    - (drucke|druck) (ein|eine|einen|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf|fünfzehn|zwanzig|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16|17|18|19|20|21|22|23|24|25|26|27|28|29|30|31|32|33|34|35|36|37|38|39|40|41|42|43|44|45|46|47|48|49|50) (etikett|etiketten|wurstetikett|wurstetiketten) [für] (bratwurst|bratwürste|brat wurst)
    - (drucke|druck) [ein] (etikett|etiketten|wurstetikett|wurstetiketten) [für] (bratwurst|bratwürste|brat wurst)
  - trigger: conversation
    id: Pfefferbeißer 5er-Pack
    command:
    - (drucke|druck) (ein|eine|einen|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf|fünfzehn|zwanzig|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16|17|18|19|20|21|22|23|24|25|26|27|28|29|30|31|32|33|34|35|36|37|38|39|40|41|42|43|44|45|46|47|48|49|50) (etikett|etiketten|wurstetikett|wurstetiketten) [für] (((pfefferbeißer|pfefferbeisser|pfeffer beißer) (5er|fünfer|5) [pack|packung])|((5er|fünfer) (pfefferbeißer|pfefferbeisser|pfeffer beißer)))
    - (drucke|druck) [ein] (etikett|etiketten|wurstetikett|wurstetiketten) [für] (((pfefferbeißer|pfefferbeisser|pfeffer beißer) (5er|fünfer|5) [pack|packung])|((5er|fünfer) (pfefferbeißer|pfefferbeisser|pfeffer beißer)))
  - trigger: conversation
    id: Pfefferbeißer 10er-Pack
    command:
    - (drucke|druck) (ein|eine|einen|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf|fünfzehn|zwanzig|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16|17|18|19|20|21|22|23|24|25|26|27|28|29|30|31|32|33|34|35|36|37|38|39|40|41|42|43|44|45|46|47|48|49|50) (etikett|etiketten|wurstetikett|wurstetiketten) [für] (((pfefferbeißer|pfefferbeisser|pfeffer beißer) (10er|zehner|10) [pack|packung])|((10er|zehner) (pfefferbeißer|pfefferbeisser|pfeffer beißer)))
    - (drucke|druck) [ein] (etikett|etiketten|wurstetikett|wurstetiketten) [für] (((pfefferbeißer|pfefferbeisser|pfeffer beißer) (10er|zehner|10) [pack|packung])|((10er|zehner) (pfefferbeißer|pfefferbeisser|pfeffer beißer)))
  - trigger: conversation
    id: '?'
    command:
    - (drucke|druck) [(ein|eine|einen|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf|fünfzehn|zwanzig|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15|16|17|18|19|20|21|22|23|24|25|26|27|28|29|30|31|32|33|34|35|36|37|38|39|40|41|42|43|44|45|46|47|48|49|50)] (etikett|etiketten|wurstetikett|wurstetiketten) [für] (pfefferbeißer|pfefferbeisser|pfeffer beißer)
  actions:
  - if: '{{ trigger.id == ''?'' }}'
    then:
    - set_conversation_response: 5er oder 10er Pfefferbeißer? Bitte nochmal mit Größe sagen.
    - stop: Größe fehlt
  - variables:
      anzahl: '{% set w = trigger.sentence.lower().split('' '') %}{% set z = {''ein'': 1, ''eine'': 1, ''einen'': 1, ''zwei'': 2, ''drei'': 3, ''vier'': 4, ''fünf'': 5, ''sechs'': 6, ''sieben'': 7, ''acht'': 8, ''neun'': 9, ''zehn'': 10, ''elf'': 11, ''zwölf'': 12, ''fünfzehn'': 15, ''zwanzig'': 20} %}{{ (z.get(w[1], w[1] | int(1)) if w | length > 2 else 1) | int(1) }}'
  - action: script.wildkammer_wurst_etiketten
    data:
      produkt: '{{ trigger.id }}'
      anzahl: '{{ anzahl }}'
    response_variable: r
  - set_conversation_response: '{% if r.ok %}{{ r.gedruckt }} {{ ''Etikett'' if r.gedruckt | int == 1 else ''Etiketten'' }} {{ trigger.id }} gedruckt und eingebucht.{% if r.druck_unsicher | int > 0 %} Der Drucker hat einen Fehler gemeldet, eingebucht ist trotzdem. Fehlt ein Etikett, im Wurstlager mit Minus korrigieren.{% endif %}{% else %}Das hat nicht geklappt, es wurde nichts gebucht.{% endif %}'
"""

REST = """
wildkammer_verkauf:
  url: http://192.168.178.60:8099/api/verkauf/{{ aktion }}
  method: POST
  content_type: application/json
  payload: '{{ daten | to_json }}'
  timeout: 20
wildkammer_wurst_auftrag:
  url: http://192.168.178.60:8099/api/wurst/druckauftrag
  method: POST
  content_type: application/json
  payload: '{"produkt": {{ produkt | to_json }}}'
wildkammer_wurst_gedruckt:
  url: http://192.168.178.60:8099/api/wurst/gedruckt/{{ auftrag }}
  method: POST
"""

SONDERSKRIPTE = """
wildkammer_wurst_etikett_rendern:
  alias: Wildkammer Wurstetikett rendern
  mode: queued
  max: 50
  fields:
    a:
      description: Druckauftrag aus der Wildkammer
  sequence:
  - action: niimbot.print
    target:
      device_id: 9cea996fbc0962ebe6d27af33baf87e9
    data:
      width: 384
      height: 240
      density: 3
      payload:
      - type: text
        value: '{{ a.zeile1 }}'
        x: 8
        y: 70
        size: '{{ 46 if a.zeile1 | length <= 8 else 34 if a.zeile1 | length <= 12 else 30 }}'
      - type: text
        value: '{{ a.zeile2 or '' '' }}'
        x: 8
        y: 134
        size: 26
      - type: text
        value: '{{ a.code }}'
        x: 8
        y: 204
        size: 24
      - type: qrcode
        data: http://192.168.178.60:8099/w/{{ a.nummer }}
        x: 236
        y: 44
        boxsize: 4
        border: 4
        eclevel: m
      - type: text
        value: '{{ a.datum }}'
        x: 244
        y: 204
        size: 24
  - variables:
      fertig:
        gedruckt: true
  - stop: Gedruckt
    response_variable: fertig
wildkammer_wurst_etiketten:
  alias: Wildkammer Wurstetiketten drucken
  description: Druckt Etiketten für fertige Wurst auf dem Etikettendrucker und bucht jede gedruckte Packung ins Lager. Statt zusätzlich einzubuchen.
  mode: queued
  max: 5
  fields:
    produkt:
      name: produkt
      description: Produkt
      required: true
      selector:
        text: null
    anzahl:
      name: anzahl
      description: Anzahl Etiketten (1 bis 50)
      required: true
      selector:
        number:
          min: 1
          max: 50
          mode: box
  sequence:
  - variables:
      gedruckt: 0
      unsicher: 0
  - repeat:
      count: '{{ [anzahl | int(1), 50] | min }}'
      sequence:
      - action: rest_command.wildkammer_wurst_auftrag
        data:
          produkt: '{{ produkt }}'
        response_variable: auftrag
      - if: '{{ not auftrag.content.ok }}'
        then:
        - variables:
            ergebnis: '{{ auftrag.content }}'
        - stop: Produkt unklar
          response_variable: ergebnis
      - variables:
          druck:
            gedruckt: false
      - action: script.wildkammer_wurst_etikett_rendern
        data:
          a: '{{ auftrag.content }}'
        response_variable: druck
        continue_on_error: true
      - variables:
          unsicher: '{{ unsicher + (0 if druck.gedruckt else 1) }}'
      - action: rest_command.wildkammer_wurst_gedruckt
        data:
          auftrag: '{{ auftrag.content.auftrag }}'
      - variables:
          gedruckt: '{{ gedruckt + 1 }}'
  - variables:
      ergebnis:
        ok: true
        gedruckt: '{{ gedruckt }}'
        druck_unsicher: '{{ unsicher }}'
  - stop: Fertig
    response_variable: ergebnis
"""


class _Dumper(yaml.SafeDumper):
    pass


_Dumper.add_representer(type(None), lambda d, _: d.represent_scalar("tag:yaml.org,2002:null", ""))


def paket():
    skripte = {f"wildkammer_{w.name}": w.skript() for w in WERKZEUGE}
    skripte.update(yaml.safe_load(SONDERSKRIPTE))
    return {"wildkammer_verkauf": {"automation": yaml.safe_load(AUTOMATION), "rest_command": yaml.safe_load(REST),
                                  "script": skripte}}


def text():
    return KOPF + yaml.dump(paket(), Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=10**6)


def main(argv):
    neu = text()
    alt = open(ZIEL, encoding="utf-8").read() if os.path.exists(ZIEL) else ""
    if "--pruefen" in argv:
        if alt != neu:
            print("wildkammer_verkauf.yaml ist nicht aktuell: python werkzeuge/verkauf_paket.py ausführen")
            return 1
        return 0
    if alt != neu:
        with open(ZIEL, "w", encoding="utf-8") as f:
            f.write(neu)
        print("geschrieben:", os.path.normpath(ZIEL))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
