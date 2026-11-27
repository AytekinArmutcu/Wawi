"""
Summe, Frei-Haus-Warenwert/Transport und Basiszeile des Angebots nur aus
**angebotenen** Preiszeilen (Preis je Kombination, Schritt C, CLAUDE.md 5.4,
5.6b, 7).

* `utils.pricing.calculate_item_total` (Spiegel `quoteTotals.calcItemTotalFromVariants`):
  vor der Freigabe `utils.preiszeilen.angebotsbasis` (``is_base`` unter den
  angebotenen, sonst Hauptauswahl x Basismenge, sonst die erste angebotene),
  danach `gewaehlte_zeile`; nicht angebotene Zeilen zaehlen nie.
* `utils.transport_kombinationen.virtuelle_positionen` (Spiegel
  `transportKombinationen.virtuellePositionen`, **JS ist die Vorlage**): je
  Menge die Zeile der Hauptauswahl (`hauptzeile_je_menge`), Rueckfall die
  erste angebotene der Menge.
* `routes/sales.build_quote_item`: Basiszeile unter den angebotenen, eine
  Zeile ohne Menge setzt keine Menge, spiegelt aber EK/Lieferant/Lieferzeit/VK.
* `ohne_verkaufspreis`: eine nicht angebotene Zeile mit VK zaehlt nicht.

**Bestandsdaten unveraendert:** Zufallspositionen, wie die alten Erzeuger sie
anlegten (Altzeilen ohne ``key_version``, alle angeboten, Hauptmaterial vorn,
``is_base`` an Hauptmaterial x Menge), ergeben mit der alten Fassung (hier
nachgebaut) dieselbe Summe und dieselben virtuellen Positionen.
"""
import asyncio
import json
import os
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "test-secret")

from utils.preiszeilen import angebotsbasis, basiszeile, gewaehlte_zeile, kombi_der_zeile, kombinationen  # noqa: E402
from utils.pricing import calculate_item_total, ohne_verkaufspreis  # noqa: E402
from utils.transport_kombinationen import _cent, _kopf, _zahl, menge_de, virtuelle_positionen  # noqa: E402
from _node import js_aufrufen  # noqa: E402

SUMMEN = "components/sales/quote/quoteTotals.js"
TRANSPORT = "components/sales/quote/transportKombinationen.js"
PREISZEILEN = "utils/preiszeilen.js"
VERKAUFSPREIS = "components/sales/quote/verkaufspreis.js"


# ---------------------------------------------------------------------------
# Die Fassungen vor Schritt C, zum Vergleich
# ---------------------------------------------------------------------------

def _alte_summe(item, quote_status=None):
    if item.get("approved") is False:
        return 0.0
    selected_qty = item.get("selected_quantity")
    variants = item.get("variants", [])
    if variants:
        if quote_status in ("approved", "ordered") and selected_qty:
            ziel = gewaehlte_zeile(item) or variants[0]
        else:
            ziel = basiszeile(variants) or variants[0]
        vk = float(ziel.get("selected_vk_per_1000") or 0)
        qty = float(ziel.get("quantity") or 0)
        return round(vk * qty / 1000, 2) if vk and qty else 0.0
    return calculate_item_total(item, quote_status)


def _alte_virtuelle(items):
    aus = []
    for i, item in enumerate(items or []):
        pos, name = _kopf(item, i)
        w = _zahl(item.get("weight_per_1000"))
        varianten = item.get("variants") or []
        if varianten:
            mengen = {}
            for v in varianten:
                qty = _zahl(v.get("quantity"))
                if qty > 0 and qty not in mengen:
                    vk = _zahl(v.get("selected_vk_per_1000"))
                    mengen[qty] = (_cent((qty / 1000) * w), _cent(qty * vk / 1000) if vk > 0 else 0)
            for qty, (gewicht, wert) in mengen.items():
                aus.append({"posIndex": i, "position": pos, "name": name,
                            "qtyLabel": menge_de(qty), "weight": gewicht, "value": wert})
            continue
        aus += virtuelle_positionen([item])
    return aus


# ---------------------------------------------------------------------------
# Bestandsdaten wie die alten Erzeuger (generateVariants vor 2026-11-27)
# ---------------------------------------------------------------------------

MATERIALIEN = [("ldpe", 50), ("hdpe", 30), ("pe", 12.5), ("ldpe", 40), ("pp", 20)]
MENGEN = [5000, 10000, 20000, 25000, 50000, "30000"]
VKS = [None, 0, 70.0, "90", 85.5, 120, 59.53]
STATUS = ["approved", "ordered", "draft", "sent", None]


