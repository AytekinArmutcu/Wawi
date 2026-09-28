"""Tests for template <-> article 1:1 binding, seed-defaults idempotency, allow_alternatives toggle,
and template_values persistence through convert-to-quote."""
import os
import pytest
import requests
import uuid

from _testdaten import Testdaten, sitzung

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
ADMIN_EMAIL = os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de")
ADMIN_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
ARTICLE_ID = "72a7fa9a-389f-4593-a80c-78fbeb136b00"


@pytest.fixture(scope="module")
def daten():
    """Kunde fuer die Anfrage. Vorher stand hier die feste ID eines Kunden aus
    der Emergent-Sandbox; auf einer leeren Datenbank kam 404."""
    d = Testdaten(sitzung(), "TEST_Vorlage")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def admin_client():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, f"Login failed: {r.status_code} {r.text}"
    token = r.json().get("access_token") or r.json().get("token")
    assert token, f"No token in login response: {r.json()}"
    s.headers.update({"Authorization": f"Bearer {token}"})
    return s


@pytest.fixture(scope="module")
def cleanup_templates():
    created_ids = []
    yield created_ids
    # teardown: delete created test templates (soft delete via DELETE endpoint)
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    token = r.json().get("access_token") or r.json().get("token")
    s.headers.update({"Authorization": f"Bearer {token}"})
    for tid in created_ids:
        try:
            s.delete(f"{BASE_URL}/api/product-templates/{tid}")
        except Exception:
            pass


# ---------------------------------------------------------------------------
# GET /api/articles/{id}/template
# ---------------------------------------------------------------------------

def test_get_article_template_404_when_no_template(admin_client):
    """Random article-id with no bound template must 404."""
    random_id = str(uuid.uuid4())
    r = admin_client.get(f"{BASE_URL}/api/articles/{random_id}/template")
    assert r.status_code == 404


def test_get_article_template_returns_template_when_bound(admin_client, cleanup_templates):
    # Make sure any previous template for ARTICLE_ID is gone (get current then delete)
    existing = admin_client.get(f"{BASE_URL}/api/articles/{ARTICLE_ID}/template")
    if existing.status_code == 200:
        admin_client.delete(f"{BASE_URL}/api/product-templates/{existing.json()['id']}")

    unique_name = f"TEST_bind_{uuid.uuid4().hex[:6]}"
    r = admin_client.post(f"{BASE_URL}/api/product-templates", json={
        "name": unique_name,
        "description": "bind test",
        "article_id": ARTICLE_ID,
        "fields": [],
    })
    assert r.status_code == 200, f"Create failed: {r.status_code} {r.text}"
    tpl = r.json()
    cleanup_templates.append(tpl["id"])
    assert tpl.get("article_id") == ARTICLE_ID

    r2 = admin_client.get(f"{BASE_URL}/api/articles/{ARTICLE_ID}/template")
    assert r2.status_code == 200
    assert r2.json()["id"] == tpl["id"]
    assert r2.json()["article_id"] == ARTICLE_ID


# ---------------------------------------------------------------------------
# 1:1 constraint: duplicate article_id rejected
# ---------------------------------------------------------------------------

def test_create_template_duplicate_article_id_rejected(admin_client, cleanup_templates):
    # Ensure there's a template bound to ARTICLE_ID
    existing = admin_client.get(f"{BASE_URL}/api/articles/{ARTICLE_ID}/template")
    assert existing.status_code == 200, "Prev test should have created binding"

    # Try to create another one with the same article_id
    r = admin_client.post(f"{BASE_URL}/api/product-templates", json={
        "name": f"TEST_dup_{uuid.uuid4().hex[:6]}",
        "article_id": ARTICLE_ID,
        "fields": [],
    })
    assert r.status_code == 400, f"Expected 400 for duplicate article_id, got {r.status_code}: {r.text}"


# ---------------------------------------------------------------------------
# seed-defaults idempotency & count==12
# ---------------------------------------------------------------------------

def test_seed_defaults_legt_nichts_mehr_an(admin_client):
    """Seit dem Legacy-Cleanup gibt es keine vorgeschlagenen Standardfelder
    mehr (`DEFAULT_LIBRARY_FIELDS = []`), die Feld-Bibliothek pflegt der
    Nutzer selbst. Frueher erwartete dieser Test zwoelf Felder. Der Endpunkt
    bleibt aufrufbar und aendert nichts - auch beim zweiten Mal."""
    for _ in range(2):
        r = admin_client.post(f"{BASE_URL}/api/field-library/seed-defaults")
        assert r.status_code == 200, f"Seed failed: {r.text}"
        assert r.json() == {"created": 0, "skipped": 0, "total": 0}


# ---------------------------------------------------------------------------
# allow_alternatives toggle behavior
# ---------------------------------------------------------------------------

def test_allow_alternatives_on_select_persists(admin_client, cleanup_templates):
    """Create template, add select-field with allow_alternatives=True → persists."""
    r = admin_client.post(f"{BASE_URL}/api/product-templates", json={
        "name": f"TEST_alt_{uuid.uuid4().hex[:6]}",
        "fields": [],
    })
    assert r.status_code == 200
    tid = r.json()["id"]
    cleanup_templates.append(tid)

    # Add select field with allow_alternatives=True
    fr = admin_client.post(f"{BASE_URL}/api/product-templates/{tid}/fields", json={
        "label": "Farbe",
        "type": "select",
        "options": [{"value": "r", "label": "Rot"}, {"value": "g", "label": "Grün"}],
        "allow_alternatives": True,
    })
    assert fr.status_code == 200, fr.text
    tpl = fr.json()
    fld = tpl["fields"][-1]
    assert fld["type"] == "select"
    assert fld["allow_alternatives"] is True

    # Now toggle field type to 'toggle' (non-text/number/select) → allow_alternatives must reset to false
    fid = fld["id"]
    ur = admin_client.put(f"{BASE_URL}/api/product-templates/{tid}/fields/{fid}", json={
        "type": "toggle",
    })
    assert ur.status_code == 200, ur.text
    updated = ur.json()
    updated_field = next(f for f in updated["fields"] if f["id"] == fid)
    assert updated_field["type"] == "toggle"
    assert updated_field["allow_alternatives"] is False, "allow_alternatives should reset to False on non-text/number/select type"


