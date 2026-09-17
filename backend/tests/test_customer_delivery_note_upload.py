"""
Test Customer Delivery Note Upload Feature
Tests:
1. POST /api/registered-freight with skip_auto_delivery_note=true does NOT auto-create delivery note
2. POST /api/registered-freight/{id}/upload-delivery-note accepts PDF upload and sets has_customer_delivery_note=true
3. Uploaded delivery note replaces any existing customer_delivery_note on same freight
4. GET /api/registered-freight/{id}/documents/{doc_id}/download returns the uploaded file
"""
import pytest
import requests
import os
import io

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')


class TestCustomerDeliveryNoteUpload:
    """Tests for customer delivery note upload feature"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup: Login and get auth token"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        
        # Login
        login_response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert login_response.status_code == 200, f"Login failed: {login_response.text}"
        token = login_response.json().get("access_token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        
        yield
        
        # Cleanup: Delete test freight if created
        if hasattr(self, 'test_freight_id'):
            try:
                self.session.delete(f"{BASE_URL}/api/registered-freight/{self.test_freight_id}")
            except:
                pass
    
    def test_create_freight_with_skip_auto_delivery_note_true(self):
        """Test that skip_auto_delivery_note=true prevents auto-creation of delivery note"""
        # Create freight with skip_auto_delivery_note=true
        payload = {
            "carrier": "Raben",
            "customer_name": "TEST_Skip_Auto_DN_Customer",
            "delivery_address": "Test Street 123",
            "delivery_city": "Berlin",
            "delivery_zip": "10115",
            "delivery_country": "Deutschland",
            "content_description": "Test content for skip auto DN",
            "pack_type": "palette",
            "weight_kg": 50,
            "skip_auto_delivery_note": True
        }
        
        response = self.session.post(f"{BASE_URL}/api/registered-freight", json=payload)
        assert response.status_code == 200, f"Create freight failed: {response.text}"
        
        freight = response.json()
        self.test_freight_id = freight.get("id")
        
        # Verify delivery_note_id is None (no auto-created delivery note)
        assert freight.get("delivery_note_id") is None, f"Expected no delivery_note_id when skip_auto_delivery_note=true, got: {freight.get('delivery_note_id')}"
        print(f"PASS: Freight created with skip_auto_delivery_note=true, no delivery_note_id")
    
    def test_create_freight_without_skip_auto_delivery_note(self):
        """Test that without skip_auto_delivery_note, delivery note IS auto-created"""
        # Create freight without skip_auto_delivery_note (default behavior)
        payload = {
            "carrier": "Hellmann",
            "customer_name": "TEST_Auto_DN_Customer",
            "delivery_address": "Auto Street 456",
            "delivery_city": "Munich",
            "delivery_zip": "80331",
            "delivery_country": "Deutschland",
            "content_description": "Test content for auto DN",
            "pack_type": "palette",
            "weight_kg": 30,
            "skip_auto_delivery_note": False
        }
        
        response = self.session.post(f"{BASE_URL}/api/registered-freight", json=payload)
        assert response.status_code == 200, f"Create freight failed: {response.text}"
        
        freight = response.json()
        self.test_freight_id = freight.get("id")
        
        # Verify delivery_note_id is set (auto-created delivery note)
        assert freight.get("delivery_note_id") is not None, f"Expected delivery_note_id when skip_auto_delivery_note=false"
        print(f"PASS: Freight created with auto delivery note: {freight.get('delivery_note_id')}")
    
    def test_upload_customer_delivery_note(self):
        """Test uploading a customer delivery note PDF"""
        # First create freight with skip_auto_delivery_note=true
        payload = {
            "carrier": "PM Logistics",
            "customer_name": "TEST_Upload_DN_Customer",
            "delivery_address": "Upload Street 789",
            "delivery_city": "Hamburg",
            "delivery_zip": "20095",
            "delivery_country": "Deutschland",
            "content_description": "Test content for upload",
            "pack_type": "palette",
            "weight_kg": 40,
            "skip_auto_delivery_note": True
        }
        
        response = self.session.post(f"{BASE_URL}/api/registered-freight", json=payload)
        assert response.status_code == 200, f"Create freight failed: {response.text}"
        
        freight = response.json()
        self.test_freight_id = freight.get("id")
        
        # Create a mock PDF file
        pdf_content = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"
        files = {
            'file': ('test_lieferschein.pdf', io.BytesIO(pdf_content), 'application/pdf')
        }
        data = {'doc_type': 'customer_delivery_note'}
        
        # Remove Content-Type header for multipart upload
        headers = {"Authorization": self.session.headers.get("Authorization")}
        
        upload_response = requests.post(
            f"{BASE_URL}/api/registered-freight/{self.test_freight_id}/upload-delivery-note",
            files=files,
            data=data,
            headers=headers
        )
        
        assert upload_response.status_code == 200, f"Upload failed: {upload_response.text}"
        upload_result = upload_response.json()
        assert "document" in upload_result, "Expected document in response"
        assert upload_result["document"]["doc_type"] == "customer_delivery_note"
        print(f"PASS: Customer delivery note uploaded successfully")
        
        # Verify freight now has has_customer_delivery_note=true
        get_response = self.session.get(f"{BASE_URL}/api/registered-freight/{self.test_freight_id}")
        assert get_response.status_code == 200
        updated_freight = get_response.json()
        assert updated_freight.get("has_customer_delivery_note") == True, f"Expected has_customer_delivery_note=true, got: {updated_freight.get('has_customer_delivery_note')}"
        print(f"PASS: Freight has_customer_delivery_note flag set to true")
        
        return upload_result["document"]["id"]
    
    def test_upload_replaces_existing_customer_delivery_note(self):
        """Test that uploading a new customer delivery note replaces the existing one"""
        # First create freight and upload initial delivery note
        payload = {
            "carrier": "Paul Weidlich",
            "customer_name": "TEST_Replace_DN_Customer",
            "delivery_address": "Replace Street 101",
            "delivery_city": "Frankfurt",
            "delivery_zip": "60311",
            "delivery_country": "Deutschland",
            "content_description": "Test content for replace",
            "pack_type": "palette",
            "weight_kg": 60,
            "skip_auto_delivery_note": True
        }
        
        response = self.session.post(f"{BASE_URL}/api/registered-freight", json=payload)
        assert response.status_code == 200
        freight = response.json()
        self.test_freight_id = freight.get("id")
        
        # Upload first delivery note
        pdf_content_1 = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Version 1 >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"
        files_1 = {'file': ('first_lieferschein.pdf', io.BytesIO(pdf_content_1), 'application/pdf')}
        headers = {"Authorization": self.session.headers.get("Authorization")}
        
        upload_1 = requests.post(
            f"{BASE_URL}/api/registered-freight/{self.test_freight_id}/upload-delivery-note",
            files=files_1,
            data={'doc_type': 'customer_delivery_note'},
            headers=headers
        )
        assert upload_1.status_code == 200
        first_doc_id = upload_1.json()["document"]["id"]
        print(f"First delivery note uploaded: {first_doc_id}")
        
        # Upload second delivery note (should replace first)
        pdf_content_2 = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Version 2 >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"
        files_2 = {'file': ('second_lieferschein.pdf', io.BytesIO(pdf_content_2), 'application/pdf')}
        
        upload_2 = requests.post(
            f"{BASE_URL}/api/registered-freight/{self.test_freight_id}/upload-delivery-note",
            files=files_2,
            data={'doc_type': 'customer_delivery_note'},
            headers=headers
        )
        assert upload_2.status_code == 200
        second_doc_id = upload_2.json()["document"]["id"]
        print(f"Second delivery note uploaded: {second_doc_id}")
        
        # Verify only one customer_delivery_note document exists
        get_response = self.session.get(f"{BASE_URL}/api/registered-freight/{self.test_freight_id}")
        assert get_response.status_code == 200
        updated_freight = get_response.json()
        
        customer_dn_docs = [d for d in updated_freight.get("documents", []) if d.get("doc_type") == "customer_delivery_note"]
        assert len(customer_dn_docs) == 1, f"Expected 1 customer_delivery_note document, got: {len(customer_dn_docs)}"
        assert customer_dn_docs[0]["id"] == second_doc_id, "Expected second document to be the current one"
        print(f"PASS: Second delivery note replaced the first one")
    
    def test_download_uploaded_delivery_note(self):
        """Test downloading the uploaded customer delivery note"""
        # Create freight and upload delivery note
        payload = {
            "carrier": "Raben",
            "customer_name": "TEST_Download_DN_Customer",
            "delivery_address": "Download Street 202",
            "delivery_city": "Cologne",
            "delivery_zip": "50667",
            "delivery_country": "Deutschland",
            "content_description": "Test content for download",
            "pack_type": "palette",
            "weight_kg": 35,
            "skip_auto_delivery_note": True
        }
        
        response = self.session.post(f"{BASE_URL}/api/registered-freight", json=payload)
        assert response.status_code == 200
        freight = response.json()
        self.test_freight_id = freight.get("id")
        
        # Upload delivery note
        pdf_content = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"
        files = {'file': ('download_test.pdf', io.BytesIO(pdf_content), 'application/pdf')}
        headers = {"Authorization": self.session.headers.get("Authorization")}
        
        upload_response = requests.post(
            f"{BASE_URL}/api/registered-freight/{self.test_freight_id}/upload-delivery-note",
            files=files,
            data={'doc_type': 'customer_delivery_note'},
            headers=headers
        )
        assert upload_response.status_code == 200
        doc_id = upload_response.json()["document"]["id"]
        
        # Download the document
        download_response = self.session.get(
            f"{BASE_URL}/api/registered-freight/{self.test_freight_id}/documents/{doc_id}/download"
        )
        assert download_response.status_code == 200, f"Download failed: {download_response.text}"
        assert len(download_response.content) > 0, "Downloaded file is empty"
        print(f"PASS: Downloaded delivery note successfully, size: {len(download_response.content)} bytes")
    
    def test_freight_has_customer_delivery_note_field_in_model(self):
        """Test that has_customer_delivery_note field exists in freight response"""
        # Create freight
        payload = {
            "carrier": "Hellmann",
            "customer_name": "TEST_Field_Check_Customer",
            "delivery_address": "Field Street 303",
            "delivery_city": "Stuttgart",
            "delivery_zip": "70173",
            "delivery_country": "Deutschland",
            "content_description": "Test content for field check",
            "pack_type": "palette",
            "weight_kg": 25,
            "skip_auto_delivery_note": True
        }
        
        response = self.session.post(f"{BASE_URL}/api/registered-freight", json=payload)
        assert response.status_code == 200
        freight = response.json()
        self.test_freight_id = freight.get("id")
        
        # Check has_customer_delivery_note field exists and is False initially
        assert "has_customer_delivery_note" in freight, "has_customer_delivery_note field missing from response"
        assert freight["has_customer_delivery_note"] == False, f"Expected has_customer_delivery_note=False initially, got: {freight['has_customer_delivery_note']}"
        print(f"PASS: has_customer_delivery_note field exists and is False initially")
    
    def test_skip_auto_delivery_note_field_in_create_payload(self):
        """Test that skip_auto_delivery_note field is accepted in create payload"""
        # Test with skip_auto_delivery_note=true
        payload_skip = {
            "carrier": "DPD",
            "customer_name": "TEST_Skip_Field_Customer",
            "delivery_address": "Skip Street 404",
            "delivery_city": "Dusseldorf",
            "delivery_zip": "40213",
            "delivery_country": "Deutschland",
            "content_description": "Test skip field",
            "pack_type": "paket",
            "weight_kg": 5,
            "skip_auto_delivery_note": True
        }
        
        response = self.session.post(f"{BASE_URL}/api/registered-freight", json=payload_skip)
        assert response.status_code == 200, f"Create with skip_auto_delivery_note=true failed: {response.text}"
        freight = response.json()
        self.test_freight_id = freight.get("id")
        
        # Verify no delivery note was created
        assert freight.get("delivery_note_id") is None
        print(f"PASS: skip_auto_delivery_note=true accepted and no delivery note created")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
