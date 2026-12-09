"""
Muster-Routes (Musterlager) für das ERP-System

Musterartikel werden unter Stammdaten → Muster verwaltet. Gruppierung erfolgt je
Artikel/Variante über den Property-Hash, jede Zu- und Abbuchung landet als
Bewegung in ``sample_movements``.

Zwei Zubuchungs-Wege, beide über ``services/sample_service.py::book_sample_in``:

  * ``/samples/from-incoming`` – aus dem Wareneingang, bevor die Position an die
    Logistik geht. Bucht sofort und führt ``sample_quantity`` auf der
    Bestellposition mit.
  * ``/samples/from-packing-item`` – aus der Packliste. Bucht **nicht** sofort,
    sondern hinterlegt einen Auftrag (``sample_request`` am Packing-Item). Die
    Ware liegt im Lager und muss erst aus dem Stapel gezogen werden; Menge und
    Musterbestand bewegen sich deshalb erst bei
    ``/samples/packing-request/{id}/confirm`` (Lager → Verpackung).
    ``DELETE /samples/packing-request/{id}`` verwirft den Auftrag.

Wurde für eine Bestellposition schon im Wareneingang ein Muster zurückbehalten,
lehnt die Beauftragung ab — die Menge ist dort bereits abgezogen. Die Packliste
blendet die Aktion dafür aus (``incoming_sample_quantity`` aus der Anreicherung
in ``services/logistics_service.py``).

Achtung Route-Reihenfolge: literale Pfade (``/samples/from-incoming``,
``/samples/from-packing-item``, ``/samples/packing-request/…``) müssen VOR
``/samples/{sample_id}`` deklariert werden, sonst verschattet der Platzhalter sie.
"""
from fastapi import APIRouter, HTTPException, Depends, Response
from typing import List
from datetime import datetime, timezone

from pymongo import ReturnDocument

from models import (
    User, UserRole,
    SampleArticleRead, SampleArticleUpdate,
    SampleMovement, SampleMovementRead, SampleMovementCreate,
    SampleFromIncomingCreate, SampleFromPackingItemCreate, SampleMovementType
)
from services.sample_service import book_sample_in, build_dimensions, fuer_anzeige  # noqa: F401
from services.logistics_service import resolve_source_order_item, append_warehouse_note
from .helpers import get_db, get_current_user, nutzer_label, quelle_der_bestellposition
from .helpers.listen import MAX_LISTE, uebersicht
from .helpers.nutzer import mit_namen

router = APIRouter()


# ============================================================================
# HELPERS
# ============================================================================

