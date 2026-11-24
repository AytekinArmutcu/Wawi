"""
`created_at`/`updated_at` der Kunden und Lieferanten sind ein echtes Datum
(seit 2026-11-24, CLAUDE.md 5.10).

`POST /customers/quick-create` ("Als Interessent anlegen") schrieb beide als
ISO-Text, alle anderen Wege ein datetime. Die Kundenliste sortiert in MongoDB
absteigend nach `created_at`, und MongoDB sortiert erst nach BSON-Typ: jedes
Datum steht vor jedem Text. Der eben angelegte Interessent stand damit hinter
allen anderen Kunden und fiel ab 2.000 Kunden ganz aus der Liste
(`STANDARD_LISTE`).

Der Sucher ueber die Schreibstellen steht in `test_beleg_datum.py`
(`test_stammdaten_entstehen_ohne_text_datum`); hier die Migration und der
Ablauf gegen die laufende API.
"""
import asyncio
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung  # noqa: E402

braucht_mongo = pytest.mark.skipif(not os.environ.get("MONGO_URL"),
                                   reason="MONGO_URL fehlt")
braucht_api = pytest.mark.skipif(not BASE_URL or not os.environ.get("MONGO_URL"),
                                 reason="REACT_APP_BACKEND_URL oder MONGO_URL fehlt")


# ---------------------------------------------------------------------------
# Migration
# ---------------------------------------------------------------------------

def _wegwerf(ablauf):
    """``ablauf(db)`` gegen eine eigene, danach geloeschte Datenbank."""
    from motor.motor_asyncio import AsyncIOMotorClient

    name = "wawi_stammdatum_" + uuid.uuid4().hex[:8]

    async def lauf():
        client = AsyncIOMotorClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=4000)
        try:
            try:
                await client.admin.command("ping")
            except Exception as exc:  # pragma: no cover
                pytest.skip(f"Keine MongoDB erreichbar: {exc}")
            try:
                return await ablauf(client[name])
            finally:
                await client.drop_database(name)
        finally:
            client.close()

    return asyncio.run(lauf())


@braucht_mongo
def test_migration_stellt_um_und_ist_idempotent():
    from scripts.migrate_stammdaten_dates import umstellen

    echt = datetime(2026, 1, 5, 8, 0)
    zeilen = []

    async def ablauf(db):
        await db.customers.insert_many([
            {"id": "k1", "customer_number": "INT-1", "created_at": "2026-11-01T10:00:00.123456+00:00",
             "updated_at": "2026-11-02T10:00:00+00:00"},
            {"id": "k2", "customer_number": "K-2", "created_at": echt, "updated_at": echt},
            {"id": "k3", "customer_number": "K-3", "created_at": "gestern",
             "updated_at": "2026-11-03T10:00:00Z"},
            {"id": "k4", "customer_number": "K-4", "created_at": datetime(2025, 12, 1),
             "updated_at": "2026-11-04T12:00:00"},
            {"id": "k5", "customer_number": "K-5", "created_at": "2026-11-05"},
        ])
        await db.suppliers.insert_many([
            {"id": "l1", "supplier_number": "L-1", "created_at": "2026-10-01T10:00:00+02:00",
             "updated_at": "2026-10-01T10:00:00+02:00"},
            {"id": "l2", "supplier_number": "L-2", "created_at": echt, "updated_at": echt},
        ])
        probe = await umstellen(db, ausgabe=zeilen.append)
        nach_probe = await db.customers.find_one({"id": "k1"})
        erster = await umstellen(db, anwenden=True, ausgabe=lambda *_: None)
        zweiter = await umstellen(db, anwenden=True, ausgabe=lambda *_: None)
        kunden = {d["id"]: d async for d in db.customers.find({}, {"_id": 0})}
        lieferanten = {d["id"]: d async for d in db.suppliers.find({}, {"_id": 0})}
        reihe = [d["id"] async for d in db.customers.find(
            {"created_at": {"$type": "date"}}).sort("created_at", -1)]
        return probe, nach_probe, erster, zweiter, kunden, lieferanten, reihe

    probe, nach_probe, erster, zweiter, kunden, lieferanten, reihe = _wegwerf(ablauf)

    # Probelauf: meldet, schreibt nichts.
    assert nach_probe["created_at"] == "2026-11-01T10:00:00.123456+00:00"
    assert probe["felder"] == erster["felder"]
    assert any("INT-1" in z and "created_at" in z for z in zeilen), zeilen
    assert all(z.isascii() for z in zeilen), zeilen

    # Je Feld umgestellt, UTC; ein reines Datum ist 00:00 UTC.
    assert erster["felder"] == 7, erster  # k1: 2, k3: 1, k4: 1, k5: 1, l1: 2
    assert kunden["k1"]["created_at"] == datetime(2026, 11, 1, 10, 0, 0, 123000)
    assert kunden["k3"]["updated_at"] == datetime(2026, 11, 3, 10, 0)
    assert kunden["k4"]["updated_at"] == datetime(2026, 11, 4, 12, 0)
    assert kunden["k5"]["created_at"] == datetime(2026, 11, 5)
    assert kunden["k2"]["created_at"] == echt
    assert lieferanten["l1"]["created_at"] == datetime(2026, 10, 1, 8, 0)

    # Unlesbar bleibt stehen und wird gemeldet.
    assert kunden["k3"]["created_at"] == "gestern"
    assert [(u["sammlung"], u["nummer"], u["feld"]) for u in erster["unlesbar"]] == [
        ("customers", "K-3", "created_at")]

    # Danach sortiert MongoDB wieder nach dem Alter.
    assert reihe == ["k5", "k1", "k2", "k4"]
    assert zweiter["felder"] == 0


