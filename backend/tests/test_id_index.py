"""
Index auf `id` (seit 2026-11-24, CLAUDE.md 7).

Jeder Datensatz traegt ein eigenes `id`-Feld (UUID-Text, CLAUDE.md 6), und
gelesen wird fast ueberall darueber: `find_one({"id": …})`, `{"id": {"$in":
…}}`. Einen Index darauf gab es in keiner Sammlung - jeder Zugriff las die
ganze Sammlung. `server.startup_event` legt ihn jetzt ueber
`helpers/indizes.id_indizes_anlegen` an, **nicht eindeutig**: ein
eindeutiger Index scheiterte an Altbestand mit Dubletten.

Drei Teile: ein Sucher, der die Liste gegen den Code haelt, die Funktion gegen
eine Wegwerf-Datenbank und der Index nach dem Start des Backends.
"""
import ast
import asyncio
import os
import sys
import uuid
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")

from routes.helpers.indizes import (  # noqa: E402
    FELD_INDIZES, ID_INDEX_SAMMLUNGEN, feld_indizes_anlegen, id_indizes_anlegen,
)

BACKEND = Path(__file__).resolve().parents[1]

#: Sammlungen, die ueber `id` gelesen werden und bewusst keinen Index
#: bekommen: ein einziges Dokument oder eine Handvoll Eintraege aus den
#: Einstellungen.
OHNE_ID_INDEX = {
    "company_settings",   # ein Dokument
    "product_settings",   # ein Dokument
    "demo_seed",          # ein Dokument (Marke des Demobestands, CLAUDE.md 5.16)
    "product_templates", "field_library", "note_templates", "email_attachments",
    # Ordner: je Nutzer eine Handvoll
    "sales_folders", "quote_folders", "confirmation_folders", "purchase_folders",
    "order_folders",
}


def _zugriffe_ueber_id(wurzel: Path = BACKEND) -> Counter:
    """`db.<sammlung>.<methode>({"id": …})` in routes/, services/, utils/."""
    zaehler = Counter()
    for verzeichnis in ("routes", "services", "utils"):
        for datei in sorted((wurzel / verzeichnis).rglob("*.py")):
            for knoten in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))):
                if not (isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Attribute)
                        and isinstance(knoten.func.value, ast.Attribute)
                        and isinstance(knoten.func.value.value, ast.Name)
                        and knoten.func.value.value.id == "db" and knoten.args
                        and isinstance(knoten.args[0], ast.Dict)):
                    continue
                if any(isinstance(k, ast.Constant) and k.value == "id"
                       for k in knoten.args[0].keys):
                    zaehler[knoten.func.value.attr] += 1
    return zaehler


def test_jede_sammlung_mit_id_zugriff_hat_ihren_index():
    fehlt = sorted(set(_zugriffe_ueber_id()) - set(ID_INDEX_SAMMLUNGEN) - OHNE_ID_INDEX)
    assert not fehlt, ("Ueber `id` gelesen, aber ohne Index - in "
                       "`helpers/indizes.ID_INDEX_SAMMLUNGEN` eintragen oder in "
                       f"OHNE_ID_INDEX begruenden: {fehlt}")


def test_liste_ohne_doppelte_und_ohne_ausnahmen():
    assert len(ID_INDEX_SAMMLUNGEN) == len(set(ID_INDEX_SAMMLUNGEN))
    assert not set(ID_INDEX_SAMMLUNGEN) & OHNE_ID_INDEX
    for pflicht in ("customers", "suppliers", "articles", "sales_quotes",
                    "purchase_orders", "invoices", "packing_items"):
        assert pflicht in ID_INDEX_SAMMLUNGEN


