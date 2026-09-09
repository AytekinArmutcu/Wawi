"""
IDs aus einem dict-Rumpf sind Text, kein Suchausdruck (AUDIT.md #26).

Ueber 30 Endpunkte nehmen ihren Rumpf als rohes ``dict``. Eine ID daraus ging
ungeprueft in die Query::

    order = await db.purchase_orders.find_one({"id": data["order_id"]})

MongoDB nimmt dort nicht nur eine Zeichenkette, sondern auch einen
**Operator**: ``{"order_id": {"$gt": ""}}`` trifft die erste beliebige
Bestellung.

Der unmittelbare Schaden ist ueberschaubar - Beleg-IDs sind im System ohnehin
lesbar. Die **Wirkung** ist es nicht: an diesen Stellen haengen Ist-Mengen, das
Verschieben von Lieferwochen und das Anlegen von Nachbestellungen. Und ein
spaeterer Filter nach Zustaendigkeit waere so umgehbar - der Operator sucht
sich sein Dokument, bevor die Bedingung greift.

Unit-Test fuer den Helfer, Integrationstest fuer die Endpunkte, dazu ein
Sucher ueber alle Routen.
"""
import ast
import os
import re
import sys
from pathlib import Path

import pytest
import requests
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers.ids import MAX_ID_LAENGE, as_id, optional_id  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
TIMEOUT = 30


# ---------------------------------------------------------------------------
# Der Helfer
# ---------------------------------------------------------------------------

def test_normale_id_kommt_durch():
    assert as_id("6f8c1e2a-1111-2222-3333-444455556666") == "6f8c1e2a-1111-2222-3333-444455556666"
    assert as_id("  art-abc123  ") == "art-abc123"


def test_nicht_uuid_bleibt_erlaubt():
    """Nicht alle IDs im System sind UUIDs - Altbestand, Tests und die
    zusammengesetzten Eintrags-IDs des Produktionsplans sehen anders aus."""
    assert as_id("po-1::sup-2::12-2026") == "po-1::sup-2::12-2026"


@pytest.mark.parametrize("boese", [
    {"$gt": ""},
    {"$ne": None},
    {"$regex": ".*"},
    ["a", "b"],
    42,
    None,
    "",
    "   ",
    "x" * (MAX_ID_LAENGE + 1),
])
def test_operatoren_und_unsinn_werden_abgewiesen(boese):
    with pytest.raises(HTTPException) as exc:
        as_id(boese, "order_id")
    assert exc.value.status_code == 422
    assert "order_id" in exc.value.detail


def test_optionale_id_darf_fehlen():
    assert optional_id(None) is None
    assert optional_id("") is None
    assert optional_id("abc") == "abc"
    with pytest.raises(HTTPException):
        optional_id({"$gt": ""})


# ---------------------------------------------------------------------------
# Keine Stelle uebersehen
# ---------------------------------------------------------------------------

def _route_handler(quelle: str) -> set:
    """Namen der Funktionen, die direkt an einem `@router.`-Dekorator haengen."""
    namen = set()
    baum = ast.parse(quelle)
    for knoten in ast.walk(baum):
        if not isinstance(knoten, (ast.AsyncFunctionDef, ast.FunctionDef)):
            continue
        for deko in knoten.decorator_list:
            text = ast.dump(deko)
            if "'router'" in text or '"router"' in text:
                namen.add(knoten.name)
    return namen


def test_kein_ungeprueftes_id_feld_mehr_in_einer_route():
    """Der Sucher betrachtet nur **Endpunkte** mit einem `dict`-Rumpf.

    Hilfsfunktionen, die ein bereits geladenes Dokument als `dict` bekommen,
    sind nicht gemeint - deren Werte stammen aus der Datenbank, nicht vom
    Aufrufer.
    """
    muster = re.compile(
        r'(find_one|find|update_one|update_many|delete_one|delete_many)\('
        r'\s*\{"[a-z_]+":\s*([a-z_]+)(\[|\.get\()')
    offen = []
    for datei in sorted((BACKEND / "routes").rglob("*.py")):
        quelle = datei.read_text(encoding="utf-8")
        handler = _route_handler(quelle)
        baum = ast.parse(quelle)
        for knoten in ast.walk(baum):
            if not isinstance(knoten, (ast.AsyncFunctionDef, ast.FunctionDef)):
                continue
            if knoten.name not in handler:
                continue
            dict_args = {a.arg for a in knoten.args.args + knoten.args.kwonlyargs
                         if isinstance(getattr(a, "annotation", None), ast.Name)
                         and a.annotation.id == "dict"}
            if not dict_args:
                continue
            rumpf = ast.get_source_segment(quelle, knoten) or ""
            for nr, zeile in enumerate(rumpf.splitlines(), knoten.lineno):
                m = muster.search(zeile)
                if m and m.group(2) in dict_args and "as_id(" not in zeile:
                    offen.append(f"{datei.name}:{nr} ({knoten.name}): {zeile.strip()[:90]}")
    assert not offen, "ungeprueftes ID-Feld:\n  " + "\n  ".join(offen)


def test_der_sucher_findet_ueberhaupt_etwas():
    """Absicherung gegen einen Sucher, der aus Versehen nichts mehr prueft."""
    quelle = (BACKEND / "routes" / "warehouse.py").read_text(encoding="utf-8")
    assert quelle.count("as_id(") >= 5
    assert _route_handler(quelle), "keine Route-Handler erkannt"


# ---------------------------------------------------------------------------
# Die Endpunkte
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT, json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
    })
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


OPERATOR = {"$gt": ""}


@braucht_api
def test_wareneingang_nimmt_keinen_operator(session):
    """Der Kern: sonst haette die Ist-Menge die erste beliebige Bestellung
    getroffen."""
    r = session.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT,
                    json={"items": [{"order_id": OPERATOR, "item_index": 0,
                                     "delivered_quantity": 999}]})
    assert r.status_code == 422, r.text


@braucht_api
def test_an_die_logistik_nimmt_keinen_operator(session):
    r = session.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics",
                     timeout=TIMEOUT, json={"items": [{"order_id": OPERATOR, "item_index": 0}]})
    assert r.status_code == 422, r.text


@braucht_api
def test_nachbestellung_nimmt_keinen_operator(session):
    r = session.post(f"{BASE_URL}/api/warehouse/incoming/reorder", timeout=TIMEOUT,
                     json={"order_id": OPERATOR, "item_index": 0, "quantity": 100,
                           "target_week": 12, "target_year": 2026})
    assert r.status_code == 422, r.text


@braucht_api
def test_kw_verschieben_nimmt_keinen_operator(session):
    r = session.put(f"{BASE_URL}/api/warehouse/incoming/shift-item", timeout=TIMEOUT,
                    json={"order_id": OPERATOR, "item_index": 0,
                          "new_week": 12, "new_year": 2026})
    assert r.status_code == 422, f"Operator kam durch: {r.text}"


@braucht_api
def test_unbekannte_id_bleibt_404(session):
    """Der Waechter darf den Normalfall nicht in ein 422 drehen."""
    r = session.post(f"{BASE_URL}/api/warehouse/incoming/reorder", timeout=TIMEOUT,
                     json={"order_id": "gibt-es-nicht", "item_index": 0, "quantity": 100,
                           "target_week": 12, "target_year": 2026})
    assert r.status_code == 404, r.text
