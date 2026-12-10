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
   Sofortsumme im Browser) rechnen denselben Betrag;
3. seit dem Fundament „Preis je Kombination“ (unten): Optik-, Druck-,
   Kombi- und Zeilenschluessel, angebotene Spezifikation, Kombinationen,
   ``zeile_passt``, ``gewaehlte_zeile`` mit ``key_version``/``is_offered``,
   ``hauptzeile_je_menge`` und ``ohne_menge`` - und fuer den Altbestand
   dieselbe Zeile wie die alte Regel.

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

from utils.preiszeilen import (  # noqa: E402
    angebotene_spezifikation, basiszeile, druck_passt, druck_schluessel,
    freigegebene_menge, gewaehlte_zeile, hauptzeile_je_menge, kombi_schluessel,
    kombinationen, material_schluessel, menge, mengen_schluessel, optik_schluessel,
    zeile_passt, zeilen_schluessel,
)
from utils.pricing import calculate_item_total, ohne_menge, positionen_ohne_menge, selected_variant  # noqa: E402
from _node import js_aufrufen  # noqa: E402

MODUL = "utils/preiszeilen.js"
SUMMEN = "components/sales/quote/quoteTotals.js"
VERKAUFSPREIS = "components/sales/quote/verkaufspreis.js"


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
    # Angebot -> Bestellung; seit 2026-12-10 im Schritt der Position
    (BACKEND / "routes" / "helpers" / "bestellung_aus_angebot.py", "gewaehlte_zeile("),
    # seit Schritt B (Preis je Kombination) ueber `zeile_passt` samt Druck
    (BACKEND / "utils" / "liefertermine.py", "zeile_passt("),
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
    bestellung = (BACKEND / "routes" / "helpers" / "bestellung_aus_angebot.py").read_text(
        encoding="utf-8")
    assert "best_score" not in bestellung
    summen = (FRONTEND / "components" / "sales" / "quote" / "quoteTotals.js").read_text(encoding="utf-8")
    assert "v.quantity === selectedQty" not in summen
    laufzettel = (FRONTEND / "components" / "sales" / "quote" / "RunningSheetModal.js").read_text(encoding="utf-8")
    assert "match?.purchase_price_per_1000" not in laufzettel


# ===========================================================================
# Preis je Kombination - Fundament (Schritt A, 2026-11-27)
# ===========================================================================
# Schluessel fuer Optik, Druck, Kombination und Zeile, die angebotene
# Spezifikation, die Kombinationen einer Position, `zeile_passt`,
# `gewaehlte_zeile` mit `key_version`/`is_offered`, `hauptzeile_je_menge` und
# `ohne_menge` - Python und Browser gleich, und fuer den Altbestand genau die
# Regel von vorher.


def _alte_gewaehlte_zeile(position):
    """Die Regel **vor** dem Fundament, woertlich (Stand d42ad781). Nur hier,
    um zu zeigen, dass sich fuer den Altbestand nichts aendert."""
    varianten = [v for v in (position.get("variants") or []) if isinstance(v, dict)] \
        if isinstance(position, dict) else []
    if not varianten:
        return None
    ziel = freigegebene_menge(position)
    if ziel is None:
        return basiszeile(varianten)
    passend = [v for v in varianten if menge(v.get("quantity")) == ziel]
    if not passend:
        return None
    schluessel = material_schluessel(position)
    stufe = [v for v in passend if material_schluessel(v) == schluessel]
    if not stufe:
        name = str(position.get("material") or "").strip().lower()
        stufe = [v for v in passend if name and str(v.get("material") or "").strip().lower() == name]
    if not stufe:
        stufe = passend
    return next((v for v in stufe if druck_passt(v, position)), stufe[0])


