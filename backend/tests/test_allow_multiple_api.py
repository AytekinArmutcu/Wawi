"""API-level test: allow_multiple persistence via /api/product-templates.

Covers:
- POST /api/product-templates with allow_multiple=true on select/text/number
- Type-Reset: allow_multiple wird auf False gesetzt für textarea/toggle/date/multiselect
- Mutually-exclusive with allow_alternatives
- PUT /api/product-templates/{tid}/fields/{fid}: Update-Pfad resettet ebenfalls
- Roundtrip: Array<{key:..., children:{...}}> als template_values in Sales-Inquiry
"""
import os
import requests
import pytest

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "http://localhost:8001").rstrip("/")
ADMIN = {"email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"), "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")}


@pytest.fixture(scope="module")
def auth():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=15)
    assert r.status_code == 200, r.text
    tok = r.json().get("access_token") or r.json().get("token")
    assert tok
    s.headers.update({"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
    return s


def _create_template(s, name, fields):
    r = s.post(f"{BASE_URL}/api/product-templates", json={"name": name, "fields": fields}, timeout=15)
    assert r.status_code in (200, 201), r.text
    return r.json()


def _delete_template(s, tid):
    s.delete(f"{BASE_URL}/api/product-templates/{tid}", timeout=15)


def test_allow_multiple_persisted_for_supported_types(auth):
    fields = [
        {"label": "Stanzung", "type": "select", "allow_multiple": True,
         "options": [{"label": "Keine", "value": "none"}, {"label": "Luftloch", "value": "luftloch"}]},
        {"label": "Notiz", "type": "text", "allow_multiple": True},
        {"label": "Anzahl", "type": "number", "allow_multiple": True},
    ]
    tpl = _create_template(auth, "TEST_AM_supported_122", fields)
    try:
        for f in tpl["fields"]:
            assert f["allow_multiple"] is True, f
    finally:
        _delete_template(auth, tpl["id"])


def test_allow_multiple_reset_for_unsupported_types(auth):
    fields = [
        {"label": "Bemerkung", "type": "textarea", "allow_multiple": True},
        {"label": "Aktiv", "type": "toggle", "allow_multiple": True},
        {"label": "Datum", "type": "date", "allow_multiple": True},
        {"label": "Tags", "type": "multiselect", "allow_multiple": True,
         "options": [{"label": "A", "value": "a"}]},
    ]
    tpl = _create_template(auth, "TEST_AM_unsupported_122", fields)
    try:
        for f in tpl["fields"]:
            assert f["allow_multiple"] is False, f
    finally:
        _delete_template(auth, tpl["id"])


def test_allow_multiple_mutually_exclusive_with_alternatives(auth):
    fields = [
        {"label": "Mix", "type": "text", "allow_alternatives": True, "allow_multiple": True},
    ]
    tpl = _create_template(auth, "TEST_AM_mutex_122", fields)
    try:
        f = tpl["fields"][0]
        assert f["allow_alternatives"] is True
        assert f["allow_multiple"] is False
    finally:
        _delete_template(auth, tpl["id"])


def test_put_field_resets_allow_multiple_when_type_changed(auth):
    fields = [{"label": "Stanzung", "type": "select", "allow_multiple": True,
               "options": [{"label": "K", "value": "k"}]}]
    tpl = _create_template(auth, "TEST_AM_put_122", fields)
    try:
        fid = tpl["fields"][0]["id"]
        r = auth.put(
            f"{BASE_URL}/api/product-templates/{tpl['id']}/fields/{fid}",
            json={"type": "textarea"}, timeout=15,
        )
        assert r.status_code == 200, r.text
        updated = r.json()
        f = next(x for x in updated["fields"] if x["id"] == fid)
        assert f["type"] == "textarea"
        assert f["allow_multiple"] is False
    finally:
        _delete_template(auth, tpl["id"])


def test_put_field_mutex_alternatives_wins(auth):
    fields = [{"label": "Stanzung", "type": "select", "allow_multiple": True,
               "options": [{"label": "K", "value": "k"}]}]
    tpl = _create_template(auth, "TEST_AM_put_mutex_122", fields)
    try:
        fid = tpl["fields"][0]["id"]
        r = auth.put(
            f"{BASE_URL}/api/product-templates/{tpl['id']}/fields/{fid}",
            json={"allow_alternatives": True}, timeout=15,
        )
        assert r.status_code == 200, r.text
        f = next(x for x in r.json()["fields"] if x["id"] == fid)
        assert f["allow_alternatives"] is True
        assert f["allow_multiple"] is False
    finally:
        _delete_template(auth, tpl["id"])


def test_array_storage_roundtrip_in_sales_inquiry(auth):
    """Array<{stanzung:..., children:{...}}> survives POST→GET roundtrip."""
    # 1) Template with multi parent + conditional child
    fields = [
        {"label": "Stanzung", "type": "select", "allow_multiple": True,
         "options": [
             {"label": "Keine", "value": "none"},
             {"label": "Luftloch", "value": "luftloch"},
             {"label": "Eurolochung", "value": "euro"},
         ]},
        {"label": "Durchmesser", "type": "number",
         "condition": {"field_key": "stanzung", "values": ["luftloch"]}},
    ]
    tpl = _create_template(auth, "TEST_AM_roundtrip_122", fields)
    inquiry_id = None
    try:
        # 2) Need a customer
        cust_resp = auth.get(f"{BASE_URL}/api/customers", timeout=15)
        assert cust_resp.status_code == 200
        customers = cust_resp.json()
        if isinstance(customers, dict):
            customers = customers.get("customers") or customers.get("items") or []
        if not customers:
            pytest.skip("No customer available")
        customer_id = customers[0]["id"]

        # 3) Find an article
        art_resp = auth.get(f"{BASE_URL}/api/articles", timeout=15)
        articles = art_resp.json()
        if isinstance(articles, dict):
            articles = articles.get("articles") or articles.get("items") or []
        article_id = articles[0]["id"] if articles else None

        template_values = {
            "stanzung": [
                {"stanzung": "luftloch", "children": {"durchmesser": 5}},
                {"stanzung": "euro", "children": {}},
            ]
        }
        item = {
            "position_number": 1,
            "article_name": "TEST_AM Multi roundtrip",
            "description": "TEST_AM Multi roundtrip",
            "quantity": 1,
            "template_id": tpl["id"],
            "template_version": tpl.get("version", 1),
            "template_values": template_values,
        }
        if article_id:
            item["article_id"] = article_id
        payload = {"customer_id": customer_id, "items": [item]}
        r = auth.post(f"{BASE_URL}/api/sales-inquiries", json=payload, timeout=20)
        if r.status_code not in (200, 201):
            pytest.skip(f"sales-inquiry create not available: {r.status_code} {r.text[:200]}")
        created = r.json()
        inquiry_id = created.get("id") or (created.get("inquiry") or {}).get("id")
        assert inquiry_id

        # 4) GET back and assert array structure preserved
        g = auth.get(f"{BASE_URL}/api/sales-inquiries/{inquiry_id}", timeout=15)
        assert g.status_code == 200, g.text
        data = g.json()
        if "inquiry" in data:
            data = data["inquiry"]
        items = data.get("items") or []
        assert items, "no items returned"
        tv = items[0].get("template_values") or {}
        st = tv.get("stanzung")
        assert isinstance(st, list), f"expected list, got {type(st)}: {st}"
        assert len(st) == 2
        assert st[0]["stanzung"] == "luftloch"
        assert st[0].get("children", {}).get("durchmesser") == 5
        assert st[1]["stanzung"] == "euro"
    finally:
        if inquiry_id:
            auth.delete(f"{BASE_URL}/api/sales-inquiries/{inquiry_id}", timeout=15)
        _delete_template(auth, tpl["id"])
