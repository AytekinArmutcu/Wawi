"""Zuordnung Auftragsbestätigung ↔ Bestellung ↔ Angebot.

Die AB entstand ursprünglich nur aus der Bestellung; seit es den Weg
„Angebot → Auftragsbestätigung" gibt, kann sie an der Bestellung hängen, am
Angebot, oder an beidem. Geprüft wird

  * `find_confirmation_for_order`: erst über die Bestellung, dann über das
    Angebot — dort aber nur **herrenlose** ABs,
  * `adopt_orphan_confirmation`: die Bestellung übernimmt eine aus dem Angebot
    erzeugte AB, statt eine zweite anzulegen,
  * `order_positions_already_confirmed`: bei mehreren Lieferanten bestätigt die
    zweite Bestellung nichts ein zweites Mal.

Die Logik-Tests laufen gegen einen minimalen Fake-Motor (Muster:
``test_attachment_helpers.py``), die beiden Endpunkt-Tests gegen die laufende
API. **Es wird nie `send-email` aufgerufen.**
"""
import asyncio
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests
from _testdaten import bestellungen_direkt_entfernen, api_oder_direkt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Der Import zieht `routes/__init__.py` und damit die ganze App nach sich, und
# `helpers/auth.py` besteht beim Import auf `JWT_SECRET` (bewusst ohne Fallback,
# CLAUDE.md §5.8). Im Testprozess genügt irgendein Wert — signiert wird hier
# nichts. Ohne das bricht schon das Einsammeln der Tests ab.
os.environ.setdefault("JWT_SECRET", "pytest-only")

from routes.helpers.confirmations import (  # noqa: E402
    adopt_orphan_confirmation,
    find_confirmation_for_order,
    order_positions_already_confirmed,
    quote_id_of,
    quote_position_numbers,
)

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
ADMIN_EMAIL = os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de")
ADMIN_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
TIMEOUT = 20


# ---------------------------------------------------------------------------
# Fake-Motor
# ---------------------------------------------------------------------------

def _matches(doc, query):
    for key, want in query.items():
        have = doc.get(key)
        if isinstance(want, dict) and "$in" in want:
            if have not in want["$in"]:
                return False
        elif have != want:
            return False
    return True


class _FakeCursor:
    def __init__(self, docs):
        self._docs = docs

    def __aiter__(self):
        async def gen():
            for doc in self._docs:
                yield doc
        return gen()

    async def to_list(self, _n):
        return list(self._docs)


class _FakeCollection:
    def __init__(self, docs=None):
        self.docs = list(docs or [])

    def find(self, query, _projection=None):
        return _FakeCursor([d for d in self.docs if _matches(d, query)])

    async def find_one(self, query, _projection=None):
        for doc in self.docs:
            if _matches(doc, query):
                return doc
        return None

    async def find_one_and_update(self, query, update, projection=None, return_document=None):
        for doc in self.docs:
            if _matches(doc, query):
                doc.update(update["$set"])
                return doc
        return None


class _FakeDb:
    def __init__(self, confirmations=None):
        self.order_confirmations = _FakeCollection(confirmations)


def _run(coro):
    return asyncio.get_event_loop_policy().new_event_loop().run_until_complete(coro)


# ---------------------------------------------------------------------------
# quote_id_of / quote_position_numbers
# ---------------------------------------------------------------------------

def test_quote_id_akzeptiert_beide_schreibweisen():
    """Altbestände tragen `quote_id`, neuere `sales_quote_id`."""
    assert quote_id_of({"sales_quote_id": "a"}) == "a"
    assert quote_id_of({"quote_id": "b"}) == "b"
    assert quote_id_of({"sales_quote_id": "", "quote_id": "b"}) == "b"
    assert quote_id_of({}) is None