def test_altbestand_waehlt_wie_vorher():
    """Zeilen ohne die neuen Felder (oder mit key_version 1 und is_offered
    True ausdruecklich): dieselbe Zeile wie die alte Regel - auf den festen
    Faellen und 6000 Zufallspositionen, auch mit Druckfeldern an den Zeilen."""
    rnd = random.Random(20261128)
    positionen = [p for p, _ in FAELLE] + [_zufallsposition(rnd) for _ in range(3000)]
    ausdruecklich = []
    for p in [_zufallsposition(rnd) for _ in range(3000)]:
        p = {**p, "variants": [{**v, "key_version": rnd.choice([1, "1", None, 0]),
                                "is_offered": rnd.choice([True, None])} for v in p["variants"]]}
        if rnd.random() < 0.3:
            for v in p["variants"]:
                v.pop("is_offered")
        ausdruecklich.append(p)
    abweichend = [p for p in positionen + ausdruecklich
                  if _nr(gewaehlte_zeile(p)) != _nr(_alte_gewaehlte_zeile(p))]
    assert not abweichend, abweichend[:2]


# ---------------------------------------------------------------------------
# Feste Faelle
# ---------------------------------------------------------------------------

def _k(nr, material, dicke, menge_, vk=None, **extra):
    """Eine Zeile mit voller Identitaet (key_version 2)."""
    return {**_z(nr, material, dicke, menge_, vk), "key_version": 2, **extra}


#: Position mit Druck-Alternative und Material-Alternative; Zeilen je
#: Material x Druck x Menge (key_version 2).
DRUCK_POS = {
    "material": "ldpe", "material_thickness": 50, "print_sides": "one_sided", "color_count": "2",
    "material_alternatives": [{"material": "hdpe", "material_thickness": 30}],
    "print_alternatives": [{"print_sides": "two_sided", "color_count": "4"}],
    "variants": [
        _k(0, "ldpe", 50, 10000, 100.0, print_sides="one_sided", color_count="2", is_base=True),
        _k(1, "ldpe", 50, 10000, 110.0, print_sides="two_sided", color_count="4"),
        _k(2, "hdpe", 30, 10000, 80.0, print_sides="one_sided", color_count="2"),
        _k(3, "hdpe", 30, 10000, 90.0, print_sides="two_sided", color_count="4"),
        _k(4, "ldpe", 50, 20000, 95.0, print_sides="one_sided", color_count="2"),
        _k(5, "ldpe", 50, 20000, 105.0, print_sides="two_sided", color_count="4"),
    ],
}