def test_der_sucher_sieht_zugriffe(tmp_path):
    (tmp_path / "routes").mkdir()
    (tmp_path / "services").mkdir()
    (tmp_path / "utils").mkdir()
    (tmp_path / "routes" / "a.py").write_text('''
async def f(db, i):
    await db.kunden.find_one({"id": i})
    await db.kunden.update_one(
        {"id": i, "x": 1}, {"$set": {}})
    await db.belege.find({"id": {"$in": [i]}}).to_list(10)
    await db.andere.find_one({"customer_id": i})
''', encoding="utf-8")
    assert _zugriffe_ueber_id(tmp_path) == Counter({"kunden": 2, "belege": 1})


# ---------------------------------------------------------------------------
# Die Funktion gegen eine Wegwerf-Datenbank
# ---------------------------------------------------------------------------

braucht_mongo = pytest.mark.skipif(not os.environ.get("MONGO_URL"), reason="MONGO_URL fehlt")


def _id_index(info: dict):
    return [name for name, idx in info.items() if idx.get("key") == [("id", 1)]]


@braucht_mongo
def test_anlegen_ist_idempotent_und_vertraegt_dubletten():
    from motor.motor_asyncio import AsyncIOMotorClient

    name = "wawi_idindex_" + uuid.uuid4().hex[:8]
    warnungen = []

    class Protokoll:
        def warning(self, text, *args):
            warnungen.append(text % args if args else text)

    async def lauf():
        client = AsyncIOMotorClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=4000)
        try:
            try:
                await client.admin.command("ping")
            except Exception as exc:  # pragma: no cover
                pytest.skip(f"Keine MongoDB erreichbar: {exc}")
            db = client[name]
            try:
                # Altbestand mit einer Dublette: der Index entsteht trotzdem.
                await db.customers.insert_many([{"id": "k1"}, {"id": "k1"}, {"id": "k2"}])
                erster = await id_indizes_anlegen(db, Protokoll())
                zweiter = await id_indizes_anlegen(db, Protokoll())
                info = await db.customers.index_information()
                je_sammlung = {s: _id_index(await db[s].index_information())
                               for s in ID_INDEX_SAMMLUNGEN}
                plan = await db.customers.find({"id": "k2"}).explain()
                return erster, zweiter, info, je_sammlung, plan
            finally:
                await client.drop_database(name)
        finally:
            client.close()

    erster, zweiter, info, je_sammlung, plan = asyncio.run(lauf())
    assert not warnungen, warnungen
    assert erster == zweiter == len(ID_INDEX_SAMMLUNGEN)
    assert info["customers_id"]["key"] == [("id", 1)]
    assert not info["customers_id"].get("unique")
    assert all(je_sammlung[s] == [f"{s}_id"] for s in ID_INDEX_SAMMLUNGEN), je_sammlung
    gewinner = plan["queryPlanner"]["winningPlan"]
    assert "IXSCAN" in str(gewinner), gewinner


def test_ein_fehler_ist_nur_eine_warnung():
    """Eine Sammlung, die sich nicht indizieren laesst, haelt den Start nicht
    an - die uebrigen bekommen ihren Index trotzdem."""
    warnungen = []

    class Protokoll:
        def warning(self, text, *args):
            warnungen.append(text % args if args else text)

    class Sammlung:
        def __init__(self, name):
            self.name = name

        async def create_index(self, *args, **kwargs):
            if self.name == "customers":
                raise RuntimeError("not authorized")
            return kwargs.get("name")

    class Db:
        def __getitem__(self, name):
            return Sammlung(name)

    angelegt = asyncio.run(id_indizes_anlegen(Db(), Protokoll()))
    assert angelegt == len(ID_INDEX_SAMMLUNGEN) - 1
    assert len(warnungen) == 1 and "customers" in warnungen[0], warnungen


# ---------------------------------------------------------------------------
# Weitere Indizes: Artikel-ID und Artikelnummer (seit 2026-11-24, §5.10)
# ---------------------------------------------------------------------------

