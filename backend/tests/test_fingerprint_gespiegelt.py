"""
Duplikaterkennung: Browser und Server rechnen Zeichen fuer Zeichen gleich
(AUDIT.md #123).

Die Spezifikation einer Position wird zweimal normalisiert: im Backend
(`routes/helpers/variants.variant_property_string`, daraus der
`property_hash`) und im Browser (`utils/itemFingerprint.generateItemFingerprint`,
Bestellimport in die Verkaufsanfrage). Vorher wichen beide ab - das Frontend
kannte `compound_materials` nicht, leer und 0 waren dort verschieden, 0,125 und
0,12 auch. Findet der Browser eine Dublette, legt der Import die Position gar
nicht erst an; ein Fehlalarm verschluckte also eine Position mit anderem
Verbund.

**Das Backend ist die Vorlage**, weil sein Hash gespeichert ist (Varianten,
Musterlager mit Unique-Index). Drei Pruefungen:

1. Die Hashes sind dieselben wie vor dem Umbau (Referenzwerte aus dem alten
   Code) - kein gespeicherter Hash kippt.
2. Fuer jeden Fall liefert der Browser **denselben Text** wie das Backend.
3. Dasselbe fuer ein paar tausend zufaellig erzeugte Positionen.

Die JS-Seite laeuft ueber Node aus der echten Datei (`_node.js_aufrufen`).
"""
import os
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "test-secret")

from routes.helpers.variants import (  # noqa: E402
    generate_variant_property_hash, variant_property_string,
)
from _node import js_aufrufen  # noqa: E402

MODUL = "utils/itemFingerprint.js"

BASIS = {"material": "LDPE", "material_thickness": 50, "width": 400, "length": 600,
         "print_sides": "none", "color_count": "0"}
FAELLE = [
    {},
    BASIS,
    {**BASIS, "material": "  ldpe "},
    {**BASIS, "width": "400"},
    {**BASIS, "width": 400.0},
    {**BASIS, "width": "400,5"},                 # deutsches Komma
    {**BASIS, "width": "400.5"},
    {**BASIS, "width": 0.125},                   # Rundungs-Gleichstand
    {**BASIS, "width": 0.375},
    {**BASIS, "width": -0.125},
    {**BASIS, "width": 2.675},
    {**BASIS, "width": 0.12},
    {**BASIS, "width": ""},
    {**BASIS, "width": 0},
    {**BASIS, "width": None},
    {**BASIS, "width": "null"},
    {**BASIS, "width": "abc"},
    {**BASIS, "width": "12abc"},
    {**BASIS, "width": " 12 "},
    {**BASIS, "width": "1_000"},
    {**BASIS, "width": "1e3"},
    {**BASIS, "width": 1e16},
    {**BASIS, "width": 123456789.987},
    {**BASIS, "width": -0.001},
    {**BASIS, "width": True},
    {**BASIS, "material": None, "material_look": "null", "print_motif": "none"},
    {**BASIS, "color_count": 4},
    {**BASIS, "compound_materials": [{"material": "PET", "thickness": 12}, {"material": "PE", "thickness": 50}]},
    {**BASIS, "compound_materials": [{"material": "PE", "thickness": 50}, {"material": "PET", "thickness": 12}]},
    {**BASIS, "compound_materials": [{"material": "PET", "thickness": 12}, {"material": "ALU", "thickness": 9}]},
    {**BASIS, "compound_materials": [{"material": "pet", "thickness": "12"}, {"material": "PE", "thickness": 50.0}]},
    {**BASIS, "compound_materials": [{"material": "PE", "thickness": 50}, {"material": "PE", "thickness": 20}]},
    {**BASIS, "compound_materials": []},
    {**BASIS, "compound_materials": None},
    {**BASIS, "template_values": {"druck": "Rot", "stanzung": True, "menge": 2.0}},
    {**BASIS, "template_values": {"menge": 2, "stanzung": 1, "druck": "rot "}},
    {**BASIS, "template_values": {"druck": "rot", "eil": False, "leer": "", "null": None, "z": 0}},
    {**BASIS, "template_values": {"druck": "rot"}},
    {**BASIS, "template_values": {"liste": ["b", "a", "C"]}},
    {**BASIS, "template_values": {"liste": ["a", "C", "b"]}},
    {**BASIS, "template_values": {"alt": {"primary": "rot", "alternatives": ["blau"]}}},
    {**BASIS, "template_values": {"alt": {"primary": "rot", "alternatives": ["gruen"]}}},
    {**BASIS, "template_values": {"obj": {"a b": 1, "a": 2}}},
    {**BASIS, "template_values": {"obj": {"b": [2, 1], "a": {"x": 0.03125}}}},
    {**BASIS, "template_values": {"zahl": 0.03125}},
    {**BASIS, "template_values": {"zahl": 0.09375}},
    {**BASIS, "template_values": {"zahl": 1.23456789}},
    {**BASIS, "template_values": {"zahl": -0.00001}},
    {**BASIS, "template_values": {"zahl": 1e20}},
    {**BASIS, "template_values": {"Groß": "Ä", "ümlaut": "ß"}},
    {**BASIS, "template_values": {"emoji": ["😀", "z"]}},
    {**BASIS, "template_values": ["kein", "dict"]},
    {**BASIS, "template_id": "t1", "template_version": 3, "template_values": {"druck": "rot"}},
]