def _positionsfeld(index: int, feld: str, vorgabe):
    """`items[index].feld` als Aggregationsausdruck, fehlend = `vorgabe`."""
    return {"$ifNull": [
        {"$getField": {"field": feld, "input": {"$arrayElemAt": ["$items", index]}}},
        vorgabe,
    ]}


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
    feld = f"items.{data.item_index}"

    # Erst die Mustermenge an der Bestellposition festhalten, dann buchen
    # (AUDIT.md #86). Die Bedingung haelt den gelesenen Stand fest - zwei
    # gleichzeitige Buchungen bestanden sonst beide die Pruefung "noch
    # verfuegbar" und zogen zusammen mehr ab, als geliefert war.
    #
    # Die Bedingung laeuft ueber `$expr` und nicht ueber `items.<i>.feld`:
    # ein Filter `items.0.sample_quantity: null` prueft nicht nur das Element
    # an Index 0, sondern auch ein Feld namens "0" in *jedem* Element - das
    # fehlt immer, und `null` passte damit auch dann, wenn an Position 0
    # laengst eine Menge stand.
    geschrieben = await db.purchase_orders.update_one(
        {"id": data.order_id,
         "$expr": {"$and": [
             {"$eq": [_positionsfeld(data.item_index, "sample_quantity", 0),
                      item.get("sample_quantity") or 0]},
             {"$eq": [_positionsfeld(data.item_index, "received_quantity", 0),
                      item.get("received_quantity") or 0]},
             {"$ne": [_positionsfeld(data.item_index, "sent_to_logistics", False), True]},
         ]}},
        {
            "$inc": {f"{feld}.sample_quantity": data.quantity},
            "$set": {"updated_at": now.isoformat()},
        }
    )
    if geschrieben.matched_count == 0:
        raise HTTPException(
            status_code=409,
            detail="Die Position wurde inzwischen geändert (Muster, Ist-Menge oder Logistik). Bitte neu laden.",
        )

    # Kunde der Position - in einer Sammelbestellung der ihrer Quelle (seit
    # 2026-11-26, CLAUDE.md 5.1c), nicht der des Kopfes.
    herkunft = await quelle_der_bestellposition(db, order, item)
    try:
        result = await book_sample_in(
            db,
            spec=item,
            quantity=data.quantity,
            current_user=current_user,
            location=data.location,
            note=data.note,
            customer_id=herkunft["customer_id"],
            customer_name=herkunft["customer_name"],
            supplier_id=item.get("supplier_id") or order.get("supplier_id"),
            supplier_name=item.get("supplier_name") or order.get("supplier_name"),
            source_order_id=order.get("id"),
            source_order_number=order.get("order_number"),
            source_item_index=data.item_index,
            now=now,
        )
    except Exception:
        await db.purchase_orders.update_one(
            {"id": data.order_id}, {"$inc": {f"{feld}.sample_quantity": -data.quantity}})
        raise

    return {
        "sample_id": result["sample_id"],
        "quantity": result["quantity"],
        "created": result["created"],
        "message": f"{data.quantity} Stk. als Muster gebucht",
    }


async def _load_packing_item(packing_item_id: str) -> dict:
    db = get_db()
    item = await db.packing_items.find_one({"id": packing_item_id}, {"_id": 0})
    if not item:
        raise HTTPException(status_code=404, detail="Picklisten-Position nicht gefunden")
    return item


@router.post("/samples/from-packing-item")
async def create_sample_from_packing_item(
    data: SampleFromPackingItemCreate,
    current_user: User = Depends(get_current_user)
):
    """Musterentnahme an einer Packlisten-Position **beauftragen**.

    Anders als `/samples/from-incoming` bucht dieser Aufruf noch nichts: die
    Ware liegt im Lager und muss erst physisch aus dem Stapel gezogen werden.
    Der Auftrag hängt als ``sample_request`` an der Position, ist in
    Lager → Verpackung sichtbar und wird dort über
    ``/samples/packing-request/{id}/confirm`` bestätigt. **Erst dann** sinkt die
    Menge und entsteht der Musterbestand.

    Ein zweiter Aufruf ersetzt einen noch offenen Auftrag (Menge korrigieren),
    statt einen zweiten anzulegen.
    """
    db = get_db()

    if data.quantity <= 0:
        raise HTTPException(status_code=400, detail="Menge muss größer als 0 sein")

    item = await _load_packing_item(data.packing_item_id)

    if item.get("status") != "offen":
        raise HTTPException(
            status_code=400,
            detail="Nur offene Positionen können als Muster beauftragt werden.",
        )

    available = int(item.get("quantity_production") or 0)
    if available <= 0:
        raise HTTPException(status_code=400, detail="Diese Position hat keine offene Menge mehr.")
    if data.quantity > available:
        raise HTTPException(
            status_code=400,
            detail=f"Nur noch {available} Stk. in dieser Position verfügbar.",
        )

    # Ohne Bestellposition fehlt die Spezifikation, über die Muster gruppiert
    # werden — das jetzt prüfen und nicht erst beim Bestätigen scheitern.
    order, order_item, _ = await resolve_source_order_item(db, item)
    if order_item is None:
        raise HTTPException(
            status_code=400,
            detail=(
                "Zu dieser Position lässt sich keine Bestellposition auflösen — "
                "ohne sie fehlt die Spezifikation (Material, Druck), über die Muster "
                "gruppiert werden. Muster bitte im Wareneingang buchen."
            ),
        )

    if int(order_item.get("sample_quantity") or 0) > 0:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Für diese Position wurden im Wareneingang bereits "
                f"{order_item['sample_quantity']} Stk. als Muster zurückbehalten."
            ),
        )

    now = datetime.now(timezone.utc)
    request = {
        "quantity": data.quantity,
        "location": data.location,
        "note": data.note,
        # `requested_by` traegt die ID; das frueher daneben gefuehrte
        # `requested_by_email` faellt weg (AUDIT.md #35).
        "requested_by": current_user.id,
        "requested_at": now,
    }
    await db.packing_items.update_one(
        {"id": item["id"]},
        {"$set": {"sample_request": request, "updated_at": now}},
    )

    return {
        "status": "requested",
        "packing_item_id": item["id"],
        "quantity": data.quantity,
        "message": (
            f"{data.quantity} Stk. zur Musterentnahme beauftragt – "
            "Lager/Kommissionierung bestätigt die Entnahme"
        ),
    }


