"""
Customer Routes für das ERP-System.

Pure CRUD + history + analytics endpoints. Heavy data-shaping helpers live in
``routes.helpers.entities`` and the per-customer analytics logic lives in
``services.customer_analytics`` so this module stays focused on HTTP wiring.
"""
from datetime import datetime, timezone
from typing import List, Literal, Optional

from pydantic import BaseModel
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import JSONResponse

from models import (
    Address, ContactPerson, ContactPersonCreate, Customer, CustomerCreate, CustomerHistory,
    CustomerHistoryCreate, DeliveryAddressCreate, User, UserRole,
)
from services.customer_analytics import (
    aggregate_products_from_invoices,
    build_documents_timeline,
    compute_sales_stats,
    rechnung_zaehlt,
)
from .helpers import (
    MAX_LISTE, STANDARD_LISTE, alle_dokumente, uebersicht,
    load_cliche_multipliers,
    user_has_permission,
    auskunft,
    kunden as kundenhilfe,
    loeschen,
    generate_customer_number,
    generate_interessent_number,
    get_current_user,
    get_db,
    parse_customer_from_mongo,
    prepare_customer_for_mongo,
    suchmuster,
)

import logging

router = APIRouter()

# `STANDARD_LISTE` und `MAX_LISTE` kommen seit AUDIT.md #41 aus
# `helpers/listen` - dort stehen sie fuer alle Uebersichten an einer Stelle.

logger = logging.getLogger(__name__)


async def _protect_warehouse_flag(db, payload: dict, customer_id: str | None) -> None:
    """`is_internal_warehouse` gegen die Außenwelt abdichten (in-place).

    Das Lager legt sich seit 2026-08-12 selbst an
    (`services/logistics_service.ensure_warehouse_customer`); die Checkbox im
    Kundenformular gibt es nicht mehr. Zwei Dinge müssen deshalb hier passieren:

    * Niemand kann das Kennzeichen über die API **setzen** — sonst gäbe es
      wieder zwei Lager, und der Bestand hinge an zwei IDs.
    * Beim Bearbeiten des Lagers darf es nicht **verloren** gehen. Das Formular
      schickt das Feld nicht mehr mit; ohne diesen Schutz würde ein simples
      „Speichern" am Lager-Kunden die Markierung stillschweigend löschen und den
      gesamten Bestand unauffindbar machen.
    """
    existing = None
    if customer_id:
        existing = await db.customers.find_one(
            {"id": customer_id}, {"_id": 0, "is_internal_warehouse": 1}
        )
    payload["is_internal_warehouse"] = bool((existing or {}).get("is_internal_warehouse"))


# ============================================================================
# CUSTOMER CRUD ROUTES
# ============================================================================

@router.get("/customers/internal-warehouse", response_model=Customer)
async def get_internal_warehouse_customer(current_user: User = Depends(get_current_user)):
    """Das eigene Lager. Existiert immer — wird beim ersten Zugriff angelegt."""
    from services.logistics_service import ensure_warehouse_customer
    doc = await ensure_warehouse_customer(get_db())
    return Customer(**parse_customer_from_mongo(doc))


#: Der Eintrag „ICH" in der Vertreterauswahl: der Kunde wird selbst betreut.
VERTRETER_ICH = "ICH"


async def mit_vertreternamen(db, kunden: list) -> list:
    """Den Namen des Handelsvertreters als ``sales_representative_name``
    neben die ID legen - ein Zugriff fuer alle Kunden, nicht einer je Kunde.

    Seit 2026-09-25 steht am Kunden die **ID** (AUDIT.md #85, #48). Ein Wert,
    der keine Partner-ID ist ("ICH", ein nicht zugeordneter Altname), kommt
    unveraendert zurueck - so bleibt Altbestand lesbar, wie bei
    ``nutzer.anzeigename``.
    """
    ids = {k.get("sales_representative") for k in kunden} - {None, "", VERTRETER_ICH}
    namen = {}
    if ids:
        async for partner in db.commission_partners.find(
                {"id": {"$in": sorted(ids)}}, {"_id": 0, "id": 1, "name": 1}):
            namen[partner["id"]] = partner.get("name") or ""
    for kunde in kunden:
        wert = kunde.get("sales_representative")
        kunde["sales_representative_name"] = namen.get(wert, wert) if wert else None
    return kunden


