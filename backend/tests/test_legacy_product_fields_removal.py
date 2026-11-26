"""
Backend regression tests for the Legacy Product-Property Cleanup.

Verifies that all endpoints referenced in the review request still work and that
the Legacy fields (has_die_cut, has_adhesive_strip, has_bundling, has_zip_closure,
has_box, has_filling, has_roll, has_inlay, has_packaging + their variant fields,
material_finish, print_motif) are no longer part of API responses, while the 8
active toggles (has_material, has_printing, has_bottom_width, has_bottom_fold,
has_header, has_side_pocket, has_folds, has_flap) remain functional.
"""
import os
import uuid
import pytest
import requests

from _testdaten import api_oder_direkt

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "http://localhost:8001").rstrip("/")
ADMIN_EMAIL = os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de")
ADMIN_PASS = os.environ.get("TEST_ADMIN_PASSWORD", "admin123")

LEGACY_ARTICLE_FLAGS = {
    "has_die_cut", "has_adhesive_strip", "has_bundling", "has_zip_closure",
    "has_box", "has_filling", "has_roll", "has_inlay", "has_packaging",
}
LEGACY_VARIANT_FIELDS = {
    "die_cut_type", "adhesive_strip_type", "bundling_type", "zip_closure_type",
    "box_type", "box_quantity", "filling_type", "roll_type", "inlay_type",
    "packaging_type", "material_finish",
}
# print_motif stand hier bis 2026-09-28. Es ist seit dem Bugfix vom 2026-08-10
# ("Druckmotiv und Materialoptik gingen verloren") wieder ein Kernfeld
# (CLAUDE.md §5.1, Legacy-Warnung) und gehoert nicht in diese Liste.
ACTIVE_ARTICLE_FLAGS = {
    "has_material", "has_printing", "has_length", "has_bottom_width", "has_bottom_fold",
    "has_header", "has_side_pocket", "has_folds", "has_flap",
}

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def auth_token():
    r = requests.post(f"{BASE_URL}/api/auth/login",
                      json={"email": ADMIN_EMAIL, "password": ADMIN_PASS}, timeout=15)
    if r.status_code != 200:
        pytest.skip(f"Login failed: {r.status_code} {r.text}")
    return r.json()["access_token"]


@pytest.fixture(scope="module")
def client(auth_token):
    s = requests.Session()
    s.headers.update({
        "Authorization": f"Bearer {auth_token}",
        "Content-Type": "application/json",
    })
    return s


@pytest.fixture(scope="module")
def created_article_ids():
    ids = []
    yield ids
    # teardown handled inline by test_zz_cleanup
    pass


# ---------------------------------------------------------------------------
# Articles - Legacy Cleanup verification
# ---------------------------------------------------------------------------