FAELLE_NEU = [
    # Freigabe der Druck-Alternative: die Hauptfelder tragen 2-seitig/4 Farben
    ({**DRUCK_POS, "print_sides": "two_sided", "color_count": "4", "selected_quantity": 10000}, 1),
    ({**DRUCK_POS, "material": "hdpe", "material_thickness": 30, "print_sides": "two_sided",
      "color_count": 4, "selected_quantity": 10000}, 3),
    ({**DRUCK_POS, "selected_quantity": 20000}, 4),
    # Druck, den keine Zeile hat: gleiches Material, dann die erste der Menge
    ({**DRUCK_POS, "print_sides": "two_sided", "color_count": "8", "selected_quantity": 10000}, 0),
    # Ohne Freigabe: Basiszeile
    (DRUCK_POS, 0),
    # Optik-Alternative: gleiches Material, andere Optik -> eigene Zeile
    ({"material": "pe", "material_thickness": 50, "material_look": "weiss", "selected_quantity": 5000,
      "variants": [_k(0, "pe", 50, 5000, 10.0, material_look="transparent"),
                   _k(1, "pe", 50, 5000, 12.0, material_look="Weiss ")]}, 1),
    # Leer und "none"/"0" sind derselbe (unbedruckte) Druck
    ({"material": "pe", "material_thickness": 50, "print_sides": "none", "color_count": "0",
      "selected_quantity": 5000,
      "variants": [_k(0, "pe", 50, 5000, print_sides="one_sided", color_count="1"),
                   _k(1, "pe", 50, 5000)]}, 1),
    # Nicht angeboten zaehlt nicht - auch nicht als Basiszeile
    ({"material": "pe", "material_thickness": 50, "selected_quantity": 5000,
      "variants": [_k(0, "pe", 50, 5000, is_offered=False), _k(1, "pe", 50, 5000)]}, 1),
    ({"variants": [_z(0, "pe", 50, 5000, is_base=True, is_offered=False), _z(1, "pe", 50, 5000)]}, 1),
    ({"selected_quantity": 5000, "variants": [_z(0, "pe", 50, 5000, is_offered=False)]}, None),
    ({"variants": [_z(0, "pe", 50, 5000, is_offered=False)]}, None),
    # is_offered nur ausdruecklich False
    ({"variants": [_z(0, "pe", 50, 5000, is_offered=None, is_base=True)]}, 0),
    ({"variants": [_z(0, "pe", 50, 5000, is_offered=0, is_base=True)]}, 0),
    # Altzeile (Joker) neben voller Zeile: Altzeile gilt fuer jeden Druck
    ({"material": "pe", "material_thickness": 50, "print_sides": "two_sided", "selected_quantity": 5000,
      "variants": [_k(0, "pe", 50, 5000, print_sides="one_sided"), _z(1, "pe", 50, 5000)]}, 1),
    ({"material": "pe", "material_thickness": 50, "print_sides": "two_sided", "selected_quantity": 5000,
      "variants": [_z(0, "pe", 50, 5000), _k(1, "pe", 50, 5000, print_sides="two_sided")]}, 0),
    # key_version als Text
    ({"material": "pe", "material_thickness": 50, "material_look": "matt", "selected_quantity": 5000,
      "variants": [_z(0, "pe", 50, 5000, key_version="2"), _z(1, "pe", 50, 5000, key_version=2,
                                                               material_look="matt")]}, 1),
    # Motiv gehoert zum Druck
    ({"material": "pe", "material_thickness": 50, "print_motif": "Logo B", "selected_quantity": 5000,
      "variants": [_k(0, "pe", 50, 5000, print_motif="logo a"), _k(1, "pe", 50, 5000, print_motif="logo b")]}, 1),
]


@pytest.mark.parametrize("position,erwartet", FAELLE_NEU)
def test_gewaehlte_zeile_neu_python(position, erwartet):
    assert _nr(gewaehlte_zeile(position)) == erwartet


def test_gewaehlte_zeile_neu_browser():
    js = js_aufrufen(MODUL, "gewaehlteZeile", [[p] for p, _ in FAELLE_NEU])
    assert [_nr(z) for z in js] == [e for _, e in FAELLE_NEU]


#: Wie die Zeile gefunden wurde (Schritt D: die Freigabe verlangt "genau").
STUFEN = [
    (FAELLE_NEU[0][0], ("genau", 1)),
    (FAELLE_NEU[1][0], ("genau", 3)),
    (FAELLE_NEU[3][0], ("material", 0)),                     # Druck ohne Zeile
    (DRUCK_POS, ("basis", 0)),                               # ohne Freigabe
    ({**DRUCK_POS, "material": "pp", "selected_quantity": 10000}, ("menge", 0)),
    ({**DRUCK_POS, "selected_quantity": 30000}, (None, None)),
    ({"variants": []}, (None, None)),
    # Nicht angebotene Zeile der gewaehlten Kombination: Rueckfall
    ({**DRUCK_POS, "print_sides": "two_sided", "color_count": "4", "selected_quantity": 10000,
      "variants": [{**z, "is_offered": False} if z["_nr"] == 1 else z for z in DRUCK_POS["variants"]]},
     ("material", 0)),
]


@pytest.mark.parametrize("position,erwartet", STUFEN)
def test_gewaehlte_zeile_mit_stufe_python(position, erwartet):
    from utils.preiszeilen import gewaehlte_zeile_mit_stufe
    stufe, zeile = gewaehlte_zeile_mit_stufe(position)
    assert (stufe, _nr(zeile)) == erwartet
    assert zeile is gewaehlte_zeile(position)


def test_gewaehlte_zeile_mit_stufe_browser():
    js = js_aufrufen(MODUL, "gewaehlteZeileMitStufe", [[p] for p, _ in STUFEN])
    assert [(s, _nr(z)) for s, z in js] == [e for _, e in STUFEN]


