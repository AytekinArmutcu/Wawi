"""
Welche Preiszeile gilt: Browser und Server waehlen dieselbe (seit 2026-11-27).

Die Regel steht in `utils/preiszeilen.py` (`material_schluessel`,
`gewaehlte_zeile`) und gespiegelt in `frontend/src/utils/preiszeilen.js`.
Bis dahin waehlten neun Stellen nach sechs Regeln - nach der Freigabe einer
Material-Alternative rechnete die Summe mit dem Hauptmaterial, bei gleichem
Material mit anderer Staerke auch Rechnung und Bestellung (Nachstellung in
`tests/test_freigabe_preiszeile.py`).

Geprueft wird fuer feste Faelle und ein paar tausend Zufallspositionen:

1. beide Seiten waehlen **dieselbe Zeile** (gemerkt ueber ``_nr``) und bilden
   denselben Materialschluessel;
2. ``calculate_item_total`` und ``calcItemTotalFromVariants`` (die
   Sofortsumme im Browser) rechnen denselben Betrag.

Bekannte Grenze wie beim Fingerprint (CLAUDE.md 5.2): JSON unterscheidet
``2`` und ``2.0`` nicht - eine Kommazahl als Farbanzahl oder Materialname
schreibt Python als "2.0", der Browser als "2". Die Zufallsfaelle erzeugen
das deshalb nicht.

Reine Unit-Tests ohne API und Datenbank; die JS-Seite laeuft ueber Node aus
der echten Datei (`_node.js_aufrufen`), ohne Node wird uebersprungen.
"""
import json
import random
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from utils.preiszeilen import gewaehlte_zeile, material_schluessel  # noqa: E402
from utils.pricing import calculate_item_total, selected_variant  # noqa: E402
from _node import js_aufrufen  # noqa: E402

MODUL = "utils/preiszeilen.js"
SUMMEN = "components/sales/quote/quoteTotals.js"


def _z(nr, material, dicke, menge, vk=None, **extra):
    return {"_nr": nr, "material": material, "material_thickness": dicke,
            "quantity": menge, "selected_vk_per_1000": vk, **extra}


#: Die vier Zeilen der Nachstellung (Fall 1a: LDPE 50 und HDPE 30).
FALL_1A = [_z(0, "ldpe", 50, 10000, 100.0, is_base=True), _z(1, "ldpe", 50, 20000, 90.0),
           _z(2, "hdpe", 30, 10000, 80.0), _z(3, "hdpe", 30, 20000, 70.0)]
#: Fall 1b: gleiches Material, andere Staerke.
FALL_1B = [_z(0, "ldpe", 50, 10000, 100.0, is_base=True), _z(1, "ldpe", 50, 20000, 90.0),
           _z(2, "ldpe", 30, 10000, 85.0), _z(3, "ldpe", 30, 20000, 75.0)]

