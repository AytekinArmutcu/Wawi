"""
Inquiry-specific helpers: deduplication & MongoDB shaping.
"""
from datetime import datetime
import uuid

from .variants import generate_variant_property_hash, normalize_string


def _merge_rpt_infos(target_item: dict, source_item: dict):
    """Merge rpt_infos from source into target, avoiding duplicates by order_number+date."""
    if not target_item.get('rpt_infos'):
        target_item['rpt_infos'] = []
    existing_keys = {
        f"{rpt.get('order_number')}|{rpt.get('date')}" for rpt in target_item['rpt_infos']
    }
    for rpt in source_item.get('rpt_infos', []):
        key = f"{rpt.get('order_number')}|{rpt.get('date')}"
        if key not in existing_keys:
            target_item['rpt_infos'].append(rpt)
            existing_keys.add(key)


def _is_same_item(item: dict, item_hash: str, existing: dict) -> bool:
    """Two items are considered the same when they share an article and either
    a variant id, a variant number, or a property fingerprint."""
    if existing.get('group_id'):
        return False
    if item.get('article_id') != existing.get('article_id'):
        return False
    item_variant_id = item.get('variant_id')
    if item_variant_id and item_variant_id == existing.get('variant_id'):
        return True
    item_variant_number = normalize_string(item.get('variant_number'))
    if item_variant_number and item_variant_number == normalize_string(existing.get('variant_number')):
        return True
    return item_hash == generate_variant_property_hash(existing)


def deduplicate_inquiry_items(items: list) -> list:
    """Remove duplicate items from an inquiry's item list.
    Duplicates are defined as items with the same article_id AND matching properties.
    When duplicates are found, the later item's rpt_infos are merged into the earlier one.
    Items with different article_ids are NEVER considered duplicates.

    NOTE: quantity is **NOT** summed when items merge – we only concatenate
    ``rpt_infos`` (deduplicated by ``order_number+date``). The first occurrence's
    quantity wins. This is intentional: each inquiry position represents an
    independent customer demand snapshot, and summing would double-count when the
    same RPT info is referenced from two source orders.
    """
    if not items:
        return items

    unique_items = []
    for item in items:
        # Items with a group_id are intentionally separate (Weitere Maße)
        # and must NEVER be deduplicated
        if item.get('group_id'):
            unique_items.append(item)
            continue

        item_hash = generate_variant_property_hash(item)
        merged = False
        for existing in unique_items:
            if _is_same_item(item, item_hash, existing):
                _merge_rpt_infos(existing, item)
                merged = True
                break
        if not merged:
            unique_items.append(item)

    # Re-number positions
    for idx, item in enumerate(unique_items):
        item['position_number'] = idx + 1
    return unique_items


def _ensure_id(record: dict) -> None:
    if not record.get('id'):
        record['id'] = str(uuid.uuid4())


def ensure_item_ids(item: dict) -> dict:
    """IDs für eine Beleg-Position, ihre Alternativen und Anhänge vergeben.

    Ohne Deduplizierung – deshalb auch für Angebote nutzbar, wo zwei Positionen
    mit gleicher Spezifikation (andere Menge, anderer Lieferant) ein legitimer
    Fall sind. ``prepare_inquiry_for_mongo`` ruft dieselbe Funktion.
    """
    _ensure_id(item)

    for alt_type in ('material_alternatives', 'processing_alternatives',
                     'print_alternatives', 'packaging_alternatives'):
        for alt in item.get(alt_type, []):
            _ensure_id(alt)

    for attachment in item.get('attachments', []):
        _ensure_id(attachment)

    return item


def prepare_inquiry_for_mongo(inquiry_data: dict) -> dict:
    """Prepare inquiry data for MongoDB storage"""
    # Deduplicate items before saving
    inquiry_data['items'] = deduplicate_inquiry_items(inquiry_data.get('items', []))

    for item in inquiry_data.get('items', []):
        ensure_item_ids(item)

        for rpt in item.get('rpt_infos', []):
            if rpt.get('date') and isinstance(rpt['date'], str):
                try:
                    rpt['date'] = datetime.fromisoformat(rpt['date'].replace('Z', '+00:00'))
                except (ValueError, AttributeError):
                    pass

    return inquiry_data