def test_wie_angeboten_und_fuer_folgebeleg():
    from utils.preiszeilen import fuer_folgebeleg, wie_angeboten
    angebot = {"material": "ldpe", "material_thickness": 50, "print_sides": "one_sided",
               "color_count": "2", "compound_materials": []}
    freigegeben = {**DRUCK_POS, "material": "hdpe", "material_thickness": 30,
                   "print_sides": "two_sided", "color_count": "4", "approved": True,
                   "selected_quantity": 10000, "selected_material_alt": 0, "selected_print_alt": 0,
                   "offered_spec": {**angebot, "material_look": None, "print_motif": None}}
    kopie = wie_angeboten(freigegeben)
    assert {k: kopie[k] for k in angebot} == angebot
    for feld in ("offered_spec", "approved", "selected_quantity", "selected_material_alt",
                 "selected_print_alt"):
        assert feld not in kopie
    assert kopie["variants"] == DRUCK_POS["variants"]
    assert freigegeben["material"] == "hdpe"                        # Original unberuehrt
    # Ohne offered_spec bleiben die Hauptfelder
    assert wie_angeboten({"material": "pp", "approved": True})["material"] == "pp"
    folge = fuer_folgebeleg(freigegeben)
    assert "offered_spec" not in folge and folge["material"] == "hdpe"


def test_schluessel_feste_faelle():
    assert optik_schluessel({"material_look": " Matt "}) == "matt"
    assert optik_schluessel({}) == "" == optik_schluessel({"material_look": None})
    assert druck_schluessel({"print_sides": "none", "color_count": "0"}) == ("", "", "")
    # „Kein Druck“ mit stehengebliebener Farbanzahl/Motiv ist derselbe Druck
    assert druck_schluessel({"print_sides": "none", "color_count": "4", "print_motif": "logo"}) == ("", "", "")
    assert druck_schluessel({}) == ("", "", "")
    assert druck_schluessel({"print_sides": "None ", "color_count": 0}) == ("", "", "")
    assert druck_schluessel({"print_sides": "two_sided", "color_count": 4.0, "print_motif": " Logo "}) \
        == ("two_sided", "4", "logo")
    assert druck_schluessel({"color_count": "fz2"}) == ("", "fz2", "")
    assert mengen_schluessel(0) is None and mengen_schluessel(None) is None
    assert mengen_schluessel("abc") is None and mengen_schluessel("20000") == 20000
    assert kombi_schluessel({"material": "PE", "material_thickness": "50", "material_look": "matt"}) \
        == (("pe", 50.0, ()), "matt", ("", "", ""))
    assert zeilen_schluessel({"material": "pe", "quantity": 0}) == (("pe", None, ()), "", ("", "", ""), None)
    assert zeilen_schluessel({"material": "pe", "quantity": "5000"})[-1] == 5000


ZEILE_PASST = [
    # (zeile, spezifikation, menge, erwartet)
    ({"material": "pe", "material_thickness": 50, "quantity": 5000}, {"material": "PE", "material_thickness": "50",
                                                                      "print_sides": "two_sided"}, 5000, True),
    ({"material": "pe", "material_thickness": 50, "quantity": 5000, "key_version": 2},
     {"material": "pe", "material_thickness": 50, "print_sides": "two_sided"}, 5000, False),
    ({"material": "pe", "material_thickness": 50, "quantity": 5000, "key_version": 2, "print_sides": "none"},
     {"material": "pe", "material_thickness": 50}, 5000, True),
    ({"material": "pe", "material_thickness": 50, "quantity": None, "key_version": 2},
     {"material": "pe", "material_thickness": 50}, 0, True),
    ({"material": "pe", "material_thickness": 50, "quantity": 0}, {"material": "pe", "material_thickness": 50},
     None, True),
    ({"material": "pe", "material_thickness": 50, "quantity": 0}, {"material": "pe", "material_thickness": 50},
     5000, False),
    ({"material": "pe", "material_thickness": 30, "quantity": 5000}, {"material": "pe", "material_thickness": 50},
     5000, False),
    ({"material": "pe", "material_look": "matt", "quantity": 5000, "key_version": 2},
     {"material": "pe", "material_look": "glanz"}, 5000, False),
    ({"material": "pe", "material_look": "matt", "quantity": 5000},
     {"material": "pe", "material_look": "glanz"}, 5000, True),
    (None, {"material": "pe"}, None, False),
]


