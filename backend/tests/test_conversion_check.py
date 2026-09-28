"""
Warnung vor erneuter Umwandlung: GET /api/check-conversions/{art}/{id}.

Bis 2026-09-28 hing die Datei an festen Belegen der Emergent-Sandbox (eine
Verkaufsanfrage, aus der eine Einkaufsanfrage und zwei Angebote entstanden
waren, ein Angebot mit BEST-2026-00001). Jetzt baut sie die Kette selbst auf:

    Verkaufsanfrage --convert-to-purchase--> Einkaufsanfrage
                    --convert-to-quote-----> Angebot
    Angebot (freigegeben) --convert-to-purchase-order--> Bestellung
"""
import pytest
import requests

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture(scope="module")
def kette():
    d = Testdaten(sitzung(), "TEST_Umwandlungscheck")
    lieferant = d.lieferant()
    anfrage = d.verkaufsanfrage(positionen=[d.position(
        d.artikel(), supplier_id=lieferant["id"], supplier_name=lieferant["name"])])

    r = d.s.post(f"{BASE_URL}/api/sales-inquiries/{anfrage['id']}/convert-to-purchase",
                 timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    ea_id = r.json()["purchase_inquiry_id"]
    d.merken(f"/api/purchase-inquiries/{ea_id}")

    r = d.s.post(f"{BASE_URL}/api/sales-inquiries/{anfrage['id']}/convert-to-quote",
                 json={}, timeout=TIMEOUT)
    assert r.status_code in (200, 201), r.text
    angebot_id = r.json()["quote_id"]
    d.merken(f"/api/sales-quotes/{angebot_id}")

    # Ein zweites Angebot, das bestellt wird (das erste bleibt fuer die
    # Einkaufsanfrage-Pruefung unberuehrt).
    bestellt = d.angebot(positionen=[d.position(
        d.artikel(), supplier_id=lieferant["id"], supplier_name=lieferant["name"],
        purchase_price_per_1000=80.0)])
    d.freigeben(bestellt["id"])
    bestellung = d.bestellen(bestellt["id"])

    yield {"va": anfrage["id"], "ea": ea_id, "angebot": angebot_id,
           "bestellt": bestellt["id"], "bestellung": bestellung}
    d.aufraeumen()


@pytest.fixture(scope="module")
def s(kette):
    return sitzung()


def _pruefen(s, art, beleg_id) -> dict:
    r = s.get(f"{BASE_URL}/api/check-conversions/{art}/{beleg_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def test_sales_inquiry_with_conversions(s, kette):
    data = _pruefen(s, "sales_inquiry", kette["va"])
    assert data["has_conversions"] is True
    typen = {e["type"]: e for e in data["existing"]}
    assert typen["purchase_inquiry"]["id"] == kette["ea"]
    assert typen["sales_quote"]["id"] == kette["angebot"]
    for conv in data["existing"]:
        assert conv["label"] and conv["number"], conv


def test_sales_quote_with_conversions(s, kette):
    data = _pruefen(s, "sales_quote", kette["bestellt"])
    assert data["has_conversions"] is True
    bestellungen = [e for e in data["existing"] if e["type"] == "purchase_order"]
    assert [e["id"] for e in bestellungen] == [kette["bestellung"]["id"]]
    assert bestellungen[0]["label"] == "Bestellung"
    assert bestellungen[0]["number"].startswith("BEST-")


def test_purchase_inquiry_with_conversions(s, kette):
    """Die Einkaufsanfrage kennt die Angebote ihrer Verkaufsanfrage."""
    data = _pruefen(s, "purchase_inquiry", kette["ea"])
    assert data["has_conversions"] is True
    assert [e["id"] for e in data["existing"]] == [kette["angebot"]]
    assert data["existing"][0]["label"] == "Angebot"
    assert data["existing"][0]["number"].startswith("ANG-")


def test_document_without_conversions(s):
    data = _pruefen(s, "sales_inquiry", "non-existent-document-id-12345")
    assert data == {"existing": [], "has_conversions": False}


def test_endpoint_requires_authentication(kette):
    r = requests.get(f"{BASE_URL}/api/check-conversions/sales_inquiry/{kette['va']}",
                     timeout=TIMEOUT)
    assert r.status_code in (401, 403)


def test_response_structure_consistency(s, kette):
    for art, beleg_id in (("sales_inquiry", kette["va"]), ("sales_quote", kette["bestellt"]),
                          ("purchase_inquiry", kette["ea"])):
        data = _pruefen(s, art, beleg_id)
        assert isinstance(data["existing"], list)
        assert isinstance(data["has_conversions"], bool)
