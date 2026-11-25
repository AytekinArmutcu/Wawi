"""Pruefskript `scripts/pruefe_produktgroessen` (seit 2026-11-25, CLAUDE.md §5.10).

Es liest nur: Zahl der Produkte und Artikel, Gesamtgroesse, die groessten
Produkte (`$bsonSize`) und Warnungen ab einer Artikelzahl oder Groesse je
Produkt; ab 12 MB eine eigene Zeile. Exit-Code 1 mit Warnung, sonst 0.

Gegen die Datenbank des Laufs (`MONGO_URL`/`DB_NAME` wie das Backend), mit
eigener Marke; danach entfernt.
"""
import asyncio
import io
import os
import sys
import uuid
from contextlib import redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")

MARKE = "TEST_Produktgroessen"

pytestmark = pytest.mark.skipif(not os.environ.get("MONGO_URL"), reason="MONGO_URL fehlt")


def _skript():
    from scripts import pruefe_produktgroessen
    return pruefe_produktgroessen


def test_zahlen_deutsch():
    s = _skript()
    assert s.zahl(12345) == "12.345"
    assert s.mb(int(8.5 * s.MB)) == "8,50 MB"


def _db():
    from pymongo import MongoClient

    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    return client, client[os.environ.get("DB_NAME", "business_central")]


@pytest.fixture(scope="module")
def db():
    client, datenbank = _db()
    datenbank.articles.delete_many({"testmarke": MARKE})
    yield datenbank
    datenbank.articles.delete_many({"testmarke": MARKE})
    client.close()


def _produkt(name: str, artikel: int, polster: int = 0) -> dict:
    """Ein Produkt mit ``artikel`` Artikeln; ``polster`` Bytes Text machen es
    gross, ohne zehntausende Artikel anzulegen."""
    doc = {"id": str(uuid.uuid4()), "name": name, "testmarke": MARKE, "is_active": True,
           "variants": [{"id": str(uuid.uuid4()), "article_number_7": f"PG{i:05d}",
                         "width": 100 + i} for i in range(artikel)]}
    if polster:
        doc["article_text"] = "x" * polster
    return doc


def _lauf(argv):
    """Das Skript wie von der Kommandozeile: (Exit-Code, Ausgabe)."""
    puffer = io.StringIO()
    with redirect_stdout(puffer):
        code = asyncio.run(_skript().main(argv))
    return code, puffer.getvalue()


def _bestand(db):
    return sorted((d for d in db.articles.find({}, {"_id": 0})), key=lambda d: str(d.get("id")))


def test_nennt_ein_grosses_produkt_und_warnt(db):
    gross = _produkt(f"{MARKE} gross {uuid.uuid4().hex[:6]}", 300)
    klein = _produkt(f"{MARKE} klein {uuid.uuid4().hex[:6]}", 3)
    db.articles.insert_many([gross, klein])
    try:
        vorher = _bestand(db)
        code, text = _lauf(["--warn-artikel", "250"])
        assert code == 1, text
        assert "Produkte: " in text and "Artikel: " in text and "Gesamtgroesse: " in text
        assert "groessten Produkte" in text
        warnungen = [z for z in text.splitlines() if z.strip().startswith("! ")]
        warnzeile = next(z for z in warnungen if gross["name"] in z)
        assert gross["id"] in warnzeile and "300 Artikel" in warnzeile
        assert not any(klein["name"] in z for z in warnungen)
        assert "Einordnung:" in text and "25.000" in text
        # Liest nur: nichts geaendert.
        assert _bestand(db) == vorher
    finally:
        db.articles.delete_many({"id": {"$in": [gross["id"], klein["id"]]}})


def test_ohne_warnung_exit_null(db):
    from scripts.pruefe_produktgroessen import GRENZE_NAH_MB, MB

    # Liegt in der Datenbank schon ein Produkt ueber 12 MB, warnt das Skript
    # zu Recht immer - dann sagt dieser Fall nichts.
    nah = list(db.articles.aggregate([
        {"$project": {"b": {"$bsonSize": "$$ROOT"}}},
        {"$match": {"b": {"$gte": GRENZE_NAH_MB * MB}}}, {"$limit": 1}]))
    if nah:
        pytest.skip("In der Datenbank liegt schon ein Produkt ueber 12 MB")
    vorher = _bestand(db)
    code, text = _lauf(["--warn-artikel", "100000000", "--warn-mb", "15"])
    assert code == 0, text
    assert "Warnungen (ab 100.000.000 Artikeln oder 15,00 MB je Produkt): 0" in text
    assert not any(z.strip().startswith("!") for z in text.splitlines())
    assert _bestand(db) == vorher


def test_nahe_an_der_grenze_eigene_zeile(db):
    from scripts.pruefe_produktgroessen import MB

    nah = _produkt(f"{MARKE} nah {uuid.uuid4().hex[:6]}", 5, polster=int(12.3 * MB))
    db.articles.insert_one(nah)
    try:
        # Auch wenn die normalen Schwellen hoeher liegen: ab 12 MB warnt es.
        code, text = _lauf(["--warn-artikel", "100000000", "--warn-mb", "15"])
        assert code == 1, text
        zeile = next(z for z in text.splitlines() if z.strip().startswith("!!"))
        assert nah["id"] in zeile and "nahe an der Grenze von 16 MB je Datensatz" in zeile
        assert "12,3" in zeile
    finally:
        db.articles.delete_one({"id": nah["id"]})
