"""
Reparatur: leere "Standard"-Artikel aus dem Produktstamm (2026-10-12).

Bis 2026-10-12 legte die Oberflaeche zu jedem neuen Produkt einen leeren
Artikel "Standard" an. `scripts/repair_standard_artikel.py` entfernt ihn,
solange er leer ist und nichts auf ihn verweist. Geprueft gegen eine eigene
Wegwerf-Datenbank, nie gegen `DB_NAME`.
"""
import asyncio
import os
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from scripts.repair_standard_artikel import ist_leerer_standard, reparieren  # noqa: E402


# --- Die Leer-Pruefung ----------------------------------------------------

LEER = {"id": "v", "name": "Standard", "property_hash": "abc", "additional_info": {},
        "article_number_7": None, "width": None, "created_at": "2026-01-01"}


@pytest.mark.parametrize("wert", [None, "", 0, 0.0, False, [], {}])
def test_falsy_gilt_als_leer(wert):
    assert ist_leerer_standard({**LEER, "width": wert, "template_values": wert,
                                "compound_materials": wert, "staffed_prices": wert})


@pytest.mark.parametrize("feld, wert", [
    ("width", 1),
    ("material", "LDPE"),
    ("article_number_7", "1234567"),
    ("template_values", {"stanzung": "euroloch"}),
    ("compound_materials", [{"material": "PET"}]),
    ("additional_info", {"notiz": "x"}),
    ("unit_price", 0.5),
    ("weight_per_1000", 3),
    ("staffed_prices", [{"quantity": 1000}]),
    ("unbekanntes_feld", "Inhalt"),
])
def test_ein_feld_mit_inhalt_haelt_den_artikel(feld, wert):
    assert not ist_leerer_standard({**LEER, feld: wert})


@pytest.mark.parametrize("name, erwartet", [
    ("Standard", True), (" standard ", True), ("STANDARD", True),
    ("Standard 2", False), ("", False), (None, False),
])
def test_nur_der_name_standard_zaehlt(name, erwartet):
    assert ist_leerer_standard({**LEER, "name": name}) is erwartet


def test_id_hash_und_zeitstempel_zaehlen_nicht():
    assert ist_leerer_standard({"id": "v", "name": "Standard", "property_hash": "h",
                                "created_at": "x", "updated_at": "y"})


# --- Der Lauf gegen einen Bestand ----------------------------------------

def _mit_db(ablauf):
    """`ablauf(db)` in einer eigenen Wegwerf-Datenbank, die danach verschwindet."""
    from motor.motor_asyncio import AsyncIOMotorClient

    name = "wawi_standard_artikel_" + uuid.uuid4().hex[:8]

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


def _leer(vid, name="Standard"):
    """So legte die alte Oberflaeche den Artikel an (ueber `ArticleVariant`)."""
    return {"id": vid, "name": name, "article_number_7": None, "property_hash": "h-leer",
            "material": None, "material_thickness": None, "width": None, "length": None,
            "compound_materials": None, "template_id": None, "template_values": None,
            "unit_price": None, "weight_per_1000": None, "additional_info": {}}


ECHT = {"id": "a-echt", "name": "Artikel 1", "article_number_7": "1234567",
        "width": 200.0, "length": 300.0, "material": "LDPE", "property_hash": "h-echt"}


async def _bestand(db):
    await db.articles.insert_many([
        {"id": "p-a", "name": "A", "variants": [_leer("a-std"), ECHT]},
        {"id": "p-b", "name": "B", "variants": [_leer("b-std")]},
        {"id": "p-c", "name": "C", "variants": [_leer("c-std")]},
        {"id": "p-d", "name": "D", "variants": [
            {**_leer("d-nummer"), "article_number_7": "7654321"},
            {**_leer("d-breite"), "width": 120.0},
        ]},
        {"id": "p-e", "name": "E", "variants": [_leer("e-std", name="  standard ")]},
        {"id": "p-f", "name": "F", "variants": [{**ECHT, "id": "f-echt"}]},
    ])
    await db.sales_inquiries.insert_one(
        {"id": "va-1", "items": [{"id": "pos-1", "article_id": "p-b", "variant_id": "b-std"}]})
    await db.stock_articles.insert_one({"id": "la-1", "article_id": "p-c", "variant_id": "c-std"})


async def _artikel(db) -> dict:
    return {p["id"]: [v["id"] for v in p["variants"]]
            async for p in db.articles.find({}, {"_id": 0}).sort("id", 1)}


ERWARTET = {
    "p-a": ["a-echt"],
    "p-b": ["b-std"],
    "p-c": ["c-std"],
    "p-d": ["d-nummer", "d-breite"],
    "p-e": [],
    "p-f": ["f-echt"],
}


def test_die_reparatur_entfernt_nur_leere_unbenutzte_standards():
    async def ablauf(db):
        await _bestand(db)
        vorher = await _artikel(db)
        probe = await reparieren(db, ausgabe=lambda *_: None)
        nach_probe = await _artikel(db)
        echt = await reparieren(db, anwenden=True, ausgabe=lambda *_: None)
        nachher = await _artikel(db)
        zweiter = await reparieren(db, anwenden=True, ausgabe=lambda *_: None)
        nach_zweitem = await _artikel(db)
        return vorher, probe, nach_probe, echt, nachher, zweiter, nach_zweitem

    vorher, probe, nach_probe, echt, nachher, zweiter, nach_zweitem = _mit_db(ablauf)

    assert nach_probe == vorher, "der Probelauf hat geschrieben"
    assert probe == echt
    assert nachher == ERWARTET

    # Produkt F hat keinen "Standard" und wird gar nicht erst geladen.
    assert echt["geprueft"] == 5
    assert sorted(e["variante_id"] for e in echt["entfernt"]) == ["a-std", "e-std"]
    assert {r["variante_id"]: r["fundstellen"] for r in echt["referenziert"]} == {
        "b-std": [{"sammlung": "sales_inquiries", "pfad": "items.variant_id"}],
        "c-std": [{"sammlung": "stock_articles", "pfad": "variant_id"}],
    }
    assert sorted(n["variante_id"] for n in echt["nicht_leer"]) == ["d-breite", "d-nummer"]
    assert echt["geaendert"] is True

    # Idempotent: der zweite Lauf findet nichts mehr zu entfernen.
    assert zweiter["geaendert"] is False
    assert zweiter["entfernt"] == []
    assert nach_zweitem == ERWARTET


def test_ein_inzwischen_nummerierter_artikel_bleibt():
    """Das `$pull` prueft Name und leere Nummer noch einmal beim Schreiben."""
    async def ablauf(db):
        await db.articles.insert_one({"id": "p", "name": "P", "variants": [_leer("v")]})

        def ausgabe(text, *_):
            # Zwischen Pruefen und Schreiben bekommt der Artikel eine Nummer.
            if "wuerde entfernen" in text or text.strip().startswith("- entfernt"):
                db_sync.articles.update_one({"id": "p"},
                                            {"$set": {"variants.0.article_number_7": "1"}})

        from pymongo import MongoClient
        db_sync = MongoClient(os.environ["MONGO_URL"])[db.name]
        try:
            ergebnis = await reparieren(db, anwenden=True, ausgabe=ausgabe)
        finally:
            db_sync.client.close()
        return ergebnis, await _artikel(db)

    ergebnis, artikel = _mit_db(ablauf)
    assert artikel == {"p": ["v"]}
    assert ergebnis["entfernt"] == [] and ergebnis["geaendert"] is False
