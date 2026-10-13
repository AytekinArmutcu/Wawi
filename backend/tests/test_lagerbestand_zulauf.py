"""Zulauf im Lagerbestand: nachbestellte, noch nicht eingelagerte Ware.

`GET /internal-warehouse-stock` meldet je Zeile `zulauf` (Bestellungen auf
den Lager-Kunden in `ordered`/`delivered`, Positionen noch nicht an die
Logistik gegeben) und `zulauf_menge`, in `totals` die Summe `zulauf`
(CLAUDE.md §5.5c). Der Zulauf ist **kein Bestand**: `offen` und die Warnstufe
bleiben davon unberührt.

Jeder Test bringt seine Daten mit (§8). Die Bestellungen gehen am Ende samt AB
und Verpackungspositionen direkt über die Datenbank
(`bestellungen_direkt_entfernen`, braucht `MONGO_URL`/`DB_NAME`) - eine
bestellte Bestellung loescht die API nicht mehr (§5.5d).

Dazu Unit-Tests fuer die Liefer-KW (`utils/kalenderwoche.liefer_kw`).
"""
import os
import sys
import uuid

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from _testdaten import (  # noqa: E402
    BASE_URL, TIMEOUT, Testdaten, artikelnummer, bestellungen_direkt_entfernen, sitzung,
)
from utils.kalenderwoche import liefer_kw  # noqa: E402

MARKE = "TEST_Zulauf"


# ---------------------------------------------------------------- Liefer-KW

def test_liefer_kw_aus_dem_bestellkopf():
    assert liefer_kw({"delivery_week": 45, "delivery_year": 2026}) == (45, 2026)
    # Als Text gespeichert ist dieselbe Angabe.
    assert liefer_kw({"delivery_week": "7", "delivery_year": "2027"}) == (7, 2027)


def test_liefer_kw_aus_dem_versanddatum():
    # 2026-11-04 ist ein Mittwoch in KW 45.
    assert liefer_kw({"shipping_date": "2026-11-04"}) == (45, 2026)
    # Ein lesbares Versanddatum geht vor, wie im Produktionsplan.
    assert liefer_kw({"shipping_date": "2026-11-04T00:00:00",
                      "delivery_week": 50, "delivery_year": 2026}) == (45, 2026)
    # Jahreswechsel: der 2027-01-01 gehoert zur ISO-KW 53 von 2026.
    assert liefer_kw({"shipping_date": "2027-01-01"}) == (53, 2026)


def test_liefer_kw_ohne_angabe():
    assert liefer_kw({}) == (None, None)
    assert liefer_kw({"delivery_week": None, "delivery_year": None}) == (None, None)
    assert liefer_kw({"delivery_week": "", "delivery_year": ""}) == (None, None)
    # Ein unlesbares Versanddatum faellt auf den Kopf zurueck - und der ist leer.
    assert liefer_kw({"shipping_date": "irgendwann"}) == (None, None)


# ------------------------------------------------------------ Integration

@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    d = Testdaten(sitzung(), MARKE)
    d.bestellungen = []
    yield d
    # Erst die Bestellungen (samt AB und Verpackungspositionen), dann der Rest
    # ueber die API - sonst hinge an Produkt und Lieferant noch ein Beleg, und
    # der Lieferant bliebe nur gesperrt statt geloescht (§5.12a).
    bestellungen_direkt_entfernen(d.bestellungen)
    d.aufraeumen()


@pytest.fixture(scope="module")
def lieferant(daten):
    return daten.lieferant()


@pytest.fixture(scope="module")
def lager_id(daten):
    return _bestand(daten)["warehouse_customer"]["id"]