#: (Position, erwartete ``_nr`` oder None)
FAELLE = [
    # Ohne Freigabe: Basiszeile, sonst die erste
    ({"material": "ldpe", "material_thickness": 50, "variants": FALL_1A}, 0),
    ({"variants": [_z(0, "pe", 50, 20000), _z(1, "pe", 50, 10000, is_base=True)]}, 1),
    ({"variants": [_z(0, "pe", 50, 20000), _z(1, "pe", 50, 10000)]}, 0),
    ({"selected_quantity": "", "variants": [_z(0, "pe", 50, 20000), _z(1, "pe", 50, 10000, is_base=True)]}, 1),
    ({"selected_quantity": "abc", "variants": [_z(0, "pe", 50, 20000), _z(1, "pe", 50, 10000, is_base=True)]}, 1),
    # Fall 1a / 1b nach der Freigabe (die Alternative steht in den Hauptfeldern)
    ({"material": "hdpe", "material_thickness": 30, "selected_quantity": 20000, "variants": FALL_1A}, 3),
    ({"material": "ldpe", "material_thickness": 30, "selected_quantity": 20000, "variants": FALL_1B}, 3),
    ({"material": "ldpe", "material_thickness": 50, "selected_quantity": 20000, "variants": FALL_1B}, 1),
    ({"material": "LDPE ", "material_thickness": "30", "selected_quantity": "20000", "variants": FALL_1B}, 3),
    ({"material": "ldpe", "material_thickness": 30, "selected_quantity": 20000.0,
      "variants": [{**v, "quantity": str(v["quantity"])} for v in FALL_1B]}, 3),
    # Keine Zeile mit der Staerke: gleicher Name (frueheres Verhalten), sonst die erste der Menge
    ({"material": "ldpe", "material_thickness": 40, "selected_quantity": 20000, "variants": FALL_1B}, 1),
    ({"material": "pp", "material_thickness": 30, "selected_quantity": 20000, "variants": FALL_1B}, 1),
    ({"material": "", "selected_quantity": 20000, "variants": FALL_1B}, 1),
    # Keine Zeile der Menge
    ({"material": "ldpe", "material_thickness": 30, "selected_quantity": 15000, "variants": FALL_1B}, None),
    ({"material": "ldpe", "selected_quantity": 20000, "variants": []}, None),
    ({"material": "ldpe", "selected_quantity": 20000}, None),
    # Menge 0 ist eine Menge (Zeile "ohne Menge" bleibt wie bisher erreichbar)
    ({"selected_quantity": 0, "variants": [_z(0, "pe", 50, None), _z(1, "pe", 50, 0)]}, 1),
    # Komma-Staerke ist Text - trifft nur denselben Text
    ({"material": "pe", "material_thickness": "12,5", "selected_quantity": 5000,
      "variants": [_z(0, "pe", 12.5, 5000), _z(1, "pe", "12,5", 5000)]}, 1),
    ({"material": "pe", "material_thickness": 12.5, "selected_quantity": 5000,
      "variants": [_z(0, "pe", "12,5", 5000), _z(1, "pe", "12.5", 5000)]}, 1),
    # Verbund zaehlt mit
    ({"material": "pet", "material_thickness": 12, "selected_quantity": 5000,
      "compound_materials": [{"material": "PE", "thickness": 50}],
      "variants": [_z(0, "pet", 12, 5000),
                   _z(1, "pet", 12, 5000, compound_materials=[{"material": "pe", "thickness": "50"}])]}, 1),
    # Mehrere Lieferanten je Material und Menge: die erste
    ({"material": "pe", "material_thickness": 50, "selected_quantity": 5000,
      "variants": [_z(0, "pe", 50, 5000, supplier_id="A"), _z(1, "pe", 50, 5000, supplier_id="B")]}, 0),
    # Druck: passender vor anderem, ohne Druckfelder passt immer
    ({"material": "pe", "material_thickness": 50, "selected_quantity": 5000,
      "print_sides": "two_sided", "color_count": "4",
      "variants": [_z(0, "pe", 50, 5000, print_sides="one_sided", color_count="2"),
                   _z(1, "pe", 50, 5000, print_sides="two_sided", color_count=4)]}, 1),
    ({"material": "pe", "material_thickness": 50, "selected_quantity": 5000, "color_count": "4",
      "variants": [_z(0, "pe", 50, 5000, color_count="2"), _z(1, "pe", 50, 5000)]}, 1),
    # Der Druck entscheidet nur innerhalb der Materialstufe
    ({"material": "pe", "material_thickness": 50, "selected_quantity": 5000, "color_count": "4",
      "variants": [_z(0, "pe", 30, 5000, color_count="4"), _z(1, "pe", 50, 5000, color_count="2")]}, 1),
]


def _nr(zeile):
    return None if zeile is None else zeile.get("_nr")


def _liste(wert):
    """Python-Schluessel (Tupel) in die Form des JS-Schluessels (Liste)."""
    if isinstance(wert, tuple):
        return [_liste(w) for w in wert]
    return wert


@pytest.mark.parametrize("position,erwartet", FAELLE)
def test_feste_faelle_python(position, erwartet):
    assert _nr(gewaehlte_zeile(position)) == erwartet
    # `selected_variant` ist nur noch der alte Name
    assert selected_variant(position) is gewaehlte_zeile(position)


def test_feste_faelle_browser_waehlt_dieselbe_zeile():
    js = js_aufrufen(MODUL, "gewaehlteZeile", [[p] for p, _ in FAELLE])
    assert [_nr(z) for z in js] == [e for _, e in FAELLE]


def _schluessel_faelle():
    quellen = [p for p, _ in FAELLE] + [v for p, _ in FAELLE for v in p.get("variants") or []]
    quellen += [{}, {"material": None, "material_thickness": "abc"},
                {"material": "PE", "material_thickness": "0", "material_look": "matt"},
                {"material": "pe", "compound_materials": [{"material": "", "thickness": 5},
                                                          {"material": "pet", "thickness": 0},
                                                          {"material": "Alu", "thickness": "9"}]},
                {"material": "pe", "material_thickness": " 1e2 "},
                {"material": "pe", "compound_materials": None}]
    return quellen


