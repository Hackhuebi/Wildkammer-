import os

# Die meisten Tests prüfen die Fachlogik; der Zugangsschutz hat eigene Tests (test_zugang.py).
os.environ.setdefault("WILDKAMMER_ZUGANG", "aus")
