"""
Test: Field-Usage-Endpoint zählt Verwendungen eines Template-Feldes korrekt
in allen relevanten Collections (Anfragen, Quotes, etc.) sowie in
Artikel-Varianten und meldet abhängige Felder.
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

    # Eigener Artikel + Template
    art_payload = {"name": "Usage-Test-Article", "article_number": "UTA-001", "variants": []}
    r = requests.post(f"{BASE}/articles", json=art_payload, headers=hdr(tok))
    assert r.ok, r.text
    art = r.json().get("article") or r.json()
    art_id = art["id"]

    tpl_payload = {
        "article_id": art_id,
        "name": "Usage-Test-Template",
        "is_active": True,
        "fields": [
            {"label": "Stanzung", "type": "select", "options": [
                {"value": "luftloch", "label": "Luftloch"},
                {"value": "keine", "label": "Keine"},
            ]},
            {"label": "Durchmesser", "type": "number"},
        ],
    }
    r = requests.post(f"{BASE}/product-templates", json=tpl_payload, headers=hdr(tok))
    assert r.ok, r.text
    tpl = r.json()
    tpl_id = tpl["id"]
    stanzung_field = next(f for f in tpl["fields"] if f["key"] == "stanzung")
    durchmesser_field = next(f for f in tpl["fields"] if f["key"] == "durchmesser")

    # Bedingtes Sub-Feld: Durchmesser nur, wenn Stanzung=luftloch
    r = requests.put(
        f"{BASE}/product-templates/{tpl_id}/fields/{durchmesser_field['id']}",
        json={"condition": {"field_key": "stanzung", "values": ["luftloch"]}},
        headers=hdr(tok),
    )
    assert r.ok, r.text

    # Usage initial: 0
    r = requests.get(
        f"{BASE}/product-templates/{tpl_id}/fields/{stanzung_field['id']}/usage",
        headers=hdr(tok),
    )
    assert r.ok, r.text
    u = r.json()
    assert u["total"] == 0, u
    # Abhängiges Feld wird gemeldet
    dep_labels = [d["label"] for d in u["dependent_fields"]]
    assert "Durchmesser" in dep_labels, u
    print(f"✓ Usage initial: 0, abhängige Felder: {dep_labels}")

    # 3 Verkaufsanfragen mit Wert für stanzung anlegen
    for _ in range(3):
        inquiry = {
            "customer_id": cust_id,
            "items": [{
                "position_number": 1, "article_id": art_id, "article_name": "Usage-Test",
                "quantity": 1000, "price_per_1000": 10.0,
                "width": 100, "length": 200,
                "template_id": tpl_id, "template_version": 1,
                "template_values": {"stanzung": "luftloch", "durchmesser": 5},
            }],
            "status": "draft",
        }
        r = requests.post(f"{BASE}/sales-inquiries", json=inquiry, headers=hdr(tok))
        assert r.ok, r.text

    # 1 Anfrage OHNE Wert für stanzung (= leer)
    inquiry_empty = {
        "customer_id": cust_id,
        "items": [{
            "position_number": 1, "article_id": art_id, "article_name": "Usage-Test",
            "quantity": 500, "price_per_1000": 8.0,
            "width": 150, "length": 250,
            "template_id": tpl_id, "template_version": 1,
            "template_values": {"stanzung": ""},  # leer
        }],
        "status": "draft",
    }
    r = requests.post(f"{BASE}/sales-inquiries", json=inquiry_empty, headers=hdr(tok))
    assert r.ok, r.text

    # Usage prüfen
    r = requests.get(
        f"{BASE}/product-templates/{tpl_id}/fields/{stanzung_field['id']}/usage",
        headers=hdr(tok),
    )
    assert r.ok, r.text
    u = r.json()
    assert u["total"] >= 3, f"Erwartet ≥3 (auch Article-Variants zählen), got {u}"
    # Mindestens sales_inquiries hat 3
    assert u["by_collection"].get("sales_inquiries", 0) == 3, u
    # Leere Werte werden NICHT gezählt
    print(f"✓ Usage nach 3 echten + 1 leerer Anfrage: total={u['total']}, by_collection={u['by_collection']}")

    # Cleanup
    requests.delete(f"{BASE}/product-templates/{tpl_id}", headers=hdr(tok))
    requests.delete(f"{BASE}/articles/{art_id}", headers=hdr(tok))

    print("\n✅ Field-Usage-Endpoint funktioniert (Mehrfach-Zählung, leere Werte ignoriert, abhängige Felder gemeldet)")


if __name__ == "__main__":
    main()
