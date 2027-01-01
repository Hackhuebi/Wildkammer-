# Wildkammer – Anleitung

Stand: 2.51 · Diese Anleitung erscheint in Home Assistant unter Wildkammer → Dokumentation.
Was sich in jeder Version geändert hat, steht im Änderungsprotokoll.

Die Wildkammer verwaltet Fleisch (Tüten mit Etikett und QR-Code), Wurst, Honig und weitere gezählte Ware,
Kunden, Bestellungen und Vorbestellungen. Unten gibt es fünf Bereiche: **Heute, Fleisch, Laden, Bestellungen, Mehr**.
Bei „Bestellungen“ zeigt ein Zähler die offenen Bestellungen.

Beim Tippen auf einen Knopf, der etwas druckt oder speichert, steht sofort „Druckt …“ bzw. „Einen Moment …“ darauf,
und der Knopf ist gesperrt. Ist es erledigt, erscheint unten eine grüne Bestätigung. Mehrfaches Tippen löst nichts
doppelt aus.

---

## Heute

- **Schnellknöpfe** oben: Etikett drucken, Tüte scannen, Neue Bestellung.
- **Hinweise**: fällige Tüten, offene Zahlungen, knappe Ware, Vorbestellungen, für die Ware da ist.
- **Packliste** und Lieferungen des Tages.
- Startseite anpassen (unten auf der Seite): Bausteine ein- und ausblenden und verschieben.

## Fleisch

### Kategorien
Oben steht je Kategorie eine Kachel mit Anzahl und kg, z. B. **Schwarzwild, Reh, Zubereitet**.
- Antippen zeigt alles aus dieser Kategorie nach Teilstück, z. B. „Keule · Bache 1 · Frischling 1 · 2,1 kg“.
  Ein Teilstück antippen zeigt die einzelnen Tüten.
- **Schwarzwild** umfasst auch Frischling, Bache, Keiler, Überläufer, Wildschwein. **Reh** umfasst Bock, Ricke, Kitz.
- Wildarten ohne Kategorie, z. B. Wildlachs oder Gamswild, bekommen automatisch eine eigene Kachel.
- **Kategorien bearbeiten** (unter den Kacheln oder Mehr → Fleisch-Kategorien): umbenennen, „Gehört dazu“ festlegen
  (durch Komma getrennt), Reihenfolge mit ↑ ↓, neue Kategorie anlegen, entfernen, auf Standard zurücksetzen.

### Etikett von Hand
Fleisch → **Etikett von Hand** oder Heute → Etikett drucken.
- Wildart und Teilstück antippen (häufige zuerst) oder frei eintippen. Für fertige Gerichte gibt es die Wildart
  **Zubereitet**. Als Teilstück trägst du dann das Gericht ein, z. B. „Wildgulasch“.
- Datum, Gramm (freiwillig), Stück in der Tüte, Anzahl Etiketten.
- **Preis aufs Etikett**: Kilopreis × Gewicht. Der Preis wird vor dem Druck angezeigt.
- Jedes Etikett bekommt eine eigene Nummer mit QR-Code und kommt nach dem Druck ins Lager.

### Tüte
QR-Code mit der iPhone-Kamera scannen oder in der Liste antippen.
- **Auslagern**, Gewicht ändern, nachdrucken, löschen.
- **Bezeichnung**: Wildart, Teilstück und „Stück in der Tüte“ nachträglich ändern, z. B. „2x Rücken“ in „Rücken halb“.
  Danach bei Bedarf „Etikett nochmal drucken“.
- Wer aus der Liste kommt, landet nach dem Speichern, Löschen oder „Zurück zur Liste“ wieder an derselben Stelle
  der Liste, mit denselben Filtern.
