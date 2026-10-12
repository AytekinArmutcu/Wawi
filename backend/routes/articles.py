"""
Article Routes für das ERP-System
"""
from fastapi import APIRouter, HTTPException, Depends, Body, Response
from typing import List
from datetime import datetime, timezone
import uuid

from models import User, UserRole, Article, ArticleCreate, ArticleVariant
from .helpers import (
    MAX_LISTE, STANDARD_LISTE,
    get_db, get_current_user,
    generate_variant_property_hash, find_duplicate_variant,
    generate_variant_article_number,
    read_weight_assignment, set_weight_assignment,
    rename_product_assignments, remove_product_assignments,
    filter_update,
    suchmuster,
    alle_dokumente, load_cliche_multipliers, user_has_permission,
)
from services.article_history import BELEGARTEN, FELDER, eintraege, kennzahlen, sortiert
from .helpers.artikelnummer import (
    OFFENE_BELEGE, STAMM_KOPIEN, assert_frei, nummern_absichern, pruefe_format, vergeben_an,
)
router = APIRouter()

# `STANDARD_LISTE` und `MAX_LISTE` kommen seit AUDIT.md #41 aus
# `helpers/listen` - dort stehen sie fuer alle Uebersichten an einer Stelle.


# ============================================================================
# GEWICHTS-ZUORDNUNG (Geschäftsregeln ↔ Produkt)
# ============================================================================

async def _load_business_rules() -> tuple[dict, dict | None]:
    """Geschäftsregeln laden. Liefert (rules_ohne_id, mongo_id)."""
    doc = await get_db().business_rules.find_one()
    if not doc:
        return {}, None
    mongo_id = doc.pop("_id", None)
    return doc, mongo_id


async def _save_business_rules(rules: dict, mongo_id) -> None:
    db = get_db()
    if mongo_id is not None:
        await db.business_rules.update_one({"_id": mongo_id}, {"$set": rules})
    else:
        await db.business_rules.insert_one(rules)


async def _sync_assignments_on_rename(old_name: str, new_name: str) -> None:
    """Formel-/Zuschlag-Zuordnungen einem umbenannten Produkt nachziehen."""
    rules, mongo_id = await _load_business_rules()
    if rules and rename_product_assignments(rules, old_name, new_name):
        await _save_business_rules(rules, mongo_id)


async def _drop_assignments(names: List[str]) -> None:
    """Zuordnungen gelöschter Produkte aufräumen."""
    rules, mongo_id = await _load_business_rules()
    if rules and remove_product_assignments(rules, names):
        await _save_business_rules(rules, mongo_id)


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def process_variants_for_duplicates(variants: list) -> tuple:
    """
    Process a list of variants and remove duplicates.
    Returns (processed_variants, duplicate_info)
    """
    processed = []
    duplicates_info = []
    seen_hashes = {}
    
    for variant in variants:
        property_hash = generate_variant_property_hash(variant)
        
        if property_hash in seen_hashes:
            # Duplicate found
            duplicates_info.append({
                "duplicate_name": variant.get("name"),
                "kept_name": seen_hashes[property_hash].get("name"),
                "property_hash": property_hash
            })
        else:
            # New unique variant
            variant["property_hash"] = property_hash
            if not variant.get("id"):
                variant["id"] = str(uuid.uuid4())
            seen_hashes[property_hash] = variant
            processed.append(variant)
    
    return processed, duplicates_info


# ============================================================================
# ARTICLE CRUD ROUTES
# ============================================================================

@router.post("/articles", response_model=dict)
async def create_article(article_data: ArticleCreate, current_user: User = Depends(get_current_user)):
    """Create a new article"""
    db = get_db()
    
    article_dict = article_data.dict()
    # Mitgebrachte Artikelnummern: gueltig und frei (helpers/artikelnummer).
    await nummern_absichern(db, article_dict.get("variants") or [])

    # Process variants for duplicates
    duplicate_info = []
    if article_dict.get('variants'):
        processed_variants, duplicate_info = process_variants_for_duplicates(article_dict['variants'])
        article_dict['variants'] = processed_variants
    
    article = Article(**article_dict)
    await db.articles.insert_one(article.dict())

    return {
        "article": article.dict(),
        "duplicate_variants_removed": duplicate_info,
        "message": "Produkt erstellt" + (f" ({len(duplicate_info)} Duplikat-Artikel wurden automatisch zusammengeführt)" if duplicate_info else "")
    }