async def _vertreter_pruefen(db, wert, bisher=None) -> None:
    """Nur "ICH", nichts oder ein bestehender, nicht gesperrter Partner.

    Ein unveraenderter Wert geht immer durch - sonst liesse sich ein Kunde mit
    einem nicht zugeordneten Altnamen nicht mehr speichern.
    """
    if wert in (None, "", VERTRETER_ICH) or wert == bisher:
        return
    partner = await db.commission_partners.find_one(
        {"id": wert}, {"_id": 0, "id": 1, "geloescht_am": 1})
    if not partner:
        raise HTTPException(
            status_code=422,
            detail="Unbekannter Handelsvertreter - bitte aus der Liste waehlen.")
    if partner.get("geloescht_am"):
        raise HTTPException(
            status_code=409,
            detail="Dieser Handelsvertreter ist geloescht und kann keinem Kunden "
                   "mehr zugeordnet werden.")


@router.post("/customers", response_model=Customer)
async def create_customer(customer_data: CustomerCreate, current_user: User = Depends(get_current_user)):
    """Create a new customer"""
    db = get_db()

    customer_dict = prepare_customer_for_mongo(customer_data.dict())
    await _protect_warehouse_flag(db, customer_dict, None)
    await _vertreter_pruefen(db, customer_dict.get("sales_representative"))

    # Die Nummer erst nach allen Pruefungen (CLAUDE.md §5.3). Bis 2026-09-28
    # stand sie vor der Vertreterpruefung, und jede Absage liess eine Luecke.
    if not customer_dict.get("customer_number"):
        # Interessenten haben ihren eigenen Kreis (INT-) - wie bei
        # `quick-create`. Bis 2026-09-28 bekam ein Interessent hier eine
        # K-Nummer, fiel damit aus dem DATEV-Export (dort ausgenommen) und
        # bekam bei der Umwandlung eine zweite.
        if customer_dict.get("customer_type") == "interessent":
            customer_dict["customer_number"] = await generate_interessent_number()
        else:
            customer_dict["customer_number"] = await generate_customer_number()

    customer = Customer(**customer_dict)
    await db.customers.insert_one(customer.dict(exclude={"sales_representative_name"}))
    return Customer(**(await mit_vertreternamen(db, [customer.dict()]))[0])


class InteressentSchnellanlage(BaseModel):
    """Rumpf von `POST /customers/quick-create` (seit 2026-11-26).

    Pflicht ist nur der Firmenname (fehlt er, wie bisher 400). Die
    Rechnungsanschrift ist optional; kommt sie, laeuft sie durch
    `DeliveryAddressCreate` (Strasse, PLZ, Ort Pflicht, nicht leer) und wird
    als `Address` gespeichert - dasselbe Modell, mit dem der Kunde gelesen wird
    (CLAUDE.md 7). Vorher nahm der Endpunkt ein freies ``dict`` und kannte nur
    den Namen; auf dem Angebot stand dann keine Anschrift.

    Ebenso optional ein **Ansprechpartner** (`contact`, seit 2026-11-26):
    geprueft ueber `ContactPersonCreate` (Funktion Pflicht, E-Mail ueber
    `EmailStr` - die Eingangspruefung des Kundenformulars), mindestens ein
    Name. Sein Name steht zusaetzlich als Vor-/Nachname am Kunden - daraus
    druckt das Angebot „z.Hd.“ (`pdf_service._format_customer`), wie bei
    einem im Kundenformular erfassten Namen.
    """
    company: Optional[str] = None
    billing_address: Optional[DeliveryAddressCreate] = None
    contact: Optional[ContactPersonCreate] = None


