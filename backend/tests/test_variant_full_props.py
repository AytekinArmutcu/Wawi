"""
Test: Beim Speichern einer Sales-Inquiry mit material_look, print_motif und
template_values wird die Variante mit DIESEN Feldern im Artikel angelegt
(nicht nur material/print_sides etc.).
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

    # Fresh article so we control the variants
    art_payload = {
        "name": "Variant-Spec-Test",
        "article_number": "VST-001",
        "variants": [],
    }
    r = requests.post(f"{BASE}/articles", json=art_payload, headers=hdr(tok))
    assert r.ok, r.text
    art = r.json().get("article") or r.json()
    art_id = art["id"]

    # Create Sales Inquiry with template_values + material_look + print_motif
    inquiry = {
        "customer_id": cust_id,
        "items": [
            {
                "position_number": 1,
                "article_id": art_id,
                "article_name": "Variant-Spec-Test",
                "quantity": 1000,
                "price_per_1000": 10.0,
                "material": "ldpe",
                "material_thickness": 50,
                "material_look": "glossy",
                "print_sides": "two_sided",
                "color_count": "4",
                "print_motif": "abstract",
                "width": 100,
                "length": 200,
                "template_id": None,
                "template_version": None,
                "template_values": {"foo": "bar", "qty": 42},
            }
        ],
        "status": "draft",
    }
    r = requests.post(f"{BASE}/sales-inquiries", json=inquiry, headers=hdr(tok))
    assert r.ok, r.text
    inq = r.json()
    variant_id = inq["items"][0].get("variant_id")
    assert variant_id, "Variante wurde nicht erzeugt"

    # Reload article and inspect the variant
    r = requests.get(f"{BASE}/articles/{art_id}", headers=hdr(tok))
    assert r.ok
    art_after = r.json()
    variants = art_after.get("variants", [])
    matched = next((v for v in variants if v.get("id") == variant_id), None)
    assert matched is not None, f"Variante nicht gefunden: {variants}"

    # Check all fields are saved in the variant
    assert matched.get("material") == "ldpe", matched
    assert matched.get("material_look") == "glossy", matched
    assert matched.get("print_motif") == "abstract", matched
    assert matched.get("template_values") == {"foo": "bar", "qty": 42}, matched
    print("✓ Variante hat material_look, print_motif und template_values gespeichert")

    # Now create a SECOND inquiry with identical properties -> should reuse variant
    r2 = requests.post(f"{BASE}/sales-inquiries", json=inquiry, headers=hdr(tok))
    assert r2.ok, r2.text
    new_variant_id = r2.json()["items"][0].get("variant_id")
    assert new_variant_id == variant_id, f"Variant-Reuse fehlgeschlagen: {new_variant_id} != {variant_id}"
    print("✓ Identische Properties → bestehende Variante wird wiederverwendet (kein Duplikat)")

    # Third inquiry with DIFFERENT material_look -> should create a new variant
    inquiry3 = {**inquiry, "items": [{**inquiry["items"][0], "material_look": "matte"}]}
    r3 = requests.post(f"{BASE}/sales-inquiries", json=inquiry3, headers=hdr(tok))
    assert r3.ok, r3.text
    third_variant_id = r3.json()["items"][0].get("variant_id")
    assert third_variant_id != variant_id, "Andere material_look sollte neue Variante geben"
    print("✓ Geänderte material_look → neue Variante (Fingerprint korrekt)")

    # Cleanup
    requests.delete(f"{BASE}/articles/{art_id}", headers=hdr(tok))
    print("\n✅ Variant-Persistenz für material_look/print_motif/template_values funktioniert")


if __name__ == "__main__":
    main()
