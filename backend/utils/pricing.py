"""
Shared pricing and total calculation utilities.
Used by sales routes and PDF service to avoid duplicated pricing logic.
"""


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


def recalculate_totals(items: list, tax_rate: float = 0.19, quote_status: str = None) -> tuple:
    """Recalculate subtotal, tax and total for a list of items.
    Returns (subtotal, tax_amount, total_amount).
    
    Args:
        items: List of quote/order items
        tax_rate: Tax rate (default 19%)
        quote_status: Quote status for variant selection logic (approved/ordered uses selected variant)
    """
    subtotal = sum(calculate_item_total(item, quote_status) for item in items)
    tax_amount = round(subtotal * tax_rate, 2)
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
