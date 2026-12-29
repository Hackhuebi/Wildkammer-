# Entwicklung

## Datenbank ändern
Jede Änderung am Aufbau (neue Tabelle, neue Spalte, Daten umziehen) ist eine **Migration** in
`wildkammer/app/migration.py`: neue Funktion `_mNNN(v, uhr)` schreiben und hinten an `MIGRATIONEN` hängen.
Nie eine bestehende Migration ändern oder umnummerieren. Beim Start laufen nur fehlende Migrationen, jede
in einer Transaktion; vorher wird die Datenbank nach `/data/sicherungen/` kopiert (die letzten 5 bleiben).
Ist die Datenbank neuer als die App (Rückkehr zu einer alten Version), startet die App nicht und sagt das.

## Werkzeuge für Claude/Assist (Home Assistant)
`wildkammer/pakete/wildkammer_verkauf.yaml` wird erzeugt, nie von Hand ändern:

    python werkzeuge/verkauf_paket.py

Ein Test prüft, dass die Datei aktuell ist und jede Aktion in der API existiert.

## Verkaufsseiten
- `wildkammer/app/verkauf_web.py`: gemeinsamer Teil (Rahmen, Fehlertexte, `seite()`).
- `wildkammer/app/verkauf_seiten/<bereich>.py`: Routen je Bereich.
- `wildkammer/app/templates/verkauf/*.html`: HTML dazu (`vorlage_datei()`; Teile mit `{% include %}`).

## Neue Version
1. `version` in `wildkammer/config.yaml` erhöhen.
2. Oben in `wildkammer/CHANGELOG.md` einen Eintrag „## <Version> – <Datum>“ mit den Änderungen in Alltagssprache (Home Assistant zeigt ihn beim Update; ein Test prüft das).
3. Tests laufen lassen, auf `main` pushen.

## Tests
    python -m pytest -q

## Sicherungen
`wildkammer/app/sicherung.py`: nachts (Schleife in `erinnerung.py`) und vor jedem Home-Assistant-Backup
(`backup_pre` in `config.yaml`) eine geprüfte Kopie nach `/share/wildkammer/sicherungen`
(7 Tage, 4 Wochen, 12 Monate). Status unter Mehr → Sicherung, Push-Nachricht, wenn älter als 48 Stunden.

## Text-Etikett
- `textetikett.py` rechnet Schriftgröße, Umbruch und Position selbst aus und schickt Home Assistant nur fertige
  Textzeilen (Skript `wildkammer_text_rendern` in `pakete/wildetikett.yaml`, Anker `ms`).
- Gerechnet wird mit den Maßen von Poppins Bold (`ppb.ttf`, Standardschrift der Niimbot-Integration) aus
  `schrift_poppins.py`. Neu erzeugen: `python werkzeuge/schrift_tabelle.py <pfad/zu/ppb.ttf>` (braucht Pillow).
- Die Vorschau im Browser zeichnet mit `static/poppins-bold.ttf` (SIL OFL, siehe `static/poppins-OFL.txt`).

## Anleitung pflegen
- Jede neue Funktion gehört in `wildkammer/DOCS.md` (Bedienung, aktueller Stand) und als Abschnitt „(ab x.y)“ in `ANLEITUNG-VERKAUF.md`.
- `DOCS.md` trägt oben „Stand: x.y“. Ein Test prüft, dass das zur Version in `config.yaml` passt.
