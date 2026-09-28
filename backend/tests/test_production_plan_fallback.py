"""Produktionsplan: bestellte Bestellung ohne Liefer-KW und ohne Versanddatum.

Sie erscheint in der **aktuellen** Woche als Restzeile (Rueckfall), in einer
anderen Woche nicht, und ohne Wochenfilter ebenfalls.

Bis 2026-09-28 las die Datei BEST-2026-00001 der Emergent-Sandbox und lud
`.env`-Dateien unter /app/. Jetzt legt sie ihre Bestellung selbst an und
setzt sie auf "bestellt".
"""
from datetime import date

import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture(scope="module")
def bestellung():
    d = Testdaten(sitzung(), "TEST_Plan_Rueckfall")
    lieferant = d.lieferant()
    angebot = d.angebot(positionen=[d.position(
        d.artikel(), quantity=10000, purchase_price_per_1000=30.0,
        supplier_id=lieferant["id"], supplier_name=lieferant["name"])])
    d.freigeben(angebot["id"])
    best = d.bestellen(angebot["id"])
    assert not best.get("delivery_week") and not best.get("shipping_date"), \
        "Die Bestellung soll ohne Liefer-KW und Versanddatum entstehen"
    r = d.s.put(f"{BASE_URL}/api/purchase-orders/{best['id']}", json={"status": "ordered"},
                timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    yield d, best
    d.aufraeumen()


def _plan(d, **params):
    r = d.s.get(f"{BASE_URL}/api/production-plan", params=params, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()


def _treffer(eintraege, best):
    return [e for e in eintraege if e.get("order_number") == best["order_number"]]


def test_production_plan_shows_ordered_no_kw_order_in_current_week(bestellung):
    d, best = bestellung
    iso_year, iso_week, _ = date.today().isocalendar()
    treffer = _treffer(_plan(d, week=iso_week, year=iso_year), best)
    assert treffer, f"{best['order_number']} fehlt in KW {iso_week}/{iso_year}"
    e = treffer[0]
    assert (e.get("delivery_week"), e.get("delivery_year")) == (iso_week, iso_year)
    assert e.get("is_remainder") is True
    assert e.get("quantity") == 10000
    assert (e.get("total_delivered") or 0) == 0


def test_production_plan_ordered_no_kw_not_in_other_week(bestellung):
    d, best = bestellung
    iso_year, iso_week, _ = date.today().isocalendar()
    andere = iso_week - 2 if iso_week > 2 else iso_week + 2
    assert not _treffer(_plan(d, week=andere, year=iso_year), best)


def test_production_plan_without_week_filter_lists_order(bestellung):
    d, best = bestellung
    assert _treffer(_plan(d), best)
