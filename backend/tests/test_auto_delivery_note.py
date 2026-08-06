"""
Test auto-creation of delivery notes when registering freight
Tests the Business Central integration feature: Lieferschein auto-generation
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
TEST_EMAIL = os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de")
TEST_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
@pytest.fixture(scope="module")
def auth_token():
    """Get authentication token"""
    response = requests.post(
        f"{BASE_URL}/api/auth/login",
        json={"email": TEST_EMAIL, "password": TEST_PASSWORD}
    )
    assert response.status_code == 200, f"Login failed: {response.text}"
    return response.json().get("access_token")


@pytest.fixture
def auth_headers(auth_token):
    """Return headers with auth token"""
    return {"Authorization": f"Bearer {auth_token}", "Content-Type": "application/json"}


class TestAutoDeliveryNoteCreation:
    """Tests for auto delivery note creation when registering freight"""
    
    def test_create_freight_with_packing_items_auto_creates_delivery_note(self, auth_headers):
        """POST /api/registered-freight with packing_item_ids should auto-create delivery note"""
        # First get an available packing item
        items_response = requests.get(f"{BASE_URL}/api/packing-items", headers=auth_headers)
        assert items_response.status_code == 200
        packing_items = items_response.json()
        
        # Find an 'offen' or 'verpackt' item to use
        available_item = next(
            (item for item in packing_items if item.get('status') in ['offen', 'verpackt']),
            None
        )
        
        # Create test freight with packing item
        freight_data = {
            "carrier": "UPS",
            "pickup_date": "2026-03-25T00:00:00",
            "delivery_address": "Industriestr. 42",
            "delivery_city": "München",
            "delivery_zip": "80331",
            "delivery_country": "Deutschland",
            "content_description": "Test Auto Delivery Note",
            "pack_type": "palette",
            "weight_kg": 150.0,
            "customer_name": "Auto Test GmbH",
            "order_number": "TEST-AUTO-001",
            "packing_item_ids": [available_item['id']] if available_item else [],
        }
        
        response = requests.post(f"{BASE_URL}/api/registered-freight", json=freight_data, headers=auth_headers)
        assert response.status_code == 200, f"Failed to create freight: {response.text}"
        
        freight = response.json()
        
        # CRITICAL: Verify delivery_note_id is present in response
        assert "delivery_note_id" in freight, "delivery_note_id field missing from response"
        assert freight["delivery_note_id"] is not None, "delivery_note_id should not be None when freight is created"
        
        # Verify delivery note exists
        note_id = freight["delivery_note_id"]
        note_response = requests.get(f"{BASE_URL}/api/delivery-notes/{note_id}", headers=auth_headers)
        assert note_response.status_code == 200, f"Auto-created delivery note not found: {note_response.text}"
        
        delivery_note = note_response.json()
        
        # Verify delivery note has correct fields
        assert delivery_note["customer_name"] == "Auto Test GmbH", "customer_name should match freight"
        assert delivery_note["recipient_name"] == "Auto Test GmbH", "recipient_name should be freight customer_name"
        assert delivery_note["recipient_address"] == "Industriestr. 42", "recipient_address should match freight delivery_address"
        assert delivery_note["recipient_city"] == "München", "recipient_city should match freight"
        assert delivery_note["recipient_zip"] == "80331", "recipient_zip should match freight"
        
        # Cleanup - delete freight (delivery note cleanup left for now)
        requests.delete(f"{BASE_URL}/api/registered-freight/{freight['id']}", headers=auth_headers)
        
        print(f"✓ Auto-created delivery note: {delivery_note['delivery_note_number']}")
        return freight["id"], note_id
    
    def test_create_freight_without_packing_items_still_creates_delivery_note(self, auth_headers):
        """POST /api/registered-freight without packing_item_ids should still create delivery note using content_description"""
        freight_data = {
            "carrier": "DHL",
            "pickup_date": "2026-03-26T00:00:00",
            "delivery_address": "Bahnhofstr. 100",
            "delivery_city": "Hamburg",
            "delivery_zip": "20095",
            "delivery_country": "Deutschland",
            "content_description": "Spezialverpackung 50 Stk.",  # This should become a delivery note item
            "pack_type": "paket",
            "weight_kg": 25.0,
            "customer_name": "Test ohne Packliste",
            "order_number": "TEST-NOPACKING-001",
            "packing_item_ids": [],  # Empty - no packing items
        }
        
        response = requests.post(f"{BASE_URL}/api/registered-freight", json=freight_data, headers=auth_headers)
        assert response.status_code == 200, f"Failed to create freight: {response.text}"
        
        freight = response.json()
        
        # Verify delivery_note_id is present
        assert freight.get("delivery_note_id") is not None, "delivery_note_id should be created even without packing items"
        
        # Verify delivery note content
        note_response = requests.get(f"{BASE_URL}/api/delivery-notes/{freight['delivery_note_id']}", headers=auth_headers)
        assert note_response.status_code == 200
        
        note = note_response.json()
        
        # Should have fallback item from content_description
        assert len(note["items"]) >= 1, "Delivery note should have at least 1 item from content_description"
        assert note["items"][0]["article_name"] == "Spezialverpackung 50 Stk.", "Item article_name should be content_description"
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/registered-freight/{freight['id']}", headers=auth_headers)
        
        print(f"✓ Delivery note created without packing items: {note['delivery_note_number']}")
    
    def test_delivery_note_has_correct_ls_number_format(self, auth_headers):
        """Auto-created delivery note should have LS-2026-XXXXX number format"""
        freight_data = {
            "carrier": "Hellmann",
            "delivery_address": "Teststr. 1",
            "delivery_city": "Frankfurt",
            "delivery_zip": "60311",
            "content_description": "LS Number Format Test",
            "customer_name": "LS Format Test",
            "packing_item_ids": [],
        }
        
        response = requests.post(f"{BASE_URL}/api/registered-freight", json=freight_data, headers=auth_headers)
        assert response.status_code == 200
        
        freight = response.json()
        note_id = freight.get("delivery_note_id")
        assert note_id, "delivery_note_id should exist"
        
        note_response = requests.get(f"{BASE_URL}/api/delivery-notes/{note_id}", headers=auth_headers)
        note = note_response.json()
        
        # Verify LS-2026-XXXXX format
        ls_number = note["delivery_note_number"]
        assert ls_number.startswith("LS-2026-"), f"Delivery note number should start with LS-2026-, got: {ls_number}"
        assert len(ls_number) == 13, f"Delivery note number should be 13 chars (LS-2026-XXXXX), got {len(ls_number)}: {ls_number}"
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/registered-freight/{freight['id']}", headers=auth_headers)
        
        print(f"✓ LS number format correct: {ls_number}")
    
    def test_delivery_note_status_is_erstellt(self, auth_headers):
        """Auto-created delivery note should have status 'erstellt'"""
        freight_data = {
            "carrier": "Raben",
            "delivery_address": "Werkstr. 5",
            "delivery_city": "Stuttgart",
            "delivery_zip": "70173",
            "content_description": "Status Test",
            "customer_name": "Status Test GmbH",
            "packing_item_ids": [],
        }
        
        response = requests.post(f"{BASE_URL}/api/registered-freight", json=freight_data, headers=auth_headers)
        assert response.status_code == 200
        
        freight = response.json()
        note_id = freight.get("delivery_note_id")
        
        note_response = requests.get(f"{BASE_URL}/api/delivery-notes/{note_id}", headers=auth_headers)
        note = note_response.json()
        
        assert note["status"] == "erstellt", f"Auto-created delivery note status should be 'erstellt', got: {note['status']}"
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/registered-freight/{freight['id']}", headers=auth_headers)
        
        print(f"✓ Delivery note status is 'erstellt'")
    
    def test_delivery_note_notes_field_contains_auto_created_text(self, auth_headers):
        """Auto-created delivery note notes field should contain 'Automatisch erstellt aus Fracht'"""
        freight_data = {
            "carrier": "PM Logistics",
            "delivery_address": "Logistikweg 10",
            "delivery_city": "Köln",
            "delivery_zip": "50667",
            "content_description": "Notes Field Test",
            "customer_name": "Notes Test",
            "packing_item_ids": [],
        }
        
        response = requests.post(f"{BASE_URL}/api/registered-freight", json=freight_data, headers=auth_headers)
        assert response.status_code == 200
        
        freight = response.json()
        note_response = requests.get(f"{BASE_URL}/api/delivery-notes/{freight['delivery_note_id']}", headers=auth_headers)
        note = note_response.json()
        
        assert "Automatisch erstellt aus Fracht" in note.get("notes", ""), \
            f"Notes should contain 'Automatisch erstellt aus Fracht', got: {note.get('notes')}"
        assert "PM Logistics" in note.get("notes", ""), \
            f"Notes should contain carrier name, got: {note.get('notes')}"
        
        # Cleanup
        requests.delete(f"{BASE_URL}/api/registered-freight/{freight['id']}", headers=auth_headers)
        
        print(f"✓ Notes field contains auto-created text with carrier")


class TestDeliveryNotePDF:
    """Tests for delivery note PDF generation"""
    
    def test_get_delivery_note_pdf_for_auto_created_note(self, auth_headers):
        """GET /api/delivery-notes/{id}/pdf should return valid PDF for auto-created note"""
        # Get existing auto-created delivery note
        notes_response = requests.get(f"{BASE_URL}/api/delivery-notes", headers=auth_headers)
        assert notes_response.status_code == 200
        
        notes = notes_response.json()
        auto_note = next(
            (n for n in notes if "Automatisch erstellt aus Fracht" in (n.get("notes") or "")),
            None
        )
        
        if not auto_note:
            # Create one if none exists
            freight_data = {
                "carrier": "DPD",
                "delivery_address": "PDF Test Str. 1",
                "delivery_city": "Berlin",
                "delivery_zip": "10117",
                "content_description": "PDF Test",
                "customer_name": "PDF Test GmbH",
                "packing_item_ids": [],
            }
            freight_response = requests.post(f"{BASE_URL}/api/registered-freight", json=freight_data, headers=auth_headers)
            freight = freight_response.json()
            auto_note = {"id": freight.get("delivery_note_id")}
        
        # Get PDF
        pdf_response = requests.get(
            f"{BASE_URL}/api/delivery-notes/{auto_note['id']}/pdf",
            headers=auth_headers
        )
        
        assert pdf_response.status_code == 200, f"PDF generation failed: {pdf_response.text}"
        assert pdf_response.headers.get("Content-Type") == "application/pdf", \
            f"Content-Type should be application/pdf, got: {pdf_response.headers.get('Content-Type')}"
        
        # Check PDF magic bytes
        content = pdf_response.content
        assert content[:4] == b'%PDF', "Response should be valid PDF (start with %PDF)"
        assert len(content) > 1000, f"PDF should have reasonable size, got {len(content)} bytes"
        
        print(f"✓ PDF generated successfully, size: {len(content)} bytes")


class TestExistingDeliveryNoteData:
    """Tests to verify existing auto-created delivery note data"""
    
    def test_existing_freight_has_delivery_note_id(self, auth_headers):
        """Verify existing freight cb248fc1-... has delivery_note_id"""
        freight_id = "cb248fc1-66b8-4cfc-b897-9c698d30c2ee"
        
        response = requests.get(f"{BASE_URL}/api/registered-freight/{freight_id}", headers=auth_headers)
        
        if response.status_code == 404:
            pytest.skip("Test freight not found in database")
        
        assert response.status_code == 200
        freight = response.json()
        
        assert freight.get("delivery_note_id") == "fb23864f-dc80-4817-82f5-75d6bf25b125", \
            f"Expected delivery_note_id fb23864f-..., got: {freight.get('delivery_note_id')}"
        
        print(f"✓ Existing freight has correct delivery_note_id")
    
    def test_existing_auto_note_ls_2026_00004(self, auth_headers):
        """Verify existing auto-created delivery note LS-2026-00004"""
        note_id = "fb23864f-dc80-4817-82f5-75d6bf25b125"
        
        response = requests.get(f"{BASE_URL}/api/delivery-notes/{note_id}", headers=auth_headers)
        
        if response.status_code == 404:
            pytest.skip("Test delivery note not found in database")
        
        assert response.status_code == 200
        note = response.json()
        
        # Verify all expected fields
        assert note["delivery_note_number"] == "LS-2026-00004"
        assert note["customer_name"] == "Test Kunde GmbH"
        assert note["recipient_name"] == "Test Kunde GmbH"
        assert note["recipient_address"] == "Hauptstr. 1"
        assert note["recipient_city"] == "Berlin"
        assert note["recipient_zip"] == "10115"
        assert note["status"] == "erstellt"
        assert "Automatisch erstellt aus Fracht" in note.get("notes", "")
        assert len(note["items"]) >= 1
        assert note["items"][0]["article_name"] == "Headerbeutel 250x300"
        assert note["items"][0]["quantity"] == 5000
        
        print(f"✓ Existing auto-created delivery note verified: {note['delivery_note_number']}")
    
    def test_freight_without_delivery_note_id(self, auth_headers):
        """Verify some freights exist without delivery_note_id (older data)"""
        response = requests.get(f"{BASE_URL}/api/registered-freight", headers=auth_headers)
        assert response.status_code == 200
        
        freights = response.json()
        freights_without_note = [f for f in freights if not f.get("delivery_note_id")]
        
        # Should have at least 1 freight without delivery_note_id (older data)
        assert len(freights_without_note) >= 1, \
            "Expected at least 1 freight without delivery_note_id (older data before feature)"
        
        print(f"✓ Found {len(freights_without_note)} freight(s) without delivery_note_id (older data)")


class TestDeliveryNotesListAPI:
    """Tests for delivery notes list API"""
    
    def test_get_delivery_notes_returns_auto_created(self, auth_headers):
        """GET /api/delivery-notes should return auto-created notes"""
        response = requests.get(f"{BASE_URL}/api/delivery-notes", headers=auth_headers)
        assert response.status_code == 200
        
        notes = response.json()
        
        # Find auto-created notes
        auto_notes = [n for n in notes if "Automatisch erstellt aus Fracht" in (n.get("notes") or "")]
        
        assert len(auto_notes) >= 1, "Should have at least 1 auto-created delivery note"
        
        # Verify auto-created notes have required fields
        for note in auto_notes:
            assert note.get("delivery_note_number", "").startswith("LS-"), \
                f"Auto note should have LS-number, got: {note.get('delivery_note_number')}"
            assert note.get("status") in ["erstellt", "gedruckt"], \
                f"Auto note should have valid status, got: {note.get('status')}"
        
        print(f"✓ Found {len(auto_notes)} auto-created delivery note(s) in list")
