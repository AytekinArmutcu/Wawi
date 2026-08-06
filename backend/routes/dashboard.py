"""
Dashboard Route für das ERP-System
"""
from fastapi import APIRouter, Depends
from datetime import datetime, timezone, timedelta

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
    
    # Count low stock items (quantity < 10)
    low_stock_items = await db.stock.count_documents({"quantity": {"$lt": 10}})
    
    # Count recent movements (last 7 days)
    week_ago = datetime.now(timezone.utc) - timedelta(days=7)
    recent_movements = await db.stock_movements.count_documents({"timestamp": {"$gte": week_ago}})
    
    return DashboardStats(
        total_articles=total_articles,
        total_suppliers=total_suppliers,
        total_customers=total_customers,
        total_invoices=total_invoices,
        pending_invoices=pending_invoices,
        overdue_invoices=overdue_invoices,
        total_credit_notes=total_credit_notes,
        total_commissions=total_commissions,
        low_stock_items=low_stock_items,
        recent_movements=recent_movements
    )
