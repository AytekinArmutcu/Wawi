"""
Die Uebergabe geplanter Auslagerungen respektiert eine aufgehobene Planung
(AUDIT.md #129).

`handover_planned_lager_picks` las die faelligen Positionen und schrieb danach
je Position allein ueber die ID. Wurde die Planung dazwischen aufgehoben,
schrieb die Uebergabe den alten Zielkunden trotzdem - die Ware ging an den
Kunden statt zurueck in den Bestand. Und ein Fehler an einer Position brach
den ganzen Durchlauf ab.

Direkt gegen den Dienst auf einer Wegwerf-Datenbank, wie `test_stock_race.py`.
"""
import asyncio
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

from services.logistics_service import (  # noqa: E402
    ensure_warehouse_customer, handover_planned_lager_picks,
)

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = "wawi_uebergabe_test_" + uuid.uuid4().hex[:8]


def lauf(ablauf):
    async def _mit_db():
        client = AsyncIOMotorClient(MONGO_URL, serverSelectionTimeoutMS=4000)
        try:
            try:
                await client.admin.command("ping")
            except Exception as exc:  # pragma: no cover
                pytest.skip(f"Keine MongoDB erreichbar: {exc}")
            return await ablauf(client[DB_NAME])
        finally:
            client.close()
    return asyncio.run(_mit_db())


@pytest.fixture(scope="module", autouse=True)
def aufraeumen():
    yield

    async def _weg():
        client = AsyncIOMotorClient(MONGO_URL, serverSelectionTimeoutMS=4000)
        try:
            await client.drop_database(DB_NAME)
        finally:
            client.close()
    try:
        asyncio.run(_weg())
    except Exception:
        pass


async def _geplant(db, lager_id, name="Kunde A"):
    pos = {
        "id": str(uuid.uuid4()), "customer_id": lager_id, "customer_name": "Eigenes Lager",
        "article_id": "art-" + uuid.uuid4().hex[:6], "status": "offen",
        "quantity_production": 500, "quantity_packed": 0,
        "planned_customer_id": "kunde-" + name, "planned_customer_name": name,
        "scheduled_send_at": datetime.now(timezone.utc) + timedelta(days=2),
        "created_at": datetime.now(timezone.utc),
    }
    await db.packing_items.insert_one(pos)
    return pos["id"]


class _Sammlung:
    def __init__(self, echt, nach_dem_lesen=None, scheitert_bei=None):
        self._echt, self._nach, self._scheitert = echt, nach_dem_lesen, scheitert_bei

    def __getattr__(self, name):
        return getattr(self._echt, name)

    def find(self, *args, **kw):
        cursor = self._echt.find(*args, **kw)
        nach = self._nach

        class _Cursor:
            async def to_list(self_inner, n=None):
                dokumente = await cursor.to_list(n)
                if nach:
                    await nach()
                return dokumente
        return _Cursor()

    async def update_one(self, filter_, *args, **kw):
        if self._scheitert and filter_.get("id") == self._scheitert:
            raise RuntimeError("Datenbank kurz weg")
        return await self._echt.update_one(filter_, *args, **kw)


class _DB:
    def __init__(self, echt, **kw):
        self._echt = echt
        self.packing_items = _Sammlung(echt.packing_items, **kw)

    def __getattr__(self, name):
        return getattr(self._echt, name)


def test_aufgehobene_planung_wird_nicht_mehr_uebergeben():
    """Der Kern des Befunds: Planung zwischen Lesen und Schreiben aufgehoben."""

    async def ablauf(db):
        lager = await ensure_warehouse_customer(db)
        pos_id = await _geplant(db, lager["id"])

        async def aufheben():  # was `cancel_lager_plan` dazwischen tut
            await db.packing_items.update_one(
                {"id": pos_id}, {"$unset": {"planned_customer_id": "", "planned_customer_name": ""}})

        ergebnis = await handover_planned_lager_picks(_DB(db, nach_dem_lesen=aufheben))
        return ergebnis, await db.packing_items.find_one({"id": pos_id}), lager

    ergebnis, pos, lager = lauf(ablauf)
    assert ergebnis["handed_over"] == 0
    assert pos["customer_id"] == lager["id"], "die Ware ist trotz aufgehobener Planung beim Kunden"


def test_ein_fehler_bricht_den_durchlauf_nicht_ab():
    async def ablauf(db):
        lager = await ensure_warehouse_customer(db)
        erste = await _geplant(db, lager["id"], "Kunde A")
        zweite = await _geplant(db, lager["id"], "Kunde B")
        ergebnis = await handover_planned_lager_picks(_DB(db, scheitert_bei=erste))
        return ergebnis, await db.packing_items.find_one({"id": erste}), \
            await db.packing_items.find_one({"id": zweite})

    ergebnis, erste, zweite = lauf(ablauf)
    assert zweite["customer_id"] == "kunde-Kunde B"
    assert erste.get("planned_customer_id") == "kunde-Kunde A"   # bleibt fuer den naechsten Lauf
    assert ergebnis["handed_over"] >= 1


def test_normale_uebergabe():
    async def ablauf(db):
        lager = await ensure_warehouse_customer(db)
        pos_id = await _geplant(db, lager["id"], "Kunde C")
        ergebnis = await handover_planned_lager_picks(db)
        return ergebnis, await db.packing_items.find_one({"id": pos_id})

    ergebnis, pos = lauf(ablauf)
    assert ergebnis["handed_over"] >= 1
    assert pos["customer_id"] == "kunde-Kunde C"
    assert "planned_customer_id" not in pos
    assert "übergeben" in pos["warehouse_notes"]
