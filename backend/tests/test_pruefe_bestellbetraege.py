"""
Pruefskript `scripts/pruefe_bestellbetraege.py` (2026-11-25): Bestellpositionen,
deren Betrag nicht Menge × EK ist - vor allem der Kundenbetrag ohne EK, den
`convert-to-purchase-order` bis `34ba4d94` mitgab. Liest nur. Gegen eine
eigene Wegwerf-Datenbank, nie gegen `DB_NAME`.
"""
import asyncio
import copy
import os
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from scripts.pruefe_bestellbetraege import pruefen  # noqa: E402


def _mit_db(ablauf):
    from motor.motor_asyncio import AsyncIOMotorClient

    name = "wawi_bestellbetraege_" + uuid.uuid4().hex[:8]

    async def rahmen():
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

    return asyncio.run(rahmen())


def _pos(nr, menge, ek, betrag, **felder):
    p = {"position_number": nr, "quantity": menge, "purchase_price_per_1000": ek,
         "price_per_1000": 987.65, "total_price": betrag, "supplier_name": "Folien AG",
         "cliche_costs": 50, "color_count": "2"}
    p.update(felder)
    return p


SAUBER = [
    # Richtiger EK-Betrag, Klischee daneben zaehlt nicht.
    {"id": "o1", "order_number": "BEST-1", "status": "ordered", "sales_quote_id": "q1",
     "items": [_pos(1, 5000, 123.45, 617.25)]},
    # Ohne EK, Betrag 0 - so legt der Server sie heute an.
    {"id": "o2", "order_number": "BEST-2", "status": "draft", "items": [_pos(1, 5000, None, 0)]},
    # Nachproduktion mit richtigem Betrag.
    {"id": "o3", "order_number": "BEST-1-1", "parent_order_number": "BEST-1",
     "source": "reorder_from_incoming", "status": "draft",
     "items": [_pos(1, 1000, 123.45, 123.45, cliche_costs=None)]},
    # Sammelbestellung mit richtigen Betraegen; ihre Quelle steht daneben.
    {"id": "o4", "order_number": "BEST-4", "status": "pending", "merged_from": ["BEST-5"],
     "items": [_pos(1, 2000, 100.0, 200.0, source_order_number="BEST-5")]},
    {"id": "o5", "order_number": "BEST-5", "status": "merged", "merged_into": "o4",
     "items": [_pos(1, 2000, 100.0, 200.0)]},
    # Teillieferung: der Betrag bleibt die bestellte Menge.
    {"id": "o6", "order_number": "BEST-6", "status": "delivered",
     "items": [_pos(1, 10000, 50.0, 500.0, delivered_quantity=4000,
                    deliveries=[{"quantity": 4000}])]},
]

ANGEBOT = {"id": "q9", "quote_number": "ANG-9", "items": [
    {"position_number": 1, "quantity": 5000, "price_per_1000": 987.65, "total_price": 4938.25}]}

FUNDE = [
    # Kundenbetrag ohne EK, bestellt: der Verdachtsfall.
    {"id": "f1", "order_number": "BEST-9", "status": "ordered", "sales_quote_id": "q9",
     "items": [_pos(1, 5000, None, 4938.25, quote_position_number=1)]},
    # Kundenbetrag ohne EK, Entwurf, aber per Mail verschickt.
    {"id": "f2", "order_number": "BEST-10", "status": "draft", "sales_quote_id": "q9",
     "items": [_pos(1, 5000, 0, 4938.25)]},
    # EK da, Betrag weicht ab (nicht der Angebotsbetrag), nie beim Lieferanten.
    {"id": "f3", "order_number": "BEST-11", "status": "draft",
     "items": [_pos(1, 5000, 100.0, 777.0)]},
]


async def _alle(db):
    return [d async for d in db.purchase_orders.find({}, {"_id": 0}).sort("id", 1)]


def test_sauberer_bestand_meldet_nichts():
    async def ablauf(db):
        await db.purchase_orders.insert_many(copy.deepcopy(SAUBER))
        vorher = await _alle(db)
        ergebnis = await pruefen(db, ausgabe=lambda _: None)
        assert ergebnis["A"] == [] and ergebnis["B"] == []
        assert ergebnis["uebersprungen"] == 1, "die Quelle der Sammelbestellung"
        assert await _alle(db) == vorher, "liest nur"

    _mit_db(ablauf)


