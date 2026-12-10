"""
Main Router - Combines all route modules
This file serves as the entry point for all API routes.
"""
from fastapi import APIRouter, Depends

from .helpers import module_guard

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
from .dunning import router as dunning_router
from .commissions import router as commissions_router
from .incoming_invoices import router as incoming_invoices_router
from .datev import router as datev_router
from .sales import router as sales_router
from .purchase import router as purchase_router
from .production_plan import router as production_plan_router
from .logistics import router as logistics_router
from .settings import router as settings_router
from .settings import lese_router as settings_lese_router
from .warehouse import router as warehouse_router
from .product_templates import router as product_templates_router
from .product_templates import lese_router as product_templates_lese_router
from .oeffentlich import router as oeffentlich_router

# Create main router
api_router = APIRouter(prefix="/api")


def _guard(module: str, resolver=None):
    """Rechtepruefung fuer einen ganzen Router (AUDIT.md #3)."""
    return [Depends(module_guard(module, resolver))]


# Include sub-routers
#
# Jeder Fachrouter bekommt den Waechter seines Moduls: er leitet aus der
# HTTP-Methode die Handlung ab (GET->view, POST->create/edit, PUT/PATCH->edit,
# DELETE->delete) und prueft das passende `can_*`-Flag. Bis 2026-09-09 hat
# **kein einziger** Endpunkt diese Flags gelesen - die Rechteverwaltung war
# reine Anzeige (AUDIT.md #3).
#
# Am Router statt an 306 Endpunkten, weil eine **neue Route damit automatisch
# geschuetzt** ist. Wo es strenger sein muss, steht zusaetzlich eine
# Admin-Pruefung im Endpunkt.

# Auth bleibt ohne Waechter: /auth/login muss oeffentlich sein, und
# /auth/register sowie die Nutzerverwaltung pruefen selbst auf Admin.
api_router.include_router(auth_router, tags=["Auth & Users"])

# Das Dashboard fasst Kennzahlen aus allen Modulen zusammen; ein einzelnes
# Modulrecht passt darauf nicht. Es bleibt bei "angemeldet sein" - die
# Endpunkte haengen einzeln an `get_current_user`.
api_router.include_router(dashboard_router, tags=["Dashboard"])

# Impressum und Datenschutzerklaerung muessen vor dem Login lesbar sein
# (AUDIT.md #121). Der Router gibt nur die Angaben nach Paragraf 5 DDG und die
# eingerichteten Empfaenger heraus - `oeffentlich.OEFFENTLICHE_FELDER`.
api_router.include_router(oeffentlich_router, tags=["Oeffentlich"])

# Stammdaten
api_router.include_router(customers_router, dependencies=_guard("master_data"), tags=["Customers"])
api_router.include_router(customer_files_router, dependencies=_guard("master_data"), tags=["Customer Files"])
api_router.include_router(suppliers_router, dependencies=_guard("master_data"), tags=["Suppliers"])
api_router.include_router(articles_router, dependencies=_guard("master_data"), tags=["Articles & Stock"])
api_router.include_router(samples_router, dependencies=_guard("master_data"), tags=["Muster"])

# Lager. `stock` kennt nur view und edit, alles Schreibende faellt auf edit.
api_router.include_router(stock_articles_router, dependencies=_guard("stock"), tags=["Lagerware"])
api_router.include_router(warehouse_router, dependencies=_guard("stock"), tags=["Warehouse"])

# Buchhaltung. Bis 2026-12-10 stand alles davon in `invoices.py`, und ein
# Resolver schickte `/commission…` auf das Modul `commissions`. Jetzt hat jeder
# Bereich seinen Router und seinen Waechter; der Tag bleibt derselbe, damit die
# API-Doku unveraendert ist.
api_router.include_router(
    invoices_router, dependencies=_guard("accounting"), tags=["Invoices & Accounting"],
)
api_router.include_router(
    dunning_router, dependencies=_guard("accounting"), tags=["Invoices & Accounting"],
)
api_router.include_router(
    commissions_router, dependencies=_guard("commissions"), tags=["Invoices & Accounting"],
)
api_router.include_router(
    incoming_invoices_router, dependencies=_guard("accounting"), tags=["Invoices & Accounting"],
)
api_router.include_router(datev_router, dependencies=_guard("accounting"), tags=["DATEV-Export"])

api_router.include_router(sales_router, dependencies=_guard("sales"), tags=["Sales"])
api_router.include_router(purchase_router, dependencies=_guard("purchase"), tags=["Purchase"])
# Der Produktionsplan stand bis 2026-12-10 in `purchase.py`. Eigener Router,
# derselbe Waechter und derselbe Tag wie der Einkauf.
api_router.include_router(production_plan_router, dependencies=_guard("purchase"), tags=["Purchase"])
api_router.include_router(logistics_router, dependencies=_guard("logistics"), tags=["Logistics"])

# Nachschlagedaten lesen darf jeder Angemeldete (seit 2026-10-12): die
# Template-Definition, Produkteinstellungen, Notizvorlagen, die Liste der
# E-Mail-Anlagen und der Auszug `/business-rules/forms`. Ohne sie zeigten
# Belege nur Rohschluessel, und mehrere Arbeitsseiten luden gar nichts. Nur
# GETs, angemeldet ueber `get_current_user` am Endpunkt; Aendern bleibt beim
# Waechter `settings`. **Vor** den Routern mit Waechter: sonst faengt dort
# `/email-attachments/{attachment_id}` den Pfad `/email-attachments/list` ab
# (`tests/test_vorlagen_lesen.py`, `tests/test_nachschlagedaten_lesen.py`).
api_router.include_router(settings_lese_router, tags=["Settings"])
api_router.include_router(product_templates_lese_router, tags=["Product Templates"])

# Einstellungen. `settings` kennt nur view und edit.
api_router.include_router(settings_router, dependencies=_guard("settings"), tags=["Settings"])
api_router.include_router(product_templates_router, dependencies=_guard("settings"), tags=["Product Templates"])

# Database reference
db = None

def set_database(database):
    """Set database reference for all route modules"""
    global db
    db = database
    
    # Set database in helpers module
    from .helpers import set_database as set_helpers_db
    set_helpers_db(database)
