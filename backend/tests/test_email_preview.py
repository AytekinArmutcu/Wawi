"""
Tests für die E-Mail-Vorschau von Angebot, Auftragsbestätigung und Bestellung.

Bis dahin gab es eine Vorschau nur für Einkaufsanfragen; Angebot/AB/Bestellung
liessen sich nur durch echtes Versenden prüfen (und damit nur mit
RESEND_API_KEY). Die Vorschau rendert dasselbe HTML wie der Versand — beide
gehen durch `render_quote_email` bzw. `render_purchase_order_email` — schickt
aber nichts raus.
"""
import os
import uuid

import pytest
import requests
from _testdaten import bestellungen_direkt_entfernen, api_oder_direkt

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN_CREDS = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}

TIMEOUT = 30


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


@pytest.fixture(scope="module")
def documents(session):
    """Kunde, Lieferant und eine Bestellung samt Schatten-Angebot und AB.

    `quick-create` mit `create_sales_quote` liefert alle drei Belegarten in
    einem Rutsch. Nummern werden explizit gesetzt, weil die Generatoren
    Dokumente zählen und von anderen Suites zurückgelassene Datensätze sonst zu
    einem Duplicate-Key führen (siehe test_samples.py).
    """
    suffix = uuid.uuid4().hex[:6]
    created = {}
    try:
        cust = session.post(f"{BASE_URL}/api/customers", json={
            "customer_number": f"K-MAIL-{suffix}",
            "first_name": "Vorschau", "last_name": f"Kunde_{suffix}",
            "company": f"Vorschau GmbH {suffix}",
        }, timeout=TIMEOUT)
        assert cust.status_code == 200, cust.text
        created["customer"] = cust.json()

        sup = session.post(f"{BASE_URL}/api/suppliers", json={
            "supplier_number": f"L-MAIL-{suffix}", "name": f"Vorschau Lieferant {suffix}",
        }, timeout=TIMEOUT)
        assert sup.status_code == 200, sup.text
        created["supplier"] = sup.json()

        order = session.post(f"{BASE_URL}/api/purchase-orders/quick-create", json={
            "customer_id": created["customer"]["id"],
            "supplier_id": created["supplier"]["id"],
            "status_target": "ordered",
            "create_sales_quote": True,
            "items": [{
                "article_id": f"art-{suffix}",
                "article_name": "Vorschau-Beutel",
                "quantity": 5000,
                "purchase_price_per_1000": 100,
                "sales_price_per_1000": 150,
                "width": 200, "length": 300,
                "material": "pet", "material_thickness": 80,
            }],
        }, timeout=TIMEOUT)
        assert order.status_code == 200, order.text
        body = order.json()
        created["order_id"] = body["order_id"]
        created["quote_id"] = body.get("sales_quote_id")
        assert created["quote_id"], "quick-create hat kein Schatten-Angebot geliefert"

        confirmations = session.get(f"{BASE_URL}/api/order-confirmations", timeout=TIMEOUT).json()
        rows = confirmations if isinstance(confirmations, list) else confirmations.get("items", [])
        match = next((c for c in rows if c.get("purchase_order_id") == created["order_id"]), None)
        created["confirmation_id"] = match["id"] if match else None

        yield created
    finally:
        if created.get("order_id"):
            session.delete(f"{BASE_URL}/api/purchase-orders/{created['order_id']}", timeout=TIMEOUT)
            bestellungen_direkt_entfernen([created["order_id"]])
        if created.get("quote_id"):
            session.delete(f"{BASE_URL}/api/sales-quotes/{created['quote_id']}", timeout=TIMEOUT)
        if created.get("confirmation_id"):
            api_oder_direkt(session.delete(f"{BASE_URL}/api/order-confirmations/{created['confirmation_id']}", timeout=TIMEOUT), "order_confirmations", created['confirmation_id'])
        if created.get("supplier"):
            session.delete(f"{BASE_URL}/api/suppliers/{created['supplier']['id']}", timeout=TIMEOUT)
        if created.get("customer"):
            session.delete(f"{BASE_URL}/api/customers/{created['customer']['id']}", timeout=TIMEOUT)