@pytest.mark.parametrize("zeile,spez,stueck,erwartet", ZEILE_PASST)
def test_zeile_passt_python(zeile, spez, stueck, erwartet):
    assert zeile_passt(zeile, spez, stueck) is erwartet


def test_zeile_passt_browser():
    js = js_aufrufen(MODUL, "zeilePasst", [[z, s, m] for z, s, m, _ in ZEILE_PASST])
    assert js == [e for *_, e in ZEILE_PASST]


def _kombi(material, dicke, seiten, farben, hm, hd, look=None, verbund=None, motiv=None):
    return {"material": material, "material_thickness": dicke, "material_look": look,
            "compound_materials": verbund, "print_sides": seiten, "color_count": farben,
            "print_motif": motiv, "ist_hauptmaterial": hm, "ist_hauptdruck": hd}


KOMBINATIONEN = [
    # Material x Druck, Hauptmaterial zuerst, je Material Hauptdruck zuerst
    ({"material": "ldpe", "material_thickness": 50, "compound_materials": [],
      "print_sides": "one_sided", "color_count": "2",
      "material_alternatives": [{"material": "hdpe", "material_thickness": 30}],
      "print_alternatives": [{"print_sides": "two_sided", "color_count": "4"}]},
     [_kombi("ldpe", 50, "one_sided", "2", True, True, verbund=[]),
      _kombi("ldpe", 50, "two_sided", "4", True, False, verbund=[]),
      _kombi("hdpe", 30, "one_sided", "2", False, True),
      _kombi("hdpe", 30, "two_sided", "4", False, False)]),
    # Unbedruckter Hauptdruck ist eine Kombination; leere Alternativen fallen weg
    ({"material": "pe", "material_alternatives": [{"material": " "}, {"material_thickness": 20}, "x"],
      "print_alternatives": [{}, {"print_sides": "", "color_count": None, "print_motif": "  "}]},
     [_kombi("pe", None, None, None, True, True)]),
    # Alternative "unbedruckt" gleicht dem unbedruckten Hauptdruck -> einmal
    ({"material": "pe", "print_alternatives": [{"print_sides": "none"}, {"color_count": "0"}]},
     [_kombi("pe", None, None, None, True, True)]),
    # Optik-Alternative bei gleichem Material: eigene Kombination
    ({"material": "pe", "material_thickness": 50, "material_look": "transparent",
      "material_alternatives": [{"material": "PE", "material_thickness": "50", "material_look": "weiss"}]},
     [_kombi("pe", 50, None, None, True, True, look="transparent"),
      _kombi("PE", "50", None, None, False, True, look="weiss")]),
    # Nach alter Freigabe: Alternative = Hauptauswahl -> nur einmal
    ({"material": "hdpe", "material_thickness": 30, "print_sides": "two_sided", "color_count": "4",
      "material_alternatives": [{"material": "hdpe", "material_thickness": 30}],
      "print_alternatives": [{"print_sides": "two_sided", "color_count": "4"}]},
     [_kombi("hdpe", 30, "two_sided", "4", True, True)]),
    # Mit offered_spec: die urspruengliche Reihenfolge trotz ueberschriebener Hauptfelder
    ({"material": "hdpe", "material_thickness": 30, "print_sides": "two_sided", "color_count": "4",
      "offered_spec": {"material": "ldpe", "material_thickness": 50, "material_look": None,
                       "compound_materials": [], "print_sides": "one_sided", "color_count": "2",
                       "print_motif": None},
      "material_alternatives": [{"material": "hdpe", "material_thickness": 30}],
      "print_alternatives": [{"print_sides": "two_sided", "color_count": "4"}]},
     [_kombi("ldpe", 50, "one_sided", "2", True, True, verbund=[]),
      _kombi("ldpe", 50, "two_sided", "4", True, False, verbund=[]),
      _kombi("hdpe", 30, "one_sided", "2", False, True),
      _kombi("hdpe", 30, "two_sided", "4", False, False)]),
    # offered_spec nur teilweise: der Rest aus den Hauptfeldern
    ({"material": "hdpe", "print_sides": "one_sided", "offered_spec": {"material": "ldpe"}},
     [_kombi("ldpe", None, "one_sided", None, True, True)]),
    # offered_spec kein dict: Hauptfelder
    ({"material": "pe", "offered_spec": "kaputt"}, [_kombi("pe", None, None, None, True, True)]),
    ({}, [_kombi(None, None, None, None, True, True)]),
]


