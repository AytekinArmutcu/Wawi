"""
Kundendateien speichern nur noch die Nutzer-ID, nicht den Klarnamen.

Bis 2026-09-25 schrieb `helpers/attachments.store_customer_file` neben
`uploaded_by` (ID) auch `uploaded_by_name` (Vor- und Nachname) - als einzige
Stelle entgegen CLAUDE.md 5.11. Das Loeschen eines Mitarbeiters raeumt den
Namen zwar ab (AUDIT.md #90), bis dahin lag er aber in jeder Datei, jeder
Sicherung und jeder Kundenauskunft-Rohkopie.

Jetzt legt `mit_namen` den Namen beim Lesen daneben; die Anzeige im
Drucksachen-Tab bleibt gleich. `scripts/migrate_kundendatei_namen.py` raeumt
den Altbestand.
"""
import asyncio
import base64
import os
import re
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
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 60
MARKE = f"TESTKD{uuid.uuid4().hex[:8].upper()}"
PDF = base64.b64encode(b"%PDF-1.4\n" + MARKE.encode() + b"\n%%EOF\n").decode()


def test_kein_aufrufer_uebergibt_den_klarnamen_mehr():
    treffer = []
    for datei in list((BACKEND / "routes").rglob("*.py")) + list((BACKEND / "services").rglob("*.py")):
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"uploaded_by_name\s*=|'uploaded_by_name'\s*:|\"uploaded_by_name\"\s*:", zeile) \
                    and not zeile.lstrip().startswith("#"):
                treffer.append(f"{datei.name}:{nr}: {zeile.strip()}")
    assert not treffer, "\n".join(treffer)


@pytest.fixture
def wegwerf():
    from motor.motor_asyncio import AsyncIOMotorClient
    from pymongo import MongoClient
    from pymongo.errors import PyMongoError

    try:
        MongoClient(MONGO_URL, serverSelectionTimeoutMS=3000).admin.command("ping")
    except PyMongoError as exc:
        pytest.skip(f"Keine MongoDB erreichbar: {exc}")
    name = "wawi_kundendatei_test_" + uuid.uuid4().hex[:8]
    schleife = asyncio.new_event_loop()
    client = AsyncIOMotorClient(MONGO_URL, io_loop=schleife)
    try:
        yield schleife, client[name]
    finally:
        schleife.run_until_complete(client.drop_database(name))
        client.close()
        schleife.close()


def test_die_ablage_speichert_nur_die_id(wegwerf):
    from routes.helpers.attachments import store_customer_file

    schleife, db = wegwerf
    doc, neu = schleife.run_until_complete(
        store_customer_file(db, "k1", "druck.pdf", PDF, uploaded_by="u-1"))
    assert neu
    gespeichert = schleife.run_until_complete(db.customer_files.find_one({"id": doc["id"]}))
    assert gespeichert["uploaded_by"] == "u-1"
    assert "uploaded_by_name" not in gespeichert


def test_die_migration_raeumt_den_altbestand(wegwerf):
    from scripts.migrate_kundendatei_namen import migriere

    schleife, db = wegwerf
    schleife.run_until_complete(db.users.insert_many([
        {"id": "u-anna", "first_name": "Anna", "last_name": "Muster", "email": "a@x.example"},
        {"id": "u-b1", "first_name": "Bo", "last_name": "Doppelt", "email": "b1@x.example"},
        {"id": "u-b2", "first_name": "Bo", "last_name": "Doppelt", "email": "b2@x.example"},
    ]))
    schleife.run_until_complete(db.customer_files.insert_many([
        {"id": "f1", "uploaded_by": "u-anna", "uploaded_by_name": "Anna Muster"},
        {"id": "f2", "uploaded_by_name": "Anna Muster"},
        {"id": "f3", "uploaded_by_name": "Bo Doppelt"},
        {"id": "f4", "uploaded_by_name": "Niemand"},
        {"id": "f5", "uploaded_by": "u-anna"},
    ]))

    probe = schleife.run_until_complete(migriere(db, probelauf=True))
    assert (probe["entfernt"], probe["zugeordnet"]) == (1, 1)
    assert schleife.run_until_complete(db.customer_files.count_documents(
        {"uploaded_by_name": {"$exists": True}})) == 4, "der Probelauf hat geschrieben"

    ergebnis = schleife.run_until_complete(migriere(db, probelauf=False))
    assert set(ergebnis["offen"]) == {"Bo Doppelt", "Niemand"}
    dateien = {d["id"]: d for d in schleife.run_until_complete(
        db.customer_files.find({}, {"_id": 0}).to_list(10))}
    assert dateien["f1"] == {"id": "f1", "uploaded_by": "u-anna"}
    assert dateien["f2"] == {"id": "f2", "uploaded_by": "u-anna"}
    assert dateien["f3"]["uploaded_by_name"] == "Bo Doppelt"
    again = schleife.run_until_complete(migriere(db, probelauf=False))
    assert (again["entfernt"], again["zugeordnet"]) == (0, 0), "nicht idempotent"


# ---------------------------------------------------------------------------
# Gegen die laufende API
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
def test_hochladen_zeigt_den_namen_speichert_ihn_aber_nicht():
    from pymongo import MongoClient

    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    db = MongoClient(MONGO_URL)[os.environ.get("DB_NAME", "business_central")]
    kunde = s.post(f"{BASE_URL}/api/customers", json={
        "company": f"{MARKE} Kunde", "first_name": "K", "last_name": "D"}, timeout=TIMEOUT).json()
    try:
        r = s.post(f"{BASE_URL}/api/customer-files", json={
            "customer_id": kunde["id"], "filename": "druck.pdf", "file_data": PDF}, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        meta = r.json()
        assert meta["uploaded_by"] and meta["uploaded_by_name"]
        assert meta["uploaded_by_name"] != meta["uploaded_by"], "die ID wurde nicht aufgeloest"

        gespeichert = db.customer_files.find_one({"id": meta["id"]})
        assert "uploaded_by_name" not in gespeichert, "der Klarname wurde gespeichert"

        einzeln = s.get(f"{BASE_URL}/api/customer-files/{meta['id']}", timeout=TIMEOUT).json()
        liste = s.get(f"{BASE_URL}/api/customers/{kunde['id']}/files", timeout=TIMEOUT).json()
        assert einzeln["uploaded_by_name"] == meta["uploaded_by_name"]
        assert liste["files"][0]["uploaded_by_name"] == meta["uploaded_by_name"]
    finally:
        db.customer_files.delete_many({"customer_id": kunde["id"]})
        db.customers.delete_one({"id": kunde["id"]})
