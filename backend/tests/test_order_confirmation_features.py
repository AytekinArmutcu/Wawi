"""
Auftragsbestaetigung: Detailseite, Bearbeiten, PDF, Versand-Endpunkt - und was
sie beim "Bestellt" aus Angebot und Bestellung mitbringt.

Bringt seine AB selbst mit (`Testdaten.bestellt`, CLAUDE.md §8). Bis 2026-10-12
nahm jeder Test die erstbeste AB der Datenbank: das Bearbeiten schrieb Notizen
in einen fremden Beleg, und ohne die liegengebliebene AB eines anderen Tests
sprangen alle acht aus.
"""
import os

import pytest
import requests

from _testdaten import Testdaten, sitzung

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')
TIMEOUT = 30

NOTIZ = "Bitte auf Europalette, max. 1,20 m"
INTERN = "Kunde zahlt erfahrungsgemaess spaet"
FRACHT = {"transport_costs": 85.5, "transport_provider": "Test-Spedition",
          "transport_calculation_data": {"plz": "10115", "combinations": []}}


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_ABFunktionen")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def vorgang(daten):
    """Angebot mit Notizen und Fracht -> Freigabe -> Bestellung -> "Bestellt".

    Notizen laufen Angebot -> Bestellung -> AB (sales.py, purchase.py), die
    Fracht kommt beim "Bestellt" aus dem Angebot (§5.6b).
    """
    lieferant = daten.lieferant()
    position = daten.position(daten.artikel(), purchase_price_per_1000=80.0,
                              supplier_id=lieferant["id"], supplier_name=lieferant["name"],
                              material_thickness=60, width=180, length=260)
    angebot = daten.angebot(positionen=[position], notes=NOTIZ, internal_notes=INTERN)
    voll = daten.lesen(f"/api/sales-quotes/{angebot['id']}")
    voll.update(FRACHT)
    r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", json=voll, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    vorgang = daten.bestellt(angebot=daten.lesen(f"/api/sales-quotes/{angebot['id']}"))
    vorgang["position"] = position
    return vorgang


@pytest.fixture(scope="module")
def headers(daten):
    return {"Authorization": daten.s.headers["Authorization"]}


