"""
Vorschau der Einkaufsanfrage mit eigenem Text: Anrede und Schluss aus dem Text,
die Positionen behalten ihre Formatierung (gelber Streifen).

POST /purchase-inquiries/{id}/email-preview nimmt `custom_text`, wandelt
**fett** in <strong> und setzt die formatierten Positionen dazwischen.

Bis 2026-09-28 hing die Datei an EA-2026-00008 der Emergent-Sandbox; jetzt legt
sie ihre Anfrage selbst an.
"""
import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung

STREIFEN = "3px solid #f59e0b"


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_EA_Vorschautext")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def anfrage(daten):
    return daten.einkaufsanfrage(positionen=[daten.position(daten.artikel(name="TEST_Vorschaubeutel"))])


def _post(daten, anfrage, **rumpf) -> dict:
    rumpf.setdefault("language", "de")
    r = daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{anfrage['id']}/email-preview",
                     json=rumpf, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


class TestEmailPreviewWithCustomText:

    def test_get_email_preview_default(self, daten, anfrage):
        r = daten.s.get(f"{BASE_URL}/api/purchase-inquiries/{anfrage['id']}/email-preview",
                        params={"language": "de"}, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        data = r.json()
        assert STREIFEN in data["html"], "Positionsstreifen fehlt"
        assert "Position 1" in data["html"]
        assert data["language"] == "de"

    def test_post_email_preview_with_custom_text(self, daten, anfrage):
        text = (f"**Sehr geehrte Damen und Herren,**\n\nDies ist ein TEST-Text.\n"
                f"anbei erhalten Sie unsere Anfrage {anfrage['inquiry_number']}:\n\n"
                "Position 1\n\nBitte senden Sie uns Ihr Angebot.\n\nMit freundlichen Grüßen,\nENOL")
        html = _post(daten, anfrage, custom_text=text)["html"]
        assert STREIFEN in html, "Positionsstreifen fehlt in der Vorschau mit eigenem Text"
        assert "<strong>Sehr geehrte Damen und Herren,</strong>" in html
        assert "Dies ist ein TEST-Text." in html
        assert "Position 1" in html
        assert "TEST_Vorschaubeutel" in html

    def test_post_email_preview_preserves_position_formatting(self, daten, anfrage):
        html = _post(daten, anfrage, custom_text="Hallo,\n\nhier ist unsere Anfrage:\n\n"
                                                 "Position 1\n\nTest\n\nDanke!")["html"]
        assert STREIFEN in html
        assert "Hallo," in html

    def test_post_email_preview_without_custom_text(self, daten, anfrage):
        html = _post(daten, anfrage)["html"]
        assert STREIFEN in html
        assert "Sehr geehrte Damen und Herren," in html

    def test_post_email_preview_with_filter(self, daten):
        """Der Lieferantenfilter blendet Positionen anderer Lieferanten aus.
        Frueher wurde nur geprueft, dass die Antwort den Filter zurueckgibt -
        das tut die POST-Vorschau gar nicht, und es sagt nichts ueber die Wirkung."""
        a, b = daten.lieferant(), daten.lieferant()
        ea = daten.einkaufsanfrage(positionen=[
            daten.position(daten.artikel(name="TEST_Beutel_fuer_A"), position_number=1,
                           supplier_id=a["id"], supplier_name=a["name"]),
            daten.position(daten.artikel(name="TEST_Beutel_fuer_B"), position_number=2,
                           supplier_id=b["id"], supplier_name=b["name"]),
        ])
        html = _post(daten, ea, filter_supplier_id=a["id"],
                     custom_text="Test intro\n\nPosition 1\n\nBitte senden Sie uns Ihr Angebot.")["html"]
        assert "TEST_Beutel_fuer_A" in html
        assert "TEST_Beutel_fuer_B" not in html
