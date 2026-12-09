"""
Die Auskunft ueber einen Handelsvertreter nennt seine betreuten Kunden.

Seit 2026-09-25 steht der Vertreter am Kunden als ID
(`customers.sales_representative`). "Partner X betreut Kunde Y" ist eine
Angabe ueber X - die Auskunft nach Art. 15 fand sie aber nicht, weil
`auskunft.PARTNER` nur Stammsatz und Provisionen kannte.

Jetzt steht `customers` als Fundstelle darin, mit zwei Einschraenkungen:

* **nur Nummer und Firma** des Kunden - Name, Anschrift und Kontaktdaten
  eines Privatkunden sind Daten eines Dritten (Art. 15 Abs. 4),
* **nur ein Verweis** (`Fundstelle.verweis`): beim Loeschen des Partners
  zaehlt ein betreuter Kunde nicht als Beleg (der Partner wird davon nicht
  gesperrt), und der Kunde verliert keine Ansprechpartner - das Loeschen
  derselben Tabelle haette sonst `belege_bereinigen` auf ihn losgelassen.
"""
import asyncio
import json
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret-" + "x" * 30)

MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
MARKE = f"TESTPA{uuid.uuid4().hex[:8].upper()}"

KUNDEN = [
    {"id": "k-firma", "customer_number": "K-2026-00001", "company": "Muster GmbH",
     "first_name": "Erika", "last_name": "Muster", "sales_representative": "p1",
     "contacts": [{"first_name": "Max", "email": "max@muster.example"}],
     "email_invoices": "rechnung@muster.example"},
    {"id": "k-privat", "customer_number": "K-2026-00002", "company": None,
     "first_name": "Paul", "last_name": "Privat", "sales_representative": "p1",
     "billing_address": {"street": "Geheimweg 1"}},
    {"id": "k-fremd", "customer_number": "K-2026-00003", "company": "Andere AG",
     "sales_representative": "p2"},
]


@pytest.fixture
def wegwerf():
    from motor.motor_asyncio import AsyncIOMotorClient
    from pymongo import MongoClient
    from pymongo.errors import PyMongoError

    try:
        MongoClient(MONGO_URL, serverSelectionTimeoutMS=3000).admin.command("ping")
    except PyMongoError as exc:
        pytest.skip(f"Keine MongoDB erreichbar: {exc}")
    name = "wawi_partnerauskunft_" + uuid.uuid4().hex[:8]
    schleife = asyncio.new_event_loop()
    client = AsyncIOMotorClient(MONGO_URL, io_loop=schleife)
    db = client[name]
    schleife.run_until_complete(db.commission_partners.insert_one(
        {"id": "p1", "name": "Hans Vertreter", "email": "hans@hv.example"}))
    schleife.run_until_complete(db.customers.insert_many([dict(k) for k in KUNDEN]))
    try:
        yield schleife, db
    finally:
        schleife.run_until_complete(client.drop_database(name))
        client.close()
        schleife.close()


def test_die_auskunft_nennt_die_betreuten_kunden(wegwerf):
    from routes.helpers import auskunft

    schleife, db = wegwerf
    daten, _ = schleife.run_until_complete(auskunft.sammle(db, auskunft.PARTNER, ["p1"]))
    kunden = daten["customers"]
    assert kunden["bezeichnung"] == "Betreute Kunden"
    assert kunden["eintraege"] == [
        {"customer_number": "K-2026-00001", "company": "Muster GmbH"},
        {"customer_number": "K-2026-00002", "company": None},
    ]
    text = json.dumps(daten, default=str)
    for dritter in ("Erika", "Paul", "Privat", "Geheimweg", "max@", "rechnung@", "Andere AG"):
        assert dritter not in text, f"{dritter} gehoert nicht in die Partnerauskunft"


def test_ein_betreuter_kunde_ist_kein_beleg(wegwerf):
    from routes.helpers import auskunft, loeschen

    schleife, db = wegwerf
    assert schleife.run_until_complete(
        loeschen.referenzen(db, auskunft.PARTNER, ["p1"], ohne=("commission_partners",))) == {}
    satz = schleife.run_until_complete(db.commission_partners.find_one({"id": "p1"}, {"_id": 0}))
    ergebnis = schleife.run_until_complete(loeschen.loesche_geschaeftspartner(
        db, sammlung="commission_partners", satz=satz, fundstellen=auskunft.PARTNER,
        werte=["p1"], pseudonym=loeschen.partner_pseudonym))
    assert ergebnis["art"] == "geloescht", ergebnis
    kunde = schleife.run_until_complete(db.customers.find_one({"id": "k-firma"}))
    assert kunde["contacts"] and kunde["email_invoices"], \
        "der betreute Kunde wurde wie ein Beleg bereinigt"


def test_verweise_sind_abgezaehlt():
    """Ein Verweis haelt die Person nicht fest und wird beim Loeschen nicht wie
    ein Beleg bereinigt - jeder braucht deshalb eine Stelle, die ihn abraeumt.
    Der Partner: `kunden_ohne_vertreter` im Loesch-Endpunkt. Das Musterlager
    (seit 2026-12-09): `sample_service.herkunft_entfernen`."""
    from routes.helpers import auskunft

    muster = ["sample_articles", "sample_movements"]
    assert [f.sammlung for f in auskunft.KUNDE if f.verweis] == muster
    assert [f.sammlung for f in auskunft.LIEFERANT if f.verweis] == muster
    assert not [f for f in auskunft.MITARBEITER if f.verweis]
    assert [f.sammlung for f in auskunft.PARTNER if f.verweis] == ["customers"]


@pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
def test_der_export_enthaelt_die_kunden():
    from pymongo import MongoClient

    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=60)
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    db = MongoClient(MONGO_URL)[os.environ.get("DB_NAME", "business_central")]
    partner = s.post(f"{BASE_URL}/api/commission-partners",
                     json={"name": f"{MARKE} Hans"}, timeout=60).json()
    kunde = s.post(f"{BASE_URL}/api/customers", json={
        "company": f"{MARKE} GmbH", "first_name": "Geheim", "last_name": "Vorname",
        "sales_representative": partner["id"]}, timeout=60).json()
    try:
        r = s.get(f"{BASE_URL}/api/commission-partners/{partner['id']}/export", timeout=60)
        assert r.status_code == 200, r.text
        eintraege = r.json()["daten"]["customers"]["eintraege"]
        assert eintraege == [{"customer_number": kunde["customer_number"],
                              "company": f"{MARKE} GmbH"}]
        assert "Geheim" not in r.text
    finally:
        db.customers.delete_one({"id": kunde["id"]})
        db.commission_partners.delete_one({"id": partner["id"]})
