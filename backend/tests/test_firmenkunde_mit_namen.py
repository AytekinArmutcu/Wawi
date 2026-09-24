"""
Firmenkunden erscheinen in Mahnwesen und Provisionsliste mit Namen (AUDIT.md #130).

Ueberfaelligenliste, Mahnung und Provisionsabrechnung lasen
`customer.get("company_name")` - Kunden haben aber `company` (CLAUDE.md 5.1a).
Jeder Firmenkunde stand dort namenlos; bei der Mahnung ging das an den
Kunden.

Sucher ueber alle Routen und Integrationstest gegen die laufende API.
"""
import os
import re
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

BACKEND = Path(__file__).resolve().parents[1]
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
TIMEOUT = 30
MARKE = f"TEST_FIRMA130_{uuid.uuid4().hex[:8]}"

#: Ein Kundenobjekt, aus dem `company_name` gelesen wird. Die Firma selbst
#: (`company_settings`) hat das Feld tatsaechlich - die ist nicht gemeint.
MUSTER = re.compile(r"\b(customer\w*|kunde\w*|cust\w*)\.get\(\s*['\"]company_name['\"]")


def test_keine_route_liest_company_name_am_kunden():
    funde = []
    for datei in sorted((BACKEND / "routes").rglob("*.py")):
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            if MUSTER.search(zeile):
                funde.append(f"{datei.name}:{nr}: {zeile.strip()[:100]}")
    assert not funde, "Kunden haben `company`, nicht `company_name`:\n  " + "\n  ".join(funde)


def test_der_sucher_sieht_das_muster():
    assert MUSTER.search('customer.get("company_name") or x')
    assert not MUSTER.search('company_settings.get("company_name")')


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT, json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")})
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    yield s
    _aufraeumen()


def _aufraeumen():
    try:
        from pymongo import MongoClient
        client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
        db = client[os.environ.get("DB_NAME", "business_central")]
        ids = [r["id"] for r in db.invoices.find({"notes": MARKE}, {"id": 1})]
        db.dunning_processes.delete_many({"invoice_id": {"$in": ids}})
        db.invoices.delete_many({"id": {"$in": ids}})
        db.customers.delete_many({"company": {"$regex": MARKE}})
        client.close()
    except Exception:        # pragma: no cover
        pass


@pytest.fixture(scope="module")
def ueberfaellig(session):
    firma = f"{MARKE} Verpackungs GmbH"
    kunde = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "company": firma, "first_name": "Erika", "last_name": "Muster"})
    assert kunde.status_code == 200, kunde.text
    faellig = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    r = session.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": kunde.json()["id"], "notes": MARKE,
        "due_date": faellig,
        "items": [{"article_name": "TEST", "quantity": 1000, "price_per_1000": 100,
                   "tax_rate": 19.0}]})
    assert r.status_code in (200, 201), r.text
    rechnung = r.json()
    assert session.put(f"{BASE_URL}/api/invoices/{rechnung['id']}/status", timeout=TIMEOUT,
                       json={"status": "sent"}).status_code == 200
    return {"firma": firma, "rechnung": rechnung}


@braucht_api
def test_ueberfaelligenliste_nennt_die_firma(session, ueberfaellig):
    r = session.get(f"{BASE_URL}/api/dunning-processes/overdue-invoices", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    daten = r.json()
    zeilen = daten if isinstance(daten, list) else (daten.get("invoices") or daten.get("items") or [])
    eintrag = next(z for z in zeilen
                   if (z.get("invoice_id") or z.get("id")) == ueberfaellig["rechnung"]["id"])
    assert eintrag["customer_name"] == ueberfaellig["firma"]


@braucht_api
def test_mahnung_traegt_die_firma(session, ueberfaellig):
    """Die Mahnung geht an den Kunden - dort stand bisher kein Name."""
    r = session.post(f"{BASE_URL}/api/dunning-processes", timeout=TIMEOUT, json={
        "invoice_id": ueberfaellig["rechnung"]["id"], "dunning_level": "zahlungserinnerung"})
    assert r.status_code in (200, 201), r.text
    assert r.json()["customer_name"] == ueberfaellig["firma"]
