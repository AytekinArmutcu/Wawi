"""
Number sequence configuration & generators (invoice, quote, order, ...).

All generator functions resolve the prefix / digits / year-flag from
``business_rules.number_sequences`` (with sensible defaults) so that admins
can change numbering schemes via the UI without redeploying.
"""
from datetime import datetime, timedelta, timezone
import secrets

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from models import InvoiceType
from ._state import get_db
from .suche import praefix_muster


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


def belegjahr(jetzt: datetime = None) -> int:
    """Das Jahr in der Belegnummer - das **deutsche** Kalenderjahr (AUDIT.md #126).

    Vorher `datetime.now().year`, also die Zeit des Containers - und die steht
    auf UTC. In der ersten Stunde des neuen Jahres bekam ein Beleg deutscher
    Zeit damit noch die Vorjahresnummer (`ANG-2026-…` am 1. Januar 2027 um
    00:30), und der Jahreszaehler lief im alten Jahr weiter.

    Ohne Zeitzonendatenbank: zum Jahreswechsel gilt in Deutschland immer
    Winterzeit (UTC+1), und die Sommerzeit verschiebt das Jahr nie. Das
    Kalenderjahr deutscher Zeit ist deshalb genau das Jahr von UTC plus einer
    Stunde - `zoneinfo` braeuchte unter Windows und im schlanken Image das
    Zusatzpaket `tzdata`.
    """
    jetzt = jetzt or datetime.now(timezone.utc)
    if jetzt.tzinfo is None:
        jetzt = jetzt.replace(tzinfo=timezone.utc)
    return (jetzt.astimezone(timezone.utc) + timedelta(hours=1)).year


def invalidate_number_sequence_cache():
    global _cached_sequences
    _cached_sequences = None


def _format_number(prefix: str, include_year: bool, digits: int, counter: int) -> str:
    """Format a number based on config: PREFIX-YYYY-NNNNN or PREFIX-NNNNN"""
    if include_year:
        return f"{prefix}-{belegjahr()}-{str(counter).zfill(digits)}"
    return f"{prefix}-{str(counter).zfill(digits)}"


# ----------------------------------------------------------------------------
# Laufende Zähler
# ----------------------------------------------------------------------------
#
# Die Nummern kamen früher aus dem **Bestand**: entweder `count(docs) + 1` oder
# `max(vorhandene Nummer) + 1`. Beides vergibt nach einer Löschung eine bereits
# verwendete Nummer erneut — beim Zählen sofort, beim Maximum, sobald der
# höchste Beleg gelöscht wird. Zwei Belege mit derselben Nummer sind in einer
# Buchhaltung nicht reparierbar.
#
# Deshalb liegt der Zählerstand jetzt **persistent** in `number_counters`, je
# Belegart und Jahr, und wird per `$inc` atomar hochgezählt (auch bei
# gleichzeitigen Anfragen eindeutig, anders als Lesen-dann-Schreiben).
#
# **Bewusste Folge:** Löschen hinterlässt eine *Lücke* in der Reihe. Das ist der
# Preis dafür, dass sich keine Nummer wiederholt — und die richtige Seite des
# Kompromisses: eine erklärbare Lücke ist harmlos, eine doppelte Belegnummer
# nicht.

NUMBER_COUNTERS = "number_counters"


def _counter_key(key: str, include_year: bool) -> str:
    """Zähler je Belegart, bei jahresbezogenen Kreisen zusätzlich je Jahr.

    Bewusst **ohne** das Präfix: wird es in den Geschäftsregeln geändert, läuft
    die Reihe weiter, statt bei 1 neu zu beginnen und alte Nummern zu spiegeln.
    """
    return f"{key}:{belegjahr()}" if include_year else key


