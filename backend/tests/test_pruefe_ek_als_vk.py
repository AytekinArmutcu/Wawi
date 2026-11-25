"""
Pruefskript `scripts/pruefe_ek_als_vk.py` (2026-11-25): Angebote, deren VK dem
Preis der letzten Bestellung (RPT-Angabe, ein Einkaufspreis) gleicht. Liest
nur. Gegen eine eigene Wegwerf-Datenbank, nie gegen `DB_NAME`.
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

from scripts.pruefe_ek_als_vk import pruefen  # noqa: E402

EK = 123.45


def _mit_db(ablauf):
    from motor.motor_asyncio import AsyncIOMotorClient

    name = "wawi_ek_als_vk_" + uuid.uuid4().hex[:8]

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


def _rpt(preis=EK, nummer="BEST-2025-00042"):
    return {"order_number": nummer, "date": "2025-03-04", "quantity": 20000, "price_per_1000": preis}


ANFRAGEN = [
    {"id": "va1", "inquiry_number": "VA-1", "items": [
        {"position_number": 1, "article_id": "a", "price_per_1000": EK, "rpt_infos": [_rpt()]},
        {"position_number": 2, "article_id": "b", "price_per_1000": 0, "rpt_infos": [_rpt(99.0, "BEST-7")]}]},
    # Altformat: RPT direkt an der Position.
    {"id": "va2", "inquiry_number": "VA-2", "items": [
        {"position_number": 1, "article_id": "a", "order_number": "BEST-3", "date": "2024-01-02",
         "price_per_1000": 77.7}]},
]
KUNDEN = [{"id": "k1", "customer_number": "K-2026-00001", "company": "Alpha GmbH",
           "email": "geheim@alpha.example.com", "first_name": "Maria"}]

SAUBER = [
    # VK weicht vom RPT-Preis ab: legitim, nicht gelistet.
    {"id": "q1", "quote_number": "ANG-1", "status": "sent", "inquiry_id": "va1", "customer_id": "k1",
     "items": [{"position_number": 1, "article_id": "a", "price_per_1000": 150.0, "rpt_infos": [_rpt()]},
               {"position_number": 2, "article_id": "b", "price_per_1000": 120.0}]},
    # Aus der Einkaufsanfrage: price_per_1000 ist dort der EK - zaehlt nicht,
    # der VK (sales_price_per_1000) weicht ab.
    {"id": "q2", "quote_number": "ANG-2", "status": "draft", "inquiry_id": "va1", "purchase_inquiry_id": "ea1",
     "customer_id": "k1", "items": [{"position_number": 1, "article_id": "a", "price_per_1000": EK,
                                     "purchase_price_per_1000": EK, "sales_price_per_1000": 140.0}]},
    # Ohne RPT-Angabe: nicht pruefbar.
    {"id": "q3", "quote_number": "ANG-3", "status": "draft", "customer_id": "k1",
     "items": [{"position_number": 1, "article_id": "c", "price_per_1000": EK}]},
    # VK 0: nichts angeboten.
    {"id": "q4", "quote_number": "ANG-4", "status": "draft", "inquiry_id": "va1", "customer_id": "k1",
     "items": [{"position_number": 1, "article_id": "a", "price_per_1000": 0}]},
]

FUNDE = [
    # Der alte Weg: VA -> Angebot, VK = RPT-Preis; versendet, freigegeben, AB, Rechnung.
    {"id": "f1", "quote_number": "ANG-9", "status": "approved", "inquiry_id": "va1", "customer_id": "k1",
     "sent_at": "2026-11-01", "items": [{"position_number": 1, "article_id": "a", "price_per_1000": EK}]},
    # Ueber die Einkaufsanfrage: sales_price_per_1000 = RPT-Preis.
    {"id": "f2", "quote_number": "ANG-10", "status": "draft", "inquiry_id": "va1", "purchase_inquiry_id": "ea1",
     "customer_id": "k1", "items": [{"position_number": 1, "article_id": "a", "price_per_1000": 80.0,
                                     "purchase_price_per_1000": 80.0, "sales_price_per_1000": EK}]},
    # Altformat der Anfrage.
    {"id": "f3", "quote_number": "ANG-11", "status": "draft", "inquiry_id": "va2", "customer_id": "k1",
     "items": [{"position_number": 1, "article_id": "a", "price_per_1000": 77.7}]},
    # Kopie ohne Anfrage, aber mit RPT-Angabe an der Position.
    {"id": "f4", "quote_number": "ANG-12", "status": "draft", "customer_id": "k1",
     "items": [{"position_number": 1, "article_id": "a", "price_per_1000": EK, "rpt_infos": [_rpt()]}]},
]
FOLGEBELEGE = {
    "order_confirmations": [{"id": "ab1", "confirmation_number": "AB-2026-00001", "sales_quote_id": "f1"}],
    "invoices": [{"id": "r1", "invoice_number": "AR-2026-00001", "sales_quote_id": "f1", "status": "sent",
                  "items": [{"price_per_1000": EK}]},
                 {"id": "r2", "invoice_number": "SR-2026-00001", "sales_quote_id": "f1", "is_storno": True,
                  "items": [{"price_per_1000": -EK}]}],
    "sent_emails": [{"id": "m1", "document_type": "sales_quote", "document_id": "f2"}],
}


async def _befuellen(db, angebote):
    await db.sales_inquiries.insert_many(copy.deepcopy(ANFRAGEN))
    await db.customers.insert_many(copy.deepcopy(KUNDEN))
    await db.sales_quotes.insert_many(copy.deepcopy(angebote))
    for sammlung, docs in FOLGEBELEGE.items():
        await db[sammlung].insert_many(copy.deepcopy(docs))


async def _stand(db):
    return {name: [d async for d in db[name].find({}, {"_id": 0}).sort("id", 1)]
            for name in sorted(await db.list_collection_names())}


def test_sauberer_bestand():
    async def ablauf(db):
        await _befuellen(db, SAUBER)
        return await pruefen(db, ausgabe=lambda *_: None)

    ergebnis = _mit_db(ablauf)
    assert ergebnis["funde"] == []
    assert ergebnis["angebote"] == len(SAUBER)
    assert ergebnis["ohne_rpt"] == 1  # ANG-3


def test_verdachtsfaelle_und_nichts_geschrieben():
    zeilen = []

    async def ablauf(db):
        await _befuellen(db, SAUBER + FUNDE)
        vorher = await _stand(db)
        ergebnis = await pruefen(db, ausgabe=zeilen.append)
        assert await _stand(db) == vorher, "das Skript hat geschrieben"
        return ergebnis

    ergebnis = _mit_db(ablauf)
    funde = {z["angebot"]: z for z in ergebnis["funde"]}
    assert sorted(funde) == ["ANG-10", "ANG-11", "ANG-12", "ANG-9"]

    f1 = funde["ANG-9"]
    assert f1["preis"] == EK and f1["position"] == 1
    assert f1["kundennummer"] == "K-2026-00001" and f1["firma"] == "Alpha GmbH"
    assert f1["rpt"] == ["BEST-2025-00042 2025-03-04"]
    assert f1["hinweise"] == ["versendet", "freigegeben", "AB AB-2026-00001", "RG AR-2026-00001 zum EK"]
    assert funde["ANG-10"]["hinweise"] == ["versendet"]
    assert funde["ANG-11"]["rpt"] == ["BEST-3 2024-01-02"]
    assert funde["ANG-12"]["hinweise"] == []

    text = "\n".join(zeilen)
    assert "geheim@alpha" not in text and "Maria" not in text, "nur Kundennummer und Firma"
    assert "ANG-1 " not in text and "ANG-2 " not in text, "legitimer VK gelistet"
