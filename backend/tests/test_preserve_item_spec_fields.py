"""Unit tests für `preserve_omitted_item_fields`.

Hintergrund: `PUT /purchase-inquiries/{id}` ersetzt `items` als Ganzes. Die
Bearbeiten-Maske schickt eine explizite Feldliste; fehlte dort ein Feld, wurde
es still aus der Einkaufsanfrage gelöscht. So gingen `print_motif` und
`material_look` verloren — sichtbar wurde es erst bei der Konvertierung
Einkaufsanfrage → Angebot, weil die Werte dort ins Leere liefen.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from routes.purchase import preserve_omitted_item_fields  # noqa: E402


def test_omitted_field_is_restored_from_existing_item():
    existing = [{"id": "i1", "position_number": 1, "print_motif": "dm2", "material_look": "mo1"}]
    incoming = [{"id": "i1", "position_number": 1, "material": "PE"}]

    preserve_omitted_item_fields(incoming, existing)

    assert incoming[0]["print_motif"] == "dm2"
    assert incoming[0]["material_look"] == "mo1"
    assert incoming[0]["material"] == "PE"


def test_explicit_none_still_clears_the_field():
    """Leeren muss weiterhin möglich sein — nur Weglassen ist geschützt."""
    existing = [{"id": "i1", "position_number": 1, "print_motif": "dm2"}]
    incoming = [{"id": "i1", "position_number": 1, "print_motif": None}]

    preserve_omitted_item_fields(incoming, existing)

    assert incoming[0]["print_motif"] is None


def test_explicit_value_wins_over_existing():
    existing = [{"id": "i1", "position_number": 1, "color_count": "fz"}]
    incoming = [{"id": "i1", "position_number": 1, "color_count": "fz2"}]

    preserve_omitted_item_fields(incoming, existing)

    assert incoming[0]["color_count"] == "fz2"


def test_matches_by_position_number_when_id_differs():
    """Die Detailseite vergibt neue Item-IDs, wenn sie keine findet."""
    existing = [{"id": "alt", "position_number": 2, "print_motif": "dm"}]
    incoming = [{"id": "item_123_0", "position_number": 2}]

    preserve_omitted_item_fields(incoming, existing)

    assert incoming[0]["print_motif"] == "dm"


def test_new_position_without_counterpart_is_untouched():
    existing = [{"id": "i1", "position_number": 1, "print_motif": "dm"}]
    incoming = [{"id": "i1", "position_number": 1}, {"id": "neu", "position_number": 2}]

    preserve_omitted_item_fields(incoming, existing)

    assert incoming[0]["print_motif"] == "dm"
    assert "print_motif" not in incoming[1]


def test_all_core_spec_fields_are_covered():
    """Schutz gegen eine unvollständige Feldliste."""
    spec = {
        "material": "PE", "material_thickness": 50, "material_look": "mo1",
        "print_sides": "ds1", "color_count": "fz", "print_motif": "dm2",
        "width": 100, "length": 200, "weight_per_1000": 12.5,
        "bottom_width": 30, "bottom_fold": 10, "header_size": 20,
        "side_pocket": 5, "folds": 2, "flap": 15,
        "compound_materials": [{"material": "PET", "thickness": 12}],
        "staffed_prices": [{"quantity": 1000}],
        "template_id": "t1", "template_version": 3, "template_values": {"a": 1},
    }
    existing = [{"id": "i1", "position_number": 1, **spec}]
    incoming = [{"id": "i1", "position_number": 1}]

    preserve_omitted_item_fields(incoming, existing)

    for key, value in spec.items():
        assert incoming[0][key] == value, f"{key} wurde nicht erhalten"


def test_handles_empty_and_missing_input():
    preserve_omitted_item_fields(None, [{"id": "i1"}])
    preserve_omitted_item_fields([], [{"id": "i1"}])
    incoming = [{"id": "i1"}]
    preserve_omitted_item_fields(incoming, None)
    preserve_omitted_item_fields(incoming, [])
    assert incoming == [{"id": "i1"}]


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-v"]))