def _suffix_pattern(prefix: str, include_year: bool) -> str:
    """Regex auf eine **vollständige** Nummer.

    `\\d+$` statt einer festen Stellenzahl, damit auch Bestände mit anderer
    Konfiguration erkannt werden. Unternummern wie ``BEST-2026-00001-2``
    (Bestell-Split je Lieferant) matchen dadurch **nicht** — der Teil nach dem
    Präfix enthält dort einen weiteren Bindestrich.
    """
    # Das Praefix kommt aus den Geschaeftsregeln - escapen (AUDIT.md #27):
    # ein Praefix wie ".*" faende sonst *jeden* Beleg und setzte den Zaehler
    # bei der Erstbefuellung auf dessen hoechste Nummer.
    sicher = praefix_muster(prefix)
    return f"^{sicher}-{belegjahr()}-\\d+$" if include_year else f"^{sicher}-\\d+$"


async def _max_suffix(collection: str, field: str, prefix: str,
                      include_year: bool, extra: dict = None) -> int:
    """Höchste bereits vergebene laufende Nummer im Bestand (0, wenn keine).

    Nur für die **Erstbefüllung** des Zählers: ein bestehendes System soll nach
    dem Update nicht bei 1 anfangen und vorhandene Nummern wiederholen.
    """
    query = {field: {"$regex": _suffix_pattern(prefix, include_year)}}
    if extra:
        query.update(extra)
    highest = 0
    async for doc in get_db()[collection].find(query, {"_id": 0, field: 1}):
        suffix = str(doc.get(field) or "").rsplit("-", 1)[-1]
        if suffix.isdigit():
            highest = max(highest, int(suffix))
    return highest


async def _next_counter(key: str, include_year: bool, seed) -> int:
    """Nächste Nummer der Belegart — atomar und ohne Wiederverwendung.

    ``seed`` ist eine Coroutine-Funktion, die den höchsten bereits vergebenen
    Wert liefert; sie läuft **nur beim allerersten Zugriff** auf diesen Zähler.
    """
    db = get_db()
    ckey = _counter_key(key, include_year)

    doc = await db[NUMBER_COUNTERS].find_one_and_update(
        {"key": ckey}, {"$inc": {"counter": 1}}, return_document=ReturnDocument.AFTER
    )
    if doc:
        return int(doc["counter"])

    # Erstzugriff: am vorhandenen Bestand ausrichten.
    start = await seed() + 1
    try:
        await db[NUMBER_COUNTERS].insert_one({
            "key": ckey, "counter": start, "created_at": datetime.now(timezone.utc),
        })
        return start
    except DuplicateKeyError:
        # Zwei Erstzugriffe gleichzeitig — der andere hat den Zähler angelegt.
        doc = await db[NUMBER_COUNTERS].find_one_and_update(
            {"key": ckey}, {"$inc": {"counter": 1}}, return_document=ReturnDocument.AFTER
        )
        return int(doc["counter"])


async def _next_for(key: str, collection: str, field: str, extra: dict = None) -> str:
    """Standardweg: Konfiguration lesen, Zähler ziehen, Nummer formatieren."""
    cfg = await _get_number_config(key)

    async def seed():
        return await _max_suffix(collection, field, cfg["prefix"], cfg["include_year"], extra)

    counter = await _next_counter(key, cfg["include_year"], seed)
    return _format_number(cfg["prefix"], cfg["include_year"], cfg["digits"], counter)


# ----------------------------------------------------------------------------
# Public generators
# ----------------------------------------------------------------------------

async def generate_invoice_number(invoice_type: InvoiceType) -> str:
    # Aus- und Eingangsrechnungen liegen in derselben Collection, tragen aber
    # verschiedene Präfixe und damit eigene Zähler.
    key = "invoice_outgoing" if invoice_type == InvoiceType.OUTGOING else "invoice_incoming"
    return await _next_for(key, "invoices", "invoice_number",
                           {"invoice_type": invoice_type.value})


async def generate_credit_note_number() -> str:
    return await _next_for("credit_note", "credit_notes", "credit_note_number")


async def generate_storno_number() -> str:
    return await _next_for("storno", "invoices", "invoice_number")


async def generate_dunning_number() -> str:
    return await _next_for("dunning", "dunning_processes", "dunning_number")


