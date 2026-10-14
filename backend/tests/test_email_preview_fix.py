"""
Vorschau der Einkaufsanfrage mit Freitext: die Positionen behalten ihre
Formatierung (gelber Streifen), der Freitext steht als Absatz danach.

Bis 2026-10-13 nahm POST /purchase-inquiries/{id}/email-preview `custom_text`
(Einleitung und Schluss aus dem Dialog, **fett** als <strong>). Seitdem stehen
Anrede, Einleitung, Schluss und Gruss fest (CLAUDE.md 5.9c), der Dialog
schickt nur noch `message`; ein alter `custom_text` wird nicht mehr gelesen.

Bis 2026-09-28 hing die Datei an EA-2026-00008 der Emergent-Sandbox; jetzt legt
sie ihre Anfrage selbst an.
"""
import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung

STREIFEN = "3px solid #86154B"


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

    def test_post_email_preview_with_message(self, daten, anfrage):
        html = _post(daten, anfrage, message="Dies ist ein **TEST**-Text.\nZweite Zeile")["html"]
        assert STREIFEN in html, "Positionsstreifen fehlt in der Vorschau mit Freitext"
        assert "<p>Dies ist ein **TEST**-Text.<br>Zweite Zeile</p>" in html, \
            "Freitext als Absatz, escaped, ohne Fett-Umwandlung"
        assert "Position 1" in html
        assert "TEST_Vorschaubeutel" in html
        # Der Freitext steht nach der Positionsliste, vor dem Schluss.
        assert html.index(STREIFEN) < html.index("Zweite Zeile") < html.index("Vielen Dank im Voraus.")

    def test_alter_custom_text_wird_nicht_mehr_gelesen(self, daten, anfrage):
        html = _post(daten, anfrage, custom_text="Hallo,\n\nPosition 1\n\nDanke!")["html"]
        assert STREIFEN in html
        assert "Hallo," not in html
        assert "<p>Guten Tag,</p>" in html

    def test_post_email_preview_without_message(self, daten, anfrage):
        html = _post(daten, anfrage)["html"]
        assert STREIFEN in html
        assert "<p>Guten Tag,</p>" in html
        assert "für die folgenden Beutel bitte ich um Ihr Preisangebot und den Versandtermin:" in html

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
        html = _post(daten, ea, filter_supplier_id=a["id"], message="Test")["html"]
        assert "TEST_Beutel_fuer_A" in html
        assert "TEST_Beutel_fuer_B" not in html
