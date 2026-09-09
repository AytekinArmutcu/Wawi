"""
Shared pricing and total calculation utilities.
Used by sales routes and PDF service to avoid duplicated pricing logic.
"""


# ---------------------------------------------------------------------------
# Klischeekosten
# ---------------------------------------------------------------------------
# Klischees (Druckplatten) fallen je Farbe an. Der am Beleg erfasste
# `cliche_costs` ist der Grundbetrag je Klischee; multipliziert wird mit dem
# Faktor der Farbanzahl-Option (Einstellungen → Produkt).
#
# `multipliers` ist ein flaches {color_count_value: faktor}; geladen wird es über
# routes/helpers/pricing.py::load_cliche_multipliers, damit dieses Modul eine
# reine Rechenbibliothek ohne DB-Zugriff bleibt.
#
# Spiegelbild im Frontend: frontend/src/utils/clicheCosts.js


def resolve_cliche_multiplier(color_count, multipliers: dict = None) -> int:
    """Faktor zu einer Farbanzahl. Ohne Treffer oder ohne gepflegten Wert: 1."""
    if not multipliers or color_count in (None, ""):
        return 1
    raw = multipliers.get(str(color_count))
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return 1
    return value if value >= 1 else 1


def calculate_item_cliche(item: dict, multipliers: dict = None) -> float:
    """Effektive Klischeekosten einer Position (Grundbetrag × Faktor)."""
    if item.get("approved") is False:
        return 0.0
    base = float(item.get("cliche_costs") or 0)
    if not base:
        return 0.0
    return round(base * resolve_cliche_multiplier(item.get("color_count"), multipliers), 2)


def sum_cliche(items: list, multipliers: dict = None) -> float:
    """Effektive Klischeekosten aller Positionen."""
    return round(sum(calculate_item_cliche(it, multipliers) for it in (items or [])), 2)


def effective_quantity(item: dict) -> int:
    """Die **freigegebene** Menge einer Position.

    Bei der Freigabe wählt man eine der Staffelmengen; sie landet in
    ``selected_quantity``, während ``quantity`` die ursprünglich angebotene
    Basismenge bleibt. Wer danach ``quantity`` liest, arbeitet mit der falschen
    Zahl — genau das ließ Bestellung, Produktionsplan und Auftragsbestätigung
    eine andere Menge zeigen als freigegeben wurde.

    ``calculate_item_total`` rechnete schon immer so; alle übrigen Stellen
    ziehen die Menge jetzt ebenfalls hierüber.
    """
    selected = item.get("selected_quantity")
    if selected not in (None, ""):
        try:
            return int(selected)
        except (TypeError, ValueError):
            pass
    try:
        return int(item.get("quantity") or 0)
    except (TypeError, ValueError):
        return 0


def calculate_item_total(item: dict, quote_status: str = None) -> float:
    """Calculate total_price for a quote/order item, considering variants and approval status.
    
    For quotes with variants:
    - Before approval (draft/sent): Use Basis variant (first) only
    - After approval (approved/ordered): Use selected variant only (by selected_quantity)
    """
    if item.get("approved") is False:
        return 0.0

    selected_qty = item.get("selected_quantity")

    variants = item.get("variants", [])
    if variants:
        is_approved = quote_status in ("approved", "ordered")
        
        if is_approved and selected_qty:
            # Nach Freigabe: nur ausgewählte Variante (selected_quantity)
            target_variant = next((v for v in variants if v.get("quantity") == selected_qty), variants[0])
        else:
            # Vor Freigabe: Basis-Variante (erste)
            target_variant = variants[0]
        
        vk = float(target_variant.get("selected_vk_per_1000") or 0)
        qty = float(target_variant.get("quantity") or 0)
        if vk and qty:
            return round(vk * qty / 1000, 2)
        return 0.0

    price_per_1000 = float(item.get("price_per_1000") or 0)
    quantity = float(selected_qty if selected_qty is not None else item.get("quantity") or 0)
    if price_per_1000 and quantity:
        return round(price_per_1000 * quantity / 1000, 2)
    return float(item.get("total_price") or 0)