async def generate_shipment_number() -> str:
    # Format hartkodiert (kein Eintrag in den Geschäftsregeln), Zähler aber wie
    # überall persistent.
    async def seed():
        return await _max_suffix("shipments", "shipment_number", "SHP", True)

    counter = await _next_counter("shipment", True, seed)
    return f"SHP-{belegjahr()}-{counter:06d}"


async def generate_packing_list_number() -> str:
    async def seed():
        return await _max_suffix("packing_lists", "packing_list_number", "PKL", True)

    counter = await _next_counter("packing_list", True, seed)
    return f"PKL-{belegjahr()}-{counter:06d}"


async def generate_delivery_note_number() -> str:
    """Lieferscheinnummer aus dem persistenten Zaehler (AUDIT.md #66).

    Der Lieferschein war die **letzte** Belegart, die ihre Nummer noch als
    "hoechste vorhandene + 1" aus dem Bestand zog
    (`services/logistics_service.generate_delivery_note_number`). Genau das
    Muster, das dieser Modul-Kopf ausschliesst: zwei gleichzeitige
    Frachtanmeldungen bekamen dieselbe Nummer, und nach dem Loeschen des
    juengsten Lieferscheins wurde seine Nummer erneut vergeben. Die
    Erstbefuellung richtet den Zaehler am hoechsten vorhandenen Lieferschein
    des Jahres aus - ein bestehendes System faengt also nicht wieder bei 1 an.
    """
    return await _next_for("delivery_note", "delivery_notes", "delivery_note_number")


async def generate_receipt_number() -> str:
    return await _next_for("goods_receipt", "goods_receipts", "receipt_number")


async def generate_customer_number() -> str:
    # Kunden und Interessenten teilen sich die Collection, haben aber getrennte
    # Kreise (`K-` / `INT-`); die Präfix-Regex trennt sie bereits.
    return await _next_for("customer", "customers", "customer_number")


async def generate_interessent_number() -> str:
    return await _next_for("interessent", "customers", "customer_number")


async def generate_supplier_number() -> str:
    return await _next_for("supplier", "suppliers", "supplier_number")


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
    if prefix == "VA":
        return await _next_for("sales_inquiry", "sales_inquiries", "inquiry_number")
    return await generate_purchase_inquiry_number()


async def generate_quote_number() -> str:
    return await _next_for("sales_quote", "sales_quotes", "quote_number")


async def generate_order_number() -> str:
    return await generate_purchase_order_number()


async def generate_confirmation_number() -> str:
    return await _next_for("order_confirmation", "order_confirmations", "confirmation_number")


async def generate_purchase_inquiry_number() -> str:
    return await _next_for("purchase_inquiry", "purchase_inquiries", "inquiry_number")


async def generate_purchase_order_number() -> str:
    # Unternummern (`BEST-2026-00001-2`, ein Auftrag je Lieferant) entstehen im
    # Aufrufer aus dieser Basisnummer und ziehen keinen eigenen Zähler.
    return await _next_for("purchase_order", "purchase_orders", "order_number")


async def generate_purchase_quote_number() -> str:
    return await _next_for("purchase_quote", "purchase_quotes", "quote_number")


# Belegarten, die eine Projektnummer tragen können. Ein Projekt zieht sich durch
# die ganze Kette, die Nummer steht deshalb in mehreren Collections.
_PROJECT_COLLECTIONS = [
    "sales_inquiries", "purchase_inquiries", "sales_quotes",
    "purchase_orders", "order_confirmations",
]


async def generate_project_number() -> str:
    cfg = await _get_number_config("project")

    async def seed():
        highest = 0
        for coll in _PROJECT_COLLECTIONS:
            highest = max(highest, await _max_suffix(
                coll, "project_number", cfg["prefix"], cfg["include_year"]))
        return highest

    counter = await _next_counter("project", cfg["include_year"], seed)
    return _format_number(cfg["prefix"], cfg["include_year"], cfg["digits"], counter)
