"""
Eine gescheiterte Auslagerung bucht den Bestand zurueck (AUDIT.md #128).

`perform_lager_pick` nimmt die Menge erst per FIFO aus den Losen und legt
danach die Zielposition an. Scheiterte der zweite Schritt, war die Menge aus
dem Lager heraus und nirgends angekommen - ohne Transaktion (kein
Replica-Set) blieb das so stehen.

Die Tests sprechen den Dienst direkt an, wie `test_stock_race.py`, gegen eine
eigene Wegwerf-Datenbank. Den Fehler erzeugt eine Huelle um die Datenbank,
die genau den einen Schreibvorgang scheitern laesst.
"""
import asyncio
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

from services import logistics_service  # noqa: E402
from services.logistics_service import ensure_warehouse_customer, perform_lager_pick  # noqa: E402

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = "wawi_rueckbau_test_" + uuid.uuid4().hex[:8]


def lauf(ablauf):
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


class _Stoerung(Exception):
    pass


class _Sammlung:
    """Reicht alles an die echte Sammlung durch; `scheitert` nennt die
    Methode und den wievielten Aufruf, der fehlschlagen soll."""

    def __init__(self, echt, methode, beim_aufruf):
        self._echt, self._methode, self._beim = echt, methode, beim_aufruf
        self._zaehler = 0

    def __getattr__(self, name):
        attr = getattr(self._echt, name)
        if name != self._methode:
            return attr

        async def gestoert(*args, **kwargs):
            self._zaehler += 1
            if self._zaehler == self._beim:
                raise _Stoerung(f"{name} gestoert")
            return await attr(*args, **kwargs)
        return gestoert


class _DB:
    def __init__(self, echt, methode, beim_aufruf=1):
        self._echt = echt
        self.packing_items = _Sammlung(echt.packing_items, methode, beim_aufruf)

    def __getattr__(self, name):
        return getattr(self._echt, name)


async def _kunde(db) -> str:
    kunde = {"id": str(uuid.uuid4()), "customer_number": "K-" + uuid.uuid4().hex[:6],
             "company": "Zielkunde", "is_active": True}
    await db.customers.insert_one(kunde)
    return kunde["id"]


async def _los(db, lager_id, article_id, menge, alter_tage) -> str:
    los = {
        "id": str(uuid.uuid4()), "customer_id": lager_id, "customer_name": "Eigenes Lager",
        "article_id": article_id, "variant_id": None, "article_name": "Testbeutel",
        "status": "offen", "planned_customer_id": None,
        "quantity_production": menge, "quantity_packed": menge,
        "created_at": datetime.now(timezone.utc) - timedelta(days=alter_tage),
    }
    await db.packing_items.insert_one(los)
    return los["id"]


async def _aufbau(db):
    lager = await ensure_warehouse_customer(db)
    ziel = await _kunde(db)
    article_id = "art-" + uuid.uuid4().hex[:8]
    alt = await _los(db, lager["id"], article_id, 3_000, alter_tage=10)
    neu = await _los(db, lager["id"], article_id, 2_000, alter_tage=1)
    return ziel, article_id, alt, neu


async def _stand(db, los_id):
    return await db.packing_items.find_one({"id": los_id}, {"_id": 0})


def test_scheitert_die_zielposition_ist_der_bestand_wieder_da():
    """Der Kern des Befunds: 4.000 ueber zwei Lose, dann scheitert das Anlegen."""

    async def ablauf(db):
        ziel, article_id, alt, neu = await _aufbau(db)
        with pytest.raises(HTTPException) as fehler:
            await perform_lager_pick(_DB(db, "insert_one"), article_id=article_id,
                                     variant_id=None, quantity=4_000, customer_id=ziel,
                                     transport_provider=None, user_label="Test")
        beim_kunden = await db.packing_items.count_documents({"customer_id": ziel})
        return fehler.value, await _stand(db, alt), await _stand(db, neu), beim_kunden

    fehler, alt, neu, beim_kunden = lauf(ablauf)
    assert fehler.status_code == 500
    assert "unverändert" in fehler.detail
    assert beim_kunden == 0
    # Das aeltere Los war leer und auf `versendet` gefallen - es muss zurueck.
    assert (alt["quantity_production"], alt["quantity_packed"], alt["status"]) == (3_000, 3_000, "offen")
    assert (neu["quantity_production"], neu["quantity_packed"], neu["status"]) == (2_000, 2_000, "offen")
    # Die Auslagerung hat nie stattgefunden - also auch keine Bewegung.
    assert not alt.get("stock_movements") and not neu.get("stock_movements")


def test_scheitert_das_zweite_los_kommt_das_erste_zurueck():
    """Auch ein Fehler mitten in der Entnahme hinterlaesst nichts."""

    async def ablauf(db):
        ziel, article_id, alt, neu = await _aufbau(db)
        with pytest.raises(HTTPException):
            await perform_lager_pick(_DB(db, "find_one_and_update", beim_aufruf=2),
                                     article_id=article_id, variant_id=None, quantity=4_000,
                                     customer_id=ziel, transport_provider=None, user_label="Test")
        return await _stand(db, alt), await _stand(db, neu)

    alt, neu = lauf(ablauf)
    assert (alt["quantity_production"], alt["status"]) == (3_000, "offen")
    assert neu["quantity_production"] == 2_000
    assert not alt.get("stock_movements")


def test_rueckbau_laesst_eine_fremde_entnahme_stehen():
    """Relativ zurueckbuchen: wer dazwischen aus demselben Los nahm, behaelt es."""

    async def ablauf(db):
        lager = await ensure_warehouse_customer(db)
        article_id = "art-" + uuid.uuid4().hex[:8]
        los = await _los(db, lager["id"], article_id, 10_000, alter_tage=1)
        jetzt = datetime.now(timezone.utc)
        meiner = await logistics_service._consume_from_lot(db, los, 3_000, "meiner", "A", jetzt)
        await logistics_service._consume_from_lot(db, los, 2_000, "fremder", "B", jetzt)
        await logistics_service._return_to_lot(db, meiner, jetzt)
        return await _stand(db, los)

    los = lauf(ablauf)
    assert los["quantity_production"] == 8_000
    assert los["quantity_packed"] == 8_000
    assert [b["text"] for b in los["stock_movements"]] == ["fremder"]


def test_gelungene_auslagerung_bleibt_wie_sie_war():
    async def ablauf(db):
        ziel, article_id, alt, neu = await _aufbau(db)
        ergebnis = await perform_lager_pick(db, article_id=article_id, variant_id=None,
                                            quantity=4_000, customer_id=ziel,
                                            transport_provider=None, user_label="Test")
        return ergebnis, await _stand(db, alt), await _stand(db, neu)

    ergebnis, alt, neu = lauf(ablauf)
    assert ergebnis["consumed_qty"] == 4_000
    assert (alt["quantity_production"], alt["status"]) == (0, "versendet")
    assert neu["quantity_production"] == 1_000
    assert [b["quantity"] for b in alt["stock_movements"]] == [-3_000]
