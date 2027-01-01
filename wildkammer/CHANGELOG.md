# Änderungen

## 2.51.0 – 01.01.2027
- Sprache: Etiketten gezielt stornieren. „Storniere das letzte Etikett“, „Storniere die letzten drei Etiketten“ (gedruckt in den letzten 12 Stunden) und „Storniere Etikett 123“ bzw. „W-000123“.
- Ein einfaches „Storno“ trifft weiterhin nur das gerade gedruckte Etikett; doppelt gesagt wird nichts Zweites storniert.
- Tüten in einer offenen Bestellung werden nie per Storno entfernt.
- Neues KI-Werkzeug „Wildkammer Etikett stornieren“ (in Home Assistant einmal freigeben). Das Werkzeug für Bestellungen sagt dem Assistenten jetzt ausdrücklich, dass es nicht für Etiketten gedacht ist.

## 2.50.0 – 01.01.2027
- Neu: „Für mich“ (Eigenbedarf) im Laden-Tab. Wurst und Honig für dich zurücklegen: bleibt im Lager, ist aber nicht frei und nicht bestellbar. „Gegessen“ bucht aus, „In den Verkauf“ gibt wieder frei. Zuletzt selbst Verbrauchtes steht darunter.
- Der Laden zeigt je Produkt „… für mich“, die Produktseite ebenso.
- Entnahmen mit Grund „Eigenverbrauch“ (Laden, Scan, Sprache) nehmen zuerst aus „Für mich“.
- Sprachwerkzeug „Wildkammer Eigenbedarf“ (zurücklegen, gegessen, freigeben, anzeigen). In Home Assistant einmal freigeben.
- Datenbank-Stand 3 (neue Spalte für den Eigenbedarf, mit Sicherung vor der Umstellung).

## 2.49.1 – 01.01.2027
- Wurstfleisch ist Rohware für die Wurst (wie Hack und Rippenfleisch), nicht verkäuflich.

## 2.49.0 – 01.01.2027
- Neu: Tüten nachträglich umbenennen. Auf der Seite einer Tüte unter „Bezeichnung“ Wildart, Teilstück und Stück in der Tüte ändern, z. B. „2x Rücken“ in „Rücken halb“.
- Fleischliste: Nach dem Bearbeiten einer Tüte (Gewicht, Bezeichnung, Löschen) geht es wieder an dieselbe Stelle der Liste statt nach oben, die Filter bleiben. Gewicht speichern führt direkt zurück zur Liste.
- Die Liste zeigt „2x Rücken“, wenn mehrere Stück in der Tüte sind.
- Rippenfleisch ist Rohware für die Wurst (wie Hack), nicht verkäuflich.
- Sprache: „Etikett Filet mal 2“ wird ein Etikett „2x Filet“ statt nur „Filet“. Der KI-Assistent bekommt dazu eine klarere Beschreibung von Anzahl (Etiketten) und Stückzahl (Stück in der Tüte).

## 2.48.3 – 29.12.2026
- Die Stück-Nummer ist überall ausgeblendet: keine Spalte „Stück“ mehr in der Tütenliste und im CSV-Export, kein „Stück …“ mehr bei der Tüte, bei der aktiven Wildart und in der Jahresauswertung.
- Der Sprachbefehl „Neues Stück“ ist entfernt. Intern bleibt die Zuordnung bestehen, an den Daten ändert sich nichts.

## 2.48.2 – 29.12.2026
- Nach einem erfolgreichen Update erscheint keine Meldung „Wildkammer aktualisiert“ mehr in Home Assistant. Eine alte Meldung wird weggeräumt. Gemeldet wird nur noch, wenn etwas schiefgeht.

## 2.48.1 – 29.12.2026
- Neu: Die Anleitung steht in Home Assistant unter Wildkammer → Dokumentation, auf dem Stand aller Neuerungen (Kategorien, Haltbarkeit, Text-Etikett, Auslager-Modus, neuer Look …).
- Die Anleitungen im Repository sind ergänzt.

