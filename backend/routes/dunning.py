"""
Mahnwesen: Mahnungen je Rechnung (`/dunning-processes…`) und Mahnlaeufe je
Kunde (`/dunning-runs…`).

Bis 2026-12-10 Teil von `routes/invoices.py`. Der Router haengt am
Modul-Waechter `accounting` (`main_router.py`, CLAUDE.md 5.8).
"""
import asyncio
import re
import uuid

from fastapi import APIRouter, HTTPException, Depends, Body, Response
from datetime import datetime, timezone, timedelta

from models import (
    User,
    DunningProcess, DunningProcessCreate, DunningRun, DUNNING_LEVEL_NUMBER,
)
from .helpers import (
    as_id, as_ids,
    get_db, get_current_user,
    generate_dunning_number,
    inline_pdf,
    invoice_gross, invoice_totals,
    STANDARD_LISTE, alle_dokumente, jahr_filter, such_filter, uebersicht,
    uebersicht_filter,
)
from utils.format import kunden_anzeige
from utils.liefertermine import als_speicherdatum, deutsche_zeit

router = APIRouter()


# ============================================================================
# DUNNING ROUTES (Phase 5 - Mahnwesen)
# ============================================================================

# Mahnstufen-Reihenfolge und Konfiguration
DUNNING_LEVEL_ORDER = ["zahlungserinnerung", "first_reminder", "second_reminder", "final_notice"]
DUNNING_LEVEL_LABELS = {
    "zahlungserinnerung": "Zahlungserinnerung",
    "first_reminder": "1. Mahnung",
    "second_reminder": "2. Mahnung",
    "final_notice": "Letzte Mahnung",
    "legal_action": "Rechtliche Schritte",
}
DUNNING_FEE_MAP = {
    "zahlungserinnerung": 0.0,
    "first_reminder": 5.0,
    "second_reminder": 10.0,
    "final_notice": 15.0,
    "legal_action": 25.0,
}
DUNNING_INTERVAL_DAYS = 6  # Tage zwischen Mahnstufen


def _get_next_dunning_level(existing_dunnings: list) -> str | None:
    """Berechnet die nächste Mahnstufe basierend auf bestehenden Mahnungen."""
    if not existing_dunnings:
        return "zahlungserinnerung"
    levels_sent = [d.get("dunning_level") for d in existing_dunnings]
    for level in DUNNING_LEVEL_ORDER:
        if level not in levels_sent:
            return level
    return None  # Alle Stufen durchlaufen


def _get_next_dunning_date(existing_dunnings: list) -> datetime | None:
    """Berechnet das nächste erlaubte Mahndatum (6 Tage nach letzter Mahnung)."""
    if not existing_dunnings:
        return None  # Sofort möglich
    last = max(existing_dunnings, key=lambda d: str(d.get("created_at", "")))
    last_date = last.get("dunning_date") or last.get("created_at")
    if isinstance(last_date, str):
        try:
            last_date = datetime.fromisoformat(last_date.replace('Z', '+00:00'))
        except (ValueError, TypeError):
            last_date = None
    if last_date and last_date.tzinfo is None:
        last_date = last_date.replace(tzinfo=timezone.utc)
    if last_date:
        return last_date + timedelta(days=DUNNING_INTERVAL_DAYS)
    return None


def _ueberfaellig_filter(jetzt: datetime) -> dict:
    """Welche Rechnung gemahnt werden kann - eine Regel fuer Zusammenfassung,
    Arbeitsliste und Mahnlauf (CLAUDE.md 5.6c).

    Nur ``sent``/``overdue``: ein Endstand (``paid``, ``storniert``, §5.6a)
    und ein Entwurf werden nie gemahnt, ein Storno-Beleg auch nicht.
    """
    return {"status": {"$in": ["sent", "overdue"]}, "due_date": {"$lt": jetzt},
            "is_storno": {"$ne": True}}


def _als_zeitpunkt(wert) -> datetime | None:
    """Gespeicherter Zeitpunkt (datetime oder ISO-Text) mit Zeitzone UTC."""
    if isinstance(wert, str):
        try:
            wert = datetime.fromisoformat(wert.replace('Z', '+00:00'))
        except (ValueError, TypeError):
            return None
    if not isinstance(wert, datetime):
        return None
    return wert if wert.tzinfo else wert.replace(tzinfo=timezone.utc)


def _naechste_stufe(bestehende: list) -> str | None:
    """Die naechste Stufe einer Rechnung: `_get_next_dunning_level`, dazu
    ``None``, wenn sie schon "Rechtliche Schritte" hat (Stufe 5, nur ueber den
    Einzel-Endpunkt erreichbar) - darueber gibt es keine Stufe mehr."""
    if any(d.get("dunning_level") == "legal_action" for d in bestehende):
        return None
    return _get_next_dunning_level(bestehende)


