"""
Angebots-PDF mit Daten des Transportrechners - drei Faelle:
gewaehlter Anbieter, Rechnerdaten ohne Auswahl, gar keine Transportdaten.

Bis 2026-09-28 hingen die Tests an drei festen Angeboten der Emergent-Sandbox
(ANG-2026-00004/-00006/-00007) und waren auf einer leeren Datenbank rot. Jetzt
legt die Datei ihre Angebote selbst an. Neu gegenueber damals: beim Angebot
mit angenommener Fracht muss der Betrag auch im PDF stehen - vorher zaehlte
nur die Dateigroesse. Seit 2026-10-21 (CLAUDE.md 5.5i) steht er nicht mehr
als Frachtzeile, sondern als Versandkosten der Staffel im Positionsblock.
"""
import io
import re

import pytest
from PyPDF2 import PdfReader

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung

RECHNERDATEN = {
    "plz": "12",
    "combinations": [{"label": "Alle Positionen", "positionen": [1],
                      "gewicht_kg": 50.0, "wert_eur": 500.0, "isAll": True}],
    "results": [{"label": "Alle Positionen", "positionen": [1],
                 "dpd": {"base": 8.50, "addon": 0, "total": 8.50}}],
}


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_PDF_Transport")
    yield d
    d.aufraeumen()


def _angebot_mit(daten, **felder) -> dict:
    angebot = daten.angebot()
    if felder:
        r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", json=felder,
                        timeout=TIMEOUT)
        assert r.status_code == 200, r.text
    r = daten.s.get(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _pdf_text(daten, quote_id) -> str:
    r = daten.s.get(f"{BASE_URL}/api/sales-quotes/{quote_id}/pdf", timeout=60)
    assert r.status_code == 200, f"PDF generation failed: {r.status_code} {r.text[:200]}"
    assert r.headers.get("content-type") == "application/pdf"
    assert len(r.content) > 1000, "PDF should have substantial content"
    return "".join(seite.extract_text() or "" for seite in PdfReader(io.BytesIO(r.content)).pages)


def test_pdf_quote_with_accepted_transport_costs(daten):
    angebot = daten.lesen(f"/api/sales-quotes/{daten.angebot()['id']}")
    pos = angebot["items"][0]
    label = f"Pos. 1 – {pos['article_name']} (5.000 Stk)"
    rechner = {"combinations": [{"label": label, "gewicht_kg": 50.0, "wert_eur": 600.0}],
               "results": [], "combo_selections": {label: {
                   "baseName": "PM Logistics DE", "basePrice": 150.49, "finalPrice": 150.49}}}
    r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", timeout=TIMEOUT, json={
        "transport_costs": 150.49, "transport_provider": "PM Logistics DE",
        "transport_calculation_data": rechner})
    assert r.status_code == 200, r.text
    quote = daten.lesen(f"/api/sales-quotes/{angebot['id']}")
    assert float(quote["transport_costs"]) == 150.49
    assert quote["transport_provider"] == "PM Logistics DE"
    text = re.sub(r"\s+", "", _pdf_text(daten, quote["id"]))
    # Als Versandkosten der Staffel (CLAUDE.md 5.5i), in deutscher
    # Schreibweise (utils.format.betrag, seit 2026-09-28). Eine Frachtzeile
    # und Summen fuehrt das Angebot nicht mehr.
    assert "Versandkosten:" in text
    assert "PMLogisticsDE:150,49€" in text, "gewaehlter Anbieter fehlt im PDF"
    assert "150.49" not in text
    assert "Frachtkosten" not in text and "Nettobetrag" not in text


def test_pdf_quote_with_transport_data_no_accepted_costs(daten):
    quote = _angebot_mit(daten, transport_calculation_data=RECHNERDATEN)
    assert quote["transport_calculation_data"] is not None
    assert not quote.get("transport_costs")
    _pdf_text(daten, quote["id"])


def test_pdf_quote_without_transport_data(daten):
    quote = _angebot_mit(daten)
    assert quote.get("transport_calculation_data") is None
    _pdf_text(daten, quote["id"])