def recalculate_totals(items: list, tax_rate: float = 0.19, quote_status: str = None,
                       cliche_multipliers: dict = None, customer: dict = None) -> tuple:
    """Recalculate subtotal, tax and total for a list of items.
    Returns (subtotal, tax_amount, total_amount).

    Args:
        items: List of quote/order items
        tax_rate: Tax rate (default 19%)
        quote_status: Quote status for variant selection logic (approved/ordered uses selected variant)
        cliche_multipliers: {color_count: faktor} für die Klischeekosten
        customer: Kunde des Belegs — entscheidet über den Steuerfall

    Klischeekosten sind Teil des Nettobetrags – sie stecken bewusst NICHT in
    ``calculate_item_total``, weil das PDF sie als eigene Positionszeile rendert
    und sie sonst doppelt zählen würde.

    **Der Kunde entscheidet über die Steuer** (AUDIT.md #17). Ohne ihn galten
    hier pauschal 19 %: ein steuerfreier EU-Kunde bekam ein Angebot mit
    ausgewiesener Mehrwertsteuer und danach eine Rechnung ohne — zwei
    verschiedene Endbeträge zum selben Auftrag. Ist ``customer`` übergeben,
    kommt der Satz aus :func:`utils.tax.resolve_tax_case`, also aus derselben
    Regel wie Rechnung, ZUGFeRD-XML und DATEV.

    ``customer=None`` bleibt der Regelsatz. Das ist die richtige Antwort für
    Belege **ohne** Kundenbezug — die Bestellung geht an einen Lieferanten, dort
    sagt ``is_vat_free`` des Kunden nichts aus.
    """
    goods = sum(calculate_item_total(item, quote_status) for item in items)
    subtotal = round(goods + sum_cliche(items, cliche_multipliers), 2)
    satz = tax_rate
    if customer is not None:
        from .tax import resolve_tax_case
        satz = resolve_tax_case(round(tax_rate * 100, 2), customer).rate / 100
    tax_amount = round(subtotal * satz, 2)
    total_amount = round(subtotal + tax_amount, 2)
    return subtotal, tax_amount, total_amount


def compute_position_total(qty: float, price_per_1000: float, stored_total: float = 0) -> float:
    """Compute a single position total from quantity and price_per_1000.
    Falls back to stored_total if inputs are missing.
    Used by PDF service for rendering position rows.
    """
    if price_per_1000 and qty:
        return (qty / 1000) * price_per_1000
    return float(stored_total or 0)


#: Positionspreise sind je 1.000 Stück erfasst.
PRICE_BASIS_QUANTITY = 1000


def document_lines(items: list, multipliers: dict = None) -> list:
    """Belegzeilen einer Rechnung/Gutschrift: je Position der Warenwert, danach
    — falls vorhanden — die Klischeezeile.

    Genau die Zeilen, die das PDF druckt. Genutzt von der ZUGFeRD-XML, der
    Summenbildung der Rechnungsliste und dem DATEV-Export, damit alle drei
    dieselben Beträge sehen.
    """
    lines = []
    for item in items or []:
        net, cliche, factor = invoice_line_amounts(item, multipliers)
        name = item.get("article_name") or item.get("description") or item.get("name") or "Position"
        description = item.get("description")
        lines.append({
            "name": str(name)[:250],
            "description": description if description and description != item.get("article_name") else None,
            "quantity": float(item.get("quantity") or 0),
            "price": float(item.get("price_per_1000") or 0),
            "price_basis": PRICE_BASIS_QUANTITY,
            "net": net,
            "tax_rate": item.get("tax_rate"),
            "is_cliche": False,
        })
        if cliche > 0:
            suffix = f" (Faktor {factor})" if factor > 1 else ""
            lines.append({
                "name": f"Klischeekosten pro Farbe zu {name}{suffix}"[:250],
                "description": None,
                "quantity": 1.0,
                "price": cliche,
                "price_basis": 1,
                "net": cliche,
                "tax_rate": item.get("tax_rate"),
                "is_cliche": True,
            })
    return lines


def invoice_line_amounts(item: dict, multipliers: dict = None) -> tuple:
    """Beträge einer Rechnungsposition: ``(warenwert, klischee, klischee_faktor)``.

    Einzige Rechenstelle für das, was auf einer Rechnung als Zeile erscheint —
    genutzt vom Rechnungs-PDF (`services/pdf_service.generate_invoice_html`)
    und von der ZUGFeRD-XML (`einvoice_generator`). Beide müssen auf den Cent
    dieselben Zahlen zeigen: die XML ist das führende Dokument, das PDF das,
    was der Kunde liest.
    """
    qty = float(item.get('quantity') or 0)
    price_per_1000 = float(item.get('price_per_1000') or 0)
    net = compute_position_total(qty, price_per_1000, item.get('total_price') or 0)
    cliche = calculate_item_cliche(item, multipliers)
    factor = resolve_cliche_multiplier(item.get('color_count'), multipliers) if cliche else 1
    return round(net, 2), cliche, factor