def test_materialschluessel_gleich():
    quellen = _schluessel_faelle()
    js = js_aufrufen(MODUL, "materialSchluessel", [[q] for q in quellen])
    assert [json.loads(k) for k in js] == [_liste(material_schluessel(q)) for q in quellen]


# ---------------------------------------------------------------------------
# Zufallspositionen
# ---------------------------------------------------------------------------

MATERIALIEN = ["ldpe", "LDPE ", " hdpe", "pe", "pp", "", None]
STAERKEN = [50, 50.0, "50", " 50 ", 30, "30", "12,5", 12.5, "12.5", 0, "", None, "abc", "1e2", 100]
VERBUND_MATERIAL = ["pet", "PET ", "pe", ""]
VERBUND_STAERKE = [12, "12", 0, None, "9", 9.0]
MENGEN = [10000, 20000, "20000", 20000.0, "2e4", 0, None, "abc", 15000, " 10000 "]
FREIGABEN = [None, "", 20000, "20000", 10000, 15000, "abc", 0, 20000.0, "1e4"]
SEITEN = ["one_sided", "two_sided", "", None]
FARBEN = ["2", 2, "4", 4, "", None]
VK = [None, 0, 70.0, "90", 85.5, "", 120]


def _verbund(rnd):
    if rnd.random() < 0.6:
        return [] if rnd.random() < 0.5 else None
    return [{"material": rnd.choice(VERBUND_MATERIAL), "thickness": rnd.choice(VERBUND_STAERKE)}
            for _ in range(rnd.randint(1, 2))]


def _druck(rnd, ziel: dict, anteil: float):
    if rnd.random() < anteil:
        ziel["print_sides"] = rnd.choice(SEITEN)
    if rnd.random() < anteil:
        ziel["color_count"] = rnd.choice(FARBEN)


def _zufallsposition(rnd, mengen=MENGEN, vks=VK):
    material = rnd.choice(MATERIALIEN)
    position = {"material": material, "material_thickness": rnd.choice(STAERKEN),
                "compound_materials": _verbund(rnd)}
    if rnd.random() < 0.8:
        position["selected_quantity"] = rnd.choice(FREIGABEN)
    _druck(rnd, position, 0.5)
    zeilen = []
    for nr in range(rnd.randint(0, 6)):
        # Meist dieselben wenigen Materialien wie die Position, damit Treffer entstehen
        zeile = {"_nr": nr,
                 "material": material if rnd.random() < 0.4 else rnd.choice(MATERIALIEN),
                 "material_thickness": rnd.choice(STAERKEN),
                 "compound_materials": position["compound_materials"] if rnd.random() < 0.5 else _verbund(rnd),
                 "quantity": rnd.choice(mengen),
                 "selected_vk_per_1000": rnd.choice(vks)}
        if rnd.random() < 0.2:
            zeile["is_base"] = rnd.random() < 0.7
        if rnd.random() < 0.3:
            zeile["supplier_id"] = rnd.choice("AB")
        _druck(rnd, zeile, 0.25)
        zeilen.append(zeile)
    position["variants"] = zeilen
    return position


def test_zufaellige_positionen_gleiche_zeile():
    rnd = random.Random(20261127)
    positionen = [_zufallsposition(rnd) for _ in range(3000)]
    js = js_aufrufen(MODUL, "gewaehlteZeile", [[p] for p in positionen])
    abweichend = [(p, _nr(gewaehlte_zeile(p)), _nr(j))
                  for p, j in zip(positionen, js) if _nr(gewaehlte_zeile(p)) != _nr(j)]
    assert not abweichend, abweichend[:3]
    # Die Stichprobe deckt alle Stufen ab - sonst prueft sie nichts.
    getroffen = {_nr(gewaehlte_zeile(p)) is None for p in positionen}
    assert getroffen == {True, False}


def test_zufaellige_schluessel_gleich():
    rnd = random.Random(1127)
    quellen = [_zufallsposition(rnd) for _ in range(1500)]
    js = js_aufrufen(MODUL, "materialSchluessel", [[q] for q in quellen])
    assert [json.loads(k) for k in js] == [_liste(material_schluessel(q)) for q in quellen]


# ---------------------------------------------------------------------------
# Summe: calculate_item_total <-> calcItemTotalFromVariants
# ---------------------------------------------------------------------------