@router.post("/customers/quick-create")
async def quick_create_customer(data: InteressentSchnellanlage, current_user: User = Depends(get_current_user)):
    """Quick-create a customer as Interessent (lead): Name, optional die
    Rechnungsanschrift (CLAUDE.md 5.1b)."""
    db = get_db()

    company = (data.company or "").strip()
    if not company:
        raise HTTPException(status_code=400, detail="Firmenname erforderlich")
    billing_address = (Address(address_type="billing", is_default=True,
                               **data.billing_address.model_dump()).model_dump()
                       if data.billing_address else None)
    kontakte, vorname, nachname = [], "", ""
    if data.contact is not None:
        vorname = (data.contact.first_name or "").strip()
        nachname = (data.contact.last_name or "").strip()
        if not (vorname or nachname):
            raise HTTPException(status_code=422,
                                detail="contact: der Ansprechpartner braucht einen Namen")
        felder = data.contact.model_dump()
        felder.update(first_name=vorname, last_name=nachname, is_primary=True,
                      email=str(data.contact.email) if data.contact.email else None)
        kontakte = [ContactPerson(**felder).model_dump()]

    interessent_number = await generate_interessent_number()
    # Ein Datum, kein ISO-Text (seit 2026-11-24, CLAUDE.md 5.10): die Liste
    # sortiert `created_at` absteigend, und MongoDB stellt jedes Datum vor
    # jeden Text - der neue Interessent stand hinter allen anderen Kunden und
    # fiel ab 2.000 Kunden aus der Liste. In der Antwort macht FastAPI daraus
    # wieder ISO-Text.
    now = datetime.now(timezone.utc)

    customer = {
        "id": str(uuid.uuid4()),
        "customer_number": interessent_number,
        "customer_type": "interessent",
        "company": company,
        # Der Name des Ansprechpartners: „z.Hd.“ auf dem Angebot.
        "first_name": vorname,
        "last_name": nachname,
        "billing_address": billing_address,
        "delivery_addresses": [],
        "email_order_confirmation": None,
        "email_invoices": None,
        "contacts": kontakte,
        "payment_terms": "net_30",
        "payment_method": "bank_transfer",
        "vat_id": None,
        "language": "de",
        "sales_representative": None,
        "delivery_times": None,
        "has_loading_dock": False,
        "max_pallet_height": None,
        "pallet_type": "euro_pallet",
        "neutral_labels": False,
        "is_vat_free": False,
        "notes": None,
        "is_active": True,
        "created_at": now,
        "updated_at": now,
    }

    await db.customers.insert_one(customer)
    customer.pop("_id", None)
    return customer


@router.get("/customers/lookup")
async def lookup_customers(q: str = "", limit: int = MAX_LISTE,
                           current_user: User = Depends(get_current_user)):
    """Die Kundenauswahl: **alle** waehlbaren Kunden, je Kunde nur die Felder
    eines Auswahlfelds (seit 2026-11-24, CLAUDE.md §5.10).

    Vorher luden zehn Stellen im Frontend `GET /customers` - hoechstens 2.000
    volle Saetze, neueste zuerst. Ab dem 2.001. Kunden fehlten die aeltesten
    in jeder Auswahl. Hier geht der ganze Stamm hinaus, aber schlank
    (`helpers/kunden.auswahl_zeile`): ohne Adressen, Ansprechpartner und Notizen; ob
    eine Mailadresse da ist, sagt `has_email`. Den vollen Satz laedt eine
    Seite erst fuer den gewaehlten Kunden (`GET /customers/{id}`).

    * Pseudonymisierte fehlen (wie in `get_customers`), **inaktive bleiben
      drin** und tragen `is_active: false` - das Frontend blendet sie ueber
      `waehlbareKunden` aus, ein schon gewaehlter bleibt sichtbar. Der
      Lager-Kunde steht drin (`is_internal_warehouse`).
    * Sortiert nach Anzeigename, deutsch und ohne Gross-/Kleinschreibung
      (`helpers/kunden.sortierschluessel`) - in Python, weil MongoDB den Namen aus
      Firma oder Person erst bilden muesste und eine Kollation am Server
      Umlaute anders stellt als die Suche im Browser.
    * Ohne Pydantic-Modell je Zeile: bei 10.000 Kunden zaehlt jede Millisekunde.
    * `limit` hat `MAX_LISTE` als Vorgabe und Deckel; eine Kappung meldet
      `X-Truncated`, `apiClient.meldeKappung` zeigt sie an.
    """
    db = get_db()
    filter_ = {"geloescht_am": None}
    if q.strip():
        muster = suchmuster(q)
        filter_ = {"$and": [filter_, {"$or": [
            {"company": muster}, {"customer_number": muster},
            {"first_name": muster}, {"last_name": muster},
            {"billing_address.city": muster}, {"billing_address.postal_code": muster}]}]}
    limit = max(1, min(limit, MAX_LISTE))
    zeilen = [kundenhilfe.auswahl_zeile(k) async for k in
              db.customers.find(filter_, kundenhilfe.AUSWAHL_PROJEKTION)]
    kopf = {"X-Total-Count": str(len(zeilen))}
    if len(zeilen) > limit:
        kopf["X-Truncated"] = "true"
    # Direkt als JSON: die Zeilen tragen nur Text, Wahrheitswerte und `None`.
    # `jsonable_encoder` ginge sonst jedes der 14 Felder jeder Zeile einzeln
    # durch - bei 10.000 Kunden etwa die Haelfte der Antwortzeit.
    return JSONResponse(kundenhilfe.auswahl_sortiert(zeilen)[:limit], headers=kopf)


