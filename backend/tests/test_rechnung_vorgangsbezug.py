"""Die Rechnung behaelt den Bezug zum Vorgang (CLAUDE.md §5.6b, §5.13).

Reine Unit- und Quelltextpruefungen: keine laufende API, keine Datenbank,
**kein `send-email`** (CLAUDE.md §5.9).

Hintergrund: Eine ueber das Formular angelegte Rechnung kannte weder Angebot
noch Auftragsbestaetigung noch Bestellung. Die Kette war an drei Stellen
unterbrochen — die Vorbelegung lieferte die Verweise nicht, das Formular
uebernahm sie nicht, und `create_invoice` nahm sie im Schema an und warf sie
weg. Sichtbar wurde das am Laufzettel: er wird ueber `sales_quote_id` gefunden
und erschien auf solchen Rechnungen nie.

Braucht `JWT_SECRET` im Environment, weil der Import `routes/` nachzieht
(CLAUDE.md §8).
"""
import os
import re
import sys
from pathlib import Path

import pytest

os.environ.setdefault("JWT_SECRET", "test-secret-fuer-den-import")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from models.invoice import Invoice, InvoiceCreate  # noqa: E402
from routes.helpers.laufzettel import angebots_id  # noqa: E402
from utils.format import kunden_anzeige  # noqa: E402


#: Woran eine Rechnung im Vorgang haengt.
BEZUG = ("order_confirmation_id", "order_confirmation_number", "sales_quote_id",
         "quote_number", "order_number", "customer_name", "freight_id")


# ---------------------------------------------------------------------------
# Was entgegengenommen wird, muss auch gespeichert werden
# ---------------------------------------------------------------------------

def test_create_invoice_wirft_keinen_angenommenen_bezug_weg():
    """Der eigentliche Fehler: angenommen und verworfen.

    `InvoiceCreate` fuehrte alle diese Felder, `create_invoice` reichte sie
    aber nicht an `Invoice` weiter. Ein Schema, das etwas entgegennimmt und
    still verwirft, ist schlimmer als eines, das es ablehnt — der Aufrufer
    glaubt, es sei angekommen.
    """
    quelle = (BACKEND / "routes" / "invoices.py").read_text(encoding="utf-8")
    start = quelle.index("    invoice = Invoice(")
    ende = quelle.index("    await db.invoices.insert_one(invoice.dict())", start)
    gespeichert = set(re.findall(r"^\s{8}(\w+)=", quelle[start:ende], re.M))

    angenommen = set(InvoiceCreate.model_fields)
    verworfen = angenommen - gespeichert - {"invoice_type", "items", "due_date"}
    assert not verworfen, f"nimmt an, speichert aber nicht: {sorted(verworfen)}"


@pytest.mark.parametrize("feld", BEZUG)
def test_das_modell_fuehrt_jeden_verweis(feld):
    assert feld in Invoice.model_fields
    assert feld in InvoiceCreate.model_fields


# ---------------------------------------------------------------------------
# Der Laufzettel haengt an genau einem davon
# ---------------------------------------------------------------------------

def test_ohne_angebots_id_kein_laufzettel():
    """Die Wirkung, an der es auffiel (CLAUDE.md §5.13).

    `laufzettel_zu_beleg` loest ueber `angebots_id` auf. Eine Rechnung ohne
    `sales_quote_id` kann den Laufzettel nicht finden — egal, wie vollstaendig
    sie sonst ist.
    """
    aus_dem_warenausgang = {"sales_quote_id": "q1", "order_confirmation_id": "ab1"}
    aus_dem_formular_alt = {"order_confirmation_id": "ab1"}
    assert angebots_id(aus_dem_warenausgang) == "q1"
    assert angebots_id(aus_dem_formular_alt) is None


# ---------------------------------------------------------------------------
# Beide Vorbelegungen liefern denselben Satz
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("funktion", ["prefill_invoice_from_delivery_note",
                                      "prefill_invoice_from_order_confirmation"])
