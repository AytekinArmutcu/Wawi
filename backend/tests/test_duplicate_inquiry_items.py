"""
Test suite for Sales Inquiry Duplicate Item Detection Bug Fix
============================================================
Bug: Duplicate sales inquiry positions could be created when importing items from RPT (Nachbestellung/Purchase Order)
Fix: Backend now deduplicates items on CREATE and UPDATE using:
  1. Property fingerprint hash matching
  2. variant_id matching
  3. article_id + variant_name matching
  
When duplicates are found, rpt_infos are merged instead of creating new positions.
"""

import pytest
import requests
import os
import uuid

from _testdaten import Testdaten, sitzung

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestDuplicateInquiryItems:
    """Test suite for duplicate item detection in sales inquiries"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup - get auth token and test customer"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        
        # Login
        login_response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        if login_response.status_code != 200:
            pytest.skip("Authentication failed - skipping tests")
        
        token = login_response.json().get("access_token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        
        # Get or create test customer
        customers_response = self.session.get(f"{BASE_URL}/api/customers")
        if customers_response.status_code == 200 and customers_response.json():
            self.customer_id = customers_response.json()[0]["id"]
        else:
            pytest.skip("No customers available for testing")
        
        yield
        
        # Cleanup: Delete test inquiries
        if hasattr(self, 'created_inquiries'):
            for inq_id in self.created_inquiries:
                try:
                    self.session.delete(f"{BASE_URL}/api/sales-inquiries/{inq_id}")
                except:
                    pass
    
    def test_duplicate_items_same_article_variant_deduplicated_on_create(self):
        """
        Test: Two identical items (same article_id + variant_id) should be deduplicated on CREATE
        Expected: Only one item should exist, rpt_infos should be merged
        """
        self.created_inquiries = []
        
        # Create inquiry with duplicate items
        test_article_id = f"TEST_ART_{uuid.uuid4().hex[:8]}"
        test_variant_id = f"TEST_VAR_{uuid.uuid4().hex[:8]}"
        
        inquiry_data = {
            "customer_id": self.customer_id,
            "notes": "TEST: Duplicate item detection test",
            "items": [
                {
                    "position_number": 1,
                    "article_id": test_article_id,
                    "article_name": "Test Article",
                    "variant_id": test_variant_id,
                    "variant_name": "Variante A",
                    "quantity": 10000,
                    "material": "HDPE",
                    "material_thickness": 50,
                    "rpt_infos": [{"order_number": "RPT-001", "date": "2026-01-01", "quantity": 5000}]
                },
                {
                    "position_number": 2,
                    "article_id": test_article_id,
                    "article_name": "Test Article",
                    "variant_id": test_variant_id,
                    "variant_name": "Variante A",
                    "quantity": 10000,
                    "material": "HDPE",
                    "material_thickness": 50,
                    "rpt_infos": [{"order_number": "RPT-002", "date": "2026-01-02", "quantity": 8000}]
                }
            ]
        }
        
        response = self.session.post(f"{BASE_URL}/api/sales-inquiries", json=inquiry_data)
        assert response.status_code == 200, f"Failed to create inquiry: {response.text}"
        
        created = response.json()
        self.created_inquiries.append(created["id"])
        
        # Verify deduplication: Should have only 1 item
        items = created.get("items", [])
        assert len(items) == 1, f"Expected 1 item after deduplication, got {len(items)}"
        
        # Verify rpt_infos were merged
        merged_rpt = items[0].get("rpt_infos", [])
        assert len(merged_rpt) == 2, f"Expected 2 merged rpt_infos, got {len(merged_rpt)}"
        
        order_numbers = [r.get("order_number") for r in merged_rpt]
        assert "RPT-001" in order_numbers, "RPT-001 missing from merged rpt_infos"
        assert "RPT-002" in order_numbers, "RPT-002 missing from merged rpt_infos"
        
        print(f"SUCCESS: Duplicate items deduplicated on CREATE - 1 item with 2 merged rpt_infos")
    
    def test_duplicate_items_deduplicated_on_update(self):
        """
        Test: Duplicate items should also be deduplicated on UPDATE
        """
        self.created_inquiries = []
        
        # Create inquiry with single item
        test_article_id = f"TEST_ART_{uuid.uuid4().hex[:8]}"
        
        inquiry_data = {
            "customer_id": self.customer_id,
            "notes": "TEST: Update deduplication test",
            "items": [
                {
                    "position_number": 1,
                    "article_id": test_article_id,
                    "article_name": "Test Article",
                    "variant_name": "Standard",
                    "quantity": 10000,
                    "material": "LDPE"
                }
            ]
        }
        
        response = self.session.post(f"{BASE_URL}/api/sales-inquiries", json=inquiry_data)
        assert response.status_code == 200, f"Failed to create inquiry: {response.text}"
        
        created = response.json()
        inquiry_id = created["id"]
        self.created_inquiries.append(inquiry_id)
        
        # Update with duplicate items
        update_data = {
            "customer_id": self.customer_id,
            "notes": "TEST: Updated with duplicates",
            "items": [
                {
                    "position_number": 1,
                    "article_id": test_article_id,
                    "article_name": "Test Article",
                    "variant_name": "Standard",
                    "quantity": 10000,
                    "material": "LDPE",
                    "rpt_infos": [{"order_number": "RPT-100", "date": "2026-01-10"}]
                },
                {
                    "position_number": 2,
                    "article_id": test_article_id,
                    "article_name": "Test Article",
                    "variant_name": "Standard",
                    "quantity": 10000,
                    "material": "LDPE",
                    "rpt_infos": [{"order_number": "RPT-200", "date": "2026-01-20"}]
                }
            ]
        }
        
        response = self.session.put(f"{BASE_URL}/api/sales-inquiries/{inquiry_id}", json=update_data)
        assert response.status_code == 200, f"Failed to update inquiry: {response.text}"
        
        updated = response.json()
        items = updated.get("items", [])
        
        # Should have only 1 item after deduplication on update
        assert len(items) == 1, f"Expected 1 item after deduplication on UPDATE, got {len(items)}"
        
        # Verify rpt_infos merged
        merged_rpt = items[0].get("rpt_infos", [])
        assert len(merged_rpt) == 2, f"Expected 2 merged rpt_infos on UPDATE"
        
        print(f"SUCCESS: Duplicate items deduplicated on UPDATE")
    
    def test_different_articles_not_deduplicated(self):
        """
        Test: Items with DIFFERENT article_id should NOT be deduplicated
        """
        self.created_inquiries = []
        
        inquiry_data = {
            "customer_id": self.customer_id,
            "notes": "TEST: Different articles should not merge",
            "items": [
                {
                    "position_number": 1,
                    "article_id": f"TEST_ART_A_{uuid.uuid4().hex[:8]}",
                    "article_name": "Article A",
                    "quantity": 10000,
                    "material": "HDPE",
                    "material_thickness": 50
                },
                {
                    "position_number": 2,
                    "article_id": f"TEST_ART_B_{uuid.uuid4().hex[:8]}",
                    "article_name": "Article B",
                    "quantity": 10000,
                    "material": "HDPE",
                    "material_thickness": 50
                }
            ]
        }
        
        response = self.session.post(f"{BASE_URL}/api/sales-inquiries", json=inquiry_data)
        assert response.status_code == 200, f"Failed to create inquiry: {response.text}"
        
        created = response.json()
        self.created_inquiries.append(created["id"])
        
        items = created.get("items", [])
        assert len(items) == 2, f"Expected 2 items (different articles), got {len(items)}"
        
        print(f"SUCCESS: Different articles kept as separate items")
    
    def test_same_article_different_variant_not_deduplicated(self):
        """
        Test: Same article, different variant should NOT be deduplicated.

        Bis 2026-09-28 unterschieden sich die Positionen nur im variant_name.
        Der zaehlt fuer die Serverregel nicht (helpers/inquiries._is_same_item:
        Produkt plus Varianten-ID, Variantennummer oder Eigenschafts-
        Fingerabdruck, bitgenau im Frontend gespiegelt, CLAUDE.md §5.2). Eine
        andere Variante unterscheidet sich in ihren Eigenschaften - hier den Massen.
        """
        self.created_inquiries = []
        
        test_article_id = f"TEST_ART_{uuid.uuid4().hex[:8]}"
        
        inquiry_data = {
            "customer_id": self.customer_id,
            "notes": "TEST: Same article, different variants",
            "items": [
                {
                    "position_number": 1,
                    "article_id": test_article_id,
                    "article_name": "Multi-Variant Article",
                    "variant_name": "Variante Klein",
                    "quantity": 10000,
                    "material": "HDPE",
                    "width": 100, "length": 200
                },
                {
                    "position_number": 2,
                    "article_id": test_article_id,
                    "article_name": "Multi-Variant Article",
                    "variant_name": "Variante Gross",
                    "quantity": 20000,
                    "material": "HDPE",
                    "width": 200, "length": 300
                }
            ]
        }
        
        response = self.session.post(f"{BASE_URL}/api/sales-inquiries", json=inquiry_data)
        assert response.status_code == 200, f"Failed to create inquiry: {response.text}"
        
        created = response.json()
        self.created_inquiries.append(created["id"])
        
        items = created.get("items", [])
        assert len(items) == 2, f"Expected 2 items (different variants), got {len(items)}"
        
        # variant_name leitet der Server aus der Variante ab - ohne variant_id
        # bleibt er leer. Unterschieden werden die Positionen an den Massen.
        assert sorted(float(item.get("width")) for item in items) == [100.0, 200.0]
        
        print(f"SUCCESS: Same article with different variants kept as separate items")
    
    def test_normalize_none_vs_null_properties(self):
        """
        Test: Items with 'none' vs null properties should be considered duplicates
        Frontend sends 'none', backend might have null - should be normalized
        """
        self.created_inquiries = []
        
        test_article_id = f"TEST_ART_{uuid.uuid4().hex[:8]}"
        
        inquiry_data = {
            "customer_id": self.customer_id,
            "notes": "TEST: none vs null normalization",
            "items": [
                {
                    "position_number": 1,
                    "article_id": test_article_id,
                    "article_name": "Test Article",
                    "variant_name": "Standard",
                    "quantity": 10000,
                    "material": "HDPE",
                    "material_finish": None,  # null
                    "die_cut_type": None,
                    "rpt_infos": [{"order_number": "RPT-A"}]
                },
                {
                    "position_number": 2,
                    "article_id": test_article_id,
                    "article_name": "Test Article",
                    "variant_name": "Standard",
                    "quantity": 10000,
                    "material": "HDPE",
                    "material_finish": "none",  # string 'none'
                    "die_cut_type": "none",
                    "rpt_infos": [{"order_number": "RPT-B"}]
                }
            ]
        }
        
        response = self.session.post(f"{BASE_URL}/api/sales-inquiries", json=inquiry_data)
        assert response.status_code == 200, f"Failed to create inquiry: {response.text}"
        
        created = response.json()
        self.created_inquiries.append(created["id"])
        
        items = created.get("items", [])
        # These should be deduplicated because null and 'none' normalize to same value
        assert len(items) == 1, f"Expected 1 item (none/null normalized), got {len(items)}"
        
        # Verify rpt_infos merged
        merged_rpt = items[0].get("rpt_infos", [])
        assert len(merged_rpt) == 2, f"Expected 2 merged rpt_infos"
        
        print(f"SUCCESS: null vs 'none' properties correctly normalized and deduplicated")
    
    def test_property_fingerprint_deduplication(self):
        """
        Test: Items with identical property fingerprints (all specs match) should be deduplicated
        even without matching variant_id.

        Bis 2026-09-28 ohne article_id - das ist heute ein Pflichtfeld (422),
        und verschiedene Produkte gelten nie als Dublette. material_finish ist
        mit dem Legacy-Cleanup entfallen.
        """
        self.created_inquiries = []
        test_article_id = f"TEST_ART_{uuid.uuid4().hex[:8]}"
        
        inquiry_data = {
            "customer_id": self.customer_id,
            "notes": "TEST: Property fingerprint deduplication",
            "items": [
                {
                    "position_number": 1,
                    "article_id": test_article_id,
                    "article_name": "Headerbeutel",
                    "quantity": 10000,
                    "material": "HDPE",
                    "material_thickness": 50,
                    "width": 100,
                    "length": 200,
                    "print_sides": "einseitig",
                    "color_count": "1",
                    "rpt_infos": [{"order_number": "RPT-X"}]
                },
                {
                    "position_number": 2,
                    "article_id": test_article_id,
                    "article_name": "Headerbeutel",
                    "quantity": 10000,
                    "material": "HDPE",
                    "material_thickness": 50,
                    "width": 100,
                    "length": 200,
                    "print_sides": "einseitig",
                    "color_count": "1",
                    "rpt_infos": [{"order_number": "RPT-Y"}]
                }
            ]
        }
        
        response = self.session.post(f"{BASE_URL}/api/sales-inquiries", json=inquiry_data)
        assert response.status_code == 200, f"Failed to create inquiry: {response.text}"
        
        created = response.json()
        self.created_inquiries.append(created["id"])
        
        items = created.get("items", [])
        assert len(items) == 1, f"Expected 1 item (fingerprint match), got {len(items)}"
        
        merged_rpt = items[0].get("rpt_infos", [])
        order_numbers = [r.get("order_number") for r in merged_rpt]
        assert "RPT-X" in order_numbers and "RPT-Y" in order_numbers
        
        print(f"SUCCESS: Property fingerprint deduplication working")
    
    def test_rpt_info_duplicate_prevention(self):
        """
        Test: When merging rpt_infos, duplicates (same order_number+date) should not be added twice
        """
        self.created_inquiries = []
        
        test_article_id = f"TEST_ART_{uuid.uuid4().hex[:8]}"
        
        inquiry_data = {
            "customer_id": self.customer_id,
            "notes": "TEST: RPT info duplicate prevention",
            "items": [
                {
                    "position_number": 1,
                    "article_id": test_article_id,
                    "article_name": "Test Article",
                    "variant_name": "Standard",
                    "quantity": 10000,
                    "material": "HDPE",
                    "rpt_infos": [
                        {"order_number": "RPT-SAME", "date": "2026-01-15"},
                        {"order_number": "RPT-UNIQUE-A", "date": "2026-01-16"}
                    ]
                },
                {
                    "position_number": 2,
                    "article_id": test_article_id,
                    "article_name": "Test Article",
                    "variant_name": "Standard",
                    "quantity": 10000,
                    "material": "HDPE",
                    "rpt_infos": [
                        {"order_number": "RPT-SAME", "date": "2026-01-15"},  # Duplicate!
                        {"order_number": "RPT-UNIQUE-B", "date": "2026-01-17"}
                    ]
                }
            ]
        }
        
        response = self.session.post(f"{BASE_URL}/api/sales-inquiries", json=inquiry_data)
        assert response.status_code == 200, f"Failed to create inquiry: {response.text}"
        
        created = response.json()
        self.created_inquiries.append(created["id"])
        
        items = created.get("items", [])
        assert len(items) == 1, f"Expected 1 deduplicated item"
        
        merged_rpt = items[0].get("rpt_infos", [])
        # Should have 3 unique rpt_infos, not 4 (RPT-SAME should only appear once)
        assert len(merged_rpt) == 3, f"Expected 3 unique rpt_infos, got {len(merged_rpt)}"
        
        order_numbers = [r.get("order_number") for r in merged_rpt]
        assert order_numbers.count("RPT-SAME") == 1, "RPT-SAME should appear only once"
        
        print(f"SUCCESS: Duplicate rpt_infos not duplicated during merge")


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_AnfrageRegression")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def eigene_anfrage(daten):
    """Eigene Verkaufsanfrage (CLAUDE.md §8). Bis 2026-10-12 lasen die Tests
    die erstbeste Anfrage der Datenbank, und die Umwandlung haette die
    erstbeste offene Anfrage eines anderen in ein Angebot verwandelt. Auf
    einer leeren Datenbank sprangen beide aus."""
    return daten.verkaufsanfrage()


class TestExistingFunctionality:
    """Regression tests to ensure existing functionality still works"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup - get auth token"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        
        login_response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        if login_response.status_code != 200:
            pytest.skip("Authentication failed")
        
        token = login_response.json().get("access_token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        
        yield
    
    def test_get_sales_inquiries_list(self):
        """Test: GET /api/sales-inquiries still returns list"""
        response = self.session.get(f"{BASE_URL}/api/sales-inquiries")
        assert response.status_code == 200, f"Failed to get inquiries: {response.status_code}"
        assert isinstance(response.json(), list), "Response should be a list"
        print(f"SUCCESS: GET /api/sales-inquiries returns {len(response.json())} inquiries")
    
    def test_get_single_inquiry(self, eigene_anfrage):
        """Test: GET /api/sales-inquiries/{id} still works"""
        inquiry_id = eigene_anfrage["id"]
        
        response = self.session.get(f"{BASE_URL}/api/sales-inquiries/{inquiry_id}")
        assert response.status_code == 200, f"Failed to get inquiry: {response.status_code}"
        
        inquiry = response.json()
        assert inquiry.get("id") == inquiry_id
        assert inquiry.get("inquiry_number") == eigene_anfrage["inquiry_number"]
        assert len(inquiry.get("items", [])) == 1
    
    def test_sales_inquiry_conversion_to_quote(self, daten, eigene_anfrage):
        """Test: Converting inquiry to quote still works"""
        inquiry_id = eigene_anfrage["id"]
        
        response = self.session.post(f"{BASE_URL}/api/sales-inquiries/{inquiry_id}/convert-to-quote")
        assert response.status_code == 200, f"Unexpected status: {response.status_code} {response.text}"
        quote_id = response.json()["quote_id"]
        daten.merken(f"/api/sales-quotes/{quote_id}")
        
        angebot = daten.lesen(f"/api/sales-quotes/{quote_id}")
        assert angebot["customer_id"] == eigene_anfrage["customer_id"]
        assert [i["article_id"] for i in angebot["items"]] ==             [i["article_id"] for i in eigene_anfrage["items"]]


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
