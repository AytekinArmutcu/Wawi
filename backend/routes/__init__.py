"""
Routes Package
Exports the main API router and database setter.

REFACTORING COMPLETE (2026-01-19):
- Switched from monolithic all_routes.py to modular main_router.py
- 10 modules: auth, dashboard, customers, suppliers, articles, invoices, sales, purchase, logistics, settings
- Services layer: pdf_service.py, email_service.py
"""
from .main_router import api_router, set_database

__all__ = ['api_router', 'set_database']
