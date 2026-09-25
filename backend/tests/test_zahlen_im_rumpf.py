"""
`NaN`, `Infinity` und negative Betraege kommen nicht mehr durch (AUDIT.md #77).

Kein Modell trug eine Untergrenze, und Pythons JSON-Parser nimmt `NaN` und
`Infinity` an. Eine Rechnungsposition `{"quantity": NaN, "price_per_1000":
Infinity, "tax_rate": -19}` wurde gespeichert und landete in PDF, ZUGFeRD-XML
und DATEV-Stapel; negative Mengen und Preise gingen ueberall durch. Dazu
nahmen Nachbestellung und KW-Verschiebung Mengen, Wochen und Jahre in
beliebigem Typ.

Unit-Tests fuer Middleware, Helfer und Modelle; Integrationstests gegen die
laufende API, soweit `REACT_APP_BACKEND_URL` gesetzt ist.
"""
import json
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests
from fastapi import FastAPI, HTTPException, Request
from pydantic import ValidationError
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from models.invoice import CreditNoteCreate, InvoiceCreate, InvoiceItemCreate  # noqa: E402
from routes.helpers.zahlen import assert_keine_negativen_betraege, negative_betraege  # noqa: E402
from utils.strenges_json import StrengesJson, ist_strenges_json  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
TIMEOUT = 30


# ---------------------------------------------------------------------------
# Die Middleware
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def echo():
    app = FastAPI()
    app.add_middleware(StrengesJson)

    @app.post("/echo")
    async def echo_(request: Request):
        return {"roh": (await request.body()).decode()}

    @app.get("/echo")
    async def echo_get():
        return {"ok": True}

    return TestClient(app)


@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity"])
def test_nan_und_infinity_werden_abgewiesen(echo, literal):
    rumpf = '{"items": [{"quantity": %s, "price_per_1000": 10}]}' % literal
    r = echo.post("/echo", content=rumpf, headers={"Content-Type": "application/json"})
    assert r.status_code == 422, r.text
    assert literal.lstrip("-") in r.json()["detail"]


def test_gueltiges_json_kommt_unveraendert_an(echo):
    """Die Middleware puffert den Rumpf und muss ihn **vollstaendig** wieder
    zustellen - sonst bekaeme jeder Endpunkt einen leeren."""
    rumpf = json.dumps({"items": [{"quantity": 1e3, "notiz": "NaN im Text ist erlaubt"}]})
    r = echo.post("/echo", content=rumpf, headers={"Content-Type": "application/json; charset=utf-8"})
    assert r.status_code == 200 and r.json()["roh"] == rumpf


def test_anderes_als_json_laeuft_ungeprueft_durch(echo):
    r = echo.post("/echo", content=b"NaN", headers={"Content-Type": "text/plain"})
    assert r.status_code == 200 and r.json()["roh"] == "NaN"
    assert echo.get("/echo").status_code == 200


def test_kaputtes_json_bleibt_sache_von_fastapi():
    assert ist_strenges_json(b'{"a": 1') is None
    assert ist_strenges_json(b'{"a": NaN}') == "NaN"


def test_die_app_haengt_die_middleware_ein():
    from server import app
    assert any(m.cls is StrengesJson for m in app.user_middleware)


# ---------------------------------------------------------------------------
# Der Helfer fuer die dict-Endpunkte
# ---------------------------------------------------------------------------

def test_negative_betraege_werden_gefunden_auch_verschachtelt():
    rumpf = {"items": [{"quantity": 1000, "price_per_1000": -5,
                        "staffed_prices": [{"quantity": -1}], "tax_rate": 120}],
             "transport_costs": 0, "notes": "-5"}
    funde = negative_betraege(rumpf)
    assert "items[0].price_per_1000: -5" in funde
    assert "items[0].staffed_prices[0].quantity: -1" in funde
    assert "items[0].tax_rate: 120" in funde
    assert len(funde) == 3


def test_normale_belege_bleiben_unberuehrt():
    assert_keine_negativen_betraege({"items": [{"quantity": 0, "price_per_1000": 88.5,
                                                "tax_rate": 7, "width": 100}],
                                     "subtotal": 0, "is_stock_item": True})


def test_die_meldung_nennt_die_fundstelle():
    with pytest.raises(HTTPException) as fehler:
        assert_keine_negativen_betraege({"items": [{"quantity": -3}]})
    assert fehler.value.status_code == 422
    assert "items[0].quantity: -3" in fehler.value.detail


# ---------------------------------------------------------------------------
# Die Eingabemodelle der Rechnung
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("feld,wert", [("quantity", -1), ("price_per_1000", -0.01),
                                       ("total_price", -10), ("tax_rate", -19),
                                       ("tax_rate", 119), ("cliche_costs", -50)])
def test_rechnungsposition_weist_unsinn_ab(feld, wert):
    with pytest.raises(ValidationError):
        InvoiceItemCreate(**{"article_name": "x", feld: wert})


def test_rechnungsposition_nimmt_das_uebliche():
    pos = InvoiceItemCreate(article_name="x", quantity=10000, price_per_1000=12.5, tax_rate=7)
    assert pos.tax_rate == 7


def test_fracht_an_rechnung_und_gutschrift_nie_negativ():
    with pytest.raises(ValidationError):
        InvoiceCreate(items=[], transport_costs=-10)
    with pytest.raises(ValidationError):
        CreditNoteCreate(original_invoice_id="i", reason="complaint", items=[], transport_costs=-10)


# ---------------------------------------------------------------------------
# Durch die API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT, json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")})
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


MARKE = f"TEST_ZAHL77_{uuid.uuid4().hex[:8]}"