@router.post("/samples/packing-request/{packing_item_id}/confirm")
async def confirm_packing_sample_request(
    packing_item_id: str,
    current_user: User = Depends(get_current_user)
):
    """Bestätigen, dass die Muster aus der Position gezogen wurden.

    Jetzt erst passiert alles auf einmal: Buchung ins Musterlager, Abzug von
    ``quantity_production`` und der Eintrag in den Lagernotizen. So sind
    Musterbestand und Packlisten-Menge nie doppelt gezählt.

    Bewusst **ohne** Statusprüfung: Der Auftrag entsteht in der Packliste
    (`offen`) und wird typischerweise erst in der Verpackung (`in_verpackung`)
    erledigt.
    """
    db = get_db()
    item = await _load_packing_item(packing_item_id)

    request = item.get("sample_request")
    if not request:
        raise HTTPException(status_code=400, detail="Für diese Position ist keine Musterentnahme beauftragt.")

    quantity = int(request.get("quantity") or 0)
    available = int(item.get("quantity_production") or 0)
    if quantity <= 0:
        raise HTTPException(status_code=400, detail="Der Musterauftrag hat keine Menge.")
    if quantity > available:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Der Auftrag lautet auf {quantity} Stk., die Position führt aber nur "
                f"noch {available} Stk. Bitte den Auftrag anpassen."
            ),
        )

    order, order_item, item_index = await resolve_source_order_item(db, item)
    if order_item is None:
        raise HTTPException(
            status_code=400,
            detail=(
                "Zu dieser Position lässt sich keine Bestellposition auflösen — "
                "ohne sie fehlt die Spezifikation, über die Muster gruppiert werden."
            ),
        )

    now = datetime.now(timezone.utc)
    user_label = nutzer_label(current_user)

    # **Erst die Position belasten, dann buchen** (AUDIT.md #86). Vorher lief
    # es andersherum, und die Position wurde danach absolut geschrieben
    # (`quantity_production = gelesen - Muster`). Zwei Bestaetigungen zugleich
    # - zwei Lagermitarbeiter, ein Doppelklick - buchten das Muster zweimal;
    # ein paralleler Split (`$inc`) wurde vom absoluten `$set` weggewischt.
    #
    # Die Bedingung haelt den Auftrag fest, der gelesen wurde: ist er
    # inzwischen bestaetigt, verworfen oder durch einen neuen ersetzt, greift
    # sie nicht. `quantity_packed` sinkt mit, aber nie unter 0 - deshalb ein
    # Pipeline-Update statt `$inc`.
    # `quantity_packed` MUSS mitsinken: die Ware verlässt die Position physisch.
    # Ohne das stand in der Packliste z. B. "9900/9800" (verpackt > Gesamtmenge),
    # und `send-to-warehouse` hätte die Position wegen `packed > production`
    # weder als vollständig noch als teilverpackt erkannt.
    vorher = await db.packing_items.find_one_and_update(
        {"id": item["id"],
         "sample_request.quantity": request.get("quantity"),
         "sample_request.requested_at": request.get("requested_at"),
         "quantity_production": {"$gte": quantity}},
        [{"$set": {
            "quantity_production": {"$subtract": ["$quantity_production", quantity]},
            "quantity_packed": {"$max": [0, {"$subtract": [
                {"$ifNull": ["$quantity_packed", 0]}, quantity]}]},
            "sample_request": None,
            "updated_at": now,
        }}],
        projection={"_id": 0, "quantity_production": 1, "quantity_packed": 1},
        return_document=ReturnDocument.BEFORE,
    )
    if vorher is None:
        raise HTTPException(
            status_code=409,
            detail=("Der Musterauftrag wurde inzwischen bestätigt, verworfen oder geändert, "
                    "oder die Menge der Position hat sich bewegt. Bitte neu laden."),
        )
    remaining = int(vorher.get("quantity_production") or 0) - quantity
    packed_vorher = int(vorher.get("quantity_packed") or 0)
    packed_abzug = packed_vorher - max(0, packed_vorher - quantity)

    try:
        result = await book_sample_in(
            db,
            spec=order_item,
            quantity=quantity,
            current_user=current_user,
            location=request.get("location"),
            note=request.get("note"),
            # Der Kunde der Verpackungsposition - seit 2026-11-26 auch in einer
            # Sammelbestellung der richtige (CLAUDE.md 5.1c); der Bestellkopf
            # traegt dort den der ersten Quelle.
            customer_id=vorher.get("customer_id") or order.get("customer_id"),
            customer_name=vorher.get("customer_name") or order.get("customer_name"),
            supplier_id=order_item.get("supplier_id") or order.get("supplier_id"),
            supplier_name=order_item.get("supplier_name") or order.get("supplier_name"),
            source_order_id=order.get("id"),
            source_order_number=order.get("order_number"),
            source_item_index=item_index,
            now=now,
        )
    except Exception:
        # Ohne Mongo-Transaktion: die Belastung zuruecknehmen, sonst fehlte
        # die Menge in der Position, ohne im Musterlager zu stehen.
        await db.packing_items.update_one(
            {"id": item["id"]},
            {"$inc": {"quantity_production": quantity, "quantity_packed": packed_abzug}},
        )
        await db.packing_items.update_one(
            {"id": item["id"], "sample_request": None},
            {"$set": {"sample_request": request}},
        )
        raise

    await append_warehouse_note(
        db,
        item["id"],
        item.get("warehouse_notes"),
        f"[{now.strftime('%d.%m.%Y %H:%M UTC')}] {quantity} Stk. als Muster "
        f"entnommen und ins Musterlager gebucht durch {user_label}",
        now,
    )

    message = f"{quantity} Stk. als Muster gebucht"
    if remaining == 0:
        message += " – die Position hat keine offene Menge mehr"
    else:
        message += f", {remaining} Stk. bleiben in der Position"

    return {
        "status": "confirmed",
        "sample_id": result["sample_id"],
        "quantity": result["quantity"],
        "created": result["created"],
        "remaining_quantity": remaining,
        "message": message,
    }