def _altbestand(rnd):
    haupt, *alts = rnd.sample(MATERIALIEN, rnd.randint(1, 3))
    menge = rnd.choice(MENGEN[:5])
    staffeln = [menge] + [m for m in rnd.sample(MENGEN, rnd.randint(0, 3)) if m != menge]
    zeilen = []
    for mat, dicke in [haupt] + alts:
        for q in staffeln:
            zeilen.append({"material": mat, "material_thickness": dicke, "quantity": q,
                           "is_base": (mat, dicke) == haupt and q == menge,
                           "selected_vk_per_1000": rnd.choice(VKS),
                           "supplier_id": rnd.choice(["A", "B", None])})
    position = {"material": haupt[0], "material_thickness": haupt[1], "quantity": menge,
                "weight_per_1000": rnd.choice([0, 5.5, 12]),
                "material_alternatives": [{"material": m, "material_thickness": d} for m, d in alts],
                "staffed_prices": [{"quantity": q} for q in staffeln], "variants": zeilen}
    if rnd.random() < 0.5:
        position["selected_quantity"] = rnd.choice(staffeln + [99999])
        # Nach der Freigabe einer Alternative steht sie in den Hauptfeldern.
        if alts and rnd.random() < 0.5:
            position["material"], position["material_thickness"] = rnd.choice(alts)
    if rnd.random() < 0.05:
        position["approved"] = False
    return position


def test_summe_fuer_bestandsdaten_unveraendert():
    rnd = random.Random(2711)
    faelle = [(_altbestand(rnd), rnd.choice(STATUS)) for _ in range(3000)]
    abweichend = [(p, s) for p, s in faelle if calculate_item_total(p, s) != _alte_summe(p, s)]
    assert not abweichend, abweichend[:2]
    assert len({calculate_item_total(p, s) for p, s in faelle}) > 20   # die Stichprobe rechnet


def _alternative_freigegeben(position) -> bool:
    """Steht nach der Freigabe eine Material-Alternative in den Hauptfeldern?"""
    erste = position["variants"][0]
    return ((position["material"], position["material_thickness"])
            != (erste["material"], erste["material_thickness"]))


def test_virtuelle_positionen_fuer_bestandsdaten_unveraendert():
    """Gleich, solange die Hauptfelder das angebotene Hauptmaterial tragen
    (vor der Freigabe, oder freigegeben ohne Alternative)."""
    rnd = random.Random(1127)
    geprueft = 0
    for _ in range(1500):
        items = [_altbestand(rnd) for _ in range(rnd.randint(1, 3))]
        if any(_alternative_freigegeben(p) for p in items):
            continue
        geprueft += 1
        assert virtuelle_positionen(items) == _alte_virtuelle(items), items
    assert geprueft > 500


def test_virtuelle_positionen_nach_freigabe_einer_alternative():
    """Die eine gewollte Abweichung: ist eine Material-Alternative freigegeben
    (sie steht in den Hauptfeldern, `offered_spec` gibt es fuer Altbestand
    nicht), gilt je Menge die Zeile der Alternative - derselbe VK wie Summe
    und Rechnung. Vorher die erste Zeile der Menge, also das urspruengliche
    Hauptmaterial."""
    pos = {"material": "hdpe", "material_thickness": 30, "quantity": 10000, "weight_per_1000": 0,
           "selected_quantity": 10000,
           "material_alternatives": [{"material": "hdpe", "material_thickness": 30}],
           "variants": [{"material": "ldpe", "material_thickness": 50, "quantity": 10000,
                         "is_base": True, "selected_vk_per_1000": 100},
                        {"material": "hdpe", "material_thickness": 30, "quantity": 10000,
                         "selected_vk_per_1000": 80}]}
    assert [v["value"] for v in _alte_virtuelle([pos])] == [1000.0]
    assert [v["value"] for v in virtuelle_positionen([pos])] == [800.0]
    assert calculate_item_total(pos, "approved") == 800.0


# ---------------------------------------------------------------------------
# Neue Regeln
# ---------------------------------------------------------------------------

def _z(material, druck, menge, vk=None, **extra):
    return {"material": material, "material_thickness": 50, "print_sides": druck,
            "color_count": "2" if druck != "none" else None, "quantity": menge,
            "selected_vk_per_1000": vk, "key_version": 2, **extra}