- **Verbrauchen bis**: antippen und 3, 6, 9 oder 12 Monate ab Einpackdatum oder einen festen Tag wählen.
- **Auslager-Modus**: Nach dem ersten „Auslagern“ auf „Auslager-Modus an“ tippen. Danach wird jede Tüte, die du mit der
  iPhone-Kamera scannst, beim Öffnen sofort ausgelagert, mit „Rückgängig“. Der Modus gilt nur auf diesem Handy und
  geht 15 Minuten nach dem letzten Scan von selbst aus.

### Haltbarkeit
Im Fleisch-Tab zeigt ein Balken, wie viele Tüten fällig sind (rot), in 14 Tagen fällig werden (gelb) oder in
Ordnung sind (grün). Antippen öffnet die Übersicht aller Tüten nach Fälligkeit. Gleiche Tüten stehen dort
zusammen, z. B. „Wildlachs – Lachs · 7 Tüten“.
- **Einstellungen** (unten auf der Seite Haltbarkeit): allgemeine Monate, abweichend je **Wildart**
  (z. B. Wildlachs 4) und je **Teilstück** (z. B. Hack 6).
- Was gilt, wird in dieser Reihenfolge geprüft: eigenes Datum der Tüte → Teilstück → Wildart → allgemein.
- **Nachricht aufs Handy**, wenn Tüten fällig werden: einmal am Tag zur Uhrzeit der Zahlungserinnerung, je Tüte nur
  einmal. Dafür muss unter Mehr → Zahlungen & Erinnerung das Handy gewählt sein.

### Rohware und Wiegen
Hack, Rippenfleisch und Wurstfleisch von Reh, Schwarzwild usw. sind Rohware für die Wurst und nicht verkäuflich. Fleisch → Rohware → antippen →
fehlende Gewichte eintragen.

## Laden
Wurst, Honig und weitere gezählte Ware wie Leberwurst im Glas. Diese Ware bekommt keine Einzeletiketten.
- Bestand mit − und + ändern und speichern.
- Ein Produkt antippen zeigt Preis, Etiketten und Bewegungen.
- Unten legst du neue Produkte an. Sie erscheinen automatisch in ihrer Gruppe.

### Für mich (Eigenbedarf)
Oben im Laden-Tab umschalten zwischen „Zum Verkauf“ und „Für mich“. Was du für dich zurücklegst, bleibt im Lager,
ist aber nicht mehr frei und lässt sich nicht bestellen.
- **Zurücklegen**: Ware und Anzahl wählen. Es geht nur, was frei ist, Bestelltes bleibt geschützt.
- **Gegessen**: bucht die Ware aus dem Lager und aus „Für mich“ aus.
- **In den Verkauf**: gibt sie wieder frei, sie bleibt im Lager.
- Eine Entnahme mit Grund „Eigenverbrauch“ (im Laden mit − oder beim Scannen einer Packung) nimmt zuerst aus „Für mich“.
  Andere Gründe wie Geschenk nehmen zuerst aus der freien Ware.
- Per Sprache: „Leg zwei Salami für mich zurück“, „Was liegt für mich?“, „Ich habe eine Salami gegessen“.

## Bestellungen
- Neue Bestellung: Kunde suchen (oder anlegen), Wurst, Honig und Fleischtüten wählen.
- **Ausgeliefert** bucht die Ware aus dem Lager. **Bezahlt** bucht die Zahlung.
- PayPal-Link mit änderbarem Betrag, Nachricht per WhatsApp oder SMS.
- **Vorbestellt**: Vorbestellungen mit Mengen, freiem Bestand und Summe. Umwandeln in eine Bestellung nur von Hand.

## Mehr