## 2.48.0 – 29.12.2026
- Fleisch-Kategorien: Im Fleisch-Tab steht oben je Kategorie eine Kachel mit Anzahl und kg, z. B. Schwarzwild, Reh, Zubereitet.
  - Antippen zeigt alles aus dieser Kategorie, nach Teilstück zusammengefasst, z. B. „Keule · Bache 1 · Frischling 1 · 2,1 kg“. Ein Teilstück antippen zeigt die einzelnen Tüten.
  - Schwarzwild umfasst auch Frischling, Bache, Keiler, Überläufer und Wildschwein. Reh umfasst auch Bock, Ricke und Kitz.
  - Wildarten ohne Kategorie, etwa Wildlachs oder Gamswild, bekommen automatisch eine eigene Kachel.
- Neue Wildart „Zubereitet“ für eingefrorene fertige Gerichte, als Auswahl bei „Etikett von Hand“ und per Sprache („Zubereitet“, „Fertiggericht“).
- Kategorien bearbeiten (Fleisch → „Kategorien bearbeiten“ oder Mehr → Fleisch-Kategorien):
  - umbenennen
  - festlegen, was dazugehört
  - Reihenfolge ändern
  - neue anlegen, entfernen, auf Standard zurücksetzen
- Mehrere gleiche Text-Etiketten gehen als ein Druckauftrag mit Kopien raus und sind dadurch deutlich schneller. Kann die Niimbot-Integration keine Kopien, druckt die Wildkammer einzeln wie bisher.

## 2.47.3 – 28.12.2026
- Sofortige Rückmeldung beim Drucken und Speichern:
  - Der Knopf zeigt gleich „Druckt …“ mit Kreisel und ist gesperrt, solange es läuft.
  - Unter Android vibriert das Telefon kurz, auf dem iPhone soweit es die App zulässt.
  - Ist der Druck fertig, erscheint unten eine grüne Bestätigung, z. B. „✓ 1 Etikett Reh – Keule gedruckt“.
- Kein doppelter Druck mehr durch mehrfaches Tippen:
  - Jedes Formular wird nur einmal ausgeführt, das prüft auch der Server.
  - Nach einem Druck sind die Knöpfe 1,5 Sekunden gesperrt, damit ein nachgeschobenes Tippen nicht gleich das nächste Etikett druckt.
- Knöpfe geben beim Antippen sichtbar nach.

## 2.47.2 – 28.12.2026
- Behoben: Beim Öffnen der App ließ sich die erste Seite auf dem iPhone nicht scrollen, erst nach einem Wechsel des Reiters. Die Schriften verschieben die Seite nach dem Laden nicht mehr, und die Seite wird nach dem Laden noch einmal vermessen.

## 2.47.1 – 28.12.2026
- Die Leiste unten sitzt wieder fest am unteren Rand und ist deckend. Sie schwebte zu hoch, und der Seiteninhalt schien durch.
- Auch die Überschrift oben ist jetzt deckend. Beim Scrollen scheint nichts mehr durch.

## 2.47.0 – 28.12.2026
- Neuer Look (Entwurf A „Graugrün & Moos“):
  - dunkles Graugrün mit Moosgrün als Akzent
  - Überschriften und große Zahlen in Bricolage Grotesque, Text in Inter; beide Schriften sind in der App eingebaut und funktionieren ohne Internet
  - rundere Karten und Knöpfe
- Die Leiste unten schwebt jetzt als abgerundete Leiste. Bei „Bestellungen“ zeigt ein Zähler die offenen Bestellungen.
- Heute: oben drei Schnellknöpfe (Etikett drucken, Tüte scannen, Neue Bestellung). Unter „Startseite anpassen“ lassen sie sich verschieben oder ausblenden. Die Zahlen bei den Hinweisen stehen in großen Kästchen.
- Fleisch: Haltbarkeit als farbiger Balken (fällig, in 14 Tagen, in Ordnung).
- Laden: Die −/+-Knöpfe sitzen zusammen in einem Feld. Minus ist nicht mehr rot, Plus ist grün.
- Auswahl-Chips: Die gewählte Option ist hell hinterlegt.

## 2.46.1 – 27.12.2026
- Haltbarkeit je Wildart, z. B. Wildlachs 3 Monate. Reihenfolge: eigenes Datum der Tüte → Teilstück → Wildart → allgemein.
- In den Einstellungen stehen jetzt alle Wildarten und Teilstücke, die im Lager liegen, auch frei getippte wie „Lachs“.
- Übersicht: Gleiche Tüten (gleiche Wildart, gleiches Teilstück, gleiche Fälligkeit) stehen als eine Zeile mit „7 Tüten“. Antippen öffnet die Fleischliste mit genau diesen Tüten.
- Jede Zeile zeigt, woher die Haltbarkeit kommt.
- „Später“ ist bei bis zu 15 Zeilen aufgeklappt.

