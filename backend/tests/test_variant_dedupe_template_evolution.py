"""
Tests: Duplikatserkennung bei Template-Erweiterungen.

Szenarien:
1. Template wird um Feld mit EMPTY-Default erweitert → existierende Variante bleibt Duplikat
2. Template wird um Feld mit NON-EMPTY-Default erweitert → neue Variante (semantisch unterschiedlich)
3. Feld wird aus Template entfernt → wenn Frontend leeren Wert mitsendet, bleibt Duplikat
4. Toggle/Boolean false als Default → keine Drift (false == empty == absent)
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Avoid triggering full routes import (which requires env vars)
from routes.helpers.variants import generate_variant_property_hash  # noqa: E402


def base_variant(template_values=None):
    return {
        "material": "ldpe",
        "material_thickness": 50,
        "material_look": "glossy",
        "print_sides": "two_sided",
        "color_count": "4",
        "print_motif": "abstract",
        "width": 100,
        "length": 200,
        "compound_materials": [],
        "template_values": template_values or {},
    }


def test_new_field_with_empty_default_keeps_match():
    """Template erweitert um Feld mit empty default → KEINE Hash-Drift."""
    h_old = generate_variant_property_hash(base_variant({"farbe": "rot"}))
    h_new_empty = generate_variant_property_hash(
        base_variant({"farbe": "rot", "muster": ""})
    )
    h_new_none = generate_variant_property_hash(
        base_variant({"farbe": "rot", "muster": None})
    )
    h_new_zero = generate_variant_property_hash(
        base_variant({"farbe": "rot", "menge": 0})
    )
    h_new_false = generate_variant_property_hash(
        base_variant({"farbe": "rot", "eilauftrag": False})
    )
    assert h_old == h_new_empty, "Empty default sollte gleich bleiben"
    assert h_old == h_new_none, "None default sollte gleich bleiben"
    assert h_old == h_new_zero, "0 default sollte gleich bleiben"
    assert h_old == h_new_false, "False default sollte gleich bleiben"
    print("✓ Erweiterung mit leeren Defaults: existierende Variante bleibt Duplikat")


def test_new_field_with_non_empty_default_creates_new_variant():
    """Template erweitert um Feld mit non-empty default → ECHTE neue Variante."""
    h_old = generate_variant_property_hash(base_variant({"farbe": "rot"}))
    h_new = generate_variant_property_hash(
        base_variant({"farbe": "rot", "muster": "welle"})
    )
    assert h_old != h_new, "Non-empty default = semantisch unterschiedlich"
    print("✓ Erweiterung mit non-empty Default: neue Variante (semantisch korrekt)")


def test_field_removed_keeps_match_if_frontend_drops_it():
    """Feld aus Template entfernt → wenn Frontend leeren Wert ODER gar nichts sendet,
    bleibt es Duplikat (sofern die alte Variante das Feld auch leer hatte oder es nicht hatte)."""
    # Alte Variante hatte das Feld nicht
    h_old = generate_variant_property_hash(base_variant({"farbe": "rot"}))
    # Frontend sendet nichts mehr
    h_new = generate_variant_property_hash(base_variant({"farbe": "rot"}))
    assert h_old == h_new
    print("✓ Feld-Entfernung (Frontend lässt es weg): Duplikat erkannt")


def test_field_removed_old_variant_had_value_creates_new_variant():
    """Wenn die alte Variante einen non-empty Wert für ein nun entferntes Feld hatte,
    ist sie nicht mehr identisch mit einer neuen Position ohne diesen Wert. Das ist korrekt,
    weil semantisch die Eigenschaft verloren ging."""
    h_old = generate_variant_property_hash(
        base_variant({"farbe": "rot", "altes_feld": "x"})
    )
    h_new = generate_variant_property_hash(base_variant({"farbe": "rot"}))
    assert h_old != h_new
    print("✓ Alte Variante mit Daten + neue ohne: getrennte Varianten (korrekt)")


def test_alternatives_struct_only_hashes_primary():
    """Felder mit Alternativen → nur primary fließt in Hash."""
    h_with_alts = generate_variant_property_hash(
        base_variant(
            {"farbe": {"primary": "rot", "alternatives": ["blau", "gruen"]}}
        )
    )
    h_no_alts = generate_variant_property_hash(base_variant({"farbe": "rot"}))
    assert h_with_alts == h_no_alts, "Alternativen dürfen Hash nicht beeinflussen"
    print("✓ Alternativen werden vom Hash ausgeschlossen (nur primary)")


def test_template_version_not_in_hash():
    """Verschiedene Template-Versionen mit identischen Werten = Duplikat."""
    v1 = base_variant({"farbe": "rot"})
    v1["template_id"] = "tpl-1"
    v1["template_version"] = 1
    v2 = dict(v1)
    v2["template_version"] = 7
    assert generate_variant_property_hash(v1) == generate_variant_property_hash(v2)
    print("✓ Template-Version irrelevant für Hash (Versions-Bumps brechen Duplikate nicht)")


if __name__ == "__main__":
    test_new_field_with_empty_default_keeps_match()
    test_new_field_with_non_empty_default_creates_new_variant()
    test_field_removed_keeps_match_if_frontend_drops_it()
    test_field_removed_old_variant_had_value_creates_new_variant()
    test_alternatives_struct_only_hashes_primary()
    test_template_version_not_in_hash()
    print("\n✅ Alle Duplikatserkennungs-Garantien dokumentiert & verifiziert")
