"""Jede Version braucht einen Eintrag im Änderungsprotokoll (Home Assistant zeigt es beim Update)."""
import re
from pathlib import Path

APP = Path(__file__).parent.parent / "wildkammer"


def test_aktuelle_version_steht_oben_im_changelog():
    version = re.search(r'^version:\s*"?([\d.]+)"?', (APP / "config.yaml").read_text(), re.M).group(1)
    erste = re.search(r"^## (\S+)", (APP / "CHANGELOG.md").read_text(encoding="utf-8"), re.M).group(1)
    assert erste == version, f"CHANGELOG.md: Eintrag für {version} fehlt oben"


def test_anleitung_ist_aktuell():
    """Bei jeder neuen Unterversion (x.y) muss die Anleitung mitgezogen werden."""
    version = re.search(r'^version:\s*"?([\d.]+)"?', (APP / "config.yaml").read_text(), re.M).group(1)
    xy = ".".join(version.split(".")[:2])
    docs = (APP / "DOCS.md").read_text(encoding="utf-8")
    assert f"Stand: {xy}" in docs, f"DOCS.md: „Stand: {xy}“ fehlt – Anleitung anpassen"
    verkauf = (APP.parent / "ANLEITUNG-VERKAUF.md").read_text(encoding="utf-8")
    assert f"(ab {xy}" in verkauf, f"ANLEITUNG-VERKAUF.md: Abschnitt „(ab {xy}…)“ fehlt"
