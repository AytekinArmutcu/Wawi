"""
Variant fingerprinting & duplicate detection.

The hash produced here MUST stay in sync with the frontend implementation in
``frontend/src/utils/itemFingerprint.js`` so that duplicate detection produces
the same result on both sides. Since AUDIT.md #123 the frontend builds the
**identical** property string (`variant_property_string`); the backend is the
reference because its hash is stored.
"""
import hashlib
import re
from typing import Optional


#: Eine Zahl mit deutschem Dezimalkomma, wahlweise mit Tausenderpunkten:
#: "400,5", "1.234,5". Gespiegelt in `itemFingerprint.js` (DEUTSCHE_ZAHL).
_DEUTSCHE_ZAHL = re.compile(r"[+-]?(?:[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]+),[0-9]+")


def _als_zahl(value) -> float:
    """`float()`, das auch das deutsche Dezimalkomma liest (seit 2026-09-25).

    Vorher scheiterte `float("400,5")`, und die Breite zaehlte als 0 - also wie
    **keine** Angabe. „1.234" ohne Komma bleibt, was Python daraus macht (1,234):
    ohne Komma ist der Punkt nicht als Tausendertrenner zu erkennen.
    """
    if isinstance(value, str):
        text = value.strip()
        if _DEUTSCHE_ZAHL.fullmatch(text):
            return float(text.replace(".", "").replace(",", "."))
    return float(value)


def normalize_numeric(value) -> float:
    """Normalize numeric values for consistent hashing - None, null, empty string all become 0.0"""
    if value is None or value == '' or value == 'null':
        return 0.0
    try:
        return round(_als_zahl(value), 2)
    except (ValueError, TypeError):
        return 0.0


def normalize_string(value) -> str:
    """Normalize string values for consistent hashing - None, null, none become empty string"""
    if value is None or value == 'null' or value == 'none':
        return ''
    return str(value).lower().strip()


def normalize_numeric_as_str(value) -> str:
    """Return numeric value as normalized string: no trailing zeros, 4 decimal precision."""
    try:
        num = float(value)
        if num == int(num):
            return str(int(num))
        return f"{num:.4f}".rstrip('0').rstrip('.')
    except (ValueError, TypeError):
        return ''


def normalize_template_value(value) -> str:
    """Normalize a single dynamic-template field value for hashing.

    Stable representation across string/number/bool/list/date inputs.
    Supports the structured alternatives format::

        { "primary": X, "alternatives": [...] }

    → only ``primary`` is hashed (alternatives are variants, not identity).
    Must match the frontend itemFingerprint.js implementation.
    """
    if value is None or value == '' or value == 'null':
        return ''
    if isinstance(value, bool):
        return '1' if value else '0'
    if isinstance(value, (int, float)):
        return normalize_numeric_as_str(value)
    if isinstance(value, list):
        parts = sorted(normalize_template_value(v) for v in value)
        return '[' + ','.join(parts) + ']'
    if isinstance(value, dict):
        # Alternatives-Struktur: nur primary hashen
        if 'primary' in value and 'alternatives' in value:
            return normalize_template_value(value.get('primary'))
        parts = sorted(f"{k}={normalize_template_value(v)}" for k, v in value.items())
        return '{' + ','.join(parts) + '}'
    # string / date fallback
    return str(value).lower().strip()


def normalize_template_values(values) -> str:
    """Normalize a template_values dict to a deterministic string for hashing.

    Only field_keys that have a non-empty normalized value are included, so
    that an item with e.g. ``{"eilauftrag": false}`` and one with ``{}`` are
    treated as semantically identical (both "no rush"). This keeps the
    fingerprint stable across UI default handling.
    """
    if not values or not isinstance(values, dict):
        return ''
    parts = []
    for key in sorted(values.keys()):
        norm_val = normalize_template_value(values[key])
        if norm_val == '' or norm_val == '0':
            # Treat empty / falsy defaults as absent – avoids fingerprint
            # drift when a field is later removed from a template.
            continue
        parts.append(f"{normalize_string(key)}={norm_val}")
    return '|'.join(parts)


# Fixed core fields that always feed into the variant fingerprint.
_HASH_NUMERIC_FIELDS = (
    'material_thickness', 'width', 'length', 'bottom_width', 'bottom_fold',
    'header_size', 'side_pocket', 'folds', 'flap',
)
_HASH_STRING_FIELDS = ('material', 'material_look', 'print_sides', 'color_count', 'print_motif')


def variant_property_string(variant: dict) -> str:
    """Die normalisierte Spezifikation als Text - die Grundlage des Hashes.

    **Genau diesen Text** erzeugt `generateItemFingerprint` in
    `frontend/src/utils/itemFingerprint.js` (AUDIT.md #123);
    `tests/test_fingerprint_gespiegelt.py` vergleicht beide Seiten Zeichen fuer
    Zeichen. Hier ist die Vorlage: der Hash daraus steht dauerhaft in der
    Datenbank (`articles.variants[].property_hash`, `sample_articles` mit
    Unique-Index). Wer hier etwas aendert, aendert jeden gespeicherten Hash -
    das Frontend folgt dem Backend, nie umgekehrt.
    """
    properties = {f: normalize_string(variant.get(f)) for f in _HASH_STRING_FIELDS}
    properties.update({f: normalize_numeric(variant.get(f)) for f in _HASH_NUMERIC_FIELDS})

    # Verbundsmaterialien (compound_materials) in den Hash einbeziehen
    compound_materials = variant.get('compound_materials', [])
    if compound_materials:
        cm_parts = [
            f"{normalize_string(cm.get('material'))}:{normalize_numeric(cm.get('thickness'))}"
            for cm in sorted(
                compound_materials,
                key=lambda c: (normalize_string(c.get('material', '')), normalize_numeric(c.get('thickness'))),
            )
        ]
        properties['compound_materials'] = '|'.join(cm_parts)
    else:
        properties['compound_materials'] = ''

    # Dynamische Template-Werte (Form Builder) in den Hash einbeziehen
    # Achtung: NICHT template_id/template_version hashen – zwei Positionen
    # mit semantisch gleichen Werten aus unterschiedlichen Template-Versionen
    # sollen als Duplikat erkannt werden.
    properties['template_values'] = normalize_template_values(variant.get('template_values'))

    return '|'.join(f"{k}:{v}" for k, v in sorted(properties.items()))


def generate_variant_property_hash(variant: dict) -> str:
    """Generate a unique hash from variant properties for duplicate detection.
    All values are normalized to ensure consistent comparison regardless of data source."""
    return hashlib.sha256(variant_property_string(variant).encode()).hexdigest()[:16]


def find_duplicate_variant(variants: list, new_variant: dict) -> Optional[dict]:
    """Find an existing variant with the same properties.
    Always recalculates hash for comparison to ensure consistency."""
    new_hash = generate_variant_property_hash(new_variant)
    for existing_variant in variants:
        existing_dict = existing_variant if isinstance(existing_variant, dict) else existing_variant.dict()
        if generate_variant_property_hash(existing_dict) == new_hash:
            return existing_dict
    return None
