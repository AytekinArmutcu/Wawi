"""
Dashboard Route für das ERP-System

Das Dashboard hängt an keinem Modul-Wächter (§5.8) - es fasst Kennzahlen aus
mehreren Modulen zusammen. **Jede Kennzahl prüft deshalb selbst ihr
Leserecht** (seit 2026-09-25, AUDIT.md #131): wer die Buchhaltung nicht sehen
darf, bekommt weder die Zahl der Rechnungen noch die überfälligen, und die
Provisionssumme nur mit dem Recht auf Provisionen. Vorher sah ein Mitarbeiter
ohne jedes Leserecht alle zehn Werte. Fehlt das Recht, wird die Zahl gar nicht
erst ausgerechnet und fehlt in der Antwort (`response_model_exclude_none`);
die Oberfläche zeigt nur Kacheln, deren Wert ankommt.
"""
from fastapi import APIRouter, Depends, HTTPException
from datetime import datetime, timezone

from models import User, DashboardStats, UserRole
from services import dashboard_bereiche
from .helpers import get_db, get_current_user
from .helpers.permissions import user_has_permission
from .helpers.vorgang import STUFEN, vorgangsstaende
from .invoices import _ueberfaellig_filter

router = APIRouter()

#: Kennzahl -> Leserecht, das sie voraussetzt. Jedes Feld von
#: `DashboardStats` steht hier (`tests/test_dashboard_ohne_tote_felder.py`).
KENNZAHLEN = {
    "total_articles": "can_view_master_data",
    "total_suppliers": "can_view_master_data",
    "total_customers": "can_view_master_data",
    "total_invoices": "can_view_accounting",
    "pending_invoices": "can_view_accounting",
    "overdue_invoices": "can_view_accounting",
    "total_credit_notes": "can_view_accounting",
    "total_commissions": "can_view_commissions",
    # Die Kacheln fuehren in Logistik -> Lagerbestand.
    "warehouse_stock_quantity": "can_view_logistics",
    "critical_stock_articles": "can_view_logistics",
}


async def _anzahl_artikel(db):
    return await db.articles.count_documents({})


async def _anzahl_lieferanten(db):
    return await db.suppliers.count_documents({})


async def _anzahl_kunden(db):
    return await db.customers.count_documents({})


async def _anzahl_rechnungen(db):
    return await db.invoices.count_documents({})


async def _offene_rechnungen(db):
    return await db.invoices.count_documents({"status": {"$in": ["draft", "sent"]}})


async def _ueberfaellige_rechnungen(db):
    """Dieselbe Regel wie das Mahnwesen (`invoices._ueberfaellig_filter`,
    CLAUDE.md 5.6c). Bis 2026-11-10 zaehlte die Kachel nur ``sent``: eine
    gemahnte Rechnung (``overdue``) fiel heraus, und der Storno-Beleg (Status
    ``sent``, Faelligkeit des Originals) zaehlte mit."""
    return await db.invoices.count_documents(
        _ueberfaellig_filter(datetime.now(timezone.utc)))


async def _anzahl_gutschriften(db):
    return await db.credit_notes.count_documents({})


async def _provisionen_des_monats(db):
    start_of_month = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    commission_result = await db.commissions.aggregate([
        {"$match": {"commission_date": {"$gte": start_of_month}}},
        {"$group": {"_id": None, "total": {"$sum": "$commission_amount"}}},
    ]).to_list(1)
    return commission_result[0]["total"] if commission_result else 0.0


async def _eingelagerte_menge(db):
    # Eingelagerte Menge: Lagerware des systemweiten Lager-Kunden im Status
    # `offen`. Gleiche Zählweise wie Logistik → Lagerbestand.
    from services.logistics_service import ensure_warehouse_customer
    warehouse = await ensure_warehouse_customer(db)
    if not warehouse:
        return 0
    stock_result = await db.packing_items.aggregate([
        {"$match": {"customer_id": warehouse["id"], "status": "offen"}},
        {"$group": {"_id": None, "total": {"$sum": "$quantity_production"}}},
    ]).to_list(1)
    return int(stock_result[0].get("total") or 0) if stock_result else 0


async def _kritische_lagerware(db):
    # Leere/knappe Lagerware. Bewusst über dieselbe Aggregation wie der
    # Lagerbestand-Tab statt über eine eigene Query — sonst gäbe es zwei
    # Auffassungen davon, wann eine Ware kritisch ist.
    from services.logistics_service import get_internal_warehouse_stock
    stock_overview = await get_internal_warehouse_stock(db)
    return int(stock_overview["totals"].get("kritisch") or 0)


BERECHNUNG = {
    "total_articles": _anzahl_artikel,
    "total_suppliers": _anzahl_lieferanten,
    "total_customers": _anzahl_kunden,
    "total_invoices": _anzahl_rechnungen,
    "pending_invoices": _offene_rechnungen,
    "overdue_invoices": _ueberfaellige_rechnungen,
    "total_credit_notes": _anzahl_gutschriften,
    "total_commissions": _provisionen_des_monats,
    "warehouse_stock_quantity": _eingelagerte_menge,
    "critical_stock_articles": _kritische_lagerware,
}


