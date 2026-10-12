"""
Die Nachproduktion uebernimmt die Projektnummer (2026-10-13, CLAUDE.md 5.3, 5.5, 5.14).

`POST /warehouse/incoming/reorder` legt zu einer Fehlmenge im Wareneingang
eine Unterbestellung `BEST-…-n` an. Bis 2026-10-13 trug sie keine
`project_number` und stand damit ohne Vorgangsstand da. Jetzt uebernimmt sie
die Nummer der Ursprungsbestellung; hat die keine (Altbestand), wird eine
gezogen und an der Ursprungsbestellung bedingt nachgetragen.

Gegen die laufende API (CLAUDE.md 8), Daten ueber `_testdaten`. Der
Altbestand-Fall leert die Nummer direkt in der Datenbank
(`MONGO_URL`/`DB_NAME` wie das Backend).
"""
import os
import re

import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung

MARKE = "TEST_Nachproduktion_Projekt"
FORMAT = re.compile(r"^PRJ-\d{4}-\d{5}$")


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    d = Testdaten(sitzung(), MARKE)
    yield d
    # Die Unterbestellungen sind Entwuerfe und gehen ueber die API (zuletzt
    # gemerkt, also zuerst geloescht); die bestellte Ursprungsbestellung
    # lehnt die API ab, `aufraeumen` nimmt sie samt AB ueber die Datenbank.
    d.aufraeumen()


@pytest.fixture(scope="module")
def db():
    url = os.environ.get("MONGO_URL")
    if not url:
        pytest.skip("MONGO_URL nicht gesetzt - Altbestand laesst sich nicht nachstellen")
    from pymongo import MongoClient

    client = MongoClient(url, serverSelectionTimeoutMS=3000)
    yield client[os.environ.get("DB_NAME", "business_central")]
    client.close()


def _nachproduktion(daten, bestellung) -> dict:
    r = daten.s.post(f"{BASE_URL}/api/warehouse/incoming/reorder", timeout=TIMEOUT, json={
        "order_id": bestellung["id"], "item_index": 0, "reorder_quantity": 500,
        "target_week": 50, "target_year": 2026,
    })
    assert r.status_code == 200, r.text
    neu = r.json()["order"]
    daten.merken(f"/api/purchase-orders/{neu['id']}")
    return neu


def test_nachproduktion_traegt_die_nummer_der_bestellung(daten):
    bestellung = daten.bestellt()["bestellung"]
    nummer = bestellung.get("project_number")
    assert nummer and FORMAT.match(nummer), bestellung.get("project_number")

    neu = _nachproduktion(daten, bestellung)
    assert neu["parent_order_number"] == bestellung["order_number"]
    assert neu["project_number"] == nummer
    gelesen = daten.lesen(f"/api/purchase-orders/{neu['id']}")
    assert gelesen["project_number"] == nummer
    # Die Ursprungsbestellung bleibt unberuehrt.
    assert daten.lesen(f"/api/purchase-orders/{bestellung['id']}")["project_number"] == nummer


@pytest.mark.parametrize("leer", [None, ""])
def test_altbestand_ohne_nummer_bekommt_eine_fuer_beide(daten, db, leer):
    bestellung = daten.bestellt()["bestellung"]
    alt = bestellung.get("project_number")
    if leer is None:
        db.purchase_orders.update_one({"id": bestellung["id"]}, {"$unset": {"project_number": ""}})
    else:
        db.purchase_orders.update_one({"id": bestellung["id"]}, {"$set": {"project_number": ""}})

    neu = _nachproduktion(daten, bestellung)
    nummer = neu.get("project_number")
    assert nummer and FORMAT.match(nummer), nummer
    assert nummer != alt, "eine neue Nummer, nicht die geloeschte"
    ursprung = db.purchase_orders.find_one({"id": bestellung["id"]}, {"_id": 0, "project_number": 1})
    assert ursprung["project_number"] == nummer

    # Eine zweite Nachproduktion zieht keine weitere Nummer.
    zweite = _nachproduktion(daten, bestellung)
    assert zweite["project_number"] == nummer


def test_absage_verbraucht_keine_projektnummer(daten, db):
    """Ungueltiger Positionsindex -> 400, die Ursprungsbestellung bleibt ohne Nummer."""
    bestellung = daten.bestellt()["bestellung"]
    db.purchase_orders.update_one({"id": bestellung["id"]}, {"$unset": {"project_number": ""}})
    r = daten.s.post(f"{BASE_URL}/api/warehouse/incoming/reorder", timeout=TIMEOUT, json={
        "order_id": bestellung["id"], "item_index": 99, "reorder_quantity": 500,
    })
    assert r.status_code == 400, r.text
    ursprung = db.purchase_orders.find_one({"id": bestellung["id"]}, {"_id": 0, "project_number": 1})
    assert not ursprung.get("project_number")