def _kombi_position(**extra):
    """LDPE (Haupt) und HDPE x einseitig (Haupt) und unbedruckt x 10.000/20.000."""
    zeilen = []
    for mat, vk_mat in (("ldpe", 100), ("hdpe", 90)):
        for druck, abzug in (("one_sided", 0), ("none", 20)):
            for q, abzug_q in ((10000, 0), (20000, 10)):
                zeilen.append(_z(mat, druck, q, vk_mat - abzug - abzug_q,
                                 is_base=(mat, druck, q) == ("ldpe", "one_sided", 10000)))
    pos = {"material": "ldpe", "material_thickness": 50, "print_sides": "one_sided",
           "color_count": "2", "quantity": 10000, "weight_per_1000": 10,
           "material_alternatives": [{"material": "hdpe", "material_thickness": 50}],
           "print_alternatives": [{"print_sides": "none"}],
           "staffed_prices": [{"quantity": 10000}, {"quantity": 20000}], "variants": zeilen}
    pos.update(extra)
    return pos


def test_vor_der_freigabe_die_basis_unter_den_angebotenen():
    pos = _kombi_position()
    assert calculate_item_total(pos, "draft") == 1000.0
    # Basiszeile nicht angeboten: die Hauptauswahl mit der Basismenge gibt es
    # dann nicht mehr; die erste angebotene gilt (LDPE x einseitig x 20.000).
    pos["variants"][0]["is_offered"] = False
    assert calculate_item_total(pos, "draft") == 1800.0
    # ohne is_base: Hauptauswahl x Basismenge unter den angebotenen
    pos = _kombi_position()
    for v in pos["variants"]:
        v["is_base"] = False
    pos["variants"] = pos["variants"][4:] + pos["variants"][:4]       # HDPE vorn
    assert angebotsbasis(pos)["material"] == "ldpe"
    assert calculate_item_total(pos, "draft") == 1000.0


def test_nicht_angebotene_zaehlen_nie():
    pos = _kombi_position()
    for v in pos["variants"]:
        v["is_offered"] = False
    assert calculate_item_total(pos, "draft") == 0.0
    assert calculate_item_total({**pos, "selected_quantity": 10000}, "approved") == 0.0
    assert virtuelle_positionen([pos]) == []


def test_nach_der_freigabe_die_gewaehlte_zelle():
    # Freigabe von HDPE x unbedruckt x 20.000 (Hauptfelder ueberschrieben)
    pos = _kombi_position(material="hdpe", print_sides="none", color_count=None,
                          selected_quantity=20000)
    assert calculate_item_total(pos, "approved") == round(20000 * 60 / 1000, 2)


def test_transport_je_menge_die_hauptauswahl():
    pos = _kombi_position()
    pos["variants"] = list(reversed(pos["variants"]))               # Hauptauswahl hinten
    werte = [(v["qtyLabel"], v["value"]) for v in virtuelle_positionen([pos])]
    assert sorted(werte) == [("10.000", 1000.0), ("20.000", 1800.0)]


# ---------------------------------------------------------------------------
# Spiegel: dieselben Entscheidungen im Browser
# ---------------------------------------------------------------------------

def _zufall_neu(rnd):
    pos = _kombi_position()
    for v in pos["variants"]:
        if rnd.random() < 0.3:
            v["is_offered"] = False
        if rnd.random() < 0.2:
            v["selected_vk_per_1000"] = rnd.choice(VKS)
        if rnd.random() < 0.3:
            v["is_base"] = False
    rnd.shuffle(pos["variants"])
    if rnd.random() < 0.5:
        pos["selected_quantity"] = rnd.choice([10000, 20000, 30000])
        pos["material"] = rnd.choice(["ldpe", "hdpe"])
        pos["print_sides"] = rnd.choice(["one_sided", "none"])
    if rnd.random() < 0.3:
        pos["variants"].append({"material": "pet", "material_thickness": 12, "quantity": 10000,
                                "selected_vk_per_1000": 55})               # Altzeile, nicht zugeordnet
    return pos