@router.get("/dashboard", response_model=DashboardStats, response_model_exclude_none=True)
async def get_dashboard_stats(current_user: User = Depends(get_current_user)):
    """Kennzahlen, jede nur mit ihrem Leserecht (AUDIT.md #131)."""
    db = get_db()
    werte = {}
    for feld, recht in KENNZAHLEN.items():
        if user_has_permission(current_user, recht):
            werte[feld] = await BERECHNUNG[feld](db)
    return DashboardStats(**werte)


#: So viele Projekte nimmt ein Aufruf hoechstens - eine Uebersichtsseite
#: braucht weniger, und die Abfrage geht ueber `$in`.
MAX_PROJEKTE = 500


@router.get("/vorgaenge")
async def get_vorgaenge(projekte: str = "", current_user: User = Depends(get_current_user)):
    """Der Vorgangsstand je Projektnummer, ``?projekte=PRJ-1,PRJ-2``.

    Liegt hier, weil er modulübergreifend ist wie die Kennzahlen: ein
    Vorgang läuft durch Verkauf, Einkauf, Lager und Buchhaltung. Deshalb
    prüft der Endpunkt selbst:

    * ohne Leserecht auf Verkauf **oder** Einkauf gibt es keinen Stand (403)
      - die Belege, an denen er hängt, sieht man dann ohnehin nicht;
    * "berechnet", "überfällig" und "bezahlt" nur mit Leserecht auf die
      Buchhaltung - sonst endet der Stand vorher, dieselbe Grenze wie beim
      Reiter "Umsätze" am Kunden.

    Antwort ``{"stufen": {stufe: text}, "vorgaenge": {projekt: stufe}}`` -
    Projekte ohne einen einzigen Beleg fehlen.
    """
    if not (user_has_permission(current_user, "can_view_sales")
            or user_has_permission(current_user, "can_view_purchase")):
        raise HTTPException(status_code=403, detail="Keine Berechtigung für Verkauf oder Einkauf")
    liste = [p.strip() for p in projekte.split(",") if p.strip()]
    if len(liste) > MAX_PROJEKTE:
        raise HTTPException(status_code=422,
                            detail=f"Höchstens {MAX_PROJEKTE} Projekte je Abfrage")
    staende = await vorgangsstaende(
        get_db(), liste,
        mit_buchhaltung=user_has_permission(current_user, "can_view_accounting"))
    return {"stufen": STUFEN, "vorgaenge": staende}


# ---------------------------------------------------------------------------
# Dashboards je Bereich (seit 2026-12-02)
# ---------------------------------------------------------------------------
# Die Rechnung steht in `services/dashboard_bereiche.py`. `GET /dashboard`
# oben bleibt unveraendert - die Kacheln der Startseite und ihre Tests haengen
# daran.

def _rechte_des(current_user: User):
    """``(ist_admin, darf)`` - ``darf(recht)`` ist `user_has_permission`."""
    return (current_user.role == UserRole.ADMIN,
            lambda recht: user_has_permission(current_user, recht))


@router.get("/dashboard/bereiche")
async def get_dashboard_bereiche(current_user: User = Depends(get_current_user)):
    """Die Reiter, die dieser Nutzer sehen darf, in fester Reihenfolge:
    ``ueberblick`` (nur Admin), ``verkauf``, ``einkauf``, ``buchhaltung``,
    ``lager`` (Lager **oder** Logistik)."""
    ist_admin, darf = _rechte_des(current_user)
    return {"bereiche": dashboard_bereiche.erlaubte_bereiche(ist_admin, darf)}


@router.get("/dashboard/bereich/{name}")
async def get_dashboard_bereich(name: str, nur_meine: bool = False,
                                current_user: User = Depends(get_current_user)):
    """Ein Dashboard: „Zu erledigen“ und Kennzahlen, jede Zahl nur mit ihrem
    Leserecht (`dashboard_bereiche.BEREICHE`). 404 fuer einen unbekannten
    Bereich, 403 ohne Recht auf ihn - **vor** jeder Rechnung.
    ``nur_meine`` wirkt nur im Verkauf (Belege des Nutzers)."""
    if name not in dashboard_bereiche.BEREICHE:
        raise HTTPException(status_code=404, detail="Unbekannter Bereich")
    ist_admin, darf = _rechte_des(current_user)
    if not dashboard_bereiche.bereich_erlaubt(name, ist_admin, darf):
        raise HTTPException(status_code=403, detail="Keine Berechtigung für diesen Bereich")
    return await dashboard_bereiche.bereich(
        get_db(), name, nutzer_id=current_user.id, darf=darf, nur_meine=nur_meine)


@router.get("/dashboard/glocke")
async def get_dashboard_glocke(nur_meine: bool = False,
                               current_user: User = Depends(get_current_user)):
    """Die dringenden Aufgaben für die Glocke im Kopf (`dashboard_bereiche.GLOCKE`),
    nur aus erlaubten Bereichen und je Zeile mit ihrem Recht. **Nie 403** - die
    Glocke fragt auf jeder Seite, ohne Rechte kommt eine leere Antwort.
    ``nur_meine`` wirkt nur im Verkauf."""
    ist_admin, darf = _rechte_des(current_user)
    return await dashboard_bereiche.glocke(
        get_db(), nutzer_id=current_user.id, ist_admin=ist_admin, darf=darf,
        nur_meine=nur_meine)