def _preview(session, path, **payload):
    return session.post(f"{BASE_URL}/api{path}", json=payload, timeout=TIMEOUT)


# ---------------------------------------------------------------------------
# Angebot
# ---------------------------------------------------------------------------

def test_quote_preview_returns_html(session, documents):
    r = _preview(session, f"/sales-quotes/{documents['quote_id']}/email-preview")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["html"].strip(), "leeres Vorschau-HTML"
    # Seit 2026-10-13 ein reines Anschreiben (CLAUDE.md 5.9c): die Positionen
    # stehen nur noch im PDF.
    assert "Vorschau-Beutel" not in body["html"], "Position gehoert ins PDF, nicht in die Mail"
    assert "freibleibendes Angebot" in body["html"]
    assert body["subject"].startswith("Angebot ")
    assert body["attachment_name"].endswith(".pdf")


def test_quote_preview_includes_custom_message(session, documents):
    marker = f"Testnachricht {uuid.uuid4().hex[:8]}"
    r = _preview(session, f"/sales-quotes/{documents['quote_id']}/email-preview", message=marker)
    assert r.status_code == 200, r.text
    assert marker in r.json()["html"], "eigener Nachrichtentext fehlt in der Vorschau"


def test_quote_preview_needs_no_recipient(session, documents):
    """Der Versand verlangt recipient_email (400) – die Vorschau darf das nicht."""
    preview = _preview(session, f"/sales-quotes/{documents['quote_id']}/email-preview")
    assert preview.status_code == 200

    send = session.post(
        f"{BASE_URL}/api/sales-quotes/{documents['quote_id']}/send-email",
        json={}, timeout=TIMEOUT,
    )
    assert send.status_code == 400, "Versand ohne Empfänger müsste abgelehnt werden"


def test_quote_preview_respects_language(session, documents):
    de = _preview(session, f"/sales-quotes/{documents['quote_id']}/email-preview", language="de")
    en = _preview(session, f"/sales-quotes/{documents['quote_id']}/email-preview", language="en")
    assert de.status_code == 200 and en.status_code == 200
    assert de.json()["language"] == "de"
    assert en.json()["language"] == "en"


def test_quote_preview_unknown_id_404(session):
    r = _preview(session, f"/sales-quotes/{uuid.uuid4()}/email-preview")
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Auftragsbestätigung
# ---------------------------------------------------------------------------

def test_confirmation_preview_returns_html(session, documents):
    if not documents.get("confirmation_id"):
        pytest.skip("keine Auftragsbestätigung angelegt")
    r = _preview(session, f"/order-confirmations/{documents['confirmation_id']}/email-preview")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["html"].strip()
    assert body["subject"].startswith("Auftragsbestätigung ")


def test_confirmation_preview_unknown_id_404(session):
    r = _preview(session, f"/order-confirmations/{uuid.uuid4()}/email-preview")
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Bestellung
# ---------------------------------------------------------------------------

def test_purchase_order_preview_returns_html(session, documents):
    r = _preview(session, f"/purchase-orders/{documents['order_id']}/email-preview")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["html"].strip()
    # Seit 2026-10-13 ein Anschreiben (CLAUDE.md 5.9c): die Positionen stehen
    # nur noch im PDF, die Mail nennt die Nummer.
    assert "Vorschau-Beutel" not in body["html"], "Position gehoert ins PDF, nicht in die Mail"
    assert "anbei unsere Bestellung BEST-" in body["html"]
    assert body["subject"].startswith("Bestellung ")
    assert body["attachment_name"].startswith("Bestellung_")


def test_purchase_order_preview_includes_custom_message(session, documents):
    marker = f"Lieferhinweis {uuid.uuid4().hex[:8]}"
    r = _preview(session, f"/purchase-orders/{documents['order_id']}/email-preview", message=marker)
    assert r.status_code == 200, r.text
    assert marker in r.json()["html"]


def test_purchase_order_preview_unknown_id_404(session):
    r = _preview(session, f"/purchase-orders/{uuid.uuid4()}/email-preview")
    assert r.status_code == 404


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
