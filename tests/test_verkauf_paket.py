"""wildkammer_verkauf.yaml kommt aus werkzeuge/verkauf_paket.py und passt zur API."""
import importlib.util
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_verkauf import c, uhr  # noqa: F401,E402

WURZEL = os.path.join(os.path.dirname(__file__), "..")
spec = importlib.util.spec_from_file_location("verkauf_paket", os.path.join(WURZEL, "werkzeuge", "verkauf_paket.py"))
verkauf_paket = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verkauf_paket)


def test_paket_ist_aktuell():
    assert verkauf_paket.main(["--pruefen"]) == 0, "python werkzeuge/verkauf_paket.py ausführen"


@pytest.mark.parametrize("w", verkauf_paket.WERKZEUGE, ids=lambda w: w.name)
def test_jede_aktion_gibt_es_in_der_api(c, w):
    r = c.post(f"/api/verkauf/{w.aktion}", json={}).get_json()
    assert r.get("fehler") != "aktion_unbekannt", w.aktion


def test_jedes_feld_hat_beschreibung():
    for w in verkauf_paket.WERKZEUGE:
        assert w.beschreibung.strip()
        for f in w.felder:
            assert f.beschreibung.strip(), (w.name, f.name)
