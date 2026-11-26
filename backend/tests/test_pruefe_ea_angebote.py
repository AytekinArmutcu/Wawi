"""
Pruefskript `scripts/pruefe_ea_angebote.py` (2026-11-25): Angebote aus der
Einkaufsanfrage zum Einkaufspreis (A) und Positionen mit Varianten, deren
Betrag Menge x EK ist (B, das AB-PDF nannte zu wenig). Liest nur. Gegen eine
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

from scripts.pruefe_ea_angebote import pruefen  # noqa: E402

EK, VK = 80.0, 120.0


def _mit_db(ablauf):
    from motor.motor_asyncio import AsyncIOMotorClient

    name = "wawi_ea_angebote_" + uuid.uuid4().hex[:8]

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


def _varianten():
    return [{"quantity": 10000, "is_base": True, "purchase_price_per_1000": EK, "selected_vk_per_1000": 120.0},
            {"quantity": 20000, "purchase_price_per_1000": 70.0, "selected_vk_per_1000": 110.0}]


KUNDEN = [{"id": "k1", "customer_number": "K-2026-00001", "company": "Alpha GmbH",
           "email": "geheim@alpha.example.com", "first_name": "Maria"}]

SAUBER = [
    # So legt die Umwandlung heute an: VK in price_per_1000.
    {"id": "q1", "quote_number": "ANG-1", "status": "approved", "purchase_inquiry_id": "ea1",
     "customer_id": "k1", "items": [{"position_number": 1, "quantity": 10000, "price_per_1000": VK,
                                     "purchase_price_per_1000": EK, "total_price": 1200.0}]},
    # Ohne VK: 0, nicht der EK.
    {"id": "q2", "quote_number": "ANG-2", "status": "draft", "purchase_inquiry_id": "ea1",
     "customer_id": "k1", "items": [{"position_number": 1, "quantity": 10000, "price_per_1000": 0,
                                     "purchase_price_per_1000": EK, "total_price": 0}]},
    # Varianten mit VK-Betrag.
    {"id": "q3", "quote_number": "ANG-3", "status": "approved", "purchase_inquiry_id": "ea1",
     "customer_id": "k1", "items": [{"position_number": 1, "quantity": 10000, "selected_quantity": 20000,
                                     "price_per_1000": VK, "purchase_price_per_1000": EK,
                                     "total_price": 1200.0, "variants": _varianten()}]},
    # Gleicher Preis wie EK, aber nicht aus der Einkaufsanfrage: nicht dieses Skript.
    {"id": "q4", "quote_number": "ANG-4", "status": "draft", "customer_id": "k1",
     "items": [{"position_number": 1, "quantity": 1000, "price_per_1000": EK,
                "purchase_price_per_1000": EK, "total_price": 80.0}]},
]

FUNDE = [
    # A: der alte Weg, nach der Freigabe (sales_price abgestreift), mit AB und Rechnung zum EK.
    {"id": "f1", "quote_number": "ANG-9", "status": "approved", "purchase_inquiry_id": "ea9",
     "customer_id": "k1", "sent_at": "2026-11-01",
     "items": [{"position_number": 1, "quantity": 10000, "price_per_1000": EK,
                "purchase_price_per_1000": EK, "total_price": 800.0}]},
    # A vor der Freigabe: der VK steht noch daneben.
    {"id": "f2", "quote_number": "ANG-10", "status": "draft", "purchase_inquiry_id": "ea10",
     "customer_id": "k1", "items": [{"position_number": 1, "quantity": 10000, "price_per_1000": EK,
                                     "purchase_price_per_1000": EK, "sales_price_per_1000": VK,
                                     "total_price": 800.0}]},
    # B: Varianten, Betrag Menge x EK - am Angebot und an der AB.
    {"id": "f3", "quote_number": "ANG-11", "status": "approved", "purchase_inquiry_id": "ea11",
     "customer_id": "k1", "items": [{"position_number": 1, "quantity": 10000, "price_per_1000": EK,
                                     "purchase_price_per_1000": EK, "total_price": 800.0,
                                     "variants": _varianten()}]},
]
FOLGEBELEGE = {
    "order_confirmations": [
        {"id": "ab1", "confirmation_number": "AB-2026-00001", "sales_quote_id": "f1", "status": "confirmed",
         "items": [{"position_number": 1, "quantity": 10000, "price_per_1000": EK, "total_price": 800.0}]},
        {"id": "ab2", "confirmation_number": "AB-2026-00002", "sales_quote_id": "f3", "status": "confirmed",
         "items": [{"position_number": 1, "quantity": 20000, "selected_quantity": 20000,
                    "price_per_1000": EK, "purchase_price_per_1000": EK, "total_price": 1400.0,
                    "variants": _varianten()}]},
        # AB zu einem sauberen Angebot.
        {"id": "ab3", "confirmation_number": "AB-2026-00003", "sales_quote_id": "q3", "status": "confirmed",
         "items": [{"position_number": 1, "quantity": 20000, "selected_quantity": 20000,
                    "price_per_1000": VK, "purchase_price_per_1000": EK, "total_price": 2200.0,
                    "variants": _varianten()}]},
    ],
    "invoices": [{"id": "r1", "invoice_number": "AR-2026-00001", "sales_quote_id": "f1", "status": "sent",
                  "items": [{"price_per_1000": EK}]},
                 {"id": "r2", "invoice_number": "SR-2026-00001", "sales_quote_id": "f1", "is_storno": True,
                  "items": [{"price_per_1000": -EK}]}],
    "sent_emails": [{"id": "m1", "document_type": "order_confirmation", "document_id": "ab2"}],
}


async def _befuellen(db, angebote):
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
    assert ergebnis["A"] == [] and ergebnis["B"] == []
    assert ergebnis["angebote"] == 3   # ANG-4 kommt nicht aus der Einkaufsanfrage


def test_funde_und_nichts_geschrieben():
    zeilen = []

    async def ablauf(db):
        await _befuellen(db, SAUBER + FUNDE)
        vorher = await _stand(db)
        ergebnis = await pruefen(db, ausgabe=zeilen.append)
        assert await _stand(db) == vorher, "das Skript hat geschrieben"
        return ergebnis

    ergebnis = _mit_db(ablauf)
    a = {z["beleg"]: z for z in ergebnis["A"]}
    b = {z["beleg"]: z for z in ergebnis["B"]}
    assert sorted(a) == ["ANG-10", "ANG-9"]
    assert sorted(b) == ["AB-2026-00002 (zu ANG-11)", "ANG-11"]

    f1 = a["ANG-9"]
    assert (f1["ek"], f1["preis"], f1["position"]) == (EK, EK, 1)
    assert f1["kundennummer"] == "K-2026-00001" and f1["firma"] == "Alpha GmbH"
    assert f1["hinweise"] == ["versendet", "freigegeben", "AB AB-2026-00001", "RG AR-2026-00001 zum EK"]
    assert a["ANG-10"]["vk"] == VK and a["ANG-10"]["hinweise"] == []

    assert (b["ANG-11"]["gespeichert"], b["ANG-11"]["erwartet"]) == (800.0, 1200.0)
    ab = b["AB-2026-00002 (zu ANG-11)"]
    assert (ab["ek"], ab["gespeichert"], ab["erwartet"]) == (70.0, 1400.0, 2200.0)
    assert ab["hinweise"] == ["versendet", "freigegeben", "AB AB-2026-00002"]

    text = "\n".join(zeilen)
    assert "geheim@alpha" not in text and "Maria" not in text, "nur Kundennummer und Firma"
    for legitim in ("ANG-1 ", "ANG-2 ", "ANG-3 ", "ANG-4 ", "AB-2026-00003"):
        assert legitim not in text, legitim


def test_gruppe_c_ohne_verkaufspreis_alle_wege():
    """Seit 2026-11-26: Angebote jedes Weges, die raus sind (oder eine AB
    haben), und ABs mit einer Position ohne Verkaufspreis."""
    angebote = [
        {"id": "c1", "quote_number": "ANG-20", "status": "approved", "customer_id": "k1",
         "items": [{"position_number": 1, "quantity": 1000, "price_per_1000": VK},
                   {"position_number": 2, "quantity": 1000, "price_per_1000": 0}]},
        # freigegebene Staffel ohne VK, die andere hat einen
        {"id": "c2", "quote_number": "ANG-21", "status": "sent", "customer_id": "k1",
         "items": [{"position_number": 1, "quantity": 10000, "selected_quantity": 20000,
                    "price_per_1000": VK, "variants": [
                        {"quantity": 10000, "is_base": True, "selected_vk_per_1000": VK},
                        {"quantity": 20000}]}]},
        # Lagerware ohne Festpreis zaehlt mit (seit 2026-11-26); nicht gelistet:
        # Entwurf, abgewaehlt, zusammengefuehrt
        {"id": "c3", "quote_number": "ANG-22", "status": "draft", "customer_id": "k1",
         "items": [{"position_number": 1, "quantity": 1000, "price_per_1000": 0}]},
        {"id": "c4", "quote_number": "ANG-23", "status": "approved", "customer_id": "k1",
         "items": [{"position_number": 1, "quantity": 1000, "price_per_1000": 0, "is_stock_item": True},
                   {"position_number": 2, "quantity": 1000, "price_per_1000": 0, "approved": False}]},
        {"id": "c5", "quote_number": "ANG-24", "status": "merged", "customer_id": "k1",
         "items": [{"position_number": 1, "quantity": 1000, "price_per_1000": 0}]},
    ]
    abs_ = [{"id": "cab", "confirmation_number": "AB-2026-00030", "status": "confirmed",
             "customer_id": "k1", "items": [{"position_number": 1, "quantity": 1000, "price_per_1000": 0}]},
            # Ans eigene Lager (Nachbestellung, "Bestellt"): ohne Verkaufspreis
            # ist dort richtig und kein Fund (seit 2026-12-03).
            {"id": "clager", "confirmation_number": "AB-2026-00031", "status": "confirmed",
             "customer_id": "lager", "sales_quote_id": "c6",
             "items": [{"position_number": 1, "quantity": 1000, "price_per_1000": 0}]}]
    angebote.append(
        {"id": "c6", "quote_number": "ANG-25", "status": "ordered", "customer_id": "lager",
         "items": [{"position_number": 1, "quantity": 1000, "price_per_1000": 0}]})

    async def ablauf(db):
        await db.customers.insert_many(copy.deepcopy(KUNDEN))
        await db.customers.insert_one({"id": "lager", "customer_number": "LAGER",
                                       "company": "Eigenes Lager", "is_internal_warehouse": True})
        await db.sales_quotes.insert_many(copy.deepcopy(angebote))
        await db.order_confirmations.insert_many(copy.deepcopy(abs_))
        vorher = await _stand(db)
        ergebnis = await pruefen(db, ausgabe=lambda *_: None)
        assert await _stand(db) == vorher
        return ergebnis

    ergebnis = _mit_db(ablauf)
    c = {z["beleg"]: z for z in ergebnis["C"]}
    assert sorted(c) == ["AB-2026-00030", "ANG-20", "ANG-21", "ANG-23"]
    assert c["ANG-23"]["positionen"] == [1], "die abgewaehlte Position 2 zaehlt nicht"
    assert c["ANG-20"]["positionen"] == [2] and c["ANG-20"]["hinweise"] == ["freigegeben"]
    assert c["ANG-21"]["positionen"] == [1] and c["ANG-21"]["hinweise"] == ["versendet"]
    assert c["AB-2026-00030"]["art"] == "AB"
    assert ergebnis["A"] == [] and ergebnis["B"] == []


def _kz(mat, dicke, farben, menge, vk, **extra):
    return {"material": mat, "material_thickness": dicke, "print_sides": "one_sided",
            "color_count": farben, "quantity": menge, "selected_vk_per_1000": vk,
            "purchase_price_per_1000": vk - 30, "supplier_id": "s1", "key_version": 2, **extra}


#: Preis je Kombination (Schritt D): Angebot aus der Einkaufsanfrage, freigegeben
#: HDPE 30 x 2-farbig x 20.000 mit `offered_spec`, Zeilen ohne Menge und nicht
#: angebotene; die AB mit dem richtigen Betrag.
KOMBI_POSITION = {
    "position_number": 1, "quantity": 10000, "selected_quantity": 20000, "approved": True,
    "price_per_1000": 100.0, "purchase_price_per_1000": 70.0, "total_price": 1000.0,
    "material": "hdpe", "material_thickness": 30, "print_sides": "one_sided", "color_count": "2",
    "offered_spec": {"material": "ldpe", "material_thickness": 50, "print_sides": "one_sided",
                     "color_count": "1"},
    "variants": [_kz("ldpe", 50, "1", 10000, 100.0, is_base=True), _kz("ldpe", 50, "1", 20000, 90.0),
                 _kz("ldpe", 50, "2", 20000, 110.0, is_offered=False),
                 _kz("hdpe", 30, "2", 20000, 85.0), _kz("hdpe", 30, "2", None, 99.0)],
}


def test_preis_je_kombination_kein_falscher_fund():
    async def ablauf(db):
        await db.customers.insert_many(copy.deepcopy(KUNDEN))
        await db.sales_quotes.insert_one({"id": "qk", "quote_number": "ANG-K", "status": "approved",
                                          "purchase_inquiry_id": "eak", "customer_id": "k1",
                                          "items": [copy.deepcopy(KOMBI_POSITION)]})
        ab_pos = {k: v for k, v in KOMBI_POSITION.items() if k != "offered_spec"}
        await db.order_confirmations.insert_one({
            "id": "abk", "confirmation_number": "AB-K", "sales_quote_id": "qk", "status": "draft",
            "items": [{**ab_pos, "quantity": 20000, "total_price": 1700.0}]})
        return await pruefen(db, ausgabe=lambda *_: None)

    ergebnis = _mit_db(ablauf)
    assert (ergebnis["A"], ergebnis["B"], ergebnis["C"]) == ([], [], [])
    assert ergebnis["angebote"] == 1
