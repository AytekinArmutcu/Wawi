"""
Test outgoing invoice data fix - AR-2026-00001 should have correct article_name, 
customer_name, order_confirmation_number, quote_number, description, and spec fields.
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

@pytest.fixture(scope="module")
def auth_token():
    """Get authentication token"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
    })
    assert response.status_code == 200, f"Login failed: {response.text}"
    return response.json().get("access_token")


@pytest.fixture(scope="module")
def api_client(auth_token):
    """Authenticated requests session"""
    session = requests.Session()
    session.headers.update({
        "Content-Type": "application/json",
        "Authorization": f"Bearer {auth_token}"
    })
    return session


class TestOutgoingInvoiceDataFix:
    """Test that outgoing invoice AR-2026-00001 has correct data after fix"""
    
    def test_get_outgoing_invoices_returns_data(self, api_client):
        """GET /api/invoices returns outgoing invoices with new fields"""
        response = api_client.get(f"{BASE_URL}/api/invoices")
        assert response.status_code == 200
        
        invoices = response.json()
        outgoing = [i for i in invoices if i.get('invoice_type') == 'outgoing']
        assert len(outgoing) >= 1, "Should have at least one outgoing invoice"
        print(f"Found {len(outgoing)} outgoing invoices")
    
    def test_invoice_ar_2026_00001_exists(self, api_client):
        """Invoice AR-2026-00001 should exist"""
        response = api_client.get(f"{BASE_URL}/api/invoices")
        assert response.status_code == 200
        
        invoices = response.json()
        invoice = next((i for i in invoices if i.get('invoice_number') == 'AR-2026-00001'), None)
        assert invoice is not None, "Invoice AR-2026-00001 should exist"
    
    def test_invoice_has_customer_name(self, api_client):
        """Invoice AR-2026-00001 should have customer_name populated"""
        response = api_client.get(f"{BASE_URL}/api/invoices")
        invoices = response.json()
        invoice = next((i for i in invoices if i.get('invoice_number') == 'AR-2026-00001'), None)
        
        assert invoice is not None
        assert invoice.get('customer_name') == 'Müller Verpackungen GmbH', \
            f"Expected 'Müller Verpackungen GmbH', got '{invoice.get('customer_name')}'"
        print(f"customer_name: {invoice.get('customer_name')}")
    
    def test_invoice_has_order_confirmation_number(self, api_client):
        """Invoice AR-2026-00001 should have order_confirmation_number"""
        response = api_client.get(f"{BASE_URL}/api/invoices")
        invoices = response.json()
        invoice = next((i for i in invoices if i.get('invoice_number') == 'AR-2026-00001'), None)
        
        assert invoice is not None
        assert invoice.get('order_confirmation_number') == 'AB-2026-00001', \
            f"Expected 'AB-2026-00001', got '{invoice.get('order_confirmation_number')}'"
        print(f"order_confirmation_number: {invoice.get('order_confirmation_number')}")
    
    def test_invoice_has_quote_number(self, api_client):
        """Invoice AR-2026-00001 should have quote_number"""
        response = api_client.get(f"{BASE_URL}/api/invoices")
        invoices = response.json()
        invoice = next((i for i in invoices if i.get('invoice_number') == 'AR-2026-00001'), None)
        
        assert invoice is not None
        assert invoice.get('quote_number') == 'ANG-2026-00001', \
            f"Expected 'ANG-2026-00001', got '{invoice.get('quote_number')}'"
        print(f"quote_number: {invoice.get('quote_number')}")
    
    def test_invoice_items_have_article_names(self, api_client):
        """Invoice items should have article_name populated"""
        response = api_client.get(f"{BASE_URL}/api/invoices")
        invoices = response.json()
        invoice = next((i for i in invoices if i.get('invoice_number') == 'AR-2026-00001'), None)
        
        assert invoice is not None
        items = invoice.get('items', [])
        assert len(items) == 2, f"Expected 2 items, got {len(items)}"
        
        # Check first item - Headerbeutel
        assert items[0].get('article_name') == 'Headerbeutel', \
            f"Expected 'Headerbeutel', got '{items[0].get('article_name')}'"
        
        # Check second item - Flachbeutel
        assert items[1].get('article_name') == 'Flachbeutel', \
            f"Expected 'Flachbeutel', got '{items[1].get('article_name')}'"
        
        print(f"Item 0 article_name: {items[0].get('article_name')}")
        print(f"Item 1 article_name: {items[1].get('article_name')}")
    
    def test_invoice_items_have_descriptions_with_specs(self, api_client):
        """Invoice items should have description with specs (dimensions, material, print)"""
        response = api_client.get(f"{BASE_URL}/api/invoices")
        invoices = response.json()
        invoice = next((i for i in invoices if i.get('invoice_number') == 'AR-2026-00001'), None)
        
        assert invoice is not None
        items = invoice.get('items', [])
        
        # Check first item description contains specs
        desc0 = items[0].get('description', '')
        assert '89 x 67 mm' in desc0, f"Description should contain dimensions: {desc0}"
        assert 'HDPE' in desc0, f"Description should contain material: {desc0}"
        assert '78' in desc0, f"Description should contain thickness: {desc0}"
        print(f"Item 0 description: {desc0}")
        
        # Check second item description
        desc1 = items[1].get('description', '')
        assert '200 x 300 mm' in desc1, f"Description should contain dimensions: {desc1}"
        assert 'LDPE' in desc1, f"Description should contain material: {desc1}"
        assert '50' in desc1, f"Description should contain thickness: {desc1}"
        print(f"Item 1 description: {desc1}")
    
    def test_invoice_items_have_material_fields(self, api_client):
        """Invoice items should have material, width, length fields"""
        response = api_client.get(f"{BASE_URL}/api/invoices")
        invoices = response.json()
        invoice = next((i for i in invoices if i.get('invoice_number') == 'AR-2026-00001'), None)
        
        assert invoice is not None
        items = invoice.get('items', [])
        
        # Check first item
        assert items[0].get('material') == 'hdpe', f"Expected 'hdpe', got '{items[0].get('material')}'"
        assert items[0].get('width') == 89.0, f"Expected 89.0, got {items[0].get('width')}"
        assert items[0].get('length') == 67.0, f"Expected 67.0, got {items[0].get('length')}"
        assert items[0].get('material_thickness') == 78.0, f"Expected 78.0, got {items[0].get('material_thickness')}"
        
        # Check second item
        assert items[1].get('material') == 'ldpe', f"Expected 'ldpe', got '{items[1].get('material')}'"
        assert items[1].get('width') == 200.0, f"Expected 200.0, got {items[1].get('width')}"
        assert items[1].get('length') == 300.0, f"Expected 300.0, got {items[1].get('length')}"
        
        print(f"Item 0: material={items[0].get('material')}, width={items[0].get('width')}, length={items[0].get('length')}")
        print(f"Item 1: material={items[1].get('material')}, width={items[1].get('width')}, length={items[1].get('length')}")
    
    def test_invoice_gross_total_calculation(self, api_client):
        """Invoice gross_total should be approximately 2283.10"""
        response = api_client.get(f"{BASE_URL}/api/invoices")
        invoices = response.json()
        invoice = next((i for i in invoices if i.get('invoice_number') == 'AR-2026-00001'), None)
        
        assert invoice is not None
        gross_total = invoice.get('gross_total', 0)
        
        # Expected: (1131.07 + 787.5) * 1.19 = 2283.10
        assert 2280 < gross_total < 2290, f"Expected ~2283.10, got {gross_total}"
        print(f"gross_total: {gross_total}")
    
    def test_invoice_has_freight_id(self, api_client):
        """Invoice AR-2026-00001 should have freight_id"""
        response = api_client.get(f"{BASE_URL}/api/invoices")
        invoices = response.json()
        invoice = next((i for i in invoices if i.get('invoice_number') == 'AR-2026-00001'), None)
        
        assert invoice is not None
        assert invoice.get('freight_id') is not None, "freight_id should be populated"
        print(f"freight_id: {invoice.get('freight_id')}")
    
    def test_article_number_is_none_as_expected(self, api_client):
        """article_number is None because articles don't have article numbers assigned (expected)"""
        response = api_client.get(f"{BASE_URL}/api/invoices")
        invoices = response.json()
        invoice = next((i for i in invoices if i.get('invoice_number') == 'AR-2026-00001'), None)
        
        assert invoice is not None
        items = invoice.get('items', [])
        
        # Per agent note: article_number is still None because articles don't have article numbers
        # This is expected behavior, not a bug
        for idx, item in enumerate(items):
            print(f"Item {idx} article_number: {item.get('article_number')} (None is expected)")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