def _bestand(daten) -> dict:
    r = daten.s.get(f"{BASE_URL}/api/internal-warehouse-stock", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _zeile(daten, artikel) -> dict | None:
    variante = artikel["variants"][0]["id"]
    return next((z for z in _bestand(daten)["items"]
                 if z["article_id"] == artikel["id"] and z["variant_id"] == variante), None)


def _lagerware(daten) -> dict:
    """Ein Produkt mit genau einem Artikel (Variante), wie eine Lagerware."""
    return daten.artikel(variants=[{
        "id": str(uuid.uuid4()),
        "article_number_7": artikelnummer("9"),
        "material": "PE", "material_thickness": 50.0,
        "width": 100.0, "length": 200.0,
    }])


def _nachbestellen(daten, lieferant, lager_id, artikel, menge, kw=None, jahr=None) -> dict:
    """Wie „Nachbestellen" im Lagerbestand-Tab (`useStockData.reorder`):
    Bestellung im Entwurf auf den Lager-Kunden."""
    variante = artikel["variants"][0]
    r = daten.s.post(f"{BASE_URL}/api/purchase-orders/quick-create", timeout=TIMEOUT, json={
        "customer_id": lager_id,
        "supplier_id": lieferant["id"],
        "delivery_week": kw,
        "delivery_year": jahr,
        "status_target": "draft",
        "items": [{
            "position_number": 1,
            "article_id": artikel["id"],
            "article_name": artikel["name"],
            "variant_id": variante["id"],
            "variant_number": variante["article_number_7"],
            "is_stock_item": True,
            "quantity": menge,
            "purchase_price_per_1000": 50.0,
        }],
    })
    assert r.status_code == 200, r.text
    bestellung = r.json()
    daten.bestellungen.append(bestellung["order_id"])
    daten.merken(f"/api/purchase-orders/{bestellung['order_id']}")
    return bestellung


def _bestellt(daten, order_id):
    r = daten.s.put(f"{BASE_URL}/api/purchase-orders/{order_id}", timeout=TIMEOUT,
                    json={"status": "ordered"})
    assert r.status_code == 200, r.text


def test_entwurf_ist_kein_zulauf(daten, lieferant, lager_id):
    artikel = _lagerware(daten)
    _nachbestellen(daten, lieferant, lager_id, artikel, 20000, 45, 2026)

    # Weder Bestand noch Stammsatz und nur ein Entwurf: keine Zeile.
    assert _zeile(daten, artikel) is None


def test_bestellte_ware_steht_im_zulauf(daten, lieferant, lager_id):
    artikel = _lagerware(daten)
    r = daten.s.post(f"{BASE_URL}/api/stock-articles", timeout=TIMEOUT, json={
        "article_id": artikel["id"], "variant_id": artikel["variants"][0]["id"],
        "price_per_1000": 90.0, "min_stock": 5000})
    assert r.status_code == 200, r.text
    daten.merken(f"/api/stock-articles/{r.json()['id']}")

    bestellung = _nachbestellen(daten, lieferant, lager_id, artikel, 20000, 45, 2026)
    zeile = _zeile(daten, artikel)
    assert zeile["zulauf"] == [] and zeile["zulauf_menge"] == 0, zeile

    _bestellt(daten, bestellung["order_id"])
    stand = _bestand(daten)
    zeile = next(z for z in stand["items"] if z["article_id"] == artikel["id"])
    assert zeile["zulauf"] == [{
        "order_id": bestellung["order_id"],
        "order_number": bestellung["order_number"],
        "supplier_name": lieferant["name"],
        "position_number": 1,
        "quantity": 20000,
        "delivery_week": 45,
        "delivery_year": 2026,
        "im_wareneingang": False,
    }]
    assert zeile["zulauf_menge"] == 20000
    assert stand["totals"]["zulauf"] >= 20000
    # Kein Bestand: die Lagerware bleibt leer, die Warnung bleibt stehen.
    assert zeile["offen"] == 0
    assert zeile["stock_level"] == "empty"


def test_zulauf_ohne_bestand_und_stammsatz_bekommt_eine_zeile(daten, lieferant, lager_id):
    artikel = _lagerware(daten)
    bestellung = _nachbestellen(daten, lieferant, lager_id, artikel, 7500, 46, 2026)
    _bestellt(daten, bestellung["order_id"])

    zeile = _zeile(daten, artikel)
    assert zeile is not None
    assert zeile["article_name"] == artikel["name"]
    assert zeile["variant_number"] == artikel["variants"][0]["article_number_7"]
    assert zeile["stock_article"] is None
    assert zeile["stock_level"] == "unmanaged"
    assert all(zeile[s] == 0 for s in ("offen", "in_verpackung", "fertig"))
    assert zeile["item_count"] == 0 and zeile["positions"] == []
    assert zeile["zulauf_menge"] == 7500
    assert [e["order_number"] for e in zeile["zulauf"]] == [bestellung["order_number"]]


def test_zulauf_nach_kw_sortiert_ohne_kw_zuletzt(daten, lieferant, lager_id):
    artikel = _lagerware(daten)
    spaet = _nachbestellen(daten, lieferant, lager_id, artikel, 1000, 50, 2026)
    ohne = _nachbestellen(daten, lieferant, lager_id, artikel, 3000)
    frueh = _nachbestellen(daten, lieferant, lager_id, artikel, 2000, 45, 2026)
    naechstes_jahr = _nachbestellen(daten, lieferant, lager_id, artikel, 4000, 2, 2027)
    for b in (spaet, ohne, frueh, naechstes_jahr):
        _bestellt(daten, b["order_id"])

    zeile = _zeile(daten, artikel)
    assert [e["order_number"] for e in zeile["zulauf"]] == [
        frueh["order_number"], spaet["order_number"],
        naechstes_jahr["order_number"], ohne["order_number"]]
    assert zeile["zulauf"][-1]["delivery_week"] is None
    assert zeile["zulauf"][-1]["delivery_year"] is None
    assert zeile["zulauf_menge"] == 10000


def test_wareneingang_beendet_den_zulauf(daten, lieferant, lager_id):
    artikel = _lagerware(daten)
    bestellung = _nachbestellen(daten, lieferant, lager_id, artikel, 12000, 47, 2026)
    oid = bestellung["order_id"]
    _bestellt(daten, oid)

    # Lieferung im Produktionsplan, dann Ist-Menge im Wareneingang erfasst:
    # die Ware ist da, aber noch nicht an die Logistik gegeben.
    for r in (
        daten.s.put(f"{BASE_URL}/api/production-plan/{oid}/items/0/delivered-quantity",
                    json={"delivered_quantity": 12000}, timeout=TIMEOUT),
        daten.s.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT,
                    json={"items": [{"order_id": oid, "item_index": 0,
                                     "delivered_quantity": 12000}]}),
    ):
        assert r.status_code == 200, r.text
    zeile = _zeile(daten, artikel)
    assert zeile["zulauf_menge"] == 12000
    assert zeile["zulauf"][0]["im_wareneingang"] is True
    assert zeile["offen"] == 0

    # An die Logistik: jetzt Bestand, kein Zulauf mehr - nie beides zugleich.
    r = daten.s.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", timeout=TIMEOUT,
                     json={"items": [{"order_id": oid, "item_index": 0}]})
    assert r.status_code == 200, r.text
    zeile = _zeile(daten, artikel)
    assert zeile["zulauf"] == [] and zeile["zulauf_menge"] == 0
    assert zeile["offen"] == 12000
