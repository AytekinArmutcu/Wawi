"""
Eine Auftragsbestaetigung je Angebot (seit 2026-11-26, CLAUDE.md 5.5e).

Vorher, bei einem Angebot mit zwei Lieferanten:

* Weg (b) - nur „Bestellt“: je Bestellung eine AB, jede mit der vollen
  Fracht, jede pruefte die Frei-Haus-Grenze nur fuer ihren Teil;
* Weg (a) - erst „Angebot -> AB“, dann „Bestellt“: eine AB, aber die
  **zweite** Bestellung fand sie nicht. Ihre Verpackungspositionen trugen keine
  AB, die Rechnung aus ihrem Lieferschein kam ohne Preis.

Heute legt das erste „Bestellt“ die AB ueber alle freigegebenen Positionen
an (`helpers/ab_anlage.ab_aus_angebot`, dieselbe Fassung wie
`convert-to-confirmation`), jede weitere Bestellung haengt sich an
(``purchase_order_ids``). Bei einer Sammelbestellung behaelt jeder Kunde
seine eigene AB aus seinem Angebot.
"""
import os
import re
import sys
import threading
import uuid
from datetime import datetime, timezone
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

def test_ab_positionen_nur_freigegebene_mit_freigegebener_menge():
    from routes.helpers.ab_anlage import ab_positionen
    angebot = {"items": [
        {"position_number": 1, "quantity": 10000, "selected_quantity": 30000},
        {"position_number": 2, "quantity": 5000, "approved": False},
        {"position_number": 3, "quantity": 2000, "is_stock_item": True},
    ]}
    assert [(p["position_number"], p["quote_position_number"], p["quantity"])
            for p in ab_positionen(angebot)] == [(1, 1, 30000), (3, 3, 2000)]


def test_von_der_bestellung_zur_ab_nur_ueber_den_helfer():
    """Sucher: wer von einer Bestellung zur AB geht, nimmt
    `find_confirmation_for_order`/`ab_zur_bestellposition`/
    `bestellung_der_ab_filter` - ein direkter Filter auf ``purchase_order_id``
    sieht die angehaengten Bestellungen (``purchase_order_ids``) nicht."""
    muster = re.compile(r"order_confirmations\.\w+\(\s*\{\s*\"purchase_order_id\"")
    erlaubt = {
        "routes/helpers/confirmations.py": "der Helfer selbst",
        "routes/helpers/ab_anlage.py": "Anlegen/Anhaengen",
        # `_ab_aus_bestellung`: Bestellung ohne Angebot, je Bestellung eine AB
        "routes/purchase.py": "_ab_aus_bestellung",
    }
    funde = []
    for datei in sorted((BACKEND / "routes").rglob("*.py")):
        rel = datei.relative_to(BACKEND).as_posix()
        text = datei.read_text(encoding="utf-8")
        for m in muster.finditer(text):
            if rel == "routes/purchase.py":
                davor = text[:m.start()]
                funktion = re.findall(r"\nasync def (\w+)", davor)[-1]
                if funktion == "_ab_aus_bestellung":
                    continue
            elif rel in erlaubt:
                continue
            funde.append(f"{rel}:{text.count(chr(10), 0, m.start()) + 1}")
    assert not funde, funde
    assert len(list((BACKEND / "routes").rglob("*.py"))) > 20


# ---------------------------------------------------------------------------
# Gegen die laufende API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def daten():
    from _testdaten import Testdaten, direkt_entfernen, sitzung
    d = Testdaten(sitzung(), f"TEST_EineAB_{_LAUF}")
    d.rechnungen = []
    yield d
    direkt_entfernen("invoices", d.rechnungen)
    d.aufraeumen()


def _ok(r, codes=(200, 201)):
    assert r.status_code in codes, f"{r.status_code} {r.text[:400]}"
    return r.json()


