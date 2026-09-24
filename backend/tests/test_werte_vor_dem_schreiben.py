"""
Werte werden vor dem Schreiben geprueft (AUDIT.md #76).

Die `dict`-Endpunkte prueften Schluessel, aber keine Werte. Was geschrieben
war, musste spaeter durch ein `response_model` und fiel dort mit 500. Die
Anfragen-Uebersichten bauten ihre Modelle ohne Auffangnetz: ein einziger Beleg
mit einer Menge als Text legte die **ganze** Liste lahm. `PUT
/purchase-inquiries/{id}` nahm dazu jeden Schluessel ausser vieren an, auch
Punkt-Pfade wie `items.0.quantity`.

Unit-Tests fuer die beiden Helfer und Integrationstests gegen die laufende API.
"""
import os
import sys
import uuid
from pathlib import Path
from typing import List, Optional

import pytest
import requests
from fastapi import HTTPException, Response
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers import lesbare, validiere_gegen  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
TIMEOUT = 30
MARKE = f"TEST76_{uuid.uuid4().hex[:8]}"
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")


class _Pos(BaseModel):
    quantity: int = 0


class _Beleg(BaseModel):
    id: str
    nummer: str = ""
    notes: Optional[str] = None
    customer_id: Optional[str] = None
    items: List[_Pos] = []


# ---------------------------------------------------------------------------
# Helfer
# ---------------------------------------------------------------------------

def test_falscher_wert_wird_abgelehnt():
    with pytest.raises(HTTPException) as fehler:
        validiere_gegen(_Beleg, {"id": "1"}, {"items": [{"quantity": "viel"}]})
    assert fehler.value.status_code == 422
    assert fehler.value.detail[0]["loc"][:3] == ["items", 0, "quantity"]


def test_objekt_statt_id_wird_abgelehnt():
    with pytest.raises(HTTPException):
        validiere_gegen(_Beleg, {"id": "1"}, {"customer_id": {"$ne": None}})


def test_altlast_an_anderer_stelle_blockiert_nicht():
    """Ein Altbeleg, der schon vorher nicht ganz passt, bleibt speicherbar,
    solange der Aufruf die kaputte Stelle nicht anfasst."""
    kaputt = {"id": "1", "items": [{"quantity": "altlast"}]}
    validiere_gegen(_Beleg, kaputt, {"notes": "neu"})
    with pytest.raises(HTTPException):
        validiere_gegen(_Beleg, kaputt, {"items": [{"quantity": "wieder kaputt"}]})
    validiere_gegen(_Beleg, kaputt, {"items": [{"quantity": 5}]})  # die Reparatur geht


def test_lesbare_ueberspringt_und_meldet():
    antwort = Response()
    ergebnis = lesbare([{"id": "1", "nummer": "A-1"},
                        {"id": "2", "nummer": "A-2", "items": [{"quantity": "x"}]},
                        {"id": "3", "nummer": "A-3"}],
                       _Beleg, antwort=antwort, nummernfeld="nummer")
    assert [b.id for b in ergebnis] == ["1", "3"]
    assert antwort.headers["X-Unreadable-Count"] == "1"
    assert antwort.headers["X-Unreadable"] == "A-2"


def test_lesbare_ohne_ausfall_setzt_keinen_kopf():
    antwort = Response()
    lesbare([{"id": "1"}], _Beleg, antwort=antwort, nummernfeld="nummer")
    assert "X-Unreadable-Count" not in antwort.headers


# ---------------------------------------------------------------------------
# Gegen die laufende API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT, json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")})
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    yield s
    try:
        from pymongo import MongoClient
        client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
        db = client[os.environ.get("DB_NAME", "business_central")]
        kunden = [k["id"] for k in db.customers.find({"company": {"$regex": MARKE}}, {"id": 1})]
        for sammlung in ("purchase_inquiries", "sales_quotes", "invoices"):
            db[sammlung].delete_many({"customer_id": {"$in": kunden}})
        db.customers.delete_many({"id": {"$in": kunden}})
        client.close()
    except Exception:  # pragma: no cover
        pass


@pytest.fixture(scope="module")
def kunde(session):
    r = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "company": f"{MARKE} GmbH", "first_name": "T", "last_name": "76"})
    assert r.status_code == 200, r.text
    return r.json()


def _anfrage(session, kunde):
    r = session.post(f"{BASE_URL}/api/purchase-inquiries", timeout=TIMEOUT, json={
        "customer_id": kunde["id"], "notes": MARKE,
        "items": [{"position_number": 1, "article_name": "Beutel", "quantity": 1000}]})
    assert r.status_code in (200, 201), r.text
    return r.json()


