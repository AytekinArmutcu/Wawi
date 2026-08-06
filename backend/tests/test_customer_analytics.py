"""Unit tests for services.customer_analytics – pure dict-in / dict-out logic.

These tests guard against the regression where ``compute_sales_stats`` and
``build_documents_timeline`` previously called ``Invoice(**invoice)`` on
projection-trimmed dicts, which raised pydantic ValidationError → HTTP 500
on /api/customers/{id}/sales and /documents.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.customer_analytics import (  # noqa: E402
    aggregate_products_from_invoices,
    build_documents_timeline,
    compute_sales_stats,
)


# ---------------------------------------------------------------------------
# compute_sales_stats
# ---------------------------------------------------------------------------

def test_sales_stats_with_projection_trimmed_invoices():
    """Reproducing the production case: only id/status/created_at/gross_total fields."""
    invoices = [
        {"id": "1", "status": "paid", "created_at": "2025-03-15T10:00:00+00:00", "gross_total": 100.0},
        {"id": "2", "status": "paid", "created_at": "2025-03-20T10:00:00+00:00", "gross_total": 50.0},
        {"id": "3", "status": "cancelled", "created_at": "2025-03-25T10:00:00+00:00", "gross_total": 999.0},
    ]
    stats = compute_sales_stats(invoices)
    assert stats["total_revenue"] == 150.0
    assert stats["invoice_count"] == 2
    assert stats["average_order_value"] == 75.0
    assert stats["monthly_sales"] == {"2025-03": 150.0}
    assert stats["yearly_sales"] == {"2025": 150.0}


def test_sales_stats_empty_input():
    stats = compute_sales_stats([])
    assert stats["total_revenue"] == 0
    assert stats["invoice_count"] == 0
    assert stats["average_order_value"] == 0


def test_sales_stats_handles_missing_gross_total():
    """Some invoices may not have gross_total – treat as 0, no crash."""
    stats = compute_sales_stats([
        {"id": "1", "status": "paid", "created_at": "2025-01-01T00:00:00+00:00"},
    ])
    assert stats["total_revenue"] == 0
    assert stats["invoice_count"] == 1


# ---------------------------------------------------------------------------
# aggregate_products_from_invoices
# ---------------------------------------------------------------------------

def test_aggregate_products_groups_by_description():
    invoices = [
        {"status": "paid", "items": [
            {"description": "Widget", "quantity": 10, "unit_price": 5},
            {"description": "Gadget", "quantity": 2, "unit_price": 50},
        ]},
        {"status": "paid", "items": [
            {"description": "Widget", "quantity": 5, "unit_price": 6},
        ]},
        {"status": "cancelled", "items": [
            {"description": "Widget", "quantity": 1000, "unit_price": 999},
        ]},
    ]
    products = aggregate_products_from_invoices(invoices)
    by_desc = {p["description"]: p for p in products}
    assert by_desc["Widget"]["total_quantity"] == 15
    assert by_desc["Widget"]["total_value"] == 80
    assert by_desc["Widget"]["order_count"] == 2
    assert by_desc["Gadget"]["total_quantity"] == 2
    # Sorted by total_value descending: Gadget (100) before Widget (80)
    assert products[0]["description"] == "Gadget"


# ---------------------------------------------------------------------------
# build_documents_timeline
# ---------------------------------------------------------------------------

def test_build_documents_timeline_sorts_newest_first():
    invoices = [
        {"id": "i1", "invoice_number": "AR-2025-00001", "created_at": "2025-01-01", "status": "paid", "gross_total": 100},
    ]
    credit_notes = [
        {"id": "c1", "credit_note_number": "GS-2025-00001", "created_at": "2025-03-01", "status": "issued", "gross_total": 20},
    ]
    packing_lists = [
        {"id": "p1", "packing_list_number": "PKL-2025-000001", "created_at": "2025-02-01"},
    ]
    timeline = build_documents_timeline(invoices, credit_notes, packing_lists)
    assert [d["type"] for d in timeline] == ["credit_note", "packing_list", "invoice"]
    assert timeline[0]["amount"] == -20  # credit notes negative
    assert timeline[2]["amount"] == 100  # invoice from projection-trimmed dict
