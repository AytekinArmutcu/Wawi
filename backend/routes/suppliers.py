"""
Supplier Routes für das ERP-System
"""
from fastapi import APIRouter, HTTPException, Depends
from typing import List
from datetime import datetime, timezone

from models import User, UserRole, Supplier, SupplierCreate
from .helpers import auskunft, get_db, get_current_user, generate_supplier_number

import logging

router = APIRouter()

logger = logging.getLogger(__name__)


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def prepare_supplier_for_mongo(supplier_data: dict) -> dict:
    """Prepare supplier data for MongoDB storage"""
    import uuid
    
    if supplier_data.get('supplier_address') and isinstance(supplier_data['supplier_address'], dict):
        if not supplier_data['supplier_address'].get('id'):
            supplier_data['supplier_address']['id'] = str(uuid.uuid4())
    
    if supplier_data.get('contacts'):
        for contact in supplier_data['contacts']:
            if isinstance(contact, dict) and not contact.get('id'):
                contact['id'] = str(uuid.uuid4())
    
    return supplier_data


def parse_supplier_from_mongo(supplier_data: dict) -> dict:
    """Parse supplier data from MongoDB"""
    if '_id' in supplier_data:
        del supplier_data['_id']
    return supplier_data


# ============================================================================
# SUPPLIER CRUD ROUTES
# ============================================================================

@router.post("/suppliers", response_model=Supplier)
async def create_supplier(supplier_data: SupplierCreate, current_user: User = Depends(get_current_user)):
    """Create a new supplier"""
    db = get_db()
    
    # Generate supplier number if not provided
    if not supplier_data.supplier_number:
        supplier_data.supplier_number = await generate_supplier_number()
    
    # Convert to dict and prepare for MongoDB
    supplier_dict = supplier_data.dict()
    supplier_dict = prepare_supplier_for_mongo(supplier_dict)
    
    # Create supplier object with generated ID and timestamps
    supplier = Supplier(**supplier_dict)
    await db.suppliers.insert_one(supplier.dict())
    return supplier


@router.get("/suppliers", response_model=List[Supplier])
async def get_suppliers(current_user: User = Depends(get_current_user)):
    """Get all suppliers"""
    db = get_db()
    
    suppliers = await db.suppliers.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)
    result = []
    for supplier in suppliers:
        try:
            supplier = parse_supplier_from_mongo(supplier)
            result.append(Supplier(**supplier))
        except Exception as e:
            # Ein Dokument mit Legacy-Wert verschwand hier **stumm** aus der Liste
            # (AUDIT.md #33) - waehrend z. B. der DATEV-Export es roh liest und
            # weiter exportiert. Jetzt steht es wenigstens im Log.
            #
            # Einen Platzhalter mitzuliefern, wie der Befund vorschlaegt, geht
            # hier **nicht**: der Endpunkt haengt an einem `response_model`, und
            # ein unvollstaendiges Objekt liesse die *ganze* Liste mit 500
            # scheitern - schlimmer als der stille Ausfall eines Eintrags.
            logger.warning("supplier %s laesst sich nicht lesen: %s", supplier.get("id"), e)
            continue
    return result


@router.get("/suppliers/{supplier_id}", response_model=Supplier)
async def get_supplier(supplier_id: str, current_user: User = Depends(get_current_user)):
    """Get a specific supplier"""
    db = get_db()
    
    supplier = await db.suppliers.find_one({"id": supplier_id})
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")
    
    supplier = parse_supplier_from_mongo(supplier)
    return Supplier(**supplier)


@router.put("/suppliers/{supplier_id}", response_model=Supplier)
async def update_supplier(supplier_id: str, supplier_data: SupplierCreate, current_user: User = Depends(get_current_user)):
    """Update a supplier"""
    db = get_db()
    
    existing_supplier = await db.suppliers.find_one({"id": supplier_id})
    if not existing_supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")
    
    update_data = supplier_data.dict()
    update_data = prepare_supplier_for_mongo(update_data)
    update_data["updated_at"] = datetime.now(timezone.utc)
    
    if not update_data.get("supplier_number"):
        update_data["supplier_number"] = existing_supplier.get("supplier_number")
    
    await db.suppliers.update_one({"id": supplier_id}, {"$set": update_data})
    
    supplier = await db.suppliers.find_one({"id": supplier_id})
    supplier = parse_supplier_from_mongo(supplier)
    return Supplier(**supplier)


@router.delete("/suppliers/{supplier_id}")
async def delete_supplier(supplier_id: str, current_user: User = Depends(get_current_user)):
    """Delete a supplier (admin only)"""
    db = get_db()
    
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    result = await db.suppliers.delete_one({"id": supplier_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Supplier not found")
    return {"message": "Supplier deleted successfully"}


@router.get("/suppliers/{supplier_id}/export")
async def export_supplier(supplier_id: str, current_user: User = Depends(get_current_user)):
    """Auskunft nach Art. 15 DSGVO zu einem Lieferanten (AUDIT.md #39).

    Ein Lieferant ist im Zweifel selbst eine natuerliche Person, und seine
    `contacts[]` sind es immer. Der Befund nennt nur Kunde und Mitarbeiter -
    eine Auskunftsfunktion, die zwei von vier Personengruppen auslaesst, ist
    aber keine. Nur Administratoren, wie bei den Kunden.
    """
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")

    db = get_db()
    lieferant = await db.suppliers.find_one({"id": supplier_id}, {"_id": 0})
    if not lieferant:
        raise HTTPException(status_code=404, detail="Supplier not found")

    merkmale = [supplier_id]
    daten, unvollstaendig = await auskunft.sammle(db, auskunft.LIEFERANT, merkmale)

    nummer = lieferant.get("supplier_number") or supplier_id
    inhalt = auskunft.auskunft(
        art="lieferant",
        betroffener={
            "id": supplier_id,
            "lieferantennummer": lieferant.get("supplier_number"),
            "bezeichnung": lieferant.get("company") or lieferant.get("name") or "",
        },
        daten=daten, unvollstaendig=unvollstaendig, gesucht_nach=merkmale,
    )
    return auskunft.als_download(inhalt, auskunft.dateiname("lieferant", nummer))


@router.post("/suppliers/bulk-delete")
async def bulk_delete_suppliers(supplier_ids: List[str], current_user: User = Depends(get_current_user)):
    """Bulk delete suppliers (admin only)"""
    db = get_db()
    
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    result = await db.suppliers.delete_many({"id": {"$in": supplier_ids}})
    return {"message": f"{result.deleted_count} suppliers deleted successfully", "deleted_count": result.deleted_count}
