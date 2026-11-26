"""
Muster-Service (Musterlager).

Zentrale Zubuchungs-Logik für das Musterlager. Es gibt zwei Wege, auf denen
Ware zu Mustern wird:

  1. **Wareneingang** – `routes/samples.py::create_sample_from_incoming`
     behält eine Menge zurück, bevor die Position an die Logistik geht.
  2. **Packliste** – `routes/samples.py::create_sample_from_packing_item`
     bucht eine frei gewählte Menge einer offenen Position („Als Muster buchen").

Beide nutzen `book_sample_in`, damit Gruppierung (`property_hash`), Upsert und
Bewegungs-Historie identisch sind — sonst entstünden zwei Musterlager-Wahrheiten.
"""
from __future__ import annotations

from datetime import datetime, timezone

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from models import SampleArticle, SampleMovement, SampleMovementType
from utils.format import masse_text


def build_dimensions(spec: dict) -> str:
    """Maß-Anzeigestring aufbauen.

    Gleiche Logik wie in ``routes/warehouse.py::get_incoming_items``, damit die
    Darstellung im Musterlager mit dem Wareneingang übereinstimmt.

    Breite und Laenge ueber ``utils/format.masse_text``: ohne Laenge
    (Meterware) "Breite 400 mm", kein Strich als Ersatz (seit 2026-11-26).
    Die Zahlen bleiben roh (``str``) wie bisher - der Text wird beim Anlegen
    gespeichert, und gleiche Muster sollen weiter gleich aussehen.
    """
    dims = masse_text(spec.get("width"), spec.get("length"), zahl=str)
    if not dims:
        return ""
    extras = []
    if spec.get("header_size"):
        extras.append(f"H {spec['header_size']}")
    if spec.get("bottom_fold"):
        extras.append(f"BF {spec['bottom_fold']}")
    if spec.get("bottom_width"):
        extras.append(f"BU {spec['bottom_width']}")
    if spec.get("side_pocket"):
        extras.append(f"ST {spec['side_pocket']}")
    if extras:
        dims += " + " + " + ".join(extras)
    return dims


async def book_sample_in(
    db,
    *,
    spec: dict,
    quantity: int,
    current_user,
    location: str | None = None,
    note: str | None = None,
    customer_id: str | None = None,
    customer_name: str | None = None,
    supplier_id: str | None = None,
    supplier_name: str | None = None,
    source_order_id: str | None = None,
    source_order_number: str | None = None,
    source_item_index: int | None = None,
    now: datetime | None = None,
) -> dict:
    """Bucht `quantity` als Zugang ins Musterlager und protokolliert die Bewegung.

    `spec` muss die **vollständige Spezifikation** tragen (Maße, Material, Druck,
    `template_values`) — daraus entsteht der `property_hash`, über den Muster je
    Artikel/Variante gruppiert werden. Ein Packing-Item reicht dafür **nicht**,
    es führt nur Maße und Artikel-Referenz; dort muss vorher die Bestellposition
    aufgelöst werden.

    Existiert bereits ein Muster mit gleichem Hash, wird dessen Menge erhöht,
    sonst ein neuer Eintrag angelegt. Gibt `{sample_id, quantity, created}` zurück.
    """
    from routes.helpers import generate_variant_property_hash

    if quantity <= 0:
        raise ValueError("Mustermenge muss größer als 0 sein")

    now = now or datetime.now(timezone.utc)
    property_hash = generate_variant_property_hash(spec)

    schluessel = {"article_id": spec.get("article_id"), "property_hash": property_hash}
    existing = await db.sample_articles.find_one(schluessel, {"_id": 0})
    created = False

    if existing is None:
        template_name = None
        if spec.get("template_id"):
            template = await db.product_templates.find_one(
                {"id": spec["template_id"]}, {"_id": 0, "name": 1}
            )
            if template:
                template_name = template.get("name")

        sample = SampleArticle(
            property_hash=property_hash,
            article_id=spec.get("article_id"),
            article_name=spec.get("article_name"),
            variant_id=spec.get("variant_id"),
            variant_number=spec.get("variant_number"),
            quantity=quantity,
            width=spec.get("width"),
            length=spec.get("length"),
            bottom_width=spec.get("bottom_width"),
            bottom_fold=spec.get("bottom_fold"),
            header_size=spec.get("header_size"),
            side_pocket=spec.get("side_pocket"),
            folds=spec.get("folds"),
            flap=spec.get("flap"),
            dimensions=build_dimensions(spec),
            material=spec.get("material"),
            material_thickness=spec.get("material_thickness"),
            compound_materials=spec.get("compound_materials") or [],
            print_sides=spec.get("print_sides"),
            color_count=spec.get("color_count"),
            weight_per_1000=spec.get("weight_per_1000"),
            template_id=spec.get("template_id"),
            template_version=spec.get("template_version"),
            template_values=spec.get("template_values") or {},
            template_name=template_name,
            customer_id=customer_id,
            customer_name=customer_name,
            supplier_id=supplier_id,
            supplier_name=supplier_name,
            source_order_numbers=[source_order_number] if source_order_number else [],
            location=location,
            created_by=getattr(current_user, "id", None),
            created_at=now,
            updated_at=now,
        )
        try:
            await db.sample_articles.insert_one(sample.dict())
            sample_id = sample.id
            new_quantity = sample.quantity
            created = True
        except DuplicateKeyError:
            # Zwei Erstbuchungen zugleich: der Unique-Index auf
            # (article_id, property_hash) laesst nur eine durch (AUDIT.md #86).
            # Die andere bucht auf das eben entstandene Muster.
            existing = await db.sample_articles.find_one(schluessel, {"_id": 0})

    if not created:
        if existing.get("quantity") is None:
            await db.sample_articles.update_one(
                {"id": existing["id"], "quantity": None}, {"$set": {"quantity": 0}})
        # `$inc` statt `$set` der gelesenen Menge plus Zugang (AUDIT.md #86):
        # zwei gleichzeitige Buchungen ueberschrieben sich sonst, und eine
        # Menge ging verloren.
        update = {"$inc": {"quantity": quantity}, "$set": {"updated_at": now}}
        # Lagerplatz nur setzen, wenn noch keiner hinterlegt ist
        if location and not existing.get("location"):
            update["$set"]["location"] = location
        # Bestellnummer für den Filter mitführen — ein Muster wächst über
        # mehrere Wareneingänge zusammen, daher $addToSet statt Überschreiben.
        if source_order_number:
            update["$addToSet"] = {"source_order_numbers": source_order_number}
        nachher = await db.sample_articles.find_one_and_update(
            {"id": existing["id"]}, update,
            projection={"_id": 0, "quantity": 1},
            return_document=ReturnDocument.AFTER,
        )
        sample_id = existing["id"]
        new_quantity = nachher["quantity"]

    movement = SampleMovement(
        sample_id=sample_id,
        movement_type=SampleMovementType.IN,
        quantity=quantity,
        quantity_after=new_quantity,
        source_order_id=source_order_id,
        source_order_number=source_order_number,
        source_item_index=source_item_index,
        supplier_id=supplier_id,
        supplier_name=supplier_name,
        note=note,
        created_by=getattr(current_user, "id", None),
        created_at=now,
    )
    await db.sample_movements.insert_one(movement.dict())

    return {
        "sample_id": sample_id,
        "quantity": new_quantity,
        "created": created,
    }
