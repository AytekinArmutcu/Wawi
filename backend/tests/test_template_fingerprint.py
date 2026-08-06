"""Tests für Fingerprint-Erweiterung um template_values (Form Builder)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from routes.helpers import (  # noqa: E402
    generate_variant_property_hash,
    normalize_template_value,
    normalize_template_values,
)


def _base():
    return {
        "material": "pe",
        "material_thickness": 0.05,
        "width": 300,
        "length": 400,
    }


# ---------------------------------------------------------------------------
# normalize_template_value / normalize_template_values
# ---------------------------------------------------------------------------

def test_normalize_value_types():
    assert normalize_template_value(None) == ""
    assert normalize_template_value("") == ""
    assert normalize_template_value("null") == ""
    assert normalize_template_value(True) == "1"
    assert normalize_template_value(False) == "0"
    assert normalize_template_value(42) == "42"
    assert normalize_template_value(42.0) == "42"
    assert normalize_template_value(42.5) == "42.5"
    assert normalize_template_value("  Eilauftrag  ") == "eilauftrag"


def test_normalize_list_is_order_stable():
    assert normalize_template_value(["b", "a", "c"]) == normalize_template_value(["c", "b", "a"])


def test_normalize_values_dict_sorted():
    vals = {"b": "x", "a": 1, "c": True}
    out = normalize_template_values(vals)
    # keys sorted alphabetically, key=value joined by pipe
    assert out == "a=1|b=x|c=1"


def test_normalize_values_ignores_falsy_defaults():
    # Empty value, False and 0 should be treated as absent (semantic dedupe).
    assert normalize_template_values({"a": None, "b": "", "c": False, "d": 0}) == ""
    # Mixed: only truthy ones kept
    assert normalize_template_values({"a": None, "b": "x", "c": False}) == "b=x"


# ---------------------------------------------------------------------------
# generate_variant_property_hash incorporates template_values
# ---------------------------------------------------------------------------

def test_hash_identical_without_template_fields():
    a = _base()
    b = _base()
    assert generate_variant_property_hash(a) == generate_variant_property_hash(b)


def test_hash_differs_when_template_values_differ():
    a = _base()
    b = _base()
    a["template_values"] = {"eilauftrag": True, "gewicht_kg": 25.5}
    b["template_values"] = {"eilauftrag": False, "gewicht_kg": 25.5}
    # a has truthy eilauftrag → included; b has False → excluded. Different hashes.
    assert generate_variant_property_hash(a) != generate_variant_property_hash(b)


def test_hash_matches_across_template_versions_with_same_values():
    """Same semantic values across different template versions → same hash."""
    a = {**_base(), "template_id": "tpl-1", "template_version": 1,
         "template_values": {"gewicht_kg": 25.5}}
    b = {**_base(), "template_id": "tpl-1", "template_version": 5,
         "template_values": {"gewicht_kg": 25.5}}
    assert generate_variant_property_hash(a) == generate_variant_property_hash(b)


def test_hash_ignores_template_id_and_version():
    """Two items with different template_id but identical values still match."""
    a = {**_base(), "template_id": "tpl-A", "template_version": 1,
         "template_values": {"gewicht_kg": 10}}
    b = {**_base(), "template_id": "tpl-B", "template_version": 1,
         "template_values": {"gewicht_kg": 10}}
    assert generate_variant_property_hash(a) == generate_variant_property_hash(b)


def test_hash_stable_for_falsy_default_vs_absent():
    """Item with {"eilauftrag": False} = item with no template fields at all."""
    a = _base()  # no template_values
    b = {**_base(), "template_values": {"eilauftrag": False}}
    assert generate_variant_property_hash(a) == generate_variant_property_hash(b)


def test_hash_key_order_independent():
    a = {**_base(), "template_values": {"a": "x", "b": "y"}}
    b = {**_base(), "template_values": {"b": "y", "a": "x"}}
    assert generate_variant_property_hash(a) == generate_variant_property_hash(b)