@router.delete("/samples/packing-request/{packing_item_id}")
async def cancel_packing_sample_request(
    packing_item_id: str,
    current_user: User = Depends(get_current_user)
):
    """Einen offenen Musterauftrag verwerfen. Die Menge war nie abgezogen."""
    db = get_db()
    item = await _load_packing_item(packing_item_id)

    request = item.get("sample_request")
    if not request:
        raise HTTPException(status_code=400, detail="Für diese Position ist keine Musterentnahme beauftragt.")

    now = datetime.now(timezone.utc)
    await db.packing_items.update_one(
        {"id": item["id"]},
        {"$set": {"sample_request": None, "updated_at": now}},
    )
    await append_warehouse_note(
        db,
        item["id"],
        item.get("warehouse_notes"),
        f"[{now.strftime('%d.%m.%Y %H:%M UTC')}] Musterauftrag über "
        f"{request.get('quantity')} Stk. verworfen durch {nutzer_label(current_user)}",
        now,
    )
    return {"status": "cancelled", "message": "Musterauftrag verworfen"}


# ============================================================================
# MUSTERLAGER CRUD
# ============================================================================

@router.get("/samples", response_model=List[SampleArticleRead])
async def get_samples(antwort: Response, current_user: User = Depends(get_current_user)):
    """Alle Musterartikel. Filterung/Suche passiert im Frontend.

    Über `helpers.listen.uebersicht` (seit 2026-12-09): `X-Total-Count` steht
    immer dabei, `X-Truncated`, sobald mehr Muster da sind als geladen - die
    Oberfläche meldet das von selbst (`apiClient`). Vorher endete die Liste
    nach 1.000 Mustern ohne jeden Hinweis.
    """
    db = get_db()
    samples = await uebersicht(db, "sample_articles", {}, antwort=antwort,
                               limit=MAX_LISTE, sortierung="updated_at")
    return [SampleArticleRead(**s) for s in await fuer_anzeige(db, samples)]


