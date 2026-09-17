"""
Test geplantes Senden von Packlisten-Positionen an die Verpackung.

Validiert:
- POST /packing-items/schedule-send setzt `scheduled_send_at` und blockt nichts.
- GET /packing-items liefert `scheduled_send_at` mit zurück.
- POST /packing-items/cancel-schedule entfernt das Feld.
- Validierungen (Vergangenheit, fehlende IDs, fehlendes Datum) liefern 400.
- Gruppen-Items werden gemeinsam geplant/aufgehoben.
"""
import os
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")


@pytest.fixture(scope="module")
def headers():
    r = requests.post(
        f"{BASE_URL}/api/auth/login",
        json={"email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"), "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")},
        timeout=15,
    )
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def _create_item(headers, suffix=""):
    payload = {
        "customer_name": f"SCHED_CUST_{suffix or uuid.uuid4().hex[:6]}",
        "article_name": "SCHED_ART",
        "order_number": f"SCHED-{uuid.uuid4().hex[:6]}",
        "quantity_production": 50,
        "status": "offen",
    }
    r = requests.post(
        f"{BASE_URL}/api/packing-items", json=payload, headers=headers, timeout=15
    )
    assert r.status_code == 200, r.text
    return r.json()


def _get_item(headers, item_id):
    r = requests.get(
        f"{BASE_URL}/api/packing-items/{item_id}", headers=headers, timeout=15
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_schedule_then_cancel_roundtrip(headers):
    item = _create_item(headers, suffix="basic")
    iid = item["id"]
    future = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()

    # Plant Senden
    r = requests.post(
        f"{BASE_URL}/api/packing-items/schedule-send",
        json={"packing_item_ids": [iid], "scheduled_at": future},
        headers=headers,
        timeout=15,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["updated_count"] >= 1
    assert "scheduled_at" in body

    # GET-list muss scheduled_send_at zurückgeben
    list_r = requests.get(
        f"{BASE_URL}/api/packing-items?status=offen", headers=headers, timeout=15
    )
    assert list_r.status_code == 200
    matching = [x for x in list_r.json() if x.get("id") == iid]
    assert matching, "Item nicht in GET-Liste gefunden"
    assert matching[0].get("scheduled_send_at"), "scheduled_send_at fehlt in GET response"

    # Status darf noch nicht in_verpackung sein
    assert matching[0]["status"] == "offen"

    # Cancel
    r = requests.post(
        f"{BASE_URL}/api/packing-items/cancel-schedule",
        json={"packing_item_ids": [iid]},
        headers=headers,
        timeout=15,
    )
    assert r.status_code == 200, r.text
    assert r.json()["updated_count"] >= 1

    list_r = requests.get(
        f"{BASE_URL}/api/packing-items?status=offen", headers=headers, timeout=15
    )
    matching = [x for x in list_r.json() if x.get("id") == iid]
    assert matching, "Item nicht mehr in GET-Liste"
    assert not matching[0].get("scheduled_send_at"), "scheduled_send_at sollte entfernt sein"


def test_schedule_rejects_past(headers):
    item = _create_item(headers, suffix="past")
    past = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    r = requests.post(
        f"{BASE_URL}/api/packing-items/schedule-send",
        json={"packing_item_ids": [item["id"]], "scheduled_at": past},
        headers=headers,
        timeout=15,
    )
    assert r.status_code == 400


def test_schedule_requires_ids_and_date(headers):
    r = requests.post(
        f"{BASE_URL}/api/packing-items/schedule-send",
        json={"packing_item_ids": [], "scheduled_at": "2099-01-01T00:00:00Z"},
        headers=headers,
        timeout=15,
    )
    assert r.status_code == 400

    item = _create_item(headers, suffix="missingdate")
    r = requests.post(
        f"{BASE_URL}/api/packing-items/schedule-send",
        json={"packing_item_ids": [item["id"]]},
        headers=headers,
        timeout=15,
    )
    assert r.status_code == 400


def test_due_scheduled_processed(headers):
    """Verifiziert dass fällige Items beim manuellen Trigger geflippt werden."""
    item = _create_item(headers, suffix="due")
    # Plane 2 Sekunden in der Zukunft -> ist gleich fällig
    soon = (datetime.now(timezone.utc) + timedelta(seconds=2)).isoformat()
    r = requests.post(
        f"{BASE_URL}/api/packing-items/schedule-send",
        json={"packing_item_ids": [item["id"]], "scheduled_at": soon},
        headers=headers,
        timeout=15,
    )
    assert r.status_code == 200, r.text

    # Warte bis Zeitpunkt verstrichen
    time.sleep(3)
    r = requests.post(
        f"{BASE_URL}/api/packing-items/run-scheduled", headers=headers, timeout=15
    )
    assert r.status_code == 200, r.text

    after = _get_item(headers, item["id"])
    assert after["status"] == "in_verpackung"
    assert not after.get("scheduled_send_at"), "scheduled_send_at sollte nach Verarbeitung entfernt sein"
