"""Tests für das eigene Lager: Selbstanlage, Schutz des Kennzeichens,
Bestands-Aggregation und das Customer-Reroute beim Split nach „Lagerware".

Seit 2026-08-12 legt sich der Lager-Kunde selbst an
(`services/logistics_service.ensure_warehouse_customer`) — es gibt keine
Checkbox mehr. Die Tests arbeiten deshalb mit dem **vorhandenen** Lager und
räumen ihre Positionen hinterher weg, statt sich ein eigenes anzulegen.
Artikel-IDs sind je Lauf eindeutig, damit echter Bestand die Zusicherungen
nicht stört.
"""
import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
ADMIN_EMAIL = os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de")
ADMIN_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "admin123")


@pytest.fixture(scope="module")
def headers():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    try:
        r = requests.post(f"{BASE_URL}/api/auth/login",
                          json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=15)
    except requests.RequestException as exc:
        pytest.skip(f"Backend nicht erreichbar: {exc}")
    if r.status_code != 200:
        pytest.skip("Login fehlgeschlagen")
    return {"Authorization": f"Bearer {r.json()['access_token']}",
            "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def warehouse(headers):
    r = requests.get(f"{BASE_URL}/api/customers/internal-warehouse", headers=headers, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def created_items(headers):
    """Sammelt angelegte Positionen und räumt sie am Ende weg."""
    ids = []
    yield ids
    for item_id in ids:
        requests.delete(f"{BASE_URL}/api/packing-items/{item_id}", headers=headers, timeout=15)


def _packing_item(headers, created_items, **fields):
    payload = {
        "quantity_packed": 0,
        "status": "offen",
        **fields,
    }
    r = requests.post(f"{BASE_URL}/api/packing-items", json=payload, headers=headers, timeout=15)
    assert r.status_code == 200, r.text
    item = r.json()
    created_items.append(item["id"])
    return item


def _stock(headers) -> dict:
    r = requests.get(f"{BASE_URL}/api/internal-warehouse-stock", headers=headers, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()


# --------------------------------------------------------------- Selbstanlage

def test_lager_existiert_immer(warehouse):
    """Kein Einrichtungsschritt: das Lager ist von Anfang an da."""
    assert warehouse["is_internal_warehouse"] is True
    assert warehouse["id"]


def test_lager_taucht_in_der_kundenliste_auf(headers, warehouse):
    """Muss auswählbar bleiben — sonst kann man nicht direkt ins Lager bestellen."""
    customers = requests.get(f"{BASE_URL}/api/customers", headers=headers, timeout=15).json()
    assert warehouse["id"] in {c["id"] for c in customers}


def test_lager_kennzeichen_ist_ueber_die_api_nicht_setzbar(headers):
    """Sonst gäbe es zwei Lager und der Bestand hinge an zwei IDs."""
    r = requests.post(
        f"{BASE_URL}/api/customers",
        json={"first_name": "Test", "last_name": f"Lagerversuch_{uuid.uuid4().hex[:6]}",
              "customer_number": f"TMP-{uuid.uuid4().hex[:8]}",
              "is_internal_warehouse": True},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200, r.text
    created = r.json()
    try:
        assert created["is_internal_warehouse"] is False
    finally:
        requests.delete(f"{BASE_URL}/api/customers/{created['id']}", headers=headers, timeout=15)


def test_bearbeiten_verliert_das_kennzeichen_nicht(headers, warehouse):
    """Das Formular schickt das Feld nicht mehr mit — ohne Schutz wäre der
    Bestand nach einem simplen „Speichern" nicht mehr auffindbar."""
    payload = {k: v for k, v in warehouse.items()
               if k not in ("id", "created_at", "updated_at", "is_internal_warehouse")}
    r = requests.put(f"{BASE_URL}/api/customers/{warehouse['id']}",
                     json=payload, headers=headers, timeout=15)
    assert r.status_code == 200, r.text
    assert r.json()["is_internal_warehouse"] is True


def test_lager_kann_nicht_geloescht_werden(headers, warehouse):
    r = requests.delete(f"{BASE_URL}/api/customers/{warehouse['id']}", headers=headers, timeout=15)
    assert r.status_code == 400
    assert "Lager" in r.json()["detail"]
    # und es ist wirklich noch da
    assert requests.get(f"{BASE_URL}/api/customers/internal-warehouse",
                        headers=headers, timeout=15).status_code == 200


# ------------------------------------------------------------------- Bestand

def test_bestand_aggregiert_je_artikel(headers, warehouse, created_items):
    tag = uuid.uuid4().hex[:6]
    art_a, art_b = f"art-A-{tag}", f"art-B-{tag}"
    base = {"customer_id": warehouse["id"], "customer_name": warehouse.get("company"),
            "customer_number": warehouse.get("customer_number")}

    _packing_item(headers, created_items, **base, article_id=art_a,
                  article_name=f"Artikel A {tag}", quantity_production=1000, status="offen")
    _packing_item(headers, created_items, **base, article_id=art_a,
                  article_name=f"Artikel A {tag}", quantity_production=500, status="versendet")
    _packing_item(headers, created_items, **base, article_id=art_b,
                  article_name=f"Artikel B {tag}", quantity_production=300, status="in_verpackung")

    body = _stock(headers)
    rows = {i["article_id"]: i for i in body["items"]}
    # `versendet` ist Historie: weder Menge noch eigener Schlüssel.
    assert rows[art_a]["offen"] == 1000
    assert "versendet" not in rows[art_a]
    assert rows[art_b]["in_verpackung"] == 300
    assert "versendet" not in body["totals"]


def test_nur_versendete_positionen_sind_kein_bestand(headers, warehouse, created_items):
    tag = uuid.uuid4().hex[:6]
    art = f"art-GONE-{tag}"
    _packing_item(headers, created_items, customer_id=warehouse["id"],
                  customer_name=warehouse.get("company"), article_id=art,
                  article_name=f"Ausgelagert {tag}", quantity_production=2500, status="versendet")
    assert art not in {i["article_id"] for i in _stock(headers)["items"]}


def test_bestand_liefert_referenz_und_historie(headers, warehouse, created_items):
    """Der Tab rendert Produkt-Infos und Historie direkt aus der Antwort."""
    tag = uuid.uuid4().hex[:6]
    art = f"art-REF-{tag}"
    item = _packing_item(headers, created_items, customer_id=warehouse["id"],
                         customer_name=warehouse.get("company"), article_id=art,
                         article_name=f"Referenz {tag}", quantity_production=800,
                         status="offen", width=100, length=200)
    # warehouse_notes gibt es nur auf PackingItemUpdate – wie im echten Ablauf
    # (Verpackung/Split/Pick) kommen die Notizen per PUT dazu.
    requests.put(
        f"{BASE_URL}/api/packing-items/{item['id']}",
        json={"warehouse_notes": "[01.01.2026 10:00 UTC] Erste Notiz\n[02.01.2026 10:00 UTC] Zweite Notiz"},
        headers=headers, timeout=15,
    )

    row = next(i for i in _stock(headers)["items"] if i["article_id"] == art)
    assert row["reference"]["width"] == 100
    assert row["reference"]["length"] == 200
    assert row["history_count"] == 2
    assert {e["text"] for e in row["history"]} == {
        "[01.01.2026 10:00 UTC] Erste Notiz",
        "[02.01.2026 10:00 UTC] Zweite Notiz",
    }


def test_split_nach_lagerware_routet_auf_das_lager_um(headers, warehouse, created_items):
    """Abgespaltene Lagerware landet beim Lager und taucht im Bestand auf."""
    tag = uuid.uuid4().hex[:6]
    art = f"art-N-{tag}"
    item = _packing_item(headers, created_items, customer_id="real-cust-id",
                         customer_name="Normaler Kunde", customer_number="K-NORM",
                         article_id=art, article_name=f"Artikel N {tag}",
                         quantity_production=10000, status="offen")

    r = requests.post(f"{BASE_URL}/api/packing-items/split-off",
                      json={"packing_item_id": item["id"], "quantity": 3000, "target": "lager"},
                      headers=headers, timeout=15)
    assert r.status_code == 200, r.text
    assert r.json()["remaining_quantity"] == 7000
    created_items.append(r.json()["new_item_id"])

    fresh = requests.get(f"{BASE_URL}/api/packing-items/{item['id']}",
                         headers=headers, timeout=15).json()
    assert fresh["customer_id"] == "real-cust-id"
    assert fresh["quantity_production"] == 7000

    row = next(i for i in _stock(headers)["items"] if i["article_id"] == art)
    assert row["offen"] == 3000


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