@router.get("/samples/{sample_id}", response_model=SampleArticleRead)
async def get_sample(sample_id: str, current_user: User = Depends(get_current_user)):
    """Einzelnen Musterartikel laden"""
    sample = await _load_sample(sample_id)
    return SampleArticleRead(**await fuer_anzeige(get_db(), sample))


@router.patch("/samples/{sample_id}", response_model=SampleArticleRead)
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
    return SampleArticleRead(**await fuer_anzeige(db, sample))


@router.delete("/samples/{sample_id}")
async def delete_sample(sample_id: str, current_user: User = Depends(get_current_user)):
    """Zweistufig: erst aufbrauchen, dann löschen.

    * **Mit Bestand** wird der Rest ausgebucht (Bewegung ``out``). Das Muster
      gilt danach als *aufgebraucht* — im Musterlager ist das nichts anderes als
      ``quantity == 0`` und schon als eigener Filter sichtbar. Umkehrbar über
      eine normale Zubuchung, deshalb für alle Mitarbeiter erlaubt.
    * **Ohne Bestand** wird der Eintrag samt Bewegungshistorie endgültig
      entfernt — das ist Datenverlust und bleibt Admins vorbehalten.
    """
    db = get_db()
    sample = await _load_sample(sample_id)
    remaining = int(sample.get("quantity") or 0)
    now = datetime.now(timezone.utc)

    if remaining > 0:
        movement = SampleMovement(
            sample_id=sample_id,
            movement_type=SampleMovementType.OUT,
            quantity=remaining,
            quantity_after=0,
            note="Als aufgebraucht markiert",
            created_by=current_user.id,
            created_at=now,
        )
        await db.sample_movements.insert_one(movement.dict())
        await db.sample_articles.update_one(
            {"id": sample_id}, {"$set": {"quantity": 0, "updated_at": now}}
        )
        return {
            "status": "used_up",
            "quantity": 0,
            "message": f"{remaining} Stk. ausgebucht – das Muster gilt jetzt als aufgebraucht",
        }

    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")

    await db.sample_articles.delete_one({"id": sample_id})
    await db.sample_movements.delete_many({"sample_id": sample_id})
    return {"status": "deleted", "message": "Muster gelöscht"}


# ============================================================================
# BEWEGUNGEN
# ============================================================================

@router.get("/samples/{sample_id}/movements", response_model=List[SampleMovementRead])
async def get_sample_movements(sample_id: str, current_user: User = Depends(get_current_user)):
    """Bewegungshistorie eines Musterartikels, mit dem Namen des Buchenden.

    `created_by` trägt seit AUDIT.md #35 die Nutzer-ID; der Name kommt beim
    Lesen dazu (`created_by_name`, seit 2026-12-09). Die Oberfläche las bis
    dahin `created_by_email`, das seit #35 niemand mehr schreibt - wer gebucht
    hat, stand nirgends.
    """
    db = get_db()
    movements = await db.sample_movements.find(
        {"sample_id": sample_id}, {"_id": 0}
    ).sort("created_at", -1).limit(500).to_list(500)
    return [SampleMovementRead(**m) for m in await mit_namen(db, movements)]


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
        created_at=now,
    )
    await db.sample_movements.insert_one(movement.dict())

    await db.sample_articles.update_one(
        {"id": sample_id},
        {"$set": {"quantity": new_quantity, "updated_at": now}}
    )

    return movement