def test_kundenbetrag_ohne_ek_mit_angebotshinweis():
    async def ablauf(db):
        await db.purchase_orders.insert_many(copy.deepcopy(SAUBER + FUNDE))
        await db.sales_quotes.insert_one(copy.deepcopy(ANGEBOT))
        await db.sent_emails.insert_one({"document_type": "purchase_order", "document_id": "f2"})
        vorher = await _alle(db)
        zeilen = []
        ergebnis = await pruefen(db, ausgabe=zeilen.append)

        a = {z["bestellung"]: z for z in ergebnis["A"]}
        assert set(a) == {"BEST-9", "BEST-10"}
        assert "=Angebot" in a["BEST-9"]["hinweise"] and "BEIM LIEFERANTEN" in a["BEST-9"]["hinweise"]
        assert "=Angebot" in a["BEST-10"]["hinweise"]
        assert a["BEST-10"]["beim_lieferanten"], "Versandprotokoll zaehlt"
        assert a["BEST-9"]["gespeichert"] == 4938.25 and a["BEST-9"]["erwartet"] == 0

        b = {z["bestellung"]: z for z in ergebnis["B"]}
        assert set(b) == {"BEST-11"}
        assert b["BEST-11"]["erwartet"] == 500.0 and b["BEST-11"]["hinweise"] == []
        assert ergebnis["beim_lieferanten"] == 2
        assert any("BEST-9" in z and "4938.25 statt 0.00" in z for z in zeilen)
        assert await _alle(db) == vorher, "liest nur"

    _mit_db(ablauf)


def test_nachproduktion_altbestand_wird_gekennzeichnet():
    """Vor 2026-10-21 rechnete die Nachproduktion aus dem VK je Stueck."""
    async def ablauf(db):
        await db.purchase_orders.insert_many([
            {"id": "e", "order_number": "BEST-20", "status": "ordered", "items": []},
            {"id": "n", "order_number": "BEST-20-1", "parent_order_number": "BEST-20",
             "status": "draft", "items": [_pos(1, 1000, 100.0, 987.65)]},
        ])
        ergebnis = await pruefen(db, ausgabe=lambda _: None)
        assert [z["bestellung"] for z in ergebnis["B"]] == ["BEST-20-1"]
        assert "Nachproduktion" in ergebnis["B"][0]["hinweise"]

    _mit_db(ablauf)


def test_preis_je_kombination_kein_falscher_fund():
    """Bestellung aus einer Freigabe Material x Druck x Menge (Schritt D):
    EK der gewaehlten Zeile, kein `offered_spec`; das Angebot traegt Zeilen
    voller Identitaet, eine ohne Menge, eine nicht angebotene."""
    angebot = {"id": "qk", "quote_number": "ANG-K", "items": [{
        "position_number": 1, "quantity": 10000, "selected_quantity": 20000, "total_price": 1000.0,
        "price_per_1000": 100.0, "offered_spec": {"material": "ldpe", "color_count": "1"},
        "variants": [{"material": "hdpe", "quantity": 20000, "selected_vk_per_1000": 85.0,
                      "purchase_price_per_1000": 55.0, "key_version": 2, "color_count": "2"},
                     {"material": "ldpe", "quantity": None, "key_version": 2, "is_offered": False}]}]}
    bestellung = {"id": "ok", "order_number": "BEST-K", "status": "ordered", "sales_quote_id": "qk",
                  "items": [_pos(1, 20000, 55.0, 1100.0, quote_position_number=1, color_count="2")]}

    async def ablauf(db):
        await db.purchase_orders.insert_one(copy.deepcopy(bestellung))
        await db.sales_quotes.insert_one(copy.deepcopy(angebot))
        ergebnis = await pruefen(db, ausgabe=lambda _: None)
        assert ergebnis["A"] == [] and ergebnis["B"] == []

    _mit_db(ablauf)