#: Wo die Kundenliste sucht (seit 2026-11-24): neben Nummer und Namen auch
#: Ort und PLZ der Rechnungsanschrift und die Mailadressen - Stammfelder und
#: Ansprechpartner. Ein Kunde hat kein Feld `email`/`city` (CLAUDE.md §5.1a).
KUNDENSUCHE_FELDER = (
    "customer_number", "company", "first_name", "last_name",
    "billing_address.city", "billing_address.postal_code",
    "email_order_confirmation", "email_invoices", "contacts.email",
)

#: Deutsch, ohne Ruecksicht auf Gross-/Kleinschreibung und Umlaute:
#: "Ärmel" steht bei "A", "bäcker" vor "Clausen". Eine Kollation braucht kein
#: Recht ueber `find` hinaus - `wawi_app` (nur `readWrite`, §8) darf sie.
NAMENS_KOLLATION = {"locale": "de", "strength": 1}


def _kundensuche(q: str) -> dict:
    """Jedes Wort muss in einem der Felder vorkommen ("müller dortmund").

    Die Laengengrenze prueft `suchmuster` am ganzen Begriff; jedes Wort geht
    danach einzeln durch denselben Helfer (maskiert, ohne Gross-/Klein).
    """
    if not (q or "").strip():
        return {}
    suchmuster(q)
    woerter = q.split()
    bedingungen = [{"$or": [{feld: suchmuster(wort)} for feld in KUNDENSUCHE_FELDER]}
                   for wort in woerter]
    return bedingungen[0] if len(bedingungen) == 1 else {"$and": bedingungen}


def _als_text(feld: str) -> dict:
    """Ein Feld als getrimmter Text - kein Text (fehlt, `None`) wird leer."""
    return {"$trim": {"input": {"$cond": [
        {"$eq": [{"$type": f"${feld}"}, "string"]}, f"${feld}", ""]}}}


#: Der Anzeigename als Sortierfeld: Firma, sonst "Nachname Vorname". Eine
#: Firma aus Leerzeichen zaehlt als leer.
_ANZEIGENAME = {"$let": {
    "vars": {"firma": _als_text("company"),
             "person": {"$trim": {"input": {"$concat": [
                 _als_text("last_name"), " ", _als_text("first_name")]}}}},
    "in": {"$cond": [{"$gt": [{"$strLenCP": "$$firma"}, 0]}, "$$firma", "$$person"]},
}}


async def _kunden_nach_name(db, filter_: dict, skip: int, limit: int) -> list:
    """Eine Seite, sortiert nach Anzeigename - in MongoDB, damit `skip` und
    `limit` zur Sortierung passen.

    Ohne Namen ganz unten (§5.1a: leere Werte stehen unten). Kundennummer und
    `id` brechen Gleichstand, sonst stuende bei zwei gleichnamigen Kunden einer
    auf zwei Seiten und der andere auf keiner.
    """
    pipeline = [
        {"$match": filter_},
        {"$addFields": {"_sortname": _ANZEIGENAME}},
        {"$addFields": {"_ohne_namen": {"$cond": [
            {"$gt": [{"$strLenCP": "$_sortname"}, 0]}, 0, 1]}}},
        {"$sort": {"_ohne_namen": 1, "_sortname": 1, "customer_number": 1, "id": 1}},
        {"$skip": skip},
        {"$limit": limit},
        {"$project": {"_id": 0, "_sortname": 0, "_ohne_namen": 0}},
    ]
    return await db.customers.aggregate(
        pipeline, collation=NAMENS_KOLLATION).to_list(limit)


