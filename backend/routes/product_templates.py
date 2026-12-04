"""
Product Template Routes – dynamischer Formular-Builder

Verwaltet Produkt-Templates (globale, von Admin konfigurierbare
Formular-Definitionen), deren Felder, die Feld-Reihenfolge und
eine wiederverwendbare Feld-Bibliothek.

Versionierung:
 - Bei jedem Update von Feldern (Create/Update/Delete/Reorder) wird die
   Template-Version inkrementiert und ein Snapshot in `product_template_versions`
   abgelegt. Dadurch bleiben historische Anfragen konsistent abrufbar.
"""
from fastapi import APIRouter, HTTPException, Depends
from typing import List
from datetime import datetime, timezone
import uuid

from models import User, UserRole
from models.product_template import (
    ProductTemplate, ProductTemplateCreate, ProductTemplateUpdate,
    ProductTemplateField, ProductTemplateFieldCreate, ProductTemplateFieldUpdate,
    ProductTemplateVersion, FieldOrderUpdate,
    FieldOption, FieldLibraryItem, FieldLibraryItemCreate, FieldLibraryItemUpdate,
    slugify,
)
from .helpers import get_db, get_current_user
from constants.price_calc import PRICE_CALC_MAPPING_OPTIONS, resolve_calc_category

router = APIRouter()

#: Lesen der Template-Definition (Feldnamen, Optionen, Versionen) fuer jeden
#: Angemeldeten, seit 2026-10-12. Am Beleg und am Artikel stehen nur Schluessel
#: (`stanzung: "euroloch_rund"`); Beschriftung und Formular kommen aus der
#: Definition. Unter dem Waechter `settings` bekam ein Mitarbeiter ohne
#: "Einstellungen ansehen" ein 403 - er sah Rohschluessel statt Klartext, und
#: die Anfrage-Formulare zeigten ihm gar keine Template-Felder. Die Definition
#: enthaelt keine Geschaeftsdaten. Hier gehoeren nur GETs hin; was schreibt,
#: bleibt am `router` mit Waechter (`tests/test_vorlagen_lesen.py`).
lese_router = APIRouter()


# ---------------------------------------------------------------------------
# PRICE-CALC MAPPING OPTIONS (für Feld-Editor)
# ---------------------------------------------------------------------------

@router.get("/price-calc/mapping-options")
async def get_price_calc_mapping_options(current_user: User = Depends(get_current_user)):
    """Liefert die erlaubten Kalk-Werte gruppiert pro Kategorie.

    Verwendet vom Frontend-Options-Editor (Dropdown "Kalk-Wert").
    """
    return {
        "groups": PRICE_CALC_MAPPING_OPTIONS,
        "categories": list(PRICE_CALC_MAPPING_OPTIONS.keys()),
    }


@router.get("/price-calc/resolve-category")
async def resolve_price_calc_category(value: str, current_user: User = Depends(get_current_user)):
    """Gibt die Kalk-Kategorie zu einem Kalk-Wert zurück, z.B.
    `?value=FLACHBEUTEL` → `{"category": "folientyp"}`."""
    return {"category": resolve_calc_category(value)}


# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------

def _require_admin(user: User):
    if user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")


def _ensure_unique_keys(fields: List[dict]):
    """Validiert dass alle field-keys innerhalb eines Templates eindeutig sind."""
    seen = set()
    for f in fields:
        k = f.get("key")
        if not k:
            raise HTTPException(status_code=400, detail="Feld-Key fehlt")
        if k in seen:
            raise HTTPException(
                status_code=400,
                detail=f"Doppelter Feld-Key: '{k}'. Keys müssen eindeutig sein."
            )
        seen.add(k)


