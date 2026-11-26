"""
Sammelbestellung: jede Position bekommt ihren Kunden (seit 2026-11-26, CLAUDE.md 5.1c).

Eine Sammelbestellung buendelt Bestellungen mehrerer Kunden beim selben
Lieferanten; ihr Kopf traegt Kunde, Angebot und Projekt der **ersten** Quelle.
Bis 2026-11-26 lasen Wareneingang, "an die Logistik geben", Muster,
Abweichungs-Mail und Nachproduktion daraus - die Ware aller Kunden lief unter
dem ersten Kunden, mit dessen Etiketten und KW-Wunsch, und eine
Lager-Nachbestellung kam nie im Lagerbestand an.

Heute liefert `helpers/sammelbestellung.quelle_der_bestellposition` je
Position Kunde, Angebot und Projekt ihrer Quellbestellung. Eine Fracht mit
Ware mehrerer Kunden wird **nicht** abgelehnt, sie traegt den Hinweis
``mixed_customers`` (gespeichert und in der Antwort).

Die Abweichungs-Mail wird hier nie verschickt: geprueft wird die
Empfaengerpruefung als Funktion und der Endpunkt per Sucher.
"""
import asyncio
import os
import sys
import uuid
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
TIMEOUT = 60
api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
_LAUF = uuid.uuid4().hex[:6]


# ---------------------------------------------------------------------------
# Ohne API
# ---------------------------------------------------------------------------

class _Sammlung:
    def __init__(self, docs):
        self.docs = docs

    async def find_one(self, f, p=None):
        return next((dict(d) for d in self.docs if all(d.get(k) == v for k, v in f.items())), None)


def _quelle(order, item, bestellungen):
    from routes.helpers.sammelbestellung import quelle_der_bestellposition
    db = type("DB", (), {"purchase_orders": _Sammlung(bestellungen)})()
    return asyncio.run(quelle_der_bestellposition(db, order, item))


SAMMEL = {"id": "s", "merged_from": ["B-1", "B-2"], "customer_id": "ka", "customer_name": "A, B",
          "sales_quote_id": "qa", "project_number": "P-A"}


def test_quelle_aus_der_quellbestellung():
    q = _quelle(SAMMEL, {"source_order_number": "B-2", "source_customer_id": "kb"},
                [{"order_number": "B-2", "customer_id": "kb", "customer_name": "B",
                  "sales_quote_id": "qb", "project_number": "P-B"}])
    assert (q["customer_id"], q["customer_name"], q["quote_id"], q["project_number"]) == \
        ("kb", "B", "qb", "P-B")


def test_ohne_quellbestellung_der_kunde_der_position():
    q = _quelle(SAMMEL, {"source_order_number": "B-2", "source_customer_id": "kb",
                         "source_customer_name": "B"}, [])
    assert (q["customer_id"], q["customer_name"], q["quote_id"]) == ("kb", "B", None)


def test_ohne_sammelbestellung_der_kopf():
    order = {**SAMMEL, "merged_from": None}
    q = _quelle(order, {"source_order_number": "B-2"}, [])
    assert (q["customer_id"], q["quote_id"]) == ("ka", "qa")
    q = _quelle(SAMMEL, {}, [])
    assert q["customer_id"] == "ka"


def test_abweichungs_mail_prueft_den_kunden_der_position():
    """Sucher: die Empfaengerpruefung der Abweichungs-Mail und ihr Protokoll
    nehmen den Kunden der Position, nicht den des Kopfes."""
    quelle = (BACKEND / "routes" / "warehouse.py").read_text(encoding="utf-8")
    rumpf = quelle.split("async def send_deviation_email")[1].split("\n@router")[0]
    assert "quelle_der_bestellposition(" in rumpf
    assert "kunden_ids=(kunde_der_position,)" in rumpf
    assert "kunde_id=kunde_der_position" in rumpf
    assert 'kunden_ids=(order.get("customer_id"),)' not in rumpf


# ---------------------------------------------------------------------------
# Gegen die laufende API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def daten():
    from _testdaten import Testdaten, direkt_entfernen, sitzung
    d = Testdaten(sitzung(), f"TEST_SammelKunde_{_LAUF}")
    d.rechnungen, d.muster = [], []
    yield d
    for mid in d.muster:
        for _ in range(2):  # Muster: erst aufbrauchen, dann loeschen (CLAUDE.md 5.5b)
            d.s.delete(f"{BASE_URL}/api/samples/{mid}", timeout=TIMEOUT)
    direkt_entfernen("invoices", d.rechnungen)
    d.aufraeumen()


def _ok(r, codes=(200, 201)):
    assert r.status_code in codes, f"{r.status_code} {r.text[:400]}"
    return r.json()


