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

#: Mit dem Code **vor** dem Umbau berechnet (Stand 348248dd).
REFERENZ_HASHES = ['bd287342ebabcfe2', 'eaac5c38818b68ec', 'eaac5c38818b68ec', 'eaac5c38818b68ec', 'eaac5c38818b68ec', '766a0ea19aaec430', '453f63528c992f0e', '278a5d1d70f9dbe4', '5774431a4b9ccb88', '77a47b9f587e89c3', '6a35b171298c73a3', '278a5d1d70f9dbe4', '766a0ea19aaec430', '766a0ea19aaec430', '766a0ea19aaec430', '766a0ea19aaec430', '766a0ea19aaec430', '766a0ea19aaec430', '745b8af3089f9ec4', 'b8d988c359c4741b', 'b8d988c359c4741b', 'c85fda76a5b739b5', 'f6bc8be732b848cf', 'edac1a1283f0b173', '123fe927de49ca61', '857b6421f3518c3e', '576b9a7f6bfa7dea', 'fbd18e31686ce3e1', 'fbd18e31686ce3e1', '02e416355335f3a9', 'fbd18e31686ce3e1', '4f4d177376abe051', 'eaac5c38818b68ec', 'eaac5c38818b68ec', 'b5f6bc86385d196a', 'b5f6bc86385d196a', '4fad14362146a266', '4fad14362146a266', 'b524f545326a17ce', 'b524f545326a17ce', '1558c3ef3162c326', '1558c3ef3162c326', 'ac540a5230b61084', '8eb1840a22e54bc4', '16b00237dd1f6b47', '50de5fde2c4b5dab', '0d9107dd459212b5', 'f7e99854ee916e5e', 'bac592b282ee7d4b', 'a789e9bfd3d32f4e', '87d9f4ed5ea47bcb', 'eaac5c38818b68ec', '4fad14362146a266']


def _js(items):
    return js_aufrufen(MODUL, "generateItemFingerprint", [[i] for i in items])


def test_hashes_unveraendert():
    """Gespeicherte Hashes bleiben gueltig: Varianten und Musterlager finden sich wieder."""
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
])
def test_dublette_wie_im_server(a, b, gleich):
    ja, jb = _js([a, b])
    assert (ja == jb) is gleich
    assert (generate_variant_property_hash(a) == generate_variant_property_hash(b)) is gleich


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
