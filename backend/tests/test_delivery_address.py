"""
Test Delivery Address Feature for Angebot and Auftragsbestätigung
- POST /api/customers/{customer_id}/delivery-addresses
- GET /api/customers/{customer_id} (to verify delivery_addresses array)
- PUT /api/sales-quotes/{id} with delivery_address
- PUT /api/order-confirmations/{id} with delivery_address

Bringt Kunde, Angebot und AB selbst mit (`_testdaten`, CLAUDE.md §8). Bis
2026-10-12 schrieb die Datei Lieferadressen in den erstbesten Kunden, das
erstbeste Angebot und die erstbeste AB der Datenbank - und ohne
liegengebliebene AB eines anderen Tests sprang der AB-Test aus.
"""
import pytest
import os

from _testdaten import Testdaten, sitzung

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_Lieferadresse")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def api_client(daten):
    """Authenticated requests session"""
    return daten.s


@pytest.fixture(scope="module")
def kunde(daten):
    return daten.kunde()


@pytest.fixture(scope="module")
def angebot(daten, kunde):
    return daten.angebot(kunde=kunde)


@pytest.fixture(scope="module")
def ab(daten, kunde):
    """Eigene AB aus einem zweiten Angebot - das erste aendert der
    Angebots-Test, beide sollen sich nicht beruehren."""
    return daten.auftragsbestaetigung(daten.angebot(kunde=kunde)["id"])


class TestDeliveryAddressAPI:
    """Test delivery address endpoints"""

    def test_get_customer_with_delivery_addresses(self, api_client, kunde):
        """Get a specific customer and check delivery_addresses field exists"""
        response = api_client.get(f"{BASE_URL}/api/customers/{kunde['id']}")
        assert response.status_code == 200
        customer_data = response.json()

        # Check delivery_addresses field exists
        assert 'delivery_addresses' in customer_data, "delivery_addresses field missing"

    def test_add_delivery_address_to_customer(self, api_client, kunde):
        """POST /api/customers/{customer_id}/delivery-addresses - Add new delivery address"""
        customer_id = kunde['id']

        # Add new delivery address
        new_address = {
            "company": "TEST_Lager Nord",
            "name": "Test Empfänger",
            "street": "Nordstr. 5",
            "postal_code": "10115",
            "city": "Berlin",
            "country": "Deutschland",
            "additional_info": "Hintereingang"
        }

        response = api_client.post(f"{BASE_URL}/api/customers/{customer_id}/delivery-addresses", json=new_address)
        assert response.status_code == 200, f"Failed to add delivery address: {response.text}"

        saved_address = response.json()

        # Verify returned address has ID
        assert 'id' in saved_address, "Returned address missing ID"
        assert saved_address['company'] == new_address['company']
        assert saved_address['street'] == new_address['street']
        assert saved_address['postal_code'] == new_address['postal_code']
        assert saved_address['city'] == new_address['city']

        # Verify address was persisted by fetching customer again
        response = api_client.get(f"{BASE_URL}/api/customers/{customer_id}")
        assert response.status_code == 200
        customer_data = response.json()

        addresses = customer_data.get('delivery_addresses', [])
        found = any(a.get('id') == saved_address['id'] for a in addresses)
        assert found, "New address not found in customer's delivery_addresses"

    def test_add_delivery_address_validation(self, api_client, kunde):
        """Test that required fields are handled properly"""
        # Add address with minimal fields
        minimal_address = {
            "street": "Teststraße 1",
            "postal_code": "12345",
            "city": "Teststadt"
        }

        response = api_client.post(f"{BASE_URL}/api/customers/{kunde['id']}/delivery-addresses", json=minimal_address)
        assert response.status_code == 200, f"Failed with minimal address: {response.text}"

        saved = response.json()
        assert saved['street'] == minimal_address['street']
        assert saved['city'] == minimal_address['city']


class TestSalesQuoteDeliveryAddress:
    """Test delivery address on sales quotes"""

    def test_get_sales_quote_detail(self, api_client, angebot):
        """Get specific sales quote and check delivery_address field"""
        response = api_client.get(f"{BASE_URL}/api/sales-quotes/{angebot['id']}")
        assert response.status_code == 200

        quote_data = response.json()
        # delivery_address can be null or an object
        assert 'delivery_address' in quote_data

    def test_update_sales_quote_with_delivery_address(self, api_client, angebot):
        """PUT /api/sales-quotes/{id} with delivery_address"""
        quote_id = angebot['id']

        # Get full quote data
        response = api_client.get(f"{BASE_URL}/api/sales-quotes/{quote_id}")
        quote_data = response.json()

        # Set delivery address
        test_address = {
            "id": "test-addr-123",
            "company": "TEST_Lieferadresse GmbH",
            "name": "Max Mustermann",
            "street": "Lieferweg 42",
            "postal_code": "80331",
            "city": "München",
            "country": "Deutschland",
            "additional_info": "Rampe 3"
        }

        quote_data['delivery_address'] = test_address

        response = api_client.put(f"{BASE_URL}/api/sales-quotes/{quote_id}", json=quote_data)
        assert response.status_code == 200, f"Failed to update quote: {response.text}"

        # Verify persistence
        response = api_client.get(f"{BASE_URL}/api/sales-quotes/{quote_id}")
        assert response.status_code == 200
        updated_quote = response.json()

        assert updated_quote.get('delivery_address') is not None, "delivery_address not saved"
        assert updated_quote['delivery_address']['company'] == test_address['company']
        assert updated_quote['delivery_address']['city'] == test_address['city']


class TestOrderConfirmationDeliveryAddress:
    """Test delivery address on order confirmations"""

    def test_update_order_confirmation_with_delivery_address(self, api_client, ab):
        """PUT /api/order-confirmations/{id} with delivery_address"""
        conf_id = ab['id']

        # Get full confirmation data
        response = api_client.get(f"{BASE_URL}/api/order-confirmations/{conf_id}")
        conf_data = response.json()

        # Set delivery address
        test_address = {
            "id": "test-ab-addr-456",
            "company": "TEST_AB Lieferadresse",
            "name": "Anna Schmidt",
            "street": "Bestellweg 99",
            "postal_code": "10117",
            "city": "Berlin",
            "country": "Deutschland",
            "additional_info": ""
        }

        conf_data['delivery_address'] = test_address

        response = api_client.put(f"{BASE_URL}/api/order-confirmations/{conf_id}", json=conf_data)
        assert response.status_code == 200, f"Failed to update confirmation: {response.text}"

        # Verify persistence
        response = api_client.get(f"{BASE_URL}/api/order-confirmations/{conf_id}")
        assert response.status_code == 200
        updated_conf = response.json()

        assert updated_conf.get('delivery_address') is not None, "delivery_address not saved"
        assert updated_conf['delivery_address']['company'] == test_address['company']


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