def test_beide_vorbelegungen_liefern_den_bezug(funktion):
    """Eine von beiden zu vergessen faellt erst beim Benutzer auf."""
    quelle = (BACKEND / "routes" / "invoices.py").read_text(encoding="utf-8")
    start = quelle.index(f"async def {funktion}(")
    ende = quelle.index("\n@router", start)
    rumpf = quelle[start:ende]
    # Den Bezug fuellt seit 2026-12-09 `rechnungsentwurf.kopfangaben` fuer
    # beide - eine Stelle, die keine von beiden vergessen kann. Der
    # Kundenname bleibt bei der Vorbelegung (die AB kennt einen Rueckfall).
    assert "await kopfangaben(" in rumpf, f"{funktion} fuellt den Kopf am Baustein vorbei"
    assert '"customer_name"' in rumpf, f"{funktion} liefert customer_name nicht"
    baustein = (BACKEND / "routes" / "helpers" / "rechnungsentwurf.py").read_text(encoding="utf-8")
    kopf = baustein[baustein.index("async def kopfangaben("):]
    for feld in ("sales_quote_id", "quote_number", "order_number",
                 "order_confirmation_number", "payment_terms"):
        assert f'"{feld}"' in kopf, f"kopfangaben liefert {feld} nicht"


def test_das_formular_traegt_den_bezug_und_haelt_ihn_beim_bearbeiten():
    """Ein Feld, das nur die Vorbelegung setzt, geht beim ersten Speichern
    wieder verloren — dieselbe Falle wie bei den Klischeekosten."""
    tab = (BACKEND.parent / "frontend" / "src" / "components" / "accounting" /
           "OutgoingInvoicesTab.js").read_text(encoding="utf-8")
    for feld in BEZUG:
        assert f"'{feld}'" in tab, f"{feld} fehlt im Formular"
    # Vorbelegung (2x) und Bearbeiten (1x) gehen ueber dieselbe Uebernahme
    assert tab.count("...vorgangsbezug(") == 3
    # und das Zahlungsziel kommt aus dem Vorgang statt aus der Vorgabe
    assert tab.count("payment_terms: d.payment_terms") == 2


# ---------------------------------------------------------------------------
# Der Kundenname steht an einer Stelle
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("kunde,erwartet", [
    ({"company": "Oezdemir Plastik A.S."}, "Oezdemir Plastik A.S."),
    ({"first_name": "Ayse", "last_name": "Yilmaz"}, "Ayse Yilmaz"),
    ({"company": "", "first_name": "Ayse"}, "Ayse"),
    ({"name": "wird ignoriert"}, ""),   # ein Kunde hat kein Feld `name` (§5.1a)
    ({}, ""),
    (None, ""),
])
def test_kunden_anzeige(kunde, erwartet):
    assert kunden_anzeige(kunde) == erwartet


def test_der_datev_export_benutzt_dieselbe_regel():
    """Sonst stuende im Buchungsstapel ein anderer Name als auf der Rechnung."""
    quelle = (BACKEND / "routes" / "datev.py").read_text(encoding="utf-8")
    assert "kunden_anzeige" in quelle
    # ...aber nie leer: im Stapel muss an der Stelle etwas stehen.
    assert '"Unbekannter Kunde"' in quelle


def test_warum_der_kundenname_am_beleg_steht():
    """Die Uebersicht sucht darueber — ohne ihn findet man die Rechnung nicht
    ueber den Kunden."""
    quelle = (BACKEND / "routes" / "invoices.py").read_text(encoding="utf-8")
    assert 'such_filter(q, ("invoice_number", "customer_name", "project_number"))' in quelle


# ---------------------------------------------------------------------------
# Zahlungsziel
# ---------------------------------------------------------------------------

def test_die_automatische_rechnung_fuehrt_beide_zahlungsfelder():
    """`payment_terms_days` ist die gerechnete Frist, `payment_terms` der Wert,
    den `Invoice` fuehrt. Stand nur der erste im Dokument, gab das Modell beim
    Lesen `net_30` zurueck — und die Rechnung behauptete ein anderes
    Zahlungsziel, als ihr Faelligkeitsdatum zeigt.
    """
    quelle = (BACKEND / "routes" / "warehouse.py").read_text(encoding="utf-8")
    assert '"payment_terms": zahlungsziel,' in quelle
    assert '"payment_terms_days": payment_days,' in quelle
