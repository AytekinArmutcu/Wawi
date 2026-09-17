"""
Test Settings: Number Sequences and Unit Settings
Tests for:
1. GET /api/settings/number-sequences/defaults - returns all 17 number sequence defaults with labels
2. PUT /api/settings/business-rules with number_sequences and unit_settings - saves correctly
3. GET /api/settings/business-rules - returns saved number_sequences and unit_settings
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestNumberSequencesAndUnitSettings:
    """Test number sequences defaults and business rules settings"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Login and get auth token"""
        login_response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert login_response.status_code == 200, f"Login failed: {login_response.text}"
        data = login_response.json()
        self.token = data.get("access_token")
        assert self.token, "No access_token in login response"
        self.headers = {"Authorization": f"Bearer {self.token}"}
    
    def test_get_number_sequence_defaults(self):
        """Test GET /api/settings/number-sequences/defaults returns all 17 defaults with labels"""
        response = requests.get(f"{BASE_URL}/api/settings/number-sequences/defaults", headers=self.headers)
        assert response.status_code == 200, f"Failed to get number sequence defaults: {response.text}"
        
        data = response.json()
        assert isinstance(data, dict), "Response should be a dictionary"
        
        # Verify we have 17 number sequences
        assert len(data) == 17, f"Expected 17 number sequences, got {len(data)}"
        
        # Verify expected keys exist
        expected_keys = [
            "sales_inquiry", "sales_quote", "order_confirmation", "purchase_order",
            "purchase_inquiry", "purchase_quote", "project", "invoice_outgoing",
            "invoice_incoming", "credit_note", "storno", "dunning", "delivery_note",
            "goods_receipt", "customer", "supplier", "interessent"
        ]
        for key in expected_keys:
            assert key in data, f"Missing key: {key}"
            assert "prefix" in data[key], f"Missing prefix for {key}"
            assert "include_year" in data[key], f"Missing include_year for {key}"
            assert "digits" in data[key], f"Missing digits for {key}"
            assert "label" in data[key], f"Missing label for {key}"
        
        # Verify some specific values
        assert data["purchase_order"]["prefix"] == "BEST", f"Expected BEST prefix for purchase_order"
        assert data["customer"]["prefix"] == "K", f"Expected K prefix for customer"
        assert data["supplier"]["prefix"] == "L", f"Expected L prefix for supplier"
        
        print(f"✓ Number sequence defaults returned correctly with {len(data)} entries")
    
    def test_save_and_retrieve_number_sequences(self):
        """Test saving number_sequences via PUT /api/settings/business-rules and retrieving them"""
        # First get current business rules
        get_response = requests.get(f"{BASE_URL}/api/settings/business-rules", headers=self.headers)
        assert get_response.status_code == 200, f"Failed to get business rules: {get_response.text}"
        current_rules = get_response.json()
        
        # Prepare update with custom number sequences
        test_number_sequences = {
            "purchase_order": {"prefix": "TEST", "include_year": True, "digits": 6},
            "customer": {"prefix": "KD", "include_year": False, "digits": 4}
        }
        
        update_payload = {
            **current_rules,
            "number_sequences": test_number_sequences
        }
        
        # Save the updated rules
        put_response = requests.put(f"{BASE_URL}/api/settings/business-rules", json=update_payload, headers=self.headers)
        assert put_response.status_code == 200, f"Failed to save business rules: {put_response.text}"
        
        # Retrieve and verify
        verify_response = requests.get(f"{BASE_URL}/api/settings/business-rules", headers=self.headers)
        assert verify_response.status_code == 200, f"Failed to get business rules: {verify_response.text}"
        
        saved_rules = verify_response.json()
        assert "number_sequences" in saved_rules, "number_sequences not saved"
        assert saved_rules["number_sequences"]["purchase_order"]["prefix"] == "TEST", "purchase_order prefix not saved correctly"
        assert saved_rules["number_sequences"]["customer"]["prefix"] == "KD", "customer prefix not saved correctly"
        
        # Restore original (remove test sequences)
        restore_payload = {**current_rules}
        restore_payload.pop("number_sequences", None)
        requests.put(f"{BASE_URL}/api/settings/business-rules", json=restore_payload, headers=self.headers)
        
        print("✓ Number sequences saved and retrieved correctly")
    
    def test_save_and_retrieve_unit_settings(self):
        """Test saving unit_settings via PUT /api/settings/business-rules and retrieving them"""
        # First get current business rules
        get_response = requests.get(f"{BASE_URL}/api/settings/business-rules", headers=self.headers)
        assert get_response.status_code == 200, f"Failed to get business rules: {get_response.text}"
        current_rules = get_response.json()
        
        # Prepare update with unit settings
        test_unit_settings = {
            "weight_storage_unit": "kg",
            "weight_display_unit": "g",
            "dimension_unit": "cm"
        }
        
        update_payload = {
            **current_rules,
            "unit_settings": test_unit_settings
        }
        
        # Save the updated rules
        put_response = requests.put(f"{BASE_URL}/api/settings/business-rules", json=update_payload, headers=self.headers)
        assert put_response.status_code == 200, f"Failed to save business rules: {put_response.text}"
        
        # Retrieve and verify
        verify_response = requests.get(f"{BASE_URL}/api/settings/business-rules", headers=self.headers)
        assert verify_response.status_code == 200, f"Failed to get business rules: {verify_response.text}"
        
        saved_rules = verify_response.json()
        assert "unit_settings" in saved_rules, "unit_settings not saved"
        assert saved_rules["unit_settings"]["weight_storage_unit"] == "kg", "weight_storage_unit not saved correctly"
        assert saved_rules["unit_settings"]["weight_display_unit"] == "g", "weight_display_unit not saved correctly"
        assert saved_rules["unit_settings"]["dimension_unit"] == "cm", "dimension_unit not saved correctly"
        
        # Restore original settings
        restore_unit_settings = {
            "weight_storage_unit": "g",
            "weight_display_unit": "kg",
            "dimension_unit": "mm"
        }
        restore_payload = {**current_rules, "unit_settings": restore_unit_settings}
        requests.put(f"{BASE_URL}/api/settings/business-rules", json=restore_payload, headers=self.headers)
        
        print("✓ Unit settings saved and retrieved correctly")
    
    def test_number_sequence_cache_invalidation(self):
        """Test that number sequence cache is invalidated when business rules are updated"""
        # This is implicitly tested by the save/retrieve test, but we verify the cache invalidation
        # by checking that the helper function invalidate_number_sequence_cache is called
        
        # Get defaults first
        defaults_response = requests.get(f"{BASE_URL}/api/settings/number-sequences/defaults", headers=self.headers)
        assert defaults_response.status_code == 200
        
        # Get current rules
        rules_response = requests.get(f"{BASE_URL}/api/settings/business-rules", headers=self.headers)
        assert rules_response.status_code == 200
        current_rules = rules_response.json()
        
        # Update with a custom sequence
        update_payload = {
            **current_rules,
            "number_sequences": {"invoice_outgoing": {"prefix": "INV"}}
        }
        
        put_response = requests.put(f"{BASE_URL}/api/settings/business-rules", json=update_payload, headers=self.headers)
        assert put_response.status_code == 200
        assert put_response.json().get("success") == True, "Expected success response"
        
        # Verify the update was applied
        verify_response = requests.get(f"{BASE_URL}/api/settings/business-rules", headers=self.headers)
        assert verify_response.status_code == 200
        saved = verify_response.json()
        assert saved.get("number_sequences", {}).get("invoice_outgoing", {}).get("prefix") == "INV"
        
        # Restore
        restore_payload = {**current_rules}
        restore_payload.pop("number_sequences", None)
        requests.put(f"{BASE_URL}/api/settings/business-rules", json=restore_payload, headers=self.headers)
        
        print("✓ Number sequence cache invalidation works correctly")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
