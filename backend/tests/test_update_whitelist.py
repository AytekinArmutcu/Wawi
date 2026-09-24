"""
Feldfilter der PUT-Endpunkte (AUDIT.md #4).

`PUT /invoices/{id}`, `PUT /sales-quotes/{id}` und
`PUT /order-confirmations/{id}` nahmen den Rumpf als rohes dict entgegen und
schrieben ihn unveraendert per `$set`. Damit war jedes Feld beschreibbar -
auch `id`, `invoice_number`, `status: "paid"`, `datev_exported_at` und
`approved`.

Reiner Unit-Test, keine Datenbank.
"""
import os
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from models import (  # noqa: E402
    ArticleVariant,
    Invoice,
    OrderConfirmation,
    SalesQuote,
)
from routes.helpers.updates import (  # noqa: E402
    CONFIRMATION_GESPERRT,
    INVOICE_GESPERRT,
    QUOTE_GESCHUETZTE_STATUS,
    QUOTE_GESPERRT,
    assert_status_transition,
    filter_update,
)


# ---------------------------------------------------------------------------
# Rechnung
# ---------------------------------------------------------------------------

def test_rechnung_systemfelder_fallen_raus():
    """Der Kern des Befunds."""
    boese = {
        "id": "fremde-id",
        "invoice_number": "AR-2026-99999",
        "status": "paid",
        "datev_exported_at": "2026-01-01",
        "paid_amount": 99999,
        "is_storno": True,
        "payments": [{"amount": 99999}],
        # legitim:
        "notes": "Bitte bis Freitag zahlen",
        "invoice_date": "2026-03-01",
    }
    sauber = filter_update(boese, Invoice, INVOICE_GESPERRT)
    assert sauber == {"notes": "Bitte bis Freitag zahlen", "invoice_date": "2026-03-01"}


def test_rechnung_vorkasse_nur_ueber_den_eigenen_weg():
    """AUDIT.md #60: `create-final-invoice` liest `vorkasse_amount` als bereits
    gezahlten Betrag. Ueber PUT gesetzt, entstand eine Schlussrechnung mit
    einer Zahlung, die nie eingegangen war. Beide Felder setzt allein
    `mark-vorkasse`."""
    boese = {"is_vorkasse": True, "vorkasse_amount": 5000, "notes": "ok"}
    assert filter_update(boese, Invoice, INVOICE_GESPERRT) == {"notes": "ok"}
    # Voraussetzung des Befunds: beide stehen im Modell und kaemen ohne
    # Sperrliste durch.
    assert {"is_vorkasse", "vorkasse_amount"} <= set(Invoice.model_fields)


@pytest.mark.parametrize("feld", [
    "id", "invoice_number", "status", "paid_amount", "payments",
    "is_storno", "storno_invoice_id", "created_by", "created_at",
    "is_vorkasse", "vorkasse_amount",
])
def test_rechnung_einzelne_sperrfelder(feld):
    assert filter_update({feld: "x"}, Invoice, INVOICE_GESPERRT) == {}


def test_datev_feld_gibt_es_im_modell_gar_nicht():
    """`datev_exported_at` steht nur in der Datenbank, nicht im Modell -
    die Positivliste schliesst es damit ohne eigene Regel aus."""
    assert "datev_exported_at" not in Invoice.model_fields
    assert filter_update({"datev_exported_at": "2026-01-01"}, Invoice, INVOICE_GESPERRT) == {}


@pytest.mark.parametrize("feld", [
    "invoice_date", "due_date", "payment_terms", "items", "notes",
    "delivery_note_number", "customer_vat_id", "skonto_days",
])
def test_rechnung_bearbeitbare_felder_bleiben(feld):
    assert filter_update({feld: "x"}, Invoice, INVOICE_GESPERRT) == {feld: "x"}


# ---------------------------------------------------------------------------
# Angebot
# ---------------------------------------------------------------------------

def test_angebot_freigabe_ist_nicht_setzbar():
    boese = {"approved": True, "approved_by": "wer-auch-immer",
             "quote_number": "ANG-2026-99999", "merged_into": "x",
             "notes": "legitim"}
    assert filter_update(boese, SalesQuote, QUOTE_GESPERRT) == {"notes": "legitim"}


