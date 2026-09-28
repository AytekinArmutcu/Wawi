"""Rechnung aus dem Lieferschein: ein spaet angelegter Laufzettel zaehlt mit.

Die Vorbelegung uebernimmt aus dem Laufzettel Lieferbedingung, Zahlungstext
und "Bestellt von" - die Rechnungs-PDF druckt alle drei. Bis 2026-09-28 fand
sie ihn nur ueber die `running_sheet_id`, die beim Schritt "an die Logistik
geben" an die Verpackungsposition kopiert wird. Gab es den Laufzettel da noch
nicht, blieben die drei Felder leer, ohne Hinweis. Die Vorbelegung aus der AB
fand ihn immer, sie leitet ihn ueber das Angebot ab (CLAUDE.md 5.13: der
Laufzettel darf vor oder nach der Bestellung entstehen).
"""
import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung

LAUFZETTEL = {"delivery_terms": "TEST Lieferbedingung spaet",
              "payment_terms": "TEST Zahlungstext spaet",
              "contact_person": "TEST Frau Spaet"}


@pytest.fixture(scope="module")
def kette():
    d = Testdaten(sitzung(), "TEST_Laufzettel_spaet")
    k = d.lieferkette()          # ohne Laufzettel bis zum Lieferschein
    r = d.s.post(f"{BASE_URL}/api/running-sheets", timeout=TIMEOUT, json={
        "quote_id": k["angebot"]["id"], "customer_name": k["kunde"]["company"], **LAUFZETTEL})
    assert r.status_code in (200, 201), r.text
    d.merken(f"/api/running-sheets/{r.json()['id']}")
    k["d"] = d
    yield k
    d.aufraeumen()


def _vorbelegung(kette, art, beleg_id) -> dict:
    return kette["d"].lesen(f"/api/invoices/prefill-from-{art}/{beleg_id}")


@pytest.mark.parametrize("art", ["delivery-note", "order-confirmation"])
def test_spaeter_laufzettel_kommt_an(kette, art):
    beleg_id = kette["lieferschein_id"] if art == "delivery-note" else kette["ab"]["id"]
    data = _vorbelegung(kette, art, beleg_id)
    assert data["delivery_terms"] == LAUFZETTEL["delivery_terms"]
    assert data["payment_method_text"] == LAUFZETTEL["payment_terms"]
    assert data["ordered_by"] == LAUFZETTEL["contact_person"]


def test_die_verpackung_kennt_den_laufzettel_nicht(kette):
    """Die Voraussetzung des Falls: an der Verpackung steht keine ID -
    gefunden wird der Laufzettel trotzdem, ueber das Angebot."""
    assert all(not p.get("running_sheet_id") for p in kette["verpackung"])