def _rechnung(session, **position):
    return session.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": "", "notes": MARKE,
        "items": [{"article_name": "TEST", "quantity": 1000, "price_per_1000": 10,
                   "tax_rate": 19.0, **position}]})


@braucht_api
def test_rechnung_mit_nan_wird_abgewiesen(session):
    """Der Kern des Befunds, genau wie nachgestellt."""
    r = session.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT,
                     data='{"invoice_type": "outgoing", "customer_id": "", "notes": "%s", '
                          '"items": [{"article_name": "x", "quantity": NaN, '
                          '"price_per_1000": Infinity, "tax_rate": 19}]}' % MARKE)
    assert r.status_code == 422, r.text


@braucht_api
@pytest.mark.parametrize("position", [{"quantity": -5}, {"price_per_1000": -1}, {"tax_rate": -19}])
def test_rechnung_mit_negativen_werten_wird_abgewiesen(session, position):
    r = _rechnung(session, **position)
    assert r.status_code == 422, r.text


@braucht_api
def test_rechnung_bearbeiten_mit_negativem_preis_wird_abgewiesen(session):
    r = _rechnung(session)
    assert r.status_code in (200, 201), r.text
    rechnung = r.json()
    try:
        r = session.put(f"{BASE_URL}/api/invoices/{rechnung['id']}", timeout=TIMEOUT, json={
            "items": [{"article_name": "TEST", "quantity": 1000, "price_per_1000": -10}]})
        assert r.status_code == 422, r.text
    finally:
        session.delete(f"{BASE_URL}/api/invoices/{rechnung['id']}", timeout=TIMEOUT)


@braucht_api
def test_storno_beleg_bleibt_bearbeitbar(session):
    """Seine Positionen sind negativ - die Pruefung nimmt ihn aus."""
    r = _rechnung(session)
    assert r.status_code in (200, 201), r.text
    original = r.json()
    storno = session.post(f"{BASE_URL}/api/invoices/{original['id']}/storno", timeout=TIMEOUT)
    assert storno.status_code == 200, storno.text
    beleg = session.get(f"{BASE_URL}/api/invoices/{storno.json()['id']}", timeout=TIMEOUT).json()
    try:
        r = session.put(f"{BASE_URL}/api/invoices/{beleg['id']}", timeout=TIMEOUT,
                        json={"items": beleg["items"], "notes": f"{MARKE} geaendert"})
        assert r.status_code != 422, r.text
    finally:
        _aufraeumen()


def _aufraeumen():
    try:
        from pymongo import MongoClient
        client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
        db = client[os.environ.get("DB_NAME", "business_central")]
        ids = [r["id"] for r in db.invoices.find({"notes": {"$regex": MARKE}}, {"id": 1})]
        ids += [r["id"] for r in db.invoices.find({"storno_of_invoice_id": {"$in": ids}}, {"id": 1})]
        db.invoices.delete_many({"id": {"$in": ids}})
        client.close()
    except Exception:        # pragma: no cover
        pass


@pytest.fixture(scope="module")
def bestellung(session):
    tag = uuid.uuid4().hex[:6]
    kunde = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "company": f"ZAHL77_{tag}", "first_name": "Zahl", "last_name": "Test"}).json()
    lieferant = session.post(f"{BASE_URL}/api/suppliers", timeout=TIMEOUT, json={
        "name": f"ZAHL77_L_{tag}"}).json()
    r = session.post(f"{BASE_URL}/api/purchase-orders/quick-create", timeout=TIMEOUT, json={
        "customer_id": kunde["id"], "supplier_id": lieferant["id"], "status_target": "draft",
        "items": [{"article_id": f"art-{tag}", "article_name": "ZAHL77", "quantity": 1000,
                   "purchase_price_per_1000": 10, "sales_price_per_1000": 20}]})
    assert r.status_code == 200, r.text
    yield r.json()["order_id"]
    session.delete(f"{BASE_URL}/api/purchase-orders/{r.json()['order_id']}", timeout=TIMEOUT)
    session.delete(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT)
    session.delete(f"{BASE_URL}/api/suppliers/{lieferant['id']}", timeout=TIMEOUT)


@braucht_api
@pytest.mark.parametrize("woche,jahr", [("abc", 2026), (0, 2026), (54, 2026), (12, "2026")])
def test_verschiebung_nimmt_nur_echte_kalenderwochen(session, bestellung, woche, jahr):
    """Vorher ging ein Text in die Lieferwoche und riss den Produktionsplan mit."""
    r = session.put(f"{BASE_URL}/api/warehouse/incoming/shift-item", timeout=TIMEOUT,
                    json={"order_id": bestellung, "item_index": 0,
                          "new_week": woche, "new_year": jahr})
    assert r.status_code == 422, r.text


@braucht_api
@pytest.mark.parametrize("menge", [-5, 0, "viel"])
def test_nachbestellung_nimmt_nur_positive_mengen(session, bestellung, menge):
    r = session.post(f"{BASE_URL}/api/warehouse/incoming/reorder", timeout=TIMEOUT,
                     json={"order_id": bestellung, "item_index": 0, "reorder_quantity": menge,
                           "target_week": 20, "target_year": 2026})
    assert r.status_code == 422, r.text


@braucht_api
def test_bestellung_mit_negativem_preis_wird_abgewiesen(session, bestellung):
    order = session.get(f"{BASE_URL}/api/purchase-orders/{bestellung}", timeout=TIMEOUT).json()
    items = [{**order["items"][0], "purchase_price_per_1000": -10}]
    r = session.put(f"{BASE_URL}/api/purchase-orders/{bestellung}", json={"items": items},
                    timeout=TIMEOUT)
    assert r.status_code == 422, r.text