## 2.46.0 – 27.12.2026
- Haltbarkeit auf einen Blick: Im Tab Fleisch stehen oben drei Kacheln: fällig, in 14 Tagen, in Ordnung. Antippen öffnet die Übersicht.
- Die Seite Haltbarkeit ist jetzt die Übersicht über alle Tüten im Lager, früheste zuerst, in vier Gruppen:
  - fällig
  - in den nächsten 14 Tagen
  - in den nächsten 3 Monaten
  - später (eingeklappt)
- Die Einstellungen stehen eingeklappt darunter.
- Sprache und Claude: neues Werkzeug „Wildkammer Haltbarkeit“, z. B. für „Was ist fällig?“.

## 2.45.1 – 27.12.2026
- Text-Etikett: Ausrichtung „Mittig“ oder „Linksbündig“. Linksbündig stehen die Zeilen links untereinander, der Block sitzt mittig auf dem Etikett, z. B. für eine Anschrift. Gespeicherte Etiketten behalten die Ausrichtung.
- Sprachwerkzeug: Ausrichtung wählbar. Ein Etikett lässt sich auch nur speichern, ohne es zu drucken („speichern_als“, „drucken=nein“).

## 2.45.0 – 27.12.2026
- Text-Etiketten speichern: Unter „Zuletzt“ auf „☆ Speichern“ tippen oder im Formular „Als Vorlage speichern“ mit eigenem Namen. Gespeicherte Etiketten stehen oben auf der Seite und lassen sich mit einem Tipp drucken. Antippen lädt sie zum Ändern, Umbenennen oder Löschen.
- Per Sprache: „Drucke meine Anschrift“ druckt das gespeicherte Etikett mit diesem Namen.
- Neu: Mehr → Haltbarkeit im Frost.
  - Allgemein einstellen, nach wie vielen Monaten eine Tüte verbraucht sein sollte (Standard 12, wie bisher).
  - Für einzelne Teilstücke abweichend, z. B. Hack 4 Monate.
  - Liste der fälligen und bald fälligen Tüten.
- Jede Tüte kann ein eigenes Datum „Verbrauchen bis“ bekommen. Auf der Tütenseite antippen und 3, 6, 9 oder 12 Monate ab Einpackdatum oder einen festen Tag wählen. Das eigene Datum geht vor Teilstück und allgemeiner Einstellung.
- Auf „Heute“ und in der Fleischliste steht jetzt „fällig“ bzw. „bald fällig“ statt fest „über 1 Jahr“.
- Nachricht aufs Handy, wenn Tüten fällig werden: einmal am Tag zur Uhrzeit der Zahlungserinnerung, je Tüte nur einmal. Lässt sich abschalten.
- Datenbank-Stand 2 (zwei neue Spalten an den Tüten). Vor der Umstellung wird automatisch gesichert.

## 2.44.4 – 27.12.2026
- Text-Etiketten, die per Sprache oder über Claude gedruckt werden, stehen jetzt auch auf der Seite Text-Etikett unter „Zuletzt“ und lassen sich dort nachdrucken.

## 2.44.3 – 27.12.2026
- Skript „Wildkammer: Textetikett rendern“ nimmt das Layout jetzt auch als JSON-Text an, damit Claude über den Home-Assistant-Connector fertige Etiketten direkt drucken kann.

## 2.44.2 – 27.12.2026
- Text-Etikett: Selbst getippte Zeilen, z. B. eine Anschrift, werden nicht mehr zerrissen. Die Schrift wird lieber etwas kleiner, bis etwa 10 pt.

## 2.44.1 – 27.12.2026
- Text-Etikett: Die Schrift ist jetzt normal 18 pt. Ist ein Text zu breit, wird er erst umbrochen und nur kleiner, wenn er dann noch nicht passt.
- Wer es groß braucht, z. B. für eine Zahl auf einer Kiste, wählt „So groß wie möglich“ (per Sprache: „groß“).
- Die Vorschau zeigt die Schriftgröße in pt.
- Text und Datum stehen zusammen in der Mitte, das Datum klebt nicht mehr am unteren Rand.

