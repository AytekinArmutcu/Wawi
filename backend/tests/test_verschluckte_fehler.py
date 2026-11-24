"""
Fehler werden nicht mehr verschluckt (AUDIT.md #33).

Drei Stellen meldeten Erfolg, obwohl etwas schiefgegangen war:

* **Auto-Rechnung bei „abgeholt".** Jede Ausnahme nur `logging.error`, die
  Antwort trotzdem `success: true` **ohne** `invoice_id`. Die Fracht stand auf
  abgeholt, eine Rechnung gab es nicht, und niemand erfuhr davon.
* **Listen ueberspringen kaputte Dokumente** per `print` + `continue`. Eine
  Rechnung mit einem Legacy-Wert verschwand stumm aus der Liste - waehrend der
  DATEV-Export sie roh liest und weiter exportiert.
* **`reset-database`** ignorierte Fehler von `delete_many` mit `pass` und
  meldete Erfolg.

Reiner Unit-Test.
"""
import inspect
import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

BACKEND = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# Auto-Rechnung
# ---------------------------------------------------------------------------

def test_fehlgeschlagene_autorechnung_steht_in_der_antwort():
    """Der Statuswechsel bleibt - die Ware **ist** abgeholt -, aber der
    fehlende Beleg muss sichtbar sein."""
    from routes.warehouse import update_outgoing_status

    quelle = inspect.getsource(update_outgoing_status)
    assert "invoice_error" in quelle
    assert 'result["invoice_error"]' in quelle
    assert "logger.exception" in quelle


def test_statuswechsel_wird_nicht_zurueckgedreht():
    """Bewusst: eine abgeholte Ware laesst sich nicht ent-abholen."""
    from routes.warehouse import update_outgoing_status

    quelle = inspect.getsource(update_outgoing_status)
    stelle = quelle.index("invoice_error = str(e)")
    danach = quelle[stelle:]
    assert "raise" not in danach.split("result = {")[0]


# ---------------------------------------------------------------------------
# Listen
# ---------------------------------------------------------------------------

def test_kein_print_mehr_in_den_routen():
    """`print` landet im Container-Log ohne Stufe und ohne Zeitstempel."""
    treffer = []
    for datei in (BACKEND / "routes").rglob("*.py"):
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            if re.match(r"\s*print\(", zeile):
                treffer.append(f"{datei.name}:{nr}")
    assert not treffer, "print statt logger: " + ", ".join(treffer)


@pytest.mark.parametrize("modul, funktion", [
    ("routes.invoices", "get_invoices"),
    ("routes.customers", "get_customers"),
    ("routes.suppliers", "get_suppliers"),
])
def test_kaputte_dokumente_landen_im_log(modul, funktion):
    import importlib

    quelle = inspect.getsource(getattr(importlib.import_module(modul), funktion))
    if "lesbare(" in quelle:
        # Seit 2026-11-24 baut die Lieferantenliste ihre Modelle ueber
        # `helpers.lesbare` - dort steht das Log (und `X-Unreadable-Count`).
        from routes.helpers.listen import lesbare
        quelle = inspect.getsource(lesbare)
    assert "logger.warning" in quelle
    assert "laesst sich nicht lesen" in quelle


def test_die_liste_bleibt_trotzdem_ladbar():
    """Ein Platzhalter im Ergebnis ginge hier **nicht**: der Endpunkt haengt an
    einem `response_model`, und ein unvollstaendiges Objekt liesse die ganze
    Liste mit 500 scheitern - schlimmer als der Ausfall eines Eintrags.
    """
    from routes.invoices import get_invoices

    quelle = inspect.getsource(get_invoices)
    assert "continue" in quelle
    assert "_invalid" not in quelle


# ---------------------------------------------------------------------------
# Datenbank-Reset
# ---------------------------------------------------------------------------

def test_reset_meldet_nicht_geleerte_sammlungen():
    from routes.settings import reset_database

    quelle = inspect.getsource(reset_database)
    assert "nicht_geleert" in quelle
    assert '"not_cleared": nicht_geleert' in quelle
    assert '"success": not nicht_geleert' in quelle


def test_reset_setzt_die_zaehler_nur_bei_wirklich_leeren_sammlungen():
    """Sonst bekaemen verbliebene und neue Belege dieselben Nummern (#47)."""
    from routes.settings import reset_database

    quelle = inspect.getsource(reset_database)
    stelle = quelle.index("number_counters.delete_many")
    davor = quelle[:stelle]
    assert "not any(name in nicht_geleert" in davor


def test_kein_stilles_pass_mehr_beim_reset():
    from routes.settings import reset_database

    quelle = inspect.getsource(reset_database)
    abschnitt = quelle[quelle.index("for collection_name in collections_to_clear"):]
    abschnitt = abschnitt[:abschnitt.index("number_counters")]
    # Kommentarzeilen zaehlen nicht - sie erklaeren gerade, dass das `pass` weg ist.
    code = [z for z in abschnitt.splitlines() if not z.strip().startswith("#")]
    assert not [z for z in code if z.strip() == "pass"], (
        "der Fehler wird immer noch verschluckt")
