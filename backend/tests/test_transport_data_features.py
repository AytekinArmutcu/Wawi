"""
Test transport data features:
1. GET /api/packing-items/transport-data/{order_confirmation_id} endpoint
2. transport_calculation_data is copied when creating AB from quote

Bringt Angebot und AB selbst mit (`_testdaten`, CLAUDE.md §8). Bis 2026-10-12
nahmen die Tests die erstbeste AB bzw. das erstbeste Angebot der Datenbank und
druckten deren Transportfelder nur aus; die Uebernahme ins AB pruefte keiner.
"""
import pytest
import os
import uuid

from _testdaten import Testdaten, sitzung

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')
TIMEOUT = 30

FRACHT = {
    "transport_costs": 142.8,
    "transport_provider": "Test-Spedition Nord",
    "transport_calculation_data": {
        "plz": "20095", "country": "de",
        "combinations": [{"label": "Alle Positionen", "gewicht_kg": 210.5,
                          "wert_eur": 1180.0, "positionen": [1]}],
    },
}


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_Transportdaten")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def api_client(daten):
    """Shared requests session with auth"""
    return daten.s


@pytest.fixture(scope="module")
def angebot(daten):
    """Angebot mit Transportkalkulation, wie der Rechner sie am Angebot ablegt."""
    angebot = daten.angebot()
    voll = daten.lesen(f"/api/sales-quotes/{angebot['id']}")
    voll.update(FRACHT)
    r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", json=voll, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return daten.lesen(f"/api/sales-quotes/{angebot['id']}")


@pytest.fixture(scope="module")
def ab(daten, angebot):
    return daten.auftragsbestaetigung(angebot["id"])


class TestTransportDataEndpoint:
    """Test GET /api/packing-items/transport-data/{order_confirmation_id}"""

    def test_transport_data_endpoint_exists(self, api_client):
        """Test that the endpoint exists and returns proper structure"""
        # Use a non-existent ID - should return empty data, not 404
        fake_id = str(uuid.uuid4())
        response = api_client.get(f"{BASE_URL}/api/packing-items/transport-data/{fake_id}")

        # Should return 200 with null values for non-existent confirmation
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"

        data = response.json()
        # Verify response structure
        assert "transport_costs" in data
        assert "transport_provider" in data
        assert "transport_calculation_data" in data
        assert "total_amount" in data

    def test_transport_data_with_existing_confirmation(self, api_client, ab):
        """Der Endpunkt liefert die Transportdaten und Summen der AB - daraus
        belegt der Frachtdialog vor."""
        response = api_client.get(f"{BASE_URL}/api/packing-items/transport-data/{ab['id']}")
        assert response.status_code == 200

        data = response.json()
        for feld, wert in FRACHT.items():
            assert data[feld] == wert, (feld, data[feld])
        assert data["subtotal"] == ab["subtotal"]
        assert data["total_amount"] == ab["total_amount"]
        assert [i["article_id"] for i in data["items"]] == [i["article_id"] for i in ab["items"]]


class TestTransportCalculationDataCopy:
    """Test that transport_calculation_data is copied when creating AB from quote"""

    def test_quote_to_confirmation_copies_transport_data(self, angebot, ab):
        """`convert-to-confirmation` uebernimmt Fracht, Spediteur und
        Transportkalkulation aus dem Angebot (sales.py). Ohne die Kalkulation
        liesse sich an der AB nicht mehr entscheiden, ob Frei Haus gilt (§5.6b)."""
        for feld, wert in FRACHT.items():
            assert angebot[feld] == wert, f"Angebot: {feld} nicht gespeichert"
            assert ab[feld] == wert, (feld, ab[feld])
        assert ab["sales_quote_id"] == angebot["id"]


# Entfallen am 2026-10-12: `test_order_confirmation_has_transport_fields` und
# `TestCodeReview.test_sales_route_has_transport_calculation_data_copy` lasen
# eine beliebige AB bzw. nur die Liste und druckten die Felder aus. Was sie
# behaupteten ("die AB fuehrt die Transportfelder", "sales.py kopiert sie"),
# prueft jetzt `test_quote_to_confirmation_copies_transport_data`.


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