def _angebot(daten, vks=(30.0, 30.0), *, kunde=None, lieferanten=None, fracht=85.0):
    """Ein freigegebenes Angebot, je Position ein eigener Lieferant (wenn
    nicht vorgegeben), 10.000 Stk je Position, ``fracht`` am Beleg."""
    lieferanten = lieferanten or [daten.lieferant() for _ in vks]
    positionen = [daten.position(daten.artikel(), position_number=i + 1, quantity=10000,
                                 price_per_1000=vk, purchase_price_per_1000=10.0,
                                 supplier_id=l["id"], supplier_name=l["name"])
                  for i, (vk, l) in enumerate(zip(vks, lieferanten))]
    angebot = daten.angebot(kunde=kunde, positionen=positionen)
    angebot = daten.lesen(f"/api/sales-quotes/{angebot['id']}")
    angebot["transport_costs"] = fracht
    _ok(daten.s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", json=angebot, timeout=TIMEOUT))
    daten.freigeben(angebot["id"])
    return daten.lesen(f"/api/sales-quotes/{angebot['id']}")


def _bestellungen(daten, angebot) -> list:
    antwort = _ok(daten.s.post(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/convert-to-purchase-order",
                               timeout=TIMEOUT))
    ids = [o["order_id"] for o in antwort.get("orders", [])] or [antwort["order_id"]]
    for oid in ids:
        daten.merken(f"/api/purchase-orders/{oid}")
    return ids


def _bestellt(daten, oid):
    return daten.s.put(f"{BASE_URL}/api/purchase-orders/{oid}", json={"status": "ordered"},
                       timeout=TIMEOUT)


def _abs(daten, angebot) -> list:
    alle = _ok(daten.s.get(f"{BASE_URL}/api/order-confirmations", params={"limit": 2000},
                           timeout=TIMEOUT))
    treffer = [a for a in alle if a.get("sales_quote_id") == angebot["id"]]
    for ab in treffer:
        daten.merken(f"/api/order-confirmations/{ab['id']}")
    return treffer


def _wareneingang_und_fracht(daten, oid, kunde_id):
    """Wareneingang aller Positionen, an die Logistik, eine Fracht (mit
    Lieferschein) - die Lieferung dieser Bestellung."""
    s = daten.s
    bestellung = daten.lesen(f"/api/purchase-orders/{oid}")
    for i, item in enumerate(bestellung["items"]):
        menge = item["quantity"]
        _ok(s.put(f"{BASE_URL}/api/production-plan/{oid}/items/{i}/delivered-quantity",
                  json={"delivered_quantity": menge}, timeout=TIMEOUT))
        _ok(s.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT,
                  json={"items": [{"order_id": oid, "item_index": i, "delivered_quantity": menge}]}))
        _ok(s.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", timeout=TIMEOUT,
                   json={"items": [{"order_id": oid, "item_index": i}]}))
    alle = _ok(s.get(f"{BASE_URL}/api/packing-items", params={"limit": 500}, timeout=TIMEOUT))
    verpackung = [p for p in alle if p.get("purchase_order_id") == oid]
    fracht = _ok(s.post(f"{BASE_URL}/api/registered-freight", timeout=TIMEOUT, json={
        "carrier": "Test-Spedition", "customer_id": kunde_id, "customer_name": "Test",
        "packing_item_ids": [p["id"] for p in verpackung]}))
    daten.merken(f"/api/registered-freight/{fracht['id']}")
    return verpackung, fracht


def _abholen(daten, fracht):
    for status in ("packed", "labeled", "ready", "picked_up"):
        _ok(daten.s.put(f"{BASE_URL}/api/warehouse/outgoing/update-status", timeout=TIMEOUT,
                        json={"freight_id": fracht["id"], "new_status": status}))
    liste = _ok(daten.s.get(f"{BASE_URL}/api/invoices", params={"limit": 2000}, timeout=TIMEOUT))
    rechnung = next(i for i in liste if i.get("freight_id") == fracht["id"])
    daten.rechnungen.append(rechnung["id"])
    return daten.lesen(f"/api/invoices/{rechnung['id']}")


def _vorbelegung_ls(daten, fracht):
    return _ok(daten.s.get(f"{BASE_URL}/api/invoices/prefill-from-delivery-note/"
                           f"{fracht['delivery_note_id']}", timeout=TIMEOUT))


