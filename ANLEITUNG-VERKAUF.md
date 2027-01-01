# Wildkammer: Einrichtung, Wurst, Kunden, Bestellungen und Claude

> Die Bedienung nach aktuellem Stand steht in `wildkammer/DOCS.md` (in Home Assistant unter Wildkammer → Dokumentation).
> Diese Datei beschreibt die Einrichtung und, Version für Version, was dazugekommen ist.

Was neu ist:

- **Wurstlager:** Bestand, Zugänge, Inventurkorrekturen und Preise
- **Kunden und Bestellungen:** Wurst und Fleischtüten, mit den Haken „bezahlt“ und „geliefert“
- **Kilopreise für Fleisch:** optional; ohne Preis bleibt er „offen“
- **Werkzeuge für Claude:** Du schreibst oder diktierst in der Claude-App „Jonas Muster nimmt zwei Salami“, und die Bestellung landet in der Datenbank.

Bestellt werden kann nur, was frei im Lager ist. Frei heißt: im Lager und noch nicht bestellt.

## 1. Sichern

1. Lade in der Wildkammer über **Sicherung** die Datenbank herunter.
2. Lege unter **Einstellungen → System → Sicherungen** ein vollständiges Backup an.

## 2. Add-on aktualisieren

1. Starte **Samba share** und kopiere den Ordner `wildkammer` nach `\\192.168.178.60\addons`. Bestehende Dateien überschreibst du.
2. Warte, bis das Kopieren fertig ist. Öffne dann den **Add-on Store**, wähle oben rechts **Nach Updates suchen** und lade die Seite neu.
3. Öffne „Wildkammer“ und klicke **einmal** auf **Aktualisieren**. Warte, bis Version 2.10.0 läuft.

Deine Fleischdaten bleiben erhalten. Die Datenbank bekommt nur neue Tabellen dazu.

**Falls du die ChatGPT-Version „Fleischmeister“ schon installiert hast:** Lösch `config/packages/fleischmeister_wurst.yaml`. Deren Bestellungen übernimmt diese Version nicht.

## 3. Paket installieren

1. Kopiere `packages/wildkammer_verkauf.yaml` nach `config/packages/`. `wildetikett.yaml` bleibt, wie sie ist.
2. Klicke unter **Entwicklerwerkzeuge → YAML** auf **Konfiguration prüfen** und starte Home Assistant neu.

## 4. In der App einrichten

1. Öffne **Wildkammer** in der Home-Assistant-App, dann **Wurst**. Trag bei jedem Produkt den Bestand über das Feld unter **Zugang** ein.
2. Prüf die Preise, indem du ein Produkt antippst.
3. Öffne **Kunden** und dann **Bestellungen aus der bisherigen Liste übernehmen**. Dort siehst du die 11 Bestellungen über zusammen 426 € und wie viel Wurst sie brauchen.
   - Hast du den Bestand schon eingetragen, tipp nur auf **Übernehmen**.
   - Liegt die Ware im Lager, ist aber noch nicht gebucht, setz den Haken **Fehlende Wurst als Zugang buchen**.
4. Optional: Unter **Wurst → Kilopreise für Fleisch** trägst du Kilopreise ein.

In **Bestellungen** tippst du bei jeder Bestellung auf **bezahlt** oder **geliefert**. Eine versehentliche Zahlung löschst du in der Bestellung über den Mülleimer. „Geliefert“ fragt vorher nach, weil die Ware dann das Lager verlässt.

## 5. Claude anbinden

Claude verbindet sich über deine Nabu-Casa-Adresse mit Home Assistant und sieht nur, was du für Sprachassistenten freigibst.

**In Home Assistant:**

1. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen** und wähle **Model Context Protocol Server**.
2. Öffne **Einstellungen → Sprachassistenten → Freigeben**.
   - Gib alle Skripte frei, die mit **Wildkammer** beginnen.
   - **Nimm alles andere heraus**, vor allem Kühlzelle, Licht und Schalter. Claude kann sonst auch diese Geräte schalten.
   - Die Freigabe gilt auch für Assist am Android-Handy, nicht aber für Alexa.
