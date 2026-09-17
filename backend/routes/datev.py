"""DATEV-Export: Buchungsstapel und Debitorenliste.

Belege → Buchungen: die eigentliche Zuordnungslogik. Was das Dateiformat
angeht, siehe ``services/datev_service.py``; Konten und Konfiguration kommen
aus ``routes/helpers/datev.py``.

Gebucht wird **brutto je Steuerfall**: eine Rechnung mit 19 % und 7 % ergibt
zwei Zeilen, weil jeder Steuerfall auf ein eigenes Erlöskonto läuft.
"""
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from models import User
from services import datev_service
from services.datev_service import Booking
from utils.tax import document_totals, tax_hints

from .helpers import (
    ensure_accounts, get_current_user, get_db, load_cliche_multipliers, load_datev_config,
    require_permission,
)

router = APIRouter()

#: Belegarten, die der Export kennt.
DOCUMENT_TYPES = ("invoices", "credit_notes", "incoming_invoices")


def _parse_date(value: str, field: str) -> datetime:
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d")
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail=f"{field} muss ein Datum im Format JJJJ-MM-TT sein")


def _as_datetime(value) -> datetime | None:
    """Datumsfelder liegen mal als datetime, mal als ISO-String vor."""
    if not value:
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def _customer_label(customer: dict | None, fallback: str = "") -> str:
    """Wie `utils.format.kunden_anzeige`, nur nie leer — im Buchungsstapel muss
    an der Stelle etwas stehen."""
    from utils.format import kunden_anzeige

    return kunden_anzeige(customer, fallback) or "Unbekannter Kunde"


def _eu_vat_reference(customer: dict | None, case) -> str:
    """USt-IdNr. für innergemeinschaftliche Lieferungen (DATEV-Feld „EU-Land u. UStID")."""
    if not customer or case.datev_key != "intra_community":
        return ""
    return str(customer.get("vat_id") or "").replace(" ", "")