@api
def test_weg_b_nur_bestellt_eine_ab_und_fracht_einmal(daten):
    """2 x 300 EUR + 85 EUR: eine AB mit beiden Positionen und 85 EUR Fracht;
    die Rechnung der ersten Lieferung traegt sie, die der zweiten nicht."""
    angebot = _angebot(daten)
    ids = _bestellungen(daten, angebot)
    assert len(ids) == 2
    for oid in ids:
        _ok(_bestellt(daten, oid))
    abs_ = _abs(daten, angebot)
    assert len(abs_) == 1, [a["confirmation_number"] for a in abs_]
    ab = daten.lesen(f"/api/order-confirmations/{abs_[0]['id']}")
    assert sorted(ab["purchase_order_ids"]) == sorted(ids)
    assert len(ab["order_numbers"]) == 2 and ab["purchase_order_id"] == ids[0]
    assert ab["status"] == "confirmed"
    assert [p["quote_position_number"] for p in ab["items"]] == [1, 2]
    assert ab["transport_costs"] == 85.0 and ab["subtotal"] == 685.0

    rechnungen = []
    for oid in ids:
        verpackung, fracht = _wareneingang_und_fracht(daten, oid, angebot["customer_id"])
        assert verpackung and all(p.get("order_confirmation_id") == ab["id"] for p in verpackung)
        vor = _vorbelegung_ls(daten, fracht)
        assert vor["positions_without_price"] == [], vor["positions_without_price"]
        assert all(i.get("price_per_1000") == 30.0 for i in vor["items"]), vor["items"]
        rechnungen.append(_abholen(daten, fracht))
    assert [r["transport_costs"] for r in rechnungen] == [85.0, 0]


@api
def test_weg_b_ueber_der_grenze_frei(daten):
    """2 x 600 EUR + 85 EUR: eine AB, Warenwert 1.200 EUR - keine Fracht."""
    angebot = _angebot(daten, vks=(60.0, 60.0))
    ids = _bestellungen(daten, angebot)
    for oid in ids:
        _ok(_bestellt(daten, oid))
    abs_ = _abs(daten, angebot)
    assert len(abs_) == 1
    ab = daten.lesen(f"/api/order-confirmations/{abs_[0]['id']}")
    assert ab["transport_costs"] == 85.0 and ab["subtotal"] == 1200.0
    for oid in ids:
        _, fracht = _wareneingang_und_fracht(daten, oid, angebot["customer_id"])
        assert _abholen(daten, fracht)["transport_costs"] == 0


@api
def test_weg_a_ab_aus_dem_angebot_die_zweite_bestellung_findet_sie(daten):
    angebot = _angebot(daten)
    ab = daten.auftragsbestaetigung(angebot["id"])
    assert ab["status"] == "draft"
    ids = _bestellungen(daten, angebot)
    for oid in ids:
        _ok(_bestellt(daten, oid))
    abs_ = _abs(daten, angebot)
    assert [a["id"] for a in abs_] == [ab["id"]]
    # Der alte Fehler: die zweite Bestellung fand die AB nicht.
    verpackung, fracht = _wareneingang_und_fracht(daten, ids[1], angebot["customer_id"])
    assert all(p.get("order_confirmation_id") == ab["id"] for p in verpackung)
    assert _vorbelegung_ls(daten, fracht)["positions_without_price"] == []
    ab = daten.lesen(f"/api/order-confirmations/{ab['id']}")
    assert ab["status"] == "confirmed" and sorted(ab["purchase_order_ids"]) == sorted(ids)
    # convert-to-confirmation lehnt weiter ab.
    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/convert-to-confirmation",
                     timeout=TIMEOUT)
    assert r.status_code == 400 and ab["confirmation_number"] in r.text


@api
def test_zweiter_klick_keine_zweite_ab(daten):
    """„Bestellt“ noch einmal auf eine bestellte Bestellung: der AB-Schritt
    laeuft erneut und legt keine zweite an - mit und ohne Angebot. Daran
    haengt, dass die AB **nach** dem Statuswechsel entstehen darf
    (`test_belegkette_reihenfolge`)."""
    angebot = _angebot(daten)
    ids = _bestellungen(daten, angebot)
    for _ in range(2):
        _ok(_bestellt(daten, ids[0]))
    (ab,) = _abs(daten, angebot)
    assert daten.lesen(f"/api/order-confirmations/{ab['id']}")["purchase_order_ids"] == [ids[0]]

    kunde, lieferant, artikel = daten.kunde(), daten.lieferant(), daten.artikel()
    ohne = _ok(daten.s.post(f"{BASE_URL}/api/purchase-orders/quick-create", timeout=TIMEOUT, json={
        "customer_id": kunde["id"], "supplier_id": lieferant["id"], "status_target": "draft",
        "create_sales_quote": False,
        "items": [{"article_id": artikel["id"], "article_name": artikel["name"], "quantity": 3000,
                   "purchase_price_per_1000": 12.0, "width": 100, "length": 200}]}))
    oid = ohne["order_id"]
    daten.merken(f"/api/purchase-orders/{oid}")
    for _ in range(2):
        _ok(_bestellt(daten, oid))
    alle = _ok(daten.s.get(f"{BASE_URL}/api/order-confirmations", params={"limit": 2000},
                           timeout=TIMEOUT))
    eigene = [a for a in alle if a.get("purchase_order_id") == oid]
    for a in eigene:
        daten.merken(f"/api/order-confirmations/{a['id']}")
    assert len(eigene) == 1


