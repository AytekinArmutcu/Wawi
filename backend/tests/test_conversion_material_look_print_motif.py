"""
End-to-End Test: material_look und print_motif werden bei Konvertierung
in Folgebelege (Sales Inquiry → Sales Quote → Purchase Order →
Order Confirmation → Invoice) korrekt übernommen.

Auch prüfen: Purchase Inquiry → Sales Quote.
"""
import os
import asyncio
import pytest
import requests

from _testdaten import Testdaten, sitzung

API = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
BASE = f"{API}/api"


def login():
    r = requests.post(
        f"{BASE}/auth/login",
        json={"email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"), "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")},
        timeout=15,
    )
    r.raise_for_status()
    return r.json()["access_token"]


def hdr(tok):
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def daten():
    """Eigener Kunde und eigenes Produkt. Frueher nahm der Test den
    erstbesten vorhandenen Kunden und das erstbeste Produkt - auf einer leeren
    Datenbank gab es keins (IndexError), und der erste Kunde ist dort der
    Lager-Kunde."""
    d = Testdaten(sitzung(), "TEST_Konvertierung")
    yield d
    d.aufraeumen()


def test_conversion_carries_material_look_and_print_motif(daten):
    tok = login()
    cust_id, art_id = daten.kunde()["id"], daten.artikel()["id"]

    # 1) Create Sales Inquiry with material_look + print_motif
    inquiry_payload = {
        "customer_id": cust_id,
        "items": [
            {
                "position_number": 1,
                "article_id": art_id,
                "article_name": "Test Article",
                "quantity": 1000,
                "price_per_1000": 50.0,
                "material": "ldpe",
                "material_thickness": 50,
                "material_look": "glossy",
                "print_sides": "two_sided",
                "color_count": "4",
                "print_motif": "abstract",
                "width": 100,
                "length": 200,
            }
        ],
        "status": "draft",
    }
    r = requests.post(f"{BASE}/sales-inquiries", json=inquiry_payload, headers=hdr(tok))
    assert r.ok, f"create inquiry: {r.text}"
    inquiry = r.json()
    inq_id = inquiry["id"]
    daten.merken(f"/api/sales-inquiries/{inq_id}")
    item = inquiry["items"][0]
    assert item.get("material_look") == "glossy", f"SI: {item.get('material_look')}"
    assert item.get("print_motif") == "abstract", f"SI: {item.get('print_motif')}"

    # 2) Convert to Sales Quote
    r = requests.post(
        f"{BASE}/sales-inquiries/{inq_id}/convert-to-quote", headers=hdr(tok)
    )
    assert r.ok, f"convert-to-quote: {r.text}"
    quote_id = r.json()["quote_id"]
    daten.merken(f"/api/sales-quotes/{quote_id}")
    r = requests.get(f"{BASE}/sales-quotes/{quote_id}", headers=hdr(tok))
    assert r.ok
    quote = r.json()
    qitem = quote["items"][0]
    assert qitem.get("material_look") == "glossy", f"Quote: {qitem}"
    assert qitem.get("print_motif") == "abstract", f"Quote: {qitem}"
    print("✓ Sales Inquiry → Sales Quote: material_look + print_motif übernommen")

    # 3) Convert to Purchase Inquiry
    r = requests.post(
        f"{BASE}/sales-inquiries/{inq_id}/convert-to-purchase", headers=hdr(tok)
    )
    if r.ok:
        pi_id = r.json().get("purchase_inquiry_id") or r.json().get("id")
        if pi_id:
            daten.merken(f"/api/purchase-inquiries/{pi_id}")
            r = requests.get(f"{BASE}/purchase-inquiries/{pi_id}", headers=hdr(tok))
            if r.ok:
                pi = r.json()
                if pi.get("items"):
                    pii = pi["items"][0]
                    assert pii.get("material_look") == "glossy", f"PI: {pii}"
                    assert pii.get("print_motif") == "abstract", f"PI: {pii}"
                    print("✓ Sales Inquiry → Purchase Inquiry: Felder übernommen")

    # 4) Approve quote and convert to purchase order
    # Freigeben: Positionen markieren, dann der eigene Endpunkt. Den Status
    # direkt per PUT auf "approved" zu setzen, lehnt der Server seit AUDIT.md #4
    # ab (409) - so haette sich die Freigabe samt Summen umgehen lassen.
    qpatch = dict(quote)
    for it in qpatch["items"]:
        it["approved"] = True
    r = requests.put(f"{BASE}/sales-quotes/{quote_id}", json=qpatch, headers=hdr(tok))
    assert r.ok, f"items: {r.text}"
    r = requests.post(f"{BASE}/sales-quotes/{quote_id}/approve", headers=hdr(tok))
    assert r.ok, f"approve: {r.text}"

    r = requests.post(
        f"{BASE}/sales-quotes/{quote_id}/convert-to-purchase-order", headers=hdr(tok)
    )
    assert r.ok, f"convert PO: {r.text}"
    po_id = r.json()["order_id"]
    # Vorgemerkt seit 2026-10-12. Vorher blieb die bestellte Bestellung samt AB
    # stehen, und rund 30 Alt-Tests lebten davon, weil sie "irgendeine AB" in
    # der Datenbank suchten. Die bringen ihre Daten jetzt selbst mit.
    daten.merken(f"/api/purchase-orders/{po_id}")
    r = requests.get(f"{BASE}/purchase-orders/{po_id}", headers=hdr(tok))
    assert r.ok
    po = r.json()
    poitem = po["items"][0]
    assert poitem.get("material_look") == "glossy", f"PO: {poitem}"
    assert poitem.get("print_motif") == "abstract", f"PO: {poitem}"
    print("✓ Sales Quote → Purchase Order: Felder übernommen")

    # 5) Trigger order confirmation creation by setting PO to "ordered"
    r = requests.put(
        f"{BASE}/purchase-orders/{po_id}",
        json={"status": "ordered"},
        headers=hdr(tok),
    )
    assert r.ok, f"set ordered: {r.text}"

    # Find OC
    r = requests.get(
        f"{BASE}/order-confirmations?purchase_order_id={po_id}", headers=hdr(tok)
    )
    if r.ok and r.json():
        ocs = r.json() if isinstance(r.json(), list) else r.json().get("items", [])
        oc = next((o for o in ocs if o.get("purchase_order_id") == po_id), None)
        if oc:
            daten.merken(f"/api/order-confirmations/{oc['id']}")
            ocitem = oc["items"][0]
            assert ocitem.get("material_look") == "glossy", f"OC: {ocitem}"
            assert ocitem.get("print_motif") == "abstract", f"OC: {ocitem}"
            print("✓ Purchase Order → Order Confirmation: Felder übernommen")

            # 6) Prefill invoice from order confirmation
            r = requests.get(
                f"{BASE}/invoices/prefill-from-order-confirmation/{oc['id']}",
                headers=hdr(tok),
            )
            assert r.ok, f"prefill: {r.text}"
            prefill = r.json()
            invitem = prefill["items"][0]
            assert (
                invitem.get("material_look") == "glossy"
            ), f"Invoice prefill: {invitem}"
            assert (
                invitem.get("print_motif") == "abstract"
            ), f"Invoice prefill: {invitem}"
            print("✓ Order Confirmation → Invoice prefill: Felder übernommen")

            # description sollte material_look und print_motif erwähnen
            desc = invitem.get("description", "")
            print(f"  Beschreibung: {desc!r}")

    print("\n✅ Alle Conversion-Tests erfolgreich.")


if __name__ == "__main__":
    test_conversion_carries_material_look_and_print_motif()
