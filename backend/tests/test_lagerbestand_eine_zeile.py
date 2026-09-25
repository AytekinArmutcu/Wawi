"""
Dieselbe Ware steht im Lagerbestand in genau einer Zeile.

`get_internal_warehouse_stock` gruppierte ueber das rohe `variant_id`. Fuer
einen `$group`-Schluessel sind fehlendes Feld, `null` und `""` drei Gruppen -
und `split_off` uebernimmt nur gesetzte Felder: die ins Lager geschickte
Position hat gar kein `variant_id`, eine ueber `POST /packing-items` angelegte
traegt `null`. Dieselbe Ware stand in zwei Zeilen, in zufaelliger Reihenfolge,
jede mit nur einem Teil des Bestands und einer falsch eindeutigen Herkunft.
Daran wackelte `test_split_off::test_los_ohne_herkunft_macht_die_zeile_uneindeutig`.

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
    ensure_warehouse_customer, get_internal_warehouse_stock, split_off_quantity,
)

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = "wawi_lagerzeile_test_" + uuid.uuid4().hex[:8]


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


def _los(article_id, customer, menge, alter_tage, **extra):
    return {
        "id": str(uuid.uuid4()), "article_id": article_id, "article_name": "Beutel 40x60",
        "customer_id": customer["id"], "customer_name": customer.get("company") or "Kunde",
        "status": "offen", "quantity_production": menge, "quantity_packed": 0,
        "created_at": datetime.now(timezone.utc) - timedelta(days=alter_tage),
        **extra,
    }


def _zeilen(bestand, article_id):
    return [z for z in bestand["items"] if z["article_id"] == article_id]


def test_split_ins_lager_landet_in_der_zeile_des_bestands():
    """Der Weg aus dem Befund: Los A direkt im Lager (`variant_id: null`),
    Los B per „Zum Lager schicken" (ohne `variant_id`)."""

    async def ablauf(db):
        lager = await ensure_warehouse_customer(db)
        art = "art-" + uuid.uuid4().hex[:6]
        kunde = {"id": "kunde-" + uuid.uuid4().hex[:6], "company": "Kunde C"}
        await db.customers.insert_one({**kunde, "customer_number": "K-C"})
        a = _los(art, lager, 10000, 3, variant_id=None, variant_number=None)
        b = _los(art, kunde, 5000, 2, variant_id=None)
        await db.packing_items.insert_many([a, b])
        await split_off_quantity(db, packing_item_id=b["id"], quantity=2000, target="lager",
                                 note=None, user_label="Test")
        abgespalten = await db.packing_items.find_one(
            {"customer_id": lager["id"], "id": {"$ne": a["id"]}})
        return await get_internal_warehouse_stock(db), art, abgespalten

    bestand, art, abgespalten = lauf(ablauf)
    # Voraussetzung des Befunds: der Split schreibt kein `variant_id`.
    assert "variant_id" not in abgespalten, "Der Split schreibt variant_id jetzt mit - Test nachziehen"
    zeilen = _zeilen(bestand, art)
    assert len(zeilen) == 1, f"dieselbe Ware in {len(zeilen)} Zeilen: {[z['offen'] for z in zeilen]}"
    zeile = zeilen[0]
    assert zeile["offen"] == 12000
    assert zeile["item_count"] == 2
    assert {o["customer_id"] for o in zeile["origin_customers"]} == {None, abgespalten["origin_customer_id"]}
    assert zeile["origin_customer"] is None, "gemischte Herkunft darf nicht eindeutig wirken"
    # Die Bewegungen haengen am selben Schluessel und stehen genau einmal da.
    zugaenge = [m for m in zeile["movements"] if m["type"] == "in"]
    assert sorted(m["quantity"] for m in zugaenge) == [2000, 10000]


def test_fehlend_null_und_leer_sind_dieselbe_ware():
    async def ablauf(db):
        lager = await ensure_warehouse_customer(db)
        art = "art-" + uuid.uuid4().hex[:6]
        await db.packing_items.insert_many([
            _los(art, lager, 100, 4),                                    # Feld fehlt
            _los(art, lager, 200, 3, variant_id=None),                   # null
            _los(art, lager, 400, 2, variant_id="", variant_number=""),  # leer
            _los(art, lager, 800, 1, variant_id="v-1", variant_number="1234567"),
        ])
        return await get_internal_warehouse_stock(db), art

    bestand, art = lauf(ablauf)
    zeilen = {z["variant_id"]: z for z in _zeilen(bestand, art)}
    assert set(zeilen) == {None, "v-1"}, "eine echte zweite Variante bleibt eine eigene Zeile"
    assert zeilen[None]["offen"] == 700
    assert zeilen["v-1"]["offen"] == 800
    assert zeilen["v-1"]["variant_number"] == "1234567"
    assert zeilen[None]["article_name"] == "Beutel 40x60"


def test_reihenfolge_ist_stabil():
    """Zwei gleichnamige Waren: bei jedem Aufruf dieselbe Reihenfolge."""

    async def ablauf(db):
        lager = await ensure_warehouse_customer(db)
        arts = sorted("art-" + uuid.uuid4().hex[:6] for _ in range(2))
        await db.packing_items.insert_many([_los(a, lager, 50, 1) for a in arts])
        laeufe = []
        for _ in range(5):
            bestand = await get_internal_warehouse_stock(db)
            laeufe.append([z["article_id"] for z in bestand["items"] if z["article_id"] in arts])
        return laeufe, arts

    laeufe, arts = lauf(ablauf)
    assert all(reihe == arts for reihe in laeufe)
