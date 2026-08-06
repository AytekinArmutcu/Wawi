"""
Pure analytics helpers for customer dashboards.

These functions take already-loaded MongoDB documents and produce the
aggregated structures the frontend expects. They do NOT touch the database
themselves – DB I/O stays in the route layer so the analytics can be unit
tested in isolation.
"""
from datetime import datetime
from typing import Iterable, List


def _parse_dt(value):
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace('Z', '+00:00'))
        except (ValueError, AttributeError):
            return None
    return value


def compute_sales_stats(invoices: Iterable[dict]) -> dict:
    """Aggregate revenue / counts from raw invoice documents."""
    total_revenue = 0.0
    monthly_sales: dict = {}
    yearly_sales: dict = {}
    invoice_count = 0
    last_order_date = None

    for invoice in invoices:
        if invoice.get("status") == "cancelled":
            continue
        gross_total = invoice.get("gross_total") or 0
        total_revenue += gross_total
        invoice_count += 1

        created_at = _parse_dt(invoice.get("created_at"))
        if created_at:
            year_month = created_at.strftime("%Y-%m")
            year = created_at.strftime("%Y")
            monthly_sales[year_month] = monthly_sales.get(year_month, 0) + gross_total
            yearly_sales[year] = yearly_sales.get(year, 0) + gross_total

        raw_dt = invoice.get("created_at")
        if raw_dt and (last_order_date is None or str(raw_dt) > str(last_order_date)):
            last_order_date = raw_dt

    return {
        "total_revenue": total_revenue,
        "invoice_count": invoice_count,
        "average_order_value": total_revenue / invoice_count if invoice_count else 0,
        "monthly_sales": monthly_sales,
        "yearly_sales": yearly_sales,
        "last_order_date": last_order_date,
    }


def aggregate_products_from_invoices(invoices: Iterable[dict]) -> List[dict]:
    """Group invoice line items by description and compute totals."""
    products: dict = {}
    for invoice in invoices:
        if invoice.get("status") == "cancelled":
            continue
        for item in invoice.get("items", []):
            description = item.get("description", "Unknown")
            quantity = item.get("quantity", 0) or 0
            unit_price = item.get("unit_price", 0) or 0

            entry = products.setdefault(description, {
                "description": description,
                "total_quantity": 0,
                "total_value": 0,
                "order_count": 0,
                "last_ordered": None,
                "average_price": 0,
            })
            entry["total_quantity"] += quantity
            entry["total_value"] += quantity * unit_price
            entry["order_count"] += 1
            entry["last_ordered"] = invoice.get("created_at")
            if entry["total_quantity"]:
                entry["average_price"] = entry["total_value"] / entry["total_quantity"]

    product_list = sorted(products.values(), key=lambda x: x["total_value"], reverse=True)
    return product_list


def _invoice_doc(invoice: dict) -> dict:
    return {
        "id": invoice.get("id"),
        "type": "invoice",
        "number": invoice.get("invoice_number"),
        "date": invoice.get("created_at"),
        "status": invoice.get("status"),
        "amount": invoice.get("gross_total") or 0,
        "description": f"Rechnung {invoice.get('invoice_number')}",
    }


def _credit_note_doc(credit_note: dict) -> dict:
    return {
        "id": credit_note.get("id"),
        "type": "credit_note",
        "number": credit_note.get("credit_note_number"),
        "date": credit_note.get("created_at"),
        "status": credit_note.get("status"),
        "amount": -credit_note.get("gross_total", 0),
        "description": f"Gutschrift {credit_note.get('credit_note_number')}",
    }


def _packing_list_doc(packing_list: dict) -> dict:
    return {
        "id": packing_list.get("id"),
        "type": "packing_list",
        "number": packing_list.get("packing_list_number"),
        "date": packing_list.get("created_at"),
        "status": "completed",
        "amount": 0,
        "description": f"Packliste {packing_list.get('packing_list_number')}",
    }


def build_documents_timeline(
    invoices: Iterable[dict],
    credit_notes: Iterable[dict],
    packing_lists: Iterable[dict],
) -> List[dict]:
    """Merge invoices, credit notes and packing lists into a single timeline,
    sorted newest-first."""
    documents = (
        [_invoice_doc(i) for i in invoices]
        + [_credit_note_doc(c) for c in credit_notes]
        + [_packing_list_doc(p) for p in packing_lists]
    )
    documents.sort(key=lambda x: x["date"] if x["date"] else datetime.min, reverse=True)
    return documents
