"""
Number sequence configuration & generators (invoice, quote, order, ...).

All generator functions resolve the prefix / digits / year-flag from
``business_rules.number_sequences`` (with sensible defaults) so that admins
can change numbering schemes via the UI without redeploying.
"""
from datetime import datetime
import secrets

from models import InvoiceType
from ._state import get_db


# ----------------------------------------------------------------------------
# CONFIG
# ----------------------------------------------------------------------------

_DEFAULT_NUMBER_SEQUENCES = {
    "sales_inquiry":      {"prefix": "VA",   "include_year": True, "digits": 5, "label": "Verkaufsanfrage"},
    "sales_quote":        {"prefix": "ANG",  "include_year": True, "digits": 5, "label": "Angebot"},
    "order_confirmation": {"prefix": "AB",   "include_year": True, "digits": 5, "label": "Auftragsbestätigung"},
    "purchase_order":     {"prefix": "BEST", "include_year": True, "digits": 5, "label": "Bestellung"},
    "purchase_inquiry":   {"prefix": "EA",   "include_year": True, "digits": 5, "label": "Einkaufsanfrage"},
    "purchase_quote":     {"prefix": "EANG", "include_year": True, "digits": 5, "label": "Einkaufsangebot"},
    "project":            {"prefix": "PRJ",  "include_year": True, "digits": 5, "label": "Projekt"},
    "invoice_outgoing":   {"prefix": "AR",   "include_year": True, "digits": 5, "label": "Ausgangsrechnung"},
    "invoice_incoming":   {"prefix": "ER",   "include_year": True, "digits": 5, "label": "Eingangsrechnung"},
    "credit_note":        {"prefix": "GS",   "include_year": True, "digits": 5, "label": "Gutschrift"},
    "storno":             {"prefix": "SR",   "include_year": True, "digits": 5, "label": "Storno"},
    "dunning":            {"prefix": "MH",   "include_year": True, "digits": 5, "label": "Mahnung"},
    "delivery_note":      {"prefix": "LS",   "include_year": True, "digits": 5, "label": "Lieferschein"},
    "goods_receipt":      {"prefix": "RCP",  "include_year": True, "digits": 6, "label": "Wareneingang"},
    "customer":           {"prefix": "K",    "include_year": False, "digits": 5, "label": "Kunde"},
    "supplier":           {"prefix": "L",    "include_year": False, "digits": 5, "label": "Lieferant"},
    "interessent":        {"prefix": "INT",  "include_year": False, "digits": 5, "label": "Interessent"},
}

_cached_sequences = None


async def _get_number_config(key: str) -> dict:
    """Get number sequence config for a key, reading from business_rules with fallback to defaults."""
    global _cached_sequences
    if _cached_sequences is None:
        rules = await get_db().business_rules.find_one({}, {"_id": 0, "number_sequences": 1})
        _cached_sequences = (rules or {}).get("number_sequences", {})
    defaults = _DEFAULT_NUMBER_SEQUENCES.get(key, {"prefix": key.upper(), "include_year": True, "digits": 5})
    stored = _cached_sequences.get(key, {})
    return {**defaults, **stored}


def invalidate_number_sequence_cache():
    global _cached_sequences
    _cached_sequences = None


def _format_number(prefix: str, include_year: bool, digits: int, counter: int) -> str:
    """Format a number based on config: PREFIX-YYYY-NNNNN or PREFIX-NNNNN"""
    if include_year:
        return f"{prefix}-{datetime.now().year}-{str(counter).zfill(digits)}"
    return f"{prefix}-{str(counter).zfill(digits)}"


# ----------------------------------------------------------------------------
# Internal helpers shared by most generators
# ----------------------------------------------------------------------------

async def _next_count_by_regex(collection: str, field: str, prefix: str) -> int:
    """Count existing docs whose ``field`` starts with ``prefix-YYYY-`` and return ``count + 1``."""
    current_year = datetime.now().year
    pattern = f"^{prefix}-{current_year}-"
    count = await get_db()[collection].count_documents({field: {"$regex": pattern}})
    return count + 1


async def _next_count_max_by_regex(collection: str, field: str, prefix: str, digits: int) -> int:
    """For collections where docs may be deleted: take the max suffix + 1."""
    current_year = datetime.now().year
    pattern = f"^{prefix}-{current_year}-\\d{{{digits}}}$"
    last = await get_db()[collection].find(
        {field: {"$regex": pattern}}, {"_id": 0, field: 1}
    ).sort(field, -1).limit(1).to_list(1)
    if last:
        return int(last[0][field].split("-")[-1]) + 1
    return 1


# ----------------------------------------------------------------------------
# Public generators
# ----------------------------------------------------------------------------

async def generate_invoice_number(invoice_type: InvoiceType) -> str:
    key = "invoice_outgoing" if invoice_type == InvoiceType.OUTGOING else "invoice_incoming"
    cfg = await _get_number_config(key)
    current_year = datetime.now().year
    pattern = f"^{cfg['prefix']}-{current_year}-"
    count = await get_db().invoices.count_documents({
        "invoice_type": invoice_type.value,
        "invoice_number": {"$regex": pattern},
    })
    return _format_number(cfg["prefix"], cfg["include_year"], cfg["digits"], count + 1)


async def generate_credit_note_number() -> str:
    cfg = await _get_number_config("credit_note")
    counter = await _next_count_by_regex("credit_notes", "credit_note_number", cfg["prefix"])
    return _format_number(cfg["prefix"], cfg["include_year"], cfg["digits"], counter)