def _angebot(daten, kunde, lieferant, vk, laufzettel=None):
    pos = [daten.position(daten.artikel(), quantity=10000, price_per_1000=vk,
                          purchase_price_per_1000=10.0, supplier_id=lieferant["id"],
                          supplier_name=lieferant["name"])]
    angebot = daten.angebot(kunde=kunde, positionen=pos)
    daten.freigeben(angebot["id"])
    if laufzettel is not None:
        daten._anlegen("/api/running-sheets", {"quote_id": angebot["id"],
                                               "customer_name": kunde.get("company"), **laufzettel})
    antwort = _ok(daten.s.post(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/convert-to-purchase-order",
                               timeout=TIMEOUT))
    oid = antwort["order_id"]
    daten.merken(f"/api/purchase-orders/{oid}")
    return daten.lesen(f"/api/sales-quotes/{angebot['id']}"), oid


def _sammeln(daten, ids):
    sammel = _ok(daten.s.post(f"{BASE_URL}/api/purchase-orders/combine", timeout=TIMEOUT,
                              json={"order_ids": ids}))
    sid = sammel.get("id") or sammel.get("order_id")
    daten.merken(f"/api/purchase-orders/{sid}")
    _ok(daten.s.put(f"{BASE_URL}/api/purchase-orders/{sid}", json={"status": "ordered"},
                    timeout=TIMEOUT))
    return daten.lesen(f"/api/purchase-orders/{sid}")


def _geliefert(daten, oid):
    bestellung = daten.lesen(f"/api/purchase-orders/{oid}")
    for i, item in enumerate(bestellung["items"]):
        _ok(daten.s.put(f"{BASE_URL}/api/production-plan/{oid}/items/{i}/delivered-quantity",
                        json={"delivered_quantity": item["quantity"]}, timeout=TIMEOUT))
    return bestellung


def _an_die_logistik(daten, oid):
    bestellung = daten.lesen(f"/api/purchase-orders/{oid}")
    for i, item in enumerate(bestellung["items"]):
        _ok(daten.s.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT,
                        json={"items": [{"order_id": oid, "item_index": i,
                                         "delivered_quantity": item["quantity"]}]}))
        _ok(daten.s.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", timeout=TIMEOUT,
                         json={"items": [{"order_id": oid, "item_index": i}]}))
    alle = _ok(daten.s.get(f"{BASE_URL}/api/packing-items", params={"limit": 1000}, timeout=TIMEOUT))
    return [p for p in alle if p.get("purchase_order_id") == oid]


@pytest.fixture(scope="module")
def zwei_kunden(daten):
    """Kunde A (KW-Wunsch 10, keine neutralen Etiketten) und Kunde B (KW 20,
    neutrale Etiketten), je ein Angebot beim selben Lieferanten, zur
    Sammelbestellung zusammengefuehrt und bestellt; Produktionsplan eingetragen."""
    lieferant = daten.lieferant()
    # Eigene Domains: dieselbe Domain zaehlte fuer die Empfaengerpruefung
    # als "domain" (CLAUDE.md 5.9a).
    a = daten.kunde(email=f"einkauf@kunde-a-{_LAUF}.example.com",
                    email_order_confirmation=f"ab@kunde-a-{_LAUF}.example.com")
    b = daten.kunde(email=f"einkauf@kunde-b-{_LAUF}.example.com",
                    email_order_confirmation=f"ab@kunde-b-{_LAUF}.example.com")
    qa, oa = _angebot(daten, a, lieferant, 30.0, {"calendar_week_request": 10, "neutral_labels": False})
    qb, ob = _angebot(daten, b, lieferant, 40.0, {"calendar_week_request": 20, "neutral_labels": True})
    sammel = _sammeln(daten, [oa, ob])
    _geliefert(daten, sammel["id"])
    return {"lieferant": lieferant, "a": a, "b": b, "qa": qa, "qb": qb, "oa": oa, "ob": ob,
            "sammel": sammel}


def _artikel_von(daten, angebot):
    return angebot["items"][0]["article_id"]


@api
def test_wareneingang_zeigt_den_kunden_je_zeile(daten, zwei_kunden):
    k = zwei_kunden
    alle = _ok(daten.s.get(f"{BASE_URL}/api/warehouse/incoming/items", params={"show_all": "true"},
                           timeout=TIMEOUT))
    zeilen = [z for z in alle if z.get("order_id") == k["sammel"]["id"]]
    je_artikel = {z["article_id"]: z for z in zeilen}
    za, zb = je_artikel[_artikel_von(daten, k["qa"])], je_artikel[_artikel_von(daten, k["qb"])]
    assert za["customer_id"] == k["a"]["id"] and zb["customer_id"] == k["b"]["id"]
    assert za["kw_wish"] == 10 and zb["kw_wish"] == 20
    assert zb["customer_email"] == f"ab@kunde-b-{_LAUF}.example.com"


