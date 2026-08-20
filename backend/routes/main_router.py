"""
Main Router - Combines all route modules
This file serves as the entry point for all API routes.
"""
from fastapi import APIRouter

# Import sub-routers
from .auth import router as auth_router
from .dashboard import router as dashboard_router
from .customers import router as customers_router
from .customer_files import router as customer_files_router
from .suppliers import router as suppliers_router
from .articles import router as articles_router
from .samples import router as samples_router
from .stock_articles import router as stock_articles_router
from .invoices import router as invoices_router
from .datev import router as datev_router
from .sales import router as sales_router
from .purchase import router as purchase_router
from .logistics import router as logistics_router
from .settings import router as settings_router
from .warehouse import router as warehouse_router
from .product_templates import router as product_templates_router

# Create main router
api_router = APIRouter(prefix="/api")

# Include sub-routers
api_router.include_router(auth_router, tags=["Auth & Users"])
api_router.include_router(dashboard_router, tags=["Dashboard"])
api_router.include_router(customers_router, tags=["Customers"])
api_router.include_router(customer_files_router, tags=["Customer Files"])
api_router.include_router(suppliers_router, tags=["Suppliers"])
api_router.include_router(articles_router, tags=["Articles & Stock"])
api_router.include_router(samples_router, tags=["Muster"])
api_router.include_router(stock_articles_router, tags=["Lagerware"])
api_router.include_router(invoices_router, tags=["Invoices & Accounting"])
api_router.include_router(datev_router, tags=["DATEV-Export"])
api_router.include_router(sales_router, tags=["Sales"])
api_router.include_router(purchase_router, tags=["Purchase"])
api_router.include_router(logistics_router, tags=["Logistics"])
api_router.include_router(settings_router, tags=["Settings"])
api_router.include_router(warehouse_router, tags=["Warehouse"])
api_router.include_router(product_templates_router, tags=["Product Templates"])

# Database reference
db = None

def set_database(database):
    """Set database reference for all route modules"""
    global db
    db = database
    
    # Set database in helpers module
    from .helpers import set_database as set_helpers_db
    set_helpers_db(database)
