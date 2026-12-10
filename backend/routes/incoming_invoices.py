"""
Eingangsrechnungen (`/incoming-invoices…`): Datei-Upload mit Kopfdaten fuer
die Kreditorenbuchung und Positionen aus den Bestellungen.

Bis 2026-12-10 Teil von `routes/invoices.py`. Der Router haengt am
Modul-Waechter `accounting` (`main_router.py`, CLAUDE.md 5.8).
"""
import uuid
import os

from fastapi import APIRouter, HTTPException, Depends, Response
from fastapi import UploadFile, File, Form, Body
from fastapi.responses import FileResponse
from datetime import datetime, timezone

from models import User
from utils.uploads import (
    INCOMING_INVOICE_DIR, datei_entfernen, lese_begrenzt, pfad_im_verzeichnis, pruefe_upload,
)
from .helpers import (
    as_ids,
    get_db, get_current_user,
    load_cliche_multipliers,
    mit_namen,
    STANDARD_LISTE, such_filter, uebersicht, uebersicht_filter,
)
from utils.pricing import calculate_item_cliche, resolve_cliche_multiplier

router = APIRouter()


# ============================================================================
# EINGANGSRECHNUNGEN (Incoming Invoices) - Simple file upload + metadata
# ============================================================================

os.makedirs(INCOMING_INVOICE_DIR, exist_ok=True)

#: Kopffelder der Eingangsrechnung, die für die Kreditorenbuchung im
#: DATEV-Export gebraucht werden. Ohne sie taucht die Rechnung dort mit
#: Warnung auf, statt falsch gebucht zu werden.
INCOMING_BOOKING_FIELDS = (
    "invoice_date",              # Belegdatum (Rechnungsdatum des Lieferanten)
    "due_date",
    "supplier_invoice_number",   # Belegfeld 1
    "supplier_id",
    "tax_rate",
    "net_amount",
    "gross_amount",
)


def _clean_booking_fields(source: dict) -> dict:
    """Kopffelder normalisieren: leere Eingaben werden zu ``None``, Zahlen zu Zahlen."""
    result = {}
    for key in INCOMING_BOOKING_FIELDS:
        if key not in source:
            continue
        value = source.get(key)
        if value in ("", None):
            result[key] = None
            continue
        if key in ("tax_rate", "net_amount", "gross_amount"):
            try:
                result[key] = round(float(value), 2)
            except (TypeError, ValueError):
                result[key] = None
        else:
            result[key] = str(value)
    return result


async def _resolve_incoming_supplier(db, doc: dict, order_ids: list) -> None:
    """Lieferant setzen (in-place): explizit gewählt oder aus der Bestellung.

    Der Name wird mitgeschrieben, damit die Anzeige ohne zweite Abfrage
    auskommt; gebucht wird über die ID.
    """
    supplier_id = doc.get("supplier_id")
    if not supplier_id and order_ids:
        order = await db.purchase_orders.find_one(
            {"id": {"$in": order_ids}, "supplier_id": {"$ne": None}},
            {"_id": 0, "supplier_id": 1},
        )
        supplier_id = (order or {}).get("supplier_id")
        doc["supplier_id"] = supplier_id
    if supplier_id:
        supplier = await db.suppliers.find_one({"id": supplier_id}, {"_id": 0, "name": 1})
        doc["supplier_name"] = (supplier or {}).get("name")
    else:
        doc["supplier_name"] = None


@router.post("/incoming-invoices")
async def create_incoming_invoice(
    file: UploadFile = File(...),
    purchase_order_ids: str = Form(""),
    notes: str = Form(""),
    invoice_date: str = Form(""),
    due_date: str = Form(""),
    supplier_invoice_number: str = Form(""),
    supplier_id: str = Form(""),
    tax_rate: str = Form(""),
    net_amount: str = Form(""),
    gross_amount: str = Form(""),
    current_user: User = Depends(get_current_user),
):
    """Upload an incoming invoice file with optional metadata."""
    db = get_db()

    invoice_id = str(uuid.uuid4())
    # Blockweise und mit Abbruch (AUDIT.md #91) - nicht erst alles lesen.
    content = await lese_begrenzt(file, file.filename or "Datei")
    # Endung, Groesse und Inhaltstyp pruefen (AUDIT.md #8). Vorher landete
    # jede Datei unter jeder Endung auf der Platte, und `file.content_type`
    # aus dem Request wurde als Typ gespeichert - das Frontend machte daraus
    # einen Blob im eigenen Origin.
    ext, content_type = pruefe_upload(file.filename, content, vorgabe_endung=".pdf")
    safe_name = f"{invoice_id}{ext}"
    file_path = os.path.join(INCOMING_INVOICE_DIR, safe_name)

    with open(file_path, "wb") as f:
        f.write(content)

    # Parse comma-separated order ids
    order_ids = [oid.strip() for oid in purchase_order_ids.split(",") if oid.strip()] if purchase_order_ids else []

    # Look up order numbers for display
    order_refs = []
    if order_ids:
        orders = await db.purchase_orders.find(
            {"id": {"$in": order_ids}}, {"_id": 0, "id": 1, "order_number": 1, "supplier_name": 1}
        ).to_list(100)
        order_refs = [{"id": o["id"], "order_number": o.get("order_number", ""), "supplier_name": o.get("supplier_name", "")} for o in orders]

    doc = {
        "id": invoice_id,
        "filename": file.filename,
        "file_path": file_path,
        # Aus der Endung abgeleitet, nicht aus dem Request (AUDIT.md #8).
        "file_type": content_type,
        "purchase_order_ids": order_ids,
        "purchase_order_refs": order_refs,
        "positions": [],
        "notes": notes or None,
        "is_paid": False,
        # Die ID, nicht die Adresse (AUDIT.md #35).
        "uploaded_by": current_user.id,
        "created_at": datetime.now(timezone.utc),
        "updated_at": None,
        **_clean_booking_fields({
            "invoice_date": invoice_date, "due_date": due_date,
            "supplier_invoice_number": supplier_invoice_number, "supplier_id": supplier_id,
            "tax_rate": tax_rate, "net_amount": net_amount, "gross_amount": gross_amount,
        }),
    }
    await _resolve_incoming_supplier(db, doc, order_ids)
    await db.incoming_invoices.insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.get("/incoming-invoices")