@router.get("/dunning-processes/summary")
async def get_dunning_summary(current_user: User = Depends(get_current_user)):
    """Zusammenfassung: Anzahl offene Mahnfälle, Gesamtbeträge, nach Stufe."""
    db = get_db()
    today = datetime.now(timezone.utc)

    # Zaehlung und Summe muessen vollstaendig sein (AUDIT.md #41) - eine
    # Kennzahl, die nur die ersten 5.000 Belege kennt, ist keine Kennzahl.
    overdue = await alle_dokumente(
        db, "invoices", _ueberfaellig_filter(today),
        zweck="Die Mahn-Zusammenfassung")

    total_overdue_count = len(overdue)
    total_overdue_amount = 0.0
    for inv in overdue:
        # Eine Wahrheit fuer alle Betraege (AUDIT.md #17): mit Klischee und
        # mit dem Steuerfall des Kunden - so wie es auf dem Beleg steht.
        total_overdue_amount += await invoice_gross(db, inv)

    # Mahnungen nach Stufe
    all_dunnings = await alle_dokumente(db, "dunning_processes", {},
                                        zweck="Die Mahn-Zusammenfassung")
    level_counts = {}
    for d in all_dunnings:
        lvl = d.get("dunning_level", "unknown")
        level_counts[lvl] = level_counts.get(lvl, 0) + 1

    return {
        "total_overdue_invoices": total_overdue_count,
        "total_overdue_amount": round(total_overdue_amount, 2),
        "dunning_count_by_level": level_counts,
        "total_dunnings": len(all_dunnings),
    }


@router.get("/dunning-processes/overdue-invoices")
async def get_overdue_invoices_enhanced(current_user: User = Depends(get_current_user)):
    """Überfällige Rechnungen mit automatischer Mahnstufen-Empfehlung."""
    db = get_db()
    today = datetime.now(timezone.utc)

    # Die Arbeitsliste des Mahnwesens: wer hier gekappt wird, wird nie
    # gemahnt (AUDIT.md #41).
    overdue_invoices = await alle_dokumente(
        db, "invoices", _ueberfaellig_filter(today),
        zweck="Die Liste der ueberfaelligen Rechnungen")

    # Batch: Alle Kunden und Mahnungen laden
    customer_ids = list(set(inv.get("customer_id") for inv in overdue_invoices if inv.get("customer_id")))
    invoice_ids = [inv["id"] for inv in overdue_invoices]

    # Die beiden Nachladungen haengen an der Groesse der Grundmenge, nicht an
    # einer festen Zahl (AUDIT.md #41): sonst faellt genau der Kunde weg,
    # dessen Rechnung ueberfaellig ist.
    customers_map = {}
    if customer_ids:
        customers = await db.customers.find(
            {"id": {"$in": customer_ids}}, {"_id": 0}).to_list(len(customer_ids))
        for c in customers:
            customers_map[c["id"]] = c

    all_dunnings = await alle_dokumente(
        db, "dunning_processes", {"invoice_id": {"$in": invoice_ids}},
        zweck="Die Liste der ueberfaelligen Rechnungen") if invoice_ids else []
    dunnings_by_invoice = {}
    for d in all_dunnings:
        dunnings_by_invoice.setdefault(d["invoice_id"], []).append(d)

    # Die Frist, die ein heute angelegter Mahnlauf setzen wuerde - fuer den
    # Hinweis im Dialog, ohne die Regel in der Oberflaeche nachzubauen.
    frist_heute = als_speicherdatum(
        deutsche_zeit(today).date() + timedelta(days=DUNNING_INTERVAL_DAYS)).isoformat()

    result = []
    for invoice in overdue_invoices:
        due_date = invoice.get("due_date")
        if isinstance(due_date, str):
            due_date = datetime.fromisoformat(due_date.replace('Z', '+00:00'))
        elif due_date and due_date.tzinfo is None:
            due_date = due_date.replace(tzinfo=timezone.utc)
        if not due_date:
            continue

        days_overdue = (today - due_date).days
        # "Tage offen" im Mahnbrief zaehlt ab dem Rechnungsdatum (so die
        # Muster der Betreiberin), "ueberfaellig" in der Arbeitsliste ab der
        # Faelligkeit.
        rechnungsdatum = _als_zeitpunkt(invoice.get("invoice_date")) or due_date
        days_open = (today - rechnungsdatum).days
        gross_total = await invoice_gross(db, invoice)
        paid_amount = invoice.get("paid_amount") or 0
        remaining = round(gross_total - paid_amount, 2)
        if remaining <= 0:
            continue

        customer = customers_map.get(invoice.get("customer_id"), {})
        # `company`, nicht `company_name` (AUDIT.md #130) - Firmenkunden
        # standen hier namenlos, weil Kunden das Feld gar nicht haben.
        customer_name = kunden_anzeige(customer, "Unbekannt")

        inv_dunnings = dunnings_by_invoice.get(invoice["id"], [])
        inv_dunnings.sort(key=lambda d: str(d.get("created_at", "")))

        # Dieselbe Regel wie der Mahnlauf, sonst bietet der Dialog eine
        # Rechnung an, die `POST /dunning-runs` ablehnt.
        next_level = _naechste_stufe(inv_dunnings)
        next_date = _get_next_dunning_date(inv_dunnings)
        can_dun_now = next_date is None or today >= next_date

        last_dunning = inv_dunnings[-1] if inv_dunnings else None
        last_level = last_dunning.get("dunning_level") if last_dunning else None
        last_date = last_dunning.get("created_at") if last_dunning else None

        result.append({
            "invoice_id": invoice["id"],
            "invoice_number": invoice.get("invoice_number"),
            "customer_id": invoice.get("customer_id"),
            "customer_name": customer_name,
            "due_date": due_date.isoformat() if hasattr(due_date, 'isoformat') else str(due_date),
            "due_amount": remaining,
            "gross_total": gross_total,
            "days_overdue": days_overdue,
            "days_open": days_open,
            "existing_dunnings": len(inv_dunnings),
            "last_dunning_level": last_level,
            "last_dunning_date": last_date,
            "suggested_next_level": next_level,
            "suggested_next_fee": DUNNING_FEE_MAP.get(next_level, 0) if next_level else 0,
            "next_dunning_date": next_date.isoformat() if next_date and hasattr(next_date, 'isoformat') else None,
            "can_create_dunning": can_dun_now and next_level is not None,
            "all_levels_exhausted": next_level is None,
            # Fuer den Dialog des Mahnlaufs (CLAUDE.md 5.6c).
            "invoice_date": invoice.get("invoice_date"),
            "run_payment_deadline": frist_heute,
        })

    result.sort(key=lambda x: x["days_overdue"], reverse=True)
    return result


