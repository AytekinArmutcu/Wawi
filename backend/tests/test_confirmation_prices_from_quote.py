"""Unit tests für `resolve_confirmation_items`.

Hintergrund: Die Auftragsbestätigung wurde beim Statuswechsel einer Bestellung
auf "ordered" automatisch erzeugt — und übernahm dabei die Positionen der
**Bestellung**. Die trägt bewusst EK-Preise (`convert-to-purchase-order` setzt
`total_price` explizit aus `purchase_price_per_1000`). Der Kunde bekam damit den
Einkaufspreis bestätigt statt des Angebotspreises.
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from routes.purchase import resolve_confirmation_items  # noqa: E402
from utils.pricing import recalculate_totals  # noqa: E402


class _FakeCollection:
    def __init__(self, docs):
        self.docs = docs
        self.find_one_calls = 0

    async def find_one(self, query, _projection=None):
        self.find_one_calls += 1
        for doc in self.docs:
            if all(doc.get(k) == v for k, v in query.items()):
                return doc
        return None


class _FakeDb:
    def __init__(self, quotes=None, orders=None):
        self.sales_quotes = _FakeCollection(quotes or [])
        self.purchase_orders = _FakeCollection(orders or [])


def quote_item(pos, vk_per_1000, qty, **extra):
    return {
        "id": f"q{pos}", "position_number": pos, "article_name": f"Artikel {pos}",
        "quantity": qty, "unit_price": vk_per_1000 / 1000,
        "price_per_1000": vk_per_1000,
        "total_price": round(vk_per_1000 * qty / 1000, 2),
        **extra,
    }


def order_item(pos, ek_per_1000, qty, **extra):
    return {
        "id": f"o{pos}", "position_number": pos, "article_name": f"Artikel {pos}",
        "quantity": qty, "purchase_price_per_1000": ek_per_1000,
        "total_price": round(ek_per_1000 * qty / 1000, 2),
        **extra,
    }


def test_price_comes_from_quote_not_from_order():
    quote = {"id": "Q1", "status": "approved", "items": [quote_item(1, 100.0, 10000)]}
    order = {"id": "O1", "sales_quote_id": "Q1", "items": [order_item(1, 60.0, 10000)]}

    items, from_quote = asyncio.run(resolve_confirmation_items(_FakeDb([quote]), order))

    assert from_quote is True
    assert items[0]["total_price"] == 1000.0     # VK 100/1000 * 10000, nicht EK 600
    assert items[0]["price_per_1000"] == 100.0
    assert "purchase_price_per_1000" not in items[0]


def test_totals_use_sales_prices():
    quote = {"id": "Q1", "status": "approved",
             "items": [quote_item(1, 100.0, 10000), quote_item(2, 50.0, 2000)]}
    order = {"id": "O1", "sales_quote_id": "Q1",
             "items": [order_item(1, 60.0, 10000), order_item(2, 30.0, 2000)]}

    items, _ = asyncio.run(resolve_confirmation_items(_FakeDb([quote]), order))
    subtotal, tax, total = recalculate_totals(items, quote_status="approved")

    assert subtotal == 1100.0            # 1000 + 100
    assert total == round(1100.0 * 1.19, 2)


def test_selected_variant_wins_after_approval():
    """Nach Freigabe zählt die über `selected_quantity` gewählte Variante."""
    qi = quote_item(1, 0, 5000, selected_quantity=5000, variants=[
        {"quantity": 1000, "selected_vk_per_1000": 200.0},
        {"quantity": 5000, "selected_vk_per_1000": 120.0},
    ])
    quote = {"id": "Q1", "status": "approved", "items": [qi]}
    order = {"id": "O1", "sales_quote_id": "Q1", "items": [order_item(1, 80.0, 5000)]}

    items, _ = asyncio.run(resolve_confirmation_items(_FakeDb([quote]), order))
    subtotal, _, _ = recalculate_totals(items, quote_status="approved")

    assert subtotal == 600.0             # 120/1000 * 5000


def test_collective_order_resolves_each_position_to_its_own_quote():
    """Sammelbestellung: der Kopf zeigt nur auf das erste Angebot.

    Ohne Aufloesung ueber `source_order_number` bekaeme Position 2 den Preis aus
    Angebot Q1 — also den eines fremden Kunden.
    """
    q1 = {"id": "Q1", "status": "approved", "items": [quote_item(1, 100.0, 1000)]}
    q2 = {"id": "Q2", "status": "approved", "items": [quote_item(1, 777.0, 1000)]}
    src1 = {"id": "S1", "order_number": "BEST-1", "sales_quote_id": "Q1",
            "items": [{"id": "oA", "position_number": 1}]}
    src2 = {"id": "S2", "order_number": "BEST-2", "sales_quote_id": "Q2",
            "items": [{"id": "oB", "position_number": 1}]}
    merged = {
        "id": "M1", "sales_quote_id": "Q1",  # nur das erste Angebot!
        "items": [
            {"id": "oA", "position_number": 1, "source_order_number": "BEST-1",
             "source_customer_id": "K1", "purchase_price_per_1000": 10.0},
            {"id": "oB", "position_number": 2, "source_order_number": "BEST-2",
             "source_customer_id": "K2", "purchase_price_per_1000": 20.0},
        ],
    }

    items, from_quote = asyncio.run(
        resolve_confirmation_items(_FakeDb([q1, q2], [src1, src2]), merged))

    assert from_quote is True
    assert items[0]["price_per_1000"] == 100.0
    assert items[1]["price_per_1000"] == 777.0, "Position 2 muss aus Q2 kommen"
    # Durchnummerierung der Sammelbestellung bleibt erhalten
    assert [i["position_number"] for i in items] == [1, 2]
    # Herkunftskennzeichnung bleibt erhalten
    assert items[1]["source_customer_id"] == "K2"


def test_unmatched_position_is_kept_unchanged():
    quote = {"id": "Q1", "status": "approved", "items": [quote_item(1, 100.0, 1000)]}
    order = {"id": "O1", "sales_quote_id": "Q1",
             "items": [order_item(1, 60.0, 1000), order_item(9, 30.0, 500)]}

    items, from_quote = asyncio.run(resolve_confirmation_items(_FakeDb([quote]), order))

    assert from_quote is True
    assert items[0]["price_per_1000"] == 100.0
    assert items[1] == order["items"][1], "Unauffindbare Position darf nicht verloren gehen"


def test_order_without_quote_falls_back():
    order = {"id": "O1", "sales_quote_id": None, "items": [order_item(1, 60.0, 1000)]}

    items, from_quote = asyncio.run(resolve_confirmation_items(_FakeDb(), order))

    assert from_quote is False
    assert items == order["items"]


def test_quotes_and_orders_are_fetched_once_each():
    """Schutz gegen N+1 bei grossen Sammelbestellungen."""
    quote = {"id": "Q1", "status": "approved",
             "items": [quote_item(p, 100.0, 1000) for p in range(1, 6)]}
    order = {"id": "O1", "sales_quote_id": "Q1",
             "items": [order_item(p, 60.0, 1000) for p in range(1, 6)]}
    db = _FakeDb([quote])

    asyncio.run(resolve_confirmation_items(db, order))

    assert db.sales_quotes.find_one_calls == 1


def test_empty_order_is_handled():
    items, from_quote = asyncio.run(resolve_confirmation_items(_FakeDb(), {"id": "O1", "items": []}))
    assert items == []
    assert from_quote is False


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-v"]))
