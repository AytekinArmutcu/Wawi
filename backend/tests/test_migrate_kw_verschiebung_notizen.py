"""
Migration: KW-Vermerke aus ``notes`` nach ``internal_notes`` (2026-11-25).

`scripts/migrate_kw_verschiebung_notizen.py` verschiebt die Zeilen, die der
Wareneingang bei einer KW-Verschiebung an die gedruckte Notiz der Bestellung
haengte, in die internen Notizen. Nur das exakte Format; fremder Text bleibt.
Geprueft gegen eine eigene Wegwerf-Datenbank, nie gegen `DB_NAME`.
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

from scripts.migrate_kw_verschiebung_notizen import VERMERK, verschieben, zerlegen  # noqa: E402

V1 = "[03.11.2026] Verschoben von KW 45/2026 nach KW 47/2026 - Maschine defekt"
V2 = "[10.11.2026] Verschoben von KW 47/2026 nach KW 48/2026"
V_NONE = "[01.10.2026] Verschoben von KW None/None nach KW 41/2026"


@pytest.mark.parametrize("zeile", [V1, V2, V_NONE,
                                   "[01.01.2027] Verschoben von KW 52/2026 nach KW 1/2027 - a - b"])
def test_format_wird_erkannt(zeile):
    assert VERMERK.match(zeile)


@pytest.mark.parametrize("zeile", [
    "Verschoben von KW 45/2026 nach KW 47/2026",            # ohne Datum
    "Bitte beachten: [03.11.2026] Verschoben von KW 45/2026 nach KW 47/2026",
    "[3.11.2026] Verschoben von KW 45/2026 nach KW 47/2026",  # Datum anders
    "[03.11.2026] verschoben von KW 45/2026 nach KW 47/2026",
    "[03.11.2026] Verschoben von KW 45 nach KW 47",
    "[03.11.2026] Verschoben von KW 45/2026 nach KW 47/2026 Grund ohne Strich",
    "Lieferant hat auf KW 47 verschoben",
])
def test_fremder_text_wird_nicht_erkannt(zeile):
    assert not VERMERK.match(zeile)


def test_zerlegen_behaelt_die_reihenfolge():
    vermerke, rest = zerlegen(f"Bitte Palette\n{V1}\nZweite Zeile\n{V2}")
    assert vermerke == [V1, V2]
    assert rest == ["Bitte Palette", "Zweite Zeile"]


def _mit_db(ablauf):
    """`ablauf(db)` in einer eigenen Wegwerf-Datenbank, die danach verschwindet."""
    from motor.motor_asyncio import AsyncIOMotorClient

    name = "wawi_kw_notizen_" + uuid.uuid4().hex[:8]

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


BESTAND = [
    # Nur der Vermerk: notes wird leer.
    {"id": "o1", "order_number": "BEST-1", "notes": V1},
    # Fremder Text bleibt, der Vermerk geht, interne Notiz bekommt ihn angehaengt.
    {"id": "o2", "order_number": "BEST-2", "notes": f"Bitte auf Euro-Palette\n{V1}\n{V2}",
     "internal_notes": "Aus Angebot: intern"},
    # Alte KW unbekannt.
    {"id": "o3", "order_number": "BEST-3", "notes": f"{V_NONE}\n  "},
    # Text, der so aussieht, aber nicht das Format hat - bleibt.
    {"id": "o4", "order_number": "BEST-4", "notes": "Lieferant: Verschoben von KW 45 auf 47"},
    # Gar nichts zu tun.
    {"id": "o5", "order_number": "BEST-5", "notes": "Normale Notiz"},
    {"id": "o6", "order_number": "BEST-6"},
]


def test_migration_verschiebt_nur_die_vermerke():
    async def ablauf(db):
        await db.purchase_orders.insert_many([dict(d) for d in BESTAND])
        ausgabe = []

        probe = await verschieben(db, anwenden=False, ausgabe=ausgabe.append)
        assert [n for n, _ in probe["bestellungen"]] == ["BEST-1", "BEST-2", "BEST-3"]
        assert probe["zeilen"] == 4
        assert probe["uebersprungen"] == ["BEST-4"]
        # Der Probelauf schreibt nichts.
        assert (await db.purchase_orders.find_one({"id": "o1"}))["notes"] == V1
        assert any(V2 in z for z in ausgabe), "die Ausgabe nennt die Zeilen"

        echt = await verschieben(db, anwenden=True, ausgabe=lambda _: None)
        assert echt["zeilen"] == 4

        docs = {d["id"]: d async for d in db.purchase_orders.find({}, {"_id": 0})}
        assert docs["o1"]["notes"] is None
        assert docs["o1"]["internal_notes"] == V1
        assert docs["o2"]["notes"] == "Bitte auf Euro-Palette"
        assert docs["o2"]["internal_notes"] == f"Aus Angebot: intern\n{V1}\n{V2}"
        assert docs["o3"]["notes"] is None, "nur Leerraum uebrig - leer"
        assert docs["o3"]["internal_notes"] == V_NONE
        assert docs["o4"]["notes"] == "Lieferant: Verschoben von KW 45 auf 47"
        assert "internal_notes" not in docs["o4"]
        assert docs["o5"] == BESTAND[4]
        assert docs["o6"] == BESTAND[5]

        # Ein zweiter Lauf tut nichts.
        zweiter = await verschieben(db, anwenden=True, ausgabe=lambda _: None)
        assert zweiter["bestellungen"] == []
        assert zweiter["uebersprungen"] == ["BEST-4"]
        nachher = {d["id"]: d async for d in db.purchase_orders.find({}, {"_id": 0})}
        assert nachher == docs

    _mit_db(ablauf)
