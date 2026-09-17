"""
Ein Rechnungsbetrag, eine Rechnung (AUDIT.md #17).

``Invoice.gross_total`` summierte schlicht ``item.gross_amount`` - also
**ohne** Klischeekosten, **ohne** den Steuerfall des Kunden, ungerundet und
mit dem Positions-Steuersatz. PDF, ZUGFeRD-XML, Rechnungsliste und DATEV
benutzen dagegen seit 2026-08-12 ``utils.tax.document_totals``.

Beide Zahlen standen nebeneinander im selben System. Bei einem steuerfreien
EU-Kunden mit 1.000 EUR netto und 200 EUR Klischee:

===========================  ============
PDF / XML / DATEV            1.200,00 EUR
`payment-info.gross_total`   1.190,00 EUR
===========================  ============

Der Kunde bekommt eine Rechnung ueber 1.200 EUR, das System erwartet 1.190 -
also 10 EUR ewige Restforderung, ein Skonto auf falscher Grundlage, und eine
Gutschrift, die 19 % auf eine steuerfreie Position rechnet.

**Warum es ein eigener Helfer sein muss und keine Property.** Der Steuerfall
haengt am **Kunden** (``is_vat_free`` plus Land der Rechnungsanschrift,
CLAUDE.md 5.6). Ein Pydantic-Modell kennt ihn nicht; ``Invoice.gross_total``
koennte ihn gar nicht beruecksichtigen, ohne die Datenbank zu befragen. Der
Helfer laedt den Kunden und die Klischee-Faktoren und reicht beides an
``document_totals`` weiter.
"""
from __future__ import annotations

from utils.tax import document_totals


async def invoice_totals(db, invoice: dict) -> tuple:
    """``(netto, steuer, brutto, gruppen)`` eines Belegs - die einzige Wahrheit.

    ``invoice`` ist das rohe Dokument aus der Datenbank (oder ein
    ``Invoice.dict()``). Der Kunde wird nachgeladen, weil der Steuerfall an ihm
    haengt; ohne ihn faellt ``document_totals`` auf den Regelsatz zurueck - was
    fuer einen Beleg **ohne** Kunden auch richtig ist.
    """
    from .pricing import load_cliche_multipliers

    kunde = None
    kunden_id = invoice.get("customer_id")
    if kunden_id:
        kunde = await db.customers.find_one({"id": kunden_id}, {"_id": 0})

    return document_totals(
        invoice.get("items") or [], kunde, await load_cliche_multipliers(db),
        transport_costs=invoice.get("transport_costs"),
    )


async def invoice_gross(db, invoice: dict) -> float:
    """Nur der Bruttobetrag - der mit Abstand haeufigste Fall."""
    _netto, _steuer, brutto, _gruppen = await invoice_totals(db, invoice)
    return brutto


#: Nur die Felder, an denen der Steuerfall haengt (``utils.tax.resolve_tax_case``).
STEUER_FELDER = {"_id": 0, "id": 1, "is_vat_free": 1, "country_code": 1,
                 "country": 1, "billing_address": 1}


async def steuer_kunde(db, kunden_id) -> dict | None:
    """Der Kunde eines Belegs, auf die steuerlich relevanten Felder reduziert.

    Fuer ``recalculate_totals(..., customer=...)`` in Angebot und
    Auftragsbestaetigung. ``None`` heisst „kein Kundenbezug" - dann bleibt es
    beim Regelsatz.
    """
    if not kunden_id or not isinstance(kunden_id, str):
        return None
    return await db.customers.find_one({"id": kunden_id}, STEUER_FELDER)


async def steuer_kunden(db, kunden_ids) -> dict:
    """Dasselbe fuer eine Liste von Belegen: ``{kunden_id: kunde}``.

    Listen-Endpunkte rechnen die Summen je Beleg neu. Ein Kundenzugriff je
    Beleg waere N+1 - dieselbe Ueberlegung wie bei
    ``load_cliche_multipliers`` (CLAUDE.md 5.4).
    """
    ids = sorted({i for i in kunden_ids if i and isinstance(i, str)})
    if not ids:
        return {}
    treffer = await db.customers.find(
        {"id": {"$in": ids}}, STEUER_FELDER).to_list(len(ids))
    return {k["id"]: k for k in treffer}


def steuersatz(kunde: dict | None) -> float:
    """Steuersatz eines Kunden als Faktor: ``0.19`` oder ``0.0``.

    Fuer die wenigen Stellen, die ihren Nettobetrag schon anders gebildet haben
    und nur noch die Steuer daraufrechnen. Wo es geht, ist
    ``recalculate_totals(..., customer=...)`` die bessere Wahl - die rechnet
    auch den Nettobetrag mit derselben Regel.
    """
    from utils.tax import resolve_tax_case

    return resolve_tax_case(19.0, kunde).rate / 100