async def get_incoming_invoices(antwort: Response, q: str = "",
                                skip: int = 0, limit: int = STANDARD_LISTE,
                                current_user: User = Depends(get_current_user)):
    """Eingangsrechnungen - Kappung siehe `helpers/listen` (AUDIT.md #41).

    **Kein `?jahr=`**: die Nummer ist die des *Lieferanten* und folgt keinem
    eigenen Nummernkreis - ein `-2026-` steht dort nicht zuverlaessig.
    """
    db = get_db()
    items = await uebersicht(db, "incoming_invoices", uebersicht_filter(
        such_filter(q, ("invoice_number", "supplier_name")),
    ), antwort=antwort, skip=skip, limit=limit)
    # `uploaded_by` ist seit AUDIT.md #35 die Nutzer-ID; den Namen legt
    # `mit_namen` als `uploaded_by_name` daneben - ein Zugriff fuer alle
    # Zeilen, nicht einer je Rechnung.
    return await mit_namen(db, items)


@router.put("/incoming-invoices/{invoice_id}")
async def update_incoming_invoice(
    invoice_id: str,
    data: dict = Body(...),
    current_user: User = Depends(get_current_user),
):
    """Update metadata (notes, purchase_order_ids, is_paid)."""
    db = get_db()
    invoice = await db.incoming_invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Eingangsrechnung nicht gefunden")

    update = {"updated_at": datetime.now(timezone.utc).isoformat()}

    if "notes" in data:
        update["notes"] = data["notes"] or None
    if "is_paid" in data:
        update["is_paid"] = bool(data["is_paid"])
    if "purchase_order_ids" in data:
        order_ids = as_ids(data["purchase_order_ids"], "purchase_order_ids")
        update["purchase_order_ids"] = order_ids
        # Refresh order refs
        if order_ids:
            orders = await db.purchase_orders.find(
                {"id": {"$in": order_ids}}, {"_id": 0, "id": 1, "order_number": 1, "supplier_name": 1}
            ).to_list(100)
            update["purchase_order_refs"] = [{"id": o["id"], "order_number": o.get("order_number", ""), "supplier_name": o.get("supplier_name", "")} for o in orders]
        else:
            update["purchase_order_refs"] = []

    booking_fields = _clean_booking_fields(data)
    if booking_fields:
        update.update(booking_fields)
        merged = {**invoice, **update}
        await _resolve_incoming_supplier(
            db, merged, update.get("purchase_order_ids", invoice.get("purchase_order_ids") or []),
        )
        update["supplier_id"] = merged.get("supplier_id")
        update["supplier_name"] = merged.get("supplier_name")

    await db.incoming_invoices.update_one({"id": invoice_id}, {"$set": update})
    updated = await db.incoming_invoices.find_one({"id": invoice_id}, {"_id": 0})
    return updated


@router.put("/incoming-invoices/{invoice_id}/toggle-paid")
async def toggle_incoming_invoice_paid(invoice_id: str, current_user: User = Depends(get_current_user)):
    """Toggle paid status."""
    db = get_db()
    invoice = await db.incoming_invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Eingangsrechnung nicht gefunden")

    new_paid = not invoice.get("is_paid", False)
    await db.incoming_invoices.update_one(
        {"id": invoice_id},
        {"$set": {"is_paid": new_paid, "updated_at": datetime.now(timezone.utc).isoformat()}}
    )
    return {"success": True, "is_paid": new_paid}