#: Mit dem Code **vor** dem Umbau berechnet (Stand 348248dd). Einzige gewollte
#: Aenderung: Fall 5 ("400,5") galt dort als 0 und ist jetzt 400,5 - derselbe
#: Hash wie Fall 6 ("400.5").
REFERENZ_HASHES = ['bd287342ebabcfe2', 'eaac5c38818b68ec', 'eaac5c38818b68ec', 'eaac5c38818b68ec', 'eaac5c38818b68ec', '453f63528c992f0e', '453f63528c992f0e', '278a5d1d70f9dbe4', '5774431a4b9ccb88', '77a47b9f587e89c3', '6a35b171298c73a3', '278a5d1d70f9dbe4', '766a0ea19aaec430', '766a0ea19aaec430', '766a0ea19aaec430', '766a0ea19aaec430', '766a0ea19aaec430', '766a0ea19aaec430', '745b8af3089f9ec4', 'b8d988c359c4741b', 'b8d988c359c4741b', 'c85fda76a5b739b5', 'f6bc8be732b848cf', 'edac1a1283f0b173', '123fe927de49ca61', '857b6421f3518c3e', '576b9a7f6bfa7dea', 'fbd18e31686ce3e1', 'fbd18e31686ce3e1', '02e416355335f3a9', 'fbd18e31686ce3e1', '4f4d177376abe051', 'eaac5c38818b68ec', 'eaac5c38818b68ec', 'b5f6bc86385d196a', 'b5f6bc86385d196a', '4fad14362146a266', '4fad14362146a266', 'b524f545326a17ce', 'b524f545326a17ce', '1558c3ef3162c326', '1558c3ef3162c326', 'ac540a5230b61084', '8eb1840a22e54bc4', '16b00237dd1f6b47', '50de5fde2c4b5dab', '0d9107dd459212b5', 'f7e99854ee916e5e', 'bac592b282ee7d4b', 'a789e9bfd3d32f4e', '87d9f4ed5ea47bcb', 'eaac5c38818b68ec', '4fad14362146a266']


def _js(items):
    return js_aufrufen(MODUL, "generateItemFingerprint", [[i] for i in items])


def test_hashes_unveraendert():
    """Gespeicherte Hashes bleiben gueltig: Varianten und Musterlager finden sich
    wieder. Geaendert hat sich nur ein Wert mit deutschem Dezimalkomma."""
    assert [generate_variant_property_hash(f) for f in FAELLE] == REFERENZ_HASHES


def test_browser_schreibt_denselben_text():
    js = _js(FAELLE)
    abweichend = [(i, variant_property_string(f), j)
                  for i, (f, j) in enumerate(zip(FAELLE, js)) if variant_property_string(f) != j]
    assert not abweichend, abweichend[:3]


@pytest.mark.parametrize("a, b, gleich", [
    # Der Befund: anderer Verbund ist eine andere Spezifikation.
    (FAELLE[27], FAELLE[29], False),
    # Reihenfolge und Schreibweise des Verbunds zaehlen nicht.
    (FAELLE[27], FAELLE[28], True),
    (FAELLE[27], FAELLE[30], True),
    # Leer, 0, None und Unlesbares sind fuer den Server dieselbe Angabe.
    (FAELLE[12], FAELLE[13], True),
    (FAELLE[12], FAELLE[16], True),
    # 0,125 rundet der Server (wie Python) auf 0,12.
    (FAELLE[7], FAELLE[11], True),
    (FAELLE[1], FAELLE[4], True),
    (FAELLE[34], FAELLE[35], True),
    # Deutsches Dezimalkomma: frueher im Server 0 (wie leer), im Browser 400.
    (FAELLE[5], FAELLE[6], True),
    (FAELLE[5], FAELLE[12], False),
    (FAELLE[5], FAELLE[1], False),
])

def test_dublette_wie_im_server(a, b, gleich):
    ja, jb = _js([a, b])
    assert (ja == jb) is gleich
    assert (generate_variant_property_hash(a) == generate_variant_property_hash(b)) is gleich