def _faelle_neu(n=600, saat=31):
    rnd = random.Random(saat)
    alt = random.Random(saat + 1)
    return [_zufall_neu(rnd) for _ in range(n)] + [_altbestand(alt) for _ in range(n // 2)]


def test_summe_spiegel():
    faelle = [(p, s) for p in _faelle_neu() for s in ("draft", "approved")]
    js = js_aufrufen(SUMMEN, "calcItemTotalFromVariants", [[p, s] for p, s in faelle])
    py = [calculate_item_total(p, s) for p, s in faelle]
    assert [round(float(j), 2) for j in js] == py


def test_virtuelle_positionen_spiegel():
    rnd = random.Random(77)
    faelle = [[_zufall_neu(rnd) for _ in range(rnd.randint(1, 2))] for _ in range(300)]
    js = js_aufrufen(TRANSPORT, "virtuellePositionen", [[f] for f in faelle])
    assert js == [json.loads(json.dumps(virtuelle_positionen(f))) for f in faelle]


def _nr(liste, zeile):
    return next((i for i, v in enumerate(liste) if v is zeile), None)


def test_angebotsbasis_und_kombi_der_zeile_spiegel():
    faelle = _faelle_neu(400, 5)
    js_basis = js_aufrufen(PREISZEILEN, "angebotsbasis", [[p] for p in faelle])
    py_basis = [angebotsbasis(p) for p in faelle]
    assert js_basis == py_basis
    js_k = js_aufrufen(PREISZEILEN, "kombiDerZeile",
                       [[v, kombinationen(p)] for p in faelle for v in p["variants"]])
    assert js_k == [kombi_der_zeile(v, kombinationen(p)) for p in faelle for v in p["variants"]]


VK_FAELLE = [
    # nur eine nicht angebotene Zeile traegt einen VK: ohne VK
    ({"quantity": 10000, "price_per_1000": 0, "variants": [
        {"quantity": 10000, "is_base": True, "selected_vk_per_1000": None},
        {"quantity": 20000, "selected_vk_per_1000": 90, "is_offered": False}]}, True),
    ({"quantity": 10000, "price_per_1000": 0, "variants": [
        {"quantity": 10000, "is_base": True, "selected_vk_per_1000": None},
        {"quantity": 20000, "selected_vk_per_1000": 90}]}, False),
    # die Basiszeile ist nicht angeboten: ihr VK zaehlt nicht
    ({"quantity": 10000, "price_per_1000": 0, "variants": [
        {"quantity": 10000, "is_base": True, "selected_vk_per_1000": 80, "is_offered": False},
        {"quantity": 20000, "selected_vk_per_1000": None}]}, True),
]


@pytest.mark.parametrize("position,erwartet", VK_FAELLE)
def test_ohne_verkaufspreis_nur_angebotene(position, erwartet):
    assert ohne_verkaufspreis(position) is erwartet


def test_ohne_verkaufspreis_spiegel():
    faelle = [p for p, _ in VK_FAELLE] + _faelle_neu(200, 9)
    js = js_aufrufen(VERKAUFSPREIS, "ohneVerkaufspreis", [[p] for p in faelle])
    assert js == [ohne_verkaufspreis(p) for p in faelle]


# ---------------------------------------------------------------------------
# build_quote_item: Basiszeile unter den angebotenen, Zeile ohne Menge
# ---------------------------------------------------------------------------

class _OhneDb:
    """Lieferanten ohne Stammzeiten - build_quote_item liest nur das."""
    class suppliers:  # noqa: N801
        @staticmethod
        async def find_one(*_a, **_k):
            return None


def _bauen(src):
    from routes.sales import build_quote_item
    return asyncio.run(build_quote_item(_OhneDb(), src))


def test_build_quote_item_basis_unter_den_angebotenen():
    pos = _kombi_position(quantity=0, article_id="a1", article_name="Beutel")
    for v in pos["variants"]:
        v.update(supplier_id=None, purchase_price_per_1000=40, delivery_time_min=3, delivery_time_max=4)
    pos["variants"][0].update(is_offered=False, purchase_price_per_1000=11, delivery_time_min=1)
    pos["variants"][1].update(purchase_price_per_1000=22, delivery_time_min=2)
    item = _bauen(pos)
    # Basis (LDPE x einseitig x 10.000) nicht angeboten -> erste angebotene
    assert item["quantity"] == 20000
    assert item["purchase_price_per_1000"] == 22 and item["delivery_time_min"] == 2
    assert item["price_per_1000"] == 90.0
    assert len(item["variants"]) == 8 and item["variants"][0]["is_offered"] is False


def test_build_quote_item_zeile_ohne_menge():
    zeilen = [{"material": "ldpe", "material_thickness": 50, "print_sides": None, "color_count": None,
               "quantity": None, "key_version": 2, "is_base": True, "selected_vk_per_1000": 77,
               "purchase_price_per_1000": 44, "supplier_name": "X", "delivery_time_min": 5,
               "delivery_time_max": 6},
              {"material": "hdpe", "material_thickness": 30, "quantity": None, "key_version": 2,
               "selected_vk_per_1000": 70}]
    item = _bauen({"article_id": "a1", "article_name": "B", "material": "ldpe",
                   "material_thickness": 50, "quantity": 0,
                   "material_alternatives": [{"material": "hdpe", "material_thickness": 30}],
                   "variants": zeilen})
    assert item["quantity"] == 0
    assert item["price_per_1000"] == 77.0 and item["purchase_price_per_1000"] == 44
    assert item["delivery_time_min"] == 5 and item["delivery_time_max"] == 6
    assert item["total_price"] == 0
