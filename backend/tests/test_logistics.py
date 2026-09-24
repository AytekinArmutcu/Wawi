"""
Test Logistics Module - Packliste, Angemeldete Fracht, Lieferschein
Testing: CRUD operations for packing items, registered freight, and delivery notes
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestAuth:
    """Get authentication token"""
    
    @pytest.fixture(scope="class")
    def auth_token(self):
        """Login and get token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert response.status_code == 200, f"Auth failed: {response.text}"
        return response.json().get("access_token")
    
    @pytest.fixture(scope="class")
    def headers(self, auth_token):
        """Headers with auth token"""
        return {
            "Authorization": f"Bearer {auth_token}",
            "Content-Type": "application/json"
        }


class TestPackingItems(TestAuth):
    """Test Packing Items (Packliste) API"""
    
    def test_get_packing_items_returns_list(self, headers):
        """GET /api/packing-items returns list"""
        response = requests.get(f"{BASE_URL}/api/packing-items", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"GET /api/packing-items: {len(data)} items")
    
    def test_create_packing_item(self, headers):
        """POST /api/packing-items creates a packing item"""
        payload = {
            "customer_name": "TEST_PackCustomer",
            "article_name": "TEST_PackArticle",
            "order_number": "TEST-PACK-001",
            "quantity_production": 100,
            "quantity_packed": 0,
            "status": "offen"
        }
        response = requests.post(f"{BASE_URL}/api/packing-items", json=payload, headers=headers)
        assert response.status_code == 200, f"Create failed: {response.text}"
        data = response.json()
        assert "id" in data
        assert data["customer_name"] == "TEST_PackCustomer"
        assert data["article_name"] == "TEST_PackArticle"
        assert data["quantity_production"] == 100
        assert data["status"] == "offen"
        print(f"POST /api/packing-items: Created {data['id']}")
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/packing-items/{data['id']}", headers=headers)
    
    def test_update_packing_item(self, headers):
        """PUT /api/packing-items/{id} updates a packing item"""
        # Create first
        create_payload = {
            "customer_name": "TEST_UpdatePack",
            "article_name": "TEST_UpdateArticle",
            "quantity_production": 50,
            "status": "offen"
        }
        create_resp = requests.post(f"{BASE_URL}/api/packing-items", json=create_payload, headers=headers)
        assert create_resp.status_code == 200
        item_id = create_resp.json()["id"]
        
        # Update
        # Ohne `status`: den gibt es nicht ("verpackt"), und der Status einer
        # Lagerposition wechselt seit AUDIT.md #78 nur ueber ihre Aktionen - siehe
        # test_status_wechsel_nur_ueber_aktionen.py.
        update_payload = {
            "quantity_packed": 25,
            "pack_type": "palette",
        }
        update_resp = requests.put(f"{BASE_URL}/api/packing-items/{item_id}", json=update_payload, headers=headers)
        assert update_resp.status_code == 200
        updated = update_resp.json()
        assert updated["quantity_packed"] == 25
        assert updated["pack_type"] == "palette"
        print(f"PUT /api/packing-items/{item_id}: Updated successfully")
        
        # Verify with GET
        get_resp = requests.get(f"{BASE_URL}/api/packing-items/{item_id}", headers=headers)
        assert get_resp.status_code == 200
        fetched = get_resp.json()
        assert fetched["quantity_packed"] == 25
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/packing-items/{item_id}", headers=headers)
    
    def test_packing_items_status_filter(self, headers):
        """GET /api/packing-items?status=offen filters by status"""
        response = requests.get(f"{BASE_URL}/api/packing-items?status=offen", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        # All items should have status=offen
        for item in data:
            assert item["status"] == "offen"
        print(f"GET /api/packing-items?status=offen: {len(data)} items")


class TestRegisteredFreight(TestAuth):
    """Test Registered Freight (Angemeldete Fracht) API"""
    
    def test_get_registered_freight_returns_list(self, headers):
        """GET /api/registered-freight returns list"""
        response = requests.get(f"{BASE_URL}/api/registered-freight", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"GET /api/registered-freight: {len(data)} items")
    
    def test_create_freight(self, headers):
        """POST /api/registered-freight creates freight"""
        payload = {
            "carrier": "TEST_Raben",
            "customer_name": "TEST_FreightCustomer",
            "delivery_address": "Teststraße 1",
            "delivery_city": "München",
            "delivery_zip": "80331",
            "delivery_country": "Deutschland",
            "content_description": "Test Palette",
            "pack_type": "palette",
            "palette_width": 120,
            "palette_length": 80,
            "palette_height": 150,
            "weight_kg": 500,
            "status": "angemeldet"
        }
        response = requests.post(f"{BASE_URL}/api/registered-freight", json=payload, headers=headers)
        assert response.status_code == 200, f"Create failed: {response.text}"
        data = response.json()
        assert "id" in data
        assert data["carrier"] == "TEST_Raben"
        assert data["customer_name"] == "TEST_FreightCustomer"
        assert data["pack_type"] == "palette"
        assert data["weight_kg"] == 500
        assert data["status"] == "angemeldet"
        print(f"POST /api/registered-freight: Created {data['id']}")
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/registered-freight/{data['id']}", headers=headers)
    
    def test_update_freight_with_number_and_price(self, headers):
        """PUT /api/registered-freight/{id} updates freight (add freight_number, price)"""
        # Create first
        create_payload = {
            "carrier": "TEST_DPD",
            "customer_name": "TEST_UpdateFreight",
            "status": "angemeldet"
        }
        create_resp = requests.post(f"{BASE_URL}/api/registered-freight", json=create_payload, headers=headers)
        assert create_resp.status_code == 200
        freight_id = create_resp.json()["id"]
        
        # Update with freight number and price (after booking with carrier)
        update_payload = {
            "freight_number": "DE-1234567890",
            "price": 149.50,
            "status": "abgeholt"
        }
        update_resp = requests.put(f"{BASE_URL}/api/registered-freight/{freight_id}", json=update_payload, headers=headers)
        assert update_resp.status_code == 200
        updated = update_resp.json()
        assert updated["freight_number"] == "DE-1234567890"
        assert updated["price"] == 149.50
        assert updated["status"] == "abgeholt"
        print(f"PUT /api/registered-freight/{freight_id}: freight_number and price added")
        
        # Verify with GET
        get_resp = requests.get(f"{BASE_URL}/api/registered-freight/{freight_id}", headers=headers)
        assert get_resp.status_code == 200
        fetched = get_resp.json()
        assert fetched["freight_number"] == "DE-1234567890"
        assert fetched["price"] == 149.50
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/registered-freight/{freight_id}", headers=headers)
    
    def test_delete_freight(self, headers):
        """DELETE /api/registered-freight/{id} deletes freight"""
        # Create first
        create_payload = {"carrier": "TEST_Delete", "status": "angemeldet"}
        create_resp = requests.post(f"{BASE_URL}/api/registered-freight", json=create_payload, headers=headers)
        freight_id = create_resp.json()["id"]
        
        # Delete
        delete_resp = requests.delete(f"{BASE_URL}/api/registered-freight/{freight_id}", headers=headers)
        assert delete_resp.status_code == 200
        
        # Verify deleted
        get_resp = requests.get(f"{BASE_URL}/api/registered-freight/{freight_id}", headers=headers)
        assert get_resp.status_code == 404
        print(f"DELETE /api/registered-freight/{freight_id}: Deleted successfully")


class TestDeliveryNotes(TestAuth):
    """Test Delivery Notes (Lieferschein) API"""
    
    def test_get_delivery_notes_returns_list(self, headers):
        """GET /api/delivery-notes returns list with delivery_note_number"""
        response = requests.get(f"{BASE_URL}/api/delivery-notes", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        # Check structure of delivery notes
        for note in data:
            assert "delivery_note_number" in note
            assert note["delivery_note_number"].startswith("LS-")
        print(f"GET /api/delivery-notes: {len(data)} items")
        if data:
            print(f"  Sample: {data[0]['delivery_note_number']}")
    
    def test_create_delivery_note_auto_number(self, headers):
        """POST /api/delivery-notes creates delivery note with auto-generated LS-number"""
        payload = {
            "customer_name": "TEST_DeliveryCustomer",
            "recipient_name": "TEST_Recipient",
            "recipient_address": "Empfängerstraße 99",
            "recipient_city": "Berlin",
            "recipient_zip": "10115",
            "recipient_country": "Deutschland",
            "items": [
                {"position_number": 1, "article_name": "Test Artikel 1", "quantity": 10, "unit": "Stück"},
                {"position_number": 2, "article_name": "Test Artikel 2", "quantity": 5, "unit": "Stück"}
            ]
        }
        response = requests.post(f"{BASE_URL}/api/delivery-notes", json=payload, headers=headers)
        assert response.status_code == 200, f"Create failed: {response.text}"
        data = response.json()
        
        # Verify auto-generated number
        assert "id" in data
        assert "delivery_note_number" in data
        assert data["delivery_note_number"].startswith("LS-2026-") or data["delivery_note_number"].startswith("LS-2025-")
        assert len(data["delivery_note_number"]) == 13  # LS-YYYY-NNNNN format
        
        assert data["customer_name"] == "TEST_DeliveryCustomer"
        assert data["recipient_name"] == "TEST_Recipient"
        assert len(data["items"]) == 2
        print(f"POST /api/delivery-notes: Created {data['delivery_note_number']}")
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/delivery-notes/{data['id']}", headers=headers)
    
    def test_create_delivery_note_anonymous(self, headers):
        """POST /api/delivery-notes creates delivery note with anonymization"""
        payload = {
            "customer_name": "TEST_AnonCustomer",
            "recipient_name": "Endkunde",
            "recipient_city": "Hamburg",
            "is_anonymous": True,
            "anonymous_sender_name": "Alternativer Absender GmbH",
            "anonymous_sender_address": "Andere Straße 42",
            "anonymous_sender_zip": "20095",
            "anonymous_sender_city": "Hamburg",
            "anonymous_sender_country": "Deutschland",
            "items": [{"position_number": 1, "article_name": "Anon Artikel", "quantity": 1}]
        }
        response = requests.post(f"{BASE_URL}/api/delivery-notes", json=payload, headers=headers)
        assert response.status_code == 200
        data = response.json()
        
        assert data["is_anonymous"] is True
        assert data["anonymous_sender_name"] == "Alternativer Absender GmbH"
        print(f"POST /api/delivery-notes (anonymous): Created {data['delivery_note_number']}")
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/delivery-notes/{data['id']}", headers=headers)
    
    def test_get_delivery_note_pdf(self, headers):
        """GET /api/delivery-notes/{id}/pdf returns PDF"""
        # First create a delivery note
        payload = {
            "customer_name": "TEST_PDFCustomer",
            "recipient_name": "PDF Empfänger",
            "items": [{"position_number": 1, "article_name": "PDF Test", "quantity": 1}]
        }
        create_resp = requests.post(f"{BASE_URL}/api/delivery-notes", json=payload, headers=headers)
        assert create_resp.status_code == 200
        note_id = create_resp.json()["id"]
        note_number = create_resp.json()["delivery_note_number"]
        
        # Get PDF
        pdf_resp = requests.get(f"{BASE_URL}/api/delivery-notes/{note_id}/pdf", headers=headers)
        assert pdf_resp.status_code == 200
        assert pdf_resp.headers.get("content-type") == "application/pdf"
        assert len(pdf_resp.content) > 1000  # PDF should have content
        print(f"GET /api/delivery-notes/{note_id}/pdf: {len(pdf_resp.content)} bytes")
        
        # Verify status changed to 'gedruckt'
        get_resp = requests.get(f"{BASE_URL}/api/delivery-notes/{note_id}", headers=headers)
        assert get_resp.json()["status"] == "gedruckt"
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/delivery-notes/{note_id}", headers=headers)
    
    def test_update_delivery_note(self, headers):
        """PUT /api/delivery-notes/{id} updates delivery note"""
        # Create first
        create_payload = {
            "customer_name": "TEST_UpdateDelivery",
            "items": [{"position_number": 1, "article_name": "Original", "quantity": 1}]
        }
        create_resp = requests.post(f"{BASE_URL}/api/delivery-notes", json=create_payload, headers=headers)
        note_id = create_resp.json()["id"]
        
        # Update
        update_payload = {
            "recipient_name": "Neuer Empfänger",
            "notes": "Lieferhinweis: Vorsicht zerbrechlich",
            "status": "erstellt"
        }
        update_resp = requests.put(f"{BASE_URL}/api/delivery-notes/{note_id}", json=update_payload, headers=headers)
        assert update_resp.status_code == 200
        updated = update_resp.json()
        assert updated["recipient_name"] == "Neuer Empfänger"
        assert updated["notes"] == "Lieferhinweis: Vorsicht zerbrechlich"
        print(f"PUT /api/delivery-notes/{note_id}: Updated successfully")
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/delivery-notes/{note_id}", headers=headers)


class TestTransportCalculator(TestAuth):
    """Test Transport Calculator API"""
    
    def test_transport_providers_list(self, headers):
        """GET /api/transport-providers returns list"""
        response = requests.get(f"{BASE_URL}/api/transport-providers", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"GET /api/transport-providers: {len(data)} providers")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