def _build_options(raw_options) -> List[FieldOption]:
    """Baut FieldOption-Liste aus Rohdaten (Pydantic-Models oder dicts).

    - Interne Werte werden aus dem Label geslugifiziert, falls leer.
    - Duplikate erhalten ein numerisches Suffix (_2, _3, ...).
    - Translations werden beibehalten.
    """
    result: List[FieldOption] = []
    seen: set[str] = set()
    for o in raw_options or []:
        # Unterstütze sowohl Pydantic-Models als auch plain-dicts
        if hasattr(o, "value"):
            raw_value = getattr(o, "value", None)
            label = getattr(o, "label", "") or ""
            translations = getattr(o, "translations", {}) or {}
            calc_mapping = getattr(o, "calc_mapping", None)
        else:
            raw_value = o.get("value")
            label = o.get("label", "") or ""
            translations = o.get("translations", {}) or {}
            calc_mapping = o.get("calc_mapping")

        # Auto-Slug aus Label, falls Value leer
        base = (raw_value or "").strip()
        if not base:
            base = slugify(label)
        if not base:
            base = f"opt_{uuid.uuid4().hex[:6]}"

        # Duplikat-Schutz
        candidate = base
        counter = 2
        while candidate in seen:
            candidate = f"{base}_{counter}"
            counter += 1
        seen.add(candidate)

        result.append(FieldOption(
            value=candidate,
            label=label,
            translations=translations,
            calc_mapping=(calc_mapping or None),
        ))
    return result


def _einheit_nur_an_zahlen(feld: dict) -> dict:
    """Eine Einheit hat nur ein Zahlenfeld. Wechselt der Typ, geht sie mit -
    sonst haenge "Stück" spaeter unbemerkt an einem Datum."""
    if feld.get("type") != "number":
        feld["unit"] = None
        feld["unit_translations"] = {}
    # Ein Schalter-Feld zeigt seinen Namen in der Mail immer ("Ja" allein sagt
    # nichts); ein fehlender oder leerer Wert heisst ebenfalls: zeigen.
    if feld.get("type") == "toggle" or feld.get("show_label_in_mail") is None:
        feld["show_label_in_mail"] = True
    return feld


def _build_field_from_create(fc: ProductTemplateFieldCreate, order: int) -> ProductTemplateField:
    key = fc.key or slugify(fc.label)
    options = _build_options(fc.options)
    # Alternativen nur für select/text/number erlauben
    allow_alt = bool(fc.allow_alternatives) and fc.type in {"text", "number", "select"}
    # Mehrere Einträge nur für select/text/number erlauben
    allow_multi = bool(fc.allow_multiple) and fc.type in {"text", "number", "select"}
    # Wechselseitig ausschliessen – Alternativen schlagen Multi nicht
    if allow_alt and allow_multi:
        allow_multi = False
    return ProductTemplateField(
        key=key,
        label=fc.label,
        required=fc.required,
        allow_alternatives=allow_alt,
        allow_multiple=allow_multi,
        options=options,
        default_value=fc.default_value,
        order=order,
        library_field_id=fc.library_field_id,
        condition=fc.condition,
        translations=fc.translations,
        **_einheit_nur_an_zahlen({
            "type": fc.type, "unit": fc.unit, "unit_translations": fc.unit_translations,
            "show_label_in_mail": fc.show_label_in_mail,
        }),
    )


# Eltern-Feld-Typen, die als Bedingungs-Quelle erlaubt sind.
_CONDITION_PARENT_TYPES = {"select", "multiselect", "toggle"}


def _validate_conditions(fields: List[dict]):
    """Stellt sicher, dass jede gesetzte Bedingung ein gültiges Eltern-Feld
    referenziert (Typ select/multiselect/toggle, nicht das Feld selbst,
    nicht zirkulär)."""
    by_key = {f.get("key"): f for f in fields if f.get("key")}
    for f in fields:
        cond = f.get("condition")
        if not cond:
            continue
        parent_key = cond.get("field_key")
        if not parent_key:
            raise HTTPException(status_code=400, detail=f"Bedingung in Feld '{f.get('label')}' hat kein Eltern-Feld.")
        if parent_key == f.get("key"):
            raise HTTPException(status_code=400, detail=f"Feld '{f.get('label')}' kann sich nicht selbst als Bedingung referenzieren.")
        parent = by_key.get(parent_key)
        if not parent:
            raise HTTPException(status_code=400, detail=f"Bedingung in Feld '{f.get('label')}' verweist auf unbekanntes Feld '{parent_key}'.")
        if parent.get("type") not in _CONDITION_PARENT_TYPES:
            raise HTTPException(
                status_code=400,
                detail=f"Bedingung kann nur auf Felder vom Typ Select/Mehrfachauswahl/Toggle verweisen (Eltern '{parent.get('label')}' ist '{parent.get('type')}').",
            )
        # Verhindere transitiv-zirkuläre Abhängigkeiten
        visited = set()
        cursor = parent_key
        while cursor:
            if cursor in visited:
                raise HTTPException(status_code=400, detail=f"Zirkuläre Bedingung erkannt für Feld '{f.get('label')}'.")
            visited.add(cursor)
            nxt = (by_key.get(cursor) or {}).get("condition")
            cursor = (nxt or {}).get("field_key") if nxt else None
            if cursor == f.get("key"):
                raise HTTPException(status_code=400, detail=f"Zirkuläre Bedingung erkannt für Feld '{f.get('label')}'.")


