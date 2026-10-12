"""
Migration: Projektnummer fuer Einkaufsbelege ohne Vorgang (2026-10-13).

`scripts/migrate_projektnummern.py` traegt die Projektnummer an
Einkaufsanfragen, Angeboten, Bestellungen und ABs nach - aus dem
verknuepften Beleg, sonst neu (die AB nie neu). Geprueft gegen eine eigene
Wegwerf-Datenbank, nie gegen `DB_NAME`.
"""
import asyncio
import os
import re
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers import _state  # noqa: E402
from routes.helpers.numbering import belegjahr  # noqa: E402
from scripts.migrate_projektnummern import reparieren  # noqa: E402

JAHR = belegjahr()
FORMAT = re.compile(rf"^PRJ-{JAHR}-\d{{5}}$")


def _prj(n: int) -> str:
    return f"PRJ-{JAHR}-{n:05d}"


def _mit_db(ablauf):
    """`ablauf(db)` in einer eigenen Wegwerf-Datenbank, die danach verschwindet."""
    from motor.motor_asyncio import AsyncIOMotorClient

    name = "wawi_projektnummern_" + uuid.uuid4().hex[:8]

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


async def _bestand(db):
    await db.sales_inquiries.insert_many([
        {"id": "va-1", "inquiry_number": "VA-1", "project_number": _prj(10)},
    ])
    await db.purchase_inquiries.insert_many([
        # Kette VA -> EA -> ANG -> BEST -> AB, nur die VA traegt eine Nummer.
        {"id": "ea-1", "inquiry_number": "EA-1", "sales_inquiry_id": "va-1"},
        # Direkt angelegt, ohne Bezug: neu; Angebot und Bestellung folgen ihr.
        {"id": "ea-2", "inquiry_number": "EA-2", "project_number": ""},
        # Schon in Ordnung - bleibt.
        {"id": "ea-ok", "inquiry_number": "EA-9", "project_number": _prj(13)},
    ])
    await db.sales_quotes.insert_many([
        {"id": "q-1", "quote_number": "ANG-1", "purchase_inquiry_id": "ea-1",
         "inquiry_id": "va-1", "project_number": None},
        {"id": "q-2", "quote_number": "ANG-2", "purchase_inquiry_id": "ea-2"},
        # Aus der Verkaufsanfrage, ohne Einkaufsanfrage.
        {"id": "q-3", "quote_number": "ANG-3", "inquiry_id": "va-1"},
        # Schatten-Angebot der Schnellanlage: Angebot und Bestellung zeigen
        # aufeinander, keiner hat eine Nummer.
        {"id": "q-4", "quote_number": "ANG-4", "purchase_order_id": "o-9"},
    ])
    await db.purchase_orders.insert_many([
        {"id": "o-1", "order_number": "BEST-1", "sales_quote_id": "q-1"},
        # Einkaufsanfrage -> Bestellung (Lager), ohne Angebot.
        {"id": "o-2", "order_number": "BEST-2", "sales_quote_id": None,
         "purchase_inquiry_id": "ea-2"},
        # Nachbestellung aufs Lager: eigener Vorgang.
        {"id": "o-3", "order_number": "BEST-3", "sales_quote_id": None},
        # Sammelbestellung mit Nummer, Quelle ohne.
        {"id": "o-4", "order_number": "BEST-4", "project_number": _prj(11),
         "merged_from": ["BEST-5"], "sales_quote_id": ""},
        {"id": "o-5", "order_number": "BEST-5", "merged_into": "BEST-4", "sales_quote_id": ""},
        # Sammelbestellung ohne Nummer, Quelle mit.
        {"id": "o-7", "order_number": "BEST-7", "merged_from": ["BEST-8"], "sales_quote_id": ""},
        {"id": "o-8", "order_number": "BEST-8", "merged_into": "BEST-7",
         "project_number": _prj(12), "sales_quote_id": ""},
        {"id": "o-9", "order_number": "BEST-9", "sales_quote_id": "q-4"},
    ])
    await db.order_confirmations.insert_many([
        {"id": "ab-1", "confirmation_number": "AB-1", "purchase_order_id": "o-1",
         "sales_quote_id": "q-1"},
        {"id": "ab-3", "confirmation_number": "AB-3", "purchase_order_id": "o-3"},
        # Aus dem Angebot, ohne Bestellung.
        {"id": "ab-q", "confirmation_number": "AB-Q", "sales_quote_id": "q-3"},
        # Ohne jeden Bezug: nicht zuzuordnen.
        {"id": "ab-x", "confirmation_number": "AB-X"},
    ])


async def _nummern(db) -> dict:
    out = {}
    for sammlung in ("purchase_inquiries", "sales_quotes", "purchase_orders",
                     "order_confirmations"):
        async for d in db[sammlung].find({}, {"_id": 0, "id": 1, "project_number": 1}):
            out[d["id"]] = d.get("project_number")
    return out


