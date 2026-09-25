"""
Jedes Feld der Dashboard-Antwort wird auch befuellt (AUDIT.md #132).

`DashboardStats` fuehrte `revenue_this_month`, `outstanding_payments`,
`recent_invoices` und `top_customers`. `routes/dashboard.py` setzte keines
davon, und kein Frontend las sie. Die Antwort meldete damit dauerhaft
0 EUR Umsatz und 0 EUR offene Posten - wer sie irgendwann anzeigt, zeigt eine
falsche Zahl.

Der Test haelt Modell und Konstruktoraufruf aneinander: jedes Feld des Modells
muss im `DashboardStats(...)` des Endpunkts stehen.
"""
import ast
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")

BACKEND = Path(__file__).resolve().parents[1]


def _gesetzte_felder(quelle: str) -> set:
    gesetzt = set()
    for knoten in ast.walk(ast.parse(quelle)):
        if (isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Name)
                and knoten.func.id == "DashboardStats"):
            gesetzt |= {k.arg for k in knoten.keywords if k.arg}
    return gesetzt


def test_sucher_sieht_die_argumente():
    assert _gesetzte_felder("DashboardStats(a=1, b=x)") == {"a", "b"}


def test_jedes_feld_wird_befuellt():
    from models import DashboardStats

    gesetzt = _gesetzte_felder((BACKEND / "routes" / "dashboard.py").read_text(encoding="utf-8"))
    assert gesetzt, "der Endpunkt baut DashboardStats nicht mehr - Sucher pruefen"
    tot = set(DashboardStats.model_fields) - gesetzt
    assert not tot, f"nie befuellte Felder in DashboardStats: {sorted(tot)}"