async def _ensure_article_id_unique(db, article_id: str, exclude_template_id: str = None):
    """Stellt sicher, dass nur ein aktives Template pro Artikel existiert."""
    if not article_id:
        return
    query = {"article_id": article_id, "is_active": True}
    if exclude_template_id:
        query["id"] = {"$ne": exclude_template_id}
    existing = await db.product_templates.find_one(query)
    if existing:
        raise HTTPException(
            status_code=400,
            detail=f"Für diesen Artikel existiert bereits ein aktives Template: '{existing['name']}'.",
        )


async def _snapshot_version(template: dict):
    """Legt einen Snapshot der aktuellen Template-Version ab."""
    db = get_db()
    snapshot = ProductTemplateVersion(
        template_id=template["id"],
        version=template.get("version", 1),
        name=template["name"],
        description=template.get("description"),
        fields=[ProductTemplateField(**f) for f in template.get("fields", [])],
    )
    await db.product_template_versions.insert_one(snapshot.dict())


async def _bump_version_and_snapshot(template_id: str):
    """Erhöht die Version und legt einen Snapshot der NEUEN Version ab."""
    db = get_db()
    template = await db.product_templates.find_one({"id": template_id}, {"_id": 0})
    if not template:
        raise HTTPException(status_code=404, detail="Template nicht gefunden")
    new_version = template.get("version", 1) + 1
    await db.product_templates.update_one(
        {"id": template_id},
        {"$set": {"version": new_version, "updated_at": datetime.now(timezone.utc)}}
    )
    template["version"] = new_version
    await _snapshot_version(template)
    return new_version


# ===========================================================================
# PRODUCT TEMPLATE CRUD
# ===========================================================================

@lese_router.get("/product-templates", response_model=List[ProductTemplate])
async def list_product_templates(
    include_inactive: bool = False,
    current_user: User = Depends(get_current_user),
):
    db = get_db()
    query = {} if include_inactive else {"is_active": True}
    templates = await db.product_templates.find(query, {"_id": 0}).sort("name", 1).to_list(500)
    return [ProductTemplate(**t) for t in templates]


@lese_router.get("/product-templates/{template_id}", response_model=ProductTemplate)
async def get_product_template(template_id: str, current_user: User = Depends(get_current_user)):
    db = get_db()
    template = await db.product_templates.find_one({"id": template_id}, {"_id": 0})
    if not template:
        raise HTTPException(status_code=404, detail="Template nicht gefunden")
    return ProductTemplate(**template)


@lese_router.get("/product-templates/{template_id}/versions/{version}", response_model=ProductTemplateVersion)
async def get_product_template_version(
    template_id: str,
    version: int,
    current_user: User = Depends(get_current_user),
):
    """Historische Version eines Templates abrufen (für alte Anfragen)."""
    db = get_db()
    snap = await db.product_template_versions.find_one(
        {"template_id": template_id, "version": version},
        {"_id": 0},
    )
    if not snap:
        raise HTTPException(status_code=404, detail="Template-Version nicht gefunden")
    return ProductTemplateVersion(**snap)


@lese_router.get("/articles/{article_id}/template", response_model=ProductTemplate)
async def get_template_for_article(
    article_id: str,
    current_user: User = Depends(get_current_user),
):
    """Liefert das aktive Produkt-Template für einen Artikel (oder 404)."""
    db = get_db()
    template = await db.product_templates.find_one(
        {"article_id": article_id, "is_active": True}, {"_id": 0}
    )
    if not template:
        raise HTTPException(status_code=404, detail="Kein aktives Template für diesen Artikel")
    return ProductTemplate(**template)


