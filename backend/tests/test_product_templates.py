"""
Tests for Dynamic Form Builder (Product Templates)
- CRUD of /api/product-templates
- Field management + versioning (snapshot on every mutation)
- /api/field-library CRUD + unique-key enforcement
- Admin-only enforcement (non-admin gets 403)
"""
import pytest
import requests
import os
import uuid

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN_CREDS = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def admin_session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS)
    assert r.status_code == 200, f"Admin login failed: {r.text}"
    token = r.json().get("access_token")
    assert token
    s.headers.update({"Authorization": f"Bearer {token}"})
    return s


@pytest.fixture(scope="module")
def employee_session(admin_session):
    """Create (or reuse) a non-admin user and return an authenticated session."""
    # Try registering a fresh employee every run (unique email)
    email = f"TEST_emp_{uuid.uuid4().hex[:8]}@test.de"
    password = "employee-test-pw-2026"  # >= MIN_PASSWORD_LENGTH (12), sonst 422
    r = admin_session.post(
        f"{BASE_URL}/api/auth/register",
        json={
            "email": email,
            "password": password,
            "role": "employee",
            "first_name": "Test",
            "last_name": "Employee",
        },
    )
    if r.status_code not in (200, 201):
        pytest.skip(f"Cannot create employee user for role tests: {r.status_code} {r.text}")

    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    lr = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": password})
    if lr.status_code != 200:
        pytest.skip(f"Employee login failed: {lr.text}")
    token = lr.json().get("access_token")
    s.headers.update({"Authorization": f"Bearer {token}"})
    return s


@pytest.fixture
def cleanup_template_ids(admin_session):
    ids = []
    yield ids
    for tid in ids:
        try:
            admin_session.delete(f"{BASE_URL}/api/product-templates/{tid}?hard=true")
        except Exception:
            pass


@pytest.fixture
def cleanup_library_ids(admin_session):
    ids = []
    yield ids
    for lid in ids:
        try:
            admin_session.delete(f"{BASE_URL}/api/field-library/{lid}")
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Product Template CRUD
# ---------------------------------------------------------------------------

class TestProductTemplateCRUD:
    def test_create_template_minimum(self, admin_session, cleanup_template_ids):
        name = f"TEST_tpl_{uuid.uuid4().hex[:6]}"
        payload = {"name": name, "description": "desc", "fields": []}
        r = admin_session.post(f"{BASE_URL}/api/product-templates", json=payload)
        assert r.status_code == 200, r.text
        data = r.json()
        cleanup_template_ids.append(data["id"])
        assert data["name"] == name
        assert data["version"] == 1
        assert data["is_active"] is True
        assert data["fields"] == []

    def test_create_template_with_fields_and_list(self, admin_session, cleanup_template_ids):
        name = f"TEST_tpl_{uuid.uuid4().hex[:6]}"
        payload = {
            "name": name,
            "fields": [
                {"label": "Width", "type": "number", "required": True},
                {"label": "Color", "type": "select",
                 "options": [{"value": "red", "label": "Red"}, {"value": "blue", "label": "Blue"}]},
            ],
        }
        r = admin_session.post(f"{BASE_URL}/api/product-templates", json=payload)
        assert r.status_code == 200, r.text
        data = r.json()
        cleanup_template_ids.append(data["id"])
        assert len(data["fields"]) == 2
        keys = [f["key"] for f in data["fields"]]
        assert "width" in keys and "color" in keys

        # GET list
        lst = admin_session.get(f"{BASE_URL}/api/product-templates").json()
        assert any(t["id"] == data["id"] for t in lst)

        # GET single
        g = admin_session.get(f"{BASE_URL}/api/product-templates/{data['id']}")
        assert g.status_code == 200
        assert g.json()["id"] == data["id"]

    def test_duplicate_name_rejected(self, admin_session, cleanup_template_ids):
        name = f"TEST_tpl_{uuid.uuid4().hex[:6]}"
        r1 = admin_session.post(f"{BASE_URL}/api/product-templates", json={"name": name, "fields": []})
        assert r1.status_code == 200
        cleanup_template_ids.append(r1.json()["id"])
        r2 = admin_session.post(f"{BASE_URL}/api/product-templates", json={"name": name, "fields": []})
        assert r2.status_code == 400, f"Expected 400 for dup name, got {r2.status_code}: {r2.text}"

    def test_update_template(self, admin_session, cleanup_template_ids):
        name = f"TEST_tpl_{uuid.uuid4().hex[:6]}"
        r = admin_session.post(f"{BASE_URL}/api/product-templates", json={"name": name, "fields": []})
        tid = r.json()["id"]
        cleanup_template_ids.append(tid)

        new_desc = "updated description"
        u = admin_session.put(f"{BASE_URL}/api/product-templates/{tid}", json={"description": new_desc})
        assert u.status_code == 200
        assert u.json()["description"] == new_desc

        # Verify persisted
        g = admin_session.get(f"{BASE_URL}/api/product-templates/{tid}").json()
        assert g["description"] == new_desc

    def test_soft_delete_template(self, admin_session, cleanup_template_ids):
        name = f"TEST_tpl_{uuid.uuid4().hex[:6]}"
        r = admin_session.post(f"{BASE_URL}/api/product-templates", json={"name": name, "fields": []})
        tid = r.json()["id"]
        cleanup_template_ids.append(tid)

        d = admin_session.delete(f"{BASE_URL}/api/product-templates/{tid}")
        assert d.status_code == 200
        # Default list (active only) should NOT contain it
        lst_active = admin_session.get(f"{BASE_URL}/api/product-templates").json()
        assert not any(t["id"] == tid for t in lst_active)
        # include_inactive should contain it
        lst_all = admin_session.get(f"{BASE_URL}/api/product-templates?include_inactive=true").json()
        assert any(t["id"] == tid for t in lst_all)

    def test_duplicate_field_keys_rejected(self, admin_session, cleanup_template_ids):
        name = f"TEST_tpl_{uuid.uuid4().hex[:6]}"
        payload = {
            "name": name,
            "fields": [
                {"label": "Width", "key": "width", "type": "number"},
                {"label": "Width 2", "key": "width", "type": "number"},
            ],
        }
        r = admin_session.post(f"{BASE_URL}/api/product-templates", json=payload)
        assert r.status_code == 400, f"Expected 400 for dup keys, got {r.status_code}: {r.text}"