def _ab(headers, ab_id):
    r = requests.get(f"{BASE_URL}/api/order-confirmations/{ab_id}", headers=headers,
                     timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


class TestOrderConfirmationAPIs:
    """Die Endpunkte der Detailseite"""

    def test_get_order_confirmations_list(self, headers, vorgang):
        """GET /api/order-confirmations fuehrt die eigene AB"""
        response = requests.get(f"{BASE_URL}/api/order-confirmations", headers=headers,
                                params={"q": vorgang["ab"]["confirmation_number"]},
                                timeout=TIMEOUT)
        assert response.status_code == 200, f"Failed to get confirmations: {response.text}"
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        assert [c["id"] for c in data] == [vorgang["ab"]["id"]]

    def test_get_specific_order_confirmation(self, headers, vorgang):
        """GET /api/order-confirmations/{id} liefert die AB samt Bezuegen"""
        data = _ab(headers, vorgang["ab"]["id"])
        assert data["confirmation_number"] == vorgang["ab"]["confirmation_number"]
        assert data["purchase_order_id"] == vorgang["bestellung"]["id"]
        assert data["sales_quote_id"] == vorgang["angebot"]["id"]
        assert data["customer_id"] == vorgang["kunde"]["id"]
        assert len(data["items"]) == 1

    def test_update_order_confirmation(self, headers, vorgang):
        """PUT /api/order-confirmations/{id} aendert Notizen und liefert sie zurueck"""
        ab_id = vorgang["ab"]["id"]
        update_data = {
            "notes": "Test Notiz für AB - Updated via API test",
            "internal_notes": "Interne Test Notiz - nur intern sichtbar",
        }
        response = requests.put(f"{BASE_URL}/api/order-confirmations/{ab_id}",
                                json=update_data, headers=headers, timeout=TIMEOUT)
        assert response.status_code == 200, f"Failed to update confirmation: {response.text}"
        data = response.json()
        assert data.get("notes") == update_data["notes"]
        assert data.get("internal_notes") == update_data["internal_notes"]
        gelesen = _ab(headers, ab_id)
        assert gelesen["notes"] == update_data["notes"], "nicht gespeichert"

    def test_order_confirmation_pdf_endpoint_exists(self, headers, vorgang):
        """GET /api/order-confirmations/{id}/pdf"""
        response = requests.get(f"{BASE_URL}/api/order-confirmations/{vorgang['ab']['id']}/pdf",
                                headers=headers, timeout=60)
        # 500 nur, wo WeasyPrint nicht rendern kann (Windows ohne GTK) - wie bisher
        assert response.status_code in [200, 500], f"PDF endpoint should exist: {response.status_code}"
        if response.status_code == 200:
            assert response.headers.get("content-type") == "application/pdf", "Should return PDF"

    def test_send_email_endpoint_exists(self, headers, vorgang):
        """POST /api/order-confirmations/{id}/send-email"""
        # Ohne Empfaenger: der Endpunkt lehnt mit 400 ab, bevor irgendetwas
        # gerendert oder verschickt wird. Bis 2026-09-28 ging hier eine Mail an
        # test@example.com fuer die erstbeste AB der Datenbank raus - mit
        # gesetztem RESEND_API_KEY wirklich (test_tests_versenden_nicht.py).
        response = requests.post(
            f"{BASE_URL}/api/order-confirmations/{vorgang['ab']['id']}/send-email",
            json={"language": "de"}, headers=headers, timeout=TIMEOUT)
        assert response.status_code == 400, f"Send email endpoint should exist: {response.status_code}"


class TestNotesCarryOver:
    """Was die AB beim "Bestellt" aus Angebot und Bestellung uebernimmt"""

    def test_confirmation_has_notes_from_order(self, vorgang):
        """Die Notiz laeuft Angebot -> Bestellung -> AB, die interne Notiz mit
        dem Vorsatz "Aus Angebot:" ebenso.

        Liest die AB, wie "Bestellt" sie angelegt hat (`vorgang["ab"]`) - der
        Bearbeiten-Test oben aendert die Notizen danach.
        """
        bestellung, ab = vorgang["bestellung"], vorgang["ab"]
        assert bestellung["notes"] == NOTIZ
        assert ab["notes"] == bestellung["notes"]
        assert bestellung["internal_notes"] == f"Aus Angebot: {INTERN}"
        assert ab["internal_notes"] == bestellung["internal_notes"]

    def test_confirmation_has_project_number(self, vorgang):
        """Die Projektnummer des Angebots steht an Bestellung und AB"""
        projekt = vorgang["angebot"]["project_number"]
        assert projekt, "das Angebot hat keine Projektnummer"
        assert vorgang["bestellung"]["project_number"] == projekt
        assert vorgang["ab"]["project_number"] == projekt


class TestOrderConfirmationDetailData:
    """Die Detailseite zeigt Spezifikation und Fracht aus dem Angebot"""

    def test_confirmation_detail_has_items_with_specs(self, headers, vorgang):
        """Die Position der AB traegt die Spezifikation der Angebotsposition"""
        position = vorgang["position"]
        item = _ab(headers, vorgang["ab"]["id"])["items"][0]
        for feld in ("article_id", "article_name", "material", "material_thickness",
                     "print_sides", "width", "length", "quantity"):
            assert item.get(feld) == position[feld], (feld, item.get(feld), position[feld])

    def test_confirmation_has_transport_data(self, headers, vorgang):
        """Fracht und Transportkalkulation kommen beim "Bestellt" aus dem
        Angebot, nicht aus der Bestellung (purchase.py, `ab_fracht_quelle`)"""
        data = _ab(headers, vorgang["ab"]["id"])
        for feld, wert in FRACHT.items():
            assert data.get(feld) == wert, (feld, data.get(feld))


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