@braucht_mongo
def test_migration_schreibt_nur_auf_den_gelesenen_text():
    """Hat sich das Feld zwischen Lesen und Schreiben geaendert, bleibt es."""
    import scripts.migrate_stammdaten_dates as modul

    async def ablauf(db):
        await db.customers.insert_one({"id": "k1", "customer_number": "K-1",
                                       "created_at": "2026-11-01T10:00:00+00:00"})
        original = modul._kandidaten

        async def dazwischen(db_, sammlung):
            docs = await original(db_, sammlung)
            if sammlung == "customers":
                await db_.customers.update_one({"id": "k1"},
                                               {"$set": {"created_at": "2026-12-24"}})
            return docs

        modul._kandidaten = dazwischen
        try:
            ergebnis = await modul.umstellen(db, anwenden=True, ausgabe=lambda *_: None)
        finally:
            modul._kandidaten = original
        return ergebnis, await db.customers.find_one({"id": "k1"})

    ergebnis, doc = _wegwerf(ablauf)
    assert doc["created_at"] == "2026-12-24"
    assert ergebnis["felder"] == 0
    assert ergebnis["uebersprungen"] == 1


# ---------------------------------------------------------------------------
# Gegen die laufende API
# ---------------------------------------------------------------------------

MARKE = f"TEST_STAMMDATUM_{uuid.uuid4().hex[:8]}"


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), MARKE)
    yield d
    d.aufraeumen()


def _gespeichert(sammlung: str, dok_id: str) -> dict:
    from pymongo import MongoClient
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    try:
        return client[os.environ.get("DB_NAME", "business_central")][sammlung].find_one(
            {"id": dok_id}, {"created_at": 1, "updated_at": 1})
    finally:
        client.close()


@braucht_api
def test_interessent_steht_vor_aelterem_kunden(daten):
    kunde = daten.kunde()
    interessent = daten.interessent()

    # Die Antwort traegt das Datum weiter als ISO-Text - das Frontend legt
    # den neuen Interessenten damit vorn in seine Liste.
    assert isinstance(interessent["created_at"], str)
    assert datetime.fromisoformat(interessent["created_at"]).tzinfo is not None

    gespeichert = _gespeichert("customers", interessent["id"])
    assert isinstance(gespeichert["created_at"], datetime), type(gespeichert["created_at"])
    assert isinstance(gespeichert["updated_at"], datetime), type(gespeichert["updated_at"])

    liste = daten.s.get(f"{BASE_URL}/api/customers", params={"q": MARKE},
                        timeout=TIMEOUT).json()
    assert [k["id"] for k in liste] == [interessent["id"], kunde["id"]]


@braucht_api
def test_lieferant_mit_datum(daten):
    lieferant = daten.lieferant()
    gespeichert = _gespeichert("suppliers", lieferant["id"])
    assert isinstance(gespeichert["created_at"], datetime)
    assert isinstance(gespeichert["updated_at"], datetime)