@router.get("/customers", response_model=List[Customer])
async def get_customers(antwort: Response, q: str = "", skip: int = 0,
                        limit: int = STANDARD_LISTE, geloescht: bool = False,
                        sortierung: Literal["neueste", "name"] = "neueste",
                        current_user: User = Depends(get_current_user)):
    """Kundenliste.

    **Die Kappung ist nicht mehr still** (AUDIT.md #20): vorher standen hier
    fest `limit(500)` mit `sort created_at desc`. Ab dem 501. Kunden fehlten
    die **aeltesten** in jeder Auswahlliste - fuer einen Altkunden liess sich
    kein Beleg mehr anlegen, und niemand sah, warum. Jetzt sagt der Header
    `X-Truncated`, dass etwas fehlt, und `q`/`skip` kommen an den Rest.

    **Seitenweise** (seit 2026-11-24): die Kundenliste blaettert in Seiten zu
    50 mit `sortierung=name` (Anzeigename A-Z, deutsch). Die Vorgabe bleibt
    `neueste` (`created_at` absteigend) - andere Aufrufer haengen daran. `q`
    sucht in `KUNDENSUCHE_FELDER`, jedes Wort muss vorkommen.
    """
    db = get_db()
    skip = max(0, skip)
    limit = max(1, min(limit, MAX_LISTE))

    filter_ = _kundensuche(q)

    # Pseudonymisierte Kunden stehen nicht mehr zur Wahl (AUDIT.md #18): der
    # Satz ist gesperrt, ein neuer Beleg darf nicht auf ihn laufen. Ueber
    # `?geloescht=true` sind sie weiter auffindbar - die Auskunft und die
    # Belegkette brauchen sie.
    # `{"geloescht_am": None}`, **nicht** `$exists: False`: das Feld steht im
    # Modell und wird beim Anlegen als `None` mitgeschrieben - `$exists` waere
    # dann fuer *jeden* Kunden falsch. Die Abfrage auf `None` trifft beides,
    # fehlendes Feld und ausdrueckliches `null`.
    if not geloescht:
        filter_ = ({"$and": [filter_, {"geloescht_am": None}]}
                   if filter_ else {"geloescht_am": None})

    gesamt = await db.customers.count_documents(filter_)
    antwort.headers["X-Total-Count"] = str(gesamt)
    if gesamt > skip + limit:
        antwort.headers["X-Truncated"] = "true"

    if sortierung == "name":
        customers = await _kunden_nach_name(db, filter_, skip, limit)
    else:
        # `id` bricht Gleichstand: importierte Kunden tragen oft dasselbe
        # `created_at`, und ohne feste Reihenfolge ueberlappten die Seiten.
        customers = await (db.customers.find(filter_, {"_id": 0})
                           .sort([("created_at", -1), ("id", 1)])
                           .skip(skip).limit(limit).to_list(limit))
    await mit_vertreternamen(db, customers)
    result = []
    for customer in customers:
        try:
            result.append(Customer(**parse_customer_from_mongo(customer)))
        except Exception as e:
            # Ein Dokument mit Legacy-Wert verschwand hier **stumm** aus der Liste
            # (AUDIT.md #33) - waehrend z. B. der DATEV-Export es roh liest und
            # weiter exportiert. Jetzt steht es wenigstens im Log.
            #
            # Einen Platzhalter mitzuliefern, wie der Befund vorschlaegt, geht
            # hier **nicht**: der Endpunkt haengt an einem `response_model`, und
            # ein unvollstaendiges Objekt liesse die *ganze* Liste mit 500
            # scheitern - schlimmer als der stille Ausfall eines Eintrags.
            logger.warning("customer %s laesst sich nicht lesen: %s", customer.get("id"), e)
            continue
    return result


@router.get("/customers/{customer_id}", response_model=Customer)
async def get_customer(customer_id: str, current_user: User = Depends(get_current_user)):
    """Get a specific customer"""
    db = get_db()

    customer = await db.customers.find_one({"id": customer_id})
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    await mit_vertreternamen(db, [customer])
    return Customer(**parse_customer_from_mongo(customer))


