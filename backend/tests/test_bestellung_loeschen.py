"""
Eine Bestellung ist nur als Entwurf loeschbar (2026-10-12, CLAUDE.md §5.5d).

Bis dahin loeschte `DELETE /purchase-orders/{id}` bedingungslos, auch eine
bestellte Bestellung. Die AB zeigte danach ins Leere, die
Verpackungspositionen verloren ihre Bestellung, und das Angebot blieb
"Bestellt", obwohl nichts mehr bestellt war. Jetzt gilt:

* **Nur `draft` und `pending`** - und nur, solange weder AB noch
  Verpackungspositionen, Lieferschein, Lieferungen im Produktionsplan noch
  Wareneingang an der Bestellung haengen. Sonst 409 mit den Folgebelegen.
* **Eine Quelle einer Sammelbestellung** (`merged_into`) ist nicht loeschbar.
* **Eine Sammelbestellung** gibt beim Loeschen ihre Quellen frei, jede in den
  Status von vor dem Zusammenfuehren (`status_vor_zusammenfuehrung`).

Drei Ebenen: die Meldungsfunktion als reine Funktion, Loeschfilter und
Freigabe gegen eine echte Wegwerf-MongoDB, der Endpunkt gegen die laufende
API. Bestellte Bestellungen raeumt `_testdaten.bestellungen_direkt_entfernen`
ueber die Datenbank ab - ueber die API geht es ja gerade nicht mehr.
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

from routes import purchase  # noqa: E402
from routes.helpers.merging import reserviere_quellen  # noqa: E402


# ---------------------------------------------------------------------------
# Was an der Bestellung selbst haengt - reine Funktion
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("order,erwartet", [
    ({}, []),
    ({"items": [{"quantity": 5000}]}, []),
    ({"items": [{"deliveries": [{"quantity": 100}]}]}, ["Lieferungen im Produktionsplan"]),
    ({"items": [{"delivered_quantity": 100}]}, ["Lieferungen im Produktionsplan"]),
    ({"total_delivered": 100}, ["Lieferungen im Produktionsplan"]),
    ({"items": [{"received_quantity": 100}]}, ["Wareneingang"]),
    ({"items": [{"sent_to_logistics": True}]}, ["Wareneingang"]),
    ({"total_received": 100}, ["Wareneingang"]),
    ({"items": [{"sample_quantity": 10}]}, ["Muster aus dem Wareneingang"]),
    # Leere Werte, wie sie Altbestand und `_sync_item_delivered` hinterlassen.
    ({"items": [{"deliveries": [], "delivered_quantity": None, "received_quantity": 0,
                 "sample_quantity": "", "sent_to_logistics": False}],
      "total_delivered": 0}, []),
])
def test_ware_an_der_bestellung(order, erwartet):
    assert purchase._ware_an_der_bestellung(order) == erwartet


def test_loeschbar_ist_nur_ein_entwurf():
    assert set(purchase.LOESCHBARE_BESTELLSTATUS) == {"draft", "pending"}


# ---------------------------------------------------------------------------
# Gegen eine echte MongoDB
# ---------------------------------------------------------------------------

def _mit_db(ablauf):
    """`ablauf(db)` in einer eigenen Wegwerf-Datenbank, die danach verschwindet."""
    from motor.motor_asyncio import AsyncIOMotorClient

    name = "wawi_bestloesch_" + uuid.uuid4().hex[:8]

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


#: Bestellungen, an denen der Loeschfilter haengen bleiben muss - oder nicht.
_FAELLE = {
    "entwurf": ({"status": "draft", "items": [{"quantity": 1}]}, True),
    "offen": ({"status": "pending"}, True),
    "leere_werte": ({"status": "draft", "total_delivered": 0, "items": [
        {"deliveries": [], "delivered_quantity": None, "received_quantity": 0,
         "sent_to_logistics": False}]}, True),
    "bestellt": ({"status": "ordered"}, False),
    "geliefert": ({"status": "delivered"}, False),
    "storniert": ({"status": "cancelled"}, False),
    "quelle": ({"status": "merged", "merged_into": "BEST-9"}, False),
    "lieferung": ({"status": "draft", "items": [{"quantity": 1},
                                                {"deliveries": [{"quantity": 5}]}]}, False),
    "geliefert_menge": ({"status": "draft", "items": [{"delivered_quantity": 5}]}, False),
    "summe": ({"status": "draft", "total_delivered": 5}, False),
    "eingang": ({"status": "pending", "items": [{"received_quantity": 5}]}, False),
    "eingang_summe": ({"status": "pending", "total_received": 5}, False),
    "muster": ({"status": "draft", "items": [{"sample_quantity": 2}]}, False),
    "logistik": ({"status": "draft", "items": [{"sent_to_logistics": True}]}, False),
}


def test_loeschfilter_und_meldung_sagen_dasselbe():
    """Der Filter des bedingten Loeschens und die Meldung entscheiden gleich.

    Der Filter haelt den Wettlauf mit "Bestellt" und einer Lieferung ab, die
    Meldung sagt, woran es haengt. Laufen beide auseinander, loescht der
    Endpunkt entweder trotz Lieferung oder meldet einen Wettlauf, den es nicht
    gab.
    """
    async def ablauf(db):
        await db.purchase_orders.insert_many(
            [{"id": name, **doc} for name, (doc, _) in _FAELLE.items()])
        return {name: await db.purchase_orders.count_documents(purchase._loeschfilter(name)) == 1
                for name in _FAELLE}

    filter_sagt = _mit_db(ablauf)
    assert filter_sagt == {name: loeschbar for name, (_, loeschbar) in _FAELLE.items()}
    for name, (doc, _) in _FAELLE.items():
        if doc["status"] in purchase.LOESCHBARE_BESTELLSTATUS and not doc.get("merged_into"):
            assert filter_sagt[name] == (not purchase._ware_an_der_bestellung(doc)), name


def test_folgebelege_aus_den_anderen_sammlungen():
    async def ablauf(db):
        await db.order_confirmations.insert_many([
            {"id": "ab1", "purchase_order_id": "po", "confirmation_number": "AB-1"},
            # Eine herrenlose AB des Angebots haengt am Angebot, nicht hier.
            {"id": "ab2", "sales_quote_id": "q", "purchase_order_id": None,
             "confirmation_number": "AB-2"}])
        await db.packing_items.insert_many([{"id": "p1", "purchase_order_id": "po"},
                                            {"id": "p2", "purchase_order_id": "po"}])
        await db.delivery_notes.insert_one({"id": "ls", "purchase_order_id": "po",
                                            "delivery_note_number": "LS-1"})
        voll = await purchase._folgebelege_der_bestellung(
            db, {"id": "po", "sales_quote_id": "q", "items": [{"received_quantity": 3}]})
        leer = await purchase._folgebelege_der_bestellung(
            db, {"id": "andere", "sales_quote_id": "q"})
        return voll, leer

    voll, leer = _mit_db(ablauf)
    assert voll == ["AB AB-1", "2 Verpackungspositionen", "Lieferschein LS-1", "Wareneingang"]
    assert leer == []


def test_zusammenfuehren_merkt_den_status_und_die_freigabe_stellt_ihn_her():
    async def ablauf(db):
        await db.purchase_orders.insert_many([
            {"id": "a", "order_number": "BEST-A", "status": "draft", "merged_into": None},
            {"id": "b", "order_number": "BEST-B", "status": "pending", "merged_into": None},
            # Altbestand ohne gemerkten Status, und eine Quelle eines anderen Sammelbelegs.
            {"id": "c", "order_number": "BEST-C", "status": "merged", "merged_into": "BEST-S"},
            {"id": "d", "order_number": "BEST-D", "status": "merged", "merged_into": "BEST-X"},
        ])
        quellen = await db.purchase_orders.find({"id": {"$in": ["a", "b"]}}).to_list(10)
        vorher = await reserviere_quellen(db.purchase_orders, quellen, "BEST-S",
                                          {"status": {"$nin": ["ordered"]}},
                                          "order_number", "Bestellung")
        reserviert = {d["id"]: d async for d in db.purchase_orders.find({}, {"_id": 0})}
        freigegeben = await purchase._quellen_freigeben(db, {"order_number": "BEST-S"})
        danach = {d["id"]: d async for d in db.purchase_orders.find({}, {"_id": 0})}
        return vorher, reserviert, freigegeben, danach

    vorher, reserviert, freigegeben, danach = _mit_db(ablauf)
    assert [d["status"] for d in vorher] == ["draft", "pending"]
    assert reserviert["a"]["status_vor_zusammenfuehrung"] == "draft"
    assert reserviert["b"]["status_vor_zusammenfuehrung"] == "pending"
    assert reserviert["a"]["merged_into"] == "BEST-S"

    assert sorted(freigegeben) == ["BEST-A", "BEST-B", "BEST-C"]
    assert {k: danach[k]["status"] for k in "abcd"} == {
        "a": "draft", "b": "pending", "c": "draft", "d": "merged"}
    for k in "abc":
        assert danach[k]["merged_into"] is None
        assert "status_vor_zusammenfuehrung" not in danach[k]
    assert danach["d"]["merged_into"] == "BEST-X"


def test_gescheitertes_zusammenfuehren_hinterlaesst_keinen_gemerkten_status():
    async def ablauf(db):
        await db.purchase_orders.insert_many([
            {"id": "a", "order_number": "BEST-A", "status": "draft", "merged_into": None},
            {"id": "b", "order_number": "BEST-B", "status": "ordered", "merged_into": None}])
        quellen = await db.purchase_orders.find({}).to_list(10)
        with pytest.raises(Exception):
            await reserviere_quellen(db.purchase_orders, quellen, "BEST-S",
                                     {"status": {"$nin": ["ordered"]}},
                                     "order_number", "Bestellung")
        return await db.purchase_orders.find_one({"id": "a"}, {"_id": 0})

    # "a" war schon reserviert, als "b" scheiterte - `gib_quellen_frei` nimmt
    # mit der Reservierung auch den gemerkten Status zurueck.
    a = _mit_db(ablauf)
    assert a["status"] == "draft" and a["merged_into"] is None
    assert "status_vor_zusammenfuehrung" not in a


# ---------------------------------------------------------------------------
# Gegen die laufende API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def daten():
    from _testdaten import Testdaten, sitzung

    d = Testdaten(sitzung(), "TEST_BestLoesch")
    yield d
    d.aufraeumen()


def _api():
    from _testdaten import BASE_URL, TIMEOUT
    return BASE_URL, TIMEOUT


def _entwurf(daten, lieferant=None) -> tuple:
    """Freigegebenes Angebot und sein Bestellentwurf."""
    lieferant = lieferant or daten.lieferant()
    angebot = daten.angebot(positionen=[daten.position(
        daten.artikel(), purchase_price_per_1000=80.0,
        supplier_id=lieferant["id"], supplier_name=lieferant["name"])])
    daten.freigeben(angebot["id"])
    return angebot, daten.bestellen(angebot["id"])


def _loeschen(daten, order_id):
    base, timeout = _api()
    return daten.s.delete(f"{base}/api/purchase-orders/{order_id}", timeout=timeout)


def _status(daten, order_id, status):
    base, timeout = _api()
    r = daten.s.put(f"{base}/api/purchase-orders/{order_id}", json={"status": status},
                    timeout=timeout)
    assert r.status_code == 200, r.text


def _gibt_es(daten, order_id) -> bool:
    base, timeout = _api()
    return daten.s.get(f"{base}/api/purchase-orders/{order_id}", timeout=timeout).status_code == 200


def test_entwurf_ist_loeschbar_und_das_angebot_wieder_frei(daten):
    base, timeout = _api()
    angebot, bestellung = _entwurf(daten)

    r = _loeschen(daten, bestellung["id"])
    assert r.status_code == 200, r.text
    assert r.json()["freigegeben"] == []
    assert not _gibt_es(daten, bestellung["id"])

    # Ohne Bestellung ist das Angebot wieder bestellbar.
    assert daten.lesen(f"/api/sales-quotes/{angebot['id']}")["status"] == "approved"
    r = daten.s.post(f"{base}/api/sales-quotes/{angebot['id']}/convert-to-purchase-order",
                     timeout=timeout)
    assert r.status_code == 200, r.text
    daten.merken(f"/api/purchase-orders/{r.json()['order_id']}")


def test_bestellte_bestellung_bleibt(daten):
    angebot, bestellung = _entwurf(daten)
    _status(daten, bestellung["id"], "ordered")

    r = _loeschen(daten, bestellung["id"])
    assert r.status_code == 409, r.text
    assert "'ordered'" in r.json()["detail"]
    assert bestellung["order_number"] in r.json()["detail"]
    assert _gibt_es(daten, bestellung["id"])
    assert daten.lesen(f"/api/sales-quotes/{angebot['id']}")["status"] == "ordered"


def test_zurueck_auf_entwurf_hilft_nicht_gegen_die_ab(daten):
    """`PUT` laesst "Bestellt" zurueck auf "Entwurf" zu - die AB bleibt."""
    base, timeout = _api()
    _, bestellung = _entwurf(daten)
    _status(daten, bestellung["id"], "ordered")
    _status(daten, bestellung["id"], "draft")
    r = daten.s.get(f"{base}/api/order-confirmations",
                    params={"purchase_order_id": bestellung["id"]}, timeout=timeout)
    ab = next(a for a in r.json() if a.get("purchase_order_id") == bestellung["id"])

    r = _loeschen(daten, bestellung["id"])
    assert r.status_code == 409, r.text
    assert f"AB {ab['confirmation_number']}" in r.json()["detail"]
    assert _gibt_es(daten, bestellung["id"])


def test_entwurf_mit_lieferung_bleibt(daten):
    base, timeout = _api()
    _, bestellung = _entwurf(daten)
    r = daten.s.put(
        f"{base}/api/production-plan/{bestellung['id']}/items/0/delivered-quantity",
        json={"delivered_quantity": 1000}, timeout=timeout)
    assert r.status_code == 200, r.text
    assert daten.lesen(f"/api/purchase-orders/{bestellung['id']}")["status"] == "draft"

    r = _loeschen(daten, bestellung["id"])
    assert r.status_code == 409, r.text
    assert "Lieferungen im Produktionsplan" in r.json()["detail"]
    assert _gibt_es(daten, bestellung["id"])


def test_die_ganze_kette_wird_genannt(daten):
    """Bis zur Fracht durchgelaufen, dann per `PUT` zurueck auf Entwurf."""
    kette = daten.lieferkette()
    oid = kette["bestellung"]["id"]
    _status(daten, oid, "draft")

    r = _loeschen(daten, oid)
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    for teil in (f"AB {kette['ab']['confirmation_number']}", "Verpackungsposition",
                 "Lieferungen im Produktionsplan", "Wareneingang"):
        assert teil in detail, detail
    assert _gibt_es(daten, oid)


def _sammelbestellung(daten) -> tuple:
    base, timeout = _api()
    lieferant = daten.lieferant()
    _, a = _entwurf(daten, lieferant)
    _, b = _entwurf(daten, lieferant)
    _status(daten, b["id"], "pending")
    r = daten.s.post(f"{base}/api/purchase-orders/combine", timeout=timeout,
                     json={"order_ids": [a["id"], b["id"]]})
    assert r.status_code == 200, r.text
    sammel = r.json()
    daten.merken(f"/api/purchase-orders/{sammel['id']}")
    return a, b, sammel


def test_sammelbestellung_gibt_ihre_quellen_frei(daten):
    a, b, sammel = _sammelbestellung(daten)

    r = _loeschen(daten, a["id"])
    assert r.status_code == 409, r.text
    assert sammel["order_number"] in r.json()["detail"]

    r = _loeschen(daten, sammel["id"])
    assert r.status_code == 200, r.text
    assert sorted(r.json()["freigegeben"]) == sorted([a["order_number"], b["order_number"]])
    assert not _gibt_es(daten, sammel["id"])

    quelle_a = daten.lesen(f"/api/purchase-orders/{a['id']}")
    quelle_b = daten.lesen(f"/api/purchase-orders/{b['id']}")
    assert (quelle_a["status"], quelle_b["status"]) == ("draft", "pending")
    for quelle in (quelle_a, quelle_b):
        assert quelle["merged_into"] is None
        assert "status_vor_zusammenfuehrung" not in quelle

    # Wieder im Ablauf: loeschbar wie jeder Entwurf.
    assert _loeschen(daten, a["id"]).status_code == 200


def test_bestellte_sammelbestellung_bleibt_samt_quellen(daten):
    a, _, sammel = _sammelbestellung(daten)
    _status(daten, sammel["id"], "ordered")

    assert _loeschen(daten, sammel["id"]).status_code == 409
    assert _loeschen(daten, a["id"]).status_code == 409
    assert daten.lesen(f"/api/purchase-orders/{a['id']}")["merged_into"] == sammel["order_number"]


def test_unbekannte_bestellung_bleibt_404(daten):
    assert _loeschen(daten, f"gibt-es-nicht-{uuid.uuid4().hex}").status_code == 404
