"""
Schon bestellt: das Angebot als Kopie neu anlegen und dafür bestellen.

Zu einem Angebot gibt es nur einen Bestellsatz (`convert-to-purchase-order`
lehnt einen zweiten mit 409 ab, AUDIT.md #12). Seit 2026-10-12 legt
`POST /sales-quotes/{id}/copy-for-new-order` stattdessen eine Kopie als
eigenen Vorgang an, wie beim Duplizieren: eigene Angebots- und Projektnummer,
Entwurf, ohne Freigabe. Nach der Freigabe bestellt sie über den normalen Weg;
ihre Bestellung trägt den internen Hinweis auf Original und vorherige
Bestellung, das PDF an den Lieferanten nicht.

**Es wird nie `send-email` aufgerufen.**
"""
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung  # noqa: E402

FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src" / "components"


# ---------------------------------------------------------------------------
# Ohne API
# ---------------------------------------------------------------------------

def test_kopie_ohne_freigabe_und_ohne_ids():
    from routes.sales import _kopierte_position

    pos = _kopierte_position({
        "id": "p1", "approved": True, "selected_quantity": 20000, "deliveries": [{"x": 1}],
        "unit_price": 0.05, "total_price": 500, "quantity": 10000, "article_id": "a1",
        "variants": [{"id": "v1", "quantity": 10000, "selected_vk_per_1000": 50},
                     {"id": "v2", "quantity": 20000, "selected_vk_per_1000": 45}],
    })
    for weg in ("id", "approved", "selected_quantity", "deliveries", "unit_price", "total_price"):
        assert weg not in pos, weg
    assert pos["quantity"] == 10000 and pos["article_id"] == "a1"
    assert [v.get("id") for v in pos["variants"]] == [None, None]
    assert [v["selected_vk_per_1000"] for v in pos["variants"]] == [50, 45]     # VK bleibt


def test_herkunft_nur_bei_einer_kopie():
    from routes.sales import _herkunft_der_bestellung

    assert _herkunft_der_bestellung({"quote_number": "ANG-1"}) == {}
    assert _herkunft_der_bestellung({
        "copied_from_quote_id": "q0", "copied_from_quote_number": "ANG-0",
        "vorherige_bestellungen": ["BEST-9"]}) == {
        "copied_from_quote_id": "q0", "copied_from_quote_number": "ANG-0",
        "vorherige_bestellungen": ["BEST-9"]}


def test_ungueltige_kopie_nennt_die_stelle_nicht_den_ausnahmetext():
    """Ein Altbeleg, der nicht durch `SalesQuoteCreate` kommt, gibt 422 mit der
    Stelle - nie den rohen Pydantic-Text (AUDIT.md #46, test_fehlermeldungen)."""
    from pydantic import ValidationError
    from models.sales import SalesQuoteCreate
    from routes.sales import _kopierte_position, _ungueltige_angaben

    items = [{"position_number": 1, "article_id": "a1", "article_name": "Beutel"},
             {"position_number": 7, "article_id": "a2", "article_name": "Folie", "width": "breit"}]
    with pytest.raises(ValidationError) as fehler:
        SalesQuoteCreate(customer_id="k1", items=[_kopierte_position(i) for i in items])
    text = _ungueltige_angaben(fehler.value, items)
    assert text == "Position 7: width"
    assert "breit" not in text and "pydantic" not in text and "input" not in text


def test_hinweis_steht_nicht_auf_dem_bestell_pdf():
    from services.pdf_service import PDFService

    html = PDFService().generate_purchase_order_html(
        {"order_number": "BEST-NEU-1", "quote_number": "ANG-KOPIE-1", "items": [],
         "copied_from_quote_number": "ANG-ORIGINAL-7", "vorherige_bestellungen": ["BEST-ALT-9"]},
        {"id": "l-1", "company": "Lieferant GmbH"})
    assert "BEST-NEU-1" in html
    assert "ANG-ORIGINAL-7" not in html and "BEST-ALT-9" not in html


def test_oberflaeche():
    seite = (FRONTEND / "sales" / "SalesQuoteDetailPage.js").read_text(encoding="utf-8")
    assert "/copy-for-new-order`" in seite and "?freigeben=bestellen" in seite
    assert "onApproved={nachFreigabe}" in seite and "/copies`" in seite
    # Erst die Bestellungen, dann die Freigabe: ein bestelltes Angebot ist frei-
    # gegeben, und sonst landete man beim 409 statt bei der Kopie.
    rumpf = seite[seite.index("const convertToPurchaseOrder = "):]
    assert rumpf.index("bestehendeBestellungen()") < rumpf.index("quote.approved")
    modal = (FRONTEND / "sales" / "quote" / "ApprovalModal.js").read_text(encoding="utf-8")
    assert modal.index("await onApproved()") < modal.index("onClose();\n      onDataRefresh();")
    kopf = (FRONTEND / "purchase" / "purchase-order-detail" / "PurchaseOrderHeader.js").read_text(encoding="utf-8")
    assert "kopie-herkunft-badge" in kopf