@router.put("/customers/{customer_id}", response_model=Customer)
async def update_customer(customer_id: str, customer_data: CustomerCreate, current_user: User = Depends(get_current_user)):
    """Update a customer"""
    db = get_db()

    existing_customer = await db.customers.find_one({"id": customer_id})
    if not existing_customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    loeschen.assert_nicht_pseudonymisiert(existing_customer, "Dieser Kunde")
    update_data = prepare_customer_for_mongo(customer_data.dict())
    update_data["updated_at"] = datetime.now(timezone.utc)
    await _protect_warehouse_flag(db, update_data, customer_id)
    await _vertreter_pruefen(db, update_data.get("sales_representative"),
                             existing_customer.get("sales_representative"))

    if not update_data.get("customer_number"):
        update_data["customer_number"] = existing_customer.get("customer_number")

    await db.customers.update_one({"id": customer_id}, {"$set": update_data})

    customer = await db.customers.find_one({"id": customer_id})
    await mit_vertreternamen(db, [customer])
    return Customer(**parse_customer_from_mongo(customer))


@router.delete("/customers/{customer_id}")
async def delete_customer(customer_id: str, current_user: User = Depends(get_current_user)):
    """Delete a customer (admin only)"""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")

    db = get_db()
    target = await db.customers.find_one({"id": customer_id}, {"_id": 0, "is_internal_warehouse": 1})
    if (target or {}).get("is_internal_warehouse"):
        # Am Lager hängt der gesamte Bestand (packing_items.customer_id).
        raise HTTPException(
            status_code=400,
            detail="Das eigene Lager kann nicht gelöscht werden – daran hängt der Lagerbestand.",
        )

    kunde = await db.customers.find_one({"id": customer_id}, {"_id": 0})
    if not kunde:
        raise HTTPException(status_code=404, detail="Customer not found")

    # Loeschen heisst pseudonymisieren, sobald ein Beleg daran haengt
    # (AUDIT.md #18). Vorher verschwand der Stammsatz und die Belege behielten
    # Name, Anschrift und Ansprechpartner - die Rechtslage auf den Kopf
    # gestellt.
    return await loeschen.loesche_geschaeftspartner(
        db, sammlung="customers", satz=kunde,
        fundstellen=auskunft.KUNDE,
        werte=[customer_id, kunde.get("customer_number")],
        pseudonym=loeschen.kunde_pseudonym,
    )


@router.get("/customers/{customer_id}/export")
async def export_customer(customer_id: str, current_user: User = Depends(get_current_user)):
    """Auskunft nach Art. 15 DSGVO zu einem Kunden (AUDIT.md #39).

    Liefert alles, was die Anwendung zu dieser Person fuehrt - Stammsatz,
    Kontakthistorie, Dateiliste und die komplette Belegkette - als
    JSON-Datei, dazu die Angaben nach Art. 15 (Empfaenger, Speicherdauer)
    und eine ehrliche Liste dessen, was diese Auskunft **nicht** finden kann.

    **Nur Administratoren.** Der Modul-Waechter liesse einen GET schon bei
    `can_view_master_data` durch - das haben die meisten Mitarbeiter. Ein
    vollstaendiges Dossier auf einen Klick ist aber etwas anderes als die
    Kundenmaske: es buendelt, was sonst ueber ein Dutzend Ansichten verteilt
    ist. Die Auskunft zu erteilen ist ausserdem eine Handlung des Betreibers,
    nicht Alltagsarbeit.
    """
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")

    db = get_db()
    kunde = await db.customers.find_one({"id": customer_id}, {"_id": 0})
    if not kunde:
        raise HTTPException(status_code=404, detail="Customer not found")

    # Gesucht wird ueber ID **und** Kundennummer: der Laufzettel kennt nur die
    # Nummer (`running_sheets` fuehrt keine `customer_id`).
    merkmale = [customer_id, kunde.get("customer_number")]
    daten, unvollstaendig = await auskunft.sammle(db, auskunft.KUNDE, merkmale)

    inhalt = auskunft.auskunft(
        art="kunde",
        betroffener={
            "id": customer_id,
            "kundennummer": kunde.get("customer_number"),
            "bezeichnung": kunde.get("company") or " ".join(
                filter(None, [kunde.get("first_name"), kunde.get("last_name")])).strip(),
        },
        daten=daten, unvollstaendig=unvollstaendig, gesucht_nach=merkmale,
    )
    return auskunft.als_download(
        inhalt, auskunft.dateiname("kunde", kunde.get("customer_number") or customer_id))