def test_allow_alternatives_rejected_on_toggle_on_create(admin_client, cleanup_templates):
    r = admin_client.post(f"{BASE_URL}/api/product-templates", json={
        "name": f"TEST_altchk_{uuid.uuid4().hex[:6]}",
        "fields": [],
    })
    tid = r.json()["id"]
    cleanup_templates.append(tid)

    # Try allow_alternatives=True on 'toggle' (non-alt-eligible) → should be forced False
    fr = admin_client.post(f"{BASE_URL}/api/product-templates/{tid}/fields", json={
        "label": "Ja/Nein",
        "type": "toggle",
        "allow_alternatives": True,
    })
    assert fr.status_code == 200, fr.text
    fld = fr.json()["fields"][-1]
    assert fld["allow_alternatives"] is False


# ---------------------------------------------------------------------------
# Sales inquiry: template_values with alternatives persists + convert-to-quote
# ---------------------------------------------------------------------------

def test_inquiry_template_values_with_alternatives_persist_through_quote(admin_client, cleanup_templates, daten):
    # Create template with article_id != ARTICLE_ID (it's already bound)
    # Use a one-off uuid for a random article_id -> or do without article_id (optional field)
    r = admin_client.post(f"{BASE_URL}/api/product-templates", json={
        "name": f"TEST_inq_{uuid.uuid4().hex[:6]}",
        "fields": [
            {"label": "Gewicht", "type": "number", "allow_alternatives": True},
        ],
    })
    assert r.status_code == 200
    tpl = r.json()
    tid = tpl["id"]
    cleanup_templates.append(tid)

    # Create sales inquiry with template_values alternatives structure
    item_template_values = {
        "gewicht": {"primary": 25.5, "alternatives": [30.0, 35.0]}
    }

    inquiry_payload = {
        "customer_id": daten.kunde()["id"],
        "items": [{
            "position_number": 1,
            "article_id": ARTICLE_ID,
            "article_name": "Teststuecke",
            "quantity": 1000,
            "template_id": tid,
            "template_version": tpl["version"],
            "template_values": item_template_values,
        }],
    }
    ir = admin_client.post(f"{BASE_URL}/api/sales-inquiries", json=inquiry_payload)
    assert ir.status_code == 200, f"Inquiry create failed: {ir.status_code} {ir.text}"
    inquiry = ir.json()
    inquiry_id = inquiry["id"]

    # GET and verify template_values persist
    gr = admin_client.get(f"{BASE_URL}/api/sales-inquiries/{inquiry_id}")
    assert gr.status_code == 200
    got = gr.json()
    assert len(got["items"]) == 1
    item = got["items"][0]
    assert item["template_id"] == tid
    assert item["template_values"] == item_template_values

    # Convert to quote
    cr = admin_client.post(f"{BASE_URL}/api/sales-inquiries/{inquiry_id}/convert-to-quote", json={})
    assert cr.status_code in (200, 201), f"Convert failed: {cr.status_code} {cr.text}"
    conv = cr.json()
    quote_id = conv.get("quote_id")
    assert quote_id, f"No quote_id in convert response: {conv}"

    # Fetch the new quote and verify template_values survived
    qr = admin_client.get(f"{BASE_URL}/api/sales-quotes/{quote_id}")
    assert qr.status_code == 200, qr.text
    quote = qr.json()
    q_item = quote["items"][0]
    assert q_item.get("template_id") == tid
    assert q_item.get("template_values") == item_template_values, f"template_values lost in conversion: {q_item.get('template_values')}"

    # Teardown: delete quote & inquiry
    try:
        admin_client.delete(f"{BASE_URL}/api/sales-quotes/{quote_id}")
        admin_client.delete(f"{BASE_URL}/api/sales-inquiries/{inquiry_id}")
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Pydantic models: obsolete fields removed from InquiryItem/QuoteItem
# ---------------------------------------------------------------------------

def test_obsolete_fields_not_in_inquiry_item_model():
    """Import InquiryItem and QuoteItem, ensure obsolete fields are removed."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from models.sales import InquiryItem, QuoteItem

    obsolete = {
        "bundling_type", "box_type", "packaging_type", "filling_type",
        "roll_type", "inlay_type", "zip_closure_type", "adhesive_strip_type",
        "die_cut_type", "print_motif_custom", "material_finish",
    }
    # print_motif ist seit 2026-08-10 wieder Kernfeld (CLAUDE.md §5.1).
    inq_fields = set(InquiryItem.model_fields.keys())
    q_fields = set(QuoteItem.model_fields.keys())
    leaked_inq = obsolete & inq_fields
    leaked_q = obsolete & q_fields
    assert not leaked_inq, f"Obsolete fields still in InquiryItem: {leaked_inq}"
    assert not leaked_q, f"Obsolete fields still in QuoteItem: {leaked_q}"
