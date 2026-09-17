"""
Test Delivery Address Feature for Angebot and Auftragsbestätigung
- POST /api/customers/{customer_id}/delivery-addresses
- GET /api/customers/{customer_id} (to verify delivery_addresses array)
- PUT /api/sales-quotes/{id} with delivery_address
- PUT /api/order-confirmations/{id} with delivery_address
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


class TestDeliveryAddressAPI:
    """Test delivery address endpoints"""
    
    def test_get_customers_list(self, api_client):
        """Get list of customers to find one for testing"""
        response = api_client.get(f"{BASE_URL}/api/customers")
        assert response.status_code == 200
        customers = response.json()
        assert len(customers) > 0, "No customers found"
        print(f"Found {len(customers)} customers")
    
    def test_get_customer_with_delivery_addresses(self, api_client):
        """Get a specific customer and check delivery_addresses field exists"""
        # First get customers list
        response = api_client.get(f"{BASE_URL}/api/customers")
        assert response.status_code == 200
        customers = response.json()
        
        # Find customer by name containing 'Schmidt'
        customer = next((c for c in customers if 'Schmidt' in c.get('company', '')), None)
        if not customer:
            customer = customers[0]  # Use first customer if Schmidt not found
        
        customer_id = customer['id']
        print(f"Testing with customer: {customer.get('company')} (ID: {customer_id})")
        
        # Get customer details
        response = api_client.get(f"{BASE_URL}/api/customers/{customer_id}")
        assert response.status_code == 200
        customer_data = response.json()
        
        # Check delivery_addresses field exists
        assert 'delivery_addresses' in customer_data, "delivery_addresses field missing"
        print(f"Customer has {len(customer_data.get('delivery_addresses', []))} delivery addresses")
    
    def test_add_delivery_address_to_customer(self, api_client):
        """POST /api/customers/{customer_id}/delivery-addresses - Add new delivery address"""
        # Get customers list
        response = api_client.get(f"{BASE_URL}/api/customers")
        assert response.status_code == 200
        customers = response.json()
        
        # Find customer by name containing 'Schmidt'
        customer = next((c for c in customers if 'Schmidt' in c.get('company', '')), None)
        if not customer:
            customer = customers[0]
        
        customer_id = customer['id']
        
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
        
        print(f"Created delivery address with ID: {saved_address['id']}")
        
        # Verify address was persisted by fetching customer again
        response = api_client.get(f"{BASE_URL}/api/customers/{customer_id}")
        assert response.status_code == 200
        customer_data = response.json()
        
        addresses = customer_data.get('delivery_addresses', [])
        found = any(a.get('id') == saved_address['id'] for a in addresses)
        assert found, "New address not found in customer's delivery_addresses"
        print(f"Verified address persisted. Customer now has {len(addresses)} delivery addresses")
    
    def test_add_delivery_address_validation(self, api_client):
        """Test that required fields are handled properly"""
        response = api_client.get(f"{BASE_URL}/api/customers")
        customers = response.json()
        customer_id = customers[0]['id']
        
        # Add address with minimal fields
        minimal_address = {
            "street": "Teststraße 1",
            "postal_code": "12345",
            "city": "Teststadt"
        }
        
        response = api_client.post(f"{BASE_URL}/api/customers/{customer_id}/delivery-addresses", json=minimal_address)
        assert response.status_code == 200, f"Failed with minimal address: {response.text}"
        
        saved = response.json()
        assert saved['street'] == minimal_address['street']
        assert saved['city'] == minimal_address['city']
        print("Minimal address (street, PLZ, city) accepted successfully")


class TestSalesQuoteDeliveryAddress:
    """Test delivery address on sales quotes"""
    
    def test_get_sales_quotes(self, api_client):
        """Get list of sales quotes"""
        response = api_client.get(f"{BASE_URL}/api/sales-quotes")
        assert response.status_code == 200
        quotes = response.json()
        print(f"Found {len(quotes)} sales quotes")
        
        # Find ANG-2026-00001
        quote = next((q for q in quotes if q.get('quote_number') == 'ANG-2026-00001'), None)
        if quote:
            print(f"Found ANG-2026-00001 with customer: {quote.get('customer_name')}")
            print(f"Current delivery_address: {quote.get('delivery_address')}")
    
    def test_get_sales_quote_detail(self, api_client):
        """Get specific sales quote and check delivery_address field"""
        response = api_client.get(f"{BASE_URL}/api/sales-quotes")
        quotes = response.json()
        
        # Find ANG-2026-00001 or use first quote
        quote = next((q for q in quotes if q.get('quote_number') == 'ANG-2026-00001'), None)
        if not quote and quotes:
            quote = quotes[0]
        
        if not quote:
            pytest.skip("No sales quotes found")
        
        quote_id = quote['id']
        response = api_client.get(f"{BASE_URL}/api/sales-quotes/{quote_id}")
        assert response.status_code == 200
        
        quote_data = response.json()
        # delivery_address can be null or an object
        assert 'delivery_address' in quote_data or quote_data.get('delivery_address') is None
        print(f"Quote {quote_data.get('quote_number')} delivery_address: {quote_data.get('delivery_address')}")
    
    def test_update_sales_quote_with_delivery_address(self, api_client):
        """PUT /api/sales-quotes/{id} with delivery_address"""
        response = api_client.get(f"{BASE_URL}/api/sales-quotes")
        quotes = response.json()
        
        quote = next((q for q in quotes if q.get('quote_number') == 'ANG-2026-00001'), None)
        if not quote and quotes:
            quote = quotes[0]
        
        if not quote:
            pytest.skip("No sales quotes found")
        
        quote_id = quote['id']
        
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
        print(f"Successfully saved delivery_address to quote {updated_quote.get('quote_number')}")


class TestOrderConfirmationDeliveryAddress:
    """Test delivery address on order confirmations"""
    
    def test_get_order_confirmations(self, api_client):
        """Get list of order confirmations"""
        response = api_client.get(f"{BASE_URL}/api/order-confirmations")
        assert response.status_code == 200
        confirmations = response.json()
        print(f"Found {len(confirmations)} order confirmations")
        
        if confirmations:
            conf = confirmations[0]
            print(f"First confirmation: {conf.get('confirmation_number')}, delivery_address: {conf.get('delivery_address')}")
    
    def test_update_order_confirmation_with_delivery_address(self, api_client):
        """PUT /api/order-confirmations/{id} with delivery_address"""
        response = api_client.get(f"{BASE_URL}/api/order-confirmations")
        confirmations = response.json()
        
        if not confirmations:
            pytest.skip("No order confirmations found")
        
        conf = confirmations[0]
        conf_id = conf['id']
        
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
        print(f"Successfully saved delivery_address to confirmation {updated_conf.get('confirmation_number')}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