def test_positionsnummern_bevorzugen_die_des_angebots():
    """Bestellung und AB nummerieren neu — maßgeblich ist die Angebotsnummer."""
    items = [
        {"position_number": 1, "quote_position_number": 3},
        {"position_number": 2},  # Altbeleg ohne quote_position_number
    ]
    assert quote_position_numbers(items) == {3, 2}
    assert quote_position_numbers(None) == set()


# ---------------------------------------------------------------------------
# find_confirmation_for_order
# ---------------------------------------------------------------------------

def test_bestellbezug_hat_vorrang():
    db = _FakeDb([
        {"id": "ab-fremd", "sales_quote_id": "q1", "purchase_order_id": None},
        {"id": "ab-eigen", "sales_quote_id": "q1", "purchase_order_id": "po1"},
    ])
    order = {"id": "po1", "sales_quote_id": "q1"}
    assert _run(find_confirmation_for_order(db, order))["id"] == "ab-eigen"


def test_fallback_auf_das_angebot():
    """Aus dem Angebot erzeugte AB trägt keine `purchase_order_id`."""
    db = _FakeDb([{"id": "ab-aus-angebot", "sales_quote_id": "q1", "purchase_order_id": None}])
    order = {"id": "po1", "sales_quote_id": "q1"}
    assert _run(find_confirmation_for_order(db, order))["id"] == "ab-aus-angebot"


def test_fremde_ab_desselben_angebots_wird_nicht_geliefert():
    """Bei mehreren Lieferanten gehört jede AB zu genau einer Bestellung."""
    db = _FakeDb([{"id": "ab-po2", "sales_quote_id": "q1", "purchase_order_id": "po2"}])
    order = {"id": "po1", "sales_quote_id": "q1"}
    assert _run(find_confirmation_for_order(db, order)) is None


def test_ohne_angebot_kein_fallback():
    db = _FakeDb([{"id": "ab", "sales_quote_id": "q1", "purchase_order_id": None}])
    assert _run(find_confirmation_for_order(db, {"id": "po1"})) is None


# ---------------------------------------------------------------------------
# adopt_orphan_confirmation
# ---------------------------------------------------------------------------

def test_uebernahme_setzt_den_bestellbezug():
    db = _FakeDb([{"id": "ab", "sales_quote_id": "q1", "purchase_order_id": None}])
    order = {"id": "po1", "order_number": "BEST-2026-00001", "sales_quote_id": "q1"}

    uebernommen = _run(adopt_orphan_confirmation(db, order))

    assert uebernommen["purchase_order_id"] == "po1"
    assert uebernommen["order_number"] == "BEST-2026-00001"
    assert db.order_confirmations.docs[0]["purchase_order_id"] == "po1"


def test_uebernahme_greift_nicht_bei_fremder_ab():
    db = _FakeDb([{"id": "ab", "sales_quote_id": "q1", "purchase_order_id": "po2"}])
    order = {"id": "po1", "order_number": "BEST-1", "sales_quote_id": "q1"}
    assert _run(adopt_orphan_confirmation(db, order)) is None
    assert db.order_confirmations.docs[0]["purchase_order_id"] == "po2"


# ---------------------------------------------------------------------------
# order_positions_already_confirmed
# ---------------------------------------------------------------------------

def test_positionen_schon_bestaetigt():
    """AB aus dem Angebot deckt alles ab — die zweite Bestellung legt nichts an."""
    db = _FakeDb([{
        "id": "ab", "sales_quote_id": "q1", "purchase_order_id": "po1",
        "items": [{"position_number": 1}, {"position_number": 2}],
    }])
    order = {"id": "po2", "sales_quote_id": "q1",
             "items": [{"position_number": 1, "quote_position_number": 2}]}
    assert _run(order_positions_already_confirmed(db, order)) is True


def test_disjunkte_positionen_sind_der_normalfall():
    """Je Lieferant eine eigene AB: die Positionen überschneiden sich nicht."""
    db = _FakeDb([{
        "id": "ab1", "sales_quote_id": "q1", "purchase_order_id": "po1",
        "items": [{"position_number": 1, "quote_position_number": 1}],
    }])
    order = {"id": "po2", "sales_quote_id": "q1",
             "items": [{"position_number": 1, "quote_position_number": 2}]}
    assert _run(order_positions_already_confirmed(db, order)) is False


