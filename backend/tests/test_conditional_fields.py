"""Tests für bedingte Felder (Conditional Fields) im Produkt-Template-Builder.

Deckt ab:
  - POST /api/product-templates mit condition persistieren
  - Validation: unbekannter parent, self-reference, invalid parent type, zirkulär
  - Leere values -> condition wird nicht gespeichert (null)
  - PUT field: condition setzen / entfernen
  - DELETE Eltern-Feld -> Child-Bedingungen auto-cleanup
  - Renderer visibility (is_field_visible) via direkter Import
  - E2E: Verkaufsanfrage PDF-Specs (build_template_specs) respektiert condition
"""
import os
import uuid
import pytest
import requests

def _read_env(key):
    v = os.environ.get(key)
    if v:
        return v
    try:
        with open("/app/frontend/.env") as fh:
            for ln in fh:
                if ln.startswith(f"{key}="):
                    return ln.split("=", 1)[1].strip().strip('"')
    except Exception:
        pass
    return None

BASE = _read_env("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE}/api"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def token():
    r = requests.post(f"{API}/auth/login", json={"email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"), "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")})
    assert r.status_code == 200, f"Login failed: {r.status_code} {r.text}"
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def client(token):
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    return s


def _tpl_payload(extra_fields=None):
    return {
        "name": f"TEST_COND_{uuid.uuid4().hex[:6]}",
        "description": "conditional fields test",
        "is_active": True,
        "fields": extra_fields or [],
    }


def _cleanup(client, tid):
    try:
        client.delete(f"{API}/product-templates/{tid}")
    except Exception:
        pass


# ---------------------------------------------------------------------------
# 1) Create mit condition persistiert korrekt
# ---------------------------------------------------------------------------
def test_create_template_with_conditional_field(client):
    payload = _tpl_payload([
        {"key": "stanzung", "label": "Stanzung", "type": "select",
         "options": [{"value": "keine", "label": "keine"}, {"value": "luftloch", "label": "Luftloch"}]},
        {"key": "durchmesser", "label": "Durchmesser", "type": "number",
         "condition": {"field_key": "stanzung", "values": ["luftloch"]}},
    ])
    r = client.post(f"{API}/product-templates", json=payload)
    assert r.status_code in (200, 201), r.text
    data = r.json()
    tid = data["id"]
    try:
        fields = {f["key"]: f for f in data["fields"]}
        assert fields["durchmesser"]["condition"] == {"field_key": "stanzung", "values": ["luftloch"]}
        assert fields["stanzung"].get("condition") in (None, {})
        # GET & re-verify persistence
        r2 = client.get(f"{API}/product-templates/{tid}")
        assert r2.status_code == 200
        fields2 = {f["key"]: f for f in r2.json()["fields"]}
        assert fields2["durchmesser"]["condition"]["field_key"] == "stanzung"
        assert "luftloch" in fields2["durchmesser"]["condition"]["values"]
    finally:
        _cleanup(client, tid)


# ---------------------------------------------------------------------------
# 2) Validation Errors
# ---------------------------------------------------------------------------
def test_condition_unknown_parent_rejected(client):
    payload = _tpl_payload([
        {"key": "durchmesser", "label": "Durchmesser", "type": "number",
         "condition": {"field_key": "nicht_da", "values": ["x"]}}
    ])
    r = client.post(f"{API}/product-templates", json=payload)
    assert r.status_code == 400, r.text


def test_condition_self_reference_rejected(client):
    payload = _tpl_payload([
        {"key": "selbst", "label": "Selbst", "type": "select",
         "options": [{"value": "a", "label": "A"}],
         "condition": {"field_key": "selbst", "values": ["a"]}},
    ])
    r = client.post(f"{API}/product-templates", json=payload)
    assert r.status_code == 400, r.text


def test_condition_invalid_parent_type_rejected(client):
    payload = _tpl_payload([
        {"key": "parent_text", "label": "ParentText", "type": "text"},
        {"key": "child", "label": "Child", "type": "number",
         "condition": {"field_key": "parent_text", "values": ["x"]}},
    ])
    r = client.post(f"{API}/product-templates", json=payload)
    assert r.status_code == 400, r.text


def test_condition_circular_rejected(client):
    # a -> b, b -> a (beide haben select-typ)
    payload = _tpl_payload([
        {"key": "a", "label": "A", "type": "select",
         "options": [{"value": "x", "label": "X"}],
         "condition": {"field_key": "b", "values": ["x"]}},
        {"key": "b", "label": "B", "type": "select",
         "options": [{"value": "x", "label": "X"}],
         "condition": {"field_key": "a", "values": ["x"]}},
    ])
    r = client.post(f"{API}/product-templates", json=payload)
    assert r.status_code == 400, r.text


def test_condition_empty_values_stored_as_null(client):
    payload = _tpl_payload([
        {"key": "stanzung", "label": "Stanzung", "type": "select",
         "options": [{"value": "keine", "label": "keine"}]},
        {"key": "durchmesser", "label": "Durchmesser", "type": "number",
         "condition": {"field_key": "stanzung", "values": []}},
    ])
    r = client.post(f"{API}/product-templates", json=payload)
    assert r.status_code in (200, 201), r.text
    tid = r.json()["id"]
    try:
        fields = {f["key"]: f for f in r.json()["fields"]}
        # Leere values -> keine echte Bedingung
        cond = fields["durchmesser"].get("condition")
        assert cond in (None, {}) or not cond.get("values"), f"Expected null/empty condition, got: {cond}"
    finally:
        _cleanup(client, tid)


