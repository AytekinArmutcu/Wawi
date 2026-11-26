"""
Kein Angebot ohne Verkaufspreis - fuer jedes Angebot (seit 2026-11-26).

Bis dahin sperrte `sales.assert_verkaufspreise` Freigabe, Versand und AB nur
bei Angeboten aus einer Einkaufsanfrage. Der Betreiber hat keine gewollten
Gratis-Positionen; eine Position zu 0 ist ein vergessener Preis und endet in
einer Rechnung ueber 0. Jetzt gilt die Sperre auf jedem Weg (Direktanlage,
Verkaufsanfrage, Einkaufsanfrage, Kopie, Sammelangebot - die letzten beiden
ueber die Freigabe).

Dazu die Luecke der freigegebenen Staffel: hatte die gewaehlte Variante keinen
VK, galt bisher, dass *irgendeine* Variante einen hat - die Rechnung fiel dann
auf den flachen Preis zurueck (die Basis-Staffel) oder auf 0.

Ausgenommen: abgewaehlte Positionen; vor der Freigabe eine Position, der nur
einzelne Staffeln ohne Preis fehlen. Lagerware ist seit 2026-11-26 nicht mehr
ausgenommen - ein Stammsatz ohne Festpreis gab sie sonst zu 0 frei.

Nie `send-email` mit Empfaenger (CLAUDE.md 5.9): ohne Empfaenger kommt die
Sperre als erste Pruefung (409), danach erst die fehlende Adresse (400).
"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "test-secret")

from utils.pricing import ohne_verkaufspreis  # noqa: E402
from _node import js_aufrufen  # noqa: E402

VK = 120.0


def _varianten(vk_klein=VK, vk_gross=None):
    return [{"quantity": 10000, "is_base": True, "selected_vk_per_1000": vk_klein},
            {"quantity": 20000, "selected_vk_per_1000": vk_gross}]


# (Position, erwartet)
FAELLE = [
    ({"quantity": 1000, "price_per_1000": 0}, True),
    ({"quantity": 1000, "price_per_1000": VK}, False),
    ({"quantity": 1000, "price_per_1000": 0, "sales_price_per_1000": VK}, False),
    ({"quantity": 1000, "price_per_1000": 0, "total_price": 120}, False),       # rueckrechenbar
    # Lagerware zaehlt seit 2026-11-26 wie jede Position: ihr Festpreis
    ({"quantity": 1000, "price_per_1000": 0, "is_stock_item": True}, True),
    ({"quantity": 1000, "price_per_1000": 45.5, "is_stock_item": True}, False),
    ({"quantity": 1000, "price_per_1000": 0, "is_stock_item": True, "approved": False}, False),
    ({"quantity": 1000, "price_per_1000": 0, "approved": False}, False),
    # vor der Freigabe: eine Staffel ohne VK ist keine Position ohne VK
    ({"quantity": 10000, "price_per_1000": 0, "variants": _varianten()}, False),
    ({"quantity": 10000, "price_per_1000": 0, "variants": _varianten(None, 110)}, False),
    ({"quantity": 10000, "price_per_1000": 0, "variants": _varianten(None, None)}, True),
    # nach der Freigabe zaehlt die gewaehlte Staffel
    ({"quantity": 10000, "price_per_1000": VK, "selected_quantity": 20000,
      "variants": _varianten()}, True),
    ({"quantity": 10000, "price_per_1000": VK, "selected_quantity": 10000,
      "variants": _varianten()}, False),
    ({"quantity": 10000, "price_per_1000": VK, "selected_quantity": "20000",
      "variants": _varianten(VK, 110)}, False),
    ({"quantity": 10000, "price_per_1000": VK, "selected_quantity": 30000,
      "variants": _varianten(VK, 110)}, True),                                   # keine Variante
    # ohne Varianten: die Menge aendert nichts
    ({"quantity": 1000, "price_per_1000": VK, "selected_quantity": 2000}, False),
    # mehrere Varianten derselben Menge: die zur Spezifikation passende
    ({"quantity": 10000, "material": "pe", "selected_quantity": 10000,
      "variants": [{"quantity": 10000, "material": "pp", "selected_vk_per_1000": VK},
                   {"quantity": 10000, "material": "pe"}]}, True),
    ({"quantity": 10000, "material": "pe", "selected_quantity": 10000,
      "variants": [{"quantity": 10000, "material": "pp"},
                   {"quantity": 10000, "material": "pe", "selected_vk_per_1000": VK}]}, False),
    ({"quantity": 1000, "price_per_1000": "abc"}, True),
]


@pytest.mark.parametrize("position,erwartet", FAELLE)
def test_regel(position, erwartet):
    assert ohne_verkaufspreis(position) is erwartet


def test_browser_entscheidet_gleich():
    js = js_aufrufen("components/sales/quote/verkaufspreis.js", "ohneVerkaufspreis",
                     [[p] for p, _ in FAELLE])
    assert js == [ohne_verkaufspreis(p) for p, _ in FAELLE]


def test_jedes_angebot_wird_gesperrt():
    from fastapi import HTTPException
    from routes.sales import assert_verkaufspreise
    with pytest.raises(HTTPException) as fehler:
        assert_verkaufspreise({"items": [{"position_number": 3, "price_per_1000": 0}]}, "Die Freigabe")
    assert fehler.value.status_code == 409 and "Position 3" in fehler.value.detail


# ---------------------------------------------------------------------------
# Ueber die API
# ---------------------------------------------------------------------------

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    from _testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_AngebotOhneVK")
    yield d
    d.aufraeumen()


def _ok(r):
    assert r.status_code in (200, 201), f"{r.request.method} {r.url}: {r.status_code} {r.text[:300]}"
    return r.json()


def _post(daten, pfad, rumpf=None):
    from _testdaten import TIMEOUT
    return daten.s.post(f"{BASE_URL}{pfad}", json=rumpf, timeout=TIMEOUT)


def _speichern(daten, qid, items):
    from _testdaten import TIMEOUT
    _ok(daten.s.put(f"{BASE_URL}/api/sales-quotes/{qid}", json={"items": items}, timeout=TIMEOUT))


def _gesperrt(daten, qid, position="1"):
    for pfad, rumpf in ((f"/api/sales-quotes/{qid}/approve", None),
                        (f"/api/sales-quotes/{qid}/convert-to-confirmation", None),
                        (f"/api/sales-quotes/{qid}/send-email", {})):
        r = _post(daten, pfad, rumpf)
        assert r.status_code == 409, f"{pfad}: {r.status_code} {r.text[:200]}"
        assert f"Position {position}" in r.json()["detail"] and "Verkaufspreis" in r.json()["detail"]


def _frei(daten, qid):
    r = _post(daten, f"/api/sales-quotes/{qid}/send-email", {})
    assert r.status_code == 400, f"Versand-Vorpruefung: {r.status_code} {r.text[:200]}"
    r = _post(daten, f"/api/sales-quotes/{qid}/approve")
    assert r.status_code == 200, r.text[:300]


def _freigabe_wie_dialog(daten, qid, je_position=None):
    """Wie `ApprovalModal`: GET-Stand, Auswahl je Position, PUT, approve."""
    items = daten.lesen(f"/api/sales-quotes/{qid}")["items"]
    for item in items:
        item["approved"] = True
        item.update((je_position or {}).get(item["position_number"], {}))
    _speichern(daten, qid, items)
    return _post(daten, f"/api/sales-quotes/{qid}/approve")


def test_direktangebot_ohne_vk_gesperrt_nach_eintragen_frei(daten):
    ang = daten.angebot(positionen=[daten.position(daten.artikel(), price_per_1000=0)])
    _gesperrt(daten, ang["id"])
    items = daten.lesen(f"/api/sales-quotes/{ang['id']}")["items"]
    items[0].update(price_per_1000=VK, unit_price=VK / 1000, total_price=600.0)
    _speichern(daten, ang["id"], items)
    _frei(daten, ang["id"])
    ab = _ok(_post(daten, f"/api/sales-quotes/{ang['id']}/convert-to-confirmation"))
    daten.merken(f"/api/order-confirmations/{ab['confirmation_id']}")


def test_abgewaehlte_position_sperrt_nicht(daten):
    artikel = daten.artikel()
    ang = daten.angebot(positionen=[
        daten.position(artikel, position_number=1, price_per_1000=VK),
        daten.position(artikel, position_number=2, price_per_1000=0, width=300)])
    _gesperrt(daten, ang["id"], position="2")
    r = _freigabe_wie_dialog(daten, ang["id"], {2: {"approved": False}})
    assert r.status_code == 200, r.text[:300]


def test_lagerware_ohne_preis_gesperrt_mit_preis_frei(daten):
    """Lagerware ohne Festpreis (Stammsatz ohne Preis): gesperrt wie jede
    Position. Den Preis traegt man im Angebot ein (er bleibt dort bearbeitbar,
    nur die Spezifikation ist gesperrt, CLAUDE.md 5.5c)."""
    artikel = daten.artikel()
    ang = daten.angebot(positionen=[
        daten.position(artikel, position_number=1, price_per_1000=VK),
        daten.position(artikel, position_number=2, price_per_1000=0, width=400,
                       is_stock_item=True)])
    gelesen = daten.lesen(f"/api/sales-quotes/{ang['id']}")["items"]
    assert gelesen[1]["is_stock_item"] is True and gelesen[1]["variants"] == []
    _gesperrt(daten, ang["id"], position="2")
    gelesen[1].update(price_per_1000=45.5, unit_price=0.0455, total_price=227.5)
    _speichern(daten, ang["id"], gelesen)
    _frei(daten, ang["id"])
    ab = _ok(_post(daten, f"/api/sales-quotes/{ang['id']}/convert-to-confirmation"))
    daten.merken(f"/api/order-confirmations/{ab['confirmation_id']}")


def test_freigabe_zaehlt_die_gewaehlte_staffel(daten):
    lieferant = daten.lieferant()
    pos = daten.position(daten.artikel(), quantity=10000, price_per_1000=VK,
                         supplier_id=lieferant["id"], supplier_name=lieferant["name"],
                         staffed_prices=[{"quantity": 10000}, {"quantity": 20000}],
                         variants=[
                             {"quantity": 10000, "is_base": True, "material": "pe",
                              "material_thickness": 50, "selected_vk_per_1000": VK},
                             {"quantity": 20000, "material": "pe", "material_thickness": 50}])
    ang = daten.angebot(positionen=[pos])
    # vor der Freigabe: nur eine Staffel ohne Preis - Versand geht
    r = _post(daten, f"/api/sales-quotes/{ang['id']}/send-email", {})
    assert r.status_code == 400, r.text[:200]
    r = _freigabe_wie_dialog(daten, ang["id"], {1: {"selected_quantity": 20000}})
    assert r.status_code == 409 and "Position 1" in r.json()["detail"], r.text[:200]
    r = _freigabe_wie_dialog(daten, ang["id"], {1: {"selected_quantity": 10000}})
    assert r.status_code == 200, r.text[:300]


def test_angebot_aus_der_verkaufsanfrage(daten):
    va = daten.verkaufsanfrage(positionen=[daten.position(
        daten.artikel(), quantity=10000, price_per_1000=0, staffed_prices=[{"quantity": 10000}])])
    q = _ok(_post(daten, f"/api/sales-inquiries/{va['id']}/convert-to-quote"))
    daten.merken(f"/api/sales-quotes/{q['quote_id']}")
    _gesperrt(daten, q["quote_id"])
    q2 = _ok(_post(daten, f"/api/sales-inquiries/{va['id']}/convert-to-quote",
                   {"items": [{"position_number": 1, "price_per_1000": VK}]}))
    daten.merken(f"/api/sales-quotes/{q2['quote_id']}")
    _frei(daten, q2["quote_id"])