def test_probelauf_schreibt_nichts():
    async def ablauf(db):
        await _bestand(db)
        vorher = await _nummern(db)
        zeilen = []
        ergebnis = await reparieren(db, anwenden=False, ausgabe=zeilen.append)
        assert await _nummern(db) == vorher
        # Auch kein Zaehler hochgezaehlt - das waere schon ein Schreiben.
        assert await db.number_counters.count_documents({}) == 0
        # Die Ketten loesen sich trotzdem in einem Durchgang auf.
        aus_bezug = {e[0]: e[1] for e in ergebnis["sales_quotes"]["aus_bezug"]}
        assert aus_bezug["ANG-1"] == _prj(10)
        assert ergebnis["order_confirmations"]["offen"] == ["AB-X"]
        assert any("(neu)" in z for z in zeilen)
    _mit_db(ablauf)


def test_echtlauf_ordnet_zu_und_ist_idempotent():
    async def ablauf(db):
        await _bestand(db)
        zeilen = []
        ergebnis = await reparieren(db, anwenden=True, ausgabe=zeilen.append)
        n = await _nummern(db)

        # Kette ueber die Verkaufsanfrage.
        for beleg in ("ea-1", "q-1", "o-1", "ab-1", "q-3", "ab-q"):
            assert n[beleg] == _prj(10), beleg
        # Ein neuer Vorgang fuer die direkte Anfrage, Angebot und Bestellung folgen.
        assert FORMAT.match(n["ea-2"]) and n["ea-2"] not in (_prj(10), _prj(11), _prj(12), _prj(13))
        assert n["q-2"] == n["o-2"] == n["ea-2"]
        # Nachbestellung: eigener Vorgang, die AB folgt ihr.
        assert FORMAT.match(n["o-3"]) and n["o-3"] != n["ea-2"]
        assert n["ab-3"] == n["o-3"]
        # Sammelbestellung in beide Richtungen.
        assert n["o-5"] == _prj(11)
        assert n["o-7"] == _prj(12)
        # Schnellanlage: ein Vorgang fuer Angebot und Bestellung.
        assert FORMAT.match(n["q-4"]) and n["o-9"] == n["q-4"]
        assert len({n["ea-2"], n["o-3"], n["q-4"]}) == 3
        # Unveraendert und nicht zuzuordnen.
        assert n["ea-ok"] == _prj(13)
        assert n["ab-x"] is None
        assert ergebnis["order_confirmations"]["offen"] == ["AB-X"]
        assert any("AB-X" in z and "nicht zuzuordnen" in z for z in zeilen)
        # Der Zaehler ist am Bestand ausgerichtet: keine Wiederholung von 10-13.
        neu = sorted(e[1] for e in sum((v["neu"] for v in ergebnis.values()), []))
        assert len(neu) == 3 and neu[0] > _prj(13)
        assert {e[2] for v in ergebnis.values() for e in v["neu"]} == {"neu"}

        # Zweiter Lauf: nichts mehr zu tun, nur die AB bleibt gemeldet.
        zweiter = await reparieren(db, anwenden=True, ausgabe=lambda _z: None)
        assert all(not v["aus_bezug"] and not v["neu"] for v in zweiter.values())
        assert zweiter["order_confirmations"]["offen"] == ["AB-X"]
        assert await _nummern(db) == n
    _mit_db(ablauf)


class _Dazwischen:
    """Die Sammlung `purchase_inquiries`, in der ein Endpunkt zwischen Lesen und
    Schreiben des Skripts die Nummer setzt. Motor liefert je Zugriff ein neues
    Collection-Objekt - deshalb ueber die Datenbank statt per Monkeypatch."""

    def __init__(self, db):
        self._db = db

    def __getattr__(self, name):
        return getattr(self._db, name)

    def __getitem__(self, name):
        coll = self._db[name]
        if name != "purchase_inquiries":
            return coll

        class _Coll:
            def __getattr__(self, attr):
                return getattr(coll, attr)

            async def update_one(self, filter_, update, *a, **k):
                await coll.update_one({"id": filter_["id"]},
                                      {"$set": {"project_number": _prj(77)}})
                return await coll.update_one(filter_, update, *a, **k)

        return _Coll()


def test_eine_inzwischen_gesetzte_nummer_wird_nicht_ueberschrieben():
    async def ablauf(db):
        await db.purchase_inquiries.insert_one({"id": "ea", "inquiry_number": "EA-1"})
        ergebnis = await reparieren(_Dazwischen(db), anwenden=True, ausgabe=lambda _z: None)
        doc = await db.purchase_inquiries.find_one({"id": "ea"})
        assert doc["project_number"] == _prj(77)
        assert ergebnis["purchase_inquiries"]["aus_bezug"] == [
            ("EA-1", _prj(77), "inzwischen gesetzt")]
        assert ergebnis["purchase_inquiries"]["neu"] == []
    _mit_db(ablauf)


def test_die_datenbank_der_app_bleibt_wie_sie_war():
    vorher = _state.get_db()

    async def ablauf(db):
        await reparieren(db, anwenden=False, ausgabe=lambda _z: None)
    _mit_db(ablauf)
    assert _state.get_db() is vorher