@pytest.mark.parametrize("position,erwartet", KOMBINATIONEN)
def test_kombinationen_python(position, erwartet):
    assert kombinationen(position) == erwartet


def test_kombinationen_browser():
    js = js_aufrufen(MODUL, "kombinationen", [[p] for p, _ in KOMBINATIONEN])
    assert js == [e for _, e in KOMBINATIONEN]


def test_angebotene_spezifikation():
    position = {"material": "hdpe", "material_thickness": 30, "color_count": "4",
                "offered_spec": {"material": "ldpe", "color_count": None}}
    assert angebotene_spezifikation(position) == {
        "material": "ldpe", "material_thickness": 30, "material_look": None, "compound_materials": None,
        "print_sides": None, "color_count": None, "print_motif": None}
    faelle = [[position], [{"material": "pe"}], [{}], [None], [{"offered_spec": []}]]
    assert js_aufrufen(MODUL, "angeboteneSpezifikation", faelle) \
        == [angebotene_spezifikation(p) for (p,) in faelle]


HAUPTZEILE = [
    # Je Menge die Zeile der Hauptauswahl (ldpe 50, 1-seitig/2), nicht die erste
    ({**DRUCK_POS, "variants": [DRUCK_POS["variants"][i] for i in (3, 1, 0, 5, 4)]},
     [(10000, 0), (20000, 4)]),
    # Nach der Freigabe zaehlt offered_spec, nicht die Hauptfelder
    ({**DRUCK_POS, "material": "hdpe", "material_thickness": 30, "print_sides": "two_sided", "color_count": "4",
      "offered_spec": {"material": "ldpe", "material_thickness": 50, "print_sides": "one_sided",
                       "color_count": "2"}},
     [(10000, 0), (20000, 4)]),
    # Ohne Treffer die erste der Menge; ohne Menge als None; nicht angebotene zaehlen nicht
    ({"material": "pp", "variants": [_z(0, "pe", 50, 5000), _z(1, "pe", 50, None),
                                     _z(2, "pe", 50, 0), _z(3, "pp", None, 5000, is_offered=False)]},
     [(5000, 0), (None, 1)]),
    ({"variants": []}, []),
]


@pytest.mark.parametrize("position,erwartet", HAUPTZEILE)
def test_hauptzeile_je_menge_python(position, erwartet):
    assert [(m, _nr(z)) for m, z in hauptzeile_je_menge(position)] == erwartet


def test_hauptzeile_je_menge_browser():
    js = js_aufrufen(MODUL, "hauptzeileJeMenge", [[p] for p, _ in HAUPTZEILE])
    assert [[(m, _nr(z)) for m, z in eins] for eins in js] == [e for _, e in HAUPTZEILE]


OHNE_MENGE = [
    ({"quantity": 5000}, False),
    ({"quantity": 0}, True),
    ({"quantity": None}, True),
    ({}, True),
    ({"quantity": 0, "selected_quantity": 5000}, False),
    ({"quantity": 5000, "selected_quantity": 0}, True),
    ({"quantity": 5000, "selected_quantity": ""}, False),
    ({"quantity": 5000, "selected_quantity": "abc"}, False),
    ({"quantity": 0, "approved": False}, False),
    ({"quantity": 0, "approved": True}, True),
    ({"quantity": "20000.0"}, True),   # wie effective_quantity: int("20000.0") scheitert
    ({"quantity": " 1_000 "}, False),
    ({"quantity": -5}, True),
    ({"quantity": 0, "is_stock_item": True}, True),
    (None, False),
    ("x", False),
]


