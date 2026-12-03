"""
Tests for dimension restructuring feature:
- Article has 6 new has_ flags for additional dimensions (has_bottom_width, has_bottom_fold, has_header, has_side_pocket, has_folds, has_flap)
- Variant has 6 new optional dimension fields (bottom_width, bottom_fold, header_size, side_pocket, folds, flap)
- No height field anywhere (removed)
- All dimensions in mm (width, length)
- Sales, Purchase and Order entities have additional dimension fields
"""

import pytest
import requests
import os
import uuid

from _testdaten import Testdaten, sitzung, api_oder_direkt

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001').rstrip('/')

#: Alle sechs Zusatzmasse in mm, je ein eigener Wert
ZUSATZMASSE = {"bottom_width": 40, "bottom_fold": 30, "header_size": 25,
               "side_pocket": 15, "folds": 20, "flap": 35}


@pytest.fixture(scope="module")
def daten():
    """Eigene Belege (CLAUDE.md §8). Bis 2026-10-12 lasen die Belegtests den
    erstbesten Beleg der Datenbank und sprangen ohne ihn aus."""
    d = Testdaten(sitzung(), "TEST_Zusatzmasse")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def produkt(daten):
    return daten.artikel(has_bottom_width=True, has_bottom_fold=True, has_header=True,
                         has_side_pocket=True, has_folds=True, has_flap=True)


@pytest.fixture(scope="module")
def vorgang(daten, produkt):
    """Angebot mit Zusatzmassen -> Freigabe -> Bestellung -> "Bestellt" (AB)."""
    lieferant = daten.lieferant()
    position = daten.position(produkt, purchase_price_per_1000=80.0,
                              supplier_id=lieferant["id"], supplier_name=lieferant["name"],
                              **ZUSATZMASSE)
    return daten.bestellt(positionen=[position])


def _hat_zusatzmasse(item: dict, beleg: str) -> None:
    fehlt = {f: item.get(f) for f, w in ZUSATZMASSE.items() if item.get(f) != w}
    assert not fehlt, f"{beleg}: Zusatzmasse fehlen oder weichen ab: {fehlt}"
    assert "height" not in item or item["height"] is None, f"{beleg}: traegt noch height"