@api
def test_gleichzeitig_bestellt_eine_ab(daten):
    angebot = _angebot(daten)
    ids = _bestellungen(daten, angebot)
    antworten = []
    faeden = [threading.Thread(target=lambda o=oid: antworten.append(_bestellt(daten, o)))
              for oid in ids]
    for f in faeden:
        f.start()
    for f in faeden:
        f.join()
    assert all(r.status_code == 200 for r in antworten), [r.text[:200] for r in antworten]
    abs_ = _abs(daten, angebot)
    assert len(abs_) == 1
    assert sorted(daten.lesen(f"/api/order-confirmations/{abs_[0]['id']}")["purchase_order_ids"]) == sorted(ids)


@api
def test_bestand_je_bestellung_eine_ab_bleibt(daten):
    """Zwei alte ABs (je Bestellung eine, Bestand vor 2026-11-26): jede
    Bestellung findet ihre, „Bestellt“ legt keine dritte an."""
    from pymongo import MongoClient
    angebot = _angebot(daten)
    ids = _bestellungen(daten, angebot)
    client = MongoClient(os.environ["MONGO_URL"])
    db = client[os.environ.get("DB_NAME", "business_central")]
    alt = []
    try:
        for n, oid in enumerate(ids, start=1):
            bestellung = db.purchase_orders.find_one({"id": oid}, {"_id": 0})
            dok = {"id": str(uuid.uuid4()), "confirmation_number": f"AB-ALT-{_LAUF}-{n}",
                   "purchase_order_id": oid, "order_number": bestellung["order_number"],
                   "sales_quote_id": angebot["id"], "customer_id": angebot["customer_id"],
                   "items": [{**bestellung["items"][0]}], "status": "confirmed",
                   "created_at": datetime.now(timezone.utc)}
            db.order_confirmations.insert_one(dict(dok))
            alt.append(dok)
            daten.merken(f"/api/order-confirmations/{dok['id']}")
    finally:
        client.close()
    for oid in ids:
        _ok(_bestellt(daten, oid))
    assert sorted(a["id"] for a in _abs(daten, angebot)) == sorted(a["id"] for a in alt)
    verpackung, _ = _wareneingang_und_fracht(daten, ids[1], angebot["customer_id"])
    assert all(p.get("order_confirmation_id") == alt[1]["id"] for p in verpackung)


@api
def test_loeschen(daten):
    """Ein Entwurf ohne Anhang ist loeschbar; nach „Bestellt“ zurueck auf
    Entwurf haengt die AB daran (409); die AB ist mit einer bestellten ihrer
    Bestellungen nicht loeschbar - wie vorher fuer die eine."""
    angebot = _angebot(daten)
    ab = daten.auftragsbestaetigung(angebot["id"])
    ids = _bestellungen(daten, angebot)
    # Der zweite Entwurf haengt (noch) nicht an der AB - loeschbar.
    _ok(daten.s.delete(f"{BASE_URL}/api/purchase-orders/{ids[1]}", timeout=TIMEOUT))
    _ok(_bestellt(daten, ids[0]))
    _ok(daten.s.put(f"{BASE_URL}/api/purchase-orders/{ids[0]}", json={"status": "draft"},
                    timeout=TIMEOUT))
    r = daten.s.delete(f"{BASE_URL}/api/purchase-orders/{ids[0]}", timeout=TIMEOUT)
    assert r.status_code == 409 and ab["confirmation_number"] in r.text
    _ok(_bestellt(daten, ids[0]))
    r = daten.s.delete(f"{BASE_URL}/api/order-confirmations/{ab['id']}", timeout=TIMEOUT)
    assert r.status_code == 409 and "bestellt" in r.text


