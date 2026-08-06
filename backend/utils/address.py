"""
Shared address and customer-data fallback utilities.
Eliminates duplicate delivery_address / payment_terms / delivery_terms
backfill logic across sales routes.
"""

PALLET_MAP = {
    "euro_pallet": "Europalette",
    "disposable_pallet": "Einwegpalette",
}


def get_delivery_address(customer: dict) -> dict | None:
    """Extract the best delivery address from a customer record.
    Priority: first delivery_address > billing_address converted.
    """
    delivery_addrs = customer.get("delivery_addresses", [])
    if delivery_addrs:
        return delivery_addrs[0]
    ba = customer.get("billing_address")
    if ba:
        return {
            "company": customer.get("company"),
            "street": ba.get("street"),
            "postal_code": ba.get("postal_code"),
            "city": ba.get("city"),
            "country": ba.get("country", "Deutschland"),
        }
    return None


def backfill_customer_data(doc: dict, customer: dict | None) -> None:
    """Backfill delivery_address, payment_terms and delivery_terms on *doc*
    from *customer* master data when they are missing. Mutates *doc* in place.
    """
    if not customer:
        return

    if not doc.get("delivery_address"):
        addr = get_delivery_address(customer)
        if addr:
            doc["delivery_address"] = addr

    if not doc.get("payment_terms"):
        doc["payment_terms"] = customer.get("payment_terms")

    if not doc.get("delivery_terms"):
        doc["delivery_terms"] = PALLET_MAP.get(customer.get("pallet_type"), "")
