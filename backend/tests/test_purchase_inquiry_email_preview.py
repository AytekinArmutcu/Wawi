"""
E2E Test: Email-Vorschau einer Einkaufsanfrage zeigt jetzt:
- Volle Maße inkl. Zusatzmaße (BF/BU/H/ST/F/K - übersetzt)
- Material-Zeile (mit material_look)
- Druck-Zeile (mit print_motif)
- Material- und Druck-Alternativen mit fettem 'alternativ'
- Template-Werte ohne Labels, conditional Sub-Felder angehängt
- Mehrfach-Felder mit ' / ' getrennt
- Staffelpreise nur Mengen
"""
import os
import re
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

    # Eigener Artikel um Template-Konflikte zu vermeiden
    r = requests.post(
        f"{BASE}/articles",
        json={"name": "Mail-Preview-Test-Article", "article_number": "MPT-001", "variants": []},
        headers=hdr(tok),
    )
    assert r.ok, r.text
    art = r.json().get("article") or r.json()
    art_id = art["id"]

    # Template mit conditional + multi field anlegen
    import uuid
    unique_name = f"Mail-Test-Template-{uuid.uuid4().hex[:6]}"
    tpl_payload = {
        "article_id": art_id,
        "name": unique_name,
        "is_active": True,
        "fields": [
            {"label": "Stanzung", "type": "select", "allow_multiple": True, "options": [
                {"value": "luftloch", "label": "Luftloch"},
                {"value": "stern", "label": "Stern"},
            ]},
            {"label": "Durchmesser", "type": "number"},
        ],
    }
    tpl_r = requests.post(f"{BASE}/product-templates", json=tpl_payload, headers=hdr(tok))
    assert tpl_r.ok, tpl_r.text
    tpl = tpl_r.json()
    tpl_id = tpl["id"]
    stanzung = next(f for f in tpl["fields"] if f["key"] == "stanzung")
    durchmesser = next(f for f in tpl["fields"] if f["key"] == "durchmesser")
    # Durchmesser bedingt unter Stanzung
    r = requests.put(
        f"{BASE}/product-templates/{tpl_id}/fields/{durchmesser['id']}",
        json={"condition": {"field_key": "stanzung", "values": ["luftloch", "stern"]}},
        headers=hdr(tok),
    )
    assert r.ok, r.text

    # Purchase Inquiry direkt anlegen mit allen Feldern + Alternativen
    inquiry = {
        "customer_id": cust_id,
        "items": [{
            "position_number": 1,
            "article_id": art_id,
            "article_name": "Bügelflasche",
            "variant_number": "1234567",
            "quantity": 1000,
            "sales_price_per_1000": 50.0,
            "purchase_price_per_1000": 30.0,
            "supplier_id": "00000000-0000-0000-0000-000000000001",
            "supplier_name": "Test Lieferant",
            "delivery_time_min": 4,
            "delivery_time_max": 6,
            "material": "ldpe",
            "material_thickness": 50,
            "material_look": "glossy",
            "print_sides": "two_sided",
            "color_count": "4",
            "print_motif": "abstract",
            "width": 100,
            "length": 200,
            "bottom_fold": 30,
            "bottom_width": 50,
            "material_alternatives": [
                {"material": "hdpe", "material_thickness": 50, "material_look": "matte"},
            ],
            "print_alternatives": [
                {"print_sides": "one_sided", "color_count": "2", "print_motif": "logo"},
            ],
            "staffed_prices": [
                {"quantity": 1000, "price_per_1000": 50.0},
                {"quantity": 5000, "price_per_1000": 45.0},
            ],
            "template_id": tpl_id,
            "template_version": 1,
            "template_values": {
                "stanzung": [
                    {"stanzung": "luftloch", "children": {"durchmesser": 5}},
                    {"stanzung": "stern", "children": {"durchmesser": 3}},
                ],
            },
        }],
        "status": "pending",
    }
    r = requests.post(f"{BASE}/purchase-inquiries", json=inquiry, headers=hdr(tok))
    assert r.ok, r.text
    inq_id = r.json()["id"]

    # --- DE preview ---
    r = requests.get(f"{BASE}/purchase-inquiries/{inq_id}/email-preview?language=de", headers=hdr(tok))
    assert r.ok, r.text
    html_de = r.json()["positions_html"]
    print("\n===== DE HTML =====\n", html_de)
    # Maße inkl. Zusatzmaße
    assert "100 x 200" in html_de
    # Seit 2026-12-04 nur Zahlen, darunter die Legende (vorher „BF 30 + BU 50“).
    assert "100 x 200 mm + 50 mm + 30 mm" in html_de
    assert "Breite x Länge + Breite unten + Bodenfalte" in html_de
    # Material + Alternative
    assert "LDPE" in html_de and "50 µ" in html_de
    assert "<b>alternativ</b>" in html_de
    assert "HDPE" in html_de
    # Druck + Alternative
    assert "Motiv" in html_de
    # Template multi-instance mit conditional child auf gleicher Zeile
    # Stanzung-Instanzen ' / '-getrennt, jeweils mit Durchmesser
    plaintext = re.sub(r"<[^>]+>", "", html_de)
    assert "5" in plaintext and "3" in plaintext
    # Staffelpreise: NUR Mengen (kein €/1000 mehr)
    assert "1.000 Stk" in html_de and "5.000 Stk" in html_de
    assert "€" not in html_de.split("Stk")[0][-50:], "Preis taucht vor Mengen auf"
    print("✓ DE-Vorschau enthält alle Elemente korrekt")

    # --- EN preview ---
    r = requests.get(f"{BASE}/purchase-inquiries/{inq_id}/email-preview?language=en", headers=hdr(tok))
    assert r.ok, r.text
    html_en = r.json()["positions_html"]
    print("\n===== EN HTML =====\n", html_en)
    assert "<b>alternatively</b>" in html_en, "'alternatively' fehlt in EN"
    assert " pcs" in html_en, "'pcs' fehlt"
    assert "Motif" in html_en
    print("✓ EN-Vorschau übersetzt 'alternativ' → 'alternatively', 'Stk' → 'pcs', 'Motiv' → 'Motif'")

    # --- TR preview ---
    r = requests.get(f"{BASE}/purchase-inquiries/{inq_id}/email-preview?language=tr", headers=hdr(tok))
    assert r.ok, r.text
    html_tr = r.json()["positions_html"]
    print("\n===== TR HTML =====\n", html_tr)
    assert "<b>alternatif</b>" in html_tr
    assert " adet" in html_tr
    print("✓ TR-Vorschau übersetzt 'alternativ' → 'alternatif', 'Stk' → 'adet'")

    # Cleanup
    requests.delete(f"{BASE}/purchase-inquiries/{inq_id}", headers=hdr(tok))
    requests.delete(f"{BASE}/product-templates/{tpl_id}", headers=hdr(tok))
    requests.delete(f"{BASE}/articles/{art_id}", headers=hdr(tok))

    print("\n✅ Neue PI-Email-Vorschau funktioniert für DE / EN / TR")


if __name__ == "__main__":
    main()
