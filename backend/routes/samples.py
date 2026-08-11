"""
Muster-Routes (Musterlager) für das ERP-System

Musterartikel werden unter Stammdaten → Muster verwaltet. Gruppierung erfolgt je
Artikel/Variante über den Property-Hash, jede Zu- und Abbuchung landet als
Bewegung in ``sample_movements``.

Zwei Zubuchungs-Wege, beide über ``services/sample_service.py::book_sample_in``:

  * ``/samples/from-incoming``     – aus dem Wareneingang, bevor die Position an
    die Logistik geht. Führt ``sample_quantity`` auf der Bestellposition mit.
  * ``/samples/from-packing-item`` – aus der Packliste, wenn die Ware den
    Wareneingang schon verlassen hat. Zieht direkt von ``quantity_production`` ab.

Achtung Route-Reihenfolge: literale Pfade (``/samples/from-incoming``,
``/samples/from-packing-item``) müssen VOR ``/samples/{sample_id}`` deklariert
werden, sonst verschattet der Platzhalter sie.
"""
from fastapi import APIRouter, HTTPException, Depends
from typing import List
from datetime import datetime, timezone

from models import (
    User, UserRole,
    SampleArticle, SampleArticleUpdate, SampleMovement, SampleMovementCreate,
    SampleFromIncomingCreate, SampleFromPackingItemCreate, SampleMovementType
)
from services.sample_service import book_sample_in, build_dimensions  # noqa: F401
from services.logistics_service import resolve_source_order_item, append_warehouse_note
from .helpers import get_db, get_current_user

router = APIRouter()


# ============================================================================
# HELPERS
# ============================================================================

async def _load_sample(sample_id: str) -> dict:
    db = get_db()
    sample = await db.sample_articles.find_one({"id": sample_id}, {"_id": 0})
    if not sample:
        raise HTTPException(status_code=404, detail="Muster nicht gefunden")
    return sample


# ============================================================================
# BUCHUNG AUS DEM WARENEINGANG
# ============================================================================