# ---------------------------------------------------------------------------
# 3) PUT field: set & remove condition
# ---------------------------------------------------------------------------
def test_put_field_set_and_unset_condition(client):
    payload = _tpl_payload([
        {"key": "stanzung", "label": "Stanzung", "type": "select",
         "options": [{"value": "keine", "label": "keine"}, {"value": "luftloch", "label": "Luftloch"}]},
        {"key": "durchmesser", "label": "Durchmesser", "type": "number"},
    ])
    r = client.post(f"{API}/product-templates", json=payload)
    assert r.status_code in (200, 201), r.text
    data = r.json()
    tid = data["id"]
    try:
        child = next(f for f in data["fields"] if f["key"] == "durchmesser")
        fid = child["id"]

        # Set condition
        r2 = client.put(f"{API}/product-templates/{tid}/fields/{fid}",
                        json={"condition": {"field_key": "stanzung", "values": ["luftloch"]}})
        assert r2.status_code == 200, r2.text
        updated = {f["key"]: f for f in r2.json()["fields"]}
        assert updated["durchmesser"]["condition"]["field_key"] == "stanzung"

        # Remove condition via null
        r3 = client.put(f"{API}/product-templates/{tid}/fields/{fid}",
                        json={"condition": None})
        assert r3.status_code == 200, r3.text
        updated2 = {f["key"]: f for f in r3.json()["fields"]}
        assert updated2["durchmesser"].get("condition") in (None, {}), updated2["durchmesser"].get("condition")
    finally:
        _cleanup(client, tid)


# ---------------------------------------------------------------------------
# 4) DELETE parent -> child conditions cleaned up
# ---------------------------------------------------------------------------
def test_delete_parent_field_clears_dependent_conditions(client):
    payload = _tpl_payload([
        {"key": "stanzung", "label": "Stanzung", "type": "select",
         "options": [{"value": "luftloch", "label": "Luftloch"}]},
        {"key": "durchmesser", "label": "Durchmesser", "type": "number",
         "condition": {"field_key": "stanzung", "values": ["luftloch"]}},
    ])
    r = client.post(f"{API}/product-templates", json=payload)
    assert r.status_code in (200, 201), r.text
    data = r.json()
    tid = data["id"]
    try:
        parent = next(f for f in data["fields"] if f["key"] == "stanzung")

        # Delete parent field
        r_del = client.delete(f"{API}/product-templates/{tid}/fields/{parent['id']}")
        assert r_del.status_code == 200, r_del.text

        # Child condition should be gone
        r2 = client.get(f"{API}/product-templates/{tid}")
        assert r2.status_code == 200
        fields = {f["key"]: f for f in r2.json()["fields"]}
        assert "durchmesser" in fields
        assert fields["durchmesser"].get("condition") in (None, {}), fields["durchmesser"].get("condition")

        # No crash on subsequent save
        r3 = client.put(f"{API}/product-templates/{tid}",
                        json={"name": data["name"] + "_renamed"})
        assert r3.status_code == 200, r3.text
    finally:
        _cleanup(client, tid)


# ---------------------------------------------------------------------------
# 5) Renderer visibility (direct unit call)
# ---------------------------------------------------------------------------
def test_is_field_visible_matrix():
    import sys
    sys.path.insert(0, "/app/backend")
    from services.template_renderer import is_field_visible

    child = {"key": "durchmesser",
             "condition": {"field_key": "stanzung", "values": ["luftloch"]}}
    assert is_field_visible(child, {"stanzung": "luftloch"}) is True
    assert is_field_visible(child, {"stanzung": "keine"}) is False
    assert is_field_visible(child, {}) is False
    # Alternatives wrapper
    assert is_field_visible(child, {"stanzung": {"primary": "luftloch", "alternatives": []}}) is True
    assert is_field_visible(child, {"stanzung": {"primary": "keine", "alternatives": ["luftloch"]}}) is False

    # Toggle parent
    tchild = {"key": "x", "condition": {"field_key": "aktiv", "values": ["true"]}}
    assert is_field_visible(tchild, {"aktiv": True}) is True
    assert is_field_visible(tchild, {"aktiv": False}) is False

    # Multiselect parent - any match
    mchild = {"key": "y", "condition": {"field_key": "tags", "values": ["a", "b"]}}
    assert is_field_visible(mchild, {"tags": ["c", "b"]}) is True
    assert is_field_visible(mchild, {"tags": ["c"]}) is False

    # No condition -> always
    assert is_field_visible({"key": "free"}, {}) is True


# ---------------------------------------------------------------------------
# 6) PDF / Email path: build_template_specs skips hidden fields
# ---------------------------------------------------------------------------
def test_build_template_specs_hides_conditional_when_not_matched():
    import sys
    sys.path.insert(0, "/app/backend")
    from services.template_renderer import build_template_specs

    schema = {
        "id": "t1",
        "fields": [
            {"key": "stanzung", "label": "Stanzung", "type": "select", "order": 1,
             "options": [{"value": "keine", "label": "keine"},
                         {"value": "luftloch", "label": "Luftloch"}]},
            {"key": "durchmesser", "label": "Durchmesser", "type": "number", "order": 2,
             "condition": {"field_key": "stanzung", "values": ["luftloch"]}},
        ],
    }
    templates_map = {"t1:latest": schema}

    # NICHT passend -> Durchmesser darf NICHT erscheinen
    item = {"template_id": "t1", "template_values": {"stanzung": "keine", "durchmesser": 25}}
    labels = [lbl for lbl, _ in build_template_specs(item, templates_map, "de")]
    assert "Stanzung" in labels
    assert "Durchmesser" not in labels, f"Hidden field leaked: {labels}"

    # Passend -> erscheint
    item2 = {"template_id": "t1", "template_values": {"stanzung": "luftloch", "durchmesser": 25}}
    labels2 = [lbl for lbl, _ in build_template_specs(item2, templates_map, "de")]
    assert "Durchmesser" in labels2
