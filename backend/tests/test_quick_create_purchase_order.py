"""
E2E Test: POST /purchase-orders/quick-create
- Mit + ohne Schatten-Sales-Quote
- Status draft vs. ordered (Letzteres → OrderConfirmation auto-erstellt)
- Variants werden im Artikel angelegt (Fingerprint-Auflösung)
- Validierungen: customer_id, supplier_id, items required
"""
import os
import requests

API = os.environ.get("REACT_APP_BACKEND_URL")
if not API:
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL="):
                API = line.split("=", 1)[1].strip()
                break
API = (API or "").rstrip("/")
BASE = f"{API}/api"


def hdr(tok):
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


def main():
    tok = requests.post(
        f"{BASE}/auth/login",
        json={"email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"), "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")},
    ).json()["access_token"]

    custs = requests.get(f"{BASE}/customers", headers=hdr(tok)).json()
    cust_id = (custs if isinstance(custs, list) else custs.get("items", custs.get("customers", [])))[0]["id"]

    sups = requests.get(f"{BASE}/suppliers", headers=hdr(tok)).json()
    sup_list = sups if isinstance(sups, list) else sups.get("items", sups.get("suppliers", []))
    if not sup_list:
        # Create a test supplier
        r = requests.post(f"{BASE}/suppliers", json={"name": "Test-Lieferant"}, headers=hdr(tok))
        assert r.ok, r.text
        sup_id = r.json().get("supplier", r.json()).get("id")
    else:
        sup_id = sup_list[0]["id"]

    # Eigenen Artikel anlegen
    r = requests.post(
        f"{BASE}/articles",
        json={"name": "Quick-PO-Test-Artikel", "article_number": "QPT-001", "variants": []},
        headers=hdr(tok),
    )
    assert r.ok, r.text
    art_id = (r.json().get("article") or r.json())["id"]

    # 1. Test: draft, ohne Sales-Quote
    payload_draft = {
        "customer_id": cust_id,
        "supplier_id": sup_id,
        "status_target": "draft",
        "create_sales_quote": False,
        "delivery_week": 12,
        "delivery_year": 2026,
        "items": [{
            "article_id": art_id,
            "article_name": "Quick-PO-Test-Artikel",
            "quantity": 1000,
            "purchase_price_per_1000": 30.0,
            "sales_price_per_1000": 50.0,
            "material": "ldpe",
            "material_thickness": 50,
            "material_look": "glossy",
            "print_sides": "two_sided",
            "color_count": "4",
            "print_motif": "abstract",
            "width": 100,
            "length": 200,
        }],
    }
    r = requests.post(f"{BASE}/purchase-orders/quick-create", json=payload_draft, headers=hdr(tok))
    assert r.ok, r.text
    res1 = r.json()
    assert res1.get("order_id") and res1.get("order_number")
    assert res1.get("sales_quote_id") is None
    po1 = requests.get(f"{BASE}/purchase-orders/{res1['order_id']}", headers=hdr(tok)).json()
    assert po1["status"] == "draft", po1
    assert po1["supplier_id"] == sup_id
    assert po1["customer_id"] == cust_id
    # Variant wurde im Artikel angelegt
    vid = po1["items"][0].get("variant_id")
    assert vid, "variant_id fehlt"
    print(f"✓ Draft-PO mit Auto-Variant: {res1['order_number']} (variant_id={vid})")

    # 2. Test: ordered + Sales-Quote
    payload_full = {
        **payload_draft,
        "status_target": "ordered",
        "create_sales_quote": True,
    }
    r = requests.post(f"{BASE}/purchase-orders/quick-create", json=payload_full, headers=hdr(tok))
    assert r.ok, r.text
    res2 = r.json()
    assert res2.get("sales_quote_id"), res2
    po2 = requests.get(f"{BASE}/purchase-orders/{res2['order_id']}", headers=hdr(tok)).json()
    assert po2["status"] == "ordered", po2
    assert po2["sales_quote_id"] == res2["sales_quote_id"]
    # Bei "ordered" sollte eine OrderConfirmation erstellt sein
    ocs = requests.get(f"{BASE}/order-confirmations", headers=hdr(tok)).json()
    oc_list = ocs if isinstance(ocs, list) else ocs.get("items", [])
    matched_oc = [oc for oc in oc_list if oc.get("purchase_order_id") == res2["order_id"]]
    assert matched_oc, f"Order-Confirmation für ordered PO fehlt"
    # Sales-Quote sollte approved sein
    q = requests.get(f"{BASE}/sales-quotes/{res2['sales_quote_id']}", headers=hdr(tok)).json()
    assert q.get("approved") is True
    print(f"✓ Ordered-PO + Schatten-Quote + OrderConfirmation: PO={res2['order_number']}, Quote={q['quote_number']}, OC={matched_oc[0]['confirmation_number']}")

    # 3. Validation: missing supplier
    bad = {**payload_draft, "supplier_id": ""}
    r = requests.post(f"{BASE}/purchase-orders/quick-create", json=bad, headers=hdr(tok))
    assert r.status_code == 400, r.text
    print("✓ Fehlender Lieferant → 400")

    # 4. Validation: empty items
    bad = {**payload_draft, "items": []}
    r = requests.post(f"{BASE}/purchase-orders/quick-create", json=bad, headers=hdr(tok))
    assert r.status_code == 400, r.text
    print("✓ Keine Positionen → 400")

    # 5. Validation: invalid quantity
    bad = {**payload_draft, "items": [{**payload_draft["items"][0], "quantity": 0}]}
    r = requests.post(f"{BASE}/purchase-orders/quick-create", json=bad, headers=hdr(tok))
    assert r.status_code == 400, r.text
    print("✓ quantity=0 → 400")

    # Cleanup
    for oid in [res1["order_id"], res2["order_id"]]:
        requests.delete(f"{BASE}/purchase-orders/{oid}", headers=hdr(tok))
    requests.delete(f"{BASE}/articles/{art_id}", headers=hdr(tok))

    print("\n✅ Quick-Create-Purchase-Order Endpoint funktioniert")


if __name__ == "__main__":
    main()
