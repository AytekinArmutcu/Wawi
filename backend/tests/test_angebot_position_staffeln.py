"""
„Position hinzufügen" am Angebot mit Staffelmengen.

Bis 2026-10-12 kannte der Dialog nur eine Menge; die Position kam immer ohne
`staffed_prices` und ohne Varianten an. Jetzt ist die erste Zeile die Menge,
jede weitere eine Staffelmenge mit eigenem VK, und ab zwei Mengen baut
`shared/articleFields.neuePosition` daraus `staffed_prices` und je Menge eine
Variante - wie beim Neuanlegen eines Angebots.

Geprüft wird die Regel über Node an der echten Datei, der Dialog per Sucher
und der Endpunkt `POST /sales-quotes/{id}/items` mit einer solchen Position.

**Es wird nie `send-email` aufgerufen.**
"""
from pathlib import Path

import pytest
import requests

from _node import FRONTEND_SRC, js_aufrufen
from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung

MODUL = "components/shared/articleFields.js"
BEUTEL = {"id": "art-beutel", "name": "Flachbeutel", "has_material": True, "has_printing": True}
ETIKETT = {"id": "art-etikett", "name": "Etikett", "has_material": False, "has_printing": True}
FORM = {"width": "200", "length": "300", "weight_per_1000": "5,5",
        "material": "pe", "material_thickness": "50"}


def _position(artikel, staffeln, form=FORM):
    return js_aufrufen(MODUL, "neuePosition", [[{
        "id": "p1", "positionNumber": 1, "article": artikel, "form": form, "staffeln": staffeln,
    }]])[0]


def test_staffeln_bereinigt():
    aus = js_aufrufen(MODUL, "staffelnBereinigt", [[[
        {"quantity": "10000", "price_per_1000": "52,5"},
        {"quantity": "", "price_per_1000": "9"},              # leer: faellt weg
        {"quantity": "20000", "price_per_1000": ""},          # ohne VK
        {"quantity": "10000", "price_per_1000": "99"},        # doppelt: die erste zaehlt
        {"quantity": "0"}, {"quantity": "-5"},
        {"quantity": "5000,4", "price_per_1000": "60"},       # ganze Stueck
    ]]])[0]
    assert aus == [
        {"quantity": 10000, "price_per_1000": 52.5},
        {"quantity": 20000, "price_per_1000": None},
        {"quantity": 5000, "price_per_1000": 60},
    ]


def test_eine_menge_bleibt_eine_einfache_position():
    pos = _position(BEUTEL, [{"quantity": "10000", "price_per_1000": "52,5"}, {"quantity": ""}])
    assert (pos["quantity"], pos["price_per_1000"]) == (10000, 52.5)
    assert pos["total_price"] == pytest.approx(525)
    assert pos["staffed_prices"] == [] and "variants" not in pos


def test_drei_staffeln_ergeben_drei_varianten():
    pos = _position(BEUTEL, [
        {"quantity": "10000", "price_per_1000": "52,5"},
        {"quantity": "20000", "price_per_1000": "48"},
        {"quantity": "50000", "price_per_1000": ""},
    ])
    assert (pos["quantity"], pos["price_per_1000"]) == (10000, 52.5)        # erste Zeile
    assert pos["staffed_prices"] == [{"quantity": 10000}, {"quantity": 20000}, {"quantity": 50000}]
    v = pos["variants"]
    assert [x["quantity"] for x in v] == [10000, 20000, 50000]
    assert [x["selected_vk_per_1000"] for x in v] == [52.5, 48, None]
    assert [x["is_base"] for x in v] == [True, False, False]
    assert [x["label"] for x in v] == ["10.000 Stk", "20.000 Stk", "50.000 Stk"]
    assert all(x["material"] == "pe" and x["material_thickness"] == 50 for x in v)
    assert all(x["purchase_price_per_1000"] is None and x["supplier_id"] is None for x in v)


def test_ohne_material_trotzdem_je_menge_eine_variante():
    """Auch ohne Material je Menge eine Variante, mit leerem Material - sonst
    gaebe es keinen VK je Menge. (Bis 2026-11-27 lieferte `generateVariants`
    ohne Material gar keine; seit Preis je Kombination baut es sie ebenso.)"""
    pos = _position(ETIKETT, [{"quantity": "1000", "price_per_1000": "9"},
                              {"quantity": "2000", "price_per_1000": "8"}])
    assert [x["quantity"] for x in pos["variants"]] == [1000, 2000]
    assert all(x["material"] is None for x in pos["variants"])


def test_ohne_staffeln_gilt_das_formular_wie_bisher():
    pos = _position(BEUTEL, None, {**FORM, "quantity": "7000", "price_per_1000": "40"})
    assert (pos["quantity"], pos["price_per_1000"]) == (7000, 40)
    assert pos["staffed_prices"] == []


def test_dialog_fuehrt_staffeln():
    q = (FRONTEND_SRC / "components/sales/quote/AddPositionModal.js").read_text(encoding="utf-8")
    assert "staffeln," in q[q.index("neuePosition({"):q.index("neuePosition({") + 400]
    for testid in ("add-pos-staffel-add", "add-pos-quantity", "add-pos-total-price"):
        assert testid in q, testid
    assert "key={s._uid}" in q


# ---------------------------------------------------------------------------
# Integration: POST /sales-quotes/{id}/items mit Staffeln
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    try:
        s = sitzung()
    except requests.RequestException as exc:
        pytest.skip(f"Backend nicht erreichbar: {exc}")
    d = Testdaten(s, "TEST_PosStaffeln")
    yield d
    d.aufraeumen()


def _staffel_variante(menge, vk, basis):
    """So baut `neuePosition` eine Variante (siehe Unit-Tests oben)."""
    return {"material": "pe", "material_thickness": 50, "compound_materials": [],
            "quantity": menge, "is_base": basis, "label": f"{menge:,} Stk".replace(",", "."),
            "supplier_id": None, "supplier_name": None, "purchase_price_per_1000": None,
            "delivery_time_min": None, "delivery_time_max": None,
            "selected_vk_per_1000": vk, "supplier_delivery_time_min": None,
            "supplier_delivery_time_max": None, "price_calculation": None}


def test_position_mit_staffeln_kommt_an(daten):
    produkt = daten.artikel()
    angebot = daten.angebot(positionen=[daten.position(produkt)])
    neu = daten.position(produkt, width=150, length=250, quantity=10000,
                         price_per_1000=80.0, position_number=99)
    neu["staffed_prices"] = [{"quantity": 10000}, {"quantity": 20000}, {"quantity": 50000}]
    neu["variants"] = [_staffel_variante(10000, 80.0, True), _staffel_variante(20000, 70.0, False),
                       _staffel_variante(50000, None, False)]

    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/items", json=neu, timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    zweite = daten.lesen(f"/api/sales-quotes/{angebot['id']}")["items"][1]
    assert [s["quantity"] for s in zweite["staffed_prices"]] == [10000, 20000, 50000]
    assert [v["quantity"] for v in zweite["variants"]] == [10000, 20000, 50000]
    assert [v["selected_vk_per_1000"] for v in zweite["variants"]] == [80.0, 70.0, None]
    assert (zweite["quantity"], zweite["price_per_1000"]) == (10000, 80.0)
    # Vor der Freigabe zaehlt die Basismenge: 10.000 x 80 EUR/1.000
    assert zweite["total_price"] == pytest.approx(800)
