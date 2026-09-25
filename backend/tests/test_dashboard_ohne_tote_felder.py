"""
Jedes Feld der Dashboard-Antwort wird auch befuellt (AUDIT.md #132).

`DashboardStats` fuehrte `revenue_this_month`, `outstanding_payments`,
`recent_invoices` und `top_customers`. `routes/dashboard.py` setzte keines
davon, und kein Frontend las sie. Die Antwort meldete damit dauerhaft
0 EUR Umsatz und 0 EUR offene Posten - wer sie irgendwann anzeigt, zeigt eine
falsche Zahl.

Seit #131 rechnet der Endpunkt jede Kennzahl nur mit ihrem Leserecht aus
(`KENNZAHLEN` -> Recht, `BERECHNUNG` -> Funktion). Der Test haelt Modell und
beide Tabellen aneinander: jedes Feld des Modells braucht ein Recht und eine
Berechnung, und umgekehrt.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")


def test_jedes_feld_wird_befuellt():
    from models import DashboardStats
    from routes import dashboard

    felder = set(DashboardStats.model_fields)
    assert felder, "DashboardStats ohne Felder - Test pruefen"
    assert felder - set(dashboard.BERECHNUNG) == set(), "Feld ohne Berechnung"
    assert set(dashboard.BERECHNUNG) - felder == set(), "Berechnung ohne Feld"
    assert set(dashboard.KENNZAHLEN) == felder, "Feld ohne Leserecht oder umgekehrt"
