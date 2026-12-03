"""
Kein Angebot ohne Menge (Preis je Kombination, Schritt C, CLAUDE.md 5.4).

Preiszeilen gibt es seit 2026-11-27 auch ohne Menge; ein Angebot aus einer
Einkaufsanfrage ohne Menge traegt dann keine. Freigabe, Versand und AB
antworten deshalb mit 409, solange eine Position keine wirksame Menge hat
(`utils.pricing.ohne_menge`) - an denselben drei Stellen wie die Sperre ohne
Verkaufspreis (`sales.assert_mengen` direkt hinter `assert_verkaufspreise`).

Nie `send-email` mit Empfaenger (CLAUDE.md 5.9): ohne Empfaenger kommt die
Sperre vor der fehlenden Adresse (409 vor 400).
"""
import ast
import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "test-secret")

from utils.pricing import ohne_menge, positionen_ohne_menge  # noqa: E402
from _node import js_aufrufen  # noqa: E402

FAELLE = [
    ({"quantity": 10000}, False),
    ({"quantity": 0}, True),
    ({"quantity": None}, True),
    ({}, True),
    ({"quantity": "abc"}, True),
    ({"quantity": "20000"}, False),
    ({"quantity": 0, "selected_quantity": 20000}, False),       # freigegebene Menge zaehlt
    ({"quantity": 10000, "selected_quantity": 0}, True),
    ({"quantity": 0, "approved": False}, False),                # abgewaehlt
    ({"quantity": 0, "is_stock_item": True}, True),             # Lagerware wie jede Position
    ({"quantity": 0, "variants": [{"quantity": None, "selected_vk_per_1000": 90,
                                   "key_version": 2}]}, True),
]


@pytest.mark.parametrize("position,erwartet", FAELLE)
def test_regel(position, erwartet):
    assert ohne_menge(position) is erwartet


def test_browser_entscheidet_gleich():
    js = js_aufrufen("components/sales/quote/verkaufspreis.js", "ohneMenge",
                     [[p] for p, _ in FAELLE])
    assert js == [ohne_menge(p) for p, _ in FAELLE]


def test_positionsnummern():
    assert positionen_ohne_menge([{"position_number": 1, "quantity": 5},
                                  {"position_number": 4, "quantity": 0},
                                  {"quantity": 0}]) == [4, 3]


def test_meldung():
    from fastapi import HTTPException
    from routes.sales import assert_mengen
    with pytest.raises(HTTPException) as fehler:
        assert_mengen({"items": [{"position_number": 2, "quantity": 0}]}, "Die Freigabe")
    assert fehler.value.status_code == 409
    assert fehler.value.detail == ("Die Freigabe geht nicht: Position 2 hat keine Menge. "
                                   "Bitte im Angebot die Menge eintragen.")
    assert_mengen({"items": [{"position_number": 2, "quantity": 5}]}, "Die Freigabe")


# ---------------------------------------------------------------------------
# Sucher: dieselben drei Stellen wie die VK-Sperre, direkt dahinter
# ---------------------------------------------------------------------------

ENDPUNKTE = ("approve_sales_quote", "convert_quote_to_confirmation", "send_sales_quote_email")


def _aufrufe(funktion) -> list:
    """Namen der aufgerufenen Funktionen in Quelltextreihenfolge."""
    namen = []
    for knoten in ast.walk(funktion):
        if isinstance(knoten, ast.Call):
            ziel = knoten.func
            name = ziel.id if isinstance(ziel, ast.Name) else getattr(ziel, "attr", None)
            if name:
                namen.append((knoten.lineno, knoten.col_offset, name))
    return [n for _, _, n in sorted(namen)]


@pytest.mark.parametrize("name", ENDPUNKTE)
def test_sperre_direkt_hinter_der_vk_sperre(name):
    baum = ast.parse((BACKEND / "routes" / "sales.py").read_text(encoding="utf-8"))
    funktion = next(k for k in ast.walk(baum)
                    if isinstance(k, ast.AsyncFunctionDef) and k.name == name)
    aufrufe = _aufrufe(funktion)
    assert "assert_mengen" in aufrufe, name
    i = aufrufe.index("assert_verkaufspreise")
    assert aufrufe[i + 1] == "assert_mengen", name
    # vor Empfaengerpruefung, Bremse und Rendern
    for spaeter in ("pruefe_empfaenger_liste", "pruefen", "generate_sales_quote_html",
                    "recalculate_quote_totals", "ab_aus_angebot"):
        if spaeter in aufrufe:
            assert aufrufe.index(spaeter) > aufrufe.index("assert_mengen"), (name, spaeter)


# ---------------------------------------------------------------------------
# Ueber die API
# ---------------------------------------------------------------------------

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    from _testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_AngebotOhneMenge")
    yield d
    d.aufraeumen()