# ---------------------------------------------------------------------------
# Field management + versioning
# ---------------------------------------------------------------------------

class TestFieldMgmtAndVersioning:
    def _create_template(self, admin_session, cleanup_template_ids, fields=None):
        name = f"TEST_tpl_{uuid.uuid4().hex[:6]}"
        r = admin_session.post(
            f"{BASE_URL}/api/product-templates",
            json={"name": name, "fields": fields or []},
        )
        assert r.status_code == 200, r.text
        data = r.json()
        cleanup_template_ids.append(data["id"])
        return data

    def test_add_field_bumps_version_and_snapshots(self, admin_session, cleanup_template_ids):
        t = self._create_template(admin_session, cleanup_template_ids)
        assert t["version"] == 1

        add = admin_session.post(
            f"{BASE_URL}/api/product-templates/{t['id']}/fields",
            json={"label": "Weight", "type": "number", "required": True},
        )
        assert add.status_code == 200, add.text
        updated = add.json()
        assert updated["version"] == 2
        assert len(updated["fields"]) == 1

        # Version snapshot endpoint for v2
        snap = admin_session.get(f"{BASE_URL}/api/product-templates/{t['id']}/versions/2")
        assert snap.status_code == 200, snap.text
        assert snap.json()["version"] == 2
        assert any(f["key"] == "weight" for f in snap.json()["fields"])

        # v1 snapshot should still exist with no fields
        snap1 = admin_session.get(f"{BASE_URL}/api/product-templates/{t['id']}/versions/1")
        assert snap1.status_code == 200
        assert snap1.json()["fields"] == []

    def test_update_field_bumps_version(self, admin_session, cleanup_template_ids):
        t = self._create_template(
            admin_session, cleanup_template_ids,
            fields=[{"label": "Color", "type": "text"}],
        )
        field_id = t["fields"][0]["id"]

        u = admin_session.put(
            f"{BASE_URL}/api/product-templates/{t['id']}/fields/{field_id}",
            json={"label": "Farbe", "required": True},
        )
        assert u.status_code == 200, u.text
        updated = u.json()
        assert updated["version"] == 2
        assert updated["fields"][0]["label"] == "Farbe"
        assert updated["fields"][0]["required"] is True

    def test_delete_field_bumps_version(self, admin_session, cleanup_template_ids):
        t = self._create_template(
            admin_session, cleanup_template_ids,
            fields=[
                {"label": "A", "type": "text"},
                {"label": "B", "type": "text"},
            ],
        )
        fid = t["fields"][0]["id"]
        d = admin_session.delete(f"{BASE_URL}/api/product-templates/{t['id']}/fields/{fid}")
        assert d.status_code == 200, d.text
        updated = d.json()
        assert updated["version"] == 2
        assert len(updated["fields"]) == 1
        assert updated["fields"][0]["order"] == 0  # re-numbered

    def test_reorder_fields_bumps_version(self, admin_session, cleanup_template_ids):
        t = self._create_template(
            admin_session, cleanup_template_ids,
            fields=[
                {"label": "A", "type": "text"},
                {"label": "B", "type": "text"},
                {"label": "C", "type": "text"},
            ],
        )
        ids = [f["id"] for f in t["fields"]]
        reversed_ids = list(reversed(ids))
        r = admin_session.put(
            f"{BASE_URL}/api/product-templates/{t['id']}/reorder",
            json={"field_ids": reversed_ids},
        )
        assert r.status_code == 200, r.text
        updated = r.json()
        assert updated["version"] == 2
        assert [f["id"] for f in updated["fields"]] == reversed_ids
        assert [f["order"] for f in updated["fields"]] == [0, 1, 2]

    def test_reorder_rejects_mismatched_ids(self, admin_session, cleanup_template_ids):
        t = self._create_template(
            admin_session, cleanup_template_ids,
            fields=[{"label": "A", "type": "text"}, {"label": "B", "type": "text"}],
        )
        r = admin_session.put(
            f"{BASE_URL}/api/product-templates/{t['id']}/reorder",
            json={"field_ids": [t["fields"][0]["id"]]},
        )
        assert r.status_code == 400

    def test_add_duplicate_field_key_rejected(self, admin_session, cleanup_template_ids):
        t = self._create_template(
            admin_session, cleanup_template_ids,
            fields=[{"label": "Width", "key": "width", "type": "number"}],
        )
        r = admin_session.post(
            f"{BASE_URL}/api/product-templates/{t['id']}/fields",
            json={"label": "Width 2", "key": "width", "type": "number"},
        )
        assert r.status_code == 400