@router.get("/articles", response_model=List[Article])
async def get_articles(antwort: Response, q: str = "", skip: int = 0,
                       limit: int = STANDARD_LISTE,
                       current_user: User = Depends(get_current_user)):
    """Produktliste.

    Wie bei den Kunden: das feste `limit(500)` kappte still (AUDIT.md #20).
    Hier war es sogar **ohne Sortierung** - welche Produkte fehlten, hing an
    der Speicherreihenfolge.
    """
    db = get_db()
    limit = max(1, min(limit, MAX_LISTE))

    filter_ = {}
    if q.strip():
        muster = suchmuster(q)
        filter_ = {"$or": [{"name": muster}, {"article_number": muster}]}

    gesamt = await db.articles.count_documents(filter_)
    antwort.headers["X-Total-Count"] = str(gesamt)
    if gesamt > skip + limit:
        antwort.headers["X-Truncated"] = "true"

    articles = await (db.articles.find(filter_, {"_id": 0})
                      .sort("name", 1).skip(max(0, skip)).limit(limit).to_list(limit))
    return [Article(**article) for article in articles]


@router.get("/articles/{article_id}", response_model=Article)
async def get_article(article_id: str, current_user: User = Depends(get_current_user)):
    """Get a specific article"""
    db = get_db()
    article = await db.articles.find_one({"id": article_id})
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    return Article(**article)


@router.get("/articles/{article_id}/history")
async def get_article_history(article_id: str, variant_id: str = "", jahr: str = "",
                              current_user: User = Depends(get_current_user)):
    """Belegverlauf und Kennzahlen eines Produkts (Reiter „Historie“).

    Je Belegart nur mit ihrem Leserecht (`BELEGARTEN[..]["recht"]`): Angebot
    und AB mit Verkauf, Bestellung (Einkaufspreis) mit Einkauf, Rechnung und
    Umsatz mit Buchhaltung. Der Modul-Waechter `master_data` allein haette
    jedem, der Produkte sehen darf, Einkaufspreise und Umsatz gezeigt.
    `variant_id` filtert auf einen Artikel, `jahr` auf ein Jahr.
    """
    db = get_db()
    if jahr and not (len(jahr) == 4 and jahr.isdigit()):
        raise HTTPException(status_code=422, detail="Jahr bitte vierstellig angeben.")
    produkt = await db.articles.find_one({"id": article_id}, {"_id": 0, "id": 1, "variants": 1})
    if not produkt:
        raise HTTPException(status_code=404, detail="Article not found")
    artikel = [{"id": v.get("id"), "nummer": v.get("article_number_7") or v.get("name")}
               for v in produkt.get("variants") or []]
    variante = None
    if variant_id:
        variante = next((a for a in artikel if a["id"] == variant_id), None)
        if not variante:
            raise HTTPException(status_code=404, detail="Artikel nicht gefunden")

    sichtbar = {typ: user_has_permission(current_user, art["recht"])
                for typ, art in BELEGARTEN.items()}
    faktoren = await load_cliche_multipliers(db)
    zeilen = []
    for typ, art in BELEGARTEN.items():
        if not sichtbar[typ]:
            continue
        belege = await alle_dokumente(db, art["sammlung"], {"items.article_id": article_id},
                                      projektion=FELDER, zweck="Die Produkthistorie")
        zeilen += eintraege(typ, belege, article_id, variante, faktoren)

    jahre = sorted({z["datum"][:4] for z in zeilen if z["datum"]}, reverse=True)
    if jahr:
        zeilen = [z for z in zeilen if (z["datum"] or "").startswith(jahr)]
    return {
        "article_id": article_id,
        "artikel": artikel,
        "sichtbar": sichtbar,
        "jahre": jahre,
        "kennzahlen": kennzahlen(zeilen, sichtbar),
        "eintraege": sortiert(zeilen),
    }


