"""
Test transport calculator Frei-Haus features:
1. FreightTab Warenwert decimal rounding (max 2 decimal places)
2. TransportCalculatorModal: ALL combinations sent to webhook (no filtering)
3. Backend PDF: shows '0,00 € (Frei Haus)' for combos above threshold
4. GET /api/packing-items/transport-data/{id} endpoint

Entfallen am 2026-10-12, beide lebten von der erstbesten AB der Datenbank und
sprangen ohne liegengebliebene AB eines anderen Tests aus:
- `test_transport_data_endpoint_returns_correct_structure`: derselbe Aufruf
  wie `test_transport_data_features.py::test_transport_data_with_existing_confirmation`,
  der inzwischen mit eigener AB auch die Werte prueft.
- `test_warenwert_decimal_precision`: verglich `round(x * 100) / 100` mit
  `round(x, 2)`, also Python mit Python. Gerundet wird der Warenwert im
  Frachtdialog des Frontends.
"""
import pytest
import requests
import os

from _testdaten import Testdaten, sitzung

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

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

@pytest.fixture(scope="module")
def api_client(auth_token):
    """Shared requests session with auth"""
    session = requests.Session()
    session.headers.update({
        "Content-Type": "application/json",
        "Authorization": f"Bearer {auth_token}"
    })
    return session


class TestTransportDataEndpoint:
    """Test GET /api/packing-items/transport-data/{order_confirmation_id}"""
    
    def test_transport_data_with_nonexistent_id(self, api_client):
        """Test endpoint with non-existent ID returns null values"""
        response = api_client.get(f"{BASE_URL}/api/packing-items/transport-data/nonexistent-id")
        assert response.status_code == 200
        
        data = response.json()
        assert data.get("transport_costs") is None
        assert data.get("transport_provider") is None
        print("PASS: Non-existent ID returns null values")


class TestSalesQuoteTransportCalculation:
    """Test sales quote transport calculation data"""
    
    def test_quote_has_transport_calculation_data(self, api_client):
        """Das Angebot behaelt die Transportkalkulation vollstaendig - auch die
        Kombinationen ab der Freigrenze, die der Rechner nicht mehr ausfiltert.

        Mit eigenem Angebot (CLAUDE.md §8). Bis 2026-10-12 suchte der Test
        irgendein Angebot mit Kalkulation und sprang auf einer leeren
        Datenbank immer aus.
        """
        daten = Testdaten(sitzung(), "TEST_FreiHaus")
        try:
            angebot = daten.lesen(f"/api/sales-quotes/{daten.angebot()['id']}")
            angebot["transport_calculation_data"] = {
                "plz": "80331", "country": "de",
                "combinations": [
                    {"label": "Alle Positionen", "gewicht_kg": 320.0, "wert_eur": 1250.0,
                     "positionen": [1, 2]},
                    {"label": "Nur Position 2", "gewicht_kg": 95.5, "wert_eur": 410.0,
                     "positionen": [2]},
                ],
            }
            r = api_client.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", json=angebot)
            assert r.status_code == 200, r.text
            tcd = daten.lesen(f"/api/sales-quotes/{angebot['id']}")["transport_calculation_data"]
        finally:
            daten.aufraeumen()

        assert tcd["plz"] == "80331"
        combinations = tcd["combinations"]
        assert len(combinations) == 2, "eine Kombination ist verloren gegangen"
        assert sum(1 for c in combinations if c["wert_eur"] >= 900) == 1

        # Verify all combinations have required fields
        for combo in combinations:
            assert "label" in combo
            assert "gewicht_kg" in combo
            assert "wert_eur" in combo
            assert "positionen" in combo


class TestBusinessRules:
    """Test business rules for transport calculation"""
    
    def test_free_shipping_threshold(self, api_client):
        """Test that free shipping threshold is configured"""
        response = api_client.get(f"{BASE_URL}/api/settings/business-rules")
        assert response.status_code == 200
        
        rules = response.json()
        parcel_shipping = rules.get("parcel_shipping", {})
        
        free_threshold = parcel_shipping.get("free_shipping_threshold", 900)
        print(f"PASS: Free shipping threshold: {free_threshold}€")
        
        # Verify threshold is a reasonable value
        assert free_threshold > 0
        assert free_threshold <= 10000  # Sanity check


class TestPDFService:
    """Test PDF service Frei-Haus display logic (code verification)"""
    
    def test_pdf_service_frei_haus_logic(self):
        """Ab der Freigrenze zeigt das Angebot bei der Staffel "frei Haus".

        Seit 2026-11-26 gilt das nur, solange der Liefertext „Unfrei“ sagt:
        sonst steht „frei Haus“ in jeder Zelle (test_fracht_nach_summe). Die
        kleinste Staffel liegt deshalb unter der Grenze (vorher umgekehrt).

        Frueher eine Suche nach dem festen Text im Quelltext, dann die
        Transporttabelle; seit 2026-10-21 stehen die Versandkosten je
        Stueckzahl im Positionsblock (CLAUDE.md 5.5i), deshalb dort gerendert.
        """
        import sys
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")
        from services.pdf_service import PDFService

        pos = {"position_number": 1, "article_name": "Beutel", "quantity": 1000,
               "staffed_prices": [{"quantity": 1000}, {"quantity": 2000}]}
        quote = {"items": [pos], "transport_calculation_data": {
            "country": "de", "results": [],
            "combinations": [{"label": "Pos. 1 – Beutel (1.000 Stk)", "wert_eur": 899.99},
                             {"label": "Pos. 1 – Beutel (2.000 Stk)", "wert_eur": 900}],
        }}
        regeln = {"parcel_shipping": {"free_shipping_threshold": 900}}
        html = PDFService().generate_sales_quote_html(quote, {}, business_rules=regeln)
        versand = html.split("Versandkosten:")[1].split("</tr>")[0]
        unter, ueber = versand.split('<td class="v">')[1:3]
        assert "frei Haus" in ueber
        assert "frei Haus" not in unter and "auf Anfrage" in unter

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
