"""
Tests for folder visibility & ownership across the 5 folder-based areas:
  - /api/sales-folders (Verkauf/Anfragen)
  - /api/quote-folders (Verkauf/Angebote)
  - /api/confirmation-folders (Verkauf/Auftragsbestätigungen) - NEW
  - /api/purchase-folders (Einkauf/Anfragen)
  - /api/order-folders (Einkauf/Bestellungen)

Rules:
  1. Folders are private per creator unless is_public=True.
  2. Only the creator may PUT/DELETE (403 otherwise, even when is_public).
  3. Order confirmations get folder_name auto-populated when folder_id set via PUT.
"""
import os
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ADMIN_EMAIL = os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de")
ADMIN_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "admin123")

FOLDER_ENDPOINTS = [
    "sales-folders",
    "quote-folders",
    "confirmation-folders",
    "purchase-folders",
    "order-folders",
]


def _login(email, password):
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": password}, timeout=15)
    assert r.status_code == 200, f"login failed for {email}: {r.status_code} {r.text}"
    return r.json()["access_token"]


def _headers(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


@pytest.fixture(scope="module")
def admin_token():
    return _login(ADMIN_EMAIL, ADMIN_PASSWORD)


@pytest.fixture(scope="module")
def user_token(admin_token):
    """Create (or re-use) a secondary user and log in."""
    email = f"folder_tester_{uuid.uuid4().hex[:6]}@test.de"
    # Mindestens MIN_PASSWORD_LENGTH (12) Zeichen, sonst lehnt `register` mit 422 ab.
    password = "folder-tester-pw-2026"
    # `register` ist Admin-only (AUDIT.md #1) - ohne Token gaebe es hier 401.
    r = requests.post(
        f"{BASE_URL}/api/auth/register",
        headers=_headers(admin_token),
        json={"email": email, "password": password, "first_name": "Folder", "last_name": "Tester",
              "role": "employee"},
        timeout=15,
    )
    assert r.status_code in (200, 201), f"register failed: {r.status_code} {r.text}"
    return _login(email, password)


@pytest.mark.parametrize("endpoint", FOLDER_ENDPOINTS)
def test_private_folder_hidden_from_other_user(endpoint, admin_token, user_token):
    # 1. Admin creates a PRIVATE folder
    payload = {"name": f"TEST_priv_{uuid.uuid4().hex[:6]}", "color": "#ff0000", "is_public": False}
    r = requests.post(f"{BASE_URL}/api/{endpoint}", json=payload, headers=_headers(admin_token))
    assert r.status_code == 200, f"POST {endpoint} failed: {r.status_code} {r.text}"
    folder = r.json()
    fid = folder["id"]
    assert folder["is_public"] is False
    assert folder["name"] == payload["name"]

    # 2. Admin's GET must include it
    r = requests.get(f"{BASE_URL}/api/{endpoint}", headers=_headers(admin_token))
    assert r.status_code == 200
    assert any(f["id"] == fid for f in r.json()), f"admin cannot see own private folder in {endpoint}"

    # 3. Other user's GET must NOT include it
    r = requests.get(f"{BASE_URL}/api/{endpoint}", headers=_headers(user_token))
    assert r.status_code == 200
    assert not any(f["id"] == fid for f in r.json()), f"private folder leaked to other user in {endpoint}"

    # 4. Flip to public via PUT (as owner)
    r = requests.put(f"{BASE_URL}/api/{endpoint}/{fid}", json={"is_public": True}, headers=_headers(admin_token))
    assert r.status_code == 200, f"PUT {endpoint} failed: {r.status_code} {r.text}"
    assert r.json()["is_public"] is True

    # 5. Now other user MUST see it
    r = requests.get(f"{BASE_URL}/api/{endpoint}", headers=_headers(user_token))
    assert r.status_code == 200
    assert any(f["id"] == fid for f in r.json()), f"public folder not visible to other user in {endpoint}"

    # Cleanup
    requests.delete(f"{BASE_URL}/api/{endpoint}/{fid}", headers=_headers(admin_token))


@pytest.mark.parametrize("endpoint", FOLDER_ENDPOINTS)
def test_non_owner_cannot_update_or_delete_even_public(endpoint, admin_token, user_token):
    # Admin creates PUBLIC folder
    payload = {"name": f"TEST_pub_{uuid.uuid4().hex[:6]}", "color": "#00ff00", "is_public": True}
    r = requests.post(f"{BASE_URL}/api/{endpoint}", json=payload, headers=_headers(admin_token))
    assert r.status_code == 200
    fid = r.json()["id"]

    # Other user tries PUT -> 403
    r = requests.put(f"{BASE_URL}/api/{endpoint}/{fid}", json={"name": "Hacked"}, headers=_headers(user_token))
    assert r.status_code == 403, f"expected 403 on PUT {endpoint} by non-owner, got {r.status_code} {r.text}"

    # Other user tries DELETE -> 403
    r = requests.delete(f"{BASE_URL}/api/{endpoint}/{fid}", headers=_headers(user_token))
    assert r.status_code == 403, f"expected 403 on DELETE {endpoint} by non-owner, got {r.status_code} {r.text}"

    # Owner (admin) can delete
    r = requests.delete(f"{BASE_URL}/api/{endpoint}/{fid}", headers=_headers(admin_token))
    assert r.status_code == 200


def test_confirmation_folder_assignment_autopopulates_folder_name(admin_token):
    # Create a confirmation folder
    payload = {"name": f"TEST_ab_{uuid.uuid4().hex[:6]}", "color": "#3366ff", "is_public": False}
    r = requests.post(f"{BASE_URL}/api/confirmation-folders", json=payload, headers=_headers(admin_token))
    assert r.status_code == 200
    folder = r.json()
    fid = folder["id"]

    # Pick any existing order confirmation
    r = requests.get(f"{BASE_URL}/api/order-confirmations", headers=_headers(admin_token))
    assert r.status_code == 200
    confs = r.json()
    if not confs:
        # cleanup + skip
        requests.delete(f"{BASE_URL}/api/confirmation-folders/{fid}", headers=_headers(admin_token))
        pytest.skip("No order confirmations available to test folder assignment")
    conf_id = confs[0]["id"]

    # Assign folder via PUT
    r = requests.put(
        f"{BASE_URL}/api/order-confirmations/{conf_id}",
        json={"folder_id": fid},
        headers=_headers(admin_token),
    )
    assert r.status_code == 200, f"PUT confirmation failed: {r.status_code} {r.text}"
    updated = r.json()
    assert updated.get("folder_id") == fid
    assert updated.get("folder_name") == folder["name"], (
        f"folder_name not auto-populated: {updated.get('folder_name')} vs {folder['name']}"
    )

    # Clear it
    r = requests.put(
        f"{BASE_URL}/api/order-confirmations/{conf_id}",
        json={"folder_id": None},
        headers=_headers(admin_token),
    )
    assert r.status_code == 200
    assert r.json().get("folder_name") is None

    # Cleanup
    requests.delete(f"{BASE_URL}/api/confirmation-folders/{fid}", headers=_headers(admin_token))


def test_deleting_folder_clears_reference_on_confirmations(admin_token):
    # Create folder + assign to a confirmation, then delete folder → confirmation must be un-linked
    payload = {"name": f"TEST_del_{uuid.uuid4().hex[:6]}", "color": "#123456", "is_public": False}
    r = requests.post(f"{BASE_URL}/api/confirmation-folders", json=payload, headers=_headers(admin_token))
    assert r.status_code == 200
    fid = r.json()["id"]

    r = requests.get(f"{BASE_URL}/api/order-confirmations", headers=_headers(admin_token))
    confs = r.json()
    if not confs:
        requests.delete(f"{BASE_URL}/api/confirmation-folders/{fid}", headers=_headers(admin_token))
        pytest.skip("No order confirmations available")
    conf_id = confs[0]["id"]

    requests.put(
        f"{BASE_URL}/api/order-confirmations/{conf_id}",
        json={"folder_id": fid},
        headers=_headers(admin_token),
    )

    r = requests.delete(f"{BASE_URL}/api/confirmation-folders/{fid}", headers=_headers(admin_token))
    assert r.status_code == 200

    r = requests.get(f"{BASE_URL}/api/order-confirmations/{conf_id}", headers=_headers(admin_token))
    assert r.status_code == 200
    conf = r.json()
    assert conf.get("folder_id") in (None, ""), f"folder_id not cleared after folder delete: {conf.get('folder_id')}"
    assert conf.get("folder_name") in (None, ""), f"folder_name not cleared: {conf.get('folder_name')}"
