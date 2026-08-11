"""Tests für den Lager-Kunden (is_internal_warehouse), Stock-Aggregation und
das Customer-Reroute beim Split mit Grund "Lagerware"."""
import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")


@pytest.fixture(scope="module")
def headers():
    r = requests.post(
        f"{BASE_URL}/api/auth/login",
        json={"email": "admin@test.de", "password": "admin123"},
        timeout=15,
    )
    assert r.status_code == 200, r.text
    return {
        "Authorization": f"Bearer {r.json()['access_token']}",
        "Content-Type": "application/json",
    }


def _create_customer(headers, **overrides):
    payload = {
        "first_name": "Eigen",
        "last_name": f"Lager_{uuid.uuid4().hex[:6]}",
        "company": f"Lagerfirma_{uuid.uuid4().hex[:6]}",
    }
    payload.update(overrides)
    r = requests.post(f"{BASE_URL}/api/customers", json=payload, headers=headers, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()


def _delete_customer(headers, cid):
    requests.delete(f"{BASE_URL}/api/customers/{cid}", headers=headers, timeout=15)


def _delete_warehouse_customer(headers):
    r = requests.get(f"{BASE_URL}/api/customers/internal-warehouse", headers=headers, timeout=15)
    if r.status_code == 200:
        _delete_customer(headers, r.json()["id"])


@pytest.fixture(autouse=True)
def cleanup_existing_warehouse(headers):
    """Stellt sicher, dass keine Vorbedingung übrig bleibt."""
    _delete_warehouse_customer(headers)
    yield
    _delete_warehouse_customer(headers)


def test_create_warehouse_customer_and_get(headers):
    c = _create_customer(headers, is_internal_warehouse=True)
    assert c["is_internal_warehouse"] is True
    r = requests.get(f"{BASE_URL}/api/customers/internal-warehouse", headers=headers, timeout=15)
    assert r.status_code == 200
    assert r.json()["id"] == c["id"]


def test_only_one_warehouse_customer_allowed(headers):
    _create_customer(headers, is_internal_warehouse=True)
    # Zweiter Versuch -> 400
    r = requests.post(
        f"{BASE_URL}/api/customers",
        json={"first_name": "X", "last_name": "Y", "is_internal_warehouse": True},
        headers=headers, timeout=15,
    )
    assert r.status_code == 400
    assert "Lager-Kunde" in r.json()["detail"]


def test_update_to_warehouse_when_other_exists_fails(headers):
    _create_customer(headers, is_internal_warehouse=True)
    other = _create_customer(headers, is_internal_warehouse=False)
    # PUT update: setze auf True -> 400
    r = requests.put(
        f"{BASE_URL}/api/customers/{other['id']}",
        json={**other, "is_internal_warehouse": True},
        headers=headers, timeout=15,
    )
    assert r.status_code == 400


def test_get_internal_warehouse_returns_404_when_none(headers):
    r = requests.get(f"{BASE_URL}/api/customers/internal-warehouse", headers=headers, timeout=15)
    assert r.status_code == 404


def test_stock_endpoint_aggregates_per_article(headers):
    wc = _create_customer(headers, is_internal_warehouse=True)

    # 3 Items beim Lager-Kunden: 2x Artikel A, 1x Artikel B
    def mk(article, status, qty):
        return requests.post(
            f"{BASE_URL}/api/packing-items",
            json={
                "customer_id": wc["id"],
                "customer_name": wc["company"],
                "customer_number": wc["customer_number"],
                "article_id": f"art-{article}",
                "article_name": f"Artikel {article}",
                "quantity_production": qty,
                "quantity_packed": 0,
                "status": status,
            },
            headers=headers, timeout=15,
        ).json()

    mk("A", "offen", 1000)
    mk("A", "versendet", 500)
    mk("B", "in_verpackung", 300)

    r = requests.get(f"{BASE_URL}/api/internal-warehouse-stock", headers=headers, timeout=15)
    assert r.status_code == 200
    body = r.json()
    assert body["warehouse_customer"]["id"] == wc["id"]
    items_by_article = {i["article_name"]: i for i in body["items"]}
    # Schlüssel heißen wie die Item-Status; `versendet` ist Historie und
    # taucht deshalb weder als Menge noch als eigener Schlüssel auf.
    assert items_by_article["Artikel A"]["offen"] == 1000
    assert "versendet" not in items_by_article["Artikel A"]
    assert items_by_article["Artikel B"]["in_verpackung"] == 300
    # Totals
    assert body["totals"]["offen"] == 1000
    assert body["totals"]["in_verpackung"] == 300
    assert body["totals"]["fertig"] == 0
    assert "versendet" not in body["totals"]


def test_stock_endpoint_ignores_versendet_completely(headers):
    """Ein Artikel, von dem nur noch versendete Items existieren, darf gar
    nicht mehr im Lagerbestand auftauchen."""
    wc = _create_customer(headers, is_internal_warehouse=True)
    requests.post(
        f"{BASE_URL}/api/packing-items",
        json={
            "customer_id": wc["id"],
            "customer_name": wc["company"],
            "customer_number": wc["customer_number"],
            "article_id": "art-GONE",
            "article_name": "Artikel Ausgelagert",
            "quantity_production": 2500,
            "quantity_packed": 0,
            "status": "versendet",
        },
        headers=headers, timeout=15,
    )

    body = requests.get(
        f"{BASE_URL}/api/internal-warehouse-stock", headers=headers, timeout=15
    ).json()
    names = [i["article_name"] for i in body["items"]]
    assert "Artikel Ausgelagert" not in names


def test_stock_endpoint_delivers_reference_and_history(headers):
    """Der Tab rendert Produkt-Infos und Historie direkt aus der Antwort –
    beide Blöcke müssen deshalb mitgeliefert werden."""
    wc = _create_customer(headers, is_internal_warehouse=True)
    item = requests.post(
        f"{BASE_URL}/api/packing-items",
        json={
            "customer_id": wc["id"],
            "customer_name": wc["company"],
            "customer_number": wc["customer_number"],
            "article_id": "art-REF",
            "article_name": "Artikel Referenz",
            "quantity_production": 800,
            "quantity_packed": 0,
            "status": "offen",
            "width": 100,
            "length": 200,
        },
        headers=headers, timeout=15,
    ).json()
    # warehouse_notes gibt es nur auf PackingItemUpdate – wie im echten Ablauf
    # (Verpackung/Split/Pick) kommen die Notizen per PUT dazu.
    requests.put(
        f"{BASE_URL}/api/packing-items/{item['id']}",
        json={"warehouse_notes": "[01.01.2026 10:00 UTC] Erste Notiz\n[02.01.2026 10:00 UTC] Zweite Notiz"},
        headers=headers, timeout=15,
    )

    body = requests.get(
        f"{BASE_URL}/api/internal-warehouse-stock", headers=headers, timeout=15
    ).json()
    row = next(i for i in body["items"] if i["article_name"] == "Artikel Referenz")

    assert row["reference"]["width"] == 100
    assert row["reference"]["length"] == 200
    # Zwei Notiz-Zeilen → zwei Historien-Einträge
    assert row["history_count"] == 2
    assert {e["text"] for e in row["history"]} == {
        "[01.01.2026 10:00 UTC] Erste Notiz",
        "[02.01.2026 10:00 UTC] Zweite Notiz",
    }


def test_split_with_lagerware_reroutes_customer(headers):
    """Abgespaltene Lagerware muss beim Lager-Kunden landen und im Bestand auftauchen."""
    wc = _create_customer(headers, is_internal_warehouse=True)
    normal_cust = "real-cust-id"

    # Item gehört einem normalen Kunden, die Teilmenge soll umgeroutet werden
    create = requests.post(
        f"{BASE_URL}/api/packing-items",
        json={
            "customer_id": normal_cust,
            "customer_name": "Normaler Kunde",
            "customer_number": "K-NORM",
            "article_id": "art-N",
            "article_name": "Artikel N",
            "quantity_production": 10000,
            "quantity_packed": 0,
            "status": "offen",
        },
        headers=headers, timeout=15,
    )
    item = create.json()

    r = requests.post(
        f"{BASE_URL}/api/packing-items/split-off",
        json={"packing_item_id": item["id"], "quantity": 3000, "target": "lager"},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200, r.text
    assert r.json()["remaining_quantity"] == 7000

    # Das Original bleibt beim ursprünglichen Kunden
    fresh = requests.get(
        f"{BASE_URL}/api/packing-items/{item['id']}", headers=headers, timeout=15
    ).json()
    assert fresh["customer_id"] == normal_cust
    assert fresh["quantity_production"] == 7000

    # Aggregation muss die abgespaltene Menge als Lagerware aufzeigen
    stock = requests.get(f"{BASE_URL}/api/internal-warehouse-stock", headers=headers, timeout=15).json()
    art_n = [i for i in stock["items"] if i["article_name"] == "Artikel N"]
    assert len(art_n) == 1
    assert art_n[0]["offen"] == 3000