def test_teilweise_abgedeckt_zaehlt_nicht_als_bestaetigt():
    db = _FakeDb([{
        "id": "ab1", "sales_quote_id": "q1", "purchase_order_id": "po1",
        "items": [{"position_number": 1}],
    }])
    order = {"id": "po2", "sales_quote_id": "q1",
             "items": [{"quote_position_number": 1}, {"quote_position_number": 2}]}
    assert _run(order_positions_already_confirmed(db, order)) is False


def test_ohne_angebot_oder_positionen_kein_schutz():
    db = _FakeDb([])
    assert _run(order_positions_already_confirmed(db, {"id": "po", "items": []})) is False
    assert _run(order_positions_already_confirmed(db, {"id": "po", "sales_quote_id": "q1"})) is False


# ---------------------------------------------------------------------------
# Endpunkte
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def headers():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    try:
        r = requests.post(f"{BASE_URL}/api/auth/login",
                          json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=TIMEOUT)
    except requests.RequestException as exc:
        pytest.skip(f"Backend nicht erreichbar: {exc}")
    if r.status_code != 200:
        pytest.skip("Login fehlgeschlagen")
    return {"Authorization": f"Bearer {r.json()['access_token']}",
            "Content-Type": "application/json"}


@pytest.fixture
def scenario(headers, request):
    """Produkt, Kunde, vorhandener Lieferant — plus Aufräumer.

    Die Kundennummer wird explizit gesetzt: eine gezogene `K-`-Nummer risse beim
    Löschen eine Lücke im Nummernkreis und ließe nachfolgende Tests an einem
    Duplicate-Key scheitern.
    """
    tag = uuid.uuid4().hex[:8]
    bag = {"confirmations": [], "orders": [], "quotes": [], "articles": [], "customers": []}

    def _cleanup():
        for cid in bag["confirmations"]:
            api_oder_direkt(requests.delete(f"{BASE_URL}/api/order-confirmations/{cid}", headers=headers, timeout=TIMEOUT), "order_confirmations", cid)
        for oid in bag["orders"]:
            requests.delete(f"{BASE_URL}/api/purchase-orders/{oid}", headers=headers, timeout=TIMEOUT)
        bestellungen_direkt_entfernen(bag["orders"])
        for qid in bag["quotes"]:
            requests.delete(f"{BASE_URL}/api/sales-quotes/{qid}", headers=headers, timeout=TIMEOUT)
        for cid in bag["customers"]:
            requests.delete(f"{BASE_URL}/api/customers/{cid}", headers=headers, timeout=TIMEOUT)
        for aid in bag["articles"]:
            api_oder_direkt(requests.delete(f"{BASE_URL}/api/articles/{aid}", headers=headers, timeout=TIMEOUT), "articles", aid)

    request.addfinalizer(_cleanup)

    suppliers = requests.get(f"{BASE_URL}/api/suppliers", headers=headers, timeout=TIMEOUT).json()
    if not suppliers:
        pytest.skip("Kein Lieferant vorhanden")

    r = requests.post(f"{BASE_URL}/api/articles",
                      json={"name": f"ZZ-Test AB-Bindung {tag}", "variants": []},
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    article = r.json()["article"]
    bag["articles"].append(article["id"])

    r = requests.post(f"{BASE_URL}/api/customers",
                      json={"company": f"ZZ-Test Kunde {tag}", "customer_number": f"TMP-{tag}",
                            "customer_type": "kunde", "first_name": "Test", "last_name": f"Kunde {tag}"},
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    customer = r.json()
    bag["customers"].append(customer["id"])

    return {"article": article, "customer": customer, "supplier": suppliers[0],
            "bag": bag, "tag": tag}


def _order_with_quote(scenario, headers):
    """Bestellung als Entwurf mit freigegebenem Schatten-Angebot."""
    article = scenario["article"]
    r = requests.post(f"{BASE_URL}/api/purchase-orders/quick-create", json={
        "customer_id": scenario["customer"]["id"],
        "supplier_id": scenario["supplier"]["id"],
        "status_target": "draft",
        "create_sales_quote": True,
        "items": [{
            "article_id": article["id"], "article_name": article["name"],
            "quantity": 4000, "purchase_price_per_1000": 20.0,
            "sales_price_per_1000": 40.0, "width": 100, "length": 200,
        }],
    }, headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    res = r.json()
    scenario["bag"]["orders"].append(res["order_id"])
    scenario["bag"]["quotes"].append(res["sales_quote_id"])
    return res


def _confirmations_of(quote_id, headers):
    alle = requests.get(f"{BASE_URL}/api/order-confirmations", headers=headers, timeout=TIMEOUT).json()
    return [c for c in alle if c.get("sales_quote_id") == quote_id]


def test_bestellung_uebernimmt_die_ab_aus_dem_angebot(scenario, headers):
    """Der Kern: erst Angebot → AB, dann „Bestellt" — es bleibt bei einer AB."""
    res = _order_with_quote(scenario, headers)

    r = requests.post(f"{BASE_URL}/api/sales-quotes/{res['sales_quote_id']}/convert-to-confirmation",
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    ab_id = r.json()["confirmation_id"]
    scenario["bag"]["confirmations"].append(ab_id)

    # Frisch aus dem Angebot: noch ohne Bestellbezug.
    vorher = requests.get(f"{BASE_URL}/api/order-confirmations/{ab_id}",
                          headers=headers, timeout=TIMEOUT).json()
    assert not vorher.get("purchase_order_id")

    r = requests.put(f"{BASE_URL}/api/purchase-orders/{res['order_id']}",
                     json={"status": "ordered"}, headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    nachher = requests.get(f"{BASE_URL}/api/order-confirmations/{ab_id}",
                           headers=headers, timeout=TIMEOUT).json()
    assert nachher["purchase_order_id"] == res["order_id"]
    assert nachher["order_number"] == r.json()["order_number"]

    # Und es ist genau **eine** geblieben.
    assert len(_confirmations_of(res["sales_quote_id"], headers)) == 1


def test_zweite_ab_zum_selben_angebot_wird_abgelehnt(scenario, headers):
    """Echter Doppelschutz statt „trotzdem erstellen"."""
    res = _order_with_quote(scenario, headers)

    r = requests.post(f"{BASE_URL}/api/sales-quotes/{res['sales_quote_id']}/convert-to-confirmation",
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    scenario["bag"]["confirmations"].append(r.json()["confirmation_id"])
    erste_nummer = r.json()["confirmation_number"]

    r = requests.post(f"{BASE_URL}/api/sales-quotes/{res['sales_quote_id']}/convert-to-confirmation",
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 400, r.text
    # Die Meldung nennt die vorhandene Nummer — sonst sucht man sie von Hand.
    assert erste_nummer in r.json().get("detail", "")

    assert len(_confirmations_of(res["sales_quote_id"], headers)) == 1


def test_bestellt_zuerst_dann_kein_zweiter_weg(scenario, headers):
    """Gegenrichtung: nach „Bestellt" legt der Angebots-Weg nichts mehr an."""
    res = _order_with_quote(scenario, headers)

    r = requests.put(f"{BASE_URL}/api/purchase-orders/{res['order_id']}",
                     json={"status": "ordered"}, headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    vorhandene = _confirmations_of(res["sales_quote_id"], headers)
    assert len(vorhandene) == 1
    scenario["bag"]["confirmations"].append(vorhandene[0]["id"])

    r = requests.post(f"{BASE_URL}/api/sales-quotes/{res['sales_quote_id']}/convert-to-confirmation",
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 400, r.text
    assert len(_confirmations_of(res["sales_quote_id"], headers)) == 1