## 2.44.0 – 26.12.2026
- Neu: Text-Etikett (Mehr → Text-Etikett). Beliebiger Text oder eine Zahl, ohne QR-Code und ohne Nummer, wird nicht eingebucht. Wahlweise mit Datum (heute oder ein beliebiger Tag), für 50 × 30 oder 50 × 50 mm.
- Die Schrift wird automatisch so groß wie möglich. Eigene Zeilenumbrüche bleiben, langer Text wird umbrochen.
- Live-Vorschau mit derselben Schrift, die der Drucker nimmt.
- Mehrere Etiketten mit fortlaufender Zahl (Charge 007, 008, 009 …), alle in gleicher Schriftgröße.
- Die letzten Texte stehen unter „Zuletzt“ zum Nachdrucken.
- Sprachassistent mit KI: neues Werkzeug „Wildkammer Textetikett drucken“. In Home Assistant unter Sprachassistenten → Freigeben einmal freigeben.

## 2.43.1 – 25.12.2026
- Der Tab „Lager“ heißt jetzt „Laden“ (Wurst, Honig und weitere gezählte Ware). Fleisch bleibt mit Einzeletiketten im eigenen Tab. Auf der Seite heißen die Abschnitte jetzt „Bestand“ und „Warenwert“, die Spalte heißt „Stück“.

## 2.43.0 – 25.12.2026
- Auslager-Modus: Einmal auf der Tütenseite einschalten, dann wird jede Tüte, die du mit der iPhone-Kamera scannst, beim Öffnen sofort ausgelagert – mit „Rückgängig“. Schaltet sich nach 15 Minuten ohne Scan ab.
- Der Knopf „Nächstes Etikett scannen“ erscheint auf der Tütenseite nur noch, wo die Live-Kamera geht (HTTPS, z. B. in der Home-Assistant-App über Nabu Casa).

## 2.42.4 – 25.12.2026
- Scanner: Bleibt das Kamerabild nach dem ersten Treffer stehen, startet die Kamera von selbst neu – das zweite Etikett wird wieder erkannt.
- Scanner: Auf dem iPhone kein Piepton mehr bei laufender Kamera (kann dort das Bild einfrieren); stattdessen blinkt der Rahmen grün.

## 2.42.3 – 25.12.2026
- Änderungsprotokoll: Home Assistant zeigt beim Update jetzt, was neu ist.

## 2.42.2 – 25.12.2026
- Scanner: Auf dem iPhone wird die Dreifach- bzw. Dual-Weitwinkel-Kamera bevorzugt, die wie die Kamera-App auf Makro umschaltet.
- Scanner: Knopf „Kamera wechseln“, die Wahl wird gemerkt. Unter dem Bild stehen Kamera und Auflösung.

## 2.42.1 – 25.12.2026
- Scanner: Erkennt nach dem ersten Etikett weiter (die Suche blieb bei manchen Codes hängen).
- Scanner: Kleine Etiketten werden auch aus 20–30 cm erkannt. Ein schon erfasstes Etikett wird gemeldet.
- Scanner: Knopf „Lieber Foto“.

## 2.42.0 – 25.12.2026
- Nach „Auslagern“ gleich das nächste Etikett scannen: Die Kamera öffnet sich, jede erkannte Tüte wird sofort ausgelagert, mit „Rückgängig“.
- Unter Scannen gibt es denselben Kamera-Scanner.

## 2.41.0 – 25.12.2026
- Sprachassistent mit KI: Der Preis kommt bei Tüten mit Gewicht automatisch aufs Etikett. Fehlt der Kilopreis, fragt er nach. Bei Rohware nie.
- Anleitung ergänzt: „Wildkammer KI“ als bevorzugten Assistenten festlegen.

## 2.40.1 – 25.12.2026
- Sprache: „rewild“ und „Reh Wild“ werden als Reh erkannt.