@router.put("/articles/{article_id}", response_model=dict)
async def update_article(article_id: str, article_data: ArticleCreate, current_user: User = Depends(get_current_user)):
    """Update an article"""
    db = get_db()
    
    existing_article = await db.articles.find_one({"id": article_id})
    if not existing_article:
        raise HTTPException(status_code=404, detail="Article not found")
    
    update_data = article_data.dict()
    update_data["updated_at"] = datetime.now(timezone.utc)
    # Die Nummer eines bestehenden Artikels aendert nur der eigene Endpunkt
    # (Doppelpruefung, offene Belege); neue Artikel werden geprueft.
    await nummern_absichern(db, update_data.get("variants") or [],
                            existing_article.get("variants") or [])

    # Process variants for duplicates
    duplicate_info = []
    if update_data.get('variants'):
        processed_variants, duplicate_info = process_variants_for_duplicates(update_data['variants'])
        update_data['variants'] = processed_variants

    await db.articles.update_one({"id": article_id}, {"$set": update_data})

    # Umbenennung: Formel-/Zuschlag-Zuordnung in den Geschäftsregeln mitziehen,
    # sie hängt am Produktnamen und würde sonst still verloren gehen.
    if update_data.get("name") and update_data["name"] != existing_article.get("name"):
        await _sync_assignments_on_rename(existing_article.get("name"), update_data["name"])
    
    article = await db.articles.find_one({"id": article_id}, {"_id": 0})
    return {
        "article": article,
        "duplicate_variants_removed": duplicate_info,
        "message": "Produkt aktualisiert" + (f" ({len(duplicate_info)} Duplikat-Artikel wurden automatisch zusammengeführt)" if duplicate_info else "")
    }