@pytest.mark.parametrize("position,erwartet", OHNE_MENGE)
def test_ohne_menge_python(position, erwartet):
    assert ohne_menge(position) is erwartet


def test_ohne_menge_browser():
    js = js_aufrufen(VERKAUFSPREIS, "ohneMenge", [[p] for p, _ in OHNE_MENGE])
    assert js == [e for _, e in OHNE_MENGE]


def test_positionen_ohne_menge():
    items = [{"position_number": 3, "quantity": 0}, {"quantity": 100},
             {"quantity": 0, "approved": False}, {"quantity": None}]
    assert positionen_ohne_menge(items) == [3, 4]


# ---------------------------------------------------------------------------
# Zufallspositionen mit Optik, Druck, Alternativen, key_version, is_offered
# ---------------------------------------------------------------------------

LOOKS = ["matt", "Matt ", "glanz", "", None]
SEITEN_NEU = ["one_sided", "two_sided", "none", "None", "", None]
FARBEN_NEU = ["2", 2, "4", 4, "0", 0, "", None, "fz"]
MOTIVE = ["Logo A", "logo a ", "B", "", None]
KEY_VERSIONEN = [None, 1, 2, "2", 3, "abc", True]
ANGEBOTEN = [True, False, None, 0, "false"]
MENGEN_NEU = [10000, 20000, "20000", 0, None, "abc", 15000, 20000.0]


def _material_neu(rnd):
    return {"material": rnd.choice(["ldpe", "LDPE ", "hdpe", "pe", "", None, " "]),
            "material_thickness": rnd.choice([50, "50", 30, "12,5", 12.5, 0, None]),
            "material_look": rnd.choice(LOOKS),
            "compound_materials": _verbund(rnd)}


def _druck_neu(rnd):
    return {"print_sides": rnd.choice(SEITEN_NEU), "color_count": rnd.choice(FARBEN_NEU),
            "print_motif": rnd.choice(MOTIVE)}


def _zufall_neu(rnd):
    position = {**_material_neu(rnd), **_druck_neu(rnd)}
    if rnd.random() < 0.7:
        position["material_alternatives"] = [_material_neu(rnd) for _ in range(rnd.randint(0, 3))]
    if rnd.random() < 0.7:
        position["print_alternatives"] = [_druck_neu(rnd) for _ in range(rnd.randint(0, 3))]
    if rnd.random() < 0.3:
        spez = {**_material_neu(rnd), **_druck_neu(rnd)}
        position["offered_spec"] = {k: v for k, v in spez.items() if rnd.random() < 0.8}
    if rnd.random() < 0.8:
        position["selected_quantity"] = rnd.choice(FREIGABEN)
    vorlagen = [position] + (position.get("material_alternatives") or [])
    drucke = [position] + (position.get("print_alternatives") or [])
    zeilen_ = []
    for nr in range(rnd.randint(0, 8)):
        if rnd.random() < 0.7:
            m, d = rnd.choice(vorlagen), rnd.choice(drucke)
            zeile = {f: m.get(f) for f in ("material", "material_thickness", "material_look",
                                            "compound_materials")}
            zeile.update({f: d.get(f) for f in ("print_sides", "color_count", "print_motif")})
        else:
            zeile = {**_material_neu(rnd), **_druck_neu(rnd)}
        zeile = {k: v for k, v in zeile.items() if rnd.random() < 0.9}
        zeile.update({"_nr": nr, "quantity": rnd.choice(MENGEN_NEU),
                      "selected_vk_per_1000": rnd.choice(VK)})
        if rnd.random() < 0.7:
            zeile["key_version"] = rnd.choice(KEY_VERSIONEN)
        if rnd.random() < 0.5:
            zeile["is_offered"] = rnd.choice(ANGEBOTEN)
        if rnd.random() < 0.2:
            zeile["is_base"] = rnd.random() < 0.7
        zeilen_.append(zeile)
    position["variants"] = zeilen_
    return position


