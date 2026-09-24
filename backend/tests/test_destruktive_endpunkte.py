"""
Destruktive Endpunkte haengen an einem Recht (AUDIT.md #10).

Der Befund listete 14 Endpunkte, die nur „angemeldet" verlangten - Loeschen
von Angebot, AB, Lagerbestand, Lieferschein, Eingangsrechnung samt Datei,
Stornieren, Gutschreiben und der DATEV-Export.

**Der groesste Teil davon ist mit #3 erledigt**: der Wachdienst haengt am
Router und leitet die Methode auf ein Recht ab (DELETE -> `can_delete_*`,
POST auf eine Ressource -> `can_edit_*`). Wer einen Endpunkt ergaenzt, muss
an nichts denken. Genau deshalb ist der Rest hier ein Test und keine Liste
von Wiederholungen im Code: geprueft wird, dass die Ableitung fuer jeden
Endpunkt des Befunds das erwartete Recht ergibt.

**Uebrig blieb eine Luecke, die keine Ableitung findet:** ein **GET, das
schreibt**. `GET /datev/buchungsstapel` setzt `datev_exported_at` und
entscheidet damit, welche Belege je wieder in einem Stapel landen - unter
`can_view_accounting` haette das jeder Lesende gekonnt.

Reiner Unit-Test, keine Datenbank.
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

from routes.helpers.permissions import action_for, permission_flag  # noqa: E402

#: Mongo-Aufrufe, die etwas veraendern.
SCHREIBEND = re.compile(
    r"\.(update_one|update_many|insert_one|insert_many|delete_one|delete_many"
    r"|find_one_and_update|find_one_and_delete|bulk_write)\("
)

#: GET-Routen, die bewusst schreiben duerfen, mit Begruendung. Alles andere
#: muss hier auftauchen oder ein eigenes Recht tragen.
SCHREIBENDE_GETS_OK = {
    "/api/invoices/{invoice_id}/pdf": "setzt nur `pdf_generated`/`zugferd_generated`",
    "/api/delivery-notes/{note_id}/pdf": "dito",
    "/api/company-settings": "legt beim ersten Lesen die Vorgaben an (idempotent)",
    "/api/product-settings": "dito",
    "/api/sales-inquiries/{inquiry_id}": "zieht Altbestand nach (idempotent)",
    "/api/sales-quotes/{quote_id}": "dito",
}

#: Der Endpunkt, der ein eigenes Recht bekommen hat.
DATEV_STAPEL = "/api/datev/buchungsstapel"


def _app():
    from server import app
    return app


def _routen():
    """Flach aufgeloest - siehe `_routen.py` (AUDIT.md #96)."""
    from _routen import api_routen
    return api_routen(_app())


# ---------------------------------------------------------------------------
# Die Ableitung deckt die Tabelle des Befunds ab
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("methode, pfad, erwartet", [
    ("DELETE", "/api/sales-quotes/{quote_id}", "can_delete_sales"),
    ("DELETE", "/api/order-confirmations/{confirmation_id}", "can_delete_sales"),
    ("DELETE", "/api/packing-items/{item_id}", "can_delete_logistics"),
    ("DELETE", "/api/registered-freight/{freight_id}", "can_delete_logistics"),
    ("DELETE", "/api/delivery-notes/{note_id}", "can_delete_logistics"),
    ("DELETE", "/api/incoming-invoices/{invoice_id}", "can_delete_accounting"),
    ("POST", "/api/invoices/{invoice_id}/storno", "can_edit_accounting"),
    ("POST", "/api/credit-notes", "can_create_accounting"),
    ("PUT", "/api/credit-notes/{credit_note_id}/settle", "can_edit_accounting"),
    ("DELETE", "/api/customer-files/{file_id}", "can_delete_master_data"),
    ("DELETE", "/api/customers/{customer_id}/history/{entry_id}", "can_delete_master_data"),
    ("DELETE", "/api/note-templates/{template_id}", "can_edit_settings"),
    ("DELETE", "/api/email-attachments/{attachment_id}", "can_edit_settings"),
])
def test_ableitung_liefert_das_erwartete_recht(methode, pfad, erwartet):
    """`can_delete_settings` gibt es nicht - schmale Module fallen auf `edit`."""
    modul = {
        "sales-quotes": "sales", "order-confirmations": "sales",
        "packing-items": "logistics", "registered-freight": "logistics",
        "delivery-notes": "logistics",
        "incoming-invoices": "accounting", "invoices": "accounting",
        "credit-notes": "accounting",
        "customer-files": "master_data", "customers": "master_data",
        "note-templates": "settings", "email-attachments": "settings",
    }[pfad.split("/")[2]]
    assert permission_flag(modul, action_for(methode, pfad)) == erwartet


def test_loeschen_verlangt_nie_nur_lesen():
    """Der Kern des Befunds: DELETE darf nie auf `view` fallen."""
    for modul in ("sales", "purchase", "logistics", "accounting", "master_data"):
        assert permission_flag(modul, action_for("DELETE", "/api/x/{id}")) == f"can_delete_{modul}"
    # Schmale Module kennen kein `delete` - dort ist `edit` die Grenze.
    for modul in ("stock", "settings"):
        assert permission_flag(modul, action_for("DELETE", "/api/x/{id}")) == f"can_edit_{modul}"


# ---------------------------------------------------------------------------
# Schreibende GETs
# ---------------------------------------------------------------------------

def _schreibende_gets():
    treffer = []
    for route in _routen():
        methoden = getattr(route, "methods", set()) or set()
        if not ({"GET", "HEAD"} & methoden):
            continue
        fn = getattr(route, "endpoint", None)
        if fn is None:
            continue
        try:
            quelle = inspect.getsource(fn)
        except (OSError, TypeError):    # pragma: no cover
            continue
        if SCHREIBEND.search(quelle):
            treffer.append(route.path)
    return treffer


def test_kein_unbedachter_schreibender_get():
    """Ein GET, das schreibt, umgeht die Ableitung aus Methode -> Recht.

    Neue Faelle sollen hier auffallen und bewusst eingeordnet werden, statt
    still unter `can_view_*` zu laufen.
    """
    unbekannt = [p for p in _schreibende_gets()
                 if p not in SCHREIBENDE_GETS_OK and p != DATEV_STAPEL]
    assert not unbekannt, (
        "GET-Routen schreiben, ohne eingeordnet zu sein: " + ", ".join(unbekannt))


def test_datev_stapel_ist_wirklich_schreibend():
    """Absicherung gegen einen zu laschen Sucher."""
    assert DATEV_STAPEL in _schreibende_gets()


def test_datev_stapel_verlangt_schreibrecht():
    """Der Kern: er markiert Belege als exportiert."""
    for route in _routen():
        if getattr(route, "path", "") == DATEV_STAPEL:
            flaggen = _abhaengige_flags(route)
            assert "can_edit_accounting" in flaggen, (
                f"kein Schreibrecht am DATEV-Download, nur: {flaggen}")
            return
    pytest.fail(f"{DATEV_STAPEL} nicht gefunden")


def _abhaengige_flags(route) -> set:
    """Die Flag-Namen aus allen `require_permission(...)` dieser Route."""
    quellen = []
    for dep in route.dependant.dependencies:
        aufruf = getattr(dep, "call", None)
        if aufruf is None:
            continue
        zelle = getattr(aufruf, "__closure__", None) or ()
        quellen += [c.cell_contents for c in zelle if isinstance(c.cell_contents, str)]
    # Auch Parameter-Dependencies (current_user = Depends(require_permission(...)))
    for param in route.dependant.dependencies:
        for unter in param.dependencies:
            zelle = getattr(getattr(unter, "call", None), "__closure__", None) or ()
            quellen += [c.cell_contents for c in zelle if isinstance(c.cell_contents, str)]
    return {q for q in quellen if q.startswith("can_")}


def test_debitorenliste_bleibt_lesend():
    """Sie schreibt nichts und soll auch nur Lesen verlangen."""
    lesend = [p for p in _schreibende_gets() if "debitoren" in p]
    assert not lesend, f"Debitorenliste schreibt: {lesend}"
