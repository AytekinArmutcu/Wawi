"""
Lagerartikel-Routes (Lagerware) für das ERP-System.

Ein Lagerartikel ist der **Stammsatz** zu einer Ware, die wir dauerhaft
vorhalten: Festpreis, Mindestbestand, aktiv/inaktiv. Die Menge steht nicht hier
— sie sind und bleiben die ``packing_items`` des Lager-Kunden (CLAUDE.md §5.5a).
Der Stammsatz sorgt nur dafür, dass eine Lagerware auch dann noch sichtbar ist,
wenn der Bestand auf 0 gefallen ist, und dass Preis und Warnschwelle irgendwo
stehen.

Schlüssel ist ``(article_id, variant_id)`` und der lässt sich nach dem Anlegen
nicht mehr ändern — sonst hinge der bereits gebuchte Bestand am falschen Satz.

Achtung Route-Reihenfolge: ``/stock-articles/{id}/booking`` steht vor
``/stock-articles/{stock_article_id}``, damit der Platzhalter es nicht
verschattet.
"""
from fastapi import APIRouter, HTTPException, Depends, Query
from typing import List, Optional
from datetime import datetime, timezone

from models import (
    User,
    StockArticle, StockArticleCreate, StockArticleUpdate, StockBookingCreate,
    normalize_variant_id,
)
from services.logistics_service import (
    book_stock_in, ensure_warehouse_customer, STOCK_STATUSES,
)
from .helpers import get_db, get_current_user, nutzer_label

router = APIRouter()


# ============================================================================
# HELPERS
# ============================================================================

