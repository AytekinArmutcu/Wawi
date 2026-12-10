"""Klischee in der Bestellung: der Einkauf, nicht der Kundenbetrag (2026-11-11).

Am Angebot ist ``cliche_costs`` der Kundenbetrag; der Weg ueber die
Einkaufsanfrage legt den Betrag des Lieferanten ungerundet in
``cliche_costs_original``. Bis 2026-11-11 kopierte ``convert-to-purchase-order``
den Kundenbetrag in die Bestellung - Detailseite, ``total_amount`` und
Klischeezeile auf dem Bestell-PDF an den Lieferanten (CLAUDE.md 5.4, 5.5g).

Teil 1 die Regel (`utils/pricing.klischee_fuer_bestellung`), Teil 2 das
Bestell-PDF ohne Rendern, Teil 3 der Weg durch die API, Teil 4 das Skript
`scripts/repair_klischee_bestellungen` gegen eine Wegwerf-Datenbank.

Kein `send-email` (CLAUDE.md 5.9).
"""
import asyncio
import math
import os
import re
import sys
import uuid
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from _testdaten import BASE_URL, TIMEOUT  # noqa: E402

api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL nicht gesetzt")


# ---------------------------------------------------------------------------
# Teil 1: die Regel
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("position,erwartet", [
    # Einkauf bekannt: er gilt, auch ohne oder mit 0 als Kundenbetrag
    ({"cliche_costs": 100.0, "cliche_costs_original": 80.0}, (80.0, False)),
    ({"cliche_costs": 0, "cliche_costs_original": 80}, (80.0, False)),
    ({"cliche_costs": None, "cliche_costs_original": "80"}, (80.0, False)),
    # Einkauf unbekannt, Kunde zahlt Klischee: leer und pruefen
    ({"cliche_costs": 100.0}, (None, True)),
    ({"cliche_costs": 100.0, "cliche_costs_original": 0}, (None, True)),
    ({"cliche_costs": "25,5x", "cliche_costs_original": None}, ("25,5x", False)),
    ({"cliche_costs": 100.0, "cliche_costs_original": -5}, (None, True)),
    # beides leer: wie bisher
    ({}, (None, False)),
    ({"cliche_costs": 0}, (0, False)),
    ({"cliche_costs": None, "cliche_costs_original": None}, (None, False)),
])
def test_regel(position, erwartet):
    from utils.pricing import klischee_fuer_bestellung
    assert klischee_fuer_bestellung(position) == erwartet


@pytest.mark.parametrize("unsinn", [
    "abc", "", [], {}, True, float("nan"), float("inf"), object(),
])
def test_regel_wirft_nicht(unsinn):
    from utils.pricing import klischee_fuer_bestellung
    for position in ({"cliche_costs_original": unsinn},
                     {"cliche_costs": unsinn},
                     {"cliche_costs": unsinn, "cliche_costs_original": unsinn}):
        betrag, pruefen = klischee_fuer_bestellung(position)
        assert betrag is None or betrag is unsinn or isinstance(betrag, float)
        assert pruefen is False
    assert klischee_fuer_bestellung(None) == (None, False)
    # NaN als Einkauf zaehlt nicht, ein Kundenbetrag daneben macht "pruefen".
    assert klischee_fuer_bestellung({"cliche_costs": 50, "cliche_costs_original": math.nan}) \
        == (None, True)


def test_feld_im_modell():
    """`PUT /purchase-orders` parst die Positionen als `QuoteItem`; ohne das
    Feld im Modell hielte `bewahre_serverfelder` das Kennzeichen fest und der
    Hinweis liesse sich nicht zuruecksetzen."""
    from models.sales import QuoteItem, SalesQuoteItemCreate
    assert "cliche_ek_pruefen" in QuoteItem.model_fields
    assert QuoteItem.model_fields["cliche_ek_pruefen"].default is None
    # Am Angebot gibt es kein Eingabefeld dafuer.
    assert "cliche_ek_pruefen" not in SalesQuoteItemCreate.model_fields


def _schritt(quelle: str, name: str) -> str:
    """Rumpf einer Funktion auf oberster Ebene von `quelle`."""
    start = quelle.index(f"\ndef {name}(")
    ende = quelle.find("\ndef ", start + 1)
    return quelle[start:ende if ende > 0 else None]