@api
def test_muster_aus_dem_wareneingang_beim_kunden_der_position(daten, zwei_kunden):
    k = zwei_kunden
    bestellung = daten.lesen(f"/api/purchase-orders/{k['sammel']['id']}")
    index = next(i for i, it in enumerate(bestellung["items"])
                 if it["article_id"] == _artikel_von(daten, k["qb"]))
    _ok(daten.s.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT,
                    json={"items": [{"order_id": k["sammel"]["id"], "item_index": index,
                                     "delivered_quantity": bestellung["items"][index]["quantity"]}]}))
    antwort = _ok(daten.s.post(f"{BASE_URL}/api/samples/from-incoming", timeout=TIMEOUT, json={
        "order_id": k["sammel"]["id"], "item_index": index, "quantity": 5}))
    daten.muster.append(antwort["sample_id"])
    muster = daten.lesen(f"/api/samples/{antwort['sample_id']}")
    assert muster["customer_id"] == k["b"]["id"]


@api
def test_verpackungspositionen_tragen_kunde_angebot_laufzettel_der_position(daten, zwei_kunden):
    k = zwei_kunden
    verpackung = _an_die_logistik(daten, k["sammel"]["id"])
    je_artikel = {p["article_id"]: p for p in verpackung}
    pa, pb = je_artikel[_artikel_von(daten, k["qa"])], je_artikel[_artikel_von(daten, k["qb"])]
    assert (pa["customer_id"], pb["customer_id"]) == (k["a"]["id"], k["b"]["id"])
    assert (pa["quote_id"], pb["quote_id"]) == (k["qa"]["id"], k["qb"]["id"])
    laufzettel_b = daten.lesen(f"/api/running-sheets/by-quote/{k['qb']['id']}")
    assert pb["running_sheet_id"] == laufzettel_b["id"]
    assert pa["is_anonymous"] is False and pb["is_anonymous"] is True
    assert (pa["delivery_week_customer"], pb["delivery_week_customer"]) == (10, 20)
    k["verpackung"] = (pa, pb)


@api
def test_gemischte_fracht_ist_ein_hinweis_keine_sperre(daten, zwei_kunden):
    k = zwei_kunden
    pa, pb = k["verpackung"]
    r = daten.s.post(f"{BASE_URL}/api/registered-freight", timeout=TIMEOUT, json={
        "carrier": "Test", "customer_id": k["a"]["id"], "customer_name": k["a"]["company"],
        "packing_item_ids": [pa["id"], pb["id"]]})
    fracht = _ok(r)
    daten.merken(f"/api/registered-freight/{fracht['id']}")
    erwartet = sorted([k["a"]["company"], k["b"]["company"]])
    assert fracht["mixed_customers"] == erwartet
    gespeichert = next(f for f in _ok(daten.s.get(f"{BASE_URL}/api/registered-freight",
                                                  params={"limit": 2000}, timeout=TIMEOUT))
                       if f["id"] == fracht["id"])
    assert gespeichert["mixed_customers"] == erwartet
    # Lieferschein und Rechnung bleiben beim Kunden der Fracht.
    vor = _ok(daten.s.get(f"{BASE_URL}/api/invoices/prefill-from-delivery-note/"
                          f"{fracht['delivery_note_id']}", timeout=TIMEOUT))
    assert vor["customer_id"] == k["a"]["id"]


@api
def test_ungemischte_fracht_ohne_hinweis(daten):
    vorgang = daten.lieferkette()
    fracht = vorgang["fracht"]
    assert fracht.get("mixed_customers") in (None, [])


@api
def test_nachproduktion_gehoert_zum_kunden_ihrer_position(daten, zwei_kunden):
    k = zwei_kunden
    bestellung = daten.lesen(f"/api/purchase-orders/{k['sammel']['id']}")
    index = next(i for i, it in enumerate(bestellung["items"])
                 if it["article_id"] == _artikel_von(daten, k["qb"]))
    neu = _ok(daten.s.post(f"{BASE_URL}/api/warehouse/incoming/reorder", timeout=TIMEOUT, json={
        "order_id": k["sammel"]["id"], "item_index": index, "reorder_quantity": 1000}))["order"]
    daten.merken(f"/api/purchase-orders/{neu['id']}")
    assert neu["customer_id"] == k["b"]["id"]
    assert neu["sales_quote_id"] == k["qb"]["id"]
    assert neu["project_number"] == k["qb"]["project_number"]
    assert not neu["items"][0].get("source_order_number")
    _ok(daten.s.put(f"{BASE_URL}/api/purchase-orders/{neu['id']}", json={"status": "ordered"},
                    timeout=TIMEOUT))
    alle = _ok(daten.s.get(f"{BASE_URL}/api/order-confirmations", params={"limit": 2000},
                           timeout=TIMEOUT))
    ab = next(a for a in alle if neu["id"] in (a.get("purchase_order_ids") or []))
    daten.merken(f"/api/order-confirmations/{ab['id']}")
    assert ab["sales_quote_id"] == k["qb"]["id"] and ab["customer_id"] == k["b"]["id"]


