"""USt-ID des Kunden auf jeder Ausgangsrechnung.

Die Rechnungs-PDF druckt die Nummer des Kunden ("USt-Nr.") nur aus dem Feld
`customer_vat_id` der Rechnung. Beide Vorbelegungen (aus AB und aus
Lieferschein) fuellten es aus dem Kundenstamm, die automatische Rechnung beim
Warenausgang ("Abgeholt") bis 2026-09-28 nicht - auf ihr blieb die Zeile leer,
auch bei einem EU-Kunden, dessen steuerfreie Lieferung die Nummer verlangt.
Die Regel steht jetzt einmal in `helpers/laufzettel.rechnungsangaben`.
"""
import os
import sys
from pathlib import Path

import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung

USTID = "DE987654321"


@pytest.fixture(scope="module")
def kette():
    d = Testdaten(sitzung(), "TEST_Rechnung_UStID")
    k = d.lieferkette(kunde=d.kunde(vat_id=USTID))
    k["d"] = d
    yield k
    d.aufraeumen()


@pytest.mark.parametrize("art", ["delivery-note", "order-confirmation"])
def test_vorbelegung_traegt_die_ustid(kette, art):
    beleg_id = kette["lieferschein_id"] if art == "delivery-note" else kette["ab"]["id"]
    data = kette["d"].lesen(f"/api/invoices/prefill-from-{art}/{beleg_id}")
    assert data["customer_vat_id"] == USTID


def test_automatische_rechnung_traegt_die_ustid(kette):
    d, fracht_id = kette["d"], kette["fracht"]["id"]
    for status in ("packed", "labeled", "ready", "picked_up"):
        r = d.s.put(f"{BASE_URL}/api/warehouse/outgoing/update-status", timeout=TIMEOUT,
                    json={"freight_id": fracht_id, "new_status": status})
        assert r.status_code == 200, f"{status}: {r.text}"
    r = d.s.get(f"{BASE_URL}/api/invoices", params={"q": kette["kunde"]["company"]}, timeout=TIMEOUT)
    rechnung = next(i for i in r.json() if i.get("freight_id") == fracht_id)
    d.merken(f"/api/invoices/{rechnung['id']}")
    assert rechnung["customer_vat_id"] == USTID


@pytest.mark.parametrize("kunde,erwartet", [
    ({"vat_id": "DE1", "tax_number": "12/345"}, "DE1"),
    ({"tax_number": "12/345"}, "12/345"),
    ({}, ""),
    (None, ""),
])
def test_ustid_regel(kunde, erwartet):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")
    from routes.helpers.laufzettel import rechnungsangaben
    assert rechnungsangaben(None, kunde)["customer_vat_id"] == erwartet