@pytest.mark.parametrize("text, zahl", [
    ("400,5", 400.5), (" -3,25 ", -3.25), ("1.234,5", 1234.5), ("12.345.678,9", 12345678.9),
    ("0,125", 0.125), ("+7,0", 7),
])
def test_deutsches_dezimalkomma(text, zahl):
    a = {"width": text, "compound_materials": [{"material": "PE", "thickness": text}]}
    b = {"width": zahl, "compound_materials": [{"material": "PE", "thickness": zahl}]}
    ja, jb = _js([a, b])
    assert ja == jb == variant_property_string(a) == variant_property_string(b)


@pytest.mark.parametrize("text", ["1,2,3", "1.23,4", "1,", ",5", "1 234,5", "abc,5"])
def test_kein_zahlformat_bleibt_null(text):
    """Was weder Python noch das deutsche Format lesen, zaehlt weiter als 0."""
    ja, jleer = _js([{"width": text}, {"width": ""}])
    assert ja == jleer == variant_property_string({"width": text}) == variant_property_string({"width": ""})


def _zufallswert(rnd):
    art = rnd.randrange(14)
    if art == 0:
        return None
    if art == 1:
        return ""
    if art == 2:
        return rnd.choice(["null", "none", "abc", "1,5", " 12 ", "1_000", "1e3", ".5", "-0",
                           "inf", "nan", "12abc", "0.125", "+3.", "1__0"])
    if art == 3:
        return rnd.randint(-5, 5) / 8          # Gleichstand bei 2 Stellen
    if art == 4:
        return rnd.randint(-40, 40) / 32       # Gleichstand bei 4 Stellen
    if art == 5:
        return round(rnd.uniform(-1000, 1000), rnd.randint(0, 6))
    if art == 6:
        return rnd.randint(-10 ** 6, 10 ** 6)
    if art == 7:
        return rnd.choice([True, False])
    if art == 8:
        return rnd.choice([1e16, 1.5e17, 1e-5, 0.0001, -0.0, 123456789.987654, 1e20])
    if art == 9:
        return str(round(rnd.uniform(-100, 100), rnd.randint(0, 5)))
    if art == 10:
        return rnd.uniform(-1, 1) * 10 ** rnd.randint(-6, 8)
    if art == 11:
        # „ｚ" (U+FF5A) gegen „😀" (U+1F600): nach UTF-16 steht das Emoji vorn,
        # nach Codepunkten hinten - genau da unterscheidet sich die Sortierung.
        return rnd.choice(["LDPE", "  pe ", "Ä", "ß", "😀", "ｚ", "", "Rot", "rot", "İ"])
    if art == 12:
        return [_zufallswert(rnd) for _ in range(rnd.randint(0, 3))]
    return {rnd.choice(["a", "a b", "B", "ü", "😀", "ｚ"]): _zufallswert(rnd) for _ in range(rnd.randint(0, 3))}


def _zufallsposition(rnd):
    item = {}
    for feld in ("material", "material_look", "print_sides", "color_count", "print_motif"):
        if rnd.random() < 0.7:
            # Textfelder: keine Kommazahl (siehe Grenze im Kopf von itemFingerprint.js)
            wert = _zufallswert(rnd)
            item[feld] = wert if not isinstance(wert, (float, list, dict)) else "x"
    for feld in ("material_thickness", "width", "length", "bottom_width", "bottom_fold",
                 "header_size", "side_pocket", "folds", "flap"):
        if rnd.random() < 0.7:
            wert = _zufallswert(rnd)
            item[feld] = wert if not isinstance(wert, (list, dict)) else 7
    if rnd.random() < 0.5:
        item["compound_materials"] = [
            {"material": rnd.choice(["PE", "pet", "ALU", " pe", None]),
             "thickness": _zufallswert(rnd) if rnd.random() < 0.8 else 12}
            for _ in range(rnd.randint(0, 3))
        ]
        for cm in item["compound_materials"]:
            if isinstance(cm["thickness"], (list, dict)):
                cm["thickness"] = 5
    if rnd.random() < 0.7:
        item["template_values"] = {rnd.choice(["druck", "Druck", "eil", "ü", "a b", "a", "😀", "ｚ"]): _zufallswert(rnd)
                                   for _ in range(rnd.randint(0, 5))}
    return item


def test_zufaellige_positionen():
    rnd = random.Random(20260925)
    items = [_zufallsposition(rnd) for _ in range(3000)]
    js = _js(items)
    abweichend = [(item, variant_property_string(item), j)
                  for item, j in zip(items, js) if variant_property_string(item) != j]
    assert not abweichend, f"{len(abweichend)} Abweichungen, z. B. {abweichend[:2]}"


