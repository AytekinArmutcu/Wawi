"""
Der Handelsvertreter steht am Kunden als ID, nicht als Name (AUDIT.md #85, #48).

Bis 2026-09-25 speicherte die Kundenmaske in `customers.sales_representative`
den Namen des Handelsvertreters. Eine Umbenennung zog nicht nach, und nach dem
Loeschen (#85) stand am Kunden weiter der Name einer Person, die das System
nicht mehr kennt - auch keine Auskunft und keine Loeschung fand ihn dort.

Jetzt:

* gespeichert wird die ID (oder "ICH"), der Name kommt beim Lesen als
  `sales_representative_name` dazu,
* Anlegen und Aendern nehmen nur "ICH", nichts, eine bestehende Partner-ID
  oder den unveraenderten bisherigen Wert (Altbestand),
* ein geloeschter Vertreter ist nicht mehr zuordenbar (409) und verschwindet
  beim Loeschen aus allen Kunden,
* `scripts/migrate_vertreter_ids.py` stellt eindeutige Namen um.
"""
import asyncio
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret-" + "x" * 30)

BACKEND = Path(__file__).resolve().parents[1]
MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 60
MARKE = f"TESTVT{uuid.uuid4().hex[:8].upper()}"


# ---------------------------------------------------------------------------
# Wegwerf-Datenbank: Namen beim Lesen, Migration
# ---------------------------------------------------------------------------

@pytest.fixture
def wegwerf():
    from motor.motor_asyncio import AsyncIOMotorClient
    from pymongo import MongoClient
    from pymongo.errors import PyMongoError

    try:
        MongoClient(MONGO_URL, serverSelectionTimeoutMS=3000).admin.command("ping")
    except PyMongoError as exc:
        pytest.skip(f"Keine MongoDB erreichbar: {exc}")
    name = "wawi_vertreter_test_" + uuid.uuid4().hex[:8]
    schleife = asyncio.new_event_loop()
    client = AsyncIOMotorClient(MONGO_URL, io_loop=schleife)
    try:
        yield schleife, client[name]
    finally:
        schleife.run_until_complete(client.drop_database(name))
        client.close()
        schleife.close()


def test_der_name_kommt_beim_lesen_dazu(wegwerf):
    from routes.customers import mit_vertreternamen

    schleife, db = wegwerf
    schleife.run_until_complete(db.commission_partners.insert_one({"id": "p1", "name": "Hans Muster"}))
    kunden = [{"id": "a", "sales_representative": "p1"}, {"id": "b", "sales_representative": "ICH"},
              {"id": "c", "sales_representative": "Altname"}, {"id": "d"}]
    schleife.run_until_complete(mit_vertreternamen(db, kunden))
    assert [k["sales_representative_name"] for k in kunden] == ["Hans Muster", "ICH", "Altname", None]
    assert kunden[0]["sales_representative"] == "p1", "die ID bleibt stehen"


def test_die_migration_stellt_nur_eindeutige_namen_um(wegwerf):
    from scripts.migrate_vertreter_ids import migriere

    schleife, db = wegwerf
    schleife.run_until_complete(db.commission_partners.insert_many([
        {"id": "p-hans", "name": "Hans Muster"},
        {"id": "p-d1", "name": "Doppelt"}, {"id": "p-d2", "name": "Doppelt"},
        {"id": "p-alt", "name": "Weg", "geloescht_am": "2026-09-01"},
    ]))
    werte = {"k1": " hans  MUSTER", "k2": "Doppelt", "k3": "Weg", "k4": "ICH",
             "k5": "p-hans", "k6": "Niemand", "k7": None}
    schleife.run_until_complete(db.customers.insert_many(
        [{"id": k, "sales_representative": v} for k, v in werte.items()]))

    probe = schleife.run_until_complete(migriere(db, probelauf=True))
    assert probe["geaendert"] == 1
    assert schleife.run_until_complete(db.customers.find_one({"id": "k1"}))["sales_representative"] \
        == " hans  MUSTER", "der Probelauf hat geschrieben"

    ergebnis = schleife.run_until_complete(migriere(db, probelauf=False))
    assert ergebnis["geaendert"] == 1
    assert set(ergebnis["offen"]) == {"Doppelt", "Weg", "Niemand"}
    nachher = {k["id"]: k.get("sales_representative") for k in
               schleife.run_until_complete(db.customers.find({}, {"_id": 0}).to_list(20))}
    assert nachher == {**werte, "k1": "p-hans"}

    assert schleife.run_until_complete(migriere(db, probelauf=False))["geaendert"] == 0, \
        "nicht idempotent"


# ---------------------------------------------------------------------------
# Gegen die laufende API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    yield s
    s.close()