@api
def test_sammelbestellung_jeder_kunde_seine_ab(daten):
    """Zwei Angebote zweier Kunden beim selben Lieferanten, zur
    Sammelbestellung zusammengefuehrt, „Bestellt“: zwei ABs, je Kunde seine,
    beide mit der Sammelbestellung; der Wareneingang ordnet jede Position der
    AB ihres Angebots zu, die Rechnung aus dem Lieferschein hat Preise."""
    lieferant = daten.lieferant()
    angebote = [_angebot(daten, vks=(vk,), lieferanten=[lieferant]) for vk in (30.0, 40.0)]
    quellen = [_bestellungen(daten, a)[0] for a in angebote]
    sammel = _ok(daten.s.post(f"{BASE_URL}/api/purchase-orders/combine", timeout=TIMEOUT,
                              json={"order_ids": quellen}))
    sid = sammel.get("id") or sammel.get("order_id")
    daten.merken(f"/api/purchase-orders/{sid}")
    _ok(_bestellt(daten, sid))
    abs_je = {}
    for angebot, quelle in zip(angebote, quellen):
        abs_ = _abs(daten, angebot)
        assert len(abs_) == 1
        ab = daten.lesen(f"/api/order-confirmations/{abs_[0]['id']}")
        assert ab["customer_id"] == angebot["customer_id"]
        assert ab["purchase_order_id"] == quelle and sid in ab["purchase_order_ids"]
        assert len(ab["items"]) == 1
        abs_je[angebot["id"]] = ab
    verpackung, fracht = _wareneingang_und_fracht(daten, sid, angebote[0]["customer_id"])
    assert len(verpackung) == 2
    zuordnung = {p.get("order_confirmation_id") for p in verpackung}
    assert zuordnung == {ab["id"] for ab in abs_je.values()}
    vor = _vorbelegung_ls(daten, fracht)
    assert vor["positions_without_price"] == []
    assert sorted(i.get("price_per_1000") for i in vor["items"]) == [30.0, 40.0]


@api
def test_bestand_teil_ab_einer_anderen_bestellung(daten):
    """Bestand: nur die zweite Bestellung war bestellt und hat ihre AB (nur
    mit ihrer Position). „Bestellt“ der ersten haengt sich **nicht** an diese
    AB - deren Positionen fehlten sonst -, sondern bekommt wie damals ihre
    eigene."""
    from pymongo import MongoClient
    angebot = _angebot(daten)
    ids = _bestellungen(daten, angebot)
    client = MongoClient(os.environ["MONGO_URL"])
    db = client[os.environ.get("DB_NAME", "business_central")]
    try:
        zweite = db.purchase_orders.find_one({"id": ids[1]}, {"_id": 0})
        alt = {"id": str(uuid.uuid4()), "confirmation_number": f"AB-ALT-{_LAUF}-T",
               "purchase_order_id": ids[1], "order_number": zweite["order_number"],
               "sales_quote_id": angebot["id"], "customer_id": angebot["customer_id"],
               "items": [dict(zweite["items"][0])], "status": "confirmed",
               "created_at": datetime.now(timezone.utc)}
        db.order_confirmations.insert_one(dict(alt))
        db.purchase_orders.update_one({"id": ids[1]}, {"$set": {"status": "ordered"}})
    finally:
        client.close()
    daten.merken(f"/api/order-confirmations/{alt['id']}")
    _ok(_bestellt(daten, ids[0]))
    abs_ = _abs(daten, angebot)
    assert len(abs_) == 2
    neue = next(a for a in abs_ if a["id"] != alt["id"])
    assert neue["purchase_order_id"] == ids[0]
    verpackung, fracht = _wareneingang_und_fracht(daten, ids[0], angebot["customer_id"])
    assert all(p.get("order_confirmation_id") == neue["id"] for p in verpackung)
    assert _vorbelegung_ls(daten, fracht)["positions_without_price"] == []


