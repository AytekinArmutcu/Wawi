"""
Test Invoice Prefill from Delivery Note - Verifies that:
1. customer_id, order_confirmation_id, running_sheet_id are resolved from packing items when missing on delivery note
2. Prices (price_per_1000, total_price) come from AB items
3. Full description text is returned (not just dimensions)
4. article_number is resolved from variant_name
5. customer_vat_id, delivery_terms, payment_method_text are returned
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test delivery note IDs (have packing items linking to AB)
DELIVERY_NOTE_1_ID = "4a3f348f-d2dd-4575-8ee0-306d70d0619e"  # LS-2026-00001
DELIVERY_NOTE_2_ID = "11aae8b8-25fe-48dd-9614-9def2de24667"  # LS-2026-00002
ORDER_CONFIRMATION_ID = "fb67b996-2542-47b6-9e76-413b39b85c39"  # AB-2026-00001


@pytest.fixture(scope="module")
def auth_token():
    """Get authentication token"""
    response = requests.post(
        f"{BASE_URL}/api/auth/login",
        json={"email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"), "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")}
    )
    assert response.status_code == 200, f"Login failed: {response.text}"
    return response.json()["access_token"]


@pytest.fixture(scope="module")
def api_client(auth_token):
    """Authenticated requests session"""
    session = requests.Session()
    session.headers.update({
        "Content-Type": "application/json",
        "Authorization": f"Bearer {auth_token}"
    })
    return session


class TestPrefillFromDeliveryNote:
    """Tests for GET /api/invoices/prefill-from-delivery-note/{id}"""

    def test_prefill_resolves_customer_id_from_packing_items(self, api_client):
        """Verify customer_id is resolved from packing items when missing on delivery note"""
        response = api_client.get(f"{BASE_URL}/api/invoices/prefill-from-delivery-note/{DELIVERY_NOTE_1_ID}")
        assert response.status_code == 200
        data = response.json()
        
        # customer_id should be resolved (not empty)
        assert data.get("customer_id"), "customer_id should be resolved from packing items"
        assert data["customer_id"] == "bddd9f50-6e79-4248-b6d5-48ffbe35f772"

    def test_prefill_resolves_order_confirmation_id_from_packing_items(self, api_client):
        """Verify order_confirmation_id is resolved from packing items"""
        response = api_client.get(f"{BASE_URL}/api/invoices/prefill-from-delivery-note/{DELIVERY_NOTE_1_ID}")
        assert response.status_code == 200
        data = response.json()
        
        # order_confirmation_id should be resolved
        assert data.get("order_confirmation_id"), "order_confirmation_id should be resolved from packing items"
        assert data["order_confirmation_id"] == ORDER_CONFIRMATION_ID

    def test_prefill_returns_prices_from_ab_items(self, api_client):
        """Verify price_per_1000 and total_price come from AB items"""
        response = api_client.get(f"{BASE_URL}/api/invoices/prefill-from-delivery-note/{DELIVERY_NOTE_2_ID}")
        assert response.status_code == 200
        data = response.json()
        
        items = data.get("items", [])
        assert len(items) > 0, "Should have at least one item"
        
        item = items[0]
        # Prices should be non-zero (from AB)
        assert item.get("price_per_1000", 0) > 0, "price_per_1000 should be from AB items"
        assert item.get("total_price", 0) > 0, "total_price should be calculated"
        
        # Verify specific values for LS-2026-00002 (Flachbeutel)
        assert item["price_per_1000"] == 47.87, f"Expected price_per_1000=47.87, got {item['price_per_1000']}"

    def test_prefill_returns_full_description(self, api_client):
        """Verify description contains full article specs, not just dimensions"""
        response = api_client.get(f"{BASE_URL}/api/invoices/prefill-from-delivery-note/{DELIVERY_NOTE_2_ID}")
        assert response.status_code == 200
        data = response.json()
        
        items = data.get("items", [])
        assert len(items) > 0
        
        description = items[0].get("description", "")
        assert description, "description should not be empty"
        
        # Description should contain multiple lines with specs
        assert "\n" in description, "Description should be multi-line"
        assert "mm" in description, "Description should contain dimensions"
        assert "kg/1.000" in description, "Description should contain weight"
        assert "LDPE" in description or "HDPE" in description, "Description should contain material"

    def test_prefill_returns_article_number_from_variant_name(self, api_client):
        """Verify article_number is resolved from variant_name"""
        response = api_client.get(f"{BASE_URL}/api/invoices/prefill-from-delivery-note/{DELIVERY_NOTE_2_ID}")
        assert response.status_code == 200
        data = response.json()
        
        items = data.get("items", [])
        assert len(items) > 0
        
        item = items[0]
        # article_number should be "3147378" (from variant_name)
        assert item.get("article_number") == "3147378", f"Expected article_number='3147378', got '{item.get('article_number')}'"

    def test_prefill_returns_customer_vat_id(self, api_client):
        """Verify customer_vat_id is returned"""
        response = api_client.get(f"{BASE_URL}/api/invoices/prefill-from-delivery-note/{DELIVERY_NOTE_1_ID}")
        assert response.status_code == 200
        data = response.json()
        
        assert data.get("customer_vat_id"), "customer_vat_id should be returned"
        assert data["customer_vat_id"] == "DE987654321"

    def test_prefill_returns_delivery_terms(self, api_client):
        """Verify delivery_terms is returned"""
        response = api_client.get(f"{BASE_URL}/api/invoices/prefill-from-delivery-note/{DELIVERY_NOTE_1_ID}")
        assert response.status_code == 200
        data = response.json()
        
        assert data.get("delivery_terms"), "delivery_terms should be returned"

    def test_prefill_returns_payment_method_text(self, api_client):
        """Verify payment_method_text is returned"""
        response = api_client.get(f"{BASE_URL}/api/invoices/prefill-from-delivery-note/{DELIVERY_NOTE_1_ID}")
        assert response.status_code == 200
        data = response.json()
        
        assert data.get("payment_method_text"), "payment_method_text should be returned"

    def test_prefill_returns_delivery_note_number(self, api_client):
        """Verify delivery_note_number is returned"""
        response = api_client.get(f"{BASE_URL}/api/invoices/prefill-from-delivery-note/{DELIVERY_NOTE_1_ID}")
        assert response.status_code == 200
        data = response.json()
        
        assert data.get("delivery_note_number") == "LS-2026-00001"


class TestPrefillFromOrderConfirmation:
    """Tests for GET /api/invoices/prefill-from-order-confirmation/{id}"""

    def test_prefill_from_ab_returns_customer_id(self, api_client):
        """Verify customer_id is returned from AB"""
        response = api_client.get(f"{BASE_URL}/api/invoices/prefill-from-order-confirmation/{ORDER_CONFIRMATION_ID}")
        assert response.status_code == 200
        data = response.json()
        
        assert data.get("customer_id") == "bddd9f50-6e79-4248-b6d5-48ffbe35f772"

    def test_prefill_from_ab_returns_prices(self, api_client):
        """Verify prices are returned from AB items"""
        response = api_client.get(f"{BASE_URL}/api/invoices/prefill-from-order-confirmation/{ORDER_CONFIRMATION_ID}")
        assert response.status_code == 200
        data = response.json()
        
        items = data.get("items", [])
        assert len(items) >= 2, "AB should have at least 2 items"
        
        # Check first item (Flachbeutel)
        flachbeutel = next((i for i in items if i.get("article_name") == "Flachbeutel"), None)
        assert flachbeutel, "Should have Flachbeutel item"
        assert flachbeutel["price_per_1000"] == 47.87
        assert flachbeutel["article_number"] == "3147378"

    def test_prefill_from_ab_returns_full_description(self, api_client):
        """Verify description is full text from AB"""
        response = api_client.get(f"{BASE_URL}/api/invoices/prefill-from-order-confirmation/{ORDER_CONFIRMATION_ID}")
        assert response.status_code == 200
        data = response.json()
        
        items = data.get("items", [])
        for item in items:
            description = item.get("description", "")
            assert description, f"Item {item.get('article_name')} should have description"
            assert "\n" in description, "Description should be multi-line"

    def test_prefill_from_ab_returns_customer_vat_id(self, api_client):
        """Verify customer_vat_id is returned"""
        response = api_client.get(f"{BASE_URL}/api/invoices/prefill-from-order-confirmation/{ORDER_CONFIRMATION_ID}")
        assert response.status_code == 200
        data = response.json()
        
        assert data.get("customer_vat_id") == "DE987654321"

    def test_prefill_from_ab_returns_foil_weight(self, api_client):
        """Verify foil_weight is calculated"""
        response = api_client.get(f"{BASE_URL}/api/invoices/prefill-from-order-confirmation/{ORDER_CONFIRMATION_ID}")
        assert response.status_code == 200
        data = response.json()
        
        assert data.get("foil_weight"), "foil_weight should be calculated"
        assert "kg" in data["foil_weight"]


class TestPrefillNotFound:
    """Tests for error handling"""

    def test_prefill_delivery_note_not_found(self, api_client):
        """Verify 404 for non-existent delivery note"""
        response = api_client.get(f"{BASE_URL}/api/invoices/prefill-from-delivery-note/non-existent-id")
        assert response.status_code == 404

    def test_prefill_order_confirmation_not_found(self, api_client):
        """Verify 404 for non-existent order confirmation"""
        response = api_client.get(f"{BASE_URL}/api/invoices/prefill-from-order-confirmation/non-existent-id")
        assert response.status_code == 404