def test_konvertierung_ruft_die_regel():
    """Die Regel steht einmal; `convert-to-purchase-order` ruft sie vor
    `bestellsumme` (gilt dann auch fuer die Teilbestellungen je Lieferant).

    Seit 2026-12-10 in Schritten (`helpers/bestellung_aus_angebot.py`): die
    Regel je Position in Schritt 3 (`positionen_aufbereiten` ->
    `bestellposition`), die Summe in Schritt 6 (`bestellungen_bauen`), die
    Meldung in Schritt 7 (`antwort_bauen`) - im Endpunkt in dieser Folge."""
    quelle = (BACKEND / "routes" / "sales.py").read_text(encoding="utf-8")
    start = quelle.index("async def convert_quote_to_purchase_order")
    ende = quelle.index("\n@router", start)
    rumpf = quelle[start:ende]
    helfer = (BACKEND / "routes" / "helpers" / "bestellung_aus_angebot.py").read_text(
        encoding="utf-8")
    assert "klischee_fuer_bestellung(" in _schritt(helfer, "bestellposition")
    assert "bestellposition(" in _schritt(helfer, "positionen_aufbereiten")
    assert "bestellsumme(" in _schritt(helfer, "bestellungen_bauen")
    assert "cliche_ek_offen" in _schritt(helfer, "antwort_bauen")
    assert (rumpf.index("positionen_aufbereiten(") < rumpf.index("bestellungen_bauen(")
            < rumpf.index("antwort_bauen("))


# ---------------------------------------------------------------------------
# Teil 2: das Bestell-PDF (HTML, ohne Pango)
# ---------------------------------------------------------------------------

def _pdf_html(position: dict) -> str:
    from services.pdf_service import PDFService
    s = PDFService()
    s.set_company_info({"company_name": "Firma", "street": "Weg 1", "postal_code": "1",
                        "city": "Ort"})
    s.set_translation_data({}, [])
    s.set_templates_data({})
    s.set_cliche_multipliers({})
    bestellung = {"id": "b", "order_number": "BEST-1", "supplier_id": "l",
                  "items": [position], "total_amount": 100.0}
    return s.generate_purchase_order_html(bestellung, {"id": "l", "name": "L"}, language="de")


def test_bestell_pdf_ohne_betrag_ohne_klischeezeile():
    from utils.pricing import klischee_fuer_bestellung
    basis = {"id": "p", "position_number": 1, "article_name": "Beutel", "quantity": 1000,
             "purchase_price_per_1000": 100.0, "total_price": 100.0}
    betrag, pruefen = klischee_fuer_bestellung({**basis, "cliche_costs": 100.0})
    assert pruefen
    assert "Klischee" not in _pdf_html({**basis, "cliche_costs": betrag,
                                        "cliche_ek_pruefen": True})
    betrag, _ = klischee_fuer_bestellung({**basis, "cliche_costs": 100.0,
                                          "cliche_costs_original": 80.0})
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", _pdf_html({**basis, "cliche_costs": betrag})))
    zeile = text.split("Klischeekosten pro Farbe zu Beutel", 1)[1][:40]
    assert "80,00 € 80,00 €" in zeile, zeile


# ---------------------------------------------------------------------------
# Teil 3: der Weg durch die API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def daten():
    from _testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_KlischeeEK")
    yield d
    d.aufraeumen()


def _bestellungen(daten, antwort: dict) -> list:
    ids = [o["order_id"] for o in antwort.get("orders") or []] or [antwort["order_id"]]
    for oid in ids:
        daten.merken(f"/api/purchase-orders/{oid}")
    return [daten.lesen(f"/api/purchase-orders/{oid}") for oid in ids]