@braucht_api
def test_menge_als_text_legt_die_uebersicht_nicht_mehr_lahm(session, kunde):
    """Der Kern des Befunds."""
    anfrage = _anfrage(session, kunde)
    r = session.put(f"{BASE_URL}/api/purchase-inquiries/{anfrage['id']}", timeout=TIMEOUT,
                    json={"items": [{"position_number": 1, "quantity": "viel"}]})
    assert r.status_code == 422, r.text
    liste = session.get(f"{BASE_URL}/api/purchase-inquiries", timeout=TIMEOUT)
    assert liste.status_code == 200, "die Uebersicht ist wegen eines Belegs ausgefallen"


@braucht_api
def test_punkt_pfad_und_fremde_felder_werden_nicht_geschrieben(session, kunde):
    anfrage = _anfrage(session, kunde)
    r = session.put(f"{BASE_URL}/api/purchase-inquiries/{anfrage['id']}", timeout=TIMEOUT,
                    json={"items.0.quantity": "viel", "inquiry_number": "EA-FALSCH",
                          "notes": f"{MARKE} geaendert"})
    assert r.status_code == 200, r.text
    danach = session.get(f"{BASE_URL}/api/purchase-inquiries/{anfrage['id']}", timeout=TIMEOUT)
    assert danach.status_code == 200, danach.text
    beleg = danach.json()
    assert beleg["notes"] == f"{MARKE} geaendert"
    assert beleg["inquiry_number"] == anfrage["inquiry_number"]
    assert beleg["items"][0]["quantity"] == 1000


@braucht_api
def test_ein_altbeleg_faellt_aus_der_liste_und_wird_gemeldet(session, kunde):
    """Was schon kaputt in der Datenbank liegt, darf die Liste nicht reissen."""
    anfrage = _anfrage(session, kunde)
    from pymongo import MongoClient
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    try:
        client[os.environ.get("DB_NAME", "business_central")].purchase_inquiries.update_one(
            {"id": anfrage["id"]}, {"$set": {"items.0.quantity": "altlast"}})
    finally:
        client.close()
    liste = session.get(f"{BASE_URL}/api/purchase-inquiries", timeout=TIMEOUT)
    assert liste.status_code == 200, liste.text
    assert anfrage["id"] not in [a["id"] for a in liste.json()]
    assert int(liste.headers.get("X-Unreadable-Count", 0)) >= 1
    assert anfrage["inquiry_number"] in liste.headers.get("X-Unreadable", "")


@braucht_api
def test_angebot_mit_menge_als_text_wird_abgelehnt(session, kunde):
    q = session.post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
        "customer_id": kunde["id"], "items": [{
            "position_number": 1, "article_id": f"art-{MARKE}", "article_name": "Beutel",
            "quantity": 1000, "price_per_1000": 50, "staffed_prices": [{"quantity": 1000}]}]})
    assert q.status_code in (200, 201), q.text
    beleg = session.get(f"{BASE_URL}/api/sales-quotes/{q.json()['id']}", timeout=TIMEOUT).json()
    kaputt = [dict(beleg["items"][0], quantity="viel")]
    r = session.put(f"{BASE_URL}/api/sales-quotes/{beleg['id']}", timeout=TIMEOUT,
                    json={"items": kaputt})
    assert r.status_code == 422, r.text
    detail = session.get(f"{BASE_URL}/api/sales-quotes/{beleg['id']}", timeout=TIMEOUT)
    assert detail.status_code == 200
    # Normales Bearbeiten geht weiter.
    ok = session.put(f"{BASE_URL}/api/sales-quotes/{beleg['id']}", timeout=TIMEOUT,
                     json={"notes": f"{MARKE} ok"})
    assert ok.status_code == 200, ok.text


@braucht_api
def test_rechnung_mit_menge_als_text_wird_abgelehnt(session, kunde):
    r = session.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": kunde["id"], "notes": MARKE,
        "items": [{"article_name": "Beutel", "quantity": 1000, "price_per_1000": 50,
                   "tax_rate": 19.0}]})
    assert r.status_code in (200, 201), r.text
    rechnung = r.json()
    antwort = session.put(f"{BASE_URL}/api/invoices/{rechnung['id']}", timeout=TIMEOUT,
                          json={"items": [{"article_name": "Beutel", "quantity": "abc"}]})
    assert antwort.status_code == 422, antwort.text
    assert session.get(f"{BASE_URL}/api/invoices/{rechnung['id']}",
                       timeout=TIMEOUT).status_code == 200
