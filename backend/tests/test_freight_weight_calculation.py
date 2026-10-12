"""
Test freight weight calculation features:
1. GET /api/packing-items/transport-data/{id} returns items with weight_per_1000
2. Weight calculation from OC items when packing items have no weight_kg
3. Country mapping in openCalculatorForFreight
"""
import pytest
import requests
import os

from _testdaten import Testdaten, sitzung

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

@pytest.fixture(scope="module")
def vorgang():
    """Eigene AB ueber "Bestellt" (CLAUDE.md §8), zwei Positionen mit
    Gewicht je 1.000 Stueck. Bis 2026-10-12 suchte jeder Test die erstbeste
    AB der Datenbank und sprang ohne liegengebliebene AB eines anderen Tests
    aus; auf einer leeren Datenbank gab es nie eine mit Gewicht."""
    daten = Testdaten(sitzung(), "TEST_Frachtgewicht")
    try:
        lieferant = daten.lieferant()
        lief = {"supplier_id": lieferant["id"], "supplier_name": lieferant["name"],
                "purchase_price_per_1000": 80.0}
        positionen = [
            daten.position(daten.artikel(), position_number=1, quantity=5000,
                           weight_per_1000=4.25, **lief),
            daten.position(daten.artikel(), position_number=2, quantity=12000,
                           weight_per_1000=11.5, **lief),
        ]
        yield daten.bestellt(positionen=positionen)
    finally:
        daten.aufraeumen()


class TestFreightWeightCalculation:
    """Test freight weight calculation from order confirmation items"""
    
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
        
    def test_transport_data_endpoint_returns_items_with_weights(self, vorgang):
        """Test that transport-data endpoint returns items array with weight_per_1000"""
        oc_id = vorgang["ab"]["id"]
        
        # Call the transport-data endpoint
        response = self.session.get(f"{BASE_URL}/api/packing-items/transport-data/{oc_id}")
        assert response.status_code == 200, f"Transport data endpoint failed: {response.text}"
        
        data = response.json()
        
        # Verify response structure
        assert "items" in data, "Response should contain 'items' array"
        assert "transport_costs" in data, "Response should contain 'transport_costs'"
        assert "transport_provider" in data, "Response should contain 'transport_provider'"
        assert "transport_calculation_data" in data, "Response should contain 'transport_calculation_data'"
        
        # Verify items structure
        assert len(data["items"]) == 2, data["items"]
        for item in data["items"]:
            assert "article_id" in item, "Item should have article_id"
            assert "article_name" in item, "Item should have article_name"
            assert "quantity" in item, "Item should have quantity"
            assert "weight_per_1000" in item, "Item should have weight_per_1000"
        
    def test_transport_data_endpoint_nonexistent_oc(self):
        """Test transport-data endpoint with non-existent order confirmation"""
        response = self.session.get(f"{BASE_URL}/api/packing-items/transport-data/nonexistent-id-12345")
        assert response.status_code == 200, f"Should return 200 with empty data: {response.text}"
        
        data = response.json()
        assert data["items"] == [], "Items should be empty for non-existent OC"
        assert data["transport_costs"] is None, "transport_costs should be None"
        
    def test_transport_data_returns_weight_per_1000_values(self, vorgang):
        """Gewicht und Menge je Position kommen aus der AB - und die hat sie
        beim "Bestellt" aus dem Angebot (`resolve_confirmation_items`).
        Daraus rechnet der Frachtdialog das Gewicht (Gewicht je 1.000 x
        Menge / 1.000), wenn die Verpackungsposition keines traegt."""
        response = self.session.get(
            f"{BASE_URL}/api/packing-items/transport-data/{vorgang['ab']['id']}")
        assert response.status_code == 200
        data = response.json()

        erwartet = {i["article_id"]: (i["quantity"], i["weight_per_1000"])
                    for i in vorgang["angebot"]["items"]}
        geliefert = {i["article_id"]: (i["quantity"], i["weight_per_1000"])
                     for i in data["items"]}
        assert geliefert == erwartet
        assert sorted(erwartet.values()) == [(5000, 4.25), (12000, 11.5)]


# Entfallen am 2026-10-12: `test_weight_calculation_formula` rechnete
# Gewicht x Menge / 1.000 in Python nach und pruefte nur, dass das Ergebnis
# nicht negativ ist - nichts davon laeuft im Server. Die Werte, aus denen der
# Frachtdialog rechnet, prueft der Test darueber.


class TestRegisteredFreightEndpoints:
    """Test registered freight endpoints"""
    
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
        
    def test_get_registered_freight(self):
        """Test GET /api/registered-freight endpoint"""
        response = self.session.get(f"{BASE_URL}/api/registered-freight")
        assert response.status_code == 200, f"Failed to get registered freight: {response.text}"
        
        freight_list = response.json()
        assert isinstance(freight_list, list), "Response should be a list"
        
        if freight_list:
            freight = freight_list[0]
            # Verify freight structure
            assert "id" in freight, "Freight should have id"
            assert "status" in freight, "Freight should have status"
            print(f"✓ Found {len(freight_list)} registered freight items")
        else:
            print("✓ No registered freight items found (empty list)")
            
    def test_get_items_ready_for_freight(self):
        """Test GET /api/packing-items/ready-for-freight endpoint"""
        response = self.session.get(f"{BASE_URL}/api/packing-items/ready-for-freight")
        assert response.status_code == 200, f"Failed to get ready-for-freight items: {response.text}"
        
        items = response.json()
        assert isinstance(items, list), "Response should be a list"
        
        # All items should have status 'fertig'
        for item in items:
            assert item.get("status") == "fertig", f"Item {item.get('id')} should have status 'fertig'"
        
        print(f"✓ Found {len(items)} items ready for freight")


class TestPackingItemsEndpoints:
    """Test packing items endpoints"""
    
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
        
    def test_get_packing_items(self):
        """Test GET /api/packing-items endpoint"""
        response = self.session.get(f"{BASE_URL}/api/packing-items")
        assert response.status_code == 200, f"Failed to get packing items: {response.text}"
        
        items = response.json()
        assert isinstance(items, list), "Response should be a list"
        
        if items:
            item = items[0]
            # Verify packing item structure
            assert "id" in item, "Item should have id"
            assert "status" in item, "Item should have status"
            print(f"✓ Found {len(items)} packing items")
        else:
            print("✓ No packing items found (empty list)")
            
    def test_packing_item_has_weight_kg_field(self):
        """Test that packing items have weight_kg field"""
        response = self.session.get(f"{BASE_URL}/api/packing-items")
        assert response.status_code == 200
        
        items = response.json()
        
        # Check if any items have weight_kg
        items_with_weight = [i for i in items if i.get("weight_kg") is not None]
        items_without_weight = [i for i in items if i.get("weight_kg") is None]
        
        print(f"✓ Packing items with weight_kg: {len(items_with_weight)}")
        print(f"✓ Packing items without weight_kg (null): {len(items_without_weight)}")
        
        # This is expected - packing items may have null weight_kg
        # The frontend should calculate weight from OC items in this case


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
