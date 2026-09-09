"""
Gleichzeitige Lagerentnahmen geben nicht mehr aus als da ist (AUDIT.md #6).

Bis 2026-09-09 wurde die Menge gelesen, in Python verrechnet und **absolut**
zurueckgeschrieben. Zwei gleichzeitige Auslagerungen lasen damit denselben
Stand und schrieben beide ihr Ergebnis: bei einem Los ueber 10.000 Stueck und
zwei Entnahmen a 8.000 gingen 16.000 raus, waehrend der Bestand 2.000 anzeigte.

Der Test spricht den Dienst **direkt** an (nicht ueber HTTP) und laesst die
Entnahmen mit ``asyncio.gather`` echt gleichzeitig laufen. Er braucht eine
erreichbare MongoDB und legt sich dafuer eine eigene Datenbank an, die er
danach wieder loescht - der vorhandene Bestand wird nicht angefasst.

Gemessen gegen den **alten** Stand (2026-09-09, dieselbe MongoDB):

    2 x 8.000 auf 10.000   entnommen 10.000, Rest     0   -> unauffaellig
    10 x 1.500 auf 10.000  entnommen 15.000, Rest 8.500   -> Summe 23.500
    5 x 3.000 auf 10.000   entnommen 15.000, Rest 1.000   -> Summe 16.000
    Split 2 x 800 auf 1.000  beide erfolgreich, 200 + 1.600 -> Summe 1.800

Nicht jede Verschraenkung trifft die Luecke: der Fall mit nur zwei Entnahmen
lief auch vorher sauber durch. Verlassen darf man sich darauf nicht - die
Faelle mit mehr Gleichzeitigkeit zeigen den Fehler zuverlaessig, und genau
deshalb stehen sie hier.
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
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

from services.logistics_service import (  # noqa: E402
    ensure_warehouse_customer,
    perform_lager_pick,
    split_off_quantity,
)

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = "wawi_race_test_" + uuid.uuid4().hex[:8]


def lauf(ablauf):
    """`ablauf(db)` in einer frischen Ereignisschleife ausfuehren.

    Motor bindet seinen Client an die Schleife, in der er entsteht - Client und
    Aufruf muessen deshalb in **derselben** Schleife liegen. Darum je Test eine
    eigene Schleife samt eigenem Client statt einer Modul-Fixture.
    """
    async def _mit_db():
        client = AsyncIOMotorClient(MONGO_URL, serverSelectionTimeoutMS=4000)
        try:
            try:
                await client.admin.command("ping")
            except Exception as exc:  # pragma: no cover - abhaengig von der Umgebung
                pytest.skip(f"Keine MongoDB erreichbar: {type(exc).__name__}: {exc}")
            return await ablauf(client[DB_NAME])
        finally:
            client.close()

    return asyncio.run(_mit_db())


@pytest.fixture(scope="module", autouse=True)
def testdatenbank_aufraeumen():
    """Die Wegwerf-Datenbank am Ende entfernen - der echte Bestand bleibt unberuehrt."""
    yield

    async def _weg():
        client = AsyncIOMotorClient(MONGO_URL, serverSelectionTimeoutMS=4000)
        try:
            await client.drop_database(DB_NAME)
        except Exception:
            pass
        finally:
            client.close()

    try:
        asyncio.run(_weg())
    except Exception:
        pass


async def _kunde_anlegen(db, name: str) -> str:
    kunde = {
        "id": str(uuid.uuid4()), "customer_number": "K-" + uuid.uuid4().hex[:6],
        "company": name, "first_name": "T", "last_name": "K", "is_active": True,
    }
    await db.customers.insert_one(kunde)
    return kunde["id"]


async def _los_anlegen(db, lager_id: str, article_id: str, menge: int) -> str:
    los = {
        "id": str(uuid.uuid4()),
        "customer_id": lager_id,
        "customer_name": "Eigenes Lager",
        "article_id": article_id,
        "variant_id": None,
        "article_name": "Testbeutel",
        "status": "offen",
        "planned_customer_id": None,
        "quantity_production": menge,
        "quantity_packed": menge,
        "created_at": datetime.now(timezone.utc),
    }
    await db.packing_items.insert_one(los)
    return los["id"]


async def _bestand(db, lager_id: str, article_id: str) -> int:
    summe = 0
    async for p in db.packing_items.find(
        {"customer_id": lager_id, "article_id": article_id, "status": "offen"}
    ):
        summe += int(p.get("quantity_production") or 0)
    return summe


def test_gleichzeitige_entnahmen_geben_nicht_mehr_aus_als_da_ist():
    """Der Kern des Befunds."""

    async def ablauf(db):
        lager = await ensure_warehouse_customer(db)
        ziel = await _kunde_anlegen(db, "Zielkunde")
        article_id = "art-" + uuid.uuid4().hex[:8]
        await _los_anlegen(db, lager["id"], article_id, 10_000)

        # Zwei Entnahmen a 8.000 gleichzeitig auf ein Los von 10.000.
        ergebnisse = await asyncio.gather(*[
            perform_lager_pick(db, article_id=article_id, variant_id=None,
                               quantity=8_000, customer_id=ziel,
                               transport_provider=None, user_label="Test")
            for _ in range(2)
        ], return_exceptions=True)

        entnommen = sum(
            int(r.get("consumed_qty") or 0)
            for r in ergebnisse if isinstance(r, dict)
        )
        rest = await _bestand(db, lager["id"], article_id)
        return entnommen, rest

    entnommen, rest = lauf(ablauf)

    assert entnommen <= 10_000, f"mehr ausgegeben als vorhanden: {entnommen}"
    assert entnommen + rest == 10_000, (
        f"Bestand stimmt nicht: {entnommen} entnommen + {rest} Rest != 10.000")


def test_viele_gleichzeitige_entnahmen():
    """Zehn Entnahmen a 1.500 auf 10.000 - hoechstens sechs koennen klappen."""

    async def ablauf(db):
        lager = await ensure_warehouse_customer(db)
        ziel = await _kunde_anlegen(db, "Zielkunde2")
        article_id = "art-" + uuid.uuid4().hex[:8]
        await _los_anlegen(db, lager["id"], article_id, 10_000)

        ergebnisse = await asyncio.gather(*[
            perform_lager_pick(db, article_id=article_id, variant_id=None,
                               quantity=1_500, customer_id=ziel,
                               transport_provider=None, user_label="Test")
            for _ in range(10)
        ], return_exceptions=True)
        entnommen = sum(int(r.get("consumed_qty") or 0)
                        for r in ergebnisse if isinstance(r, dict))
        rest = await _bestand(db, lager["id"], article_id)
        return entnommen, rest

    entnommen, rest = lauf(ablauf)
    assert entnommen <= 10_000, f"ueberzogen: {entnommen}"
    assert entnommen + rest == 10_000


def test_gleichzeitige_splits_verdoppeln_die_menge_nicht():
    """Der Restposten-Split legte erst an und reduzierte dann - zwei
    gleichzeitige Aufrufe brachten die Menge damit doppelt in Umlauf."""

    async def ablauf(db):
        lager = await ensure_warehouse_customer(db)
        kunde = await _kunde_anlegen(db, "Splitkunde")
        article_id = "art-" + uuid.uuid4().hex[:8]
        los_id = await _los_anlegen(db, kunde, article_id, 1_000)

        ergebnisse = await asyncio.gather(*[
            split_off_quantity(db, packing_item_id=los_id, quantity=800,
                               target="lager", note=None, user_label="Test")
            for _ in range(2)
        ], return_exceptions=True)
        erfolge = [r for r in ergebnisse if not isinstance(r, Exception)]

        rest = int((await db.packing_items.find_one({"id": los_id}))["quantity_production"])
        im_lager = await _bestand(db, lager["id"], article_id)
        return len(erfolge), rest, im_lager

    erfolge, rest, im_lager = lauf(ablauf)

    assert erfolge == 1, f"nur ein Split darf durchgehen, es waren {erfolge}"
    assert rest == 200, f"Original muss 200 behalten, hat {rest}"
    assert rest + im_lager == 1_000, (
        f"Gesamtmenge veraendert: {rest} + {im_lager} != 1.000")


def test_entnahme_ueber_mehrere_lose_bleibt_korrekt():
    """Reicht ein Los nicht, greift der FIFO weiter - auch unter Last."""

    async def ablauf(db):
        lager = await ensure_warehouse_customer(db)
        ziel = await _kunde_anlegen(db, "Zielkunde3")
        article_id = "art-" + uuid.uuid4().hex[:8]
        for _ in range(3):
            await _los_anlegen(db, lager["id"], article_id, 1_000)

        ergebnisse = await asyncio.gather(*[
            perform_lager_pick(db, article_id=article_id, variant_id=None,
                               quantity=1_200, customer_id=ziel,
                               transport_provider=None, user_label="Test")
            for _ in range(3)
        ], return_exceptions=True)
        entnommen = sum(int(r.get("consumed_qty") or 0)
                        for r in ergebnisse if isinstance(r, dict))
        rest = await _bestand(db, lager["id"], article_id)
        return entnommen, rest

    entnommen, rest = lauf(ablauf)
    assert entnommen <= 3_000
    assert entnommen + rest == 3_000