async def _collect_bookings(db, date_from: datetime, date_to: datetime,
                            types: set, only_new: bool) -> dict:
    """Alle Belege des Zeitraums in Buchungen übersetzen."""
    config = await load_datev_config(db)
    multipliers = await load_cliche_multipliers(db)
    revenue = config["revenue_accounts"]
    expense = config["expense_accounts"]

    bookings: list = []
    warnings: list = []
    skipped: list = []
    # Ende des Tages einschließen: Belege tragen Uhrzeiten.
    upper = date_to + timedelta(days=1)

    customers = {c["id"]: c async for c in db.customers.find({}, {"_id": 0})}
    suppliers = {s["id"]: s async for s in db.suppliers.find({}, {"_id": 0})}

    def in_range(value) -> bool:
        dt = _as_datetime(value)
        return bool(dt and date_from <= dt < upper)

    # ---------------------------------------------------------- Ausgangsrechnungen
    if "invoices" in types:
        async for inv in db.invoices.find({"invoice_type": "outgoing"}, {"_id": 0}):
            if not in_range(inv.get("invoice_date")):
                continue
            if only_new and inv.get("datev_exported_at"):
                continue
            if inv.get("status") == "draft":
                skipped.append(f"{inv.get('invoice_number')}: Entwurf, nicht gebucht")
                continue
            customer = customers.get(inv.get("customer_id"))
            bookings.extend(_bookings_for_document(
                doc=inv, doc_type="invoice", number=inv.get("invoice_number", ""),
                date=_as_datetime(inv.get("invoice_date")),
                due=_as_datetime(inv.get("due_date")),
                partner=customer, partner_label=_customer_label(customer, inv.get("customer_name", "")),
                accounts=revenue, multipliers=multipliers, warnings=warnings,
                # Eine Stornorechnung dreht die Buchung um.
                credit_side=bool(inv.get("is_storno")),
                order_number=inv.get("order_number") or inv.get("order_confirmation_number") or "",
            ))

    # ------------------------------------------------------------------ Gutschriften
    if "credit_notes" in types:
        async for note in db.credit_notes.find({}, {"_id": 0}):
            date = _as_datetime(note.get("credit_date") or note.get("created_at"))
            if not (date and date_from <= date < upper):
                continue
            if only_new and note.get("datev_exported_at"):
                continue
            customer = customers.get(note.get("customer_id"))
            bookings.extend(_bookings_for_document(
                doc=note, doc_type="credit_note", number=note.get("credit_note_number", ""),
                date=date, due=None,
                partner=customer, partner_label=_customer_label(customer),
                accounts=revenue, multipliers=multipliers, warnings=warnings,
                credit_side=True,
                order_number=note.get("original_invoice_number") or "",
            ))

    # ------------------------------------------------------------ Eingangsrechnungen
    if "incoming_invoices" in types:
        async for doc in db.incoming_invoices.find({}, {"_id": 0}):
            date = _as_datetime(doc.get("invoice_date"))
            if not date:
                skipped.append(f"{doc.get('filename')}: kein Rechnungsdatum erfasst")
                continue
            if not (date_from <= date < upper):
                continue
            if only_new and doc.get("datev_exported_at"):
                continue

            supplier = suppliers.get(doc.get("supplier_id"))
            gross = float(doc.get("gross_amount") or 0)
            if not gross:
                skipped.append(f"{doc.get('filename')}: kein Bruttobetrag erfasst")
                continue
            if not supplier:
                skipped.append(f"{doc.get('filename')}: kein Lieferant zugeordnet")
                continue

            rate = float(doc.get("tax_rate") if doc.get("tax_rate") is not None else 19)
            key = f"domestic_{rate:g}".replace(".", "_")
            account = expense.get(key)
            if not account:
                warnings.append(
                    f"{doc.get('supplier_invoice_number') or doc.get('filename')}: "
                    f"kein Wareneingangskonto für {rate:g} % hinterlegt"
                )
                continue
            bookings.append(Booking(
                amount=gross, debit_credit="S", account=account,
                contra_account=str(supplier.get("datev_kreditor_account") or ""),
                document_date=date,
                due_date=_as_datetime(doc.get("due_date")),
                document_field_1=str(doc.get("supplier_invoice_number") or doc.get("filename", ""))[:36],
                booking_text=supplier.get("name", ""),
                tax_rate=rate, document_type="incoming_invoice",
                source_id=doc["id"], source_partner_id=supplier["id"],
            ))

    return {
        "config": config, "bookings": bookings,
        "warnings": warnings, "skipped": skipped,
        "customers": customers, "suppliers": suppliers,
    }


def _bookings_for_document(*, doc, doc_type, number, date, due, partner, partner_label,
                           accounts, multipliers, warnings, credit_side, order_number) -> list:
    """Eine Rechnung/Gutschrift in Buchungen je Steuerfall zerlegen."""
    if not date:
        warnings.append(f"{number}: kein Belegdatum")
        return []

    # Die Fracht wird mitgebucht - sie ist Teil des Umsatzes (CLAUDE.md 5.6b).
    _, _, _, groups = document_totals(doc.get("items") or [], partner, multipliers,
                                      transport_costs=doc.get("transport_costs"))
    for hint in tax_hints(doc.get("items") or [], partner):
        warnings.append(f"{number}: {hint}")

    result = []
    for group in groups:
        gross = round(group.basis + group.tax_amount, 2)
        if not gross:
            continue
        account = accounts.get(group.case.datev_key)
        if not account:
            warnings.append(
                f"{number}: kein Erlöskonto für '{group.case.label}' hinterlegt "
                f"(Schlüssel {group.case.datev_key})"
            )
            continue
        result.append(Booking(
            amount=gross,
            debit_credit="H" if credit_side else "S",
            account="",  # Debitor steht erst nach der Kontenvergabe fest
            contra_account=account,
            document_date=date, due_date=due,
            document_field_1=str(number),
            booking_text=partner_label,
            eu_country_vat_id=_eu_vat_reference(partner, group.case),
            tax_rate=group.case.rate,
            order_number=str(order_number or ""),
            document_type=doc_type,
            source_id=doc.get("id", ""),
            source_partner_id=(partner or {}).get("id", ""),
        ))
    return result