def _post(daten, pfad, rumpf=None):
    from _testdaten import TIMEOUT
    return daten.s.post(f"{BASE_URL}{pfad}", json=rumpf, timeout=TIMEOUT)


def test_direktangebot_ohne_menge_gesperrt_mit_menge_frei(daten):
    from _testdaten import TIMEOUT
    ang = daten.angebot(positionen=[daten.position(daten.artikel(), quantity=0,
                                                   price_per_1000=120.0, staffed_prices=[])])
    qid = ang["id"]
    for pfad, rumpf in ((f"/api/sales-quotes/{qid}/approve", None),
                        (f"/api/sales-quotes/{qid}/convert-to-confirmation", None),
                        (f"/api/sales-quotes/{qid}/send-email", {})):
        r = _post(daten, pfad, rumpf)
        assert r.status_code == 409, f"{pfad}: {r.status_code} {r.text[:200]}"
        assert "Position 1 hat keine Menge" in r.json()["detail"], r.text[:200]

    items = daten.lesen(f"/api/sales-quotes/{qid}")["items"]
    items[0].update(quantity=5000, total_price=600.0)
    r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{qid}", json={"items": items}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:300]
    r = _post(daten, f"/api/sales-quotes/{qid}/send-email", {})
    assert r.status_code == 400, f"Versand-Vorpruefung: {r.status_code} {r.text[:200]}"
    r = _post(daten, f"/api/sales-quotes/{qid}/approve")
    assert r.status_code == 200, r.text[:300]


def test_kette_einkaufsanfrage_ohne_menge_bis_zur_freigabe(daten):
    """Einkaufsanfrage ohne Menge mit Preiszeilen -> Angebot -> Freigabe 409
    -> Menge eintragen und die Zeilen abgleichen, wie die Detailseite es tut
    (`quote/zeilenAbgleich` -> `preiszeilenDerPosition`, ueber Node aus der
    echten Datei) -> Freigabe geht, Summe = Menge x VK der Basiszeile."""
    import copy
    from _testdaten import TIMEOUT

    lieferant = daten.lieferant()
    werte = {"material": "ldpe", "material_thickness": 50, "print_sides": "one_sided",
             "color_count": "2", "quantity": 0, "staffed_prices": [], "price_per_1000": 0,
             "material_alternatives": [{"material": "hdpe", "material_thickness": 30}]}
    ea = daten.einkaufsanfrage(positionen=[daten.position(daten.artikel(), **werte)])
    position = daten.lesen(f"/api/purchase-inquiries/{ea['id']}")["items"][0]
    zeilen = js_aufrufen("components/shared/preiszeilenErzeugen.js", "preiszeilenDerPosition",
                         [[position, []]])[0]
    assert [(z["material"], z["quantity"]) for z in zeilen] == [("ldpe", None), ("hdpe", None)]
    for i, z in enumerate(zeilen):
        z.update(purchase_price_per_1000=60.0 + i, selected_vk_per_1000=90.0 + i,
                 supplier_id=lieferant["id"], supplier_name=lieferant["name"],
                 delivery_time_min=3, delivery_time_max=4)
    items = copy.deepcopy(daten.lesen(f"/api/purchase-inquiries/{ea['id']}")["items"])
    items[0]["variants"] = zeilen
    r = daten.s.put(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}", json={"items": items}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:300]
    r = _post(daten, f"/api/purchase-inquiries/{ea['id']}/convert-to-quote")
    assert r.status_code == 200, r.text[:300]
    qid = r.json()["quote_id"]
    daten.merken(f"/api/sales-quotes/{qid}")

    r = _post(daten, f"/api/sales-quotes/{qid}/approve")
    assert r.status_code == 409 and "hat keine Menge" in r.json()["detail"], r.text[:300]

    angebot = daten.lesen(f"/api/sales-quotes/{qid}")
    pos = {**angebot["items"][0], "quantity": 10000}
    pos["variants"] = js_aufrufen("components/sales/quote/zeilenAbgleich.js", "positionenAbgleichen",
                                  [[[pos]]])[0]["items"][0]["variants"]
    ldpe = next(v for v in pos["variants"] if v["material"] == "ldpe")
    assert (ldpe["quantity"], ldpe["is_base"], ldpe["selected_vk_per_1000"],
            ldpe["purchase_price_per_1000"], ldpe["supplier_id"]) == (10000, True, 90.0, 60.0, lieferant["id"])
    r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{qid}", json={"items": [pos]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:300]

    r = _post(daten, f"/api/sales-quotes/{qid}/approve")
    assert r.status_code == 200, r.text[:300]
    gespeichert = daten.lesen(f"/api/sales-quotes/{qid}")
    assert gespeichert["items"][0]["quantity"] == 10000
    assert gespeichert["subtotal"] == 900.0                     # 10.000 x 90 / 1.000
