"""
Test Purchase Inquiry Email Modal - Position & RPT Selection Feature
Tests for the new email modal with position multi-select and individual RPT-info checkboxes (Option A)
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test purchase inquiries:
# EA-2026-00009: Has 2 positions with RPT infos from multiple suppliers
# EA-2026-00011: Has 2 positions but no RPT infos

# EA-2026-00009 details:
INQUIRY_WITH_RPT = "be525818-3aae-42f8-ac92-ad18127af848"
INQUIRY_WITH_RPT_ITEMS = [
    "f559f25b-0667-4861-8cbe-59a848828228",  # Position 1 - Headerbeutel (2 RPT infos)
    "dfae950b-bfb7-41b1-8603-7f57f5ae40ce"   # Position 2 - Banderole (2 RPT infos)
]

# EA-2026-00011 details:
INQUIRY_NO_RPT = "a4eceb5d-69fd-4e45-bd57-19f18bbf5022"
INQUIRY_NO_RPT_ITEMS = [
    "4353e7c1-abc0-4ca2-a208-b656c9cfdbdf",  # Position 1 - Flachbeutel
    "7a599f5a-e476-4f10-aecd-4b7456bd578c"   # Position 2 - Headerbeutel
]


@pytest.fixture(scope="module")
def auth_token():
    """Get authentication token"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
    })
    if response.status_code == 200:
        return response.json().get("access_token")
    pytest.skip("Authentication failed - skipping tests")


@pytest.fixture
def api_client(auth_token):
    """Authenticated requests session"""
    session = requests.Session()
    session.headers.update({
        "Content-Type": "application/json",
        "Authorization": f"Bearer {auth_token}"
    })
    return session


class TestEmailPreviewWithSelections:
    """Tests for POST /api/purchase-inquiries/{id}/email-preview with selected_item_ids and rpt_selections"""
    
    def test_email_preview_with_all_items_selected(self, api_client):
        """Test preview with all items selected and all RPT infos included"""
        response = api_client.post(
            f"{BASE_URL}/api/purchase-inquiries/{INQUIRY_WITH_RPT}/email-preview",
            json={
                "language": "de",
                "selected_item_ids": INQUIRY_WITH_RPT_ITEMS,
                "rpt_selections": {
                    INQUIRY_WITH_RPT_ITEMS[0]: [0, 1],  # Both RPT infos for Position 1
                    INQUIRY_WITH_RPT_ITEMS[1]: [0, 1]   # Both RPT infos for Position 2
                }
            }
        )
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert "subject" in data
        assert "positions_html" in data
        assert data["language"] == "de"
        
        # Verify both positions are in the preview
        html = data["positions_html"]
        assert "Position 1" in html
        assert "Position 2" in html
        assert "Headerbeutel" in html
        assert "Banderole" in html
        print("PASS: All items selected - both positions shown")
    
    def test_email_preview_with_single_item_selected(self, api_client):
        """Test preview with only one item selected"""
        response = api_client.post(
            f"{BASE_URL}/api/purchase-inquiries/{INQUIRY_WITH_RPT}/email-preview",
            json={
                "language": "de",
                "selected_item_ids": [INQUIRY_WITH_RPT_ITEMS[0]],  # Only Position 1
                "rpt_selections": {
                    INQUIRY_WITH_RPT_ITEMS[0]: [0, 1]
                }
            }
        )
        assert response.status_code == 200
        data = response.json()
        
        html = data["positions_html"]
        assert "Position 1" in html
        assert "Headerbeutel" in html
        assert "Position 2" not in html or "Banderole" not in html
        print("PASS: Single item selected - only Position 1 shown")
    
    def test_email_preview_with_partial_rpt_selection(self, api_client):
        """Test preview with only some RPT infos selected"""
        response = api_client.post(
            f"{BASE_URL}/api/purchase-inquiries/{INQUIRY_WITH_RPT}/email-preview",
            json={
                "language": "de",
                "selected_item_ids": [INQUIRY_WITH_RPT_ITEMS[0]],
                "rpt_selections": {
                    INQUIRY_WITH_RPT_ITEMS[0]: [0]  # Only first RPT info (Nordic Packaging AB)
                }
            }
        )
        assert response.status_code == 200
        data = response.json()
        
        html = data["positions_html"]
        # Should include the first RPT info
        assert "BEST-2026-00005" in html or "20.000" in html  # Nordic Packaging order
        # Should NOT include second RPT info
        assert "BEST-2026-00003" not in html or "10.000" not in html  # Folienfabrik order
        print("PASS: Partial RPT selection - only selected RPT info shown")
    
    def test_email_preview_with_no_rpt_selections(self, api_client):
        """Test preview with item selected but no RPT infos selected"""
        response = api_client.post(
            f"{BASE_URL}/api/purchase-inquiries/{INQUIRY_WITH_RPT}/email-preview",
            json={
                "language": "de",
                "selected_item_ids": [INQUIRY_WITH_RPT_ITEMS[0]],
                "rpt_selections": {
                    INQUIRY_WITH_RPT_ITEMS[0]: []  # No RPT infos selected
                }
            }
        )
        assert response.status_code == 200
        data = response.json()
        
        html = data["positions_html"]
        # Position should be shown but without RPT info
        assert "Position 1" in html
        assert "Headerbeutel" in html
        # RPT info line should not be present
        assert "BEST-2026" not in html
        print("PASS: No RPT selection - position shown without RPT info")
    
    def test_email_preview_with_no_items_selected(self, api_client):
        """Test preview with no items selected"""
        response = api_client.post(
            f"{BASE_URL}/api/purchase-inquiries/{INQUIRY_WITH_RPT}/email-preview",
            json={
                "language": "de",
                "selected_item_ids": [],
                "rpt_selections": {}
            }
        )
        assert response.status_code == 200
        data = response.json()
        
        html = data["positions_html"]
        # No positions should be shown
        assert "Position 1" not in html and "Position 2" not in html
        print("PASS: No items selected - empty preview")
    
    def test_email_preview_inquiry_without_rpt_infos(self, api_client):
        """Test preview for inquiry without any RPT infos (EA-2026-00011)"""
        response = api_client.post(
            f"{BASE_URL}/api/purchase-inquiries/{INQUIRY_NO_RPT}/email-preview",
            json={
                "language": "de",
                "selected_item_ids": INQUIRY_NO_RPT_ITEMS,
                "rpt_selections": {}
            }
        )
        assert response.status_code == 200
        data = response.json()
        
        html = data["positions_html"]
        assert "Position 1" in html
        assert "Position 2" in html
        # No RPT info lines should be present
        assert "BEST-" not in html
        print("PASS: Inquiry without RPT infos - positions shown without RPT info")
    
    def test_email_preview_language_change(self, api_client):
        """Test preview updates with language change"""
        # German
        response_de = api_client.post(
            f"{BASE_URL}/api/purchase-inquiries/{INQUIRY_WITH_RPT}/email-preview",
            json={
                "language": "de",
                "selected_item_ids": INQUIRY_WITH_RPT_ITEMS,
                "rpt_selections": {}
            }
        )
        assert response_de.status_code == 200
        
        # English
        response_en = api_client.post(
            f"{BASE_URL}/api/purchase-inquiries/{INQUIRY_WITH_RPT}/email-preview",
            json={
                "language": "en",
                "selected_item_ids": INQUIRY_WITH_RPT_ITEMS,
                "rpt_selections": {}
            }
        )
        assert response_en.status_code == 200
        assert response_en.json()["language"] == "en"
        print("PASS: Language change works correctly")