3. Empfohlen: Leg unter **Einstellungen → Personen → Benutzer** einen Benutzer „Claude“ **ohne** Administratorrechte an.

**In Claude** (claude.ai oder App, je nach Abo):

1. Öffne **Einstellungen → Connectors** und füge einen benutzerdefinierten Connector hinzu.
2. Nimm als Adresse `https://DEINE-ADRESSE.ui.nabu.casa/api/mcp/assist`. Deine Adresse steht unter **Einstellungen → Home Assistant Cloud → Remote-Steuerung**.
   - Nimm bewusst die Endung `/api/mcp/assist` und nicht nur `/api/mcp`. Die Hauptadresse würde Claude Zugriff auf alles geben.
3. Wähle bei der Anmeldung „Sign in now“ und „Use Claude's published identity“. Klicke danach auf **Connect** und melde dich mit dem Benutzer „Claude“ an.
4. Prüf, dass der Connector im Chat oder im Projekt „Wildkammer“ eingeschaltet ist.

**Test:**

- „Wie ist mein Wurstbestand?“
- „Welche Bestellungen sind noch nicht bezahlt?“
- „Karl Otto Beispiel hat bezahlt.“ Claude sollte sagen, dass nichts mehr offen ist.

## 6. Anweisung für Claude

Füg diesen Text in die Anweisungen deines Claude-Projekts „Wildkammer“ ein:

```text
Du verwaltest meine Wildkammer über die Wildkammer-Werkzeuge in Home Assistant.
- Vor jeder Bestellung den Kunden mit der Kundensuche finden. Bei einem eindeutigen Treffer dessen kunde_id
  nehmen. Bei mehreren oder keinem Treffer nachfragen. Neue Kunden nur nach meiner Bestätigung anlegen.
- Pfefferbeißer gibt es als 5er-Pack und 10er-Pack. Ist das unklar, nachfragen.
- Honig: Rapshonig und Lindenhonig im 500-g-Glas, bestellt und gebucht wie Wurst.
- Fleisch wird in Tüten bestellt, mit Wildart und Teilstück, z. B. Reh und Rücken.
- Hack wird nur als Wildart Gemischt verkauft. Hack von Reh, Schwarzwild usw. ist Rohware für die Wurst
  und nicht bestellbar; Gewichte dafür trage ich mit „Gewicht nachtragen“ ein.
- Bestellt werden kann nur, was frei im Lager ist. Ist etwas nicht da, sag mir, was frei ist.
- Mehrere Bestellungen auf einmal nacheinander eintragen und danach gesammelt bestätigen:
  Bestellnummer, Kunde, Positionen, Summe.
- Rechne nie selbst. Summen, offene Beträge und den Umsatz liefert die Wildkammer.
- "X hat bezahlt": erst die offenen Bestellungen von X holen. Bei genau einer Bestellung ohne Betrag
  buchen, bei mehreren nachfragen.
- Stornieren, Inventurkorrekturen, Preisänderungen und "Lieferung zurücknehmen" nur nach meiner
  ausdrücklichen Bestätigung.
- "X will nur 3 statt 4 Salami": Bestellung von X holen und mit "Bestellung ändern" die neue
  Gesamtmenge setzen (0 entfernt das Produkt).
- Antworte kurz und auf Deutsch.
```

## Korrekturen in der App (ab 2.2.0)

Öffne die Bestellung über **Bestellungen** und tipp auf den Kundennamen.

