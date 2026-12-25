"""Jede Version braucht einen Eintrag im Änderungsprotokoll (Home Assistant zeigt es beim Update)."""
import re
from pathlib import Path

APP = Path(__file__).parent.parent / "wildkammer"


def test_aktuelle_version_steht_oben_im_changelog():
    version = re.search(r'^version:\s*"?([\d.]+)"?', (APP / "config.yaml").read_text(), re.M).group(1)
    erste = re.search(r"^## (\S+)", (APP / "CHANGELOG.md").read_text(encoding="utf-8"), re.M).group(1)
    assert erste == version, f"CHANGELOG.md: Eintrag für {version} fehlt oben"
