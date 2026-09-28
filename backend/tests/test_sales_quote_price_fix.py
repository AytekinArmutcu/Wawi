"""
Angebot lesen: price_per_1000 nachtragen und Summen neu rechnen.

GET /api/sales-quotes/{id} traegt bei Altangeboten `price_per_1000` aus
`unit_price * 1000` nach, rechnet Netto, Steuer und Brutto neu und speichert
beides (routes/sales.py, get_sales_quote).

Bis 2026-09-28 las die Datei ANG-2026-00002/-00004 der Emergent-Sandbox. Ein
Altangebot ohne price_per_1000 laesst sich ueber die API nicht mehr anlegen -
`build_quote_item` setzt das Feld immer. Der Test macht deshalb ein eigenes
Angebot direkt in der Datenbank zum Altangebot, gefiltert ueber seine ID.
"""
import os

import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_Preisnachtrag")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def db():
    pymongo = pytest.importorskip("pymongo")
    url = os.environ.get("MONGO_URL")
    if not url:
        pytest.skip("MONGO_URL fehlt - Altangebot laesst sich nicht nachstellen")
    client = pymongo.MongoClient(url, serverSelectionTimeoutMS=3000)
    try:
        client.admin.command("ping")
    except Exception as exc:  # pragma: no cover - lokal ohne Datenbankzugang
        pytest.skip(f"Datenbank nicht erreichbar: {exc}")
    yield client[os.environ.get("DB_NAME", "business_central")]
    client.close()


@pytest.fixture(scope="module")
def altangebot(daten, db):
    """Zwei Positionen, danach ohne price_per_1000 und ohne Summen."""
    artikel = daten.artikel()
    angebot = daten.angebot(positionen=[
        daten.position(artikel, position_number=1, quantity=5000, price_per_1000=120.0),
        daten.position(artikel, position_number=2, quantity=2000, price_per_1000=85.5),
    ])
    treffer = db.sales_quotes.update_one(
        {"id": angebot["id"]},
        {"$set": {"items.$[].price_per_1000": None, "subtotal": 0,
                  "tax_amount": 0, "total_amount": 0}})
    assert treffer.modified_count == 1
    return angebot


def test_price_per_1000_wird_nachgetragen(daten, altangebot):
    items = daten.lesen(f"/api/sales-quotes/{altangebot['id']}")["items"]
    assert [i["price_per_1000"] for i in items] == [pytest.approx(120.0), pytest.approx(85.5)]
    for i in items:
        assert i["price_per_1000"] == pytest.approx(i["unit_price"] * 1000, abs=0.01)


def test_summen_werden_neu_gerechnet(daten, altangebot):
    angebot = daten.lesen(f"/api/sales-quotes/{altangebot['id']}")
    netto = sum(i["total_price"] for i in angebot["items"])
    assert netto == pytest.approx(600.0 + 171.0)
    assert angebot["subtotal"] == pytest.approx(netto, abs=0.01)
    assert angebot["tax_amount"] == pytest.approx(round(netto * 0.19, 2), abs=0.01)
    assert angebot["total_amount"] == pytest.approx(angebot["subtotal"] + angebot["tax_amount"], abs=0.01)


def test_nachtrag_wird_gespeichert(daten, altangebot, db):
    daten.lesen(f"/api/sales-quotes/{altangebot['id']}")
    dok = db.sales_quotes.find_one({"id": altangebot["id"]}, {"_id": 0, "items": 1, "subtotal": 1})
    assert [i["price_per_1000"] for i in dok["items"]] == [pytest.approx(120.0), pytest.approx(85.5)]
    assert dok["subtotal"] == pytest.approx(771.0)


def test_liste_zeigt_summen(daten, altangebot):
    daten.lesen(f"/api/sales-quotes/{altangebot['id']}")
    r = daten.s.get(f"{BASE_URL}/api/sales-quotes", params={"q": altangebot["quote_number"]},
                    timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    eintrag = next(q for q in r.json() if q["id"] == altangebot["id"])
    assert eintrag["subtotal"] > 0 and eintrag["total_amount"] > 0