- **Bestellung ändern** (nur offene Bestellungen): Mengen ändern, mit 0 eine Position entfernen, Wurst oder Fleisch dazunehmen, Tüten entfernen, Datum ändern. Mehr geht nur aus freiem Lager. Alles wird zusammen gespeichert oder gar nicht.
- **Lieferung zurücknehmen**: Wenn du versehentlich „geliefert“ getippt hast. Die abgebuchte Wurst kommt zurück ins Lager, Tüten zurück ins Fach, die Bestellung ist wieder offen. Bei übernommenen Altbestellungen wurde nichts abgebucht, also wird auch nichts zurückgebucht.
- **Als früher geliefert markieren**: Für Lieferungen, die schon vor dem Eintragen deines Lagerbestands passiert sind. Der Wurstbestand bleibt gleich.
- **Endgültig löschen**: Erst stornieren, dann erscheint der Knopf. Löscht auch die Zahlungen dieser Bestellung.
- **Doppelte Kunden**: Auf der Kundenseite unter „Doppelt angelegt oder Tippfehler?“ alle Bestellungen auf den richtigen Kunden übertragen. Kunden ohne Bestellungen kannst du dort löschen.

Zahlungen und Rabatt korrigierst du wie bisher auf derselben Seite.

**Wurstlager (ab 2.8.0):** Bei jedem Produkt mit + Packungen einbuchen oder mit − herausnehmen, auch gemischt bei mehreren Produkten. Unten steht, was gebucht wird. Bei Entnahmen erscheint die Auswahl für den Grund. Nur freie, nicht bestellte Ware kann raus. Passt etwas nicht, wird gar nichts gebucht.

**Heute (ab 2.8.0):** Die Startseite zeigt Hinweise (nicht eingebuchte Tüten, Fleisch über 1 Jahr, knappe Wurst unter 5 freien Packungen), was zu liefern ist, und wer noch zahlen muss. Die Packliste findest du dort, unter Bestellungen und unter Mehr.

## Auswertung und Chargen (ab 2.16.0)

Mehr → **Auswertung**: Umsatz (nach Bestelldatum) und Einnahmen (nach Zahlungstag) für einen Zeitraum, nach Produkt, nach Monat und nach Charge.

**Chargen:** Im Lager auf ein Produkt tippen → „Neue Charge beginnen“ mit Name und Kosten. Alles, was danach eingebucht wird, gehört zur neuen Charge. Verkauft wird rechnerisch aus der ältesten Charge zuerst. Pro Charge siehst du verkauft, übrig, Umsatz nach Rabatt und den Gewinn (Umsatz minus Kosten). Der Bestand bisher steht in der Charge „… Start“; deren Kosten kannst du nachtragen.

## Zahlungserinnerung (ab 2.13.0)

Mehr → **Zahlungserinnerung**: Tage (0 = aus), Uhrzeit und Handy wählen, speichern, mit „Test-Nachricht“ prüfen. Einmal am Tag ab der Uhrzeit kommt eine Nachricht mit allen Lieferungen, die länger als eingestellt unbezahlt sind. Antippen öffnet die Wildkammer.

## Notizen (ab 2.12.0)

Für Wünsche, die gerade nicht im Lager sind („wenn du mal Schwein hast, ein ganzes“): Bestellungen → **Notizen**. Text eingeben, Kunde freiwillig. Offene Notizen stehen auf „Heute“ und beim Kunden. Mit **✓ Erledigt** abhaken. Notizen sind keine Bestellungen: Sie reservieren nichts und haben keinen Betrag.

## Honig (ab 2.9.0)

Rapshonig und Lindenhonig (Glas 500 g) stehen im Reiter **Lager** unter der Wurst. Einbuchen und Entnehmen mit + und −, bestellen und ausliefern wie Wurst. Die Preise stehen anfangs auf 0,00 € – tippe auf den Namen und trag den Preis ein. Weitere Sorten legst du unten unter „Neues Produkt“ mit Art „Honig“ an.

## Packliste (ab 2.5.0)

Oben auf **Packliste** tippen, die Bestellungen ankreuzen, die du ausliefern willst, und dann auf **Packliste erstellen** tippen. Du siehst die Gesamtmengen zum Einpacken und darunter jede Bestellung mit dem Betrag, den du noch kassieren musst. **Termin herunterladen** erzeugt einen Kalendereintrag mit der ganzen Liste. **Alle als geliefert buchen** liefert alle ausgewählten Bestellungen auf einmal aus.