## 2.40.0 – 25.12.2026
- Neues Werkzeug „Fleischetikett drucken“ für den KI-Sprachassistenten, mit Rückfragen bei fehlendem Gewicht oder Kilopreis.
- Neues Werkzeug „Kilopreise anzeigen“. „Kilopreis Fleisch“ löscht einen Preis nur noch ausdrücklich.
- Neue Seite Mehr → Sprachassistent mit KI: Einrichtung und Anweisungstext zum Kopieren.

## 2.39.0 – 25.12.2026
- Etikett von Hand: Wildart und Teilstück zum Antippen (häufige zuerst), freie Eingabe bleibt.
- Etikett von Hand: Der Preis wird vor dem Druck angezeigt und danach bestätigt.
- Die Tütenseite zeigt, ob ein Preis auf dem Etikett steht.

## 2.38.0 – 21.12.2026
- Sicherungen in mehreren Ständen (7 Tage, 4 Wochen, 12 Monate), jede geprüft, in /share/wildkammer/sicherungen.
- Vor jedem Home-Assistant-Backup eine frische, saubere Kopie.
- Mehr → Sicherung zeigt den Stand. Push-Nachricht, wenn die letzte Sicherung älter als 48 Stunden ist.

## 2.37.0 – 21.12.2026
- Jahresauswertung unter Auswertung: Kalender- oder Jagdjahr, Vergleich zum Vorjahr, Fleisch je Wildart und Teilstück, Wurst und Honig, Monate, beste Kunden.
- Datenbank-Änderungen laufen jetzt nummeriert und mit automatischer Sicherung vorher.
- Verkaufsseiten intern aufgeräumt (ohne sichtbare Änderung).

## 2.36.0 – 09.12.2026
- Reiter „Vorbestellt“: alle Vorbestellungen zusammen mit Mengen, freiem Bestand und Summe (Fleisch geschätzt).

## 2.35.0 – 08.12.2026
- Vorbestellungen ändern: Wurst, Honig und Fleischwünsche hinzufügen, ändern, entfernen.

## 2.34.0 – 2.34.2 – 06./07.12.2026
- Neue Logos „Hübis Wildprodukte“ (modern und klassisch, 50×30 und 50×50) unter Bilder & Aufkleber.
- Neues App-Symbol: Keiler als Umriss.

## 2.33.0 – 2.33.2 – 06.12.2026
- Logo-Entwürfe für Etiketten. Das Etikettformat ergibt sich aus der Bildgröße.
- Mitgelieferte Bilder werden aktualisiert, solange du sie nicht verändert hast.

## 2.32.0 – 2.32.8 – 05./06.12.2026
- Stückzahl auch für feste Teilstücke.
- PayPal: Betrag änderbar, Knopf „PayPal öffnen“, Nachricht per WhatsApp oder SMS.
- Neues App-Symbol mit Wildschwein, Aufkleber „Hübis Jagd“.

## 2.31.0 – 2.31.1 – 05.12.2026
- Wiegen-Liste mit Rücksprung, Hack mager und durchwachsen.
- Teilstücke-Übersicht mit Bearbeiten. Sprache: „drucke Etikett 5 mal Schnitzel“.

## 2.30.0 – 2.30.1 – 05.12.2026
- Eigene Bilder auf dem B1 drucken, hochladen und löschen (Bilder & Aufkleber).

## 2.29.0 – 03.12.2026
- Port 8099 abgesichert: PIN für Handys, Schlüssel für Home Assistant, Ingress frei.

## 2.28.0 – 2.28.1 – 03.12.2026
- Etiketten nachdrucken, auch Wurstpackungen. Suche per Nummer.
- Erinnerungen in Berliner Zeit, nächtliche Datenkopie.

## 2.27.0 – 03.12.2026
- Vorbestellungen bezahlen. Zu viel bezahlt wird angezeigt.

## 2.26.0 – 2.26.2 – 02.12.2026
- Wildart „Gemischt“ für verkaufsfertiges Hack. Rohware-Hack ist nicht verkäuflich, Gewicht nachtragen.

## 2.24.0 – 2.25.2 – 29.11.2026
- Vorbestellungen: zurückstellen, teilweise zurückstellen, von Hand umwandeln. Hinweis und Push bei neuer Ware.

## 2.23.0 – 28.11.2026
- Etikett von Hand: erneut drucken ohne Neueingabe, letzte Eingaben, zweiter Druckversuch.

Ältere Versionen stehen im Git-Verlauf des Repositorys.