STATUS = ["approved", "ordered", "draft", "sent", None]
#: Mengen und VK, die beide Seiten als Zahl lesen (Python wirft bei "abc"
#: einen Fehler, der Browser nimmt 0 - das ist kein Unterschied der Auswahl).
SUMMEN_MENGEN = [10000, 20000, "20000", 20000.0, "2e4", 0, None, 15000]
SUMMEN_VK = [None, 0, 70.0, "90", 85.5, 120, 59.53]


def _summenfaelle():
    faelle = [(p, s) for p, _ in FAELLE if p.get("variants") for s in ("approved", "draft")]
    rnd = random.Random(271120)
    for _ in range(2000):
        p = _zufallsposition(rnd, SUMMEN_MENGEN, SUMMEN_VK)
        if not p["variants"]:
            continue
        if rnd.random() < 0.1:
            p["approved"] = False
        faelle.append((p, rnd.choice(STATUS)))
    return faelle


def test_summe_wie_im_server():
    faelle = _summenfaelle()
    js = js_aufrufen(SUMMEN, "calcItemTotalFromVariants", [[p, s] for p, s in faelle])
    abweichend = [(p, s, calculate_item_total(p, s), j)
                  for (p, s), j in zip(faelle, js)
                  if abs(calculate_item_total(p, s) - j) > 0.006]
    assert not abweichend, abweichend[:3]


def test_summe_fall_1a_und_1b():
    """Die Zahlen der Nachstellung: 20.000 Stueck der Alternative."""
    fall_1a = {"material": "hdpe", "material_thickness": 30, "selected_quantity": 20000, "variants": FALL_1A}
    fall_1b = {"material": "ldpe", "material_thickness": 30, "selected_quantity": 20000, "variants": FALL_1B}
    assert calculate_item_total(fall_1a, "approved") == 1400.0   # vorher 1.800
    assert calculate_item_total(fall_1b, "approved") == 1500.0   # vorher 1.800
    assert js_aufrufen(SUMMEN, "calcItemTotalFromVariants",
                       [[fall_1a, "approved"], [fall_1b, "approved"]]) == [1400, 1500]


def test_summe_ohne_zeile_der_menge_bleibt_bei_der_ersten():
    """Sonderfall, bewusst unveraendert: zur freigegebenen Menge gibt es keine
    Zeile - die Summe rechnet mit der ersten Zeile weiter (Rechnung und
    Bestellung fallen dann auf die flachen Felder der Position)."""
    position = {"material": "ldpe", "selected_quantity": 15000, "variants": FALL_1B}
    assert gewaehlte_zeile(position) is None
    assert calculate_item_total(position, "approved") == 1000.0


# ---------------------------------------------------------------------------
# Die Stellen, die an der Regel haengen
# ---------------------------------------------------------------------------

FRONTEND = BACKEND.parent / "frontend" / "src"


@pytest.mark.parametrize("datei,aufruf", [
    (BACKEND / "utils" / "pricing.py", "gewaehlte_zeile("),
    (BACKEND / "routes" / "sales.py", "gewaehlte_zeile("),
    (BACKEND / "utils" / "liefertermine.py", "material_schluessel("),
    (BACKEND / "services" / "pdf_service.py", "material_schluessel("),
    (BACKEND / "routes" / "helpers" / "ab_anlage.py", "invoice_position_price("),
    (FRONTEND / "components" / "sales" / "quote" / "quoteTotals.js", "gewaehlteZeile("),
    (FRONTEND / "components" / "sales" / "quote" / "verkaufspreis.js", "gewaehlteZeile("),
    (FRONTEND / "components" / "sales" / "quote" / "RunningSheetModal.js", "gewaehlteZeile("),
    (FRONTEND / "components" / "sales" / "quote" / "QuoteItemCard.js", "gewaehlteZeile("),
])
def test_stelle_nutzt_die_regel(datei, aufruf):
    assert aufruf in datei.read_text(encoding="utf-8"), f"{datei.name} ruft {aufruf} nicht"


def test_keine_eigene_auswahl_mehr():
    """Die alten Eigenbauten kommen nicht zurueck: Punkte je Materialname in
    der Bestellung, erste Zeile der Menge in der Browser-Summe, EK als
    Rueckfall im Laufzettel."""
    sales = (BACKEND / "routes" / "sales.py").read_text(encoding="utf-8")
    assert "best_score" not in sales
    summen = (FRONTEND / "components" / "sales" / "quote" / "quoteTotals.js").read_text(encoding="utf-8")
    assert "v.quantity === selectedQty" not in summen
    laufzettel = (FRONTEND / "components" / "sales" / "quote" / "RunningSheetModal.js").read_text(encoding="utf-8")
    assert "match?.purchase_price_per_1000" not in laufzettel
