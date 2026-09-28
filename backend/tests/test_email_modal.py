"""
Versand-Dialog der Einkaufsanfrage: Vorschau, Lieferantenfilter, Pflicht-Empfaenger.

Bis 2026-09-28 hing die Datei an EA-2026-00008 der Emergent-Sandbox; jetzt legt
sie ihre Anfrage selbst an. Den Versandtest mit eigenem Text gibt es nicht mehr
- er schickte an test@example.com (test_tests_versenden_nicht.py).
"""
import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_EA_Dialog")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def anfrage(daten):
    lieferant = daten.lieferant()
    ea = daten.einkaufsanfrage(positionen=[daten.position(
        daten.artikel(), supplier_id=lieferant["id"], supplier_name=lieferant["name"])])
    return ea, lieferant


class TestEmailModal:

    def test_email_preview_default(self, daten, anfrage):
        ea, _ = anfrage
        r = daten.s.get(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}/email-preview",
                        params={"language": "de"}, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        data = r.json()
        assert "html" in data
        assert ea["inquiry_number"] in data["subject"]

    def test_email_preview_with_filter(self, daten, anfrage):
        ea, lieferant = anfrage
        r = daten.s.get(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}/email-preview",
                        params={"language": "de", "filter_supplier_id": lieferant["id"]},
                        timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        assert r.json().get("filter_supplier_id") == lieferant["id"]

    def test_send_email_validation(self, daten, anfrage):
        """Ohne Empfaenger 400 - vor jedem Rendern und Versand."""
        ea, _ = anfrage
        r = daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}/send-email",
                         json={"language": "de", "custom_text": "Test"}, timeout=TIMEOUT)
        assert r.status_code == 400, r.text
