"""
Test transport_calculation_data persistence on SalesQuote
- Saving transport_calculation_data via PUT /api/sales-quotes/{id}
- Retrieving saved data via GET /api/sales-quotes/{id}
- Clearing data by setting to null
"""
import pytest
import requests
import os
from datetime import datetime

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')
if not BASE_URL:
    BASE_URL = "http://localhost:8001"

# Test quote ID provided for testing
TEST_QUOTE_ID = "ef29318e-794e-4bc3-817c-5a3be98543cb"


class TestTransportCalculationData:
    """Tests for transport_calculation_data field persistence on SalesQuote"""
    
    @pytest.fixture(scope="class")
    def auth_token(self):
        """Authenticate and get token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        return response.json()["access_token"]
    
    @pytest.fixture(scope="class")
    def headers(self, auth_token):
        """Get authenticated headers"""
        return {
            "Authorization": f"Bearer {auth_token}",
            "Content-Type": "application/json"
        }
    
    def test_01_quote_exists(self, headers):
        """Test that the test quote exists"""
        response = requests.get(f"{BASE_URL}/api/sales-quotes/{TEST_QUOTE_ID}", headers=headers)
        assert response.status_code == 200, f"Quote not found: {response.text}"
        quote = response.json()
        assert quote["id"] == TEST_QUOTE_ID
        print(f"Quote found: {quote['quote_number']}")
    
    def test_02_save_transport_calculation_data(self, headers):
        """Test saving transport_calculation_data to quote"""
        test_data = {
            "plz": "12",
            "combinations": [
                {
                    "label": "Alle Positionen",
                    "positionen": [1],
                    "gewicht_kg": 50.0,
                    "wert_eur": 500.0,
                    "isAll": True
                },
                {
                    "label": "Pos. 1",
                    "positionen": [1],
                    "gewicht_kg": 50.0,
                    "wert_eur": 500.0,
                    "isAll": False
                }
            ],
            "results": [
                {
                    "label": "Pos. 1",
                    "positionen": [1],
                    "dpd": {"base": 8.50, "addon": 0, "total": 8.50},
                    "ups": {"base": 9.00, "addon": 0, "total": 9.00},
                    "spedition_standard": {"base": 45.00, "addon": 0, "total": 45.00}
                }
            ],
            "calculated_at": datetime.now().isoformat()
        }
        
        response = requests.put(
            f"{BASE_URL}/api/sales-quotes/{TEST_QUOTE_ID}",
            headers=headers,
            json={"transport_calculation_data": test_data}
        )
        assert response.status_code == 200, f"Failed to save transport_calculation_data: {response.text}"
        print("Successfully saved transport_calculation_data")
        
        # Verify the data was saved
        get_response = requests.get(f"{BASE_URL}/api/sales-quotes/{TEST_QUOTE_ID}", headers=headers)
        assert get_response.status_code == 200
        quote = get_response.json()
        
        assert quote["transport_calculation_data"] is not None, "transport_calculation_data not saved"
        saved_data = quote["transport_calculation_data"]
        
        assert saved_data["plz"] == "12", f"PLZ mismatch: {saved_data.get('plz')}"
        assert len(saved_data["combinations"]) == 2, f"Combinations count mismatch"
        assert len(saved_data["results"]) == 1, f"Results count mismatch"
        assert "calculated_at" in saved_data, "calculated_at missing"
        
        print(f"Verified saved data - PLZ: {saved_data['plz']}, Combinations: {len(saved_data['combinations'])}, Results: {len(saved_data['results'])}")
    
    def test_03_retrieve_transport_calculation_data(self, headers):
        """Test that saved transport_calculation_data can be retrieved"""
        response = requests.get(f"{BASE_URL}/api/sales-quotes/{TEST_QUOTE_ID}", headers=headers)
        assert response.status_code == 200
        quote = response.json()
        
        assert quote["transport_calculation_data"] is not None, "transport_calculation_data missing on retrieval"
        data = quote["transport_calculation_data"]
        
        # Verify structure
        assert "plz" in data, "plz field missing"
        assert "combinations" in data, "combinations field missing"
        assert "results" in data, "results field missing"
        assert "calculated_at" in data, "calculated_at field missing"
        
        print(f"Retrieved transport_calculation_data successfully - PLZ: {data['plz']}")
    
    def test_04_clear_transport_calculation_data(self, headers):
        """Test clearing transport_calculation_data by setting to null"""
        response = requests.put(
            f"{BASE_URL}/api/sales-quotes/{TEST_QUOTE_ID}",
            headers=headers,
            json={"transport_calculation_data": None}
        )
        assert response.status_code == 200, f"Failed to clear transport_calculation_data: {response.text}"
        print("Successfully cleared transport_calculation_data")
        
        # Verify the data was cleared
        get_response = requests.get(f"{BASE_URL}/api/sales-quotes/{TEST_QUOTE_ID}", headers=headers)
        assert get_response.status_code == 200
        quote = get_response.json()
        
        assert quote["transport_calculation_data"] is None, f"transport_calculation_data not cleared, got: {quote.get('transport_calculation_data')}"
        print("Verified transport_calculation_data is null")
    
    def test_05_save_again_after_clear(self, headers):
        """Test that transport_calculation_data can be saved again after clearing"""
        test_data = {
            "plz": "80",
            "combinations": [
                {
                    "label": "Pos. 1",
                    "positionen": [1],
                    "gewicht_kg": 25.0,
                    "wert_eur": 250.0,
                    "isAll": False
                }
            ],
            "results": [
                {
                    "label": "Pos. 1",
                    "dpd": {"base": 5.50, "total": 5.50}
                }
            ],
            "calculated_at": datetime.now().isoformat()
        }
        
        response = requests.put(
            f"{BASE_URL}/api/sales-quotes/{TEST_QUOTE_ID}",
            headers=headers,
            json={"transport_calculation_data": test_data}
        )
        assert response.status_code == 200, f"Failed to save transport_calculation_data after clear: {response.text}"
        
        # Verify
        get_response = requests.get(f"{BASE_URL}/api/sales-quotes/{TEST_QUOTE_ID}", headers=headers)
        quote = get_response.json()
        
        assert quote["transport_calculation_data"] is not None
        assert quote["transport_calculation_data"]["plz"] == "80"
        print("Successfully saved transport_calculation_data after clearing")
    
    def test_06_cleanup_clear_data(self, headers):
        """Cleanup: Clear the test data"""
        response = requests.put(
            f"{BASE_URL}/api/sales-quotes/{TEST_QUOTE_ID}",
            headers=headers,
            json={"transport_calculation_data": None}
        )
        assert response.status_code == 200
        print("Cleanup: Cleared transport_calculation_data")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
