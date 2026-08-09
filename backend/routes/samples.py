"""
Muster-Routes (Musterlager) für das ERP-System

Musterartikel werden aus dem Wareneingang gebucht und unter Stammdaten → Muster
verwaltet. Gruppierung erfolgt je Artikel/Variante über den Property-Hash, jede
Zu- und Abbuchung landet als Bewegung in ``sample_movements``.

Achtung Route-Reihenfolge: literale Pfade (``/samples/from-incoming``) müssen VOR
``/samples/{sample_id}`` deklariert werden, sonst verschattet der Platzhalter sie.
"""
from fastapi import APIRouter, HTTPException, Depends
from typing import List
from datetime import datetime, timezone

from models import (
    User, UserRole,
    SampleArticle, SampleArticleUpdate, SampleMovement, SampleMovementCreate,
    SampleFromIncomingCreate, SampleMovementType
)
from .helpers import get_db, get_current_user, generate_variant_property_hash

router = APIRouter()


# ============================================================================
# HELPERS
# ============================================================================

def build_dimensions(item: dict) -> str:
    """Maß-Anzeigestring aufbauen.

    Gleiche Logik wie in ``routes/warehouse.py::get_incoming_items``, damit die
    Darstellung im Musterlager mit dem Wareneingang übereinstimmt.
    """
    width, length = item.get("width"), item.get("length")
    if not width and not length:
        return ""
    dims = f"{width or '-'} x {length or '-'} mm"
    extras = []
    if item.get("header_size"):
        extras.append(f"H {item['header_size']}")
    if item.get("bottom_fold"):
        extras.append(f"BF {item['bottom_fold']}")
    if item.get("bottom_width"):
        extras.append(f"BU {item['bottom_width']}")
    if item.get("side_pocket"):
        extras.append(f"ST {item['side_pocket']}")
    if extras:
        dims += " + " + " + ".join(extras)
    return dims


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

    property_hash = generate_variant_property_hash(item)
    now = datetime.now(timezone.utc)

    existing = await db.sample_articles.find_one(
        {"article_id": item.get("article_id"), "property_hash": property_hash},
        {"_id": 0}
    )

    if existing:
        sample_id = existing["id"]
        new_quantity = (existing.get("quantity") or 0) + data.quantity
        update_fields = {"quantity": new_quantity, "updated_at": now}
        # Lagerplatz nur setzen, wenn noch keiner hinterlegt ist
        if data.location and not existing.get("location"):
            update_fields["location"] = data.location
        await db.sample_articles.update_one({"id": sample_id}, {"$set": update_fields})
    else:
        template_name = None
        if item.get("template_id"):
            template = await db.product_templates.find_one(
                {"id": item["template_id"]}, {"_id": 0, "name": 1}
            )
            if template:
                template_name = template.get("name")

        sample = SampleArticle(
            property_hash=property_hash,
            article_id=item.get("article_id"),
            article_name=item.get("article_name"),
            variant_id=item.get("variant_id"),
            variant_number=item.get("variant_number"),
            quantity=data.quantity,
            width=item.get("width"),
            length=item.get("length"),
            bottom_width=item.get("bottom_width"),
            bottom_fold=item.get("bottom_fold"),
            header_size=item.get("header_size"),
            side_pocket=item.get("side_pocket"),
            folds=item.get("folds"),
            flap=item.get("flap"),
            dimensions=build_dimensions(item),
            material=item.get("material"),
            material_thickness=item.get("material_thickness"),
            compound_materials=item.get("compound_materials") or [],
            print_sides=item.get("print_sides"),
            color_count=item.get("color_count"),
            weight_per_1000=item.get("weight_per_1000"),
            template_id=item.get("template_id"),
            template_version=item.get("template_version"),
            template_values=item.get("template_values") or {},
            template_name=template_name,
            customer_id=order.get("customer_id"),
            customer_name=order.get("customer_name"),
            supplier_id=item.get("supplier_id") or order.get("supplier_id"),
            supplier_name=item.get("supplier_name") or order.get("supplier_name"),
            location=data.location,
            created_by=current_user.id,
            created_at=now,
            updated_at=now,
        )
        await db.sample_articles.insert_one(sample.dict())
        sample_id = sample.id
        new_quantity = sample.quantity

    movement = SampleMovement(
        sample_id=sample_id,
        movement_type=SampleMovementType.IN,
        quantity=data.quantity,
        quantity_after=new_quantity,
        source_order_id=order.get("id"),
        source_order_number=order.get("order_number"),
        source_item_index=data.item_index,
        supplier_id=item.get("supplier_id") or order.get("supplier_id"),
        supplier_name=item.get("supplier_name") or order.get("supplier_name"),
        note=data.note,
        created_by=current_user.id,
        created_by_email=current_user.email,
        created_at=now,
    )
    await db.sample_movements.insert_one(movement.dict())

    # Mustermenge auf der Bestellposition mitführen (Abzug beim Logistik-Versand)
    await db.purchase_orders.update_one(
        {"id": data.order_id},
        {
            "$inc": {f"items.{data.item_index}.sample_quantity": data.quantity},
            "$set": {"updated_at": now.isoformat()},
        }
    )

    return {
        "sample_id": sample_id,
        "quantity": new_quantity,
        "created": not existing,
        "message": f"{data.quantity} Stk. als Muster gebucht",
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