@pytest.fixture(scope="module")
def neue_positionen():
    rnd = random.Random(20261127_2)
    return [_zufall_neu(rnd) for _ in range(2500)]


def test_zufall_neu_gewaehlte_zeile(neue_positionen):
    js = js_aufrufen(MODUL, "gewaehlteZeile", [[p] for p in neue_positionen])
    abweichend = [p for p, j in zip(neue_positionen, js) if _nr(gewaehlte_zeile(p)) != _nr(j)]
    assert not abweichend, abweichend[:2]
    # Die Stichprobe trifft volle Zeilen, Joker und "keine Zeile"
    getroffen = {gewaehlte_zeile(p) is None for p in neue_positionen}
    assert getroffen == {True, False}


def test_zufall_neu_kombinationen(neue_positionen):
    js = js_aufrufen(MODUL, "kombinationen", [[p] for p in neue_positionen])
    py = [kombinationen(p) for p in neue_positionen]
    abweichend = [(p, a, b) for p, a, b in zip(neue_positionen, py, js) if a != b]
    assert not abweichend, abweichend[:2]
    assert max(len(k) for k in py) >= 6


def test_zufall_neu_hauptzeile(neue_positionen):
    js = js_aufrufen(MODUL, "hauptzeileJeMenge", [[p] for p in neue_positionen])
    py = [[[m, _nr(z)] for m, z in hauptzeile_je_menge(p)] for p in neue_positionen]
    assert [[[m, _nr(z)] for m, z in eins] for eins in js] == py


def test_zufall_neu_schluessel(neue_positionen):
    quellen = neue_positionen + [v for p in neue_positionen for v in p["variants"]]
    quellen += [a for p in neue_positionen for a in (p.get("material_alternatives") or [])
                + (p.get("print_alternatives") or [])]
    for py, js_name, als_json in ((optik_schluessel, "optikSchluessel", False),
                                  (druck_schluessel, "druckSchluessel", True),
                                  (kombi_schluessel, "kombiSchluessel", True),
                                  (zeilen_schluessel, "zeilenSchluessel", True),
                                  (material_schluessel, "materialSchluessel", True)):
        js = js_aufrufen(MODUL, js_name, [[q] for q in quellen])
        js = [json.loads(k) for k in js] if als_json else js
        assert js == [_liste(py(q)) for q in quellen], js_name


def test_zufall_neu_zeile_passt(neue_positionen):
    faelle = []
    for p in neue_positionen[:800]:
        spez = angebotene_spezifikation(p)
        for v in p["variants"]:
            faelle.append([v, p, p.get("selected_quantity")])
            faelle.append([v, spez, v.get("quantity")])
    js = js_aufrufen(MODUL, "zeilePasst", faelle)
    assert js == [zeile_passt(*f) for f in faelle]
    assert set(js) == {True, False}


def test_zufall_neu_angebotene_spezifikation(neue_positionen):
    js = js_aufrufen(MODUL, "angeboteneSpezifikation", [[p] for p in neue_positionen])
    assert js == [angebotene_spezifikation(p) for p in neue_positionen]


def test_zufall_ohne_menge():
    rnd = random.Random(2711)
    werte = [0, None, "", 5000, "5000", " 5000 ", "5_000", "20000.0", -3, 2.7, "abc", True, False, [], "0"]
    faelle = [{k: rnd.choice(werte) for k in ("quantity", "selected_quantity") if rnd.random() < 0.8}
              for _ in range(1500)]
    for f in faelle:
        if rnd.random() < 0.2:
            f["approved"] = rnd.choice([True, False, None])
    js = js_aufrufen(VERKAUFSPREIS, "ohneMenge", [[f] for f in faelle])
    assert js == [ohne_menge(f) for f in faelle]
    assert set(js) == {True, False}