- **Text-Etikett**: beliebiger Text oder eine Zahl, ohne QR-Code und ohne Einbuchung.
  - Optional mit Datum (heute oder ein beliebiger Tag), 50 × 30 oder 50 × 50 mm.
  - Schrift normal 18 pt, kleiner nur, wenn es nicht passt, oder „So groß wie möglich“.
  - Ausrichtung **mittig** oder **linksbündig**, z. B. für eine Anschrift.
  - Anzahl mit „Zahl am Ende hochzählen“ (Charge 007, 008 …).
  - Die Vorschau zeigt das Etikett genau so, wie es gedruckt wird.
  - **Zuletzt**: die letzten Texte. Mit **☆ Speichern** werden sie zu **Gespeichert**, oben auf der Seite, mit einem Tipp
    druckbar. Im Formular geht auch „Als Vorlage speichern“ mit eigenem Namen.
- **Bilder & Aufkleber**: eigene Bilder und Logos drucken, hochladen, löschen.
- **Haltbarkeit im Frost**, **Fleisch-Kategorien**: siehe oben.
- **Zahlungen & Erinnerung**: Handy für Push-Nachrichten, Uhrzeit, Erinnerung an offene Zahlungen.
- **Teilstücke**: eigene Teilstücke, Aussprachen für die Sprache, Stückzahl aufs Etikett.
- **Auswertung**: Umsatz, Jahresauswertung (Kalender- oder Jagdjahr, Vergleich zum Vorjahr).
- **Sicherung**: Stand der Sicherungen (7 Tage, 4 Wochen, 12 Monate). Push-Nachricht, wenn die letzte älter als 48 Stunden ist.
- **Sprachassistent mit KI**: Einrichtung und Anweisungstext zum Kopieren.
- **Zugang & PIN**: PIN für Handys außerhalb von Home Assistant.

## Sprache

Mit Home Assistant Assist, z. B. „Drucke ein Etikett Reh Keule 800 Gramm“ oder „Drucke 4 Etiketten Rücken“.
Mit dem KI-Assistenten (Claude) gehen auch freie Sätze mit Rückfragen, z. B.:
- „Drucke ein Etikett für gemischtes Rehwild-Gulasch mit Preis“
- „Drucke ein Etikett mit Gefroren am und Datum“ (Text-Etikett)
- „Drucke meine Anschrift“ (gespeichertes Text-Etikett)
- „Was ist fällig?“ (Haltbarkeit)
- „Storniere das letzte Etikett“, „Storniere die letzten drei Etiketten“, „Storniere Etikett 123“. Ein einfaches
  „Storno“ trifft nur das gerade gedruckte Etikett. Tüten in einer offenen Bestellung werden nie storniert.
- „Drucke ein Etikett Filet mal 2“ → ein Etikett „2x Filet“ (zwei Stück in einer Tüte). Zwei Etiketten gibt es mit
  „Drucke zwei Etiketten Filet“.

Neue Werkzeuge musst du in Home Assistant einmal unter Einstellungen → Sprachassistenten → Freigeben freigeben,
z. B. „Wildkammer Textetikett drucken“, „Wildkammer Haltbarkeit“, „Wildkammer Eigenbedarf“ und „Wildkammer Etikett stornieren“. Ohne Freigabe sagt der Assistent, dass er es
nicht kann. Mehr dazu in ANLEITUNG-SPRACHE.md im Repository.

## Drucker (Niimbot B1)

- Jedes Fleischetikett ist ein eigener Druckauftrag, weil es eine eigene Nummer hat. Die Pause zwischen den Etiketten
  ist vor allem der Bluetooth-Verbindungsaufbau.
- Gleiche Text-Etiketten gehen als ein Auftrag mit Kopien raus und sind dadurch schneller.
- Schneller wird es mit „Keep BLE Connection“ in der Niimbot-Integration. Das hält aber nur, wenn der
  Bluetooth-Proxy (ESP32) stabil im WLAN hängt. Bei schwachem WLAN verliert er die Verbindung trotzdem.
  Nachteile: Der Drucker-Akku leert sich schneller, und die Niimbot-Handy-App kann sich nicht verbinden.

## Sicherheit

- Port 8099 nie im Router freigeben.
- Updates nur von Hand einspielen.
