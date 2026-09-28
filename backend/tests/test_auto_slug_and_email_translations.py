"""Tests for:
  (1) Auto-slugify of option internal values in product_templates + field_library.
  (2) Email-preview using template_renderer for translations (DE/EN/TR) and
      no more hardcoded legacy spec fields (material, bundling, inlay, etc.).
"""
import os
import uuid
import time
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"

ADMIN = {"email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"), "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")}


# ---------- fixtures ----------

@pytest.fixture(scope="module")
def token():
    r = requests.post(f"{API}/auth/login", json=ADMIN, timeout=20)
    assert r.status_code == 200, f"login failed: {r.status_code} {r.text}"
    return r.json()["access_token"] if "access_token" in r.json() else r.json()["token"]


@pytest.fixture(scope="module")
def auth(token):
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def tmpl(auth):
    """Create a throwaway template for option tests (no article binding)."""
    name = f"TEST_AutoSlug_{uuid.uuid4().hex[:6]}"
    r = auth.post(f"{API}/product-templates", json={"name": name, "fields": []})
    assert r.status_code == 200, r.text
    t = r.json()
    yield t
    # cleanup
    auth.delete(f"{API}/product-templates/{t['id']}", params={"hard": True})


# ---------- (1) Auto-slug option value ----------

def test_add_field_auto_slug_options_no_value(auth, tmpl):
    """POST .../fields with options lacking 'value' must slugify from label + dedupe."""
    payload = {
        "label": "Test Auswahl",
        "type": "select",
        "options": [
            {"label": "Glänzendes Papier"},          # -> glanzendes_papier
            {"label": "Matt"},                        # -> matt
            {"label": "Matt", "translations": {"en": "Matte"}},  # duplicate -> matt_2
        ],
    }
    r = auth.post(f"{API}/product-templates/{tmpl['id']}/fields", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    field = next(f for f in data["fields"] if f["label"] == "Test Auswahl")
    values = [o["value"] for o in field["options"]]
    assert values[1] == "matt"
    assert values[2] == "matt_2"
    # slugified "Glänzendes Papier" – umlaute replaced
    assert "glanzendes_papier" in values[0] or values[0].startswith("g")
    return field["id"]


def test_update_field_options_auto_slug(auth, tmpl):
    # add a fresh field
    r = auth.post(
        f"{API}/product-templates/{tmpl['id']}/fields",
        json={"label": "Update-Feld", "type": "select", "options": [{"label": "A"}]},
    )
    assert r.status_code == 200
    fid = next(f for f in r.json()["fields"] if f["label"] == "Update-Feld")["id"]

    r = auth.put(
        f"{API}/product-templates/{tmpl['id']}/fields/{fid}",
        json={"options": [{"label": "Red"}, {"label": "Blue"}, {"label": "Red"}]},
    )
    assert r.status_code == 200, r.text
    field = next(f for f in r.json()["fields"] if f["id"] == fid)
    vals = [o["value"] for o in field["options"]]
    assert vals == ["red", "blue", "red_2"]


def test_field_library_create_auto_slug(auth):
    label = f"TEST_Lib_{uuid.uuid4().hex[:6]}"
    r = auth.post(
        f"{API}/field-library",
        json={
            "label": label,
            "type": "select",
            "options": [{"label": "Schwarz"}, {"label": "Weiß"}],
        },
    )
    assert r.status_code == 200, r.text
    item = r.json()
    vals = [o["value"] for o in item["options"]]
    assert vals == ["schwarz", "weiss"] or vals == ["schwarz", "wei"] or "weiss" in vals[1] or "wei" in vals[1]
    # cleanup
    auth.delete(f"{API}/field-library/{item['id']}")


# ---------- (2) Email preview translations ----------

@pytest.fixture(scope="module")
def inquiry_with_translated_foil(auth):
    """Build an end-to-end inquiry using an inlay_type select with translations.

    Creates template -> sales inquiry -> purchase inquiry.
    """
    db = get_db_helper(auth)
    # Create template with inlay_type field + translated foil option
    tname = f"TEST_EmailTrans_{uuid.uuid4().hex[:6]}"
    r = auth.post(
        f"{API}/product-templates",
        json={
            "name": tname,
            "fields": [
                {
                    "label": "Inlay",
                    "key": "inlay_type",
                    "type": "select",
                    "options": [
                        {"value": "foil", "label": "Folie",
                         "translations": {"en": "Film", "tr": "Folyo"}},
                        {"value": "none", "label": "Keines",
                         "translations": {"en": "None", "tr": "Yok"}},
                    ],
                },
            ],
        },
    )
    assert r.status_code == 200, r.text
    tmpl = r.json()
    field = tmpl["fields"][0]

    # Need an article. Use the known one.
    article_id = "72a7fa9a-389f-4593-a80c-78fbeb136b00"

    customer_id = "b2f8b6e3-80a1-45d6-ad3a-bb6e93d0c1c5"
    # Create a purchase inquiry with item referencing this template
    pi_payload = {
        "customer_id": customer_id,
        "supplier_id": None,
        "items": [{
            "position_number": 1,
            "article_id": article_id,
            "description": "TEST item with inlay",
            "quantity": 100,
            "template_id": tmpl["id"],
            "template_version": tmpl["version"],
            "template_values": {"inlay_type": "foil"},
        }],
    }
    r = auth.post(f"{API}/purchase-inquiries", json=pi_payload)
    assert r.status_code in (200, 201), r.text
    pi = r.json()

    yield {"inquiry": pi, "template": tmpl}

    # cleanup
    auth.delete(f"{API}/purchase-inquiries/{pi['id']}")
    auth.delete(f"{API}/product-templates/{tmpl['id']}", params={"hard": True})


def get_db_helper(_):
    """placeholder so fixture stays readable (no direct DB access needed)."""
    return None


@pytest.mark.parametrize("language,expected", [
    ("de", "Folie"),
    ("en", "Film"),
    ("tr", "Folyo"),
])
def test_email_preview_uses_translated_option_label(auth, inquiry_with_translated_foil, language, expected):
    pi = inquiry_with_translated_foil["inquiry"]
    r = auth.get(f"{API}/purchase-inquiries/{pi['id']}/email-preview", params={"language": language})
    assert r.status_code == 200, r.text
    data = r.json()
    positions = data.get("positions_html", "")
    assert positions, f"positions_html empty for lang {language}"
    # Expect translated value present
    assert expected in positions, f"expected '{expected}' in positions_html for lang={language}; got: {positions[:600]}"
    # Frueher stand hier `assert "Inlay" in positions`. Die Positionen der Mail
    # zeigen Vorlagenwerte bewusst kompakt, ohne Feldbezeichnung
    # (template_renderer.build_template_values_compact). Geprueft wird deshalb
    # die Uebersetzung selbst: kein Rohwert, und ausser auf Deutsch kein
    # deutsches Label.
    assert "foil" not in positions, f"Rohwert statt Label fuer lang={language}"
    if language != "de":
        assert "Folie" not in positions, f"deutsches Label fuer lang={language}"


def test_email_preview_no_legacy_hardcoded_specs(auth, inquiry_with_translated_foil):
    """Legacy hardcoded spec fields must no longer appear unless defined as
    template fields. Since our template only has 'Inlay', old terms like
    'Bündelung', 'Material-Finish', 'Karton' should not show up."""
    pi = inquiry_with_translated_foil["inquiry"]
    r = auth.get(f"{API}/purchase-inquiries/{pi['id']}/email-preview", params={"language": "de"})
    assert r.status_code == 200
    positions = r.json().get("positions_html", "")
    for legacy in ["Material-Finish", "Bündelung:", "Karton-Typ", "Zip-Verschluss", "Klebestreifen"]:
        assert legacy not in positions, f"legacy field '{legacy}' must not appear in positions_html"


def test_email_preview_does_not_break_on_legacy_inquiry(auth):
    """Regression: any existing purchase inquiry should still produce a preview
    without 500 errors (fallback rendering)."""
    r = auth.get(f"{API}/purchase-inquiries", params={"limit": 5})
    assert r.status_code == 200
    lst = r.json()
    if not lst:
        pytest.skip("No existing purchase inquiries for regression test")
    inq = lst[0]
    r = auth.get(f"{API}/purchase-inquiries/{inq['id']}/email-preview", params={"language": "en"})
    assert r.status_code == 200, f"legacy preview failed: {r.status_code} {r.text[:300]}"
    assert "html" in r.json()
