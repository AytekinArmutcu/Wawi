"""
Test anonymize delivery note feature when registering freight.
Tests the 'Lieferschein anonymisieren' checkbox functionality.
"""
import pytest
import requests
import os
from datetime import datetime

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')


class TestAnonymizeDeliveryNote:
    """Test cases for anonymous delivery note feature on freight registration"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get auth token for tests"""
        login_response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"), "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")}
        )
        assert login_response.status_code == 200, f"Login failed: {login_response.text}"
        self.token = login_response.json().get("access_token")
        self.headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json"
        }
        self.created_freight_ids = []
        self.created_delivery_note_ids = []
        yield
        # Cleanup
        for freight_id in self.created_freight_ids:
            try:
                requests.delete(f"{BASE_URL}/api/registered-freight/{freight_id}", headers=self.headers)
            except:
                pass
        for note_id in self.created_delivery_note_ids:
            try:
                requests.delete(f"{BASE_URL}/api/delivery-notes/{note_id}", headers=self.headers)
            except:
                pass

    # ========== TEST: Create freight with anonymize_delivery_note=true ==========
    def test_create_freight_with_anonymize_true_creates_anonymous_delivery_note(self):
        """POST /api/registered-freight with anonymize_delivery_note=true should create anonymous delivery note"""
        payload = {
            "carrier": "UPS",
            "pickup_date": "2026-01-15",
            "customer_name": "TEST_Geheimkunde AG",
            "delivery_address": "Geheimstr. 99",
            "delivery_city": "Geheimstadt",
            "delivery_zip": "99999",
            "delivery_country": "Deutschland",
            "content_description": "Geheime Waren für anonymen Test",
            "pack_type": "palette",
            "anonymize_delivery_note": True,
            "anonymous_sender_name": "Neutrale GmbH",
            "anonymous_sender_address": "Neutralstr. 1",
            "anonymous_sender_zip": "10000",
            "anonymous_sender_city": "Anonymstadt",
            "anonymous_sender_country": "Deutschland"
        }
        
        response = requests.post(f"{BASE_URL}/api/registered-freight", json=payload, headers=self.headers)
        assert response.status_code == 200, f"Failed to create freight: {response.text}"
        
        freight = response.json()
        self.created_freight_ids.append(freight["id"])
        
        # Verify freight was created
        assert freight["customer_name"] == "TEST_Geheimkunde AG"
        assert freight["carrier"] == "UPS"
        
        # Verify delivery_note_id was created
        assert "delivery_note_id" in freight, "delivery_note_id should be in freight response"
        assert freight["delivery_note_id"] is not None, "delivery_note_id should not be None"
        
        # Get the delivery note and verify it's anonymous
        note_id = freight["delivery_note_id"]
        self.created_delivery_note_ids.append(note_id)
        
        note_response = requests.get(f"{BASE_URL}/api/delivery-notes/{note_id}", headers=self.headers)
        assert note_response.status_code == 200, f"Failed to get delivery note: {note_response.text}"
        
        note = note_response.json()
        
        # Verify is_anonymous flag
        assert note.get("is_anonymous") == True, f"is_anonymous should be True, got {note.get('is_anonymous')}"
        
        # Verify anonymous sender fields are set
        assert note.get("anonymous_sender_name") == "Neutrale GmbH", f"Wrong anonymous_sender_name: {note.get('anonymous_sender_name')}"
        assert note.get("anonymous_sender_address") == "Neutralstr. 1", f"Wrong anonymous_sender_address: {note.get('anonymous_sender_address')}"
        assert note.get("anonymous_sender_zip") == "10000", f"Wrong anonymous_sender_zip: {note.get('anonymous_sender_zip')}"
        assert note.get("anonymous_sender_city") == "Anonymstadt", f"Wrong anonymous_sender_city: {note.get('anonymous_sender_city')}"
        assert note.get("anonymous_sender_country") == "Deutschland", f"Wrong anonymous_sender_country: {note.get('anonymous_sender_country')}"
        
        print(f"PASS: Anonymous delivery note created with id={note_id}, number={note.get('delivery_note_number')}")

    # ========== TEST: Create freight with anonymize_delivery_note=false ==========
    def test_create_freight_with_anonymize_false_creates_normal_delivery_note(self):
        """POST /api/registered-freight with anonymize_delivery_note=false should create normal delivery note"""
        payload = {
            "carrier": "DPD",
            "pickup_date": "2026-01-16",
            "customer_name": "TEST_Normal Kunde GmbH",
            "delivery_address": "Normalstr. 10",
            "delivery_city": "Normalstadt",
            "delivery_zip": "12345",
            "delivery_country": "Deutschland",
            "content_description": "Normale Waren Test",
            "pack_type": "paket",
            "anonymize_delivery_note": False
        }
        
        response = requests.post(f"{BASE_URL}/api/registered-freight", json=payload, headers=self.headers)
        assert response.status_code == 200, f"Failed to create freight: {response.text}"
        
        freight = response.json()
        self.created_freight_ids.append(freight["id"])
        
        # Verify delivery_note_id was created
        assert freight.get("delivery_note_id") is not None, "delivery_note_id should be created"
        
        note_id = freight["delivery_note_id"]
        self.created_delivery_note_ids.append(note_id)
        
        note_response = requests.get(f"{BASE_URL}/api/delivery-notes/{note_id}", headers=self.headers)
        assert note_response.status_code == 200
        
        note = note_response.json()
        
        # Verify is_anonymous is False
        assert note.get("is_anonymous") == False, f"is_anonymous should be False, got {note.get('is_anonymous')}"
        
        # Verify anonymous sender fields are NOT set
        assert note.get("anonymous_sender_name") is None, f"anonymous_sender_name should be None for normal note"
        
        print(f"PASS: Normal delivery note created with is_anonymous=False")

    # ========== TEST: Create freight without anonymize field (default) ==========
    def test_create_freight_without_anonymize_field_defaults_to_false(self):
        """POST /api/registered-freight without anonymize_delivery_note field should default to normal note"""
        payload = {
            "carrier": "Raben",
            "pickup_date": "2026-01-17",
            "customer_name": "TEST_Default Kunde",
            "delivery_address": "Defaultstr. 1",
            "delivery_city": "Berlin",
            "delivery_zip": "10115",
            "content_description": "Default test"
        }
        
        response = requests.post(f"{BASE_URL}/api/registered-freight", json=payload, headers=self.headers)
        assert response.status_code == 200
        
        freight = response.json()
        self.created_freight_ids.append(freight["id"])
        
        note_id = freight.get("delivery_note_id")
        if note_id:
            self.created_delivery_note_ids.append(note_id)
            note_response = requests.get(f"{BASE_URL}/api/delivery-notes/{note_id}", headers=self.headers)
            note = note_response.json()
            assert note.get("is_anonymous") == False, "Default should be is_anonymous=False"
            print("PASS: Default delivery note has is_anonymous=False")

    # ========== TEST: Anonymous delivery note PDF uses alternative sender ==========
    def test_anonymous_delivery_note_pdf_generation(self):
        """Anonymous delivery note PDF should be generated without errors"""
        # Create anonymous freight
        payload = {
            "carrier": "Hellmann",
            "customer_name": "TEST_PDF Test AG",
            "delivery_address": "PDFstr. 1",
            "delivery_city": "PDFstadt",
            "delivery_zip": "55555",
            "content_description": "PDF Test Waren",
            "anonymize_delivery_note": True,
            "anonymous_sender_name": "PDF Neutral GmbH",
            "anonymous_sender_address": "Neutral Allee 5",
            "anonymous_sender_zip": "44444",
            "anonymous_sender_city": "Neutralburg"
        }
        
        response = requests.post(f"{BASE_URL}/api/registered-freight", json=payload, headers=self.headers)
        assert response.status_code == 200
        
        freight = response.json()
        self.created_freight_ids.append(freight["id"])
        
        note_id = freight.get("delivery_note_id")
        assert note_id, "No delivery_note_id in freight"
        self.created_delivery_note_ids.append(note_id)
        
        # Try to generate PDF
        pdf_response = requests.get(f"{BASE_URL}/api/delivery-notes/{note_id}/pdf", headers=self.headers)
        assert pdf_response.status_code == 200, f"PDF generation failed: {pdf_response.status_code}"
        assert pdf_response.headers.get("content-type") == "application/pdf", "Response should be PDF"
        assert len(pdf_response.content) > 1000, "PDF content should be substantial"
        
        print(f"PASS: Anonymous delivery note PDF generated successfully ({len(pdf_response.content)} bytes)")

    # ========== TEST: Verify existing anonymous freight data in DB (from main agent context) ==========
    def test_existing_anonymous_freight_in_db(self):
        """Verify UPS/Geheimkunde AG freight has anonymous delivery note LS-2026-00010"""
        # Get all freights
        response = requests.get(f"{BASE_URL}/api/registered-freight", headers=self.headers)
        assert response.status_code == 200
        
        freights = response.json()
        
        # Find UPS/Geheimkunde AG freight
        ups_freight = None
        for f in freights:
            if f.get("carrier") == "UPS" and "Geheimkunde" in (f.get("customer_name") or ""):
                ups_freight = f
                break
        
        if ups_freight:
            print(f"Found UPS/Geheimkunde freight: id={ups_freight['id']}, delivery_note_id={ups_freight.get('delivery_note_id')}")
            
            note_id = ups_freight.get("delivery_note_id")
            if note_id:
                note_response = requests.get(f"{BASE_URL}/api/delivery-notes/{note_id}", headers=self.headers)
                if note_response.status_code == 200:
                    note = note_response.json()
                    print(f"Delivery note: number={note.get('delivery_note_number')}, is_anonymous={note.get('is_anonymous')}")
                    print(f"Anonymous sender: {note.get('anonymous_sender_name')}")
                    assert note.get("is_anonymous") == True, "UPS/Geheimkunde delivery note should be anonymous"
                    print("PASS: Existing UPS/Geheimkunde AG freight has anonymous delivery note")
                else:
                    pytest.skip("Could not fetch delivery note for UPS freight")
            else:
                pytest.skip("UPS/Geheimkunde freight has no delivery_note_id")
        else:
            # This is fine - the freight might have different name
            print("INFO: No UPS/Geheimkunde freight found, testing with new freight instead")
            pytest.skip("No UPS/Geheimkunde freight in DB - main agent context might differ")

    # ========== TEST: Verify DPD/Test Kunde GmbH has normal delivery note ==========
    def test_existing_normal_freight_in_db(self):
        """Verify DPD/Test Kunde GmbH freight has normal (non-anonymous) delivery note"""
        response = requests.get(f"{BASE_URL}/api/registered-freight", headers=self.headers)
        assert response.status_code == 200
        
        freights = response.json()
        
        # Find DPD/Test Kunde GmbH freight
        dpd_freight = None
        for f in freights:
            if f.get("carrier") == "DPD" and "Test Kunde" in (f.get("customer_name") or ""):
                dpd_freight = f
                break
        
        if dpd_freight:
            print(f"Found DPD/Test Kunde freight: id={dpd_freight['id']}, delivery_note_id={dpd_freight.get('delivery_note_id')}")
            
            note_id = dpd_freight.get("delivery_note_id")
            if note_id:
                note_response = requests.get(f"{BASE_URL}/api/delivery-notes/{note_id}", headers=self.headers)
                if note_response.status_code == 200:
                    note = note_response.json()
                    print(f"Delivery note: number={note.get('delivery_note_number')}, is_anonymous={note.get('is_anonymous')}")
                    assert note.get("is_anonymous") == False, "DPD/Test Kunde delivery note should NOT be anonymous"
                    print("PASS: Existing DPD/Test Kunde GmbH freight has normal delivery note")
        else:
            pytest.skip("No DPD/Test Kunde freight in DB")

    # ========== TEST: Partial anonymous sender data ==========
    def test_create_anonymous_freight_with_partial_sender_data(self):
        """Anonymous freight with only name (no address) should still work"""
        payload = {
            "carrier": "PM Logistics",
            "customer_name": "TEST_Partial Anon Kunde",
            "delivery_address": "Partialstr. 1",
            "delivery_city": "Partialstadt",
            "delivery_zip": "33333",
            "content_description": "Partial anon test",
            "anonymize_delivery_note": True,
            "anonymous_sender_name": "Nur Name GmbH"
            # No other anonymous sender fields
        }
        
        response = requests.post(f"{BASE_URL}/api/registered-freight", json=payload, headers=self.headers)
        assert response.status_code == 200
        
        freight = response.json()
        self.created_freight_ids.append(freight["id"])
        
        note_id = freight.get("delivery_note_id")
        if note_id:
            self.created_delivery_note_ids.append(note_id)
            note_response = requests.get(f"{BASE_URL}/api/delivery-notes/{note_id}", headers=self.headers)
            note = note_response.json()
            
            assert note.get("is_anonymous") == True, "Should be anonymous even with partial data"
            assert note.get("anonymous_sender_name") == "Nur Name GmbH"
            print("PASS: Partial anonymous sender data accepted")

    # ========== TEST: anonymize=true but empty sender fields ==========
    def test_create_anonymous_freight_with_empty_sender_fields(self):
        """Anonymous freight with empty sender fields should still set is_anonymous=true"""
        payload = {
            "carrier": "Paul Weidlich",
            "customer_name": "TEST_Empty Anon Kunde",
            "delivery_address": "Emptystr. 1",
            "delivery_city": "Emptystadt",
            "delivery_zip": "22222",
            "content_description": "Empty anon test",
            "anonymize_delivery_note": True
            # No anonymous sender fields at all
        }
        
        response = requests.post(f"{BASE_URL}/api/registered-freight", json=payload, headers=self.headers)
        assert response.status_code == 200
        
        freight = response.json()
        self.created_freight_ids.append(freight["id"])
        
        note_id = freight.get("delivery_note_id")
        if note_id:
            self.created_delivery_note_ids.append(note_id)
            note_response = requests.get(f"{BASE_URL}/api/delivery-notes/{note_id}", headers=self.headers)
            note = note_response.json()
            
            assert note.get("is_anonymous") == True, "is_anonymous should be True even without sender data"
            print("PASS: Empty anonymous sender fields still marks note as anonymous")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