@router.post("/customers/bulk-delete")
async def bulk_delete_customers(customer_ids: List[str], current_user: User = Depends(get_current_user)):
    """Bulk delete customers (admin only)"""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")

    # Das Lager bleibt auch beim Massenlöschen stehen (siehe delete_customer).
    # **Jeder Kunde einzeln über denselben Weg** (AUDIT.md #18): ein
    # `delete_many` hätte die Belege mit allen Klarnamen stehen lassen, und
    # genau das war der Befund.
    db = get_db()
    ergebnisse = {"geloescht": [], "pseudonymisiert": []}
    for customer_id in customer_ids:
        kunde = await db.customers.find_one({"id": customer_id}, {"_id": 0})
        if not kunde or kunde.get("is_internal_warehouse"):
            continue
        ergebnis = await loeschen.loesche_geschaeftspartner(
            db, sammlung="customers", satz=kunde,
            fundstellen=auskunft.KUNDE,
            werte=[customer_id, kunde.get("customer_number")],
            pseudonym=loeschen.kunde_pseudonym,
        )
        ergebnisse[ergebnis["art"]].append(customer_id)

    weg, pseudo = len(ergebnisse["geloescht"]), len(ergebnisse["pseudonymisiert"])
    return {
        "message": (f"{weg} vollstaendig geloescht, {pseudo} pseudonymisiert "
                    f"(daran haengen Belege)"),
        "deleted_count": weg + pseudo,
        **ergebnisse,
    }


@router.post("/customers/{customer_id}/delivery-addresses")
async def add_delivery_address(customer_id: str, address: DeliveryAddressCreate,
                               current_user: User = Depends(get_current_user)):
    """Lieferadresse anlegen und mit ID zurueckgeben.

    Die Eingabe laeuft durch `DeliveryAddressCreate`, der gespeicherte Eintrag
    durch `Address` - dasselbe Modell, mit dem der Kunde gelesen wird
    (AUDIT.md #127). Vorher kam ein freies Objekt direkt in den Kundensatz.
    """
    db = get_db()
    customer = await db.customers.find_one({"id": customer_id})
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    # Wie beim Bearbeiten: ein gesperrter Satz nimmt nichts mehr an (§5.12a).
    loeschen.assert_nicht_pseudonymisiert(customer, "Dieser Kunde")

    new_address = Address(address_type="delivery", is_default=False,
                          **address.model_dump()).model_dump()

    await db.customers.update_one(
        {"id": customer_id},
        {"$push": {"delivery_addresses": new_address}},
    )
    return new_address


# ============================================================================
# CUSTOMER HISTORY ROUTES
# ============================================================================

@router.post("/customers/{customer_id}/history", response_model=CustomerHistory)
async def create_customer_history(customer_id: str, history_data: CustomerHistoryCreate, current_user: User = Depends(get_current_user)):
    """Add history entry for a customer"""
    db = get_db()

    customer = await db.customers.find_one({"id": customer_id})
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    history = CustomerHistory(**history_data.dict(), user_id=current_user.id)
    await db.customer_history.insert_one(history.dict())
    return history


@router.get("/customers/{customer_id}/history", response_model=List[CustomerHistory])
async def get_customer_history(customer_id: str, antwort: Response,
                               skip: int = 0, limit: int = STANDARD_LISTE,
                               current_user: User = Depends(get_current_user)):
    """Kontakthistorie eines Kunden."""
    # Kappung nicht mehr stillschweigend (AUDIT.md #41).
    history = await uebersicht(get_db(), "customer_history",
                               {"customer_id": customer_id}, antwort=antwort,
                               skip=skip, limit=limit, sortierung="timestamp")
    return [CustomerHistory(**item) for item in history]


