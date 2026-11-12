"""
Tests für die Gewichts-Zuordnung direkt am Produkt
(Stammdaten → Produkte → Gewichtsberechnung).

Die Zuordnung lebt in `business_rules.weight_calculation.*.product_types` –
es gibt bewusst keine Kopie am Artikel. Getestet wird deshalb immer gegen die
Geschäftsregeln.
"""
import copy
import os
import uuid

import pytest
import requests

from _testdaten import api_oder_direkt

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN_CREDS = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}

TIMEOUT = 20

FORMULA_A = {"id": "test_flach", "name": "Flach (Test)", "formula": "Breite x Länge",
             "unit": "kg/1000 Stk", "product_types": []}
FORMULA_B = {"id": "test_beutel", "name": "Beutel (Test)",
             "formula": "(Breite + Falten) x (Länge x 2)", "unit": "kg/1000 Stk", "product_types": []}
ADJUSTMENT = {"id": "test_adj", "name": "Zuschlag Test", "add_mm": 3,
              "materials": ["opp"], "product_types": []}


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


def _get_rules(session):
    r = session.get(f"{BASE_URL}/api/settings/business-rules", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _put_rules(session, rules):
    r = session.put(f"{BASE_URL}/api/settings/business-rules", json=rules, timeout=TIMEOUT)
    assert r.status_code == 200, r.text


@pytest.fixture
def rules_with_test_formulas(session):
    """Legt Test-Formeln in den Geschäftsregeln an und stellt den Stand danach wieder her.

    Wiederhergestellt wird gezielt ``weight_calculation`` – der PUT-Endpunkt
    macht nur ein ``$set``, ein pauschales Zurückschreiben des Originals würde
    die Test-Formeln also stehen lassen, wenn der Abschnitt vorher fehlte.
    """
    original = _get_rules(session)
    original_wc = copy.deepcopy(original.get("weight_calculation")) or {}

    working = copy.deepcopy(original)
    wc = working.setdefault("weight_calculation", {})
    wc["enabled"] = True
    wc.setdefault("material_densities", [{"material": "opp", "density": 0.91, "label": "OPP"}])
    wc["formulas"] = [copy.deepcopy(FORMULA_A), copy.deepcopy(FORMULA_B)]
    wc["length_adjustments"] = [copy.deepcopy(ADJUSTMENT)]
    _put_rules(session, working)
    try:
        yield
    finally:
        _put_rules(session, {"weight_calculation": original_wc})


@pytest.fixture
def article(session):
    name = f"Testprodukt {uuid.uuid4().hex[:6]}"
    r = session.post(f"{BASE_URL}/api/articles", json={"name": name, "variants": []}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    created = r.json().get("article") or r.json()
    yield created
    api_oder_direkt(session.delete(f"{BASE_URL}/api/articles/{created['id']}", timeout=TIMEOUT), "articles", created['id'])


def _assign(session, article_id, formula_id=None, adjustment_ids=None):
    return session.put(
        f"{BASE_URL}/api/articles/{article_id}/weight-assignment",
        json={"formula_id": formula_id, "length_adjustment_ids": adjustment_ids or []},
        timeout=TIMEOUT,
    )


def _product_types(rules, section, list_key, entry_id):
    for row in (rules.get(section) or {}).get(list_key, []):
        if row.get("id") == entry_id:
            return [t.lower() for t in (row.get("product_types") or [])]
    return None


# ---------------------------------------------------------------------------
# Lesen
# ---------------------------------------------------------------------------

def test_get_assignment_lists_available_options(session, article, rules_with_test_formulas):
    r = session.get(f"{BASE_URL}/api/articles/{article['id']}/weight-assignment", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["article_name"] == article["name"]
    assert body["formula_id"] is None
    assert body["length_adjustment_ids"] == []
    assert {f["id"] for f in body["formulas"]} >= {"test_flach", "test_beutel"}
    assert {a["id"] for a in body["length_adjustments"]} >= {"test_adj"}


def test_get_assignment_unknown_article_404(session):
    r = session.get(f"{BASE_URL}/api/articles/{uuid.uuid4()}/weight-assignment", timeout=TIMEOUT)
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Schreiben
# ---------------------------------------------------------------------------

def test_assignment_is_written_into_business_rules(session, article, rules_with_test_formulas):
    r = _assign(session, article["id"], "test_flach", ["test_adj"])
    assert r.status_code == 200, r.text
    assert r.json()["formula_id"] == "test_flach"
    assert r.json()["length_adjustment_ids"] == ["test_adj"]

    rules = _get_rules(session)
    key = article["name"].lower()
    assert key in _product_types(rules, "weight_calculation", "formulas", "test_flach")
    assert key not in _product_types(rules, "weight_calculation", "formulas", "test_beutel")
    assert key in _product_types(rules, "weight_calculation", "length_adjustments", "test_adj")


def test_switching_formula_removes_the_previous_one(session, article, rules_with_test_formulas):
    assert _assign(session, article["id"], "test_flach").status_code == 200
    assert _assign(session, article["id"], "test_beutel").status_code == 200

    rules = _get_rules(session)
    key = article["name"].lower()
    assert key not in _product_types(rules, "weight_calculation", "formulas", "test_flach")
    assert key in _product_types(rules, "weight_calculation", "formulas", "test_beutel")


def test_clearing_assignment_removes_product_everywhere(session, article, rules_with_test_formulas):
    assert _assign(session, article["id"], "test_flach", ["test_adj"]).status_code == 200
    assert _assign(session, article["id"], None, []).status_code == 200

    rules = _get_rules(session)
    key = article["name"].lower()
    assert key not in _product_types(rules, "weight_calculation", "formulas", "test_flach")
    assert key not in _product_types(rules, "weight_calculation", "length_adjustments", "test_adj")


def test_assignment_is_idempotent(session, article, rules_with_test_formulas):
    for _ in range(3):
        assert _assign(session, article["id"], "test_flach", ["test_adj"]).status_code == 200
    rules = _get_rules(session)
    key = article["name"].lower()
    assert _product_types(rules, "weight_calculation", "formulas", "test_flach").count(key) == 1


def test_unknown_formula_rejected(session, article, rules_with_test_formulas):
    r = _assign(session, article["id"], "gibt-es-nicht")
    assert r.status_code == 400
    assert "Unbekannte Formel" in r.json()["detail"]


def test_unknown_adjustment_rejected(session, article, rules_with_test_formulas):
    r = _assign(session, article["id"], "test_flach", ["gibt-es-nicht"])
    assert r.status_code == 400
    assert "Unbekannter Längenzuschlag" in r.json()["detail"]


def test_assignment_unknown_article_404(session, rules_with_test_formulas):
    r = _assign(session, str(uuid.uuid4()), "test_flach")
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Nachziehen bei Umbenennen / Löschen
# ---------------------------------------------------------------------------

def test_rename_moves_the_assignment(session, article, rules_with_test_formulas):
    assert _assign(session, article["id"], "test_flach", ["test_adj"]).status_code == 200

    new_name = f"Umbenannt {uuid.uuid4().hex[:6]}"
    r = session.put(f"{BASE_URL}/api/articles/{article['id']}", json={"name": new_name, "variants": []}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    rules = _get_rules(session)
    assert article["name"].lower() not in _product_types(rules, "weight_calculation", "formulas", "test_flach")
    assert new_name.lower() in _product_types(rules, "weight_calculation", "formulas", "test_flach")
    assert new_name.lower() in _product_types(rules, "weight_calculation", "length_adjustments", "test_adj")

    # Der Fixture-Teardown löscht über die (unveränderte) id
    article["name"] = new_name


def test_delete_removes_orphan_assignment(session, rules_with_test_formulas):
    name = f"Wegwerf {uuid.uuid4().hex[:6]}"
    created = session.post(f"{BASE_URL}/api/articles", json={"name": name, "variants": []}, timeout=TIMEOUT).json()
    created = created.get("article") or created
    assert _assign(session, created["id"], "test_flach").status_code == 200

    assert session.delete(f"{BASE_URL}/api/articles/{created['id']}", timeout=TIMEOUT).status_code == 200

    rules = _get_rules(session)
    assert name.lower() not in _product_types(rules, "weight_calculation", "formulas", "test_flach")


# ---------------------------------------------------------------------------
# Wirkung auf die Berechnung
# ---------------------------------------------------------------------------

def test_inherited_formula_is_reported(session, rules_with_test_formulas):
    """Eine per Teilstring greifende Regel darf die Maske nicht verschweigen."""
    rules = _get_rules(session)
    rules["weight_calculation"]["formulas"][0]["product_types"] = ["beutel"]
    _put_rules(session, rules)

    name = f"Headerbeutel {uuid.uuid4().hex[:6]}"
    created = session.post(f"{BASE_URL}/api/articles", json={"name": name, "variants": []}, timeout=TIMEOUT).json()
    created = created.get("article") or created
    try:
        body = session.get(f"{BASE_URL}/api/articles/{created['id']}/weight-assignment", timeout=TIMEOUT).json()
        assert body["formula_id"] is None
        assert body["inherited_formula"] is not None
        assert body["inherited_formula"]["matched_by"] == "beutel"
    finally:
        api_oder_direkt(session.delete(f"{BASE_URL}/api/articles/{created['id']}", timeout=TIMEOUT), "articles", created['id'])


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