async def generate_storno_number() -> str:
    cfg = await _get_number_config("storno")
    counter = await _next_count_by_regex("invoices", "invoice_number", cfg["prefix"])
    return _format_number(cfg["prefix"], cfg["include_year"], cfg["digits"], counter)


async def generate_dunning_number() -> str:
    cfg = await _get_number_config("dunning")
    counter = await _next_count_by_regex("dunning_processes", "dunning_number", cfg["prefix"])
    return _format_number(cfg["prefix"], cfg["include_year"], cfg["digits"], counter)


async def generate_shipment_number() -> str:
    current_year = datetime.now().year
    count = await get_db().shipments.count_documents({})
    return f"SHP-{current_year}-{(count + 1):06d}"


async def generate_packing_list_number() -> str:
    current_year = datetime.now().year
    count = await get_db().packing_lists.count_documents({})
    return f"PKL-{current_year}-{(count + 1):06d}"


async def generate_receipt_number() -> str:
    cfg = await _get_number_config("goods_receipt")
    count = await get_db().goods_receipts.count_documents({})
    return _format_number(cfg["prefix"], cfg["include_year"], cfg["digits"], count + 1)


async def generate_customer_number() -> str:
    cfg = await _get_number_config("customer")
    count = await get_db().customers.count_documents({"customer_type": {"$ne": "interessent"}})
    return _format_number(cfg["prefix"], cfg["include_year"], cfg["digits"], count + 1)


async def generate_interessent_number() -> str:
    cfg = await _get_number_config("interessent")
    count = await get_db().customers.count_documents({"customer_type": "interessent"})
    return _format_number(cfg["prefix"], cfg["include_year"], cfg["digits"], count + 1)


async def generate_supplier_number() -> str:
    cfg = await _get_number_config("supplier")
    count = await get_db().suppliers.count_documents({})
    return _format_number(cfg["prefix"], cfg["include_year"], cfg["digits"], count + 1)


async def generate_variant_article_number() -> str:
    """Generate a unique 7-digit number for a variant (now called 'Artikel').
    Uses the cryptographically-secure ``secrets`` module to avoid predictable values.
    Checks all articles' variants to ensure uniqueness."""
    db = get_db()
    for _ in range(100):
        # secrets.randbelow(9_000_000) → 0..8_999_999, plus 1_000_000 → 7 digits
        number = str(1000000 + secrets.randbelow(9000000))
        exists = await db.articles.find_one(
            {"variants.article_number_7": number}, {"_id": 1}
        )
        if not exists:
            return number
    raise ValueError("Could not generate unique 7-digit number after 100 attempts")


async def generate_inquiry_number(prefix: str = "VA") -> str:
    key = "sales_inquiry" if prefix == "VA" else "purchase_inquiry"
    cfg = await _get_number_config(key)
    collection = "sales_inquiries" if prefix == "VA" else "purchase_inquiries"
    counter = await _next_count_by_regex(collection, "inquiry_number", cfg["prefix"])
    return _format_number(cfg["prefix"], cfg["include_year"], cfg["digits"], counter)


async def generate_quote_number() -> str:
    cfg = await _get_number_config("sales_quote")
    counter = await _next_count_by_regex("sales_quotes", "quote_number", cfg["prefix"])
    return _format_number(cfg["prefix"], cfg["include_year"], cfg["digits"], counter)


async def generate_order_number() -> str:
    cfg = await _get_number_config("purchase_order")
    counter = await _next_count_max_by_regex("purchase_orders", "order_number", cfg["prefix"], cfg["digits"])
    return _format_number(cfg["prefix"], cfg["include_year"], cfg["digits"], counter)


async def generate_confirmation_number() -> str:
    cfg = await _get_number_config("order_confirmation")
    counter = await _next_count_by_regex("order_confirmations", "confirmation_number", cfg["prefix"])
    return _format_number(cfg["prefix"], cfg["include_year"], cfg["digits"], counter)


async def generate_purchase_inquiry_number() -> str:
    cfg = await _get_number_config("purchase_inquiry")
    counter = await _next_count_by_regex("purchase_inquiries", "inquiry_number", cfg["prefix"])
    return _format_number(cfg["prefix"], cfg["include_year"], cfg["digits"], counter)


async def generate_purchase_order_number() -> str:
    cfg = await _get_number_config("purchase_order")
    counter = await _next_count_max_by_regex("purchase_orders", "order_number", cfg["prefix"], cfg["digits"])
    return _format_number(cfg["prefix"], cfg["include_year"], cfg["digits"], counter)


async def generate_purchase_quote_number() -> str:
    cfg = await _get_number_config("purchase_quote")
    counter = await _next_count_by_regex("purchase_quotes", "quote_number", cfg["prefix"])
    return _format_number(cfg["prefix"], cfg["include_year"], cfg["digits"], counter)


async def generate_project_number() -> str:
    cfg = await _get_number_config("project")
    current_year = datetime.now().year
    pattern = f"^{cfg['prefix']}-{current_year}-"
    pipeline = [
        {"$match": {"project_number": {"$regex": pattern}}},
        {"$group": {"_id": "$project_number"}},
    ]
    unique = set()
    db = get_db()
    for coll in ['sales_inquiries', 'purchase_inquiries', 'sales_quotes', 'purchase_orders', 'order_confirmations']:
        async for doc in db[coll].aggregate(pipeline):
            unique.add(doc["_id"])
    return _format_number(cfg["prefix"], cfg["include_year"], cfg["digits"], len(unique) + 1)