# ---------------------------------------------------------------------------
# Field library CRUD
# ---------------------------------------------------------------------------

class TestFieldLibrary:
    def test_create_and_list(self, admin_session, cleanup_library_ids):
        label = f"TEST_lib_{uuid.uuid4().hex[:6]}"
        r = admin_session.post(
            f"{BASE_URL}/api/field-library",
            json={"label": label, "type": "text"},
        )
        assert r.status_code == 200, r.text
        data = r.json()
        cleanup_library_ids.append(data["id"])
        assert data["label"] == label
        assert data["key"]  # slugified

        lst = admin_session.get(f"{BASE_URL}/api/field-library").json()
        assert any(i["id"] == data["id"] for i in lst)

    def test_duplicate_key_rejected(self, admin_session, cleanup_library_ids):
        label = f"TEST_lib_{uuid.uuid4().hex[:6]}"
        r1 = admin_session.post(
            f"{BASE_URL}/api/field-library",
            json={"label": label, "key": "unique_key_xyz_" + uuid.uuid4().hex[:6], "type": "text"},
        )
        assert r1.status_code == 200
        item = r1.json()
        cleanup_library_ids.append(item["id"])

        r2 = admin_session.post(
            f"{BASE_URL}/api/field-library",
            json={"label": label + "2", "key": item["key"], "type": "text"},
        )
        assert r2.status_code == 400

    def test_update_and_delete(self, admin_session, cleanup_library_ids):
        r = admin_session.post(
            f"{BASE_URL}/api/field-library",
            json={"label": f"TEST_lib_{uuid.uuid4().hex[:6]}", "type": "text"},
        )
        item = r.json()
        cleanup_library_ids.append(item["id"])

        u = admin_session.put(
            f"{BASE_URL}/api/field-library/{item['id']}",
            # "placeholder" kennt die Feld-Bibliothek nicht (FieldLibraryItemUpdate),
            # Pydantic verwarf es still; der Vorgabewert ist das echte Feld.
            json={"label": "Updated", "default_value": "enter value"},
        )
        assert u.status_code == 200
        assert u.json()["label"] == "Updated"
        assert u.json()["default_value"] == "enter value"

        d = admin_session.delete(f"{BASE_URL}/api/field-library/{item['id']}")
        assert d.status_code == 200
        cleanup_library_ids.remove(item["id"])


# ---------------------------------------------------------------------------
# Admin-only access enforcement
# ---------------------------------------------------------------------------

class TestAdminOnlyEnforcement:
    def test_employee_cannot_create_template(self, employee_session):
        r = employee_session.post(
            f"{BASE_URL}/api/product-templates",
            json={"name": f"TEST_forbid_{uuid.uuid4().hex[:6]}", "fields": []},
        )
        assert r.status_code == 403, f"Expected 403 for non-admin, got {r.status_code}: {r.text}"

    def test_employee_cannot_create_library_item(self, employee_session):
        r = employee_session.post(
            f"{BASE_URL}/api/field-library",
            json={"label": f"TEST_forbid_{uuid.uuid4().hex[:6]}", "type": "text"},
        )
        assert r.status_code == 403

    def test_employee_can_read_templates(self, employee_session):
        r = employee_session.get(f"{BASE_URL}/api/product-templates")
        assert r.status_code == 200

    def test_employee_cannot_add_field(self, admin_session, employee_session, cleanup_template_ids):
        name = f"TEST_tpl_{uuid.uuid4().hex[:6]}"
        r = admin_session.post(f"{BASE_URL}/api/product-templates", json={"name": name, "fields": []})
        tid = r.json()["id"]
        cleanup_template_ids.append(tid)

        r2 = employee_session.post(
            f"{BASE_URL}/api/product-templates/{tid}/fields",
            json={"label": "x", "type": "text"},
        )
        assert r2.status_code == 403

    def test_employee_cannot_delete_template(self, admin_session, employee_session, cleanup_template_ids):
        name = f"TEST_tpl_{uuid.uuid4().hex[:6]}"
        r = admin_session.post(f"{BASE_URL}/api/product-templates", json={"name": name, "fields": []})
        tid = r.json()["id"]
        cleanup_template_ids.append(tid)
        r2 = employee_session.delete(f"{BASE_URL}/api/product-templates/{tid}")
        assert r2.status_code == 403
