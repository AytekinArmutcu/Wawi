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


def test_automatische_rechnung_traegt_die_angaben(kette):
    """Die Rechnung beim Warenausgang ("Abgeholt") setzte die drei Felder bis
    2026-09-28 gar nicht - auch mit Laufzettel nicht."""
    d, fracht_id = kette["d"], kette["fracht"]["id"]
    for status in ("packed", "labeled", "ready", "picked_up"):
        r = d.s.put(f"{BASE_URL}/api/warehouse/outgoing/update-status", timeout=TIMEOUT,
                    json={"freight_id": fracht_id, "new_status": status})
        assert r.status_code == 200, f"{status}: {r.text}"
    r = d.s.get(f"{BASE_URL}/api/invoices", params={"q": kette["kunde"]["company"]}, timeout=TIMEOUT)
    rechnung = next(i for i in r.json() if i.get("freight_id") == fracht_id)
    d.merken(f"/api/invoices/{rechnung['id']}")
    assert rechnung["delivery_terms"] == LAUFZETTEL["delivery_terms"]
    assert rechnung["payment_method_text"] == LAUFZETTEL["payment_terms"]
    assert rechnung["ordered_by"] == LAUFZETTEL["contact_person"]


@pytest.mark.parametrize("laufzettel,kunde,erwartet", [
    ({"delivery_terms": "LZ", "payment_terms": "LZ-Zahlung", "contact_person": "LZ-Person"},
     {"delivery_terms": "K", "payment_terms_text": "K-Zahlung"},
     {"delivery_terms": "LZ", "payment_method_text": "LZ-Zahlung", "ordered_by": "LZ-Person"}),
    (None, {"delivery_terms": "K", "payment_terms_text": "K-Zahlung"},
     {"delivery_terms": "K", "payment_method_text": "K-Zahlung", "ordered_by": ""}),
    (None, None, {"delivery_terms": "", "payment_method_text": "", "ordered_by": ""}),
])
def test_laufzettel_vor_kundenstamm(laufzettel, kunde, erwartet):
    """Die Regel steht einmal (helpers/laufzettel.rechnungsangaben). Vorher nahm
    die AB-Vorbelegung zuerst den Kundenstamm, die aus dem Lieferschein zuerst
    den Laufzettel."""
    import os
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")
    from routes.helpers.laufzettel import rechnungsangaben
    angaben = rechnungsangaben(laufzettel, kunde)
    assert {feld: angaben[feld] for feld in erwartet} == erwartet


def test_die_verpackung_kennt_den_laufzettel_nicht(kette):
    """Die Voraussetzung des Falls: an der Verpackung steht keine ID -
    gefunden wird der Laufzettel trotzdem, ueber das Angebot."""
    assert all(not p.get("running_sheet_id") for p in kette["verpackung"])