@router.delete("/incoming-invoices/{invoice_id}")
async def delete_incoming_invoice(invoice_id: str, current_user: User = Depends(get_current_user)):
    """Delete an incoming invoice and its file."""
    db = get_db()
    invoice = await db.incoming_invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Eingangsrechnung nicht gefunden")

    # Remove file
    datei_entfernen(invoice.get("file_path"), INCOMING_INVOICE_DIR)

    await db.incoming_invoices.delete_one({"id": invoice_id})
    return {"success": True}


@router.get("/incoming-invoices/{invoice_id}/download")
async def download_incoming_invoice(invoice_id: str, current_user: User = Depends(get_current_user)):
    """Download the invoice file."""
    db = get_db()
    invoice = await db.incoming_invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Eingangsrechnung nicht gefunden")

    # Nur aus der Ablage (AUDIT.md #110) - der Pfad kommt aus der Datenbank.
    file_path = pfad_im_verzeichnis(invoice.get("file_path"), INCOMING_INVOICE_DIR)
    if not file_path or not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail="Datei nicht gefunden")

    return FileResponse(
        path=file_path,
        filename=invoice.get("filename", "invoice"),
        media_type=invoice.get("file_type", "application/octet-stream"),
    )


# ============================================================================
# EINGANGSRECHNUNGEN - Positionen
# ============================================================================

@router.get("/incoming-invoices/prefill-from-orders")
async def prefill_positions_from_orders(
    order_ids: str,
    current_user: User = Depends(get_current_user),
):
    """Positionen aus Bestellungen laden, um Rechnungspositionen vorzubefüllen."""
    db = get_db()
    ids = [oid.strip() for oid in order_ids.split(",") if oid.strip()]
    if not ids:
        return []

    orders = await db.purchase_orders.find({"id": {"$in": ids}}, {"_id": 0}).to_list(100)
    multipliers = await load_cliche_multipliers(db)
    positions = []
    for order in orders:
        for idx, item in enumerate(order.get("items", [])):
            qty = item.get("received_quantity") or item.get("quantity", 0)
            p1000 = item.get("purchase_price_per_1000") or item.get("price_per_1000") or 0
            total = round((qty / 1000) * p1000, 2) if qty and p1000 else 0
            positions.append({
                "id": str(uuid.uuid4()),
                "article_name": item.get("article_name", ""),
                "variant_number": item.get("variant_number") or "",
                "quantity": qty,
                "price_per_1000": p1000,
                "total_price": total,
                # Effektive Klischeekosten der Bestellposition (Grundbetrag ×
                # Faktor der Farbanzahl) — auf der Rechnungsposition steht damit
                # der Betrag, nicht mehr der Grundbetrag je Klischee.
                "cliche_costs": calculate_item_cliche(item, multipliers),
                "cliche_factor": resolve_cliche_multiplier(item.get("color_count"), multipliers),
                "matched_order_id": order["id"],
                "matched_item_index": idx,
                "order_number": order.get("order_number", ""),
            })
    return positions


@router.put("/incoming-invoices/{invoice_id}/positions")
async def save_incoming_invoice_positions(
    invoice_id: str,
    data: dict = Body(...),
    current_user: User = Depends(get_current_user),
):
    """Rechnungspositionen für Eingangsrechnung speichern."""
    db = get_db()
    invoice = await db.incoming_invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Eingangsrechnung nicht gefunden")

    positions = data.get("positions", [])
    # Validate and enrich positions
    validated = []
    for idx, pos in enumerate(positions):
        validated.append({
            "id": pos.get("id") or str(uuid.uuid4()),
            "position_number": idx + 1,
            "article_name": pos.get("article_name", ""),
            # Artikelnummer (Variante) und Bestellnummer stehen sichtbar in der
            # Positionstabelle. `prefill-from-orders` liefert beide mit; ohne sie
            # hier fielen sie beim ersten Speichern wieder heraus.
            "variant_number": pos.get("variant_number") or "",
            "order_number": pos.get("order_number") or "",
            "quantity": pos.get("quantity", 0),
            "price_per_unit": pos.get("price_per_unit", 0),
            "price_per_1000": pos.get("price_per_1000", 0),
            "total_price": pos.get("total_price", 0),
            # Klischeekosten der Position (bereits mit dem Farb-Faktor multipliziert,
            # siehe prefill-from-orders); sie zählen zusätzlich zum Warenwert und
            # stecken deshalb NICHT in `total_price`.
            "cliche_costs": pos.get("cliche_costs") or 0,
            "cliche_factor": pos.get("cliche_factor"),
            "matched_order_id": pos.get("matched_order_id"),
            "matched_item_index": pos.get("matched_item_index"),
            "notes": pos.get("notes"),
        })

    await db.incoming_invoices.update_one(
        {"id": invoice_id},
        {"$set": {"positions": validated, "updated_at": datetime.now(timezone.utc).isoformat()}}
    )

    return {"success": True, "positions": validated}