@router.post("/dunning-processes")
async def create_dunning_process_v2(dunning_data: DunningProcessCreate, current_user: User = Depends(get_current_user)):
    """Mahnung erstellen mit sequentieller Validierung und Auto-Konfiguration."""
    db = get_db()

    invoice = await db.invoices.find_one({"id": dunning_data.invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Rechnung nicht gefunden")
    if invoice.get("status") == "paid":
        raise HTTPException(status_code=400, detail="Rechnung ist bereits bezahlt")

    due_date = invoice.get("due_date")
    if isinstance(due_date, str):
        due_date = datetime.fromisoformat(due_date.replace('Z', '+00:00'))
    elif due_date and due_date.tzinfo is None:
        due_date = due_date.replace(tzinfo=timezone.utc)
    if not due_date:
        raise HTTPException(status_code=400, detail="Rechnung hat kein Fälligkeitsdatum")

    today = datetime.now(timezone.utc)
    days_overdue = (today - due_date).days
    if days_overdue <= 0:
        raise HTTPException(status_code=400, detail="Rechnung ist noch nicht überfällig")

    # Bestehende Mahnungen laden
    existing = await db.dunning_processes.find(
        {"invoice_id": dunning_data.invoice_id}, {"_id": 0}
    ).to_list(100)
    existing.sort(key=lambda d: d.get("created_at", ""))

    # Sequentielle Validierung
    requested_level = dunning_data.dunning_level
    if hasattr(requested_level, 'value'):
        requested_level = requested_level.value

    expected_next = _get_next_dunning_level(existing)
    if expected_next is None:
        raise HTTPException(status_code=400, detail="Alle Mahnstufen bereits durchlaufen")

    # Prüfe ob Stufe übersprungen wird
    if requested_level in DUNNING_LEVEL_ORDER:
        req_idx = DUNNING_LEVEL_ORDER.index(requested_level)
        exp_idx = DUNNING_LEVEL_ORDER.index(expected_next)
        if req_idx > exp_idx:
            raise HTTPException(
                status_code=400,
                detail=f"Mahnstufe '{DUNNING_LEVEL_LABELS.get(requested_level)}' kann nicht übersprungen werden. Nächste erwartete Stufe: {DUNNING_LEVEL_LABELS.get(expected_next)}"
            )

    # 6-Tage-Intervall prüfen
    next_date = _get_next_dunning_date(existing)
    if next_date and today < next_date:
        days_remaining = (next_date - today).days
        raise HTTPException(
            status_code=400,
            detail=f"Nächste Mahnung erst ab {next_date.strftime('%d.%m.%Y')} möglich ({days_remaining} Tag(e) verbleibend)"
        )

    # Gebühr bestimmen
    dunning_fee = DUNNING_FEE_MAP.get(requested_level, 0)
    if dunning_data.dunning_fee and dunning_data.dunning_fee > 0:
        dunning_fee = dunning_data.dunning_fee

    # Bruttobetrag - aus derselben Quelle wie PDF, XML und DATEV (AUDIT.md #17)
    gross_total = await invoice_gross(db, invoice)
    paid_amount = invoice.get("paid_amount") or 0
    remaining = round(gross_total - paid_amount, 2)

    # Verzugszinsen (9,12% p.a. ab 30 Tage Verzug, BGB §288)
    interest_amount = 0.0
    if days_overdue > 30:
        interest_rate = 9.12 / 365 / 100
        interest_amount = round(remaining * interest_rate * (days_overdue - 30), 2)

    # Kundenname
    customer = await db.customers.find_one({"id": invoice.get("customer_id")}, {"_id": 0})
    # Ueber `kunden_anzeige` (AUDIT.md #130): die Mahnung trug bei jedem
    # Firmenkunden einen leeren Namen - Kunden haben `company`, nicht
    # `company_name`.
    customer_name = kunden_anzeige(customer, "Unbekannt")

    dunning_number = await generate_dunning_number()

    dunning_process = DunningProcess(
        dunning_number=dunning_number,
        invoice_id=dunning_data.invoice_id,
        invoice_number=invoice.get("invoice_number"),
        customer_id=invoice.get("customer_id"),
        customer_name=customer_name,
        dunning_level=requested_level,
        due_amount=remaining,
        dunning_fee=dunning_fee,
        interest_amount=interest_amount,
        days_overdue=days_overdue,
        notes=dunning_data.notes,
        created_by=current_user.id,
    )

    await db.dunning_processes.insert_one(dunning_process.dict())

    # Rechnungsstatus auf overdue setzen
    if invoice.get("status") != "overdue":
        await db.invoices.update_one(
            {"id": dunning_data.invoice_id},
            {"$set": {"status": "overdue", "updated_at": datetime.now(timezone.utc)}}
        )

    return dunning_process


@router.get("/dunning-processes")
async def get_all_dunning_processes(antwort: Response, q: str = "", jahr: int = 0,
                                    skip: int = 0, limit: int = STANDARD_LISTE,
                                    current_user: User = Depends(get_current_user)):
    """Mahnungen - Kappung siehe `helpers/listen` (AUDIT.md #41)."""
    db = get_db()
    filter_ = uebersicht_filter(
        such_filter(q, ("dunning_number", "customer_name", "invoice_number")),
        jahr_filter(jahr, "dunning_number"),
    )
    processes = await uebersicht(db, "dunning_processes", filter_, antwort=antwort,
                                 skip=skip, limit=limit)
    return [DunningProcess(**p) for p in processes]


@router.get("/dunning-processes/invoice/{invoice_id}")
async def get_dunning_history(invoice_id: str, current_user: User = Depends(get_current_user)):
    """Mahnhistorie für eine bestimmte Rechnung."""
    db = get_db()
    dunnings = await db.dunning_processes.find(
        {"invoice_id": invoice_id}, {"_id": 0}
    ).sort("created_at", 1).to_list(100)
    return [DunningProcess(**d) for d in dunnings]


@router.get("/dunning-processes/{dunning_id}/pdf")
async def get_dunning_pdf(dunning_id: str, current_user: User = Depends(get_current_user)):
    """Der Mahnbrief zu einer Mahnung (CLAUDE.md 5.6c).

    Steht die Mahnung in einem Mahnlauf, kommt **dessen** Brief - mit allen
    Rechnungen des Laufs, so wie er beim Kunden ankam. Altbestand und
    Mahnungen aus dem Einzel-Endpunkt bekommen denselben Brief mit genau
    dieser einen Rechnung.
    """
    db = get_db()
    dunning = await db.dunning_processes.find_one({"id": dunning_id}, {"_id": 0})
    if not dunning:
        raise HTTPException(status_code=404, detail="Mahnung nicht gefunden")

    if dunning.get("dunning_run_id"):
        lauf = await db.dunning_runs.find_one({"id": dunning["dunning_run_id"]}, {"_id": 0})
        if lauf:
            return await _mahnlauf_pdf(db, lauf)

    if not await db.invoices.find_one({"id": dunning.get("invoice_id")}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Zugehörige Rechnung nicht gefunden")

    gemahnt = _als_zeitpunkt(dunning.get("dunning_date") or dunning.get("created_at"))
    tag = deutsche_zeit(gemahnt).date() if gemahnt else None
    frist = dunning.get("payment_deadline") or (
        als_speicherdatum(tag + timedelta(days=DUNNING_INTERVAL_DAYS)) if tag else None)
    kontext = await _mahnbrief_kontext(
        db, customer_id=dunning.get("customer_id"), customer_name=dunning.get("customer_name"),
        prozesse=[dunning], datum=als_speicherdatum(tag) if tag else None, frist=frist,
        angelegt_von=dunning.get("created_by"))
    nummer = re.sub(r"[^\w.-]", "", dunning.get("dunning_number") or dunning_id[:8])
    level_label = DUNNING_LEVEL_LABELS.get(dunning.get("dunning_level"), "Mahnung")
    return await _mahnbrief_antwort(db, kontext, f"{level_label}_{nummer}.pdf")


@router.get("/dunning-processes/{dunning_id}")
async def get_single_dunning(dunning_id: str, current_user: User = Depends(get_current_user)):
    """Einzelne Mahnung abrufen."""
    db = get_db()
    dunning = await db.dunning_processes.find_one({"id": dunning_id}, {"_id": 0})
    if not dunning:
        raise HTTPException(status_code=404, detail="Mahnung nicht gefunden")
    return DunningProcess(**dunning)


# ============================================================================
# MAHNLAUF JE KUNDE (CLAUDE.md 5.6c)
# ============================================================================
#
# Ein Brief je Kunde mit allen Rechnungen, die gemahnt werden. Der Lauf
# (`dunning_runs`) buendelt; je Rechnung entsteht weiter eine Mahnung
# (`dunning_processes`) mit eigener MH-Nummer und eigener Stufe. Mahngebuehr
# und Verzugszinsen gibt es im Mahnlauf nicht mehr (Entscheidung der
# Betreiberin) - der Einzel-Endpunkt oben rechnet sie fuer Altaufrufer weiter.

#: Wie lange nach einer Mahnung dieselbe Rechnung nicht erneut in einen Lauf
#: kommt: ein Doppelklick legte sonst sofort die naechste Stufe an. Derselbe
#: Gedanke wie der Wiederholungsschutz beim Versand (CLAUDE.md 5.9a).
MAHNLAUF_WIEDERHOLSCHUTZ = timedelta(seconds=60)

#: Ein Lauf je Kunde zur Zeit: Pruefen (welche Stufe ist dran?) und Anlegen
#: liegen sonst zwischen mehreren `await`, und zwei gleichzeitige Laeufe
#: legten dieselbe Stufe zweimal an. Im Prozess, wie Login- und Versandbremse
#: (`--workers 1`, CLAUDE.md 5.8).
_MAHNLAUF_SPERREN: dict = {}


async def _unterzeichner(db, angelegt_von) -> dict | None:
    """Der Zugang, der den Lauf angelegt hat - fuer die Unterschrift.

    Ueber die ID; Altbestand traegt mitunter noch die E-Mail-Adresse
    (CLAUDE.md 5.11). Beim Lesen aufgeloest, nicht am Beleg gespeichert.
    """
    if not angelegt_von or not isinstance(angelegt_von, str):
        return None
    felder = {"_id": 0, "salutation": 1, "first_name": 1, "last_name": 1}
    return (await db.users.find_one({"id": angelegt_von}, felder)
            or await db.users.find_one({"email": angelegt_von}, felder))


async def _mahnbrief_kontext(db, *, customer_id, customer_name, prozesse: list,
                             datum, frist, angelegt_von) -> dict:
    """Was `pdf_service.generate_dunning_html` braucht, aus Mahnungen und
    Rechnungen.

    Netto, MwSt und Brutto je Rechnung aus `invoice_totals` - nie selbst
    gerechnet (CLAUDE.md 7). "Tage offen" und "bereits gezahlt" stehen an der
    Mahnung, so wie sie beim Anlegen waren: der Brief aendert sich beim
    erneuten Oeffnen nicht. Altbestand ohne Zahlungsstand nimmt den der
    Rechnung.
    """
    ids = [p.get("invoice_id") for p in prozesse if p.get("invoice_id")]
    rechnungen = {}
    if ids:
        for r in await db.invoices.find({"id": {"$in": ids}}, {"_id": 0}).to_list(len(ids)):
            rechnungen[r["id"]] = r

    zeilen = []
    for prozess in prozesse:
        rechnung = rechnungen.get(prozess.get("invoice_id"))
        bezahlt = prozess.get("paid_amount")
        if rechnung:
            netto, steuer, brutto, _gruppen = await invoice_totals(db, rechnung)
            if bezahlt is None:
                bezahlt = rechnung.get("paid_amount") or 0
            datum_rechnung = rechnung.get("invoice_date")
        else:
            # Die Rechnung fehlt (nur direkt in der Datenbank moeglich, das
            # Loeschen sperren die Mahnungen): die Zeile bleibt mit dem, was
            # die Mahnung selbst weiss.
            bezahlt = bezahlt or 0
            netto, steuer = 0.0, 0.0
            brutto = (prozess.get("due_amount") or 0) + bezahlt
            datum_rechnung = None
        zeilen.append({
            "datum": datum_rechnung,
            "beleg_nr": prozess.get("invoice_number") or (rechnung or {}).get("invoice_number"),
            "netto": netto, "steuer": steuer, "brutto": brutto, "bezahlt": bezahlt,
            "tage_offen": prozess.get("days_overdue"),
            "stufe": DUNNING_LEVEL_NUMBER.get(prozess.get("dunning_level"), 1),
        })
    zeilen.sort(key=lambda z: (str(z["datum"] or ""), str(z["beleg_nr"] or "")))

    kunde = None
    if customer_id:
        kunde = await db.customers.find_one({"id": customer_id}, {"_id": 0})
    if not kunde:
        kunde = {"company": customer_name}

    return {"kunde": kunde, "zeilen": zeilen, "datum": datum, "frist": frist,
            "unterzeichner": await _unterzeichner(db, angelegt_von)}


async def _mahnbrief_antwort(db, kontext: dict, dateiname: str) -> Response:
    from services import pdf_service

    company_settings = await db.company_settings.find_one({}, {"_id": 0})
    if company_settings:
        pdf_service.set_company_info(company_settings)
    pdf = pdf_service.generate_pdf_bytes(pdf_service.generate_dunning_html(kontext))
    # `inline_pdf`: der Browser zeigt den Brief im neuen Tab an, statt ihn in
    # den Download-Ordner zu legen (Frontend: `utils/downloadFile.openPdfInNewTab`).
    return inline_pdf(pdf, dateiname)


async def _mahnlauf_pdf(db, lauf: dict) -> Response:
    ids = lauf.get("dunning_ids") or []
    prozesse = await db.dunning_processes.find(
        {"id": {"$in": ids}}, {"_id": 0}).to_list(len(ids)) if ids else []
    if not prozesse:
        raise HTTPException(status_code=404, detail="Zum Mahnlauf gibt es keine Mahnungen mehr")
    kontext = await _mahnbrief_kontext(
        db, customer_id=lauf.get("customer_id"), customer_name=lauf.get("customer_name"),
        prozesse=prozesse, datum=lauf.get("run_date"), frist=lauf.get("payment_deadline"),
        angelegt_von=lauf.get("created_by"))
    kundennummer = re.sub(r"[^\w.-]", "", str((kontext["kunde"] or {}).get("customer_number") or ""))
    tag = _als_zeitpunkt(lauf.get("run_date"))
    teile = ["Mahnlauf", kundennummer, tag.strftime("%Y-%m-%d") if tag else ""]
    return await _mahnbrief_antwort(db, kontext, "_".join(t for t in teile if t) + ".pdf")


@router.post("/dunning-runs")
async def create_dunning_run(data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Mahnlauf fuer einen Kunden: ein Brief, je Rechnung eine Mahnung.

    Rumpf ``{customer_id, invoice_ids?}``. Ohne ``invoice_ids`` alle
    ueberfaelligen, nicht bezahlten Rechnungen des Kunden, die noch eine
    Stufe vor sich haben (dieselbe Regel wie die Arbeitsliste). Mit
    ``invoice_ids`` genau diese - ist eine davon nicht mahnbar, 400 mit ihrer
    Nummer, statt sie still wegzulassen.

    Je Rechnung die naechste Stufe (`_naechste_stufe`), Mahngebuehr und Zinsen
    0, Frist = Datum des Laufs + `DUNNING_INTERVAL_DAYS`. Die MH-Nummern werden
    erst nach allen Pruefungen gezogen (CLAUDE.md 5.3).
    """
    db = get_db()
    customer_id = as_id(data.get("customer_id"), "customer_id")
    auswahl = None
    if data.get("invoice_ids") is not None:
        auswahl = list(dict.fromkeys(as_ids(data.get("invoice_ids"), "invoice_ids")))
        if not auswahl:
            raise HTTPException(status_code=400, detail="Keine Rechnung für den Mahnlauf ausgewählt")

    kunde = await db.customers.find_one({"id": customer_id}, {"_id": 0})
    if not kunde:
        raise HTTPException(status_code=404, detail="Kunde nicht gefunden")

    sperre = _MAHNLAUF_SPERREN.setdefault(customer_id, asyncio.Lock())
    async with sperre:
        jetzt = datetime.now(timezone.utc)
        lauftag = deutsche_zeit(jetzt).date()
        filter_ = {**_ueberfaellig_filter(jetzt), "customer_id": customer_id}
        if auswahl is not None:
            filter_["id"] = {"$in": auswahl}
        rechnungen = await alle_dokumente(db, "invoices", filter_, zweck="Der Mahnlauf")

        bestehende = {}
        if rechnungen:
            for d in await alle_dokumente(
                    db, "dunning_processes",
                    {"invoice_id": {"$in": [r["id"] for r in rechnungen]}},
                    zweck="Der Mahnlauf"):
                bestehende.setdefault(d["invoice_id"], []).append(d)

        kandidaten = []
        for rechnung in rechnungen:
            faellig = _als_zeitpunkt(rechnung.get("due_date"))
            frueher = sorted(bestehende.get(rechnung["id"], []),
                             key=lambda d: str(d.get("created_at", "")))
            stufe = _naechste_stufe(frueher)
            if not faellig or stufe is None:
                continue
            brutto = await invoice_gross(db, rechnung)
            bezahlt = rechnung.get("paid_amount") or 0
            offen = round(brutto - bezahlt, 2)
            if offen <= 0:
                continue
            kandidaten.append({"rechnung": rechnung, "faellig": faellig, "stufe": stufe,
                               "offen": offen, "bezahlt": bezahlt, "frueher": frueher,
                               "rechnungsdatum": _als_zeitpunkt(rechnung.get("invoice_date")) or faellig})

        if auswahl is not None:
            gefunden = {k["rechnung"]["id"] for k in kandidaten}
            fehlt = [i for i in auswahl if i not in gefunden]
            if fehlt:
                nummern = {r["id"]: r.get("invoice_number") for r in await db.invoices.find(
                    {"id": {"$in": fehlt}}, {"_id": 0, "id": 1, "invoice_number": 1}
                ).to_list(len(fehlt))}
                raise HTTPException(status_code=400, detail=(
                    "Nicht mahnbar (nicht überfällig, bezahlt, storniert, alle Stufen "
                    "durchlaufen oder anderer Kunde): "
                    + ", ".join(nummern.get(i) or "unbekannte Rechnung" for i in fehlt)))
        if not kandidaten:
            raise HTTPException(status_code=400,
                                detail="Der Kunde hat keine überfällige Rechnung, die gemahnt werden kann")

        grenze = jetzt - MAHNLAUF_WIEDERHOLSCHUTZ
        eben_erst = [k["rechnung"].get("invoice_number") or k["rechnung"]["id"] for k in kandidaten
                     if any((_als_zeitpunkt(d.get("created_at")) or grenze) > grenze
                            for d in k["frueher"])]
        if eben_erst:
            raise HTTPException(status_code=409, detail=(
                "Zu " + ", ".join(eben_erst) + " wurde vor weniger als einer Minute gemahnt. "
                "Bitte die Liste neu laden, bevor ein weiterer Mahnlauf angelegt wird."))

        customer_name = kunden_anzeige(kunde, "Unbekannt")
        run_id = str(uuid.uuid4())
        run_date = als_speicherdatum(lauftag)
        frist = als_speicherdatum(lauftag + timedelta(days=DUNNING_INTERVAL_DAYS))

        prozesse = []
        for k in kandidaten:
            rechnung = k["rechnung"]
            prozess = DunningProcess(
                dunning_number=await generate_dunning_number(),
                invoice_id=rechnung["id"],
                invoice_number=rechnung.get("invoice_number"),
                customer_id=customer_id,
                customer_name=customer_name,
                dunning_level=k["stufe"],
                dunning_date=jetzt,
                due_amount=k["offen"],
                dunning_fee=0.0,
                interest_amount=0.0,
                # "Tage offen" ab dem Rechnungsdatum, wie in den Mustern der
                # Betreiberin (36 bzw. 58 Tage) - nicht ab der Faelligkeit.
                days_overdue=(lauftag - deutsche_zeit(k["rechnungsdatum"]).date()).days,
                created_by=current_user.id,
                dunning_run_id=run_id,
                payment_deadline=frist,
                paid_amount=k["bezahlt"],
            )
            await db.dunning_processes.insert_one(prozess.dict())
            prozesse.append(prozess)
            # Bedingt: eine Zahlung, die zwischen Lesen und Schreiben gebucht
            # wurde (`paid`), darf der Lauf nicht wieder auf "ueberfaellig"
            # setzen. (`$in` statt des blanken Werts: `tests/test_versandstatus`
            # sucht jedes geschriebene "sent".)
            await db.invoices.update_one(
                {"id": rechnung["id"], "status": {"$in": ["sent"]}},
                {"$set": {"status": "overdue", "updated_at": jetzt}})

        lauf = DunningRun(
            id=run_id,
            customer_id=customer_id,
            customer_name=customer_name,
            dunning_ids=[p.id for p in prozesse],
            invoice_ids=[p.invoice_id for p in prozesse],
            run_date=run_date,
            payment_deadline=frist,
            level=max((k["stufe"] for k in kandidaten),
                      key=lambda stufe: DUNNING_LEVEL_NUMBER.get(stufe, 0)),
            created_by=current_user.id,
            created_at=jetzt,
        )
        # Erst die Mahnungen, dann der Lauf: scheitert dieser Schritt, zeigen
        # die Mahnungen auf einen fehlenden Lauf und ihr PDF faellt auf den
        # Brief zu genau dieser Rechnung zurueck - nichts geht verloren.
        await db.dunning_runs.insert_one(lauf.dict())

    antwort = lauf.dict()
    antwort["invoice_numbers"] = [p.invoice_number for p in prozesse]
    return antwort


async def _rechnungsnummern_der_laeufe(db, laeufe: list) -> dict:
    """``{run_id: [Rechnungsnummer, ...]}`` - ein Zugriff fuer alle Laeufe."""
    ids = [i for lauf in laeufe for i in (lauf.get("dunning_ids") or [])]
    if not ids:
        return {}
    nummern = {}
    for d in await db.dunning_processes.find(
            {"id": {"$in": ids}}, {"_id": 0, "id": 1, "invoice_number": 1}).to_list(len(ids)):
        nummern[d["id"]] = d.get("invoice_number")
    return {lauf["id"]: [nummern[i] for i in (lauf.get("dunning_ids") or []) if nummern.get(i)]
            for lauf in laeufe}


@router.get("/dunning-runs")
async def get_dunning_runs(antwort: Response, customer_id: str = "",
                           skip: int = 0, limit: int = STANDARD_LISTE,
                           current_user: User = Depends(get_current_user)):
    """Mahnlaeufe, neueste zuerst; ``?customer_id=`` fuer einen Kunden.
    Kappung siehe `helpers/listen` (AUDIT.md #41)."""
    db = get_db()
    filter_ = {"customer_id": customer_id} if customer_id else {}
    laeufe = await uebersicht(db, "dunning_runs", filter_, antwort=antwort,
                              skip=skip, limit=limit)
    nummern = await _rechnungsnummern_der_laeufe(db, laeufe)
    ergebnis = []
    for lauf in laeufe:
        eintrag = DunningRun(**lauf).dict()
        eintrag["invoice_numbers"] = nummern.get(lauf["id"], [])
        ergebnis.append(eintrag)
    return ergebnis


@router.get("/dunning-runs/{run_id}/pdf")
async def get_dunning_run_pdf(run_id: str, current_user: User = Depends(get_current_user)):
    """Der Mahnbrief des Laufs (CLAUDE.md 5.6c), `inline`."""
    db = get_db()
    lauf = await db.dunning_runs.find_one({"id": run_id}, {"_id": 0})
    if not lauf:
        raise HTTPException(status_code=404, detail="Mahnlauf nicht gefunden")
    return await _mahnlauf_pdf(db, lauf)


@router.get("/dunning-runs/{run_id}")
async def get_dunning_run(run_id: str, current_user: User = Depends(get_current_user)):
    """Ein Mahnlauf samt seinen Mahnungen."""
    db = get_db()
    lauf = await db.dunning_runs.find_one({"id": run_id}, {"_id": 0})
    if not lauf:
        raise HTTPException(status_code=404, detail="Mahnlauf nicht gefunden")
    ids = lauf.get("dunning_ids") or []
    prozesse = await db.dunning_processes.find(
        {"id": {"$in": ids}}, {"_id": 0}).to_list(len(ids)) if ids else []
    eintrag = DunningRun(**lauf).dict()
    eintrag["dunnings"] = [DunningProcess(**p).dict() for p in prozesse]
    eintrag["invoice_numbers"] = [p.get("invoice_number") for p in prozesse if p.get("invoice_number")]
    return eintrag