@router.post("/samples/from-incoming")
async def create_sample_from_incoming(
    data: SampleFromIncomingCreate,
    current_user: User = Depends(get_current_user)
):
    """Menge einer Wareneingangs-Position als Muster ins Musterlager buchen.

    Die Ist-Menge im Wareneingang bleibt unverändert (Toleranzprüfung soll die
    tatsächlich gelieferte Menge bewerten). Die Mustermenge wird auf der
    Bestellposition als ``sample_quantity`` mitgeführt und erst beim Versand an
    die Logistik abgezogen.
    """
    db = get_db()

    if data.quantity <= 0:
        raise HTTPException(status_code=400, detail="Menge muss größer als 0 sein")

    order = await db.purchase_orders.find_one({"id": data.order_id}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Bestellung nicht gefunden")

    items = order.get("items", [])
    if data.item_index < 0 or data.item_index >= len(items):
        raise HTTPException(status_code=400, detail="Ungültige Positionsnummer")

    item = items[data.item_index]

    if item.get("sent_to_logistics"):
        raise HTTPException(
            status_code=400,
            detail="Position wurde bereits an die Logistik gesendet, Muster nicht mehr buchbar."
        )

    received = item.get("received_quantity") or 0
    already = item.get("sample_quantity") or 0
    available = received - already
    if received <= 0:
        raise HTTPException(status_code=400, detail="Für diese Position ist noch keine Ist-Menge erfasst.")
    if data.quantity > available:
        raise HTTPException(
            status_code=400,
            detail=f"Nur noch {available} Stk. für Muster verfügbar."
        )

    now = datetime.now(timezone.utc)

    result = await book_sample_in(
        db,
        spec=item,
        quantity=data.quantity,
        current_user=current_user,
        location=data.location,
        note=data.note,
        customer_id=order.get("customer_id"),
        customer_name=order.get("customer_name"),
        supplier_id=item.get("supplier_id") or order.get("supplier_id"),
        supplier_name=item.get("supplier_name") or order.get("supplier_name"),
        source_order_id=order.get("id"),
        source_order_number=order.get("order_number"),
        source_item_index=data.item_index,
        now=now,
    )

    # Mustermenge auf der Bestellposition mitführen (Abzug beim Logistik-Versand)
    await db.purchase_orders.update_one(
        {"id": data.order_id},
        {
            "$inc": {f"items.{data.item_index}.sample_quantity": data.quantity},
            "$set": {"updated_at": now.isoformat()},
        }
    )

    return {
        "sample_id": result["sample_id"],
        "quantity": result["quantity"],
        "created": result["created"],
        "message": f"{data.quantity} Stk. als Muster gebucht",
    }


@router.post("/samples/from-packing-item")
async def create_sample_from_packing_item(
    data: SampleFromPackingItemCreate,
    current_user: User = Depends(get_current_user)
):
    """Menge einer Packlisten-Position als Muster ins Musterlager buchen.

    Gegenstück zu `/samples/from-incoming` für Ware, die den Wareneingang schon
    verlassen hat. Die Mustermenge wird direkt von `quantity_production`
    abgezogen — anders als im Wareneingang gibt es keinen späteren Abzugspunkt,
    an dem eine mitgeführte `sample_quantity` noch wirken könnte.

    Die Spezifikation (Material, Druck, `template_values`) kommt aus der
    **Bestellposition**: Das Packing-Item trägt sie nicht, und ohne sie fielen
    alle Muster eines Artikels über den Property-Hash in denselben Topf.
    """
    db = get_db()

    if data.quantity <= 0:
        raise HTTPException(status_code=400, detail="Menge muss größer als 0 sein")

    item = await db.packing_items.find_one({"id": data.packing_item_id}, {"_id": 0})
    if not item:
        raise HTTPException(status_code=404, detail="Packlisten-Position nicht gefunden")

    if item.get("status") != "offen":
        raise HTTPException(
            status_code=400,
            detail="Nur offene Positionen können als Muster gebucht werden.",
        )

    available = int(item.get("quantity_production") or 0)
    if available <= 0:
        raise HTTPException(status_code=400, detail="Diese Position hat keine offene Menge mehr.")
    if data.quantity > available:
        raise HTTPException(
            status_code=400,
            detail=f"Nur noch {available} Stk. in dieser Position verfügbar.",
        )

    order, order_item, item_index = await resolve_source_order_item(db, item)
    if order_item is None:
        raise HTTPException(
            status_code=400,
            detail=(
                "Zu dieser Position lässt sich keine Bestellposition auflösen — "
                "ohne sie fehlt die Spezifikation (Material, Druck), über die Muster "
                "gruppiert werden. Muster bitte im Wareneingang buchen."
            ),
        )

    now = datetime.now(timezone.utc)
    user_label = current_user.email or current_user.id

    result = await book_sample_in(
        db,
        spec=order_item,
        quantity=data.quantity,
        current_user=current_user,
        location=data.location,
        note=data.note,
        customer_id=order.get("customer_id"),
        customer_name=order.get("customer_name"),
        supplier_id=order_item.get("supplier_id") or order.get("supplier_id"),
        supplier_name=order_item.get("supplier_name") or order.get("supplier_name"),
        source_order_id=order.get("id"),
        source_order_number=order.get("order_number"),
        source_item_index=item_index,
        now=now,
    )

    # `quantity_packed` MUSS mitsinken: die Ware verlässt die Position physisch.
    # Ohne das stand in der Packliste z. B. "9900/9800" (verpackt > Gesamtmenge),
    # und `send-to-warehouse` hätte die Position wegen `packed > production`
    # weder als vollständig noch als teilverpackt erkannt.
    remaining = available - data.quantity
    packed_after = max(0, int(item.get("quantity_packed") or 0) - data.quantity)
    await db.packing_items.update_one(
        {"id": item["id"]},
        {"$set": {
            "quantity_production": remaining,
            "quantity_packed": packed_after,
            "updated_at": now,
        }},
    )
    await append_warehouse_note(
        db,
        item["id"],
        item.get("warehouse_notes"),
        f"[{now.strftime('%d.%m.%Y %H:%M UTC')}] {data.quantity} Stk. als Muster "
        f"ins Musterlager gebucht durch {user_label}",
        now,
    )

    message = f"{data.quantity} Stk. als Muster gebucht"
    if remaining == 0:
        message += " – die Position hat keine offene Menge mehr"
    else:
        message += f", {remaining} Stk. bleiben in der Packliste"

    return {
        "sample_id": result["sample_id"],
        "quantity": result["quantity"],
        "created": result["created"],
        "remaining_quantity": remaining,
        "message": message,
    }


# ============================================================================
# MUSTERLAGER CRUD
# ============================================================================

@router.get("/samples", response_model=List[SampleArticle])
async def get_samples(current_user: User = Depends(get_current_user)):
    """Alle Musterartikel. Filterung/Suche passiert im Frontend."""
    db = get_db()
    samples = await db.sample_articles.find({}, {"_id": 0}).sort("updated_at", -1).limit(1000).to_list(1000)
    return [SampleArticle(**s) for s in samples]


@router.get("/samples/{sample_id}", response_model=SampleArticle)
async def get_sample(sample_id: str, current_user: User = Depends(get_current_user)):
    """Einzelnen Musterartikel laden"""
    sample = await _load_sample(sample_id)
    return SampleArticle(**sample)


@router.patch("/samples/{sample_id}", response_model=SampleArticle)
async def update_sample(
    sample_id: str,
    update_data: SampleArticleUpdate,
    current_user: User = Depends(get_current_user)
):
    """Lagerplatz und Notiz eines Musterartikels pflegen"""
    db = get_db()
    await _load_sample(sample_id)

    update_fields = {k: v for k, v in update_data.dict(exclude_unset=True).items()}
    update_fields["updated_at"] = datetime.now(timezone.utc)
    await db.sample_articles.update_one({"id": sample_id}, {"$set": update_fields})

    sample = await db.sample_articles.find_one({"id": sample_id}, {"_id": 0})
    return SampleArticle(**sample)


@router.delete("/samples/{sample_id}")
async def delete_sample(sample_id: str, current_user: User = Depends(get_current_user)):
    """Musterartikel samt Bewegungshistorie löschen (nur Admin)"""
    db = get_db()
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")

    result = await db.sample_articles.delete_one({"id": sample_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Muster nicht gefunden")

    await db.sample_movements.delete_many({"sample_id": sample_id})
    return {"message": "Muster gelöscht"}


# ============================================================================
# BEWEGUNGEN
# ============================================================================

@router.get("/samples/{sample_id}/movements", response_model=List[SampleMovement])
async def get_sample_movements(sample_id: str, current_user: User = Depends(get_current_user)):
    """Bewegungshistorie eines Musterartikels"""
    db = get_db()
    movements = await db.sample_movements.find(
        {"sample_id": sample_id}, {"_id": 0}
    ).sort("created_at", -1).limit(500).to_list(500)
    return [SampleMovement(**m) for m in movements]


@router.post("/samples/{sample_id}/movements", response_model=SampleMovement)
async def create_sample_movement(
    sample_id: str,
    movement_data: SampleMovementCreate,
    current_user: User = Depends(get_current_user)
):
    """Muster entnehmen, zubuchen oder den Bestand korrigieren.

    ``correction`` setzt den Bestand auf den übergebenen Wert, ``in``/``out``
    verrechnen relativ.
    """
    db = get_db()
    sample = await _load_sample(sample_id)

    if movement_data.quantity < 0:
        raise HTTPException(status_code=400, detail="Menge darf nicht negativ sein")
    if movement_data.movement_type != SampleMovementType.CORRECTION and movement_data.quantity <= 0:
        raise HTTPException(status_code=400, detail="Menge muss größer als 0 sein")

    current_quantity = sample.get("quantity") or 0

    if movement_data.movement_type == SampleMovementType.OUT:
        if movement_data.quantity > current_quantity:
            raise HTTPException(
                status_code=400,
                detail=f"Nur {current_quantity} Stk. im Musterbestand verfügbar."
            )
        new_quantity = current_quantity - movement_data.quantity
    elif movement_data.movement_type == SampleMovementType.IN:
        new_quantity = current_quantity + movement_data.quantity
    else:
        new_quantity = movement_data.quantity

    customer_name = movement_data.customer_name
    if movement_data.customer_id and not customer_name:
        customer = await db.customers.find_one(
            {"id": movement_data.customer_id},
            {"_id": 0, "company": 1, "first_name": 1, "last_name": 1}
        )
        if customer:
            customer_name = customer.get("company") or (
                f"{customer.get('first_name', '')} {customer.get('last_name', '')}".strip()
            )

    now = datetime.now(timezone.utc)
    movement = SampleMovement(
        sample_id=sample_id,
        movement_type=movement_data.movement_type,
        quantity=movement_data.quantity,
        quantity_after=new_quantity,
        customer_id=movement_data.customer_id,
        customer_name=customer_name,
        note=movement_data.note,
        created_by=current_user.id,
        created_by_email=current_user.email,
        created_at=now,
    )
    await db.sample_movements.insert_one(movement.dict())

    await db.sample_articles.update_one(
        {"id": sample_id},
        {"$set": {"quantity": new_quantity, "updated_at": now}}
    )

    return movement
