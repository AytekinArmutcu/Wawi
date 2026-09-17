"""
Test cases for Email Preview Fix - Issue: Preview doesn't show edited text with formatting
Tests the new POST /purchase-inquiries/{id}/email-preview endpoint that returns formatted HTML
with custom intro/closing while preserving styled positions (yellow stripe)
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestEmailPreviewWithCustomText:
    """Test email preview with custom text - verifies yellow stripe formatting is preserved"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Login and get auth token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        self.token = response.json()["access_token"]
        self.headers = {"Authorization": f"Bearer {self.token}"}
        self.inquiry_id = "993bc9ac-1e4e-4850-b784-7724535d8f68"
    
    def test_get_email_preview_default(self):
        """Test GET endpoint returns preview with yellow stripe formatting"""
        response = requests.get(
            f"{BASE_URL}/api/purchase-inquiries/{self.inquiry_id}/email-preview?language=de",
            headers=self.headers
        )
        assert response.status_code == 200
        data = response.json()
        
        # Verify HTML contains yellow stripe styling
        assert "border-left: 3px solid #f59e0b" in data["html"], "Yellow stripe styling missing"
        assert "Position 1" in data["html"], "Position 1 missing"
        assert data["language"] == "de"
    
    def test_post_email_preview_with_custom_text(self):
        """Test POST endpoint returns formatted preview with custom intro/closing"""
        custom_text = """**Sehr geehrte Damen und Herren,**

Dies ist ein TEST-Text.

anbei erhalten Sie unsere Anfrage EA-2026-00008:

Position 1
BEST-2026-00011

Bitte senden Sie uns Ihr Angebot.
Mit freundlichen Grüßen,
ENOL"""
        
        response = requests.post(
            f"{BASE_URL}/api/purchase-inquiries/{self.inquiry_id}/email-preview",
            headers=self.headers,
            json={
                "language": "de",
                "custom_text": custom_text
            }
        )
        assert response.status_code == 200
        data = response.json()
        
        # Verify HTML contains yellow stripe styling (positions are formatted)
        assert "border-left: 3px solid #f59e0b" in data["html"], "Yellow stripe styling missing in custom preview"
        
        # Verify custom intro is converted to HTML with bold
        assert "<strong>Sehr geehrte Damen und Herren,</strong>" in data["html"], "Bold intro not converted"
        assert "Dies ist ein TEST-Text." in data["html"], "Custom intro text missing"
        
        # Verify positions are still formatted with product details
        assert "Position 1" in data["html"], "Position 1 missing"
        assert "Updated Artikel" in data["html"] or "NEUW" in data["html"], "Product name missing"
    
    def test_post_email_preview_preserves_position_formatting(self):
        """Test that custom text doesn't break position formatting"""
        custom_text = """Hallo,

hier ist unsere Anfrage:

Position 1
Test

Danke!"""
        
        response = requests.post(
            f"{BASE_URL}/api/purchase-inquiries/{self.inquiry_id}/email-preview",
            headers=self.headers,
            json={
                "language": "de",
                "custom_text": custom_text
            }
        )
        assert response.status_code == 200
        data = response.json()
        
        # Verify positions are still formatted with yellow stripe
        assert "border-left: 3px solid #f59e0b" in data["html"], "Yellow stripe styling missing"
        
        # Verify custom intro is present
        assert "Hallo," in data["html"], "Custom intro missing"
    
    def test_post_email_preview_without_custom_text(self):
        """Test POST endpoint without custom_text returns default preview"""
        response = requests.post(
            f"{BASE_URL}/api/purchase-inquiries/{self.inquiry_id}/email-preview",
            headers=self.headers,
            json={
                "language": "de"
            }
        )
        assert response.status_code == 200
        data = response.json()
        
        # Verify default preview with yellow stripe
        assert "border-left: 3px solid #f59e0b" in data["html"], "Yellow stripe styling missing"
        assert "Sehr geehrte Damen und Herren," in data["html"], "Default greeting missing"
    
    def test_post_email_preview_with_filter(self):
        """Test POST endpoint with supplier filter"""
        response = requests.post(
            f"{BASE_URL}/api/purchase-inquiries/{self.inquiry_id}/email-preview",
            headers=self.headers,
            json={
                "language": "de",
                "filter_supplier_id": "some-supplier-id",
                "custom_text": "Test intro\n\nPosition 1\n\nBitte senden Sie uns Ihr Angebot."
            }
        )
        assert response.status_code == 200
        data = response.json()
        
        # Verify filter is returned
        assert data["filter_supplier_id"] == "some-supplier-id"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
