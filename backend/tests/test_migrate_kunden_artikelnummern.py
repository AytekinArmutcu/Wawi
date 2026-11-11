"""Migration: gemerkte Kunden-Artikelnummern aus dem Bestand (2026-11-11).

`scripts/migrate_kunden_artikelnummern.py` fuellt `customer_article_numbers`
aus Angeboten und ABs vor - je Kunde und Artikel die Nummer des juengsten
Belegs, ein bestehender Eintrag bleibt. Geprueft gegen eine eigene
Wegwerf-Datenbank, nie gegen `DB_NAME`.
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

from scripts.migrate_kunden_artikelnummern import vorbefuellen  # noqa: E402

MONGO_URL = os.environ.get("MONGO_URL")
pytestmark = pytest.mark.skipif(not MONGO_URL, reason="MONGO_URL fehlt")


def _t(tag: int) -> datetime:
    return datetime(2026, 10, tag, tzinfo=timezone.utc)


def _mit_db(ablauf):
    from motor.motor_asyncio import AsyncIOMotorClient

    async def rahmen():
        client = AsyncIOMotorClient(MONGO_URL)
        db = client["wawi_kdartnr_" + uuid.uuid4().hex[:8]]
        try:
            await db.customer_article_numbers.create_index(
                [("customer_id", 1), ("article_id", 1), ("variant_id", 1)],
                unique=True, name="customer_article_number_key")
            return await ablauf(db)
        finally:
            await client.drop_database(db.name)
            client.close()

    return asyncio.run(rahmen())


def _pos(article_id, nummer, variant_id=None):
    return {"article_id": article_id, "variant_id": variant_id, "customer_article_number": nummer}


async def _bestand(db):
    await db.sales_quotes.insert_many([
        {"id": "q1", "quote_number": "ANG-1", "customer_id": "k1", "created_at": _t(1),
         "created_by": "u1", "items": [_pos("a1", "ALT", "v1"), _pos("a2", "ZWEI", "v2"),
                                       _pos("unknown", "NIE", "v9"), _pos("a3", "", "v3"),
                                       # ohne Variante: nicht uebernommen, gezaehlt
                                       _pos("a5", "OHNE-1", ""), _pos("a5", "OHNE-2")]},
        # juenger, andere Nummer fuer a1 -> gewinnt, Widerspruch gemeldet
        {"id": "q2", "quote_number": "ANG-2", "customer_id": "k1", "created_at": _t(2),
         "updated_at": _t(5).isoformat(), "updated_by": "chef@firma.de",
         "items": [_pos("a1", "NEU", "v1")]},
        # ohne Kunden: nie
        {"id": "q3", "quote_number": "ANG-3", "customer_id": None, "items": [_pos("a9", "X", "v9")]},
    ])
    # AB ohne customer_id -> Kunde des Angebots
    await db.order_confirmations.insert_one(
        {"id": "ab1", "confirmation_number": "AB-1", "sales_quote_id": "q1",
         "created_at": _t(3), "items": [_pos("a4", "AB-NR", "v4")]})
    # Im Betrieb schon gemerkt: bleibt
    await db.customer_article_numbers.insert_one(
        {"id": "x", "customer_id": "k1", "article_id": "a2", "variant_id": "v2",
         "number": "LIVE", "updated_at": _t(9), "updated_by": "u2"})


def test_probelauf_schreibt_nichts_und_meldet():
    async def ablauf(db):
        await _bestand(db)
        zeilen = []
        ergebnis = await vorbefuellen(db, anwenden=False, ausgabe=zeilen.append)
        assert await db.customer_article_numbers.count_documents({}) == 1
        return ergebnis, zeilen

    ergebnis, zeilen = _mit_db(ablauf)
    assert sorted(ergebnis["neu"]) == [("k1", "a1", "v1", "NEU"), ("k1", "a4", "v4", "AB-NR")]
    assert ergebnis["vorhanden"] == [("k1", "a2", "v2", "LIVE")]
    assert ergebnis["widerspruch"] == [("k1", "a1", "v1", ("NEU", ["ALT", "NEU"]))]
    # "unknown" (kein Produkt) und die zwei Positionen ohne Variante
    assert ergebnis["ohne_variante"] == 3
    assert any("bleibt" in z for z in zeilen)
    assert any("3 Position(en) mit Nummer, aber ohne Artikel/Variante" in z for z in zeilen)


def test_anwenden_legt_an_und_ist_idempotent():
    async def ablauf(db):
        await _bestand(db)
        await vorbefuellen(db, anwenden=True, ausgabe=lambda _z: None)
        docs = await db.customer_article_numbers.find({}, {"_id": 0}).to_list(None)
        zweiter = await vorbefuellen(db, anwenden=True, ausgabe=lambda _z: None)
        return docs, zweiter

    docs, zweiter = _mit_db(ablauf)
    nach = {(d["article_id"], d["variant_id"]): d for d in docs}
    assert set(nach) == {("a1", "v1"), ("a2", "v2"), ("a4", "v4")}, "nichts ohne Variante"
    assert nach[("a1", "v1")]["number"] == "NEU"
    assert nach[("a1", "v1")]["updated_by"] is None, "eine Adresse wird keine Kennung"
    assert nach[("a2", "v2")]["number"] == "LIVE"
    assert nach[("a4", "v4")]["customer_id"] == "k1"
    assert all(d["id"] for d in docs)
    assert zweiter["neu"] == []