class TestArticlesLegacyCleanup:

    def test_get_articles_no_legacy_fields(self, client):
        # Frueher "Expected seeded articles": auf einer leeren Datenbank gibt es
        # keine. Ein eigenes Produkt stellt sicher, dass die Liste etwas prueft.
        r = client.post(f"{BASE_URL}/api/articles",
                        json={"name": f"TEST_LegacyList_{uuid.uuid4().hex[:8]}"})
        assert r.status_code == 200, r.text
        eigenes = r.json()["article"]["id"]
        r = client.get(f"{BASE_URL}/api/articles")
        # Gleich wieder weg: die Tests darunter nehmen created_article_ids[0].
        api_oder_direkt(client.delete(f"{BASE_URL}/api/articles/{eigenes}"), "articles", eigenes)
        assert r.status_code == 200, r.text
        data = r.json()
        assert isinstance(data, list)
        assert len(data) > 0
        for art in data:
            present_legacy = LEGACY_ARTICLE_FLAGS.intersection(art.keys())
            assert not present_legacy, f"Legacy flags leaked: {present_legacy} in article {art.get('id')}"
            # All 8 active flags must be present (booleans)
            for flag in ACTIVE_ARTICLE_FLAGS:
                assert flag in art, f"Missing active flag {flag} in {art.get('id')}"
                assert isinstance(art[flag], bool), f"{flag} is not bool"
            # Variants must not contain legacy variant fields
            for v in art.get("variants", []):
                leaked = LEGACY_VARIANT_FIELDS.intersection(v.keys())
                assert not leaked, f"Legacy variant fields leaked: {leaked} in variant {v.get('id')}"

    def test_post_article_with_8_active_flags_and_variant(self, client, created_article_ids):
        payload = {
            "name": f"TEST_LegacyCleanup_{uuid.uuid4().hex[:8]}",
            "article_type": "stock_item",
            "has_material": True,
            "has_printing": True,
            "has_bottom_width": True,
            "has_bottom_fold": True,
            "has_header": True,
            "has_side_pocket": True,
            "has_folds": True,
            "has_flap": True,
            "variants": [{
                "name": "Variant A",
                "material": "PE",
                "material_thickness": 0.05,
                "print_sides": "1-seitig",
                "color_count": "2",
                "width": 200.0,
                "length": 300.0,
                "weight_per_1000": 12.5,
                "bottom_width": 50.0,
                "bottom_fold": 30.0,
                "header_size": 20.0,
                "side_pocket": 10.0,
                "folds": 2.0,
                "flap": 15.0,
                "unit_price": 1.99,
            }],
        }
        r = client.post(f"{BASE_URL}/api/articles", json=payload)
        assert r.status_code in (200, 201), r.text
        body = r.json()
        article = body.get("article", body)
        aid = article["id"]
        created_article_ids.append(aid)

        # Verify persistence via GET
        r2 = client.get(f"{BASE_URL}/api/articles/{aid}")
        assert r2.status_code == 200
        a = r2.json()
        for flag in ACTIVE_ARTICLE_FLAGS:
            assert a[flag] is True, f"{flag} not persisted"
        assert not LEGACY_ARTICLE_FLAGS.intersection(a.keys())
        assert len(a["variants"]) == 1
        v = a["variants"][0]
        assert v["material"] == "PE"
        assert v["width"] == 200.0
        assert v["unit_price"] == 1.99
        assert not LEGACY_VARIANT_FIELDS.intersection(v.keys())

    def test_post_article_ignores_legacy_fields(self, client, created_article_ids):
        payload = {
            "name": f"TEST_LegacyIgnore_{uuid.uuid4().hex[:8]}",
            "article_type": "stock_item",
            "has_material": False,
            "has_printing": False,
            # Legacy fields - should be silently ignored by Pydantic
            "has_die_cut": True,
            "has_box": True,
            "has_packaging": True,
        }
        r = client.post(f"{BASE_URL}/api/articles", json=payload)
        assert r.status_code in (200, 201), r.text
        article = r.json().get("article", r.json())
        aid = article["id"]
        created_article_ids.append(aid)
        # Should not echo legacy keys
        assert not LEGACY_ARTICLE_FLAGS.intersection(article.keys())

    def test_put_article_updates_8_flags(self, client, created_article_ids):
        if not created_article_ids:
            pytest.skip("No created article")
        aid = created_article_ids[0]
        # Read current
        cur = client.get(f"{BASE_URL}/api/articles/{aid}").json()
        # PUT requires full ArticleCreate (name mandatory). Toggle 4 flags + send legacy noise.
        update = {
            "name": cur["name"],
            "article_type": cur.get("article_type", "stock_item"),
            "has_material": False,
            "has_printing": False,
            "has_bottom_width": False,
            "has_bottom_fold": False,
            "has_header": cur.get("has_header", True),
            "has_side_pocket": cur.get("has_side_pocket", True),
            "has_folds": cur.get("has_folds", True),
            "has_flap": cur.get("has_flap", True),
            "variants": cur.get("variants", []),
            # Legacy noise — must be silently ignored.
            "has_die_cut": True,
            "has_inlay": True,
        }
        r = client.put(f"{BASE_URL}/api/articles/{aid}", json=update)
        assert r.status_code == 200, r.text

        r2 = client.get(f"{BASE_URL}/api/articles/{aid}")
        a = r2.json()
        assert a["has_material"] is False
        assert a["has_printing"] is False
        assert a["has_bottom_width"] is False
        assert a["has_bottom_fold"] is False
        # Unveraendert mitgeschickt heisst: so gespeichert wie gesendet. Frueher
        # stand hier fest `True` - das stimmte nur, wenn der Artikel aus dem
        # vorigen Test stammte; wurde der abgewaehlt (bis 2026-09-28 stand er in
        # der Abwahlliste der CI), rueckte ein Artikel mit den Vorgaben nach.
        for flag in ("has_header", "has_side_pocket", "has_folds", "has_flap"):
            assert a[flag] is update[flag], flag
        assert not LEGACY_ARTICLE_FLAGS.intersection(a.keys())

    def test_add_variant_endpoint(self, client, created_article_ids):
        if not created_article_ids:
            pytest.skip("No created article")
        aid = created_article_ids[0]
        variant = {
            "name": "Variant B",
            "material": "PP",
            "material_thickness": 0.08,
            "print_sides": "2-seitig",
            "color_count": "4",
            "width": 250.0,
            "length": 350.0,
            "weight_per_1000": 18.0,
            "bottom_width": 60.0,
            "bottom_fold": 35.0,
            "header_size": 25.0,
            "side_pocket": 12.0,
            "folds": 3.0,
            "flap": 18.0,
            "unit_price": 2.49,
        }
        r = client.post(f"{BASE_URL}/api/articles/{aid}/add-variant", json=variant)
        assert r.status_code == 200, r.text

        r2 = client.get(f"{BASE_URL}/api/articles/{aid}")
        a = r2.json()
        assert len(a["variants"]) >= 2
        added = next((v for v in a["variants"] if v.get("name") == "Variant B"), None)
        assert added is not None, "added variant not found"
        assert added["material"] == "PP"
        assert added["unit_price"] == 2.49
        assert not LEGACY_VARIANT_FIELDS.intersection(added.keys())