## Wurstetiketten per Sprache (ab 2.4.0)

Am Handy: „Okay Nabu, drucke 5 Etiketten Salami“, „drucke ein Etikett Jagdwurst“, „drucke 3 Etiketten 10er Pfefferbeißer“. Erkannt werden Salami, Jagdwurst, Knacker, Bratwurst sowie Pfefferbeißer 5er und 10er. Ohne Größe fragt Assist nach. Jedes gedruckte Etikett bucht eine Packung ins Wurstlager, die Wildart spielt dabei keine Rolle.

Auf dem Etikett stehen Produkt, Packungsnummer (P-…), Datum und ein QR-Code. Wenn du ihn scannst, öffnet sich die Packung. Dort buchst du sie mit Grund aus, z. B. Eigenverbrauch. Packungen für Kunden mit Bestellung bitte über die Bestellung ausliefern und **nicht** zusätzlich scannen, sonst zählen sie doppelt. Ein neues Produkt kannst du erst nach einer Erweiterung per Sprache drucken, über Claude geht es sofort.

## Wurstetiketten (optional)

Das Skript **Wildkammer Wurstetiketten drucken** druckt Etiketten mit Produkt und Datum und bucht jede gedruckte Packung ins Lager. Nutz es **statt** des manuellen Zugangs, sonst zählt die Ware doppelt. Scheitert der Druck, wird nichts gebucht.

## Eigene Teilstücke (ab 2.20.0)
Mehr → Teilstücke: Namen eintragen (z. B. Haxe), optional weitere Aussprachen (Hachse, Haxen) → Anlegen.
Das Add-on schreibt dann `packages/wildkammer_teile.yaml`, lässt Home Assistant prüfen und lädt neu.
Danach gehen sofort „Etikett Haxe“, „drucke 3 Etiketten Haxe“ und „Haxe 800 Gramm“.
Die Standard-Teilstücke (Braten, Keule, Rücken …) sind immer dabei und lassen sich nicht löschen.

## Etikett von Hand und Stückzahl (ab 2.21.0)
Fleisch → „Etikett von Hand“: Wildart, Teilstück (frei), Datum (z. B. für Eingefrorenes), Gramm, Stück in der Tüte, Anzahl.
Druckt über Home Assistant mit QR-Code und bucht ein. Meldet der Drucker einen Fehler, steht die Tüte unter „Nicht eingebucht“.
Auf jeder Tüten-Seite gibt es „Etikett nochmal drucken“.
Datum aufs Etikett: Heute, Monat und Jahr (z. B. 10/2025), bestimmter Tag oder ohne Datum (ab 2.22.0).
„Preis aufs Etikett“ druckt Kilopreis × Gewicht; braucht Gewicht und einen Kilopreis unter Mehr → Kilopreise Fleisch.
Druckt der Drucker nicht: oben „Erneut drucken“, die Eingaben bleiben stehen. „Zuletzt“ zeigt die letzten 8 Eingaben zum Antippen (ab 2.23.0).
Die App versucht jeden Druck zweimal (der B1 wacht oft erst beim ersten Versuch auf).
Mehr → Teilstücke → „Stückzahl an“: Dann druckt „4 mal Schnitzel“ ein Etikett „4x Schnitzel“ (statt vier Etiketten).
Mehrere Etiketten dann mit „drucke 3 Etiketten Schnitzel“.

