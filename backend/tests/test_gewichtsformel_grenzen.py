"""
Der Formel-Evaluator hat Grenzen (AUDIT.md #29).

Die Gewichtsformel steht in den Geschaeftsregeln und ist damit **Eingabe**.
Die AST-Whitelist war schon richtig - keine Namen, keine Aufrufe, keine
Attribute -, aber sie kannte keine Grenze fuer die **Groesse** des Ergebnisses:

* ``breite**9**9**9`` beschaeftigt den Prozess praktisch endlos. Der Server hat
  **einen** uvicorn-Worker (CLAUDE.md 5.8) - eine einzige Gewichtsberechnung
  legt damit alle Nutzer still.
* ``10.0**400`` wirft ``OverflowError``. Der war nicht gefangen und kam als
  **500 aus jeder Gewichtsberechnung**, nicht nur aus der einen.

Die Formel wird bei *jeder* Angebots- und Anfrageposition ausgewertet; sie
einmal beim Speichern probezurechnen ist deshalb der billigste Ort.

Reiner Unit-Test.
"""
import os
import sys
import time
from pathlib import Path

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from utils.weight import (  # noqa: E402
    MAX_EXPONENT,
    MAX_FORMEL_LAENGE,
    _parse_formula,
    _safe_eval_math,
)

VARIANTE = {"width": 100.0, "length": 200.0, "bottom_fold": 40.0,
            "material_thickness": 80.0}


# ---------------------------------------------------------------------------
# Der Evaluator
# ---------------------------------------------------------------------------

def test_normale_formel_rechnet_weiter():
    assert _safe_eval_math("2 * 3 + 4") == 10.0
    assert _safe_eval_math("10 ** 2") == 100.0


def test_quadrat_und_kubik_bleiben_erlaubt():
    """Flaechenformeln brauchen sie."""
    assert _safe_eval_math("5 ** 2") == 25.0
    assert _safe_eval_math("5 ** 3") == 125.0


def test_grosser_exponent_wird_abgelehnt():
    with pytest.raises(ValueError, match="Exponent"):
        _safe_eval_math(f"2 ** {MAX_EXPONENT + 1}")


def test_potenzturm_haengt_nicht(caplog):
    """Der Kern: `2**9**9**9` blockierte den einzigen Worker."""
    start = time.perf_counter()
    with pytest.raises(ValueError):
        _safe_eval_math("2 ** 9 ** 9 ** 9")
    dauer = time.perf_counter() - start
    assert dauer < 0.5, f"immer noch {dauer:.2f}s"


def test_zu_lange_formel_wird_abgelehnt():
    with pytest.raises(ValueError, match="laenger"):
        _safe_eval_math("1+" * (MAX_FORMEL_LAENGE // 2 + 5) + "1")


def test_namen_und_aufrufe_bleiben_verboten():
    """Bestandsverhalten - die Whitelist war schon richtig."""
    for boese in ("__import__('os')", "open('x')", "x + 1", "().__class__"):
        with pytest.raises((ValueError, SyntaxError)):
            _safe_eval_math(boese)


# ---------------------------------------------------------------------------
# Der Aufrufer schluckt, was uebrig bleibt
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("formel", [
    "breite ** 9 ** 9 ** 9",
    "10.0 ** 400",              # OverflowError - vorher ein 500
    "breite / 0",
    "breite +",                 # SyntaxError
    "(" * 300 + "1" + ")" * 300,   # ueber der Laengengrenze
])
def test_kaputte_formel_gibt_none_statt_500(formel):
    start = time.perf_counter()
    assert _parse_formula(formel, VARIANTE) is None
    assert time.perf_counter() - start < 1.0


def test_gueltige_formel_rechnet_weiter():
    """Die uebliche Flaechenformel eines Beutels."""
    flaeche = _parse_formula("breite * laenge * 2", VARIANTE)
    assert flaeche == 40000.0


# ---------------------------------------------------------------------------
# Pruefung beim Speichern
# ---------------------------------------------------------------------------

def _pruefen(block):
    from routes.settings import _pruefe_gewichtsformeln
    _pruefe_gewichtsformeln(block)


def test_gute_formeln_gehen_durch():
    _pruefen({"formulas": [
        {"product_types": ["beutel"], "formula": "breite * laenge * 2"},
        {"product_types": ["folie"], "formula": "breite * laenge"},
    ]})


def test_kein_block_ist_kein_fehler():
    _pruefen(None)
    _pruefen({})


@pytest.mark.parametrize("formel", [
    "breite ** 9 ** 9 ** 9",
    "10.0 ** 400",
    "breite +",
])
def test_kaputte_formel_wird_beim_speichern_abgelehnt(formel):
    """Der Kern der zweiten Haelfte: sonst faellt sie erst bei jeder
    Angebotsposition auf - und dort nur als „kein Gewicht"."""
    with pytest.raises(HTTPException) as exc:
        _pruefen({"formulas": [{"product_types": ["beutel"], "formula": formel}]})
    assert exc.value.status_code == 422


def test_zu_lange_formel_wird_beim_speichern_abgelehnt():
    with pytest.raises(HTTPException) as exc:
        _pruefen({"formulas": [{"formula": "1+" * 200}]})
    assert exc.value.status_code == 422
    assert str(MAX_FORMEL_LAENGE) in exc.value.detail


def test_leere_formel_bleibt_erlaubt():
    """Ein Eintrag ohne Formel ist kein Fehler - er greift nur nicht."""
    _pruefen({"formulas": [{"product_types": ["beutel"], "formula": ""}]})
    _pruefen({"formulas": [{"product_types": ["beutel"]}]})
