"""
Audit log helper for document item changes.
"""
from datetime import datetime, timezone


# Fields that are tracked on core items (beyond template_values)
AUDIT_CORE_FIELDS = [
    ("quantity", "Menge"),
    ("price_per_1000", "VK / 1000"),
    ("purchase_price_per_1000", "EK / 1000"),
    ("material", "Material"),
    ("material_thickness", "Material-Stärke"),
    ("width", "Breite"),
    ("length", "Länge"),
    ("weight_per_1000", "Gewicht / 1000"),
    ("print_sides", "Druckseiten"),
    ("color_count", "Farben"),
]


def _normalize_audit_value(val):
    """Normalise a value for stable equality (e.g. int vs float, None vs '')."""
    if val is None or val == "":
        return None
    # Numbers: stringify to unify 5 / 5.0
    if isinstance(val, (int, float)):
        try:
            f = float(val)
            return int(f) if f.is_integer() else f
        except (TypeError, ValueError):
            return val
    return val


def _build_entry(*, timestamp, user_id, position_number, article_name,
                 field, label, old_value, new_value, context) -> dict:
    return {
        "timestamp": timestamp,
        # Die **ID**, nicht die E-Mail-Adresse (AUDIT.md #35). Den Namen loest
        # `helpers/nutzer.mit_namen` beim Lesen auf und legt ihn als
        # `user_name` daneben; alte Eintraege tragen weiter `user_email` und
        # bleiben damit lesbar.
        "user_id": user_id,
        "position_number": position_number,
        "article_name": article_name,
        "field": field,
        "label": label,
        "old_value": old_value,
        "new_value": new_value,
        "context": context,
    }


def _diff_core_fields(old_it: dict, new_it: dict, *, common: dict) -> list:
    entries = []
    for key, label in AUDIT_CORE_FIELDS:
        old_v = _normalize_audit_value(old_it.get(key))
        new_v = _normalize_audit_value(new_it.get(key))
        if old_v == new_v:
            continue
        entries.append(_build_entry(field=key, label=label, old_value=old_v, new_value=new_v, **common))
    return entries


def _diff_template_values(old_it: dict, new_it: dict, *, common: dict) -> list:
    entries = []
    old_tv = old_it.get("template_values") or {}
    new_tv = new_it.get("template_values") or {}
    for k in set(old_tv.keys()) | set(new_tv.keys()):
        ov = _normalize_audit_value(old_tv.get(k))
        nv = _normalize_audit_value(new_tv.get(k))
        if ov == nv:
            continue
        entries.append(_build_entry(field=f"template_values.{k}", label=k, old_value=ov, new_value=nv, **common))
    return entries


def build_item_audit_entries(
    old_items: list,
    new_items: list,
    user_id: str,
    *,
    context: str = "update",
) -> list:
    """Compare old vs. new items list and return a list of audit-log entries.

    Each entry is a dict with: ``timestamp``, ``user_id``, ``position_number``,
    ``article_name``, ``field``, ``label``, ``old_value``, ``new_value``,
    ``context``.

    ``user_id`` war frueher ``user_email`` (AUDIT.md #35): fuer den Zweck
    „wer hat das geaendert" genuegt die ID, und die Adresse lag damit
    verstreut in jedem Beleg.
    """
    now_iso = datetime.now(timezone.utc).isoformat()

    # Index old items by position_number (with a fallback to list index)
    old_by_pos = {}
    for i, it in enumerate(old_items or []):
        pos = it.get("position_number") or (i + 1)
        old_by_pos[pos] = it

    entries = []
    for i, new_it in enumerate(new_items or []):
        pos = new_it.get("position_number") or (i + 1)
        old_it = old_by_pos.get(pos) or {}
        common = {
            "timestamp": now_iso,
            "user_id": user_id,
            "position_number": pos,
            "article_name": new_it.get("article_name") or old_it.get("article_name") or "",
            "context": context,
        }
        entries.extend(_diff_core_fields(old_it, new_it, common=common))
        entries.extend(_diff_template_values(old_it, new_it, common=common))

    return entries