def test_feld_indizes_liste():
    """Die Artikel stecken im Produkt (`variants[]`); gesucht wird ueber ihre
    ID und ihre Nummer. Die Liste haelt genau diese zwei fest, benannt und
    ohne Dubletten."""
    assert FELD_INDIZES == (
        ("articles", "variants.id", "articles_variants_id"),
        ("articles", "variants.article_number_7", "articles_variants_article_number_7"),
    )
    namen = [name for _, _, name in FELD_INDIZES]
    assert len(namen) == len(set(namen))
    assert not set(namen) & {f"{s}_id" for s in ID_INDEX_SAMMLUNGEN}


def test_der_start_legt_die_feld_indizes_an():
    quelle = (BACKEND / "server.py").read_text(encoding="utf-8")
    assert "await feld_indizes_anlegen(db, logger)" in quelle


def test_feld_indizes_ein_fehler_ist_nur_eine_warnung():
    warnungen = []

    class Protokoll:
        def warning(self, text, *args):
            warnungen.append(text % args if args else text)

    class Sammlung:
        async def create_index(self, feld, name=None):
            if feld == "variants.id":
                raise RuntimeError("not authorized")
            return name

    class Db:
        def __getitem__(self, name):
            return Sammlung()

    assert asyncio.run(feld_indizes_anlegen(Db(), Protokoll())) == len(FELD_INDIZES) - 1
    assert len(warnungen) == 1 and "articles_variants_id" in warnungen[0], warnungen


@braucht_mongo
def test_feld_indizes_idempotent_und_mit_altbestand():
    from motor.motor_asyncio import AsyncIOMotorClient

    name = "wawi_feldindex_" + uuid.uuid4().hex[:8]
    warnungen = []

    class Protokoll:
        def warning(self, text, *args):
            warnungen.append(text % args if args else text)

    async def lauf():
        client = AsyncIOMotorClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=4000)
        try:
            try:
                await client.admin.command("ping")
            except Exception as exc:  # pragma: no cover
                pytest.skip(f"Keine MongoDB erreichbar: {exc}")
            db = client[name]
            try:
                # Altbestand: dieselbe Nummer zweimal, eine ohne, ein Produkt
                # ohne Artikel - nicht eindeutig, der Index entsteht trotzdem.
                await db.articles.insert_many([
                    {"id": "p1", "variants": [{"id": "v1", "article_number_7": "1"},
                                              {"id": "v2", "article_number_7": None}]},
                    {"id": "p2", "variants": [{"id": "v3", "article_number_7": "1"}]},
                    {"id": "p3"},
                ])
                erster = await feld_indizes_anlegen(db, Protokoll())
                zweiter = await feld_indizes_anlegen(db, Protokoll())
                info = await db.articles.index_information()
                plaene = [
                    (await db.articles.find({"variants.id": "v3"}).explain())
                    ["queryPlanner"]["winningPlan"],
                    (await db.articles.find({"variants.article_number_7": "1"}).explain())
                    ["queryPlanner"]["winningPlan"],
                ]
                return erster, zweiter, info, plaene
            finally:
                await client.drop_database(name)
        finally:
            client.close()

    erster, zweiter, info, plaene = asyncio.run(lauf())
    assert not warnungen, warnungen
    assert erster == zweiter == len(FELD_INDIZES)
    for _, feld, index_name in FELD_INDIZES:
        assert info[index_name]["key"] == [(feld, 1)]
        assert not info[index_name].get("unique")
    for plan in plaene:
        assert "IXSCAN" in str(plan), plan


# ---------------------------------------------------------------------------
# Nach dem Start des Backends
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not os.environ.get("MONGO_URL") or not os.environ.get("REACT_APP_BACKEND_URL"),
                    reason="MONGO_URL oder REACT_APP_BACKEND_URL fehlt")
def test_index_auf_customers_id_nach_dem_start():
    from pymongo import MongoClient

    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    try:
        db = client[os.environ.get("DB_NAME", "business_central")]
        assert _id_index(db.customers.index_information()) == ["customers_id"]
        assert _id_index(db.suppliers.index_information()) == ["suppliers_id"]
    finally:
        client.close()