## Vorbestellungen (ab 2.24.0, Umwandeln von Hand ab 2.25.0)
Neue Bestellung → Haken „Vorbestellung“: reserviert nichts, auch wenn Ware da ist. Mengen sind nicht ans Lager gebunden,
fehlendes Fleisch unten per Wildart/Teilstück.
Offene Bestellung → „Zurückstellen“: Mengen/Tüten wählen → „Auswahl zurückstellen“ macht daraus eine eigene Vorbestellung
für denselben Kunden (Notiz „Rest aus #…“), der Rest bleibt. „Ganze Bestellung zurückstellen“ nur, solange nichts geliefert ist.
Vorbestellungen werden NIE von selbst aktiv. In der Liste bei „✓ lieferbar“ direkt „umwandeln“ oder in der Vorbestellung „In Bestellung umwandeln“ tippen (geht nur, wenn alles frei ist).
Kommt neue Ware (Wurst eingebucht, Plus-Korrektur, neue Tüte) und reicht sie für eine Vorbestellung, steht sie auf Heute
als „jetzt lieferbar“, in der Liste mit „✓ lieferbar“, und mit eingestelltem Gerät (Mehr → Zahlungen) kommt einmal eine Nachricht.
Vorauszahlung (ab 2.27.0): In der Vorbestellung „Bezahlt (Betrag)“ oder bei Fleisch nach Gewicht „Erhalten“ + „Zahlung speichern“.
In der Liste steht dann „✓ bezahlt“ bzw. der bezahlte Betrag. Beim Teilen einer bezahlten Bestellung wandert das zu viel Bezahlte
zur neuen Vorbestellung. Nach dem Umwandeln zeigt die Bestellung „zu viel bezahlt“, falls das Fleisch billiger war.
Vorbestellungen zählen nicht zum Umsatz. Per Claude: vorbestellung=ja, Werkzeuge „zurückstellen“ und „Vorbestellung umwandeln“.

## Etikett nachdrucken (ab 2.28.0)
Beschädigtes Etikett: Tüte (W-…) oder Wurst-/Honigpackung (P-…) öffnen → „Etikett nochmal drucken“. Gleiche Nummer, Bestand bleibt.
QR kaputt: Scannen → „Etikett suchen“ → Nummer vom Etikett eintippen → Öffnen (lagert nichts aus).
Per Claude: „Druck das Etikett W-000123 nochmal“.

## Zugang & PIN (ab 2.29.0)
Port 8099 (QR-Scan mit der Handykamera, direkter Aufruf) braucht einmal pro Gerät eine PIN; das Gerät merkt sich den Zugang.
PIN ansehen/ändern: In der Home-Assistant-App Wildkammer → Mehr → Zugang & PIN (nur dort sichtbar, nicht über Port 8099).
Notausgang: Die PIN steht beim Start auch im Protokoll des Add-ons.
„Alle Handys abmelden“ oder neue PIN: Alle gemerkten Geräte müssen die PIN neu eingeben.
Home Assistant (Sprachbefehle, Claude-Werkzeuge) nutzt einen geheimen Schlüssel, den das Add-on erzeugt
(/data/wildkammer-schluessel) und beim Einspielen in die Pakete schreibt. Kein Eingriff nötig.
Scheitert das Einspielen, bleiben Aufrufe von Home Assistant bis dahin ohne Schlüssel erlaubt (Hinweis auf der Zugang-Seite).

## Eigene Bilder drucken (ab 2.30.0)
Aufkleber oder Logos druckt der B1 als Bild (PNG oder JPEG, schwarz-weiß, 8 Pixel je mm, z. B. 400 × 400 für 50 × 50 mm).
Mitgeliefert ist der Hübijagd-Tütenaufkleber unter dem Namen `huebijagd`.
In der App (ab 2.30.1): Mehr → Bilder & Aufkleber → Anzahl wählen → Drucken. Dort auch neue Bilder hochladen und löschen.
Per Sprache: „Drucke 10 Aufkleber“ oder „Drucke Tütenaufkleber“.
Per Claude: Werkzeug „Wildkammer Bild drucken“ mit `bild` = Name oder das Bild selbst als Base64; mit `name` wird ein neues Bild gespeichert. „Wildkammer Bilder“ listet die gespeicherten.
Die Bilder liegen unter /data/bilder und sind wie alles unter /api/ nur mit Schlüssel abrufbar.
Einmalig: „Wildkammer Bild drucken“ und „Wildkammer Bilder“ unter Einstellungen → Sprachassistenten → Freigeben für Claude freigeben.
Braucht die Niimbot-Integration mit Unterstützung für `dlimg` mit data-URI (imagespec). Druckt sie nichts, die Integration in HACS aktualisieren.

## Wiegen, Hack mager/durchwachsen, Stückzahl per Sprache (ab 2.31.0)
Fleisch → Rohware → antippen: Liste aller Tüten ohne Gewicht, Gramm eintippen, „Gewichte speichern“. Aus einer Tüte führt
„Zurück zur Liste“ wieder dorthin. Im Filter gibt es „Gewicht: nur ohne Gewicht“.
Neue feste Teilstücke „Hack mager“ und „Hack durchwachsen“ (Sprache: „mageres Hack 500 Gramm“, „durchwachsenes Hack“).
Von Reh/Schwarzwild usw. sind sie Rohware wie Hack; als Gemischt verkäuflich, mit eigenem Kilopreis.
Eigene Teilstücke mit „Stückzahl an“: „drucke Etikett 5 mal Schnitzel“ → ein Etikett „5x Schnitzel“;
„drucke 4 Etiketten 5 mal Schnitzel“ → vier Etiketten „5x Schnitzel“. Auch ohne „drucke“: „Etikett 5 mal Schnitzel“ (ab 2.31.1).
Mehr → Teilstücke zeigt alle Teilstücke; „bearbeiten“ für weitere Aussprachen (auch bei festen) und Stückzahl (eigene).

## Stückzahl für alle Teilstücke, PayPal-Betrag (ab 2.32.0)
Mehr → Teilstücke → bearbeiten → „Stückzahl aufs Etikett“ geht jetzt auch bei festen Teilstücken (Rücken, Keule …).
Dann: „4 mal Rücken“ oder „Etikett 4 mal Rücken“ = ein Etikett „4x Rücken“; „drucke 4 Etiketten Rücken“ = vier Etiketten.
Bestellung → PayPal: Betrag lässt sich ändern, Link und Nachricht passen sich an. Auch bei Vorbestellungen (Anzahlung).

## Logos und App-Symbol (ab 2.33.0)
Unter Bilder & Aufkleber liegen die Logos „Hübis Wildprodukte“ (modern und klassisch, 50×30 und 50×50). Das Etikettformat ergibt sich aus der Bildgröße.

## Vorbestellungen ändern und zusammenfassen (ab 2.35.0)
Vorbestellungen lassen sich ändern (Wurst, Honig, Fleischwünsche). Der Reiter „Vorbestellt“ zeigt alles zusammen mit Mengen, freiem Bestand und Summe.

## Jahresauswertung (ab 2.37.0)
Auswertung → Jahresauswertung: Kalender- oder Jagdjahr, Vergleich zum Vorjahr, Fleisch je Wildart und Teilstück, Wurst und Honig, beste Kunden.

## Sicherungen (ab 2.38.0)
Sicherungen in mehreren Ständen unter /share/wildkammer/sicherungen, vor jedem Home-Assistant-Backup eine frische Kopie. Mehr → Sicherung zeigt den Stand.

## Etikett von Hand mit Auswahl (ab 2.39.0)
Wildart und Teilstück zum Antippen, freie Eingabe bleibt. Der Preis wird vor dem Druck angezeigt.

## Sprachassistent mit KI (ab 2.40.0)
Mehr → Sprachassistent mit KI: Einrichtung und Anweisungstext. Werkzeuge u. a. „Fleischetikett drucken“, „Kilopreise“, „Textetikett drucken“, „Haltbarkeit“. Jedes neue Werkzeug einmal unter Einstellungen → Sprachassistenten → Freigeben freigeben.

## Scannen und Auslager-Modus (ab 2.42.0, Auslager-Modus ab 2.43.0)
Nach „Auslagern“ auf „Auslager-Modus an“ tippen. Danach wird jede mit der iPhone-Kamera gescannte Tüte beim Öffnen sofort ausgelagert, mit „Rückgängig“. Der Modus geht 15 Minuten nach dem letzten Scan von selbst aus.

## Laden (ab 2.43.1)
Der frühere Tab „Lager“ heißt „Laden“: Wurst, Honig und weitere gezählte Ware.

## Text-Etikett (ab 2.44.0)
Mehr → Text-Etikett: freier Text oder eine Zahl, ohne QR-Code.
- Optional mit Datum, 50×30 oder 50×50 mm, normal 18 pt, mittig oder linksbündig.
- Fortlaufende Zahlen möglich. Gleiche Etiketten gehen als ein Auftrag mit Kopien raus (ab 2.48.0).

## Gespeicherte Text-Etiketten, Haltbarkeit (ab 2.45.0)
- Text-Etiketten unter „Zuletzt“ mit ☆ speichern, dann oben mit einem Tipp drucken. Per Sprache: „Drucke meine Anschrift“.
- Haltbarkeit im Frost: allgemein, je Wildart, je Teilstück und je Tüte („Verbrauchen bis“), mit Handy-Nachricht. Die Übersicht dazu gibt es ab 2.46.0.

## Neuer Look (ab 2.47.0)
Graugrün mit Moosgrün, eingebaute Schriften, Schnellknöpfe auf Heute, Zähler an „Bestellungen“. Knöpfe zeigen beim Drucken sofort „Druckt …“, doppeltes Tippen druckt nicht doppelt (ab 2.47.3).

## Fleisch-Kategorien (ab 2.48.0)
Kacheln im Fleisch-Tab je Kategorie, Schwarzwild mit Frischling, Bache, Keiler usw., eigene Wildarten automatisch, Wildart „Zubereitet“ für fertige Gerichte. Bearbeiten unter Mehr → Fleisch-Kategorien.

## Tüten nachträglich ändern (ab 2.49.0)
Auf der Seite einer Tüte unter „Bezeichnung“ Wildart, Teilstück und Stück in der Tüte ändern, z. B. „2x Rücken“ in „Rücken halb“. Aus der Fleischliste geöffnet, geht es nach dem Speichern wieder an dieselbe Stelle der Liste. Rippenfleisch und Wurstfleisch zählen wie Hack als Rohware für die Wurst. „Etikett Filet mal 2“ per Sprache wird ein Etikett „2x Filet“.

## Für mich – Eigenbedarf (ab 2.50.0)
Im Laden-Tab oben „Für mich“: Wurst und Honig für dich zurücklegen. Die Ware bleibt im Lager, ist aber nicht frei und taucht nicht in Bestellungen auf. „Gegessen“ bucht sie aus, „In den Verkauf“ gibt sie wieder frei. Eigenverbrauch-Entnahmen nehmen zuerst aus „Für mich“. Per Sprache mit dem Werkzeug „Wildkammer Eigenbedarf“ (einmal freigeben).

## Etiketten per Sprache stornieren (ab 2.51.0)
„Storniere das letzte Etikett“, „Storniere die letzten drei Etiketten“ (gedruckt in den letzten 12 Stunden) oder gezielt „Storniere Etikett 123“. Geht mit Assist und mit dem KI-Assistenten (Werkzeug „Wildkammer Etikett stornieren“ einmal freigeben). Tüten in einer offenen Bestellung bleiben geschützt.

## Grenzen

- **Verhörer und Fehlzuordnungen:** Claude kann sich verhören oder einen Kunden falsch zuordnen. Die Rückmeldung nach jeder Buchung ist deine Kontrolle. Ein Fehler lässt sich stornieren, solange nichts geliefert ist.
- **Internet nötig:** Claude erreicht Home Assistant über das Internet. Die App-Oberfläche funktioniert auch ohne.
- **Fleisch ohne Kilopreis:** Hier bleibt der Preis offen. „Bezahlt“ geht dann nur mit Betrag.
- **Kein Login am Port:** Port 8099 hat keine eigene Anmeldung. Gib ihn im Router niemals frei.