async def _assign_accounts(db, data: dict) -> None:
    """Debitoren- und Kreditorenkonten vergeben und in die Buchungen schreiben.

    Die Konten werden dabei dauerhaft am Kunden/Lieferanten gespeichert
    (``ensure_accounts``) — der Steuerberater führt die offenen Posten je Konto,
    eine wechselnde Nummer wäre wertlos.
    """
    config = data["config"]
    bookings = data["bookings"]

    debitor_ids = [b.source_partner_id for b in bookings
                   if b.document_type in ("invoice", "credit_note") and b.source_partner_id]
    creditor_ids = [b.source_partner_id for b in bookings
                    if b.document_type == "incoming_invoice" and b.source_partner_id]

    debitors = await ensure_accounts(
        db, "customers", "datev_debitor_account",
        int(config.get("debitor_start") or 10000), list(dict.fromkeys(debitor_ids)),
    )
    creditors = await ensure_accounts(
        db, "suppliers", "datev_kreditor_account",
        int(config.get("creditor_start") or 70000), list(dict.fromkeys(creditor_ids)),
    )

    for booking in bookings:
        if booking.document_type == "incoming_invoice":
            if not booking.contra_account:
                booking.contra_account = creditors.get(booking.source_partner_id, "")
            if not booking.contra_account:
                data["warnings"].append(
                    f"{booking.document_field_1}: kein Kreditorenkonto für den Lieferanten"
                )
        elif not booking.account:
            booking.account = debitors.get(booking.source_partner_id, "")
            if not booking.account:
                data["warnings"].append(
                    f"{booking.document_field_1}: kein Debitorenkonto — Kunde nicht gefunden"
                )


async def _prepare(db, date_from: str, date_to: str, types: str, only_new: bool) -> dict:
    frm = _parse_date(date_from, "date_from")
    to = _parse_date(date_to, "date_to")
    if to < frm:
        raise HTTPException(status_code=400, detail="date_to liegt vor date_from")
    if frm.year != to.year:
        # Das Belegdatum im Stapel ist TTMM — das Jahr steht nur im Kopf.
        raise HTTPException(
            status_code=400,
            detail="Der Zeitraum muss innerhalb eines Kalenderjahres liegen "
                   "(das DATEV-Belegdatum trägt kein Jahr).",
        )

    selected = {t.strip() for t in (types or "").split(",") if t.strip()} or set(DOCUMENT_TYPES)
    unknown = selected - set(DOCUMENT_TYPES)
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unbekannte Belegart: {', '.join(sorted(unknown))}")

    data = await _collect_bookings(db, frm, to, selected, only_new)
    await _assign_accounts(db, data)
    data["date_from"], data["date_to"] = frm, to
    return data


@router.get("/datev/preview")
async def datev_preview(
    date_from: str, date_to: str,
    types: str = Query("", description="Kommaliste: invoices,credit_notes,incoming_invoices"),
    only_new: bool = True,
    current_user: User = Depends(get_current_user),
):
    """Was der Export enthalten würde — inklusive Warnungen, vor dem Download."""
    db = get_db()
    data = await _prepare(db, date_from, date_to, types, only_new)
    bookings = data["bookings"]
    return {
        "date_from": data["date_from"].strftime("%Y-%m-%d"),
        "date_to": data["date_to"].strftime("%Y-%m-%d"),
        "config_complete": bool(data["config"].get("consultant_number") and data["config"].get("client_number")),
        "total_amount": round(sum(b.amount for b in bookings), 2),
        "count": len(bookings),
        "warnings": data["warnings"],
        "skipped": data["skipped"],
        "bookings": [
            {
                "document_type": b.document_type,
                "document_number": b.document_field_1,
                "date": b.document_date.strftime("%Y-%m-%d"),
                "amount": b.amount,
                "debit_credit": b.debit_credit,
                "account": b.account,
                "contra_account": b.contra_account,
                "booking_text": b.booking_text,
                "tax_rate": b.tax_rate,
            }
            for b in bookings
        ],
    }


