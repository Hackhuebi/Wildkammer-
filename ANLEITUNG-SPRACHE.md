# Sprachtest mit Home Assistant Assist

Damit sagst du nur noch „Braten 800 Gramm“. Am iPhone testest du das, bevor du ein Gerät kaufst. **Bestehende Alexa-Routinen funktionieren weiter**, aber du brauchst sie dafür nicht.

## 1. Update einspielen

1. Starte **Samba share** und kopiere den Ordner `wildkammer` aus dieser ZIP-Datei nach `\\192.168.178.60\addons`. Vorhandene Dateien überschreibst du.
2. Öffne **Einstellungen → Add-ons → Add-on Store**, wähle **Nach Updates suchen** und öffne „Wildkammer“. Aktualisiere oder baue es neu, bis Version 1.2.0 läuft.
3. Ersetze `config/packages/wildetikett.yaml` durch die neue Datei.
4. Prüfe unter **Entwicklerwerkzeuge → YAML** die Konfiguration und starte Home Assistant vollständig neu. Die bekannte Modbus-Meldung darfst du ignorieren.

## 2. Assist einstellen

Öffne **Einstellungen → Sprachassistenten** und dann deinen Assistenten oder einen neuen:

- **Sprache:** Deutsch
- **Spracherkennung:** Home Assistant Cloud
- **Sprachausgabe:** Home Assistant Cloud

## 3. Erst tippen

Öffne in der Home-Assistant-App oder im Browser das Assist-Symbol und **tippe** die Sätze. So siehst du, ob die Befehle stimmen, unabhängig von der Spracherkennung:

1. `Braten`: Antwort „Erst die Wildart sagen.“, kein Etikett
2. `Reh`: Antwort „Reh.“
3. `Braten 800 Gramm`: Etikett mit `800 g`
4. `Hack`: Etikett ohne Gewicht
5. `Keule 1,5 Kilo`: Etikett mit `1,5 kg`
6. `drei mal Gulasch`: drei Etiketten
7. `Storno`: letzte Tüte fällt aus dem Bestand
8. `Rücken im Ofen`: „Das Gewicht habe ich nicht verstanden.“, kein Etikett
9. `Wie viel Hack habe ich noch`: nennt den Bestand

Prüfe danach unter `http://192.168.178.60:8099` den Bestand, und storniere oder lagere die Testtüten aus.

**Fehlerfall:** Schalte den B1 aus und tippe `Braten`. Die Antwort muss vom Drucker handeln, und es darf keine Tüte dazukommen.

## 4. Dann sprechen

Geh in den Jagdraum und sprich die Sätze über das Mikrofon in Assist. Lass auch den Vakuumierer laufen.

Zähl mit: Wie oft stimmen Teilstück und Gewicht bei zehn Versuchen? Notiere falsch verstandene Sätze, denn Assist zeigt dir den erkannten Text an.

## Was du sagen kannst

| Satz | Wirkung |
|---|---|
| Reh / Wildart Schwarzwild / Wildschwein | Setzt die Wildart |
| Gemischt / Wildart Gemischt | Wildart für fertig abgewogenes Hack zum Verkauf. „Hack“ bei Reh oder Schwarzwild ist Rohware für die Wurst |
| Braten / Etikett Braten | Etikett ohne Gewicht |
| Braten 800 Gramm / Braten achthundert Gramm | Etikett mit Gewicht |
| Keule 1,5 Kilo / Keule anderthalb Kilo / Keule 1 Kilo 200 | Etikett mit Gewicht |
| Drei mal Gulasch / Dreimal Gulasch 500 Gramm | Mehrere Etiketten, je mit diesem Gewicht |
| Nochmal | Druckt das letzte Etikett erneut |
| Storno / Storniere das letzte Etikett | Nimmt die gerade gedruckte Tüte heraus (bis 60 Minuten), zweimal gesagt trifft nichts Zweites |
| Storniere die letzten drei Etiketten | Nimmt die drei zuletzt gedruckten Tüten von heute heraus (bis 12 Stunden) |
| Storniere Etikett 123 | Nimmt genau die Tüte W-000123 heraus, wenn sie im Lager liegt |
| Wie viel Hack habe ich noch / Bestand Hack | Sagt den Bestand an |

## Wörter ändern

Satzmuster stehen in `wildetikett.yaml` unter `automation:`. Für ein neues Teilstück kopierst du dort die Blöcke eines vorhandenen Teilstücks, sowohl in `wild_sprache_etikett` als auch in `wild_sprache_bestand`. Danach lädst du die Automatisierungen neu.

## Mit dem KI-Assistenten (ab 2.40.0)
Einrichtung: in der App unter Mehr → Sprachassistent mit KI. „Wildkammer KI“ als bevorzugten Assistenten wählen, „Befehle bevorzugt lokal verarbeiten“ eingeschaltet lassen. Einfache Befehle bleiben dann lokal und kostenlos, nur Sonderfälle gehen an Claude.

Beispiele:
- „Drucke ein Etikett für gemischtes Rehwild-Gulasch mit Preis“: fragt nach, wenn Gewicht oder Kilopreis fehlen
- „Drucke ein Etikett mit Gefroren am und Datum“: Text-Etikett ohne QR-Code (ab 2.44.0)
- „Drucke drei Etiketten Charge 7 bis 9“: fortlaufende Zahlen
- „Drucke meine Anschrift“: gespeichertes Text-Etikett (ab 2.45.0)
- „Was ist fällig?“: Tüten über der Haltbarkeit und bald fällige (ab 2.46.0)
- „Drucke ein Etikett Zubereitet Wildgulasch“: fertiges Gericht (ab 2.48.0)
- „Leg zwei Salami für mich zurück“ / „Was liegt für mich?“: Eigenbedarf (ab 2.50.0)
- „Storniere die letzten zwei Etiketten“ / „Storniere Etikett W-000123“ (ab 2.51.0)

Jedes neue Werkzeug einmal freigeben: Einstellungen → Sprachassistenten → Freigeben, z. B. „Wildkammer Textetikett drucken“, „Wildkammer Haltbarkeit“, „Wildkammer Eigenbedarf“ und „Wildkammer Etikett stornieren“.
