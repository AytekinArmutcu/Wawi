"""Der Nettobetrag einer Bestellung kommt aus einer Stelle (CLAUDE.md 5.5, 5.5g).

``purchase_orders.total_amount`` ist der Nettobetrag: Positionsbetraege
(``total_price``, Menge × EK je 1.000) plus Klischee mit Faktor. Bis
2026-10-21 rechnete jeder Erzeuger selbst, und die Nachproduktion aus dem
Wareneingang wich ab: ``total_price`` aus ``unit_price`` (VK je Stueck),
``total_amount`` ohne Klischee.

Teil 1 sind Sucher und Unit-Tests, Teil 2 die Reparatur gegen eine
Wegwerf-MongoDB (`MONGO_URL`), Teil 3 der Weg durch die API:
Wareneingang mit Fehlmenge -> Nachproduktion.
"""
import ast
import asyncio
import os
import re
import sys
import uuid
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from utils.pricing import bestellposition_betrag, bestellsumme  # noqa: E402

#: Jede Stelle, die ``total_amount`` einer Bestellung schreibt oder ergaenzt.
ERZEUGER = {
    ("sales.py", "convert_quote_to_purchase_order"),
    ("purchase.py", "get_purchase_orders"),
    ("purchase.py", "update_purchase_order"),
    ("purchase.py", "quick_create_purchase_order"),
    ("purchase.py", "combine_purchase_orders"),
    ("purchase.py", "convert_purchase_inquiry_to_order"),
    ("warehouse.py", "create_reorder"),
}

#: Summen ueber ``total_price``, die **keine** Bestellung sind: das
#: Schatten-Angebot der Schnellanlage (VK, Steuer des Kunden).
KEINE_BESTELLSUMME = ("q_subtotal",)

EIGENE_FORMEL = re.compile(r"sum\(.*total_price")


def _funktionen():
    for datei in sorted((BACKEND / "routes").rglob("*.py")):
        quelle = datei.read_text(encoding="utf-8")
        for knoten in ast.walk(ast.parse(quelle)):
            if isinstance(knoten, (ast.FunctionDef, ast.AsyncFunctionDef)):
                yield datei.name, knoten.name, ast.get_source_segment(quelle, knoten) or ""


def test_jeder_erzeuger_ruft_bestellsumme_und_rechnet_nicht_selbst():
    gefunden = {}
    for datei, name, code in _funktionen():
        if (datei, name) in ERZEUGER:
            gefunden[(datei, name)] = code
    assert set(gefunden) == ERZEUGER, ERZEUGER - set(gefunden)
    fehler = []
    for (datei, name), code in sorted(gefunden.items()):
        if "bestellsumme(" not in code:
            fehler.append(f"{datei}:{name} ruft bestellsumme nicht")
        for zeile in code.splitlines():
            if zeile.lstrip().startswith("#"):
                continue
            if EIGENE_FORMEL.search(zeile) and not zeile.lstrip().startswith(KEINE_BESTELLSUMME):
                fehler.append(f"{datei}:{name}: {zeile.strip()[:90]}")
    assert not fehler, "\n".join(fehler)


def test_kein_neuer_erzeuger_ohne_eintrag():
    """Wer eine Bestellung anlegt, steht in ERZEUGER - sonst prueft der Sucher
    ihn nicht."""
    neue = {(datei, name) for datei, name, code in _funktionen()
            if "purchase_orders.insert_one" in code} - ERZEUGER
    assert not neue, neue


def test_nachproduktion_rechnet_mit_dem_ek():
    code = dict(((d, n), c) for d, n, c in _funktionen())[("warehouse.py", "create_reorder")]
    assert 'original_item.get("purchase_price_per_1000")' in code
    assert 'get("unit_price"' not in code


def test_bestellposition_betrag():
    assert bestellposition_betrag(1000, 80) == 80.0
    assert bestellposition_betrag(12345, 13.7) == 169.13
    assert bestellposition_betrag(5000, None) == 0.0
    assert bestellposition_betrag("x", 80) == 0.0