def test_find_confirmation_nimmt_die_einzige_ab_nur_wenn_sie_die_positionen_traegt():
    import asyncio
    from routes.helpers.confirmations import find_confirmation_for_order

    class _Sammlung:
        def __init__(self, docs):
            self.docs = docs

        def _passt(self, d, f):
            for k, v in f.items():
                if isinstance(v, dict) and "$in" in v:
                    if d.get(k) not in v["$in"]:
                        return False
                elif k == "purchase_order_ids":
                    if v not in (d.get(k) or []):
                        return False
                elif d.get(k) != v:
                    return False
            return True

        async def find_one(self, f, p=None):
            return next((dict(d) for d in self.docs if self._passt(d, f)), None)

        def find(self, f, p=None):
            treffer = [dict(d) for d in self.docs if self._passt(d, f)]

            class _C:
                async def to_list(self, n):
                    return treffer[:n]
            return _C()

    ab = {"id": "ab1", "sales_quote_id": "q1", "purchase_order_id": "po1",
          "items": [{"position_number": 1, "quote_position_number": 1},
                    {"position_number": 2, "quote_position_number": 2}]}
    db = type("DB", (), {"order_confirmations": _Sammlung([ab])})()
    zweite = {"id": "po2", "sales_quote_id": "q1", "items": [{"quote_position_number": 2}]}
    fremde = {"id": "po3", "sales_quote_id": "q1", "items": [{"quote_position_number": 3}]}
    assert asyncio.run(find_confirmation_for_order(db, zweite))["id"] == "ab1"
    assert asyncio.run(find_confirmation_for_order(db, fremde)) is None


@api
def test_bestand_zwei_teil_abs_und_nachproduktion(daten):
    """Bestand: zwei Teil-ABs (je Bestellung eine). Eine Nachproduktion zu
    Position 2 haengt sich an die AB, die Position 2 traegt - keine dritte AB
    (vorher verhinderte das `order_positions_already_confirmed`, nach der
    ersten Fassung von 2026-11-26 entstand eine dritte)."""
    from pymongo import MongoClient
    angebot = _angebot(daten)
    ids = _bestellungen(daten, angebot)
    client = MongoClient(os.environ["MONGO_URL"])
    db = client[os.environ.get("DB_NAME", "business_central")]
    alt = []
    try:
        for n, oid in enumerate(ids, start=1):
            bestellung = db.purchase_orders.find_one({"id": oid}, {"_id": 0})
            dok = {"id": str(uuid.uuid4()), "confirmation_number": f"AB-ALT-{_LAUF}-N{n}",
                   "purchase_order_id": oid, "order_number": bestellung["order_number"],
                   "sales_quote_id": angebot["id"], "customer_id": angebot["customer_id"],
                   "items": [dict(bestellung["items"][0])], "status": "confirmed",
                   "created_at": datetime.now(timezone.utc)}
            db.order_confirmations.insert_one(dict(dok))
            db.purchase_orders.update_one({"id": oid}, {"$set": {"status": "ordered"}})
            alt.append(dok)
            daten.merken(f"/api/order-confirmations/{dok['id']}")
    finally:
        client.close()
    neu = _ok(daten.s.post(f"{BASE_URL}/api/warehouse/incoming/reorder", timeout=TIMEOUT,
                           json={"order_id": ids[1], "item_index": 0, "reorder_quantity": 2000}))
    nachproduktion = neu["order"]["id"]
    daten.merken(f"/api/purchase-orders/{nachproduktion}")
    _ok(_bestellt(daten, nachproduktion))
    abs_ = _abs(daten, angebot)
    assert sorted(a["id"] for a in abs_) == sorted(a["id"] for a in alt), \
        [a["confirmation_number"] for a in abs_]
    zweite = daten.lesen(f"/api/order-confirmations/{alt[1]['id']}")
    assert nachproduktion in zweite["purchase_order_ids"]
    verpackung, _ = _wareneingang_und_fracht(daten, nachproduktion, angebot["customer_id"])
    assert verpackung and all(p.get("order_confirmation_id") == alt[1]["id"] for p in verpackung)


