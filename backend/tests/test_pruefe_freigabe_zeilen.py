"""
Pruefskript `scripts/pruefe_freigabe_zeilen.py` (2026-11-27): freigegebene
Angebotspositionen, bei denen die alte Auswahl der Preiszeile (Summe: erste
Zeile der Menge; Preis/Bestellung: Menge + Materialname) eine andere Zeile
traf als `utils.preiszeilen.gewaehlte_zeile`. Liest nur. Gegen eine eigene
Wegwerf-Datenbank, nie gegen `DB_NAME`.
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

from scripts.pruefe_freigabe_zeilen import abweichung, pruefen  # noqa: E402


def _mit_db(ablauf):
    from motor.motor_asyncio import AsyncIOMotorClient

    name = "wawi_freigabe_zeilen_" + uuid.uuid4().hex[:8]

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


def _z(mat, dicke, menge, vk, ek, lieferant, base=False):
    return {"material": mat, "material_thickness": dicke, "quantity": menge, "is_base": base,
            "selected_vk_per_1000": vk, "purchase_price_per_1000": ek,
            "supplier_id": lieferant, "supplier_name": f"Lieferant {lieferant}"}


def _position(material, dicke, alternative, menge=20000):
    """Nach der Freigabe der Alternative (in den Hauptfeldern) mit 20.000."""
    return {"position_number": 1, "quantity": 10000, "selected_quantity": menge, "approved": True,
            "material": material, "material_thickness": dicke,
            "variants": [_z("ldpe", 50, 10000, 100.0, 70.0, "A", base=True),
                         _z("ldpe", 50, 20000, 90.0, 60.0, "A"), *alternative]}


#: Fall 1a: HDPE statt LDPE - nur die Summe traf die falsche Zeile.
POS_1A = _position("hdpe", 30, [_z("hdpe", 30, 10000, 80.0, 50.0, "B"), _z("hdpe", 30, 20000, 70.0, 40.0, "B")])
#: Fall 1b: LDPE 30 statt LDPE 50 - Summe, Preis und Bestellung.
POS_1B = _position("ldpe", 30, [_z("ldpe", 30, 10000, 85.0, 55.0, "B"), _z("ldpe", 30, 20000, 75.0, 45.0, "B")])
#: Hauptmaterial freigegeben: alt und neu dieselbe Zeile.
POS_HAUPT = _position("ldpe", 50, [_z("hdpe", 30, 20000, 70.0, 40.0, "B")])

KUNDEN = [{"id": "k1", "customer_number": "K-2026-00001", "company": "Alpha GmbH",
           "email": "geheim@alpha.example.com", "first_name": "Maria"}]
ANGEBOTE = [
    {"id": "q1", "quote_number": "ANG-1", "status": "approved", "customer_id": "k1", "items": [POS_1A]},
    {"id": "q2", "quote_number": "ANG-2", "status": "ordered", "customer_id": "k1", "items": [POS_1B]},
    {"id": "q3", "quote_number": "ANG-3", "status": "approved", "customer_id": "k1", "items": [POS_HAUPT]},
    # Nicht freigegeben bzw. abgewaehlt: nicht geprueft
    {"id": "q4", "quote_number": "ANG-4", "status": "draft", "customer_id": "k1",
     "items": [{**POS_1B, "selected_quantity": None}]},
    {"id": "q5", "quote_number": "ANG-5", "status": "approved", "customer_id": "k1",
     "items": [{**POS_1B, "approved": False}]},
]
FOLGEBELEGE = {
    "order_confirmations": [
        {"id": "ab1", "confirmation_number": "AB-2026-00001", "sales_quote_id": "q1", "status": "draft",
         "subtotal": 1800.0, "items": [{**POS_1A, "quote_position_number": 1, "total_price": 1000.0}]},
        {"id": "ab2", "confirmation_number": "AB-2026-00002", "sales_quote_id": "q2", "status": "confirmed",
         "subtotal": 1800.0, "items": [{**POS_1B, "quote_position_number": 1, "total_price": 1000.0}]},
    ],
    "purchase_orders": [
        {"id": "b2", "order_number": "BEST-2026-00002", "sales_quote_id": "q2", "status": "ordered",
         "items": [{"position_number": 1, "quote_position_number": 1, "material": "ldpe",
                    "material_thickness": 30, "supplier_id": "A", "supplier_name": "Lieferant A",
                    "purchase_price_per_1000": 60.0}]},
    ],
    "invoices": [
        {"id": "r2", "invoice_number": "AR-2026-00002", "order_confirmation_id": "ab2", "status": "sent",
         "items": [{"position_number": 1, "quote_position_number": 1, "price_per_1000": 90.0}]},
        {"id": "r3", "invoice_number": "SR-2026-00001", "sales_quote_id": "q2", "is_storno": True,
         "items": [{"position_number": 1, "price_per_1000": -90.0}]},
    ],
}


async def _befuellen(db):
    await db.customers.insert_many(copy.deepcopy(KUNDEN))
    await db.sales_quotes.insert_many(copy.deepcopy(ANGEBOTE))
    for sammlung, docs in FOLGEBELEGE.items():
        await db[sammlung].insert_many(copy.deepcopy(docs))


async def _stand(db):
    return {name: [d async for d in db[name].find({}, {"_id": 0}).sort("id", 1)]
            for name in sorted(await db.list_collection_names())}


def test_abweichung_ohne_datenbank():
    assert abweichung(POS_1A) == ["Summe"]
    assert abweichung(POS_1B) == ["Summe", "Preis/Bestellung"]
    assert abweichung(POS_HAUPT) == []


def test_funde_und_nichts_geschrieben():
    zeilen = []

    async def ablauf(db):
        await _befuellen(db)
        vorher = await _stand(db)
        ergebnis = await pruefen(db, ausgabe=zeilen.append)
        assert await _stand(db) == vorher, "das Skript hat geschrieben"
        return ergebnis

    ergebnis = _mit_db(ablauf)
    assert ergebnis["positionen"] == 3       # ANG-4 (nicht freigegeben), ANG-5 (abgewaehlt) nicht
    funde = {z["angebot"]: z for z in ergebnis["funde"]}
    assert sorted(funde) == ["ANG-1", "ANG-2"]

    a = funde["ANG-1"]
    assert a["art"] == ["Summe"]
    assert (a["alt_summe"]["material"], a["alt_summe"]["vk"]) == ("ldpe", 90.0)
    assert (a["neu"]["material"], a["neu"]["vk"], a["neu"]["lieferant"]) == ("hdpe", 70.0, "Lieferant B")
    assert a["abs"] == [{"nummer": "AB-2026-00001", "status": "draft", "nettosumme": 1800.0,
                         "total_price": 1000.0, "erwartet": 1400.0}]
    assert (a["kundennummer"], a["firma"]) == ("K-2026-00001", "Alpha GmbH")

    b = funde["ANG-2"]
    assert b["art"] == ["Summe", "Preis/Bestellung"]
    assert (b["alt_preis"]["staerke"], b["alt_preis"]["ek"]) == (50, 60.0)
    assert (b["neu"]["staerke"], b["neu"]["vk"], b["neu"]["ek"]) == (30, 75.0, 45.0)
    assert b["abs"][0]["erwartet"] == 1500.0
    assert b["bestellungen"] == [{"nummer": "BEST-2026-00002", "status": "ordered",
                                  "lieferant": "Lieferant A", "ek": 60.0,
                                  "abweichend": True, "beim_lieferanten": True}]
    assert b["rechnungen"] == [{"nummer": "AR-2026-00002", "status": "sent", "preis": 90.0,
                                "erwartet": 75.0, "abweichend": True}]

    text = "\n".join(zeilen)
    assert "BEIM LIEFERANTEN" in text and "ABWEICHEND" in text
    assert "geheim@alpha" not in text and "Maria" not in text, "nur Kundennummer und Firma"
    assert "ANG-3" not in text and "SR-2026-00001" not in text


def test_sauberer_bestand():
    async def ablauf(db):
        await db.sales_quotes.insert_many(copy.deepcopy([ANGEBOTE[2], ANGEBOTE[3]]))
        return await pruefen(db, ausgabe=lambda *_: None)

    ergebnis = _mit_db(ablauf)
    assert ergebnis["funde"] == [] and ergebnis["positionen"] == 1


#: Preis je Kombination (Schritt D): Freigabe HDPE 30 x 2-farbig x 20.000,
#: Zeilen voller Identitaet, eine ohne Menge, eine nicht angeboten,
#: `offered_spec` gesetzt. Die alten Regeln haetten eine andere Zeile genommen
#: (erste der Menge) - ueber diese Position entschieden sie aber nie.
def _kz(mat, dicke, farben, menge, vk, **extra):
    return {**_z(mat, dicke, menge, vk, vk - 30, "B" if mat == "hdpe" else "A"),
            "key_version": 2, "print_sides": "one_sided", "color_count": farben, **extra}


POS_KOMBI = {
    "position_number": 1, "quantity": 10000, "selected_quantity": 20000, "approved": True,
    "material": "hdpe", "material_thickness": 30, "print_sides": "one_sided", "color_count": "2",
    "selected_material_alt": 0, "selected_print_alt": 0,
    "offered_spec": {"material": "ldpe", "material_thickness": 50, "print_sides": "one_sided",
                     "color_count": "1", "material_look": None, "print_motif": None,
                     "compound_materials": []},
    "variants": [_kz("ldpe", 50, "1", 10000, 100.0, is_base=True), _kz("ldpe", 50, "1", 20000, 90.0),
                 _kz("ldpe", 50, "2", 20000, 110.0, is_offered=False),
                 _kz("hdpe", 30, "1", 20000, 70.0), _kz("hdpe", 30, "2", 20000, 85.0),
                 _kz("hdpe", 30, "2", None, 99.0)],
}


def test_preis_je_kombination_kein_falscher_fund():
    from scripts.pruefe_freigabe_zeilen import alte_summenzeile, nur_neue_regel
    from utils.preiszeilen import gewaehlte_zeile
    assert alte_summenzeile(POS_KOMBI) is not gewaehlte_zeile(POS_KOMBI)   # alte Regel: andere Zeile
    assert nur_neue_regel(POS_KOMBI)
    assert abweichung(POS_KOMBI) == []
    # auch nur eines der Merkmale genuegt
    ohne = {k: v for k, v in POS_KOMBI.items() if k != "offered_spec"}
    assert abweichung(ohne) == []
    nur_aus = {**POS_1A, "variants": [*POS_1A["variants"], {**POS_1A["variants"][0], "is_offered": False}]}
    assert abweichung(nur_aus) == []
    # Altbestand unveraendert
    assert abweichung(POS_1B) == ["Summe", "Preis/Bestellung"]


def test_preis_je_kombination_mit_datenbank():
    async def ablauf(db):
        await db.sales_quotes.insert_one({"id": "qk", "quote_number": "ANG-K", "status": "approved",
                                          "customer_id": "k1", "items": [copy.deepcopy(POS_KOMBI)]})
        return await pruefen(db, ausgabe=lambda *_: None)

    ergebnis = _mit_db(ablauf)
    assert ergebnis["funde"] == [] and ergebnis["positionen"] == 1
