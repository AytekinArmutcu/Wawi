"""
Transportkombinationen: eine Regel fuer Dialog und automatische Kalkulation.

Der Transport-Dialog (``sales/quote/transportKombinationen.js``) und die
Automatik nach "Einkaufsanfrage -> Angebot" (``services/transport_kombinationen``)
bilden dieselben Gewichtskombinationen. Bis 2026-10-07 rechnete das Backend
eigene - Gewicht 1.000-fach zu klein, eine Menge je Position, andere Labels.

Geprueft wird die Regel an festen Faellen und, ueber Node aus der echten
JS-Datei, beide Seiten gegeneinander an festen und 400 Zufallsfaellen.
"""
import json
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")

from _node import js_aufrufen  # noqa: E402

MODUL = "components/sales/quote/transportKombinationen.js"


def _py():
    from services import transport_kombinationen
    return transport_kombinationen


def _beutel(**extra):
    return {"position_number": 1, "article_name": "Headerbeutel", "weight_per_1000": 5.5,
            "quantity": 10000, "price_per_1000": 18,
            "staffed_prices": [{"quantity": 10000}, {"quantity": 20000}], **extra}


def test_eine_position_mit_zwei_staffeln():
    combos = _py().kombinationen([_beutel()])
    assert [(c["label"], c["gewicht_kg"], c["wert_eur"]) for c in combos] == [
        ("Pos. 1 – Headerbeutel (10.000 Stk)", 55.0, 180.0),
        ("Pos. 1 – Headerbeutel (20.000 Stk)", 110.0, 360.0),   # kg, nicht 0,11
    ]


def test_zwei_positionen_je_zwei_mengen_ergeben_acht():
    zweite = {"position_number": 2, "article_name": "Folie", "weight_per_1000": 2,
              "variants": [{"quantity": 5000, "selected_vk_per_1000": 40},
                           {"quantity": 5000, "selected_vk_per_1000": 41},   # doppelt
                           {"quantity": 8000}]}
    combos = _py().kombinationen([_beutel(), zweite])
    assert len(combos) == 8
    assert combos[0]["label"] == "Alle: Pos. 1 (10.000) + Pos. 2 (5.000)"
    assert combos[0]["isAll"] and combos[0]["positionen"] == [1, 2]
    assert (combos[0]["gewicht_kg"], combos[0]["wert_eur"]) == (65.0, 380.0)
    assert all(c.get("isSingle") for c in combos[4:])                     # Einzelne zuletzt
    assert combos[-1]["label"] == "Pos. 1 – Headerbeutel (20.000 Stk)"


def test_ohne_menge_zaehlt_der_positionswert():
    combos = _py().kombinationen([{"article_name": "Karton", "total_price": 99.999}])
    assert combos == [{"label": "Pos. 1 – Karton", "positionen": [1], "gewicht_kg": 0,
                       "wert_eur": 100.0, "isAll": False, "isSingle": True}]


def test_gewicht_aus_dem_produkt():
    g = _py().gewicht_aus_artikel
    artikel = {"weight_per_1000": 9,
               "variants": [{"id": "a"}, {"id": "b", "weight_per_1000": 4}, {"id": "c", "weight_per_1000": 7}]}
    assert g({"variant_id": "c"}, artikel) == 7
    assert g({"variant_id": "a"}, artikel) == 4
    assert g({}, {"weight_per_1000": 9}) == 9
    assert g({"weight_per_1000": 3}, artikel) == 3
    assert g({}, None) is None


def test_rundung_und_mengentext_wie_im_browser():
    m = _py()
    assert m._cent(0.125) == 0.13            # Math.round: halber Cent aufwaerts (round(): 0.12)
    assert m._cent(1.005) == 1.0             # 1.005 * 100 liegt binaer knapp unter 100,5
    assert m.menge_de(1234567) == "1.234.567" and m.menge_de(1500.5) == "1.500,5"
    assert m._zahl("4,2") == 4 and m._zahl("3.25kg") == 3.25 and m._zahl(None) == 0


# ---------------------------------------------------------------------------
# Spiegel: dieselben Faelle in Python und in der echten JS-Datei
# ---------------------------------------------------------------------------

def _zufallsposition(rnd: random.Random, i: int) -> dict:
    wahl = rnd.choice
    item = {}
    for feld, werte in (
        ("position_number", [None, i + 1, i + 1, float(i + 1), str(i + 7), 0]),
        ("article_name", [None, "", "Beutel", "Folie 50µ"]),
        ("weight_per_1000", [None, 0, 5.5, "4,2", "3.25", 12.345, 0.333]),
        ("price_per_1000", [None, 0, 18.5, "22", 7.777]),
        ("total_price", [None, 0, 123.456, "88,8", 1000.005]),
    ):
        wert = wahl(werte)
        if wert is not None or rnd.random() < 0.5:
            item[feld] = wert
    mengen = [None, 0, 1000, 2500.5, 5000, "5000", 10000, 20000, 33333, 1234567]
    if rnd.random() < 0.5:
        item["variants"] = [
            {"quantity": wahl(mengen),
             **({"selected_vk_per_1000": wahl([0, 12.5, "19,9", 40, 0.015])} if rnd.random() < 0.7 else {})}
            for _ in range(rnd.randint(0, 3))
        ]
    if rnd.random() < 0.8:
        item["quantity"] = wahl(mengen)
    if rnd.random() < 0.6:
        item["staffed_prices"] = [{"quantity": wahl(mengen)} for _ in range(rnd.randint(0, 3))]
    return item


def _faelle():
    zweite = {"position_number": 2, "article_name": "Folie", "weight_per_1000": 2,
              "variants": [{"quantity": 5000, "selected_vk_per_1000": 40}, {"quantity": 8000}]}
    feste = [[[]], [[_beutel()]], [[_beutel(), zweite]],
             [[{"article_name": "Karton", "total_price": 99.999}]]]
    rnd = random.Random(20261007)
    zufall = [[[_zufallsposition(rnd, i) for i in range(rnd.randint(1, 3))]] for _ in range(400)]
    return feste + zufall


def _vergleichbar(werte):
    """JSON kennt 2 und 2.0 nicht getrennt - ueber JSON hin und zurueck."""
    return json.loads(json.dumps(werte))


def test_kombinationen_gleich_in_beiden_sprachen():
    faelle = _faelle()
    js = js_aufrufen(MODUL, "kombinationen", faelle)
    py = [_py().kombinationen(*fall) for fall in faelle]
    for fall, a, b in zip(faelle, _vergleichbar(py), js):
        assert a == b, json.dumps(fall, ensure_ascii=False)
    assert sum(len(c) for c in js) > 400          # die Zufallsfaelle erzeugen wirklich Kombinationen


def test_gewicht_aus_artikel_gleich_in_beiden_sprachen():
    artikel = {"weight_per_1000": 9,
               "variants": [{"id": "a"}, {"id": "b", "weight_per_1000": 4}, {"id": "c", "weight_per_1000": 7}]}
    faelle = [
        [{"variant_id": "c"}, artikel], [{"variant_id": "a"}, artikel], [{"variant_id": "x"}, artikel],
        [{}, {"weight_per_1000": 9}], [{}, {"variants": []}], [{"weight_per_1000": 3}, artikel],
        [{}, None], [{"weight_per_1000": 0}, {"variants": [{"weight_per_1000": "2,5"}]}],
    ]
    js = js_aufrufen(MODUL, "gewichtAusArtikel", faelle)
    py = [_py().gewicht_aus_artikel(*fall) for fall in faelle]
    assert _vergleichbar(py) == js