class TestEmailPreviewRptInfoContent:
    """Tests for RPT info content display (order_number, date, quantity, price, supplier_name)"""
    
    def test_rpt_info_displays_all_fields(self, api_client):
        """Test that RPT info checkbox displays all required fields"""
        response = api_client.post(
            f"{BASE_URL}/api/purchase-inquiries/{INQUIRY_WITH_RPT}/email-preview",
            json={
                "language": "de",
                "selected_item_ids": [INQUIRY_WITH_RPT_ITEMS[0]],
                "rpt_selections": {
                    INQUIRY_WITH_RPT_ITEMS[0]: [0]  # First RPT info
                }
            }
        )
        assert response.status_code == 200
        html = response.json()["positions_html"]
        
        # The RPT info should contain: order_number, date, quantity, price
        # From the sales inquiry data: BEST-2026-00005, 06.03.2026, 20000, 30.00 €/1000
        assert "BEST-2026-00005" in html
        assert "06.03.2026" in html
        assert "20.000" in html or "20,000" in html  # German number format
        assert "30" in html and "€/1000" in html
        print("PASS: RPT info displays all fields (order_number, date, quantity, price)")


class TestSendEmailWithSelections:
    """Tests for POST /api/purchase-inquiries/{id}/send-email with selections"""
    
    def test_send_email_accepts_selection_parameters(self, api_client):
        """Test that send-email endpoint accepts selected_item_ids and rpt_selections"""
        # Note: This won't actually send email without valid recipient, but tests parameter acceptance
        response = api_client.post(
            f"{BASE_URL}/api/purchase-inquiries/{INQUIRY_WITH_RPT}/send-email",
            # Ohne Empfaenger (400 vor jedem Versand). Bis 2026-09-28 stand hier
            # test@example.com - mit gesetztem RESEND_API_KEY ging das raus.
            json={
                "language": "de",
                "selected_item_ids": [INQUIRY_WITH_RPT_ITEMS[0]],
                "rpt_selections": {
                    INQUIRY_WITH_RPT_ITEMS[0]: [0]
                }
            }
        )
        # Should not return 422 (validation error) - 400/500 might occur due to RESEND_API_KEY
        assert response.status_code != 422
        print(f"PASS: send-email accepts selection parameters (status: {response.status_code})")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