@router.post("/product-templates", response_model=ProductTemplate)
async def create_product_template(
    data: ProductTemplateCreate,
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    db = get_db()

    # Duplikat-Check auf Namen (aktive Templates)
    existing = await db.product_templates.find_one({"name": data.name, "is_active": True})
    if existing:
        raise HTTPException(status_code=400, detail=f"Ein aktives Template mit dem Namen '{data.name}' existiert bereits.")

    # 1:1-Constraint: Ein Artikel darf nur ein aktives Template haben
    if data.is_active:
        await _ensure_article_id_unique(db, data.article_id)

    fields: List[ProductTemplateField] = []
    for idx, fc in enumerate(data.fields or []):
        fields.append(_build_field_from_create(fc, order=idx))
    _ensure_unique_keys([f.dict() for f in fields])
    _validate_conditions([f.dict() for f in fields])

    template = ProductTemplate(
        name=data.name,
        description=data.description,
        article_id=data.article_id,
        is_active=data.is_active,
        version=1,
        fields=fields,
        created_by=current_user.id,
    )
    await db.product_templates.insert_one(template.dict())
    await _snapshot_version(template.dict())
    return template


@router.put("/product-templates/{template_id}", response_model=ProductTemplate)
async def update_product_template(
    template_id: str,
    data: ProductTemplateUpdate,
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    db = get_db()

    existing = await db.product_templates.find_one({"id": template_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Template nicht gefunden")

    update_fields = {k: v for k, v in data.dict(exclude_unset=True).items()}
    if "name" in update_fields and update_fields["name"] != existing["name"]:
        name_dup = await db.product_templates.find_one({
            "name": update_fields["name"],
            "is_active": True,
            "id": {"$ne": template_id},
        })
        if name_dup:
            raise HTTPException(status_code=400, detail="Template mit diesem Namen existiert bereits.")

    # 1:1-Constraint prüfen, wenn article_id oder is_active geändert wird
    final_article_id = update_fields.get("article_id", existing.get("article_id"))
    final_active = update_fields.get("is_active", existing.get("is_active", True))
    if final_active and final_article_id:
        await _ensure_article_id_unique(db, final_article_id, exclude_template_id=template_id)

    update_fields["updated_at"] = datetime.now(timezone.utc)
    await db.product_templates.update_one({"id": template_id}, {"$set": update_fields})

    template = await db.product_templates.find_one({"id": template_id}, {"_id": 0})
    return ProductTemplate(**template)


@router.delete("/product-templates/{template_id}")
async def delete_product_template(
    template_id: str,
    hard: bool = False,
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    db = get_db()
    if hard:
        result = await db.product_templates.delete_one({"id": template_id})
        if result.deleted_count == 0:
            raise HTTPException(status_code=404, detail="Template nicht gefunden")
        return {"message": "Template gelöscht (hard delete)"}
    # Soft-delete
    result = await db.product_templates.update_one(
        {"id": template_id},
        {"$set": {"is_active": False, "updated_at": datetime.now(timezone.utc)}},
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Template nicht gefunden")
    return {"message": "Template deaktiviert"}


# ===========================================================================
# FIELD MANAGEMENT
# ===========================================================================

@router.post("/product-templates/{template_id}/fields", response_model=ProductTemplate)
async def add_field_to_template(
    template_id: str,
    field_data: ProductTemplateFieldCreate,
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    db = get_db()

    template = await db.product_templates.find_one({"id": template_id}, {"_id": 0})
    if not template:
        raise HTTPException(status_code=404, detail="Template nicht gefunden")

    existing_fields = template.get("fields", [])
    next_order = max([f.get("order", 0) for f in existing_fields], default=-1) + 1
    new_field = _build_field_from_create(field_data, order=next_order)

    all_fields = existing_fields + [new_field.dict()]
    _ensure_unique_keys(all_fields)
    _validate_conditions(all_fields)

    await db.product_templates.update_one(
        {"id": template_id},
        {"$set": {"fields": all_fields, "updated_at": datetime.now(timezone.utc)}},
    )
    await _bump_version_and_snapshot(template_id)

    updated = await db.product_templates.find_one({"id": template_id}, {"_id": 0})
    return ProductTemplate(**updated)


@router.put("/product-templates/{template_id}/fields/{field_id}", response_model=ProductTemplate)
async def update_field_in_template(
    template_id: str,
    field_id: str,
    field_data: ProductTemplateFieldUpdate,
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    db = get_db()

    template = await db.product_templates.find_one({"id": template_id}, {"_id": 0})
    if not template:
        raise HTTPException(status_code=404, detail="Template nicht gefunden")

    fields = template.get("fields", [])
    target = next((f for f in fields if f["id"] == field_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="Feld nicht gefunden")

    update_payload = field_data.dict(exclude_unset=True)
    if "label" in update_payload and "key" not in update_payload and not target.get("key"):
        update_payload["key"] = slugify(update_payload["label"])
    if "key" in update_payload and update_payload["key"]:
        update_payload["key"] = slugify(update_payload["key"])
    if "options" in update_payload and update_payload["options"] is not None:
        update_payload["options"] = [o.dict() for o in _build_options(update_payload["options"])]

    target.update(update_payload)
    # Alternativen nur für text/number/select erlauben
    if target.get("allow_alternatives") and target.get("type") not in {"text", "number", "select"}:
        target["allow_alternatives"] = False
    # Mehrere Einträge nur für text/number/select erlauben
    if target.get("allow_multiple") and target.get("type") not in {"text", "number", "select"}:
        target["allow_multiple"] = False
    # Alternativen + Multi gegenseitig ausschliessen
    if target.get("allow_alternatives") and target.get("allow_multiple"):
        target["allow_multiple"] = False
    _einheit_nur_an_zahlen(target)
    _ensure_unique_keys(fields)
    _validate_conditions(fields)

    await db.product_templates.update_one(
        {"id": template_id},
        {"$set": {"fields": fields, "updated_at": datetime.now(timezone.utc)}},
    )
    await _bump_version_and_snapshot(template_id)

    updated = await db.product_templates.find_one({"id": template_id}, {"_id": 0})
    return ProductTemplate(**updated)


@router.get("/product-templates/{template_id}/fields/{field_id}/usage")
async def get_field_usage(
    template_id: str,
    field_id: str,
    current_user: User = Depends(get_current_user),
):
    """Zählt, in wie vielen Datensätzen das Template-Feld bereits einen Wert hat.

    Durchsucht alle Belege/Datensätze, die `template_id` referenzieren, und prüft,
    ob im jeweiligen Item das Feld unter seinem `key` einen non-empty Wert trägt.
    Ergebnis hilft, beim Feld-Löschen eine sinnvolle Warnung anzuzeigen.
    """
    db = get_db()

    template = await db.product_templates.find_one(
        {"id": template_id}, {"_id": 0, "fields": 1}
    )
    if not template:
        raise HTTPException(status_code=404, detail="Template nicht gefunden")

    field = next((f for f in (template.get("fields") or []) if f.get("id") == field_id), None)
    if not field:
        raise HTTPException(status_code=404, detail="Feld nicht gefunden")
    key = field.get("key")
    if not key:
        return {"total": 0, "by_collection": {}, "dependent_fields": []}

    def _has_value(val) -> bool:
        if val is None or val == "" or val == 0 or val is False:
            return False
        if isinstance(val, dict):
            if "primary" in val and "alternatives" in val:
                return _has_value(val.get("primary"))
            return any(_has_value(v) for v in val.values())
        if isinstance(val, list):
            return any(_has_value(v) for v in val)
        return True

    # Collections, die template_values in items tragen
    item_collections = [
        ("sales_inquiries", "items"),
        ("sales_quotes", "items"),
        ("purchase_inquiries", "items"),
        ("purchase_orders", "items"),
        ("order_confirmations", "items"),
        ("invoices", "items"),
        ("credit_notes", "items"),
    ]

    by_collection: dict = {}
    total = 0
    for coll_name, item_path in item_collections:
        cursor = db[coll_name].find(
            {f"{item_path}.template_id": template_id},
            {"_id": 0, item_path: 1},
        )
        count = 0
        async for doc in cursor:
            for item in (doc.get(item_path) or []):
                if item.get("template_id") != template_id:
                    continue
                tv = item.get("template_values") or {}
                if _has_value(tv.get(key)):
                    count += 1
        if count:
            by_collection[coll_name] = count
            total += count

    # Auch Artikel-Varianten haben template_values
    art_cursor = db.articles.find(
        {"variants.template_id": template_id},
        {"_id": 0, "variants": 1},
    )
    art_count = 0
    async for doc in art_cursor:
        for v in (doc.get("variants") or []):
            if v.get("template_id") != template_id:
                continue
            tv = v.get("template_values") or {}
            if _has_value(tv.get(key)):
                art_count += 1
    if art_count:
        by_collection["article_variants"] = art_count
        total += art_count

    # Felder, die per Bedingung von diesem Feld abhängen → würden Bedingung verlieren
    dependent_fields = [
        {"id": f.get("id"), "label": f.get("label"), "key": f.get("key")}
        for f in (template.get("fields") or [])
        if (f.get("condition") or {}).get("field_key") == key
    ]

    return {
        "total": total,
        "by_collection": by_collection,
        "dependent_fields": dependent_fields,
        "field_label": field.get("label"),
        "field_key": key,
    }


@router.delete("/product-templates/{template_id}/fields/{field_id}", response_model=ProductTemplate)
async def delete_field_from_template(
    template_id: str,
    field_id: str,
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    db = get_db()

    template = await db.product_templates.find_one({"id": template_id}, {"_id": 0})
    if not template:
        raise HTTPException(status_code=404, detail="Template nicht gefunden")

    fields = template.get("fields", [])
    target_field = next((f for f in fields if f["id"] == field_id), None)
    new_fields = [f for f in fields if f["id"] != field_id]
    if len(new_fields) == len(fields):
        raise HTTPException(status_code=404, detail="Feld nicht gefunden")

    # Felder, die per Bedingung auf das gelöschte Feld zeigten, verlieren
    # ihre Bedingung – sonst würde die Validierung beim nächsten Save scheitern.
    if target_field and target_field.get("key"):
        deleted_key = target_field["key"]
        for f in new_fields:
            cond = f.get("condition")
            if cond and cond.get("field_key") == deleted_key:
                f["condition"] = None

    # Reorder: neu durchnummerieren
    for idx, f in enumerate(new_fields):
        f["order"] = idx

    await db.product_templates.update_one(
        {"id": template_id},
        {"$set": {"fields": new_fields, "updated_at": datetime.now(timezone.utc)}},
    )
    await _bump_version_and_snapshot(template_id)

    updated = await db.product_templates.find_one({"id": template_id}, {"_id": 0})
    return ProductTemplate(**updated)


@router.put("/product-templates/{template_id}/reorder", response_model=ProductTemplate)
async def reorder_fields(
    template_id: str,
    order_data: FieldOrderUpdate,
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    db = get_db()

    template = await db.product_templates.find_one({"id": template_id}, {"_id": 0})
    if not template:
        raise HTTPException(status_code=404, detail="Template nicht gefunden")

    existing_fields = template.get("fields", [])
    existing_ids = {f["id"] for f in existing_fields}
    incoming_ids = set(order_data.field_ids)
    if existing_ids != incoming_ids:
        raise HTTPException(
            status_code=400,
            detail="field_ids müssen exakt alle Felder des Templates enthalten.",
        )

    by_id = {f["id"]: f for f in existing_fields}
    reordered = []
    for idx, fid in enumerate(order_data.field_ids):
        field = by_id[fid]
        field["order"] = idx
        reordered.append(field)

    await db.product_templates.update_one(
        {"id": template_id},
        {"$set": {"fields": reordered, "updated_at": datetime.now(timezone.utc)}},
    )
    await _bump_version_and_snapshot(template_id)

    updated = await db.product_templates.find_one({"id": template_id}, {"_id": 0})
    return ProductTemplate(**updated)


# ===========================================================================
# FIELD LIBRARY
# ===========================================================================

@router.get("/field-library", response_model=List[FieldLibraryItem])
async def list_field_library(current_user: User = Depends(get_current_user)):
    db = get_db()
    items = await db.field_library.find({}, {"_id": 0}).sort("label", 1).to_list(500)
    return [FieldLibraryItem(**i) for i in items]


@router.post("/field-library", response_model=FieldLibraryItem)
async def create_field_library_item(
    data: FieldLibraryItemCreate,
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    db = get_db()

    key = slugify(data.key or data.label)
    existing = await db.field_library.find_one({"key": key})
    if existing:
        raise HTTPException(status_code=400, detail=f"Feld '{key}' existiert bereits in der Bibliothek.")

    options = _build_options(data.options)
    item = FieldLibraryItem(
        label=data.label,
        key=key,
        options=options,
        default_value=data.default_value,
        translations=data.translations,
        **_einheit_nur_an_zahlen({
            "type": data.type, "unit": data.unit, "unit_translations": data.unit_translations,
            "show_label_in_mail": data.show_label_in_mail,
        }),
    )
    await db.field_library.insert_one(item.dict())
    return item


@router.put("/field-library/{item_id}", response_model=FieldLibraryItem)
async def update_field_library_item(
    item_id: str,
    data: FieldLibraryItemUpdate,
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    db = get_db()

    existing = await db.field_library.find_one({"id": item_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Bibliotheks-Feld nicht gefunden")

    update_payload = data.dict(exclude_unset=True)
    if "key" in update_payload and update_payload["key"]:
        update_payload["key"] = slugify(update_payload["key"])
        dup = await db.field_library.find_one({
            "key": update_payload["key"],
            "id": {"$ne": item_id},
        })
        if dup:
            raise HTTPException(status_code=400, detail="Ein Feld mit diesem Key existiert bereits.")
    if "options" in update_payload and update_payload["options"] is not None:
        update_payload["options"] = [o.dict() for o in _build_options(update_payload["options"])]
    # Am Ende kein Zahlenfeld (mehr)? Dann ohne Einheit. Ein Schalter-Feld
    # zeigt seinen Namen in der Mail immer.
    typ = update_payload.get("type") or existing.get("type")
    if typ != "number":
        update_payload["unit"] = None
        update_payload["unit_translations"] = {}
    if typ == "toggle" or update_payload.get("show_label_in_mail", True) is None:
        update_payload["show_label_in_mail"] = True

    await db.field_library.update_one({"id": item_id}, {"$set": update_payload})
    updated = await db.field_library.find_one({"id": item_id}, {"_id": 0})
    return FieldLibraryItem(**updated)


@router.delete("/field-library/{item_id}")
async def delete_field_library_item(
    item_id: str,
    current_user: User = Depends(get_current_user),
):
    _require_admin(current_user)
    db = get_db()
    result = await db.field_library.delete_one({"id": item_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Bibliotheks-Feld nicht gefunden")
    return {"message": "Bibliotheks-Feld gelöscht"}



# ===========================================================================
# FIELD LIBRARY SEEDING
# ===========================================================================

DEFAULT_LIBRARY_FIELDS = []


@router.post("/field-library/seed-defaults")
async def seed_default_library_fields(current_user: User = Depends(get_current_user)):
    """Seedt die Feld-Bibliothek mit Standard-Feldern.

    Nach dem Legacy-Cleanup gibt es keine vorgeschlagenen Standard-Felder mehr –
    User pflegen die Feld-Bibliothek vollständig manuell, abgestimmt auf die
    individuellen Produkt-Templates.
    """
    _require_admin(current_user)
    db = get_db()

    created = 0
    skipped = 0
    for spec in DEFAULT_LIBRARY_FIELDS:
        key = spec["key"]
        exists = await db.field_library.find_one({"key": key})
        if exists:
            skipped += 1
            continue
        options = _build_options(spec.get("options", []))
        item = FieldLibraryItem(
            label=spec["label"],
            key=key,
            type=spec["type"],
            options=options,
        )
        await db.field_library.insert_one(item.dict())
        created += 1

    return {"created": created, "skipped": skipped, "total": len(DEFAULT_LIBRARY_FIELDS)}