class TestDimensionRestructure:
    """Test dimension restructuring across the application"""
    
    @pytest.fixture(scope="class")
    def auth_token(self):
        """Get authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        return response.json()["access_token"]
    
    @pytest.fixture(scope="class")
    def auth_headers(self, auth_token):
        """Get headers with auth token"""
        return {
            "Authorization": f"Bearer {auth_token}",
            "Content-Type": "application/json"
        }
    
    # =====================
    # ARTICLE TESTS
    # =====================
    
    def test_article_has_additional_dimension_flags(self, auth_headers, daten):
        """Test that articles have all 6 has_ flags for additional dimensions"""
        # Eigenes Produkt statt des erstbesten der Datenbank (CLAUDE.md §8)
        article_id = daten.artikel()["id"]
        response = requests.get(f"{BASE_URL}/api/articles/{article_id}", headers=auth_headers)
        assert response.status_code == 200, f"Failed to get article: {response.text}"
        article = response.json()
        
        # Check all 6 has_ flags exist in article structure
        dimension_flags = [
            'has_bottom_width',
            'has_bottom_fold', 
            'has_header',
            'has_side_pocket',
            'has_folds',
            'has_flap'
        ]
        
        for flag in dimension_flags:
            assert flag in article, f"Article missing {flag} field"
        print(f"✓ Article has all 6 additional dimension flags")
    
    def test_create_article_with_additional_dimension_flags(self, auth_headers):
        """Test creating article with additional dimension flags enabled"""
        test_article = {
            "name": f"TEST_DimensionTest_{uuid.uuid4().hex[:8]}",
            "base_sku": f"TEST-DIM-{uuid.uuid4().hex[:8]}",
            "article_type": "stock_item",
            "has_material": True,
            "has_bottom_width": True,
            "has_bottom_fold": True,
            "has_header": True,
            "has_side_pocket": False,
            "has_folds": False,
            "has_flap": True,
            "variants": [{
                "name": "Standard",
                "sku": f"TEST-DIM-STD-{uuid.uuid4().hex[:8]}"
            }]
        }
        
        response = requests.post(f"{BASE_URL}/api/articles", headers=auth_headers, json=test_article)
        assert response.status_code in [200, 201], f"Failed to create article: {response.text}"
        
        result = response.json()
        article = result.get("article", result)
        
        # Verify flags are saved correctly
        assert article["has_bottom_width"] == True, "has_bottom_width not saved correctly"
        assert article["has_bottom_fold"] == True, "has_bottom_fold not saved correctly"
        assert article["has_header"] == True, "has_header not saved correctly"
        assert article["has_side_pocket"] == False, "has_side_pocket not saved correctly"
        assert article["has_folds"] == False, "has_folds not saved correctly"
        assert article["has_flap"] == True, "has_flap not saved correctly"
        
        print(f"✓ Created article with additional dimension flags: {article['id']}")
        
        # Cleanup
        api_oder_direkt(requests.delete(f"{BASE_URL}/api/articles/{article['id']}", headers=auth_headers), "articles", article['id'])
        return article
    
    def test_update_article_dimension_flags(self, auth_headers):
        """Test updating article additional dimension flags"""
        # First create an article
        test_article = {
            "name": f"TEST_DimUpdate_{uuid.uuid4().hex[:8]}",
            "base_sku": f"TEST-DIMU-{uuid.uuid4().hex[:8]}",
            "article_type": "stock_item",
            "has_bottom_width": False,
            "has_header": False,
            "variants": [{"name": "Standard", "sku": f"TEST-DIMU-STD-{uuid.uuid4().hex[:8]}"}]
        }
        
        create_response = requests.post(f"{BASE_URL}/api/articles", headers=auth_headers, json=test_article)
        assert create_response.status_code in [200, 201], f"Failed to create article: {create_response.text}"
        article = create_response.json().get("article", create_response.json())
        article_id = article["id"]
        
        # Update the article with dimension flags enabled
        update_data = {
            **article,
            "has_bottom_width": True,
            "has_header": True,
            "has_side_pocket": True
        }
        
        update_response = requests.put(f"{BASE_URL}/api/articles/{article_id}", headers=auth_headers, json=update_data)
        assert update_response.status_code == 200, f"Failed to update article: {update_response.text}"
        
        # Verify via GET
        get_response = requests.get(f"{BASE_URL}/api/articles/{article_id}", headers=auth_headers)
        assert get_response.status_code == 200
        updated_article = get_response.json()
        
        assert updated_article["has_bottom_width"] == True
        assert updated_article["has_header"] == True
        assert updated_article["has_side_pocket"] == True
        
        print(f"✓ Updated article dimension flags successfully")
        
        # Cleanup
        api_oder_direkt(requests.delete(f"{BASE_URL}/api/articles/{article_id}", headers=auth_headers), "articles", article_id)
    
    # =====================
    # VARIANT TESTS
    # =====================
    
    def test_variant_has_additional_dimension_fields(self, auth_headers):
        """Test that variants can have additional dimension values"""
        # Create article with dimension flags enabled
        test_article = {
            "name": f"TEST_VarDim_{uuid.uuid4().hex[:8]}",
            "base_sku": f"TEST-VDIM-{uuid.uuid4().hex[:8]}",
            "article_type": "stock_item",
            "has_bottom_width": True,
            "has_bottom_fold": True,
            "has_header": True,
            "has_side_pocket": True,
            "has_folds": True,
            "has_flap": True,
            "variants": [{"name": "Standard", "sku": f"TEST-VDIM-STD-{uuid.uuid4().hex[:8]}"}]
        }
        
        create_response = requests.post(f"{BASE_URL}/api/articles", headers=auth_headers, json=test_article)
        assert create_response.status_code in [200, 201], f"Failed to create article: {create_response.text}"
        article = create_response.json().get("article", create_response.json())
        article_id = article["id"]
        
        # Add variant with additional dimensions
        new_variant = {
            "name": f"TEST_VarWithDims_{uuid.uuid4().hex[:8]}",
            "sku": f"TEST-VWD-{uuid.uuid4().hex[:8]}",
            "width": 150,  # mm
            "length": 250,  # mm
            "bottom_width": 100,  # mm
            "bottom_fold": 50,  # mm
            "header_size": 30,  # mm
            "side_pocket": 40,  # mm
            "folds": 20,  # mm
            "flap": 60,  # mm
            "weight_per_1000": 5.5
        }
        
        add_response = requests.post(f"{BASE_URL}/api/articles/{article_id}/add-variant", headers=auth_headers, json=new_variant)
        assert add_response.status_code == 200, f"Failed to add variant: {add_response.text}"
        
        # Get article and verify variant dimensions
        get_response = requests.get(f"{BASE_URL}/api/articles/{article_id}", headers=auth_headers)
        assert get_response.status_code == 200
        updated_article = get_response.json()
        
        # Find the new variant
        new_var = None
        for v in updated_article.get("variants", []):
            if v.get("name", "").startswith("TEST_VarWithDims"):
                new_var = v
                break
        
        assert new_var is not None, "New variant not found"
        assert new_var.get("width") == 150, "width not saved"
        assert new_var.get("length") == 250, "length not saved"
        assert new_var.get("bottom_width") == 100, "bottom_width not saved"
        assert new_var.get("bottom_fold") == 50, "bottom_fold not saved"
        assert new_var.get("header_size") == 30, "header_size not saved"
        assert new_var.get("side_pocket") == 40, "side_pocket not saved"
        assert new_var.get("folds") == 20, "folds not saved"
        assert new_var.get("flap") == 60, "flap not saved"
        
        print(f"✓ Variant saved with all additional dimension fields")
        
        # Cleanup
        api_oder_direkt(requests.delete(f"{BASE_URL}/api/articles/{article_id}", headers=auth_headers), "articles", article_id)
    
    # Entfallen am 2026-10-12: `test_variant_no_height_field` und
    # `test_dimension_flow_article_to_sales_inquiry` lasen die ersten Belege der
    # Datenbank und druckten nur aus. Die fuenf Belegtests unten taten dasselbe
    # (`_ = item.get(feld)`) und sprangen ohne fremde Belege aus; jetzt legen
    # sie eigene an und pruefen, dass die Zusatzmasse ankommen.
    
    # =====================
    # SALES INQUIRY TESTS
    # =====================
    
    def test_sales_inquiry_has_additional_dimensions(self, daten, produkt):
        """Die Verkaufsanfrage speichert die Zusatzmasse der Position"""
        anfrage = daten.verkaufsanfrage(positionen=[daten.position(produkt, **ZUSATZMASSE)])
        item = daten.lesen(f"/api/sales-inquiries/{anfrage['id']}")["items"][0]
        _hat_zusatzmasse(item, "Verkaufsanfrage")
    
    # =====================
    # SALES QUOTE TESTS
    # =====================
    
    def test_sales_quote_has_additional_dimensions(self, daten, vorgang):
        """Das Angebot fuehrt die Zusatzmasse der Position"""
        item = daten.lesen(f"/api/sales-quotes/{vorgang['angebot']['id']}")["items"][0]
        _hat_zusatzmasse(item, "Angebot")
    
    # =====================
    # PURCHASE INQUIRY TESTS
    # =====================
    
    def test_purchase_inquiry_has_additional_dimensions(self, daten, produkt):
        """Die Einkaufsanfrage speichert die Zusatzmasse der Position"""
        anfrage = daten.einkaufsanfrage(positionen=[daten.position(produkt, **ZUSATZMASSE)])
        item = daten.lesen(f"/api/purchase-inquiries/{anfrage['id']}")["items"][0]
        _hat_zusatzmasse(item, "Einkaufsanfrage")
    
    # =====================
    # PURCHASE ORDER TESTS
    # =====================
    
    def test_purchase_order_has_additional_dimensions(self, daten, vorgang):
        """Angebot -> Bestellung uebernimmt die Zusatzmasse - der Lieferant
        produziert danach"""
        item = daten.lesen(f"/api/purchase-orders/{vorgang['bestellung']['id']}")["items"][0]
        _hat_zusatzmasse(item, "Bestellung")
    
    # =====================
    # ORDER CONFIRMATION TESTS
    # =====================
    
    def test_order_confirmation_has_additional_dimensions(self, daten, vorgang):
        """Beim "Bestellt" uebernimmt die AB die Zusatzmasse aus dem Angebot"""
        item = daten.lesen(f"/api/order-confirmations/{vorgang['ab']['id']}")["items"][0]
        _hat_zusatzmasse(item, "Auftragsbestaetigung")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