def test_sortierung_nach_codepunkten():
    """Python sortiert nach Codepunkten, `Array.prototype.sort` nach UTF-16:
    „😀" (U+1F600) steht dort vor „ｚ" (U+FF5A), in Python dahinter."""
    items = [
        {"template_values": {"liste": ["ｚ", "😀", "a"]}},
        {"template_values": {"obj": {"😀": 1, "ｚ": 2}}},
        {"template_values": {"😀": "x", "ｚ": "y"}},
        {"compound_materials": [{"material": "😀", "thickness": 1}, {"material": "ｚ", "thickness": 1}]},
    ]
    assert _js(items) == [variant_property_string(i) for i in items]


# ---------------------------------------------------------------------------
# Die Entscheidung: welche Position wird zusammengelegt?
# ---------------------------------------------------------------------------

def _server_index(positionen, neu):
    """`findDuplicatePosition` aus Sicht des Servers (`deduplicate_inquiry_items`)."""
    from routes.helpers.inquiries import _is_same_item

    if neu.get("group_id"):
        return -1
    fingerprint = generate_variant_property_hash(neu)
    neu_s = {**neu, "article_id": neu.get("article_id") or ""}
    for i, pos in enumerate(positionen):
        # Der Server sieht die Artikel-ID so, wie das Formular sie speichert.
        if _is_same_item(neu_s, fingerprint, {**pos, "article_id": pos.get("article_id") or ""}):
            return i
    return -1


def _js_index(faelle):
    return js_aufrufen(MODUL, "findDuplicatePosition", faelle)


@pytest.mark.parametrize("positionen, neu, erwartet", [
    # Der Befund: gleiches Produkt, beide ohne Variante, andere Masse - zwei Positionen.
    ([{"article_id": "a1", "width": 400}], {"article_id": "a1", "width": 500}, -1),
    ([{"article_id": "a1", "width": 400}], {"article_id": "a1", "width": "400"}, 0),
    # Leere Variantennummern sind keine gleiche Nummer.
    ([{"article_id": "a1", "variant_number": "", "width": 1}], {"article_id": "a1", "width": 2}, -1),
    ([{"article_id": "a1", "variant_number": "V1", "width": 1}],
     {"article_id": "a1", "variant_number": " v1", "width": 2}, 0),
    ([{"article_id": "a1", "variant_id": "x", "width": 1}], {"article_id": "a1", "variant_id": "x", "width": 2}, 0),
    # Fehlende Artikel-ID passt nicht zu einer gesetzten.
    ([{"article_id": "a1", "width": 1}], {"width": 1}, -1),
    ([{"article_id": "", "width": 1}], {"width": 1}, 0),
    # „Weitere Masse" werden nie zusammengelegt.
    ([{"article_id": "a1", "width": 1, "group_id": "g"}], {"article_id": "a1", "width": 1}, -1),
    ([{"article_id": "a1", "width": 1}], {"article_id": "a1", "width": 1, "group_id": "g"}, -1),
    # Anderer Verbund ist eine andere Position.
    ([{"article_id": "a1", "compound_materials": [{"material": "PET", "thickness": 12}]}],
     {"article_id": "a1", "compound_materials": [{"material": "ALU", "thickness": 9}]}, -1),
    # Die erste passende gewinnt.
    ([{"article_id": "a1", "width": 9}, {"article_id": "a1", "width": 1}, {"article_id": "a1", "width": 1}],
     {"article_id": "a1", "width": 1}, 1),
])
def test_regel_wie_im_server(positionen, neu, erwartet):
    assert _server_index(positionen, neu) == erwartet
    assert _js_index([[positionen, neu]]) == [erwartet]


def test_regel_zufaellig_wie_im_server():
    rnd = random.Random(4711)

    def position():
        # wenige Werte in verschiedener Schreibweise, damit Treffer vorkommen
        item = {"width": rnd.choice([400, "400", 400.0, "400,0", 500, "", None]),
                "material": rnd.choice(["LDPE", " ldpe", None, "PP"])}
        if rnd.random() < 0.3:
            item["compound_materials"] = rnd.choice([
                [{"material": "PET", "thickness": 12}],
                [{"material": "pet", "thickness": "12,0"}],
                [{"material": "ALU", "thickness": 9}],
                [],
            ])
        if rnd.random() < 0.2:
            item["template_values"] = {"druck": rnd.choice(["rot", "Rot ", "blau", "", False])}
        item["article_id"] = rnd.choice(["a1", "a2", "", None])
        if rnd.random() < 0.3:
            item["variant_id"] = rnd.choice(["v1", "v2", ""])
        if rnd.random() < 0.3:
            item["variant_number"] = rnd.choice(["N1", " n1", "", None, "N2"])
        if rnd.random() < 0.1:
            item["group_id"] = "g1"
        return item

    faelle = [[[position() for _ in range(rnd.randint(0, 6))], position()] for _ in range(1500)]
    erwartet = [_server_index(p, n) for p, n in faelle]
    assert _js_index(faelle) == erwartet
    assert sum(e >= 0 for e in erwartet) > 100, "zu wenige Treffer - der Test prueft kaum etwas"

