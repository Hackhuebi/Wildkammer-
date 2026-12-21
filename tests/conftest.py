import os

# Die meisten Tests prüfen die Fachlogik; der Zugangsschutz hat eigene Tests (test_zugang.py).
os.environ.setdefault("WILDKAMMER_ZUGANG", "aus")

# Sicherungen nie nach /share schreiben, sondern in einen Ordner nur für diesen Testlauf.
import tempfile  # noqa: E402
os.environ.setdefault("WILDKAMMER_SICHERUNGEN", tempfile.mkdtemp(prefix="wk-sicherungen-"))