@api
def test_gemischte_sammelbestellung_quelle_ohne_angebot(daten):
    """Sammelbestellung aus einer Bestellung mit Angebot (Kunde A) und einer
    ohne (Kunde B, Schnellanlage ohne Angebot): zwei ABs mit den richtigen
    Kunden und Positionen; der Wareneingang ordnet jede Position ihrer AB zu -
    die von B nie der AB von A."""
    lieferant = daten.lieferant()
    angebot = _angebot(daten, vks=(30.0,), lieferanten=[lieferant])
    mit_angebot = _bestellungen(daten, angebot)[0]
    kunde_b = daten.kunde()
    artikel = daten.artikel()
    ohne = _ok(daten.s.post(f"{BASE_URL}/api/purchase-orders/quick-create", timeout=TIMEOUT, json={
        "customer_id": kunde_b["id"], "supplier_id": lieferant["id"], "status_target": "draft",
        "create_sales_quote": False,
        "items": [{"article_id": artikel["id"], "article_name": artikel["name"], "quantity": 3000,
                   "purchase_price_per_1000": 12.0, "width": 100, "length": 200}]}))
    daten.merken(f"/api/purchase-orders/{ohne['order_id']}")
    assert not ohne.get("sales_quote_id")
    sammel = _ok(daten.s.post(f"{BASE_URL}/api/purchase-orders/combine", timeout=TIMEOUT,
                              json={"order_ids": [mit_angebot, ohne["order_id"]]}))
    sid = sammel.get("id") or sammel.get("order_id")
    daten.merken(f"/api/purchase-orders/{sid}")
    _ok(_bestellt(daten, sid))

    alle = _ok(daten.s.get(f"{BASE_URL}/api/order-confirmations", params={"limit": 2000},
                           timeout=TIMEOUT))
    abs_ = [a for a in alle if sid in (a.get("purchase_order_ids") or [])]
    for ab in abs_:
        daten.merken(f"/api/order-confirmations/{ab['id']}")
    je_kunde = {a["customer_id"]: daten.lesen(f"/api/order-confirmations/{a['id']}") for a in abs_}
    assert set(je_kunde) == {angebot["customer_id"], kunde_b["id"]}, je_kunde.keys()
    ab_a, ab_b = je_kunde[angebot["customer_id"]], je_kunde[kunde_b["id"]]
    assert ab_a["sales_quote_id"] == angebot["id"] and ab_a["purchase_order_id"] == mit_angebot
    assert not ab_b.get("sales_quote_id") and ab_b["purchase_order_id"] == ohne["order_id"]
    assert [i.get("article_id") for i in ab_b["items"]] == [artikel["id"]]

    verpackung, _ = _wareneingang_und_fracht(daten, sid, angebot["customer_id"])
    zuordnung = {p.get("article_id"): p.get("order_confirmation_id") for p in verpackung}
    assert zuordnung[artikel["id"]] == ab_b["id"]
    assert set(zuordnung.values()) == {ab_a["id"], ab_b["id"]}


@api
def test_sammelbestellung_zwei_quellen_desselben_angebots(daten):
    """Zwei Nachproduktionen desselben Angebots, zur Sammelbestellung
    zusammengefuehrt, „Bestellt“: es bleibt bei der einen AB, **beide**
    Quellen und die Sammelbestellung haengen an ihr, und der Wareneingang
    ordnet beide Positionen dieser AB zu (die zweite Quelle blieb sonst ohne)."""
    lieferant = daten.lieferant()
    angebot = _angebot(daten, lieferanten=[lieferant, lieferant])
    (bestellung,) = _bestellungen(daten, angebot)
    _ok(_bestellt(daten, bestellung))
    (ab,) = _abs(daten, angebot)
    quellen = []
    for index in (0, 1):
        neu = _ok(daten.s.post(f"{BASE_URL}/api/warehouse/incoming/reorder", timeout=TIMEOUT,
                               json={"order_id": bestellung, "item_index": index,
                                     "reorder_quantity": 2000}))
        quellen.append(neu["order"]["id"])
        daten.merken(f"/api/purchase-orders/{neu['order']['id']}")
    sammel = _ok(daten.s.post(f"{BASE_URL}/api/purchase-orders/combine", timeout=TIMEOUT,
                              json={"order_ids": quellen}))
    sid = sammel.get("id") or sammel.get("order_id")
    daten.merken(f"/api/purchase-orders/{sid}")
    _ok(_bestellt(daten, sid))
    assert [a["id"] for a in _abs(daten, angebot)] == [ab["id"]]
    danach = daten.lesen(f"/api/order-confirmations/{ab['id']}")
    assert {sid, *quellen} <= set(danach["purchase_order_ids"])
    verpackung, _ = _wareneingang_und_fracht(daten, sid, angebot["customer_id"])
    assert len(verpackung) == 2
    assert all(p.get("order_confirmation_id") == ab["id"] for p in verpackung)