async def _load_stock_article(stock_article_id: str) -> dict:
    db = get_db()
    doc = await db.stock_articles.find_one({"id": stock_article_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Lagerartikel nicht gefunden")
    return doc


async def _assert_unique(db, article_id: str, variant_id: Optional[str], exclude_id: str = None):
    """Eine Ware darf nur einen Stammsatz haben — sonst gäbe es zwei Festpreise
    und zwei Mindestbestände für denselben Bestand."""
    query = {"article_id": article_id, "variant_id": normalize_variant_id(variant_id)}
    if exclude_id:
        query["id"] = {"$ne": exclude_id}
    existing = await db.stock_articles.find_one(query, {"_id": 0, "id": 1})
    if existing:
        raise HTTPException(
            status_code=409,
            detail="Für dieses Produkt/diesen Artikel gibt es bereits eine Lagerware.",
        )


async def _free_quantity(db, warehouse_id: str, article_id: str, variant_id: Optional[str]) -> int:
    """Freier Bestand einer Ware — dieselbe Zählweise wie im Lagerbestand-Tab
    (`STOCK_STATUSES`, verplante Positionen zählen nicht mit)."""
    match = {
        "customer_id": warehouse_id,
        "article_id": article_id,
        "status": {"$in": list(STOCK_STATUSES)},
        "planned_customer_id": {"$in": [None, ""]},
    }
    if variant_id:
        match["variant_id"] = variant_id
    else:
        match["$or"] = [
            {"variant_id": {"$exists": False}}, {"variant_id": None}, {"variant_id": ""}
        ]
    rows = await db.packing_items.aggregate([
        {"$match": match},
        {"$group": {"_id": None, "total": {"$sum": "$quantity_production"}}},
    ]).to_list(1)
    return int(rows[0]["total"]) if rows else 0


# ============================================================================
# CRUD
# ============================================================================

@router.get("/stock-articles", response_model=List[StockArticle])
async def list_stock_articles(
    active_only: bool = Query(False, description="Nur aktive Lagerartikel"),
    current_user: User = Depends(get_current_user),
):
    """Alle Lagerartikel. Ohne Mengen — die kommen aus
    ``GET /internal-warehouse-stock``, damit es nur eine Bestandsquelle gibt."""
    db = get_db()
    query = {"is_active": True} if active_only else {}
    docs = await db.stock_articles.find(query, {"_id": 0}).sort("article_name", 1).to_list(2000)
    return [StockArticle(**d) for d in docs]


@router.post("/stock-articles", response_model=StockArticle)
async def create_stock_article(
    data: StockArticleCreate,
    current_user: User = Depends(get_current_user),
):
    """Lagerware anlegen, optional gleich mit Anfangsbestand.

    ``initial_quantity`` läuft über dieselbe Zugangsbuchung wie der Button
    „Zugang buchen" — es gibt keinen zweiten Weg, Menge ins Lager zu bekommen.
    """
    db = get_db()

    article = await db.articles.find_one({"id": data.article_id}, {"_id": 0})
    if not article:
        raise HTTPException(status_code=404, detail="Produkt nicht gefunden")

    variant_id = normalize_variant_id(data.variant_id)
    variant = None
    if variant_id:
        variant = next(
            (v for v in (article.get("variants") or []) if v.get("id") == variant_id), None
        )
        if not variant:
            raise HTTPException(status_code=404, detail="Artikel (Variante) nicht gefunden")

    await _assert_unique(db, data.article_id, variant_id)

    doc = StockArticle(
        article_id=data.article_id,
        article_name=data.article_name or article.get("name"),
        variant_id=variant_id,
        variant_number=data.variant_number or (variant or {}).get("article_number_7"),
        price_per_1000=data.price_per_1000,
        purchase_price_per_1000=data.purchase_price_per_1000,
        min_stock=int(data.min_stock or 0),
        supplier_id=data.supplier_id,
        supplier_name=data.supplier_name,
        is_active=data.is_active,
        notes=data.notes,
        created_by=current_user.id,
    )
    await db.stock_articles.insert_one(doc.dict())

    if data.initial_quantity and int(data.initial_quantity) > 0:
        await book_stock_in(
            db,
            article_id=doc.article_id,
            variant_id=doc.variant_id,
            quantity=int(data.initial_quantity),
            note=data.initial_note or "Anfangsbestand",
            user_label=nutzer_label(current_user),
            user_id=current_user.id,
            article_name=doc.article_name,
            variant_number=doc.variant_number,
        )

    return doc


@router.put("/stock-articles/{stock_article_id}", response_model=StockArticle)
async def update_stock_article(
    stock_article_id: str,
    data: StockArticleUpdate,
    current_user: User = Depends(get_current_user),
):
    """Preise, Mindestbestand, Lieferant und aktiv/inaktiv ändern.

    Produkt und Artikel bleiben fest — der gebuchte Bestand hängt daran.

    Maßgeblich ist ``exclude_unset``, **nicht** ein Filter auf ``is not None``:
    ein mitgeschicktes ``null`` ist eine Aussage („Festpreis wieder leeren",
    „Lieferant entfernen"), und ``is_active=False`` erst recht. Wer stattdessen
    alle ``None`` verwirft, macht genau diese Änderungen unmöglich.
    """
    db = get_db()
    existing = await _load_stock_article(stock_article_id)

    update = data.dict(exclude_unset=True)
    if update.get("min_stock") is None and "min_stock" in update:
        update["min_stock"] = 0
    elif "min_stock" in update:
        update["min_stock"] = max(0, int(update["min_stock"]))
    if update.get("is_active") is None:
        # Ein aktiv/inaktiv-Feld hat keinen sinnvollen Leerwert.
        update.pop("is_active", None)
    if update.get("supplier_id") is None and "supplier_id" in update:
        update["supplier_name"] = None
    update["updated_at"] = datetime.now(timezone.utc)

    await db.stock_articles.update_one({"id": stock_article_id}, {"$set": update})
    return StockArticle(**{**existing, **update})


@router.delete("/stock-articles/{stock_article_id}")
async def delete_stock_article(
    stock_article_id: str,
    current_user: User = Depends(get_current_user),
):
    """Entfernt **nur den Stammsatz**.

    Die Lagerpositionen bleiben stehen: sie sind der tatsächliche Bestand, und
    den zu löschen wäre ein Warenverlust per Mausklick. Die Ware taucht danach
    wieder als ungepflegte Zeile im Lagerbestand auf (`stock_level` =
    ``unmanaged``), so wie jeder Restposten.
    """
    db = get_db()
    doc = await _load_stock_article(stock_article_id)
    warehouse = await ensure_warehouse_customer(db)
    remaining = await _free_quantity(db, warehouse["id"], doc["article_id"], doc.get("variant_id"))

    await db.stock_articles.delete_one({"id": stock_article_id})

    message = "Lagerware entfernt"
    if remaining > 0:
        message += (
            f" – {remaining} Stk. bleiben als ungepflegter Bestand im Lager stehen"
        )
    return {"success": True, "remaining_quantity": remaining, "message": message}


# ============================================================================
# ZUGANG
# ============================================================================

@router.post("/stock-articles/{stock_article_id}/booking")
async def book_stock_article_in(
    stock_article_id: str,
    data: StockBookingCreate,
    current_user: User = Depends(get_current_user),
):
    """Zugang ohne Bestellung: Menge direkt ins Lager buchen."""
    db = get_db()
    doc = await _load_stock_article(stock_article_id)
    return await book_stock_in(
        db,
        article_id=doc["article_id"],
        variant_id=doc.get("variant_id"),
        quantity=data.quantity,
        note=(data.note or "").strip() or None,
        user_label=nutzer_label(current_user),
        user_id=current_user.id,
        article_name=doc.get("article_name"),
        variant_number=doc.get("variant_number"),
    )