@pytest.mark.parametrize("feld", [
    "items", "subtotal", "tax_amount", "total_amount", "notes",
    "internal_notes", "valid_until", "folder_id", "status",
    "transport_costs", "delivery_address", "payment_terms",
])
def test_angebot_bearbeitbare_felder_bleiben(feld):
    """Die Oberflaeche schickt genau diese - ein zu enger Filter braeche sie."""
    assert filter_update({feld: "x"}, SalesQuote, QUOTE_GESPERRT) == {feld: "x"}


def test_ganzes_objekt_wird_gefiltert_statt_abgelehnt():
    """`AddPositionModal` und die Detailseiten schicken `{...quote, ...}`.

    Ein 422 auf unbekannte Felder braeche das Bearbeiten sofort - deshalb wird
    gefiltert. Sicherheitlich macht es keinen Unterschied.
    """
    ganzes_angebot = {f: "x" for f in SalesQuote.model_fields}
    ganzes_angebot["unbekanntes_feld"] = "y"
    sauber = filter_update(ganzes_angebot, SalesQuote, QUOTE_GESPERRT)
    assert "unbekanntes_feld" not in sauber
    assert "approved" not in sauber
    assert "items" in sauber and "notes" in sauber


# ---------------------------------------------------------------------------
# Statuswechsel
# ---------------------------------------------------------------------------

def test_status_in_geschuetzten_zustand_wird_abgelehnt():
    """Direkt auf `approved` zu setzen umginge die Freigabe - und
    `convert-to-purchase-order` laesst genau diesen Status durch."""
    with pytest.raises(HTTPException) as exc:
        assert_status_transition({"status": "approved"}, {"status": "draft"},
                                 QUOTE_GESCHUETZTE_STATUS, "Angebot")
    assert exc.value.status_code == 409


@pytest.mark.parametrize("ziel", ["approved", "ordered", "merged"])
def test_alle_geschuetzten_zustaende(ziel):
    with pytest.raises(HTTPException):
        assert_status_transition({"status": ziel}, {"status": "draft"},
                                 QUOTE_GESCHUETZTE_STATUS)


@pytest.mark.parametrize("ziel", ["draft", "sent", "rejected", "cancelled"])
def test_normale_zustaende_bleiben_erlaubt(ziel):
    assert_status_transition({"status": ziel}, {"status": "draft"},
                             QUOTE_GESCHUETZTE_STATUS)


def test_unveraenderter_status_ist_kein_wechsel():
    """Die Detailseite schickt das ganze Angebot zurueck, also auch den
    aktuellen Status. Ein freigegebenes Angebot muss weiter bearbeitbar sein."""
    assert_status_transition({"status": "approved"}, {"status": "approved"},
                             QUOTE_GESCHUETZTE_STATUS)


def test_ohne_status_im_rumpf_passiert_nichts():
    assert_status_transition({"notes": "x"}, {"status": "approved"},
                             QUOTE_GESCHUETZTE_STATUS)


# ---------------------------------------------------------------------------
# Auftragsbestaetigung und Varianten
# ---------------------------------------------------------------------------

def test_ab_nummern_und_audit_log_gesperrt():
    boese = {"confirmation_number": "AB-9999", "purchase_order_id": "x",
             "audit_log": [{"gefaelscht": True}], "notes": "legitim"}
    assert filter_update(boese, OrderConfirmation, CONFIRMATION_GESPERRT) == {"notes": "legitim"}


def test_variante_nimmt_nur_bekannte_felder():
    daten = {"name": "Beutel", "width": 100, "boeses_feld": "weg",
             "__proto__": "weg"}
    assert filter_update(daten, ArticleVariant, ()) == {"name": "Beutel", "width": 100}


def test_mongo_operatoren_kommen_nicht_durch():
    """Ein Schluessel wie `$set` oder `a.b` waere im $set-Dokument gefaehrlich."""
    daten = {"$set": {"x": 1}, "items.0.price": 0, "notes": "ok"}
    assert filter_update(daten, SalesQuote, QUOTE_GESPERRT) == {"notes": "ok"}
