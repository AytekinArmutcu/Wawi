"""
Dashboard Route für das ERP-System
"""
from fastapi import APIRouter, Depends
from datetime import datetime, timezone

from models import User, DashboardStats
from .helpers import get_db, get_current_user

router = APIRouter()


@router.get("/dashboard", response_model=DashboardStats)
async def get_dashboard_stats(current_user: User = Depends(get_current_user)):
    """Get dashboard statistics"""
    db = get_db()
    
    total_articles = await db.articles.count_documents({})
    total_suppliers = await db.suppliers.count_documents({})
    total_customers = await db.customers.count_documents({})
    total_invoices = await db.invoices.count_documents({})
    pending_invoices = await db.invoices.count_documents({"status": {"$in": ["draft", "sent"]}})
    
    # Count overdue invoices
    today = datetime.now(timezone.utc)
    overdue_invoices = await db.invoices.count_documents({
        "status": {"$in": ["sent"]},
        "due_date": {"$lt": today}
    })
    
    # Count credit notes
    total_credit_notes = await db.credit_notes.count_documents({})
    
    # Calculate total commissions (this period)
    start_of_month = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    commission_pipeline = [
        {"$match": {"commission_date": {"$gte": start_of_month}}},
        {"$group": {"_id": None, "total": {"$sum": "$commission_amount"}}}
    ]
    commission_result = await db.commissions.aggregate(commission_pipeline).to_list(1)
    total_commissions = commission_result[0]["total"] if commission_result else 0.0
    
    # Eingelagerte Menge: Lagerware des systemweiten Lager-Kunden im Status
    # `offen`. Gleiche Zählweise wie Logistik → Lagerbestand.
    warehouse_stock_quantity = 0
    from services.logistics_service import (
        ensure_warehouse_customer, get_internal_warehouse_stock,
    )
    warehouse = await ensure_warehouse_customer(db)
    if warehouse:
        stock_result = await db.packing_items.aggregate([
            {"$match": {"customer_id": warehouse["id"], "status": "offen"}},
            {"$group": {"_id": None, "total": {"$sum": "$quantity_production"}}},
        ]).to_list(1)
        if stock_result:
            warehouse_stock_quantity = int(stock_result[0].get("total") or 0)

    # Leere/knappe Lagerware. Bewusst über dieselbe Aggregation wie der
    # Lagerbestand-Tab statt über eine eigene Query — sonst gäbe es zwei
    # Auffassungen davon, wann eine Ware kritisch ist.
    stock_overview = await get_internal_warehouse_stock(db)
    critical_stock_articles = int(stock_overview["totals"].get("kritisch") or 0)

    return DashboardStats(
        total_articles=total_articles,
        total_suppliers=total_suppliers,
        total_customers=total_customers,
        total_invoices=total_invoices,
        pending_invoices=pending_invoices,
        overdue_invoices=overdue_invoices,
        total_credit_notes=total_credit_notes,
        total_commissions=total_commissions,
        warehouse_stock_quantity=warehouse_stock_quantity,
        critical_stock_articles=critical_stock_articles
    )
