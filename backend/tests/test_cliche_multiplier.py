"""
Unit-Tests für den Klischee-Faktor je Farbanzahl.

Klischees (Druckplatten) fallen je Farbe an: der am Beleg erfasste
`cliche_costs` ist der Grundbetrag je Platte, multipliziert wird mit dem Faktor
der Farbanzahl-Option aus Einstellungen → Produkt.

Reine Unit-Tests gegen `utils/pricing.py` – kein Server nötig.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils.pricing import (  # noqa: E402
    calculate_item_cliche,
    calculate_item_total,
    recalculate_totals,
    resolve_cliche_multiplier,
    sum_cliche,
)

MULT = {"1": 1, "4": 4, "6": 6}


def _item(**over):
    item = {"price_per_1000": 200.0, "quantity": 5000}  # Warenwert 1000,00
    item.update(over)
    return item


# ---------------------------------------------------------------------------
# Faktor auflösen
# ---------------------------------------------------------------------------

def test_multiplier_resolves_known_value():
    assert resolve_cliche_multiplier("4", MULT) == 4
    assert resolve_cliche_multiplier("6", MULT) == 6


def test_multiplier_accepts_non_string_color_count():
    """color_count kommt je nach Beleg mal als int, mal als str."""
    assert resolve_cliche_multiplier(4, MULT) == 4


def test_multiplier_defaults_to_one():
    assert resolve_cliche_multiplier("unbekannt", MULT) == 1   # keine Option
    assert resolve_cliche_multiplier(None, MULT) == 1          # kein Wert
    assert resolve_cliche_multiplier("", MULT) == 1
    assert resolve_cliche_multiplier("4", None) == 1           # nichts gepflegt
    assert resolve_cliche_multiplier("4", {}) == 1


def test_multiplier_ignores_invalid_values():
    """0, negativ oder Text dürfen die Kosten nicht verschwinden lassen."""
    for bad in (0, -3, "abc", None, ""):
        assert resolve_cliche_multiplier("x", {"x": bad}) == 1


# ---------------------------------------------------------------------------
# Positionsbetrag
# ---------------------------------------------------------------------------

def test_cliche_is_multiplied():
    item = _item(cliche_costs=150.0, color_count="4")
    assert calculate_item_cliche(item, MULT) == 600.0


def test_cliche_without_costs_is_zero():
    assert calculate_item_cliche(_item(color_count="4"), MULT) == 0.0
    assert calculate_item_cliche(_item(cliche_costs=0, color_count="4"), MULT) == 0.0


def test_cliche_unchanged_without_multiplier():
    item = _item(cliche_costs=150.0, color_count="4")
    assert calculate_item_cliche(item, None) == 150.0


def test_unapproved_position_contributes_nothing():
    """Abgelehnte Positionen zählen auch beim Klischee nicht mit."""
    item = _item(cliche_costs=150.0, color_count="4", approved=False)
    assert calculate_item_cliche(item, MULT) == 0.0


def test_sum_cliche_over_positions():
    items = [
        _item(cliche_costs=150.0, color_count="4"),   # 600
        _item(cliche_costs=100.0, color_count="1"),   # 100
        _item(),                                      # 0
    ]
    assert sum_cliche(items, MULT) == 700.0


# ---------------------------------------------------------------------------
# Belegsummen
# ---------------------------------------------------------------------------

def test_totals_include_multiplied_cliche():
    items = [_item(cliche_costs=150.0, color_count="4")]
    subtotal, tax, total = recalculate_totals(items, cliche_multipliers=MULT)
    assert subtotal == 1600.0          # 1000 Ware + 600 Klischee
    assert tax == 304.0
    assert total == 1904.0


def test_totals_without_multiplier_use_plain_cliche():
    items = [_item(cliche_costs=150.0, color_count="4")]
    subtotal, _, _ = recalculate_totals(items)
    assert subtotal == 1150.0


def test_totals_without_cliche_are_unchanged():
    """Schutz für Belege ohne Klischeekosten – reine Warensumme."""
    items = [_item()]
    assert recalculate_totals(items, cliche_multipliers=MULT) == (1000.0, 190.0, 1190.0)


def test_item_total_stays_free_of_cliche():
    """Wichtig gegen Doppelzählung: das PDF rendert das Klischee als eigene
    Positionszeile und addiert es separat auf den Nettobetrag."""
    item = _item(cliche_costs=150.0, color_count="4")
    assert calculate_item_total(item) == 1000.0


def test_tax_is_calculated_on_the_new_base():
    items = [_item(cliche_costs=100.0, color_count="6")]  # 600 Klischee
    subtotal, tax, total = recalculate_totals(items, cliche_multipliers=MULT)
    assert subtotal == 1600.0
    assert round(tax, 2) == 304.0
    assert round(total, 2) == 1904.0


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
