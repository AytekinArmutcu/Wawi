"""Unit tests for services.customer_analytics – pure dict-in / dict-out logic.

These tests guard against the regression where ``compute_sales_stats`` and
``build_documents_timeline`` previously called ``Invoice(**invoice)`` on
projection-trimmed dicts, which raised pydantic ValidationError → HTTP 500
on /api/customers/{id}/sales and /documents.

Seit 2026-10-07 rechnen Umsatz und Produkte mit den Betraegen der
Rechnungsliste (``document_totals``). Die frueheren Faelle hier setzten
``gross_total`` und ``unit_price`` voraus - beides steht an keiner Rechnung,
der Reiter „Umsaetze“ zeigte deshalb nur Nullen. Sie pruefen jetzt
Positionen, wie sie gespeichert werden (``price_per_1000``).
"""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.customer_analytics import (  # noqa: E402
    aggregate_products_from_invoices,
    build_documents_timeline,
    compute_sales_stats,
)

HEUTE = datetime(2026, 10, 7, tzinfo=timezone.utc)


def _pos(menge, preis_je_1000, **extra):
    return {"article_id": "a1", "article_name": "Headerbeutel", "variant_id": "v1",
            "variant_number": "1234567", "quantity": menge,
            "price_per_1000": preis_je_1000, "tax_rate": 19.0, **extra}


def _rechnung(id_, status, datum, *positionen, **extra):
    return {"id": id_, "status": status, "invoice_date": datum,
            "items": list(positionen), **extra}


# ---------------------------------------------------------------------------
# compute_sales_stats
# ---------------------------------------------------------------------------

def test_umsatz_kommt_aus_den_positionen():
    rechnungen = [
        _rechnung("1", "sent", "2025-03-15T10:00:00+00:00", _pos(10000, 100)),   # 1.000
        _rechnung("2", "paid", "2025-03-20T10:00:00+00:00", _pos(5000, 100)),    #   500
    ]
    s = compute_sales_stats(rechnungen, heute=HEUTE)
    assert s["umsatz_netto"] == 1500.0
    assert s["umsatz_brutto"] == 1785.0
    assert s["total_revenue"] == 1500.0          # alter Schluessel, jetzt netto
    assert s["invoice_count"] == 2
    assert s["average_order_value"] == 750.0
    assert s["monthly_sales"] == {"2025-03": 1500.0}
    assert s["yearly_sales"] == {"2025": 1500.0}
    assert s["last_order_date"] == "2025-03-20"


def test_entwurf_storno_und_stornierte_zaehlen_nicht():
    rechnungen = [
        _rechnung("1", "sent", "2025-01-10", _pos(10000, 100)),
        _rechnung("2", "draft", "2025-01-11", _pos(10000, 999)),
        _rechnung("3", "storniert", "2025-01-12", _pos(10000, 999)),
        _rechnung("4", "sent", "2025-01-13", _pos(-10000, 999), is_storno=True),
        _rechnung("5", "cancelled", "2025-01-14", _pos(10000, 999)),
    ]
    s = compute_sales_stats(rechnungen, heute=HEUTE)
    assert s["umsatz_netto"] == 1000.0
    assert s["invoice_count"] == 1
    assert s["entwuerfe"] == 1


def test_gutschrift_geht_ab_im_monat_ihres_datums():
    rechnungen = [_rechnung("1", "paid", "2025-01-10", _pos(10000, 100))]
    gutschriften = [{"id": "g1", "status": "draft", "credit_date": "2025-02-05",
                     "items": [_pos(1000, 100)]}]
    s = compute_sales_stats(rechnungen, gutschriften, heute=HEUTE)
    assert s["umsatz_netto"] == 900.0
    assert s["gutschriften_netto"] == 100.0
    assert s["gutschriften_anzahl"] == 1
    assert s["monthly_sales"] == {"2025-01": 1000.0, "2025-02": -100.0}


def test_gutschrift_auf_nicht_gezaehlte_rechnung_zieht_nichts_ab():
    """So in der Dev-DB: zwei Gutschriften auf einen Entwurf ergaben einen
    negativen Umsatz."""
    rechnungen = [
        _rechnung("entwurf", "draft", "2026-09-01", _pos(10000, 100)),
        _rechnung("storniert", "storniert", "2026-09-02", _pos(10000, 100)),
        _rechnung("gestellt", "sent", "2026-09-03", _pos(10000, 100)),
    ]
    gutschriften = [
        {"id": "g1", "status": "draft", "credit_date": "2026-09-10",
         "original_invoice_id": "entwurf", "items": [_pos(1000, 100)]},
        {"id": "g2", "status": "draft", "credit_date": "2026-09-10",
         "original_invoice_id": "storniert", "items": [_pos(1000, 100)]},
        {"id": "g3", "status": "draft", "credit_date": "2026-09-10",
         "original_invoice_id": "gestellt", "items": [_pos(1000, 100)]},
        {"id": "g4", "status": "draft", "credit_date": "2026-09-10",
         "original_invoice_id": "unbekannt", "items": [_pos(500, 100)]},
    ]
    s = compute_sales_stats(rechnungen, gutschriften, heute=HEUTE)
    assert s["gutschriften_anzahl"] == 2          # g3 und g4
    assert s["gutschriften_netto"] == 150.0
    assert s["umsatz_netto"] == 850.0