@pytest.fixture(scope="module")
def db():
    from pymongo import MongoClient
    client = MongoClient(MONGO_URL, serverSelectionTimeoutMS=3000)
    datenbank = client[os.environ.get("DB_NAME", "business_central")]
    yield datenbank
    datenbank.customers.delete_many({"company": {"$regex": f"^{MARKE}"}})
    datenbank.commissions.delete_many({"customer_id": MARKE})
    datenbank.commission_partners.delete_many({"name": {"$regex": f"^{MARKE}"}})
    client.close()


def _partner(session, name="Hans") -> dict:
    r = session.post(f"{BASE_URL}/api/commission-partners",
                     json={"name": f"{MARKE} {name}"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _kunde(session, vertreter):
    return session.post(f"{BASE_URL}/api/customers", json={
        "company": f"{MARKE} Kunde", "first_name": "K", "last_name": "T",
        "sales_representative": vertreter}, timeout=TIMEOUT)


@braucht_api
def test_gespeichert_wird_die_id_angezeigt_der_name(session, db):
    partner = _partner(session)
    r = _kunde(session, partner["id"])
    assert r.status_code == 200, r.text
    kunde = r.json()
    assert kunde["sales_representative"] == partner["id"]
    assert kunde["sales_representative_name"] == partner["name"]
    gespeichert = db.customers.find_one({"id": kunde["id"]})
    assert gespeichert["sales_representative"] == partner["id"]
    assert "sales_representative_name" not in gespeichert, "der Anzeigename wurde gespeichert"

    # Eine Umbenennung zieht nach - vorher stand der alte Name am Kunden.
    r = session.put(f"{BASE_URL}/api/commission-partners/{partner['id']}",
                    json={**partner, "name": f"{MARKE} Hans Neu"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    r = session.get(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT)
    assert r.json()["sales_representative_name"] == f"{MARKE} Hans Neu"
    liste = session.get(f"{BASE_URL}/api/customers", params={"q": MARKE}, timeout=TIMEOUT).json()
    assert {k["id"]: k["sales_representative_name"] for k in liste}[kunde["id"]] == f"{MARKE} Hans Neu"


@braucht_api
def test_nur_ich_leer_oder_ein_partner(session, db):
    assert _kunde(session, "ICH").status_code == 200
    assert _kunde(session, None).status_code == 200
    r = _kunde(session, "Irgendein Name")
    assert r.status_code == 422, r.text


@braucht_api
def test_ein_altname_bleibt_speicherbar(session, db):
    kunde = _kunde(session, None).json()
    db.customers.update_one({"id": kunde["id"]}, {"$set": {"sales_representative": "Herr Alt"}})
    r = session.get(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT)
    assert r.json()["sales_representative_name"] == "Herr Alt"
    daten = {k: v for k, v in r.json().items() if k not in ("id", "created_at", "updated_at")}
    r = session.put(f"{BASE_URL}/api/customers/{kunde['id']}", json=daten, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert db.customers.find_one({"id": kunde["id"]})["sales_representative"] == "Herr Alt"


@braucht_api
def test_loeschen_nimmt_den_vertreter_aus_den_kunden(session, db):
    partner = _partner(session, "Geht")
    kunde = _kunde(session, partner["id"]).json()
    r = session.delete(f"{BASE_URL}/api/commission-partners/{partner['id']}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["kunden_ohne_vertreter"] == 1
    assert db.customers.find_one({"id": kunde["id"]})["sales_representative"] is None


@braucht_api
def test_ein_gesperrter_vertreter_ist_nicht_zuordenbar(session, db):
    from datetime import datetime, timezone

    partner = _partner(session, "Gesperrt")
    jetzt = datetime.now(timezone.utc)
    db.commissions.insert_one({
        "id": str(uuid.uuid4()), "partner_id": partner["id"], "invoice_id": "rg-" + MARKE,
        "customer_id": MARKE, "commission_amount": 1.0, "commission_rate": 3.0,
        "invoice_amount": 10.0, "commission_date": jetzt, "period_start": jetzt,
        "period_end": jetzt, "status": "calculated", "created_at": jetzt})
    r = session.delete(f"{BASE_URL}/api/commission-partners/{partner['id']}", timeout=TIMEOUT)
    assert r.json()["art"] == "pseudonymisiert", r.text
    r = _kunde(session, partner["id"])
    assert r.status_code == 409, r.text


# ---------------------------------------------------------------------------
# Oberflaeche und Auskunft
# ---------------------------------------------------------------------------

def test_die_maske_speichert_die_id():
    quelle = (BACKEND.parent / "frontend" / "src" / "components" / "customer-detail"
              / "CustomerSettingsSection.js").read_text(encoding="utf-8")
    assert "value={p.id}" in quelle
    assert "value={p.name}" not in quelle, "die Auswahl speichert wieder den Namen"
    assert "sales_representative_name" in quelle


def test_die_kundenauskunft_nennt_auch_den_namen_nicht():
    from routes.helpers.auskunft import MITARBEITERANGABEN
    assert {"sales_representative", "sales_representative_name"} <= set(MITARBEITERANGABEN)
