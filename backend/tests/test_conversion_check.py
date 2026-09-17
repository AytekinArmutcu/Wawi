"""
Test suite for re-conversion warning feature endpoints
Tests the check-conversions API for Sales Inquiry, Sales Quote, and Purchase Inquiry
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

@pytest.fixture(scope="module")
def auth_token():
    """Get authentication token"""
    response = requests.post(
        f"{BASE_URL}/api/auth/login",
        json={"email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"), "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")}
    )
    assert response.status_code == 200, f"Login failed: {response.text}"
    return response.json()["access_token"]

@pytest.fixture
def headers(auth_token):
    """Headers with auth token"""
    return {"Authorization": f"Bearer {auth_token}", "Content-Type": "application/json"}


class TestCheckConversionsEndpoint:
    """Tests for GET /api/check-conversions/{source_type}/{source_id}"""
    
    # Known test data from main agent context:
    # Sales inquiry c0f0e4bf-f90c-4332-aa8d-45da5ca0e697 -> converted to purchase inquiry EA-2026-00001 and 2 sales quotes
    # Sales quote 248d08a3-5529-4e03-a9e2-1dc775766b8e -> converted to purchase order BEST-2026-00001
    
    def test_sales_inquiry_with_conversions(self, headers):
        """Test sales inquiry that has been converted to purchase inquiry and quotes"""
        inquiry_id = "c0f0e4bf-f90c-4332-aa8d-45da5ca0e697"
        response = requests.get(
            f"{BASE_URL}/api/check-conversions/sales_inquiry/{inquiry_id}",
            headers=headers
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert "existing" in data
        assert "has_conversions" in data
        assert data["has_conversions"] == True
        
        # Verify existing conversions
        existing = data["existing"]
        assert len(existing) >= 2  # At least purchase inquiry + sales quote
        
        # Verify conversion types are present
        types_found = {e["type"] for e in existing}
        assert "purchase_inquiry" in types_found, "Should have purchase_inquiry conversion"
        assert "sales_quote" in types_found, "Should have sales_quote conversion"
        
        # Verify each conversion has required fields
        for conv in existing:
            assert "type" in conv
            assert "label" in conv
            assert "number" in conv
            assert "id" in conv
            assert conv["number"] is not None  # Should have a document number
    
    def test_sales_quote_with_conversions(self, headers):
        """Test sales quote that has been converted to purchase order"""
        quote_id = "248d08a3-5529-4e03-a9e2-1dc775766b8e"
        response = requests.get(
            f"{BASE_URL}/api/check-conversions/sales_quote/{quote_id}",
            headers=headers
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["has_conversions"] == True
        existing = data["existing"]
        assert len(existing) >= 1
        
        # Should have purchase order conversion
        po_conversions = [e for e in existing if e["type"] == "purchase_order"]
        assert len(po_conversions) >= 1, "Should have purchase_order conversion"
        assert po_conversions[0]["label"] == "Bestellung"
        assert po_conversions[0]["number"].startswith("BEST-")
    
    def test_purchase_inquiry_with_conversions(self, headers):
        """Test purchase inquiry that has quotes created from its linked sales inquiry"""
        # This purchase inquiry was created from sales inquiry c0f0e4bf-f90c-4332-aa8d-45da5ca0e697
        purchase_inquiry_id = "9bf38fd6-9cb0-4642-843d-d17a6898c8f4"
        response = requests.get(
            f"{BASE_URL}/api/check-conversions/purchase_inquiry/{purchase_inquiry_id}",
            headers=headers
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["has_conversions"] == True
        existing = data["existing"]
        
        # All conversions should be sales quotes
        for conv in existing:
            assert conv["type"] == "sales_quote"
            assert conv["label"] == "Angebot"
            assert conv["number"].startswith("ANG-")
    
    def test_document_without_conversions(self, headers):
        """Test document with no conversions returns empty results"""
        # Use a non-existent ID
        fake_id = "non-existent-document-id-12345"
        response = requests.get(
            f"{BASE_URL}/api/check-conversions/sales_inquiry/{fake_id}",
            headers=headers
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["has_conversions"] == False
        assert data["existing"] == []
    
    def test_endpoint_requires_authentication(self):
        """Test endpoint returns 401 or 403 without auth token"""
        inquiry_id = "c0f0e4bf-f90c-4332-aa8d-45da5ca0e697"
        response = requests.get(
            f"{BASE_URL}/api/check-conversions/sales_inquiry/{inquiry_id}"
        )
        
        assert response.status_code in [401, 403], "Endpoint should require authentication"
    
    def test_response_structure_consistency(self, headers):
        """Test all source types return consistent response structure"""
        test_cases = [
            ("sales_inquiry", "c0f0e4bf-f90c-4332-aa8d-45da5ca0e697"),
            ("sales_quote", "248d08a3-5529-4e03-a9e2-1dc775766b8e"),
            ("purchase_inquiry", "9bf38fd6-9cb0-4642-843d-d17a6898c8f4"),
        ]
        
        for source_type, source_id in test_cases:
            response = requests.get(
                f"{BASE_URL}/api/check-conversions/{source_type}/{source_id}",
                headers=headers
            )
            
            assert response.status_code == 200, f"Failed for {source_type}"
            data = response.json()
            
            # Verify structure
            assert isinstance(data, dict)
            assert "existing" in data
            assert "has_conversions" in data
            assert isinstance(data["existing"], list)
            assert isinstance(data["has_conversions"], bool)