@router.get("/datev/buchungsstapel")
async def datev_buchungsstapel(
    date_from: str, date_to: str,
    types: str = Query(""),
    only_new: bool = True,
    # Der einzige **schreibende** GET mit fachlicher Wirkung (AUDIT.md #10):
    # er setzt `datev_exported_at` und entscheidet damit, welche Belege je
    # wieder in einem Stapel landen. Der Router-Waechter leitet GET auf
    # `can_view_accounting` - zum Lesen richtig, hier zu schwach.
    current_user: User = Depends(require_permission("can_edit_accounting")),
):
    """Buchungsstapel als EXTF-CSV (Windows-1252).

    **Verlangt Schreibrechte in der Buchhaltung**, nicht nur Leserechte: der
    Aufruf markiert die enthaltenen Belege als exportiert.
    """
    db = get_db()
    data = await _prepare(db, date_from, date_to, types, only_new)
    if not data["bookings"]:
        raise HTTPException(status_code=404, detail="Keine Buchungen im gewählten Zeitraum")

    content = datev_service.build_buchungsstapel(
        data["bookings"], data["config"], data["date_from"], data["date_to"],
    )

    # Belege als exportiert markieren — sonst wandern sie in den nächsten Stapel.
    now = datetime.now(timezone.utc).isoformat()
    by_collection = {
        "invoice": "invoices", "credit_note": "credit_notes",
        "incoming_invoice": "incoming_invoices",
    }
    for doc_type, collection in by_collection.items():
        ids = [b.source_id for b in data["bookings"] if b.document_type == doc_type and b.source_id]
        if ids:
            await db[collection].update_many(
                {"id": {"$in": list(set(ids))}}, {"$set": {"datev_exported_at": now}}
            )

    name = f"EXTF_Buchungsstapel_{data['date_from']:%Y%m%d}-{data['date_to']:%Y%m%d}.csv"
    return Response(
        content=content, media_type="text/csv; charset=windows-1252",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get("/datev/debitoren")
async def datev_debitoren(current_user: User = Depends(get_current_user)):
    """Debitorenliste als CSV — Kontonummern werden dabei vergeben."""
    db = get_db()
    config = await load_datev_config(db)
    customers = await db.customers.find(
        {"customer_type": {"$ne": "interessent"}, "is_internal_warehouse": {"$ne": True}}, {"_id": 0}
    ).to_list(10000)
    accounts = await ensure_accounts(
        db, "customers", "datev_debitor_account",
        int(config.get("debitor_start") or 10000), [c["id"] for c in customers],
    )

    rows = []
    for cust in sorted(customers, key=lambda c: accounts.get(c["id"], "")):
        billing = cust.get("billing_address") or {}
        rows.append({
            "Konto": accounts.get(cust["id"], ""),
            "Name": _customer_label(cust),
            "Kundennummer": cust.get("customer_number", ""),
            "Straße": billing.get("street", ""),
            "PLZ": billing.get("postal_code", ""),
            "Ort": billing.get("city", ""),
            "Land": billing.get("country", ""),
            "EU-Land": (str(cust.get("vat_id") or "")[:2] if cust.get("vat_id") else ""),
            "USt-IdNr.": cust.get("vat_id", ""),
            "Zahlungsbedingung": cust.get("payment_terms", ""),
            "E-Mail Rechnung": cust.get("email_invoices", ""),
            "MwSt-frei": "ja" if cust.get("is_vat_free") else "nein",
        })

    name = f"Debitoren_{datetime.now():%Y%m%d}.csv"
    return Response(
        content=datev_service.build_debitor_list(rows),
        media_type="text/csv; charset=windows-1252",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