def test_klischee_und_fracht_gehoeren_zum_umsatz():
    rechnungen = [_rechnung("1", "sent", "2025-05-01",
                            _pos(10000, 100, cliche_costs=50, color_count="2"),
                            transport_costs=30)]
    s = compute_sales_stats(rechnungen, heute=HEUTE)
    # 1.000 Ware + 50 Klischee (Faktor 1 ohne Einstellung zur Farbanzahl) + 30 Fracht
    assert s["umsatz_netto"] == 1080.0
    assert s["umsatz_brutto"] == round(s["umsatz_netto"] * 1.19, 2)


def test_steuerfreier_kunde_ohne_steuer():
    kunde = {"id": "k", "is_vat_free": True,
             "billing_address": {"country": "AT"}, "vat_id": "ATU12345678"}
    s = compute_sales_stats([_rechnung("1", "sent", "2025-05-01", _pos(10000, 100))],
                            kunde=kunde, heute=HEUTE)
    assert s["umsatz_netto"] == 1000.0
    assert s["umsatz_brutto"] == 1000.0


def test_offen_und_ueberfaellig():
    rechnungen = [
        _rechnung("1", "sent", "2026-08-01", _pos(10000, 100),
                  due_date="2026-09-01", payments=[{"amount": 190.0}]),
        _rechnung("2", "sent", "2026-10-01", _pos(10000, 100), due_date="2026-10-31"),
        _rechnung("3", "paid", "2026-07-01", _pos(10000, 100), due_date="2026-08-01"),
    ]
    s = compute_sales_stats(rechnungen, heute=HEUTE)
    assert s["offen_brutto"] == 1000.0 + 1190.0
    assert s["ueberfaellig_anzahl"] == 1


def test_datum_als_text_und_als_datetime():
    rechnungen = [
        _rechnung("1", "sent", datetime(2025, 4, 2, 9, 0), _pos(1000, 100)),
        _rechnung("2", "sent", None, _pos(1000, 100), created_at="2025-06-03T00:00:00Z"),
    ]
    s = compute_sales_stats(rechnungen, heute=HEUTE)
    assert s["monthly_sales"] == {"2025-04": 100.0, "2025-06": 100.0}
    assert s["last_order_date"] == "2025-06-03"


def test_sales_stats_empty_input():
    stats = compute_sales_stats([])
    assert stats["total_revenue"] == 0
    assert stats["invoice_count"] == 0
    assert stats["average_order_value"] == 0
    assert stats["last_order_date"] is None


# ---------------------------------------------------------------------------
# aggregate_products_from_invoices
# ---------------------------------------------------------------------------

def test_produkte_je_artikel_nicht_je_beschreibung():
    rechnungen = [
        _rechnung("1", "paid", "2025-01-10",
                  _pos(10000, 100, description="89 x 67 mm\nHDPE 78 µ"),
                  {"article_id": "a2", "article_name": "Banderole", "quantity": 2000,
                   "price_per_1000": 50, "tax_rate": 19.0}),
        # Wie gespeichert: die Rechnungsposition fuehrt `article_number`.
        _rechnung("2", "paid", "2025-02-10",
                  {**_pos(5000, 120, description="89 x 67 mm, HDPE 78 µ (anders)"),
                   "variant_number": None, "article_number": "1234567"}),
        _rechnung("3", "draft", "2025-03-10", _pos(99999, 999)),
    ]
    produkte = aggregate_products_from_invoices(rechnungen)
    beutel = next(p for p in produkte if p["article_id"] == "a1")
    assert beutel["total_quantity"] == 15000
    assert beutel["total_value"] == 1600.0
    assert beutel["order_count"] == 2
    assert beutel["average_price_per_1000"] == round(1600 / 15000 * 1000, 2)
    assert beutel["variant_number"] == "1234567"
    assert beutel["last_ordered"] == "2025-02-10"
    assert len(produkte) == 2 and produkte[0]["article_id"] == "a1"


def test_klischee_ist_kein_artikelumsatz():
    rechnungen = [_rechnung("1", "paid", "2025-01-10",
                            _pos(10000, 100, cliche_costs=80, color_count="1"),
                            transport_costs=40)]
    produkte = aggregate_products_from_invoices(rechnungen)
    assert produkte[0]["total_value"] == 1000.0


# ---------------------------------------------------------------------------
# build_documents_timeline
# ---------------------------------------------------------------------------

def test_zeitachse_mit_echten_betraegen_neueste_zuerst():
    invoices = [_rechnung("i1", "paid", "2025-01-01", _pos(10000, 100), invoice_number="AR-1")]
    credit_notes = [{"id": "c1", "credit_note_number": "GS-1", "status": "draft",
                     "credit_date": datetime(2025, 3, 1), "items": [_pos(1000, 100)]}]
    packing_lists = [{"id": "p1", "packing_list_number": "PKL-1",
                      "created_at": "2025-02-01T00:00:00Z"}]
    timeline = build_documents_timeline(invoices, credit_notes, packing_lists)
    # Datum als Text und als datetime gemischt - frueher ein TypeError.
    assert [d["type"] for d in timeline] == ["credit_note", "packing_list", "invoice"]
    assert timeline[0]["amount"] == -119.0       # Gutschrift brutto, negativ
    assert timeline[2]["amount"] == 1190.0       # Rechnung brutto aus den Positionen
    assert timeline[2]["date"].startswith("2025-01-01")


def test_zeitachse_ohne_buchhaltungsrecht_ohne_betrag():
    timeline = build_documents_timeline(
        [_rechnung("i1", "paid", "2025-01-01", _pos(10000, 100))], [], [],
        mit_betraegen=False)
    assert timeline[0]["amount"] is None