# ---------------------------------------------------------------------------
# Integration
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    try:
        s = sitzung()
    except requests.RequestException as exc:
        pytest.skip(f"Backend nicht erreichbar: {exc}")
    d = Testdaten(s, "TEST_KopieNeuBestellen")
    yield d
    d.aufraeumen()


def _kopieren(daten, angebot_id):
    return daten.s.post(f"{BASE_URL}/api/sales-quotes/{angebot_id}/copy-for-new-order",
                        timeout=TIMEOUT)


def test_kopie_und_neue_bestellung(daten):
    angebot = daten.angebot()
    daten.freigeben(angebot["id"])
    erste = daten.bestellen(angebot["id"])
    original = daten.lesen(f"/api/sales-quotes/{angebot['id']}")

    # Ein zweiter Bestellsatz am Original geht weiterhin nicht.
    zweiter = daten.s.post(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/convert-to-purchase-order",
                           timeout=TIMEOUT)
    assert zweiter.status_code == 409

    r = _kopieren(daten, angebot["id"])
    assert r.status_code == 200, r.text
    daten.merken(f"/api/sales-quotes/{r.json()['id']}")
    assert r.json()["vorherige_bestellungen"] == [erste["order_number"]]

    kopie = daten.lesen(f"/api/sales-quotes/{r.json()['id']}")
    assert kopie["quote_number"] != original["quote_number"]
    assert kopie["project_number"] != original["project_number"]
    assert (kopie["status"], kopie["approved"]) == ("draft", False)
    assert kopie["copied_from_quote_id"] == angebot["id"]
    assert kopie["copied_from_quote_number"] == original["quote_number"]
    assert kopie["vorherige_bestellungen"] == [erste["order_number"]]
    assert len(kopie["items"]) == len(original["items"])
    assert {p["id"] for p in kopie["items"]}.isdisjoint({p["id"] for p in original["items"]})
    assert all(p.get("selected_quantity") is None for p in kopie["items"])

    # Original und seine Bestellung bleiben unberührt.
    nachher = daten.lesen(f"/api/sales-quotes/{angebot['id']}")
    assert (nachher["status"], nachher["approved"]) == (original["status"], original["approved"])
    assert [p["id"] for p in nachher["items"]] == [p["id"] for p in original["items"]]
    kopien = daten.lesen(f"/api/sales-quotes/{angebot['id']}/copies")
    assert [k["quote_number"] for k in kopien] == [kopie["quote_number"]]

    # Ohne Freigabe keine Bestellung, danach über den normalen Weg - mit Hinweis.
    ohne = daten.s.post(f"{BASE_URL}/api/sales-quotes/{kopie['id']}/convert-to-purchase-order",
                        timeout=TIMEOUT)
    assert ohne.status_code == 400
    daten.freigeben(kopie["id"])
    neue = daten.bestellen(kopie["id"])
    assert neue["order_number"] != erste["order_number"]
    assert neue["sales_quote_id"] == kopie["id"]
    assert neue["copied_from_quote_number"] == original["quote_number"]
    assert neue["vorherige_bestellungen"] == [erste["order_number"]]
    # Die Bestellung des Originals trägt keinen solchen Hinweis.
    assert not daten.lesen(f"/api/purchase-orders/{erste['id']}").get("vorherige_bestellungen")


def test_ohne_bestellung_keine_kopie_und_keine_nummer(daten):
    angebot = daten.lesen(f"/api/sales-quotes/{daten.angebot()['id']}")
    kunde_id = angebot["customer_id"]
    vorher = daten.s.get(f"{BASE_URL}/api/sales-quotes", params={"q": angebot["customer_name"]},
                         timeout=TIMEOUT).json()
    r = _kopieren(daten, angebot["id"])
    assert r.status_code == 409, r.text
    nachher = daten.s.get(f"{BASE_URL}/api/sales-quotes", params={"q": angebot["customer_name"]},
                          timeout=TIMEOUT).json()
    assert len([q for q in nachher if q["customer_id"] == kunde_id]) == \
        len([q for q in vorher if q["customer_id"] == kunde_id])
    assert _kopieren(daten, "gibt-es-nicht").status_code == 404


def test_ohne_recht_zum_anlegen_403(daten):
    angebot = daten.angebot()
    daten.freigeben(angebot["id"])
    daten.bestellen(angebot["id"])

    email = f"kopie-{uuid.uuid4().hex[:8]}@example.com"
    passwort = "Kopie-Test-" + uuid.uuid4().hex[:10]
    r = daten.s.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": email, "password": passwort, "role": "employee", "first_name": "K", "last_name": "T",
        "permissions": {"can_view_sales": True, "can_edit_sales": True},
    })
    assert r.status_code in (200, 201), r.text
    daten.merken(f"/api/users/{r.json()['id']}")
    m = requests.Session()
    login = m.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": passwort}, timeout=TIMEOUT)
    assert login.status_code == 200, login.text
    m.headers.update({"Authorization": f"Bearer {login.json()['access_token']}"})
    assert m.post(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/copy-for-new-order",
                  timeout=TIMEOUT).status_code == 403