def _bestellen(daten, angebot_id: str) -> dict:
    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{angebot_id}/convert-to-purchase-order",
                     timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _bestellt(daten, bestellung_id: str) -> dict:
    r = daten.s.put(f"{BASE_URL}/api/purchase-orders/{bestellung_id}",
                    json={"status": "ordered"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    r = daten.s.get(f"{BASE_URL}/api/order-confirmations",
                    params={"purchase_order_id": bestellung_id}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    ab = next(a for a in r.json() if a.get("purchase_order_id") == bestellung_id)
    daten.merken(f"/api/order-confirmations/{ab['id']}")
    return ab


@api
def test_api_einkaufsanfrage_einkauf_in_der_bestellung(daten):
    """Einkaufsanfrage mit Klischee 80 -> Angebot (gerundet nach den
    Geschaeftsregeln, danach als Kundenbetrag geaendert) -> Bestellung mit 80;
    die AB nach "Bestellt" traegt weiter den Kundenbetrag."""
    from utils.pricing import bestellsumme
    s = daten.s
    lieferant = daten.lieferant()
    position = daten.position(daten.artikel(), color_count=None)
    anfrage = daten.verkaufsanfrage(positionen=[position])
    r = s.post(f"{BASE_URL}/api/sales-inquiries/{anfrage['id']}/convert-to-purchase",
               timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    ea_id = r.json()["purchase_inquiry_id"]
    daten.merken(f"/api/purchase-inquiries/{ea_id}")
    ea = daten.lesen(f"/api/purchase-inquiries/{ea_id}")
    ea["items"][0].update(purchase_price_per_1000=70.0, delivery_time_min=3,
                          delivery_time_max=4, cliche_costs=80.0,
                          supplier_id=lieferant["id"], supplier_name=lieferant["name"])
    r = s.put(f"{BASE_URL}/api/purchase-inquiries/{ea_id}", json={"items": ea["items"]},
              timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    r = s.post(f"{BASE_URL}/api/purchase-inquiries/{ea_id}/convert-to-quote", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    angebot_id = r.json()["quote_id"]
    daten.merken(f"/api/sales-quotes/{angebot_id}")

    angebot = daten.lesen(f"/api/sales-quotes/{angebot_id}")
    pos = angebot["items"][0]
    # Rundung je nach den aktiven Geschaeftsregeln - nie unter den Einkauf.
    assert pos["cliche_costs_original"] == 80.0
    assert pos["cliche_costs"] >= 80.0
    # Den Kundenbetrag im Angebot aendern (wie auf der Detailseite).
    pos["cliche_costs"] = 135.0
    r = s.put(f"{BASE_URL}/api/sales-quotes/{angebot_id}", json=angebot, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    daten.freigeben(angebot_id)

    antwort = _bestellen(daten, angebot_id)
    assert "cliche_ek_offen" not in antwort
    (bestellung,) = _bestellungen(daten, antwort)
    bpos = bestellung["items"][0]
    assert bpos["cliche_costs"] == 80.0
    assert not bpos.get("cliche_ek_pruefen")
    assert bestellung["total_amount"] == bestellsumme(bestellung["items"]) \
        == round(bpos["total_price"] + 80.0, 2)

    ab = _bestellt(daten, bestellung["id"])
    assert ab["items"][0]["cliche_costs"] == 135.0
    # ... und das Angebot bleibt beim Kundenbetrag.
    assert daten.lesen(f"/api/sales-quotes/{angebot_id}")["items"][0]["cliche_costs"] == 135.0


@api
def test_api_direktes_angebot_klischee_ek_pruefen(daten):
    """Direkt angelegtes Angebot mit Klischee: der Einkauf ist nicht bekannt.
    Die Bestellung bekommt keinen Betrag und das Kennzeichen; je Lieferant
    eine Teilbestellung, beide melden sich in `cliche_ek_offen`."""
    from utils.pricing import bestellsumme
    a, b = daten.lieferant(), daten.lieferant()
    produkt = daten.artikel()
    positionen = [
        daten.position(produkt, position_number=1, purchase_price_per_1000=80.0,
                       cliche_costs=20.0, color_count=None,
                       supplier_id=a["id"], supplier_name=a["name"]),
        daten.position(produkt, position_number=2, purchase_price_per_1000=90.0, length=250,
                       cliche_costs=30.0, color_count=None,
                       supplier_id=b["id"], supplier_name=b["name"]),
        daten.position(produkt, position_number=3, purchase_price_per_1000=60.0, length=300,
                       color_count=None, supplier_id=a["id"], supplier_name=a["name"]),
    ]
    angebot = daten.angebot(positionen=positionen)
    daten.freigeben(angebot["id"])
    antwort = _bestellen(daten, angebot["id"])
    bestellungen = _bestellungen(daten, antwort)
    assert len(bestellungen) == 2

    offen = antwort.get("cliche_ek_offen")
    nummern = {bst["order_number"]: bst for bst in bestellungen}
    assert sorted((o["order_number"], o["article_name"]) for o in offen) == sorted(
        (bst["order_number"], produkt["name"]) for bst in bestellungen)
    for eintrag in offen:
        pos = next(p for p in nummern[eintrag["order_number"]]["items"]
                   if p["position_number"] == eintrag["position_number"])
        assert pos["cliche_ek_pruefen"] is True and pos["cliche_costs"] is None

    for bst in bestellungen:
        assert bst["total_amount"] == bestellsumme(bst["items"]) \
            == round(sum(p["total_price"] for p in bst["items"]), 2)
        for p in bst["items"]:
            if p["quote_position_number"] == 3:
                assert not p.get("cliche_ek_pruefen") and not p.get("cliche_costs")

    # Den Einkauf eintragen: Betrag und Kennzeichen werden gespeichert.
    bst = next(x for x in bestellungen if x["supplier_id"] == a["id"])
    items = bst["items"]
    for p in items:
        if p["quote_position_number"] == 1:
            p.update(cliche_costs=35.0, cliche_ek_pruefen=False)
    r = daten.s.put(f"{BASE_URL}/api/purchase-orders/{bst['id']}", json={"items": items},
                    timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    neu = daten.lesen(f"/api/purchase-orders/{bst['id']}")
    pos = next(p for p in neu["items"] if p["quote_position_number"] == 1)
    assert pos["cliche_costs"] == 35.0 and pos["cliche_ek_pruefen"] is False
    assert neu["total_amount"] == bestellsumme(neu["items"]) \
        == round(sum(p["total_price"] for p in neu["items"]) + 35.0, 2)

    # "Bestellt" wird nicht gesperrt; die AB traegt den Kundenbetrag.
    ab = _bestellt(daten, bst["id"])
    ab_pos = next(p for p in ab["items"] if p["quote_position_number"] == 1)
    assert ab_pos["cliche_costs"] == 20.0

    # Ohne Aenderung am Feld bleibt das Kennzeichen bei einem Speichern stehen.
    andere = next(x for x in bestellungen if x["supplier_id"] == b["id"])
    r = daten.s.put(f"{BASE_URL}/api/purchase-orders/{andere['id']}",
                    json={"items": andere["items"], "notes": "x"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert daten.lesen(f"/api/purchase-orders/{andere['id']}")["items"][0]["cliche_ek_pruefen"] \
        is True


@api
def test_api_ohne_klischee_keine_meldung(daten):
    lieferant = daten.lieferant()
    angebot = daten.angebot(positionen=[daten.position(
        daten.artikel(), purchase_price_per_1000=80.0, color_count=None,
        supplier_id=lieferant["id"], supplier_name=lieferant["name"])])
    daten.freigeben(angebot["id"])
    antwort = _bestellen(daten, angebot["id"])
    assert "cliche_ek_offen" not in antwort
    (bestellung,) = _bestellungen(daten, antwort)
    assert "cliche_ek_pruefen" not in {k for k, v in bestellung["items"][0].items() if v}


@api
def test_api_sammelbestellung_nimmt_das_kennzeichen_mit(daten):
    lieferant = daten.lieferant()
    bestellungen = []
    for cliche in (20.0, None):
        angebot = daten.angebot(positionen=[daten.position(
            daten.artikel(), purchase_price_per_1000=80.0, color_count=None, cliche_costs=cliche,
            supplier_id=lieferant["id"], supplier_name=lieferant["name"])])
        daten.freigeben(angebot["id"])
        bestellungen += _bestellungen(daten, _bestellen(daten, angebot["id"]))
    r = daten.s.post(f"{BASE_URL}/api/purchase-orders/combine", timeout=TIMEOUT,
                     json={"order_ids": [b["id"] for b in bestellungen]})
    assert r.status_code == 200, r.text
    sammel = r.json()
    daten.merken(f"/api/purchase-orders/{sammel['id']}")
    assert [bool(p.get("cliche_ek_pruefen")) for p in sammel["items"]] == [True, False]


# ---------------------------------------------------------------------------
# Teil 4: das Skript gegen eine Wegwerf-Datenbank
# ---------------------------------------------------------------------------

braucht_mongo = pytest.mark.skipif(not os.environ.get("MONGO_URL"), reason="MONGO_URL fehlt")


def _wegwerf(ablauf):
    """``ablauf(db)`` gegen eine eigene, danach geloeschte Datenbank."""
    from motor.motor_asyncio import AsyncIOMotorClient

    name = "wawi_klischee_" + uuid.uuid4().hex[:8]

    async def lauf():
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

    return asyncio.run(lauf())


def _pos(nr, **felder):
    pos = {"id": f"p{nr}", "position_number": nr, "quote_position_number": nr,
           "article_name": "Beutel", "quantity": 1000, "purchase_price_per_1000": 100.0,
           "total_price": 100.0}
    pos.update(felder)
    return pos


def _best(oid, status="draft", items=(), **felder):
    best = {"id": oid, "order_number": f"BEST-{oid}", "status": status, "sales_quote_id": "q1",
            "items": list(items), "total_amount": 0.0}
    best.update(felder)
    return best


BESTAND = [
    # bekannt aus der Bestellposition, weicht ab
    _best("o1", items=[_pos(1, cliche_costs=100.0, cliche_costs_original=80.0)],
          total_amount=200.0),
    # bekannt erst ueber die Angebotsposition (quote_position_number 2)
    _best("o2", status="pending", items=[_pos(1, quote_position_number=2, cliche_costs=50.0)],
          total_amount=150.0),
    # unbekannt: Angebotsposition 3 gibt es zweimal
    _best("o3", items=[_pos(1, quote_position_number=3, cliche_costs=30.0)], total_amount=130.0),
    # abgeschickt: nur gezaehlt
    _best("o4", status="ordered", items=[_pos(1, cliche_costs=100.0, cliche_costs_original=80.0)],
          total_amount=200.0),
    # zusammengefuehrt, ohne Angebot: aussen vor
    _best("o5", items=[_pos(1, cliche_costs=100.0, cliche_costs_original=80.0)],
          merged_into="BEST-x", total_amount=200.0),
    _best("o6", items=[_pos(1, cliche_costs=100.0, cliche_costs_original=80.0)],
          sales_quote_id=None, total_amount=200.0),
    # stimmt schon / kein Klischee
    _best("o7", items=[_pos(1, cliche_costs=80.0, cliche_costs_original=80.0)],
          total_amount=180.0),
    _best("o8", items=[_pos(1)], total_amount=100.0),
]

ANGEBOT = {"id": "q1", "quote_number": "ANG-1", "items": [
    {"position_number": 2, "cliche_costs": 60.0, "cliche_costs_original": 40.0},
    {"position_number": 3, "cliche_costs": 30.0, "cliche_costs_original": 20.0},
    {"position_number": 3, "cliche_costs": 30.0, "cliche_costs_original": 25.0},
]}


@braucht_mongo
def test_skript_probe_apply_und_zweiter_lauf():
    from scripts.repair_klischee_bestellungen import reparieren

    async def ablauf(db):
        await db.purchase_orders.insert_many([dict(b) for b in BESTAND])
        await db.sales_quotes.insert_one(dict(ANGEBOT))
        zeilen = []
        probe = await reparieren(db, ausgabe=zeilen.append)
        nach_probe = {d["id"]: d async for d in db.purchase_orders.find({}, {"_id": 0})}
        erster = await reparieren(db, anwenden=True, ausgabe=lambda *_: None)
        docs = {d["id"]: d async for d in db.purchase_orders.find({}, {"_id": 0})}
        zweiter = await reparieren(db, anwenden=True, ausgabe=lambda *_: None)
        return probe, zeilen, nach_probe, erster, docs, zweiter

    probe, zeilen, nach_probe, erster, docs, zweiter = _wegwerf(ablauf)

    # Probelauf: meldet, schreibt nichts, ASCII-taugliche Ausgabe.
    assert all(d == next(b for b in BESTAND if b["id"] == i) for i, d in nach_probe.items())
    assert probe == erster
    assert all(z.isascii() for z in zeilen), zeilen
    assert any("BEST-o1" in z and "->" in z for z in zeilen), zeilen

    assert sorted(k[:2] for k in erster["korrigiert"]) == [("BEST-o1", 1), ("BEST-o2", 1)]
    assert [k[:2] for k in erster["unbekannt"]] == [("BEST-o3", 1)]
    assert [k[:2] for k in erster["abgeschickt"]] == [("BEST-o4", 1)]
    assert erster["abgeschickt"][0][2:] == (100.0, 80.0)

    # Mit --apply: Betrag und total_amount korrigiert, unbekannte gekennzeichnet.
    assert docs["o1"]["items"][0]["cliche_costs"] == 80.0
    assert docs["o1"]["total_amount"] == 180.0
    assert docs["o2"]["items"][0]["cliche_costs"] == 40.0
    assert docs["o2"]["total_amount"] == 140.0
    assert docs["o3"]["items"][0]["cliche_costs"] == 30.0
    assert docs["o3"]["items"][0]["cliche_ek_pruefen"] is True
    assert docs["o3"]["total_amount"] == 130.0
    for unveraendert in ("o4", "o5", "o6", "o7", "o8"):
        assert docs[unveraendert] == next(b for b in BESTAND if b["id"] == unveraendert)

    # Zweiter Lauf: nichts zu tun (die abgeschickte bleibt gezaehlt).
    assert zweiter["korrigiert"] == [] and zweiter["unbekannt"] == []
    assert [k[:2] for k in zweiter["abgeschickt"]] == [("BEST-o4", 1)]


@braucht_mongo
def test_skript_schreibt_nur_auf_den_gelesenen_wert():
    """Aendert jemand den Betrag zwischen Lesen und Schreiben, bleibt sein Wert."""
    from scripts import repair_klischee_bestellungen as m

    async def ablauf(db):
        await db.purchase_orders.insert_many([dict(BESTAND[0]), dict(BESTAND[2])])
        await db.sales_quotes.insert_one(dict(ANGEBOT))
        echte_suche = m._kandidaten

        async def dazwischen(db_, nur):
            docs = await echte_suche(db_, nur)
            await db_.purchase_orders.update_many(
                {}, {"$set": {"items.0.cliche_costs": 99.0}})
            return docs

        m._kandidaten = dazwischen
        try:
            ergebnis = await m.reparieren(db, anwenden=True, ausgabe=lambda *_: None)
        finally:
            m._kandidaten = echte_suche
        return ergebnis, {d["id"]: d async for d in db.purchase_orders.find({}, {"_id": 0})}

    ergebnis, docs = _wegwerf(ablauf)
    assert docs["o1"]["items"][0]["cliche_costs"] == 99.0
    assert docs["o1"]["total_amount"] == 200.0
    assert docs["o3"]["items"][0]["cliche_costs"] == 99.0
    assert "cliche_ek_pruefen" not in docs["o3"]["items"][0]
    assert ergebnis["uebersprungen"] == 2


@braucht_mongo
def test_skript_nur_eine_bestellung():
    from scripts.repair_klischee_bestellungen import reparieren

    async def ablauf(db):
        await db.purchase_orders.insert_many([dict(b) for b in BESTAND])
        await db.sales_quotes.insert_one(dict(ANGEBOT))
        ergebnis = await reparieren(db, anwenden=True, ausgabe=lambda *_: None, nur="BEST-o2")
        return ergebnis, {d["id"]: d async for d in db.purchase_orders.find({}, {"_id": 0})}

    ergebnis, docs = _wegwerf(ablauf)
    assert [k[:2] for k in ergebnis["korrigiert"]] == [("BEST-o2", 1)]
    assert docs["o1"]["items"][0]["cliche_costs"] == 100.0
    assert docs["o2"]["items"][0]["cliche_costs"] == 40.0
