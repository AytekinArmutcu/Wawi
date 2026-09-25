"""
Auto-Rechnung zu einer Fracht ohne Kunde (AUDIT.md #139).

Seit `ohne_preis` dazukam, entpackt der Warenausgang **drei** Werte aus
`_auto_create_outgoing_invoice`. Der Fruehausstieg fuer eine Fracht ohne
Kunden lieferte weiter zwei; "Abgeholt" meldete daraufhin
`not enough values to unpack (expected 3, got 2)` als Rechnungsfehler.

Unit-Test und Sucher ueber alle Ausgaenge der Funktion; dazu ein Durchlauf
durch die API, soweit sich eine Fracht ohne Kunden anlegen laesst.
"""
import ast
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.warehouse import _auto_create_outgoing_invoice  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]


def test_ohne_kunde_kommen_drei_werte():
    """Der Kern des Befunds. Die Funktion kehrt vor dem ersten Datenbankzugriff
    zurueck - `db` wird gar nicht gebraucht."""
    ergebnis = asyncio.new_event_loop().run_until_complete(
        _auto_create_outgoing_invoice(None, {"id": "f1", "customer_id": None}, None))
    invoice_id, invoice_number, ohne_preis = ergebnis
    assert invoice_id is None and invoice_number is None and ohne_preis == []


def _eigene_returns(knoten):
    """Die `return`s der Funktion selbst - nicht die ihrer inneren Helfer."""
    for kind in ast.iter_child_nodes(knoten):
        if isinstance(kind, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        if isinstance(kind, ast.Return):
            yield kind
        yield from _eigene_returns(kind)


def test_jeder_ausgang_liefert_drei_werte():
    """Der Sucher: der naechste Fruehausstieg mit zwei Werten faellt hier auf,
    nicht erst im Warenausgang."""
    baum = ast.parse((BACKEND / "routes" / "warehouse.py").read_text(encoding="utf-8"))
    funktion = next(n for n in ast.walk(baum)
                    if isinstance(n, ast.AsyncFunctionDef)
                    and n.name == "_auto_create_outgoing_invoice")
    ausgaenge = list(_eigene_returns(funktion))
    assert len(ausgaenge) >= 3, "Sucher findet die Ausgaenge nicht mehr"
    falsch = [n.lineno for n in ausgaenge
              if not (isinstance(n.value, ast.Tuple) and len(n.value.elts) == 3)]
    assert not falsch, f"Ausgaenge ohne drei Werte in Zeile {falsch}"