def test_bestellsumme_mit_klischee_und_faktor():
    items = [{"total_price": 80.0, "cliche_costs": 20, "color_count": "2"},
             {"total_price": 10.004}]
    assert bestellsumme(items) == 110.0
    assert bestellsumme(items, {"2": 3}) == 150.0


# ---------------------------------------------------------------------------
# Teil 2: die Reparatur
# ---------------------------------------------------------------------------

def _mit_db(ablauf):
    """`ablauf(db)` in einer eigenen Wegwerf-Datenbank, die danach verschwindet."""
    from motor.motor_asyncio import AsyncIOMotorClient

    name = "wawi_bestellsummen_" + uuid.uuid4().hex[:8]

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


def _pos(**felder):
    pos = {"position_number": 1, "quantity": 1000, "purchase_price_per_1000": 80.0,
           "unit_price": 0.12, "total_price": 80.0}
    pos.update(felder)
    return pos


async def _bestand(db):
    await db.product_settings.insert_one({"color_count_options": [
        {"value": "2", "label": "2 Farben", "cliche_multiplier": 2}]})
    await db.purchase_orders.insert_many([
        # Ursprung und seine Nachproduktion von vor dem Fix: VK statt EK,
        # Summe ohne Klischee (Klischee 15 € mit Faktor 2).
        {"id": "o1", "order_number": "BEST-1", "items": [_pos(quantity=5000, total_price=400.0)],
         "total_amount": 400.0},
        {"id": "o1-1", "order_number": "BEST-1-1", "parent_order_number": "BEST-1",
         "items": [_pos(total_price=120.0, cliche_costs=15, color_count="2")],
         "total_amount": 120.0},
        # Nachproduktion ohne EK: nur melden, Summe aus dem, was steht.
        {"id": "o1-2", "order_number": "BEST-1-2", "parent_order_number": "BEST-1",
         "items": [_pos(purchase_price_per_1000=None, total_price=120.0)],
         "total_amount": 120.0},
        # Neue Nachproduktion mit Kennzeichen, schon richtig.
        {"id": "o1-3", "order_number": "BEST-1-3", "parent_order_number": "BEST-1",
         "source": "reorder_from_incoming", "items": [_pos()], "total_amount": 80.0},
        # Teilbestellungen je Lieferant: die Basisnummer ist keine Bestellung.
        # Ihr Positionsbetrag bleibt, auch wenn er nicht EK × Menge ist.
        {"id": "t1", "order_number": "BEST-2-1", "parent_order_number": "BEST-2",
         "items": [_pos(total_price=99.0)], "total_amount": 99.0},
        # PUT nur mit total_amount: die Summe weicht von den Positionen ab.
        {"id": "p1", "order_number": "BEST-3", "items": [_pos()], "total_amount": 1.0},
        # Rundung ist keine Abweichung.
        {"id": "r1", "order_number": "BEST-4", "items": [_pos(total_price=80.001)],
         "total_amount": 80.0},
    ])


async def _zustand(db):
    return {d["id"]: (d["total_amount"], [it.get("total_price") for it in d["items"]])
            async for d in db.purchase_orders.find({}, {"_id": 0})}


