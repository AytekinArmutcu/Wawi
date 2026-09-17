"""Test "Zurück in Packliste"-Funktion (Rückholen aus Verpackung/Lager)."""
import os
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
    return {
        "Authorization": f"Bearer {r.json()['access_token']}",
        "Content-Type": "application/json",
    }


def _create_item(headers, status="offen"):
    payload = {
        "customer_name": f"RTP_{uuid.uuid4().hex[:6]}",
        "article_name": "RTP_ART",
        "order_number": f"RTP-{uuid.uuid4().hex[:6]}",
        "quantity_production": 50,
        "status": status,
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
    return r.json() if r.status_code == 200 else None


def _put_status(headers, item_id, status):
    r = requests.put(
        f"{BASE_URL}/api/packing-items/{item_id}",
        json={"status": status},
        headers=headers,
        timeout=15,
    )
    assert r.status_code == 200, r.text


def test_return_from_in_verpackung(headers):
    item = _create_item(headers)
    _put_status(headers, item["id"], "in_verpackung")
    r = requests.post(
        f"{BASE_URL}/api/packing-items/return-to-packlist",
        json={"packing_item_ids": [item["id"]]},
        headers=headers,
        timeout=15,
    )
    assert r.status_code == 200, r.text
    assert r.json()["updated_count"] == 1
    fresh = _get_item(headers, item["id"])
    assert fresh["status"] == "offen"
    # Audit-Notiz vorhanden
    notes = fresh.get("warehouse_notes") or ""
    assert "Zurück in Pickliste" in notes
    assert "Kommissionierung" in notes
    # Seit AUDIT.md #35 steht im Freitext der **Name**, nicht die
    # E-Mail-Adresse: die Adresse ist Anmeldekennung und hat in einer
    # Lagernotiz nichts zu suchen. Geprüft wird deshalb, dass überhaupt
    # jemand genannt wird - wer, sagt der Zugang des Testlaufs.
    assert "durch " in notes, notes
    assert "@" not in notes.split("durch ", 1)[1], (
        f"die E-Mail-Adresse steht wieder in der Notiz: {notes}")


def test_return_audit_appends_not_overwrites(headers):
    """Vorhandene warehouse_notes dürfen nicht überschrieben werden."""
    item = _create_item(headers)
    # Setze eine vorhandene Notiz
    requests.put(
        f"{BASE_URL}/api/packing-items/{item['id']}",
        json={"warehouse_notes": "Original-Notiz vom Lager"},
        headers=headers, timeout=15,
    )
    _put_status(headers, item["id"], "in_verpackung")
    r = requests.post(
        f"{BASE_URL}/api/packing-items/return-to-packlist",
        json={"packing_item_ids": [item["id"]]},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200, r.text
    fresh = _get_item(headers, item["id"])
    notes = fresh.get("warehouse_notes") or ""
    assert "Original-Notiz vom Lager" in notes
    assert "Zurück in Pickliste" in notes


def test_return_from_fertig(headers):
    item = _create_item(headers)
    _put_status(headers, item["id"], "fertig")
    r = requests.post(
        f"{BASE_URL}/api/packing-items/return-to-packlist",
        json={"packing_item_ids": [item["id"]]},
        headers=headers,
        timeout=15,
    )
    assert r.status_code == 200, r.text
    assert r.json()["updated_count"] == 1
    fresh = _get_item(headers, item["id"])
    assert fresh["status"] == "offen"


def test_return_clears_freight_group_and_schedule(headers):
    item = _create_item(headers)
    # Sende geplant -> hat scheduled_send_at
    future = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    requests.post(
        f"{BASE_URL}/api/packing-items/schedule-send",
        json={"packing_item_ids": [item["id"]], "scheduled_at": future},
        headers=headers,
        timeout=15,
    )
    # Setze freight_group_id manuell via PUT-Update
    _put_status(headers, item["id"], "in_verpackung")
    requests.put(
        f"{BASE_URL}/api/packing-items/{item['id']}",
        json={"freight_group_id": "test-group-xyz"},
        headers=headers,
        timeout=15,
    )

    r = requests.post(
        f"{BASE_URL}/api/packing-items/return-to-packlist",
        json={"packing_item_ids": [item["id"]]},
        headers=headers,
        timeout=15,
    )
    assert r.status_code == 200, r.text

    fresh = _get_item(headers, item["id"])
    assert fresh["status"] == "offen"
    assert not fresh.get("freight_group_id"), "freight_group_id sollte aufgehoben sein"
    assert not fresh.get("scheduled_send_at"), "scheduled_send_at sollte aufgehoben sein"


def test_return_rejects_offen_or_versendet(headers):
    """Bereits offene Items werden nicht (re-)geändert; versendete bleiben unangetastet."""
    offen_item = _create_item(headers)
    versendet_item = _create_item(headers)
    _put_status(headers, versendet_item["id"], "versendet")

    r = requests.post(
        f"{BASE_URL}/api/packing-items/return-to-packlist",
        json={"packing_item_ids": [offen_item["id"], versendet_item["id"]]},
        headers=headers,
        timeout=15,
    )
    assert r.status_code == 200
    # Nichts darf modifiziert worden sein
    assert r.json()["updated_count"] == 0
    assert _get_item(headers, versendet_item["id"])["status"] == "versendet"


def test_return_requires_ids(headers):
    r = requests.post(
        f"{BASE_URL}/api/packing-items/return-to-packlist",
        json={"packing_item_ids": []},
        headers=headers,
        timeout=15,
    )
    assert r.status_code == 400