# ---------------------------------------------------------------------------
# Other CRUD endpoints – sanity checks
# ---------------------------------------------------------------------------

class TestRelatedEndpoints:

    def test_get_sales_inquiries(self, client):
        r = client.get(f"{BASE_URL}/api/sales-inquiries")
        assert r.status_code == 200, r.text
        data = r.json()
        items = data if isinstance(data, list) else data.get("inquiries", data.get("items", []))
        assert isinstance(items, list)
        # Ensure no item carries the removed *_alternatives required-field structure shape
        for inq in items[:5]:
            for it in inq.get("items", []):
                # These fields should no longer be required; if present must not crash anything.
                # We just assert no schema violation by accessing other expected fields.
                assert "id" in it or "article_id" in it or "name" in it

    def test_get_sales_quotes(self, client):
        r = client.get(f"{BASE_URL}/api/sales-quotes")
        assert r.status_code == 200, r.text
        assert isinstance(r.json(), (list, dict))

    def test_get_purchase_orders(self, client):
        r = client.get(f"{BASE_URL}/api/purchase-orders")
        assert r.status_code == 200, r.text
        assert isinstance(r.json(), (list, dict))

    def test_get_invoices(self, client):
        r = client.get(f"{BASE_URL}/api/invoices")
        assert r.status_code == 200, r.text
        assert isinstance(r.json(), (list, dict))

    def test_get_product_templates(self, client):
        r = client.get(f"{BASE_URL}/api/product-templates")
        assert r.status_code == 200, r.text
        assert isinstance(r.json(), (list, dict))

    def test_seed_default_library_fields(self, client):
        # Real endpoint path is /api/field-library/seed-defaults (no /product-templates prefix).
        r = client.post(f"{BASE_URL}/api/field-library/seed-defaults")
        assert r.status_code == 200, r.text
        body = r.json()
        # DEFAULT_LIBRARY_FIELDS = [] -> created should be 0
        assert body.get("created", 0) == 0, f"Expected created=0 with empty defaults, got {body}"
        assert body.get("total", 0) == 0

    # Frueher: "GET enthaelt weight_calculation". Auf einer leeren Datenbank
    # liefert der Endpunkt nur die Vorgaben der Klischeerundung, die uebrigen
    # Bloecke entstehen beim ersten Speichern (die Vorgabewerte stehen in
    # Backend und Formular). Das Zurueckgeben prueft der Test darunter.

    def test_business_rules_post_persists(self, client):
        # NOTE: actual endpoint method is PUT (not POST as in task description).
        r = client.get(f"{BASE_URL}/api/settings/business-rules")
        assert r.status_code == 200
        existing = r.json()
        payload = dict(existing)
        wc = dict(payload.get("weight_calculation", {}))
        prev_marker = wc.get("test_marker", False)
        wc["test_marker"] = not prev_marker
        payload["weight_calculation"] = wc

        r2 = client.put(f"{BASE_URL}/api/settings/business-rules", json=payload)
        assert r2.status_code == 200, r2.text

        r3 = client.get(f"{BASE_URL}/api/settings/business-rules")
        assert r3.status_code == 200
        new_body = r3.json()
        assert new_body.get("weight_calculation", {}).get("test_marker") == (not prev_marker)

        # Restore
        wc["test_marker"] = prev_marker
        payload["weight_calculation"] = wc
        client.put(f"{BASE_URL}/api/settings/business-rules", json=payload)


# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------

class TestZZCleanup:
    def test_cleanup_created_articles(self, client, created_article_ids):
        for aid in list(created_article_ids):
            try:
                api_oder_direkt(client.delete(f"{BASE_URL}/api/articles/{aid}"), "articles", aid)
            except Exception:
                pass