def test_reparatur_der_bestellsummen():
    from scripts.repair_bestellsummen import reparieren

    async def ablauf(db):
        await _bestand(db)
        vorher = await _zustand(db)
        probe = await reparieren(db, ausgabe=lambda *_: None)
        nach_probe = await _zustand(db)
        echt = await reparieren(db, anwenden=True, ausgabe=lambda *_: None)
        nachher = await _zustand(db)
        zweiter = await reparieren(db, anwenden=True, ausgabe=lambda *_: None)
        return vorher, probe, nach_probe, echt, nachher, zweiter

    vorher, probe, nach_probe, echt, nachher, zweiter = _mit_db(ablauf)

    assert nach_probe == vorher, "der Probelauf hat geschrieben"
    assert probe == echt
    assert nachher == {
        "o1": (400.0, [400.0]),
        "o1-1": (110.0, [80.0]),          # 80 € EK + 15 € Klischee × 2
        "o1-2": (120.0, [120.0]),         # ohne EK unveraendert
        "o1-3": (80.0, [80.0]),
        "t1": (99.0, [99.0]),
        "p1": (80.0, [80.0]),
        "r1": (80.0, [80.001]),
    }
    assert echt["positionen"] == [("BEST-1-1", 1, 120.0, 80.0)]
    assert sorted(echt["summen"]) == [("BEST-1-1", 120.0, 110.0), ("BEST-3", 1.0, 80.0)]
    assert echt["pruefen"] == [("BEST-1-2", 1, "kein Einkaufspreis")]
    # Idempotent: der zweite Lauf aendert nichts mehr, meldet aber weiter.
    assert zweiter["positionen"] == [] and zweiter["summen"] == []
    assert zweiter["pruefen"] == echt["pruefen"]


def test_teilbestellung_ist_keine_nachproduktion():
    from scripts.repair_bestellsummen import ist_nachproduktion
    nummern = {"BEST-1", "BEST-2-1"}
    assert ist_nachproduktion({"order_number": "BEST-1-1", "parent_order_number": "BEST-1"}, nummern)
    assert not ist_nachproduktion({"order_number": "BEST-2-1", "parent_order_number": "BEST-2"}, nummern)
    assert ist_nachproduktion({"order_number": "X", "source": "reorder_from_incoming"}, nummern)
    assert not ist_nachproduktion({"order_number": "BEST-9"}, nummern)


# ---------------------------------------------------------------------------
# Teil 3: Wareneingang mit Fehlmenge -> Nachproduktion
# ---------------------------------------------------------------------------

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL nicht gesetzt")
TIMEOUT = 30


@pytest.fixture(scope="module")
def daten():
    from tests._testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_Bestellsumme")
    yield d
    d.aufraeumen()


@api
def test_api_nachproduktion_rechnet_mit_ek_und_klischee(daten):
    lieferant = daten.lieferant()
    position = daten.position(daten.artikel(), quantity=5000, price_per_1000=120.0,
                              purchase_price_per_1000=80.0, cliche_costs=20.0, color_count=None,
                              supplier_id=lieferant["id"], supplier_name=lieferant["name"])
    bestellung = daten.bestellt(positionen=[position])["bestellung"]
    oid = bestellung["id"]
    assert bestellung["total_amount"] == bestellsumme(bestellung["items"]) == 420.0

    # Wareneingang mit Fehlmenge: 4.000 statt 5.000 (ausserhalb der Toleranz).
    for r in (
        daten.s.put(f"{BASE_URL}/api/production-plan/{oid}/items/0/delivered-quantity",
                    json={"delivered_quantity": 4000}, timeout=TIMEOUT),
        daten.s.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT,
                    json={"items": [{"order_id": oid, "item_index": 0, "delivered_quantity": 4000}]}),
    ):
        assert r.status_code == 200, r.text

    r = daten.s.post(f"{BASE_URL}/api/warehouse/incoming/reorder", timeout=TIMEOUT, json={
        "order_id": oid, "item_index": 0, "reorder_quantity": 1000,
        "target_week": 50, "target_year": 2026})
    assert r.status_code == 200, r.text
    neu = r.json()["order"]
    daten.merken(f"/api/purchase-orders/{neu['id']}")

    pos = neu["items"][0]
    assert pos["total_price"] == 80.0, "EK × Menge, nicht VK je Stück (120)"
    assert neu["total_amount"] == bestellsumme(neu["items"]) == 100.0   # 80 + Klischee 20
    assert neu["source"] == "reorder_from_incoming"
    gelesen = daten.lesen(f"/api/purchase-orders/{neu['id']}")
    assert gelesen["total_amount"] == gelesen["net_total"] == 100.0