@router.delete("/articles/{article_id}")
async def delete_article(article_id: str, current_user: User = Depends(get_current_user)):
    """Delete an article (admin only)"""
    db = get_db()
    
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    article = await db.articles.find_one({"id": article_id}, {"_id": 0, "name": 1})
    result = await db.articles.delete_one({"id": article_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Article not found")
    if article and article.get("name"):
        await _drop_assignments([article["name"]])
    return {"message": "Article deleted successfully"}


@router.post("/articles/bulk-delete")
async def bulk_delete_articles(article_ids: List[str], current_user: User = Depends(get_current_user)):
    """Bulk delete articles (admin only)"""
    db = get_db()

    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")

    doomed = await db.articles.find({"id": {"$in": article_ids}}, {"_id": 0, "name": 1}).to_list(len(article_ids) or 1)
    result = await db.articles.delete_many({"id": {"$in": article_ids}})
    await _drop_assignments([a.get("name") for a in doomed if a.get("name")])
    return {"message": f"{result.deleted_count} articles deleted successfully", "deleted_count": result.deleted_count}


# ============================================================================
# GEWICHTSFORMEL & LÄNGENZUSCHLÄGE JE PRODUKT
# ============================================================================

@router.get("/articles/{article_id}/weight-assignment")
async def get_article_weight_assignment(article_id: str, current_user: User = Depends(get_current_user)):
    """Gewichtsformel + Längenzuschläge eines Produkts inkl. Auswahlmöglichkeiten."""
    db = get_db()
    article = await db.articles.find_one({"id": article_id}, {"_id": 0, "name": 1})
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")

    rules, _ = await _load_business_rules()
    wc = rules.get("weight_calculation") or {}
    assignment = read_weight_assignment(rules, article.get("name") or "")

    return {
        "article_name": article.get("name"),
        **assignment,
        "formulas": [
            {"id": f.get("id"), "name": f.get("name"), "formula": f.get("formula"), "unit": f.get("unit")}
            for f in (wc.get("formulas") or []) if f.get("id")
        ],
        "length_adjustments": [
            {"id": a.get("id"), "name": a.get("name"), "add_mm": a.get("add_mm"), "materials": a.get("materials") or []}
            for a in (wc.get("length_adjustments") or []) if a.get("id")
        ],
    }


@router.put("/articles/{article_id}/weight-assignment")
async def update_article_weight_assignment(
    article_id: str,
    data: dict = Body(...),
    current_user: User = Depends(get_current_user)
):
    """Produkt genau einer Gewichtsformel und n Längenzuschlägen zuordnen.

    Body: ``{"formula_id": str | None, "length_adjustment_ids": [str]}``

    Geschrieben wird in ``business_rules.weight_calculation`` – dieselbe Stelle,
    die Einstellungen → Geschäftsregeln pflegt. Es gibt bewusst keine Kopie am
    Artikel, sonst gäbe es zwei Wahrheiten für dieselbe Zuordnung.
    """
    db = get_db()
    article = await db.articles.find_one({"id": article_id}, {"_id": 0, "name": 1})
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    if not article.get("name"):
        raise HTTPException(status_code=400, detail="Produkt hat keinen Namen – Zuordnung nicht möglich")

    rules, mongo_id = await _load_business_rules()
    wc = rules.get("weight_calculation") or {}
    formulas = wc.get("formulas") or []
    adjustments = wc.get("length_adjustments") or []
    if not formulas:
        raise HTTPException(
            status_code=400,
            detail="In den Geschäftsregeln ist noch keine Gewichtsberechnung gespeichert. "
                   "Bitte einmal unter Einstellungen → Geschäftsregeln → Gewichtsberechnung speichern.",
        )

    formula_id = data.get("formula_id") or None
    adjustment_ids = data.get("length_adjustment_ids") or []
    if not isinstance(adjustment_ids, list):
        raise HTTPException(status_code=400, detail="length_adjustment_ids muss eine Liste sein")

    known_formulas = {f.get("id") for f in formulas}
    if formula_id and formula_id not in known_formulas:
        raise HTTPException(status_code=400, detail=f"Unbekannte Formel: {formula_id}")
    known_adjustments = {a.get("id") for a in adjustments}
    unknown = [a for a in adjustment_ids if a not in known_adjustments]
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unbekannter Längenzuschlag: {', '.join(map(str, unknown))}")

    set_weight_assignment(rules, article["name"], formula_id, adjustment_ids)
    await _save_business_rules(rules, mongo_id)

    return {
        "message": "Zuordnung gespeichert",
        **read_weight_assignment(rules, article["name"]),
    }


# ============================================================================
# VARIANT ROUTES
# ============================================================================

@router.post("/articles/{article_id}/add-variant")
async def add_variant_to_article(article_id: str, variant_data: dict, current_user: User = Depends(get_current_user)):
    """
    Add a new variant to an existing article.
    Checks for duplicates and uses existing variant if found.
    """
    db = get_db()
    
    article = await db.articles.find_one({"id": article_id})
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    
    # Nur bekannte Variantenfelder (AUDIT.md #4). Vorher landete jedes
    # mitgeschickte Feld im Artikel-Dokument.
    variant_data = filter_update(variant_data, ArticleVariant, ())

    existing_variants = article.get("variants", [])
    await nummern_absichern(db, [variant_data], existing_variants)

    # Check for duplicate
    duplicate = find_duplicate_variant(existing_variants, variant_data)
    
    if duplicate:
        return {
            "variant": duplicate,
            "is_duplicate": True,
            "message": f"Ein Artikel mit diesen Eigenschaften existiert bereits: '{duplicate.get('article_number_7', duplicate.get('name'))}'. Der existierende Artikel wird verwendet."
        }
    
    # No duplicate - create new variant
    variant_data['property_hash'] = generate_variant_property_hash(variant_data)
    
    if not variant_data.get('id'):
        variant_data['id'] = str(uuid.uuid4())
    
    # Auto-generate 7-digit article number if not present
    if not variant_data.get('article_number_7'):
        variant_data['article_number_7'] = await generate_variant_article_number()
    
    # Use the 7-digit number as name if no name given
    if not variant_data.get('name'):
        variant_data['name'] = variant_data['article_number_7']
    
    existing_variants.append(variant_data)
    
    await db.articles.update_one(
        {"id": article_id},
        {"$set": {"variants": existing_variants, "updated_at": datetime.now(timezone.utc)}}
    )
    
    return {
        "variant": variant_data,
        "is_duplicate": False,
        "message": "Neuer Artikel erfolgreich hinzugefügt."
    }


@router.put("/articles/{article_id}/variants/{variant_id}/number")
async def change_variant_number(article_id: str, variant_id: str, data: dict = Body(...),
                                current_user: User = Depends(get_current_user)):
    """Die Artikelnummer eines Artikels aendern (seit 2026-10-07).

    Frei waehlbar bis 40 Zeichen (seit 2026-10-12, vorher genau 7 Ziffern),
    ueber alle Produkte nur einmal, ohne Ruecksicht auf Gross-/Kleinschreibung
    (409 sonst; Regeln in `helpers/artikelnummer`). Offene Belege
    (`OFFENE_BELEGE`) und die Stammkopien (`STAMM_KOPIEN`) bekommen die neue
    Nummer ueber die `variant_id`; bestellte, bestaetigte, gelieferte und
    berechnete Belege behalten die alte - so wurden sie verschickt.
    """
    db = get_db()
    neu = pruefe_format(data.get("article_number_7"))

    produkt = await db.articles.find_one({"id": article_id}, {"_id": 0})
    if not produkt:
        raise HTTPException(status_code=404, detail="Article not found")
    variante = next((v for v in produkt.get("variants") or [] if v.get("id") == variant_id), None)
    if not variante:
        raise HTTPException(status_code=404, detail="Artikel nicht gefunden")
    alt = variante.get("article_number_7")
    if alt == neu:
        return {"article_number_7": neu, "nachgezogen": {}}
    await assert_frei(db, neu, ausser_variante=variant_id)

    setzen = {"variants.$[v].article_number_7": neu,
              "updated_at": datetime.now(timezone.utc)}
    # Der Name ist bei automatisch angelegten Artikeln die Nummer selbst.
    if not variante.get("name") or variante.get("name") == alt:
        setzen["variants.$[v].name"] = neu
    # Nur auf den gelesenen Stand schreiben: zwei gleichzeitige Aenderungen
    # derselben Nummer gewinnt die erste, die zweite bekommt 409.
    ergebnis = await db.articles.update_one(
        {"id": article_id, "variants": {"$elemMatch": {"id": variant_id, "article_number_7": alt}}},
        {"$set": setzen},
        array_filters=[{"v.id": variant_id}],
    )
    if not ergebnis.matched_count:
        raise HTTPException(status_code=409,
                            detail="Die Artikelnummer wurde gerade geaendert. Bitte neu laden.")
    # Zwei Aenderungen auf dieselbe neue Nummer zur selben Zeit: beide sahen
    # sie frei. Wer danach nicht allein ist, nimmt seine zurueck.
    if await vergeben_an(db, neu, ausser_variante=variant_id):
        zurueck = {"variants.$[v].article_number_7": alt}
        if "variants.$[v].name" in setzen:
            zurueck["variants.$[v].name"] = variante.get("name")
        await db.articles.update_one({"id": article_id}, {"$set": zurueck},
                                     array_filters=[{"v.id": variant_id}])
        await assert_frei(db, neu, ausser_variante=variant_id)

    nachgezogen = {}
    for sammlung, offen in OFFENE_BELEGE.items():
        r = await db[sammlung].update_many(
            {**offen, "items.variant_id": variant_id},
            {"$set": {"items.$[p].variant_number": neu}},
            array_filters=[{"p.variant_id": variant_id}],
        )
        nachgezogen[sammlung] = r.modified_count
    for sammlung in STAMM_KOPIEN:
        r = await db[sammlung].update_many(
            {"variant_id": variant_id}, {"$set": {"variant_number": neu}})
        nachgezogen[sammlung] = r.modified_count
    return {"article_number_7": neu, "vorher": alt, "nachgezogen": nachgezogen}


@router.post("/articles/{article_id}/check-variant-duplicate")
async def check_variant_duplicate(article_id: str, variant_data: dict, current_user: User = Depends(get_current_user)):
    """
    Check if a variant with the same properties already exists.
    Useful for frontend preview before saving.
    """
    db = get_db()
    
    article = await db.articles.find_one({"id": article_id})
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    
    existing_variants = article.get("variants", [])
    duplicate = find_duplicate_variant(existing_variants, variant_data)
    
    if duplicate:
        return {
            "is_duplicate": True,
            "existing_variant": duplicate,
            "message": f"Ein Artikel mit diesen Eigenschaften existiert bereits: '{duplicate.get('article_number_7', duplicate.get('name'))}'"
        }
    
    return {
        "is_duplicate": False,
        "existing_variant": None,
        "message": "Keine Duplikate gefunden. Artikel kann erstellt werden."
    }


@router.post("/articles/migrate-article-numbers")
async def migrate_variant_article_numbers(current_user: User = Depends(get_current_user)):
    """Assign 7-digit article numbers to all existing variants that don't have one."""
    db = get_db()
    articles = await db.articles.find({}, {"_id": 0}).to_list(5000)
    
    migrated = 0
    for article in articles:
        variants = article.get("variants", [])
        changed = False
        for variant in variants:
            if not variant.get("article_number_7"):
                variant["article_number_7"] = await generate_variant_article_number()
                if not variant.get("name") or variant["name"] == "":
                    variant["name"] = variant["article_number_7"]
                changed = True
                migrated += 1
        if changed:
            await db.articles.update_one(
                {"id": article["id"]},
                {"$set": {"variants": variants}}
            )
    
    return {"success": True, "migrated": migrated}