@router.delete("/customers/{customer_id}/history/{history_id}")
async def delete_customer_history(customer_id: str, history_id: str, current_user: User = Depends(get_current_user)):
    """Delete a history entry"""
    result = await get_db().customer_history.delete_one({"id": history_id, "customer_id": customer_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="History entry not found")
    return {"message": "History entry deleted successfully"}


# ============================================================================
# CUSTOMER DATA ROUTES
# ============================================================================

async def _ensure_customer_exists(customer_id: str) -> None:
    if not await get_db().customers.find_one({"id": customer_id}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Customer not found")


#: Was die Umsatzauswertung je Beleg braucht - keine Anhaenge, keine PDFs.
_UMSATZ_FELDER = {
    "_id": 0, "id": 1, "status": 1, "is_storno": 1, "items": 1,
    "transport_costs": 1, "invoice_date": 1, "credit_date": 1, "due_date": 1,
    "created_at": 1, "payments": 1, "invoice_number": 1, "credit_note_number": 1,
    "original_invoice_id": 1,
}


#: Umsatz, offene Posten und gekaufte Artikel sind Buchhaltungszahlen. Der
#: Kunden-Router haengt am Modul `master_data`; ohne diese Pruefung saehe sie
#: jeder, der Kunden pflegen darf - wie vorher das Dashboard (AUDIT.md #131).
UMSATZ_RECHT = "can_view_accounting"


def _assert_umsatz_recht(user: User) -> None:
    if not user_has_permission(user, UMSATZ_RECHT):
        raise HTTPException(status_code=403, detail=f"Berechtigung fehlt: {UMSATZ_RECHT}")


async def _umsatz_belege(db, customer_id: str) -> tuple:
    """Kunde, Klischee-Faktoren, Rechnungen und Gutschriften - vollstaendig.

    Bis 2026-10-07 mit ``limit(500)``: ab der 501. Rechnung war der Umsatz
    still zu niedrig (AUDIT.md #41 - was summiert wird, wird nie gekappt).
    """
    kunde = await db.customers.find_one({"id": customer_id}, {"_id": 0})
    if not kunde:
        raise HTTPException(status_code=404, detail="Customer not found")
    rechnungen = await alle_dokumente(db, "invoices", {"customer_id": customer_id},
                                      projektion=_UMSATZ_FELDER, zweck="Der Kundenumsatz")
    gutschriften = await alle_dokumente(db, "credit_notes", {"customer_id": customer_id},
                                        projektion=_UMSATZ_FELDER, zweck="Der Kundenumsatz")
    return kunde, await load_cliche_multipliers(db), rechnungen, gutschriften


@router.get("/customers/{customer_id}/sales")
async def get_customer_sales(customer_id: str, current_user: User = Depends(get_current_user)):
    """Umsatz des Kunden (`services/customer_analytics.compute_sales_stats`):
    netto aus denselben Betraegen wie Rechnungsliste und DATEV, ohne Entwuerfe
    und Stornos, abzueglich Gutschriften, nach Rechnungsdatum."""
    _assert_umsatz_recht(current_user)
    kunde, faktoren, rechnungen, gutschriften = await _umsatz_belege(get_db(), customer_id)
    return {"customer_id": customer_id,
            **compute_sales_stats(rechnungen, gutschriften, kunde, faktoren)}


@router.get("/customers/{customer_id}/products")
async def get_customer_products(customer_id: str, current_user: User = Depends(get_current_user)):
    """Gekaufte Artikel des Kunden, je Produkt und Artikelnummer."""
    _assert_umsatz_recht(current_user)
    kunde, faktoren, rechnungen, _gutschriften = await _umsatz_belege(get_db(), customer_id)
    products = aggregate_products_from_invoices(rechnungen, faktoren)
    return {
        "customer_id": customer_id,
        "products": products,
        "unique_products": len(products),
        "total_orders": len([r for r in rechnungen if rechnung_zaehlt(r)]),
    }


@router.get("/customers/{customer_id}/documents")
async def get_customer_documents(customer_id: str, current_user: User = Depends(get_current_user)):
    """Belegverlauf des Kunden (Reiter „Druckdaten“).

    Betraege wie im Reiter „Umsaetze“ und nur mit demselben Recht: der Router
    haengt an `master_data`, Rechnungsbetraege sind Buchhaltung. Ohne das
    Recht bleibt die Liste, `amount` ist `None`. Bis 2026-10-07 kamen die
    Betraege aus `gross_total` (immer 0) und nur die letzten 100 Rechnungen.
    """
    db = get_db()
    kunde, faktoren, invoices, credit_notes = await _umsatz_belege(db, customer_id)
    packing_lists = await alle_dokumente(db, "packing_lists",
                                         {"customer_id": customer_id},
                                         zweck="Die Belegzeitachse")

    documents = build_documents_timeline(
        invoices, credit_notes, packing_lists, kunde, faktoren,
        mit_betraegen=user_has_permission(current_user, UMSATZ_RECHT))

    return {
        "customer_id": customer_id,
        "documents": documents,
        "total_documents": len(documents),
        "document_types": {
            "invoices": len([d for d in documents if d["type"] == "invoice"]),
            "credit_notes": len([d for d in documents if d["type"] == "credit_note"]),
            "packing_lists": len([d for d in documents if d["type"] == "packing_list"]),
        },
    }