@api
def test_lager_nachbestellung_landet_im_lagerbestand(daten):
    """Kundenbestellung zuerst, Nachbestellung fuers Lager dahinter: die
    Lagerposition traegt den Lager-Kunden und steht im Lagerbestand, die
    Kundenware nicht. Aufgeraeumt werden nur die eigenen Bestellungen und
    Positionen (Test-Artikel), nie pauschal der Lagerbestand (CLAUDE.md 5.5a)."""
    lieferant = daten.lieferant()
    kunde = daten.kunde()
    qa, oa = _angebot(daten, kunde, lieferant, 35.0)
    lager = _ok(daten.s.get(f"{BASE_URL}/api/customers/internal-warehouse", timeout=TIMEOUT))
    artikel = daten.artikel()
    nach = _ok(daten.s.post(f"{BASE_URL}/api/purchase-orders/quick-create", timeout=TIMEOUT, json={
        "customer_id": lager["id"], "supplier_id": lieferant["id"], "status_target": "draft",
        "create_sales_quote": False,
        "items": [{"article_id": artikel["id"], "article_name": artikel["name"], "quantity": 2000,
                   "purchase_price_per_1000": 9.0, "width": 50, "length": 60}]}))
    daten.merken(f"/api/purchase-orders/{nach['order_id']}")
    sammel = _sammeln(daten, [oa, nach["order_id"]])
    _geliefert(daten, sammel["id"])
    verpackung = _an_die_logistik(daten, sammel["id"])
    lagerpos = next(p for p in verpackung if p["article_id"] == artikel["id"])
    kundenpos = next(p for p in verpackung if p["article_id"] == _artikel_von(daten, qa))
    assert lagerpos["customer_id"] == lager["id"] and kundenpos["customer_id"] == kunde["id"]
    bestand = _ok(daten.s.get(f"{BASE_URL}/api/internal-warehouse-stock", timeout=TIMEOUT))
    artikel_im_lager = {z.get("article_id") for z in bestand.get("items", [])}
    assert artikel["id"] in artikel_im_lager
    assert _artikel_von(daten, qa) not in artikel_im_lager


@api
def test_empfaengerpruefung_mit_dem_kunden_der_position(daten, zwei_kunden):
    """Die Abweichungs-Mail einer B-Position darf an B, nicht an A (fuer einen
    Mitarbeiter: 403). Geprueft wird `pruefe_empfaenger` direkt gegen die
    Datenbank, wie der Endpunkt es mit dem Kunden der Position aufruft -
    ohne zu versenden."""
    from fastapi import HTTPException
    from motor.motor_asyncio import AsyncIOMotorClient
    from models import User
    from routes.helpers.versand import pruefe_empfaenger
    from routes.helpers.sammelbestellung import quelle_der_bestellposition

    k = zwei_kunden
    mitarbeiter = User(id=str(uuid.uuid4()), email="mitarbeiter@example.com", role="employee")

    async def ablauf():
        client = AsyncIOMotorClient(os.environ["MONGO_URL"])
        db = client[os.environ.get("DB_NAME", "business_central")]
        try:
            bestellung = await db.purchase_orders.find_one({"id": k["sammel"]["id"]}, {"_id": 0})
            item = next(it for it in bestellung["items"]
                        if it["article_id"] == _artikel_von(daten, k["qb"]))
            kunde = (await quelle_der_bestellposition(db, bestellung, item))["customer_id"]
            assert kunde == k["b"]["id"]
            b_adresse = f"ab@kunde-b-{_LAUF}.example.com"
            a_adresse = f"ab@kunde-a-{_LAUF}.example.com"
            assert await pruefe_empfaenger(db, b_adresse, mitarbeiter, kunden_ids=(kunde,)) == "stamm"
            with pytest.raises(HTTPException) as fehler:
                await pruefe_empfaenger(db, a_adresse, mitarbeiter, kunden_ids=(kunde,))
            assert fehler.value.status_code == 403
        finally:
            client.close()

    asyncio.run(ablauf())
