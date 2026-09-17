"""
End-to-End Test: Approval-Modal wendet Material- und Druck-Alternativen
auf die Quote-Items an. Anschließend konvertiert -> Purchase-Order.
Prüft, dass die FREIGEGEBENE Alternative (nicht das Original) in der
Bestellung landet.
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
    items_list = custs if isinstance(custs, list) else custs.get("items", custs.get("customers", []))
    cust_id = items_list[0]["id"]
    arts = requests.get(f"{BASE}/articles", headers=hdr(tok)).json()
    art_list = arts if isinstance(arts, list) else arts.get("items", arts.get("articles", []))
    art_id = art_list[0]["id"]

    # 1) Sales Inquiry mit Original (LDPE/glossy/abstract) + Material-Alt (HDPE/matte) + Print-Alt (one_sided/2/logo)
    inquiry = {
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
                "material_alternatives": [
                    {"material": "hdpe", "material_thickness": 30, "material_look": "matte"},
                ],
                "print_alternatives": [
                    {"print_sides": "one_sided", "color_count": "2", "print_motif": "logo"},
                ],
            }
        ],
        "status": "draft",
    }
    r = requests.post(f"{BASE}/sales-inquiries", json=inquiry, headers=hdr(tok))
    assert r.ok, r.text
    inq_id = r.json()["id"]

    # 2) Convert -> Quote
    r = requests.post(
        f"{BASE}/sales-inquiries/{inq_id}/convert-to-quote", headers=hdr(tok)
    )
    assert r.ok, r.text
    quote_id = r.json()["quote_id"]
    quote = requests.get(f"{BASE}/sales-quotes/{quote_id}", headers=hdr(tok)).json()
    assert (quote["items"][0].get("material_alternatives") or []), "Material-Alt fehlt im Quote"
    assert (quote["items"][0].get("print_alternatives") or []), "Print-Alt fehlt im Quote"
    print("✓ Quote enthält Material- und Druck-Alternativen")

    # 3) Simuliere Approval-Modal: User wählt Alt 0 (Material) + Alt 0 (Druck)
    items = quote["items"]
    mat_alt = items[0]["material_alternatives"][0]
    print_alt = items[0]["print_alternatives"][0]

    items[0] = {
        **items[0],
        # Overrides direkt aus Alternative kopiert (wie ApprovalModal es macht):
        "material": mat_alt["material"],
        "material_thickness": mat_alt["material_thickness"],
        "material_look": mat_alt["material_look"],
        "print_sides": print_alt["print_sides"],
        "color_count": print_alt["color_count"],
        "print_motif": print_alt["print_motif"],
        "approved": True,
        "selected_quantity": 1000,
        "selected_material_alt": 0,
        "selected_print_alt": 0,
    }

    r = requests.put(
        f"{BASE}/sales-quotes/{quote_id}",
        json={"items": items, "subtotal": 50.0, "tax_amount": 9.5, "total_amount": 59.5},
        headers=hdr(tok),
    )
    assert r.ok, r.text

    r = requests.post(f"{BASE}/sales-quotes/{quote_id}/approve", headers=hdr(tok))
    assert r.ok, r.text
    print("✓ Quote freigegeben mit Alt-Auswahl")

    # 4) Convert -> Purchase Order
    r = requests.post(
        f"{BASE}/sales-quotes/{quote_id}/convert-to-purchase-order", headers=hdr(tok)
    )
    assert r.ok, r.text
    po_id = r.json()["order_id"]
    po = requests.get(f"{BASE}/purchase-orders/{po_id}", headers=hdr(tok)).json()
    poitem = po["items"][0]

    # Prüfe: Bestellung hat die ALTERNATIVE-Werte, nicht das Original
    assert poitem.get("material") == "hdpe", f"Material: {poitem.get('material')} (sollte hdpe)"
    assert poitem.get("material_thickness") == 30, f"Dicke: {poitem.get('material_thickness')}"
    assert poitem.get("material_look") == "matte", f"Optik: {poitem.get('material_look')}"
    assert poitem.get("print_sides") == "one_sided", f"Sides: {poitem.get('print_sides')}"
    assert poitem.get("color_count") == "2", f"Color: {poitem.get('color_count')}"
    assert poitem.get("print_motif") == "logo", f"Motiv: {poitem.get('print_motif')}"

    # Alternatives + selected_* sollten im PO entfernt sein
    assert not poitem.get("material_alternatives"), "material_alternatives im PO sollte leer sein"
    assert not poitem.get("print_alternatives"), "print_alternatives im PO sollte leer sein"

    print("✓ Bestellung enthält freigegebene Alternative-Werte (Material: hdpe/matte, Druck: one_sided/2/logo)")
    print("\n✅ Approval-Modal Alt-Auswahl Pipeline funktioniert")


if __name__ == "__main__":
    main()
