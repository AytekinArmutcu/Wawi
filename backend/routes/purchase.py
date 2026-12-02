"""
Purchase Routes für das ERP-System
Enthält: Purchase Inquiries, Purchase Orders, Purchase Folders, Order Folders, Production Plan
"""
from contextlib import AsyncExitStack
from fastapi import APIRouter, HTTPException, Depends, Body, Response
from typing import List, Dict, Any
from datetime import date, datetime, timezone
import logging
import uuid

from pymongo.errors import DuplicateKeyError

from models import (
    User, UserRole,
    PurchaseInquiry, PurchaseInquiryCreate,
    PurchaseOrder, PurchaseOrderUpdate, QuoteItem,
    PurchaseFolder, PurchaseFolderCreate, PurchaseFolderUpdate,
    OrderFolder, OrderFolderCreate, OrderFolderUpdate,
    ProductionPlanEntry, ProductionPlanEntryUpdate
)
from models.common import ItemVariant
from pydantic import ValidationError
from utils.preiszeilen import fuer_folgebeleg
from utils.preiszeilen_pflicht import fehlende_angaben as fehlende_preisangaben
from utils.kalkulationszeilen import (FELDNAMEN, GANZZAHLEN, identitaet_schuetzen,
                                      ohne_verschachtelung, zahlen_der_zeile)
from utils.mail_guard import clean_attachment, clean_recipient, clean_subject
from utils.laufzettel import lieferanten_hinweise, sprache_des_lieferanten
from .helpers.versandschutz import Versandschutz, versandschutz
from .helpers.notizen import interne_notiz, sammelnotiz
from .helpers.verkaeufer import verkaeufer_aus_einkaufsanfrage, verkaeufer_fuer_ab
from .helpers.kundenartikel import (ergaenze_kunden_artikelnummern,
                                    merke_kunden_artikelnummern)
from .helpers.ab_anlage import ab_aus_angebot, ab_anhaengen, vorhandene_ab_des_angebots
from .helpers.artikel_verknuepfung import (auto_link_articles, ohne_produkt,
                                           spez_geaendert, verknuepfung_uebernehmen)
from .helpers import (
    ab_bestaetigen, angebot_bestellt, angebote_der_bestellung,
    loeschen,
    filter_update, lesbare, validiere_gegen, INQUIRY_GESPERRT,
    assert_keine_negativen_betraege,
    ab_anlage_sperre, quote_id_of,
    as_ids, optional_id,
    get_db, get_current_user, generate_order_number, get_transport_webhook_url,
    get_price_calc_webhook_url, maskiere_webhook,
    generate_purchase_inquiry_number, generate_project_number,
    gesetzte_projektnummer, projektnummer_der_anfrage,
    load_cliche_multipliers, belegfracht, adopt_inline_attachments,
    resolve_attachment_contents,
    filter_attachments_by_file_ids, resolve_selected_print_files,
    inline_pdf, bestellung_der_ab_filter,
    reserviere_quellen, gib_quellen_frei, assert_mail_versendet, suchmuster,
    loese_sammelbeleg_auf, BESTELLUNG_RUECKFALL,
    bewahre_serverfelder, positionsnotizen_pruefen,
    markiere_versendet, protokoll, protokolliere, absender_des_nutzers, absender_anzeige, protokolliere_viele,
    pruefe_empfaenger,
    laufzettel_zu_beleg,
    empfaenger_liste, erlaubte_adressen, pruefe_empfaenger_liste, vorschau_empfaenger,
    assert_ordner_zuweisbar, Ordnerart, ordner_routen,
    steuer_kunde, steuersatz, mit_namen,
    STANDARD_LISTE, alle_dokumente, jahr_filter, such_filter, uebersicht,
    uebersicht_filter,
)
from utils.rpt import ohne_ek_preis, rpt_der_einkaufsposition
from utils.pricing import (ohne_verkaufspreis, bestellsumme, bestellsummen, sum_cliche, recalculate_totals,
                           effective_quantity)
from utils.format import komma_text, masse_text
from utils.boxen import BoxenFehler, boxen_pruefen, boxen_summe, stueck_text
from utils.kalenderwoche import liefer_kw
from utils.liefertermine import (kopffelder_der_termine, lieferzeit_der_variante,
                                  termine_aus_formular, termine_bei_bestellt,
                                  termine_bei_kw_verschiebung)

router = APIRouter()

logger = logging.getLogger(__name__)

#: Aus diesen Staenden geht eine Bestellung nicht mehr in einen Sammelbeleg -
#: sie ist beim Lieferanten, unterwegs oder selbst schon zusammengefuehrt.
#: Die Liste steht an *einer* Stelle und wird sowohl fuer die Meldung als auch
#: fuer den Filter des Reservierungs-Updates benutzt (AUDIT.md #15).
NICHT_KOMBINIERBARE_BESTELLSTATUS = ("ordered", "delivered", "completed", "merged")


# Felder, die eine Einkaufsanfrage in die verknüpfte Verkaufsanfrage zurückspiegelt.
#
# Die Verkaufsanfrage führt die Spezifikation: `PurchaseInquiryDetailPage` baut
# Anzeige und Bearbeiten-Formular aus deren Positionen auf. Ohne Rückspiegelung
# landet eine im Einkauf geänderte Farbanzahl zwar in der Einkaufsanfrage, wird
# aber nie angezeigt und beim nächsten Öffnen wieder überschrieben.
SYNC_PURCHASE_TO_SALES_FIELDS = (
    # einkaufsseitig erfasst
    "cliche_costs", "delivery_time_min", "delivery_time_max",
    "supplier_id", "supplier_name",
    # Spezifikation, in der Einkaufsmaske editierbar
    "material", "material_thickness", "print_sides", "color_count",
    "width", "length", "weight_per_1000",
    "bottom_width", "bottom_fold", "header_size", "side_pocket", "folds", "flap",
    "compound_materials",
    "template_id", "template_version", "template_values",
)


# Kern-Spezifikationsfelder, die ein `PUT /purchase-inquiries` nicht durch bloßes
# Weglassen löschen darf.
#
# `PUT` ersetzt `items` als Ganzes; die Bearbeiten-Maske schickt eine explizite
# Feldliste. Fehlt dort ein Feld, verschwand es bisher still aus der
# Einkaufsanfrage — genau so gingen `print_motif` und `material_look` verloren
# (und davor schon einmal `color_count`/`print_sides` über einen anderen Weg).
# Weglassen heißt jetzt „nicht zuständig", Leeren geht weiterhin über einen
# explizit mitgeschickten `None`-Wert.
PRESERVED_ITEM_SPEC_FIELDS = (
    "material", "material_thickness", "material_look",
    "print_sides", "color_count", "print_motif",
    "width", "length", "weight_per_1000",
    "bottom_width", "bottom_fold", "header_size", "side_pocket", "folds", "flap",
    "compound_materials", "staffed_prices",
    "template_id", "template_version", "template_values",
    # Die eigene Kopie der RPT-Angaben (CLAUDE.md 5.5g, seit 2026-11-26):
    # das Anlege-Formular schickt keine - ein Speichern ohne sie loescht sie
    # nicht.
    "rpt_infos",
)


def preserve_omitted_item_fields(new_items, existing_items) -> None:
    """Fehlende Kern-Spezifikationsfelder aus den bestehenden Positionen ergänzen.

    Zuordnung über `id`, ersatzweise über `position_number`. Arbeitet in-place.
    """
    if not new_items or not existing_items:
        return
    by_id = {it.get("id"): it for it in existing_items if isinstance(it, dict) and it.get("id")}
    by_pos = {it.get("position_number"): it for it in existing_items if isinstance(it, dict)}

    for item in new_items:
        if not isinstance(item, dict):
            continue
        old = by_id.get(item.get("id")) or by_pos.get(item.get("position_number"))
        if not old:
            continue
        for key in PRESERVED_ITEM_SPEC_FIELDS:
            if key not in item and key in old:
                item[key] = old[key]


async def resolve_confirmation_items(db, order: dict) -> tuple[list, bool]:
    """Positionen für die Auftragsbestätigung — mit den Preisen aus dem Angebot.

    Die Auftragsbestätigung geht an den **Kunden** und muss deshalb die
    Verkaufspreise des Angebots zeigen. Die Bestellung führt bewusst
    EK-basierte Preise (`convert-to-purchase-order` setzt `total_price` explizit
    aus `purchase_price_per_1000`) — sie taugt nicht als Preisquelle.

    Zuordnung Bestellposition → Angebotsposition:

    * Normalfall: `order.sales_quote_id` + gleiche `position_number`
      (`convert-to-purchase-order` übernimmt die Positionsnummer unverändert).
    * Sammelbestellung: `combine_purchase_orders` nummeriert die Positionen neu
      durch, kopiert die Position aber sonst 1:1 und merkt sich
      `source_order_number`. Über die unveränderte Item-`id` findet man die
      Position in der Ursprungsbestellung zurück — deren `position_number` ist
      die des Angebots, und deren `sales_quote_id` das richtige Angebot. Der
      Kopf der Sammelbestellung zeigt dagegen nur auf das *erste* Angebot und
      wäre für die übrigen Positionen schlicht falsch.

    Positionen ohne auffindbare Angebotsposition bleiben unverändert, damit
    nichts verloren geht.

    **Lagerware** braucht eine Sonderbehandlung: Was der Lagerbestand deckt,
    steht gar nicht in der Bestellung (`convert-to-purchase-order` bestellt nur
    die Fehlmenge). Verkauft ist sie trotzdem — ohne Nachtrag fehlte sie in der
    Auftragsbestätigung, und mit ihr die Schaltfläche „Lagerware auslagern".
    Solche Positionen werden deshalb aus dem Angebot ergänzt, aber **nur einmal
    je Angebot**: bei mehreren Lieferanten entsteht je Bestellung eine eigene
    AB, und die Lagerware darf nicht in jeder davon auftauchen.

    Rückgabe: ``(items, aus_angebot)`` — ``aus_angebot`` ist False, wenn keine
    einzige Position aufgelöst werden konnte (dann gilt die alte Berechnung).
    """
    items = order.get("items") or []
    if not items:
        return [], False

    order_cache: dict[str, dict] = {}
    quote_cache: dict[str, dict] = {}
    resolved_items = []
    any_resolved = False
    # Welche **Angebots**positionen die Bestellung bereits abdeckt. Nicht über
    # die Positionsnummer der Bestellung prüfen: die ist neu vergeben und
    # stimmt mit der des Angebots nicht überein.
    abgedeckte_angebotspositionen: set = set()

    for item in items:
        if not isinstance(item, dict):
            resolved_items.append(item)
            continue

        quote_id = order.get("sales_quote_id") or order.get("quote_id")
        # Die Bestellung nummeriert ihre Positionen fortlaufend (übersprungene
        # Lagerware hinterlässt sonst eine Lücke). Die Nummer im Angebot steht
        # in `quote_position_number`; nur ältere Belege haben sie nicht.
        position = item.get("quote_position_number") or item.get("position_number")

        source_order_number = item.get("source_order_number")
        if source_order_number:
            source_order = order_cache.get(source_order_number)
            if source_order is None:
                source_order = await db.purchase_orders.find_one(
                    {"order_number": source_order_number},
                    {"_id": 0, "sales_quote_id": 1, "quote_id": 1, "items.id": 1,
                     "items.position_number": 1, "items.quote_position_number": 1},
                ) or {}
                order_cache[source_order_number] = source_order
            if source_order:
                quote_id = source_order.get("sales_quote_id") or source_order.get("quote_id") or quote_id
                origin = next(
                    (i for i in source_order.get("items", []) if i.get("id") == item.get("id")),
                    None,
                )
                if origin:
                    position = origin.get("quote_position_number") or origin.get("position_number")

        quote = None
        if quote_id:
            quote = quote_cache.get(quote_id)
            if quote is None:
                quote = await db.sales_quotes.find_one({"id": quote_id}, {"_id": 0}) or {}
                quote_cache[quote_id] = quote

        quote_item = None
        if quote:
            quote_item = next(
                (qi for qi in quote.get("items", []) if qi.get("position_number") == position),
                None,
            )

        if quote_item:
            # Angebotsposition übernehmen, aber die Nummerierung der Bestellung
            # behalten — bei Sammelbestellungen ist sie durchnummeriert.
            # Ohne `offered_spec`: die AB traegt die gewaehlte Spezifikation.
            merged = fuer_folgebeleg(quote_item)
            # Nach der Angebotsposition sortieren, damit die AB dieselbe
            # Reihenfolge hat wie das Angebot, das der Kunde kennt. Die
            # endgültige Nummerierung passiert unten in einem Rutsch.
            merged["_sort"] = (position or 0, item.get("position_number") or 0)
            merged["position_number"] = item.get("position_number")
            # Freigegebene Menge statt angebotener Basismenge (§ effective_quantity)
            merged["quantity"] = effective_quantity(quote_item)
            merged["quote_position_number"] = quote_item.get("position_number")
            abgedeckte_angebotspositionen.add(quote_item.get("position_number"))
            for key in ("source_order_number", "source_customer_id", "source_customer_name"):
                if item.get(key) is not None:
                    merged[key] = item[key]
            resolved_items.append(merged)
            any_resolved = True
        else:
            resolved_items.append(item)

    # ── Lagerware nachtragen ────────────────────────────────────────────
    quote_id = order.get("sales_quote_id") or order.get("quote_id")
    if quote_id:
        quote = quote_cache.get(quote_id)
        if quote is None:
            quote = await db.sales_quotes.find_one({"id": quote_id}, {"_id": 0}) or {}
        offene_lagerware = [
            qi for qi in (quote.get("items") or [])
            if qi.get("is_stock_item") and qi.get("approved") is not False
            and qi.get("position_number") not in abgedeckte_angebotspositionen
        ]
        if offene_lagerware:
            # Trägt eine andere Auftragsbestätigung desselben Angebots die
            # Position schon? Dann nicht doppeln. Verglichen wird über
            # `quote_position_number` — die Nummerierung der AB selbst ist neu
            # vergeben und taugt dafür nicht.
            schon_vergeben = set()
            async for other in db.order_confirmations.find(
                {"sales_quote_id": quote_id},
                {"_id": 0, "items.quote_position_number": 1, "items.position_number": 1},
            ):
                for oi in other.get("items") or []:
                    schon_vergeben.add(oi.get("quote_position_number") or oi.get("position_number"))
            for qi in offene_lagerware:
                if qi.get("position_number") in schon_vergeben:
                    continue
                resolved_items.append({
                    **fuer_folgebeleg(qi),
                    "quantity": effective_quantity(qi),
                    "quote_position_number": qi.get("position_number"),
                    "_sort": (qi.get("position_number") or 0, 0),
                })
                any_resolved = True

    # Fortlaufend durchnummerieren. Die nachgetragene Lagerware trägt ihre
    # Angebotsnummer, die aufgelösten Positionen die der Bestellung — ohne
    # Neuvergabe könnten zwei Positionen dieselbe Nummer tragen.
    resolved_items.sort(key=lambda i: i.get("_sort") or (i.get("position_number") or 0, 0))
    for nummer, entry in enumerate(resolved_items, start=1):
        if isinstance(entry, dict):
            entry.pop("_sort", None)
            entry["position_number"] = nummer
    return resolved_items, any_resolved


async def _abs_bei_bestellt(db, order: dict, angebote: list, current_user) -> list:
    """Die AB(s) zu einer Bestellung, die eben "Bestellt" wurde (CLAUDE.md 5.5e).

    **Eine AB je Angebot** (seit 2026-11-26, Entscheidung des Betreibers).
    Je Angebot hinter der Bestellung (`angebote_der_bestellung` - bei einer
    Sammelbestellung alle, jeder Kunde behaelt seine eigene AB) entscheidet
    `vorhandene_ab_des_angebots`:

    * ``eigene`` - die Bestellung haengt schon an einer AB: bleibt, "Bestaetigt";
    * ``herrenlos`` - die AB aus "Angebot -> AB": **anhaengen ohne
      Deckungspruefung** (sie traegt das ganze Angebot);
    * ``deckend`` - eine AB des Angebots traegt die Positionen dieser
      Bestellung (eine AB je Angebot; Bestand mit Teil-ABs und eine
      Nachproduktion): anhaengen;
    * ``keine_deckt`` - Bestand, nur Teil-ABs anderer Bestellungen: diese
      Bestellung bekommt wie damals ihre eigene (`_ab_aus_bestellung`), sonst
      stuenden ihre Positionen ohne AB da;
    * noch keine AB: **anlegen** ueber alle freigegebenen Positionen des
      Angebots (`ab_aus_angebot`, dieselbe Fassung wie `convert-to-confirmation`).

    Bei einer Sammelbestellung bindet ``purchase_order_id`` die AB an die
    Quellbestellung (der Unique-Index erlaubt je Bestellung eine AB), die
    Sammelbestellung steht in ``purchase_order_ids``. Eine **Quelle ohne
    Angebot** bekommt ihre eigene AB aus ihren Positionen, mit ihrem Kunden,
    in derselben Form. Eine Bestellung ganz ohne Angebot: eine AB an ihr, wie
    bisher.

    Laeuft unter `ab_anlage_sperre` je Angebot (der Aufrufer); vier
    gleichzeitige "Bestellt" - auch verschiedener Bestellungen desselben
    Angebots - ergeben eine AB.
    """
    if not angebote:
        return [await _ab_aus_bestellung(db, order, current_user)]
    quellen = []
    if order.get("merged_from"):
        quellen = await db.purchase_orders.find(
            {"order_number": {"$in": list(order["merged_from"])}}, {"_id": 0},
        ).to_list(len(order["merged_from"]))

    def teil(*teilquellen):
        """Die Bestellung, soweit sie zu diesen Quellen gehoert - als die
        erste Quelle mit den Positionen aller."""
        nummern = {q.get("order_number") for q in teilquellen}
        positionen = [it for it in order.get("items") or [] if isinstance(it, dict)
                      and it.get("source_order_number") in nummern]
        return {**teilquellen[0], "items": positionen}

    ergebnis = []
    for angebots_id in angebote:
        # Mehrere Quellen desselben Angebots (zwei Nachproduktionen, zur
        # Sammelbestellung zusammengefuehrt): **alle** haengen an der einen AB,
        # sonst faende der Wareneingang fuer die Positionen der zweiten keine
        # (`ab_zur_bestellposition` sucht ueber die Quellbestellung).
        eigene_quellen = [q for q in quellen if quote_id_of(q) == angebots_id]
        quelle = eigene_quellen[0] if eigene_quellen else None
        bindung = quelle or order
        weitere = [*eigene_quellen[1:], order] if quelle else []
        basis = teil(*eigene_quellen) if quelle else order
        eigene_ids = [i for i in (order.get("id"), *(q.get("id") for q in eigene_quellen)) if i]
        ab, art = await vorhandene_ab_des_angebots(
            db, angebots_id, eigene_ids,
            [it for it in basis.get("items") or [] if isinstance(it, dict)])
        if art == "keine_deckt":
            ergebnis.append(await _ab_aus_bestellung(db, basis, current_user, weitere=weitere))
            continue
        if art in ("eigene", "herrenlos", "deckend"):
            ab = await ab_anhaengen(db, ab, bindung, weitere)
            await ab_bestaetigen(db, ab.get("id"))
            ergebnis.append(ab)
            continue
        angebot = await db.sales_quotes.find_one({"id": angebots_id}, {"_id": 0})
        if not angebot:
            ergebnis.append(await _ab_aus_bestellung(db, basis, current_user, weitere=weitere))
            continue
        ergebnis.append(await ab_aus_angebot(db, angebot, current_user.id, status="confirmed",
                                             bindung=bindung, weitere=weitere))
    # Quellen ohne Angebot (gemischte Sammelbestellung): je Quelle ihre AB.
    for quelle in quellen:
        if not quote_id_of(quelle):
            ergebnis.append(await _ab_aus_bestellung(db, teil(quelle), current_user,
                                                     weitere=[order]))
    return ergebnis


async def _ab_aus_bestellung(db, basis: dict, current_user, *, weitere=()):
    """Die AB **einer Bestellung aus ihren Positionen** (Fassung bis
    2026-11-26): fuer eine Bestellung ohne Angebot, eine Quelle ohne Angebot
    in einer Sammelbestellung und Bestand mit Teil-ABs.

    ``basis`` ist die Bestellung, an die die AB gebunden wird
    (``purchase_order_id``), mit den Positionen, die sie traegt - bei einer
    Quelle die Quellbestellung mit ihren Positionen der Sammelbestellung;
    ``weitere`` (die Sammelbestellung) kommen in die Listen. Haengt an
    ``basis`` schon eine AB, bleibt sie (bestaetigt, ``weitere`` angehaengt).
    Preise wenn moeglich aus dem Angebot (`resolve_confirmation_items`)."""
    order_id = basis["id"]
    vorhanden = await db.order_confirmations.find_one({"purchase_order_id": order_id}, {"_id": 0})
    if vorhanden:
        if weitere:
            vorhanden = await ab_anhaengen(db, vorhanden, basis, list(weitere))
        await ab_bestaetigen(db, vorhanden.get("id"))
        return vorhanden
    from .helpers import generate_confirmation_number
    conf_number = await generate_confirmation_number()
    items, from_quote = await resolve_confirmation_items(db, basis)
    cliche_multipliers = await load_cliche_multipliers(db)
    # Die AB geht an den Kunden — der Steuerfall haengt an ihm (AUDIT.md #17).
    ab_kunde = await steuer_kunde(db, basis.get("customer_id"))
    if from_quote:
        subtotal, tax_amount, total_amount = recalculate_totals(
            items, quote_status="approved", cliche_multipliers=cliche_multipliers,
            customer=ab_kunde,
            transport_costs=await belegfracht(db, {**basis, "items": items}, bestaetigt=True))
    else:
        # Ohne Angebot traegt die AB die Positionen der Bestellung - netto
        # also deren Summe.
        subtotal = bestellsumme(items, cliche_multipliers)
        tax_amount = round(subtotal * steuersatz(ab_kunde), 2)
        total_amount = round(subtotal + tax_amount, 2)
    bestellungen = [basis, *[w for w in weitere if isinstance(w, dict) and w.get("id")]]
    confirmation = {
        "id": str(uuid.uuid4()),
        "confirmation_number": conf_number,
        "purchase_order_id": order_id,
        "order_number": basis.get("order_number"),
        "purchase_order_ids": list(dict.fromkeys(b["id"] for b in bestellungen)),
        "order_numbers": list(dict.fromkeys(b.get("order_number") for b in bestellungen
                                            if b.get("order_number"))),
        "project_number": basis.get("project_number"),
        "sales_quote_id": quote_id_of(basis),
        "quote_number": basis.get("quote_number"),
        "customer_id": basis.get("customer_id"),
        "customer_name": basis.get("customer_name"),
        "items": items,
        "subtotal": subtotal,
        "tax_amount": tax_amount,
        "total_amount": total_amount,
        "transport_costs": basis.get("transport_costs"),
        "transport_provider": basis.get("transport_provider"),
        "transport_calculation_data": basis.get("transport_calculation_data"),
        "notes": basis.get("notes"),
        "internal_notes": basis.get("internal_notes"),
        "status": "confirmed",
        "created_at": datetime.now(timezone.utc),
        "created_by": current_user.id,
        # Ohne Angebot der Anlegende (CLAUDE.md 5.11).
        "seller_id": await verkaeufer_fuer_ab(db, quote_id_of(basis), current_user.id),
    }
    try:
        await db.order_confirmations.insert_one(confirmation)
    except DuplicateKeyError:
        # Unique-Index `confirmation_purchase_order` (server.py): ein paralleler
        # Aufruf ohne Angebot war schneller. Seine AB gilt; die gezogene Nummer
        # bleibt als Luecke (5.3).
        return await db.order_confirmations.find_one({"purchase_order_id": order_id}, {"_id": 0})
    return confirmation


# ============================================================================
# PREISKALKULATION
# ============================================================================

@router.post("/price-calculations/webhook")
async def calculate_price_webhook(data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Preiskalkulation an den Make.com-Webhook weiterreichen (AUDIT.md #2).

    Bis 2026-09-09 rief das **Frontend** den Webhook direkt auf; die URL stand
    dafuer in `calcUtils.js` und ging damit an jeden Browser. Eine
    Make.com-Webhook-URL ist aber ein Zugangsdatum: wer sie kennt, loest das
    Szenario aus und verbraucht das Kontingent. Der Aufruf laeuft deshalb jetzt
    ueber das Backend, die URL steht nur noch in der Umgebung.

    Der Rumpf wird unveraendert durchgereicht (`{"positions": [...]}`) - das
    Ziel ist **nicht** vom Client beeinflussbar, es kommt aus
    `MAKE_PRICECALC_WEBHOOK_URL`.
    """
    import httpx

    webhook_url = get_price_calc_webhook_url()
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(webhook_url, json=data)
    except httpx.TimeoutException as exc:
        logger.warning("Preis-Webhook Timeout (%s): %s", maskiere_webhook(webhook_url), exc)
        raise HTTPException(
            status_code=502,
            detail="Der Kalkulationsdienst (Make.com) hat nicht innerhalb von 60 s geantwortet.",
        )
    except httpx.HTTPError as exc:
        logger.warning("Preis-Webhook nicht erreichbar (%s): %s", maskiere_webhook(webhook_url), exc)
        raise HTTPException(
            status_code=502,
            detail=f"Kalkulationsdienst nicht erreichbar ({type(exc).__name__}).",
        )

    if response.status_code != 200:
        logger.warning("Preis-Webhook antwortete mit HTTP %s", response.status_code)
        raise HTTPException(
            status_code=502,
            detail=f"Der Kalkulationsdienst antwortete mit HTTP {response.status_code}.",
        )
    try:
        return response.json()
    except ValueError:
        raise HTTPException(status_code=502, detail="Der Kalkulationsdienst lieferte kein JSON.")


# ============================================================================
# ORDNER (Einkaufsanfragen, Bestellungen)
# ============================================================================
#
# Aus `helpers.ordner_routen`, wie im Verkauf (Modul-Waechter `purchase`).

ordner_routen(router, Ordnerart(
    pfad="purchase-folders", einzahl="purchase_folder", sammlung="purchase_folders",
    belege="purchase_inquiries",
    modell=PurchaseFolder, anlegen=PurchaseFolderCreate, aendern=PurchaseFolderUpdate))
# Die Bestellordner standen schon immer neueste zuerst, die anderen nicht.
ordner_routen(router, Ordnerart(
    pfad="order-folders", einzahl="order_folder", sammlung="order_folders",
    belege="purchase_orders", neueste_zuerst=True,
    modell=OrderFolder, anlegen=OrderFolderCreate, aendern=OrderFolderUpdate))


# ============================================================================
# PURCHASE INQUIRY ROUTES
# ============================================================================

@router.post("/purchase-inquiries", response_model=PurchaseInquiry)
async def create_purchase_inquiry(inquiry_data: PurchaseInquiryCreate, current_user: User = Depends(get_current_user)):
    """Create a new purchase inquiry"""
    db = get_db()
    
    # Nummer aus dem konfigurierten Nummernkreis (Einstellungen → Geschäftsregeln
    # → Nummernkreise), Präfix `EA` (§5.3). Bis 2026-08-17 vergab dieser Endpunkt
    # als einziger eine eigene `EINK-…`-Nummer an `numbering.py` vorbei — der
    # Konvertierungsweg (`sales.py::convert_inquiry_to_purchase`) nutzt den
    # Helper seit jeher, weshalb dieselbe Belegart zwei Nummernformate trug.
    # Ein gesperrter Kunde bekommt keine neue Anfrage (AUDIT.md #95) - vor der
    # Nummer, sonst bliebe eine Luecke (#122).
    await loeschen.assert_kunde_aktiv(db, inquiry_data.customer_id)
    number = await generate_purchase_inquiry_number()

    # Projektnummer (CLAUDE.md 5.3, 5.14, seit 2026-10-13): der Vorgangsstand
    # haengt an ihr. Bis dahin trug eine direkt angelegte Einkaufsanfrage keine,
    # und Angebot wie Bestellung daraus erbten das `None`. Eine mitgeschickte
    # Nummer bleibt, sonst die der Verkaufsanfrage, sonst eine neue - wie jede
    # Nummer erst nach den Pruefungen (#122).
    project_number = gesetzte_projektnummer(inquiry_data.project_number)
    if not project_number and inquiry_data.sales_inquiry_id:
        va = await db.sales_inquiries.find_one(
            {"id": inquiry_data.sales_inquiry_id}, {"_id": 0, "project_number": 1})
        project_number = gesetzte_projektnummer((va or {}).get("project_number"))
    if not project_number:
        project_number = await generate_project_number()

    # Get customer name
    customer = await db.customers.find_one({"id": inquiry_data.customer_id})
    customer_name = customer.get('company') or f"{customer.get('first_name')} {customer.get('last_name')}" if customer else "Unknown"
    
    inquiry = {
        'id': str(uuid.uuid4()),
        'inquiry_number': number,
        'project_number': project_number,
        'sales_inquiry_id': inquiry_data.sales_inquiry_id,
        'customer_id': inquiry_data.customer_id,
        'customer_name': customer_name,
        'folder_id': inquiry_data.folder_id,
        'items': [item.dict() if hasattr(item, 'dict') else item for item in inquiry_data.items],
        'notes': inquiry_data.notes,
        # Nur intern, nie in der Mail an den Lieferanten (CLAUDE.md 5.1d).
        'internal_notes': inquiry_data.internal_notes,
        'status': inquiry_data.status,
        'created_by': current_user.id,
        'created_at': datetime.now(timezone.utc)
    }
    
    # Legacy-Clients schicken Anhänge noch als Base64 inline mit.
    await adopt_inline_attachments(db, inquiry['items'], inquiry['customer_id'], current_user)

    await db.purchase_inquiries.insert_one(inquiry)
    return PurchaseInquiry(**inquiry)


@router.get("/purchase-inquiries", response_model=List[PurchaseInquiry])
async def get_purchase_inquiries(antwort: Response, q: str = "", jahr: int = 0,
                                 skip: int = 0, limit: int = STANDARD_LISTE,
                                 current_user: User = Depends(get_current_user)):
    """Einkaufsanfragen - Kappung siehe `helpers/listen` (AUDIT.md #41)."""
    db = get_db()
    filter_ = uebersicht_filter(
        such_filter(q, ("inquiry_number", "customer_name", "project_number")),
        jahr_filter(jahr, "inquiry_number"),
    )
    inquiries = await uebersicht(db, "purchase_inquiries", filter_, antwort=antwort,
                                 skip=skip, limit=limit)
    # Ein unlesbarer Beleg riss vorher die ganze Uebersicht mit (AUDIT.md #76).
    return lesbare(inquiries, PurchaseInquiry, antwort=antwort, nummernfeld="inquiry_number")


@router.get("/purchase-inquiries/{inquiry_id}", response_model=PurchaseInquiry)
async def get_purchase_inquiry(inquiry_id: str, current_user: User = Depends(get_current_user)):
    """Get a specific purchase inquiry"""
    db = get_db()
    inquiry = await db.purchase_inquiries.find_one({"id": inquiry_id})
    if not inquiry:
        raise HTTPException(status_code=404, detail="Purchase inquiry not found")
    return PurchaseInquiry(**inquiry)


@router.put("/purchase-inquiries/{inquiry_id}")
async def update_purchase_inquiry(inquiry_id: str, inquiry_data: dict, current_user: User = Depends(get_current_user)):
    """Update a purchase inquiry and sync changes with linked sales inquiry"""
    db = get_db()
    
    existing = await db.purchase_inquiries.find_one({"id": inquiry_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Purchase inquiry not found")
    
    # Remove fields that should not be updated directly
    # Nur bekannte Felder, und nur solche, die den Beleg lesbar lassen
    # (AUDIT.md #76). Vorher gingen alle Schluessel ausser vieren durch,
    # auch Punkt-Pfade wie `items.0.quantity` und beliebige Typen - ein
    # einziger solcher Beleg legte die ganze Uebersicht lahm.
    update_data = filter_update(inquiry_data, PurchaseInquiry, INQUIRY_GESPERRT)
    validiere_gegen(PurchaseInquiry, existing, update_data)
    update_data["updated_at"] = datetime.now(timezone.utc).isoformat()
    # Geld und Mengen nie negativ (AUDIT.md #77).
    assert_keine_negativen_betraege(update_data)
    # Ordner sind privat (AUDIT.md #30): ein Beleg darf nur in einen Ordner,
    # den dieser Nutzer auch sieht - sonst verschwindet er fuer ihn aus der
    # Uebersicht und taucht beim Besitzer unerwartet auf.
    if "folder_id" in update_data:
        await assert_ordner_zuweisbar(db, "purchase_folders", update_data["folder_id"], current_user)

    # `items` wird als Ganzes ersetzt: weggelassene Spezifikationsfelder aus dem
    # Bestand übernehmen, statt sie stillschweigend zu löschen.
    if "items" in update_data:
        preserve_omitted_item_fields(update_data.get("items"), existing.get("items"))

    # Vor dem Schreiben adoptieren — dieser Endpunkt schreibt in ZWEI Collections,
    # sonst landen die Blobs über die Rückspiegelung auch in `sales_inquiries`.
    await adopt_inline_attachments(
        db, update_data.get("items"),
        update_data.get("customer_id") or existing.get("customer_id"), current_user,
    )

    # Update purchase inquiry
    await db.purchase_inquiries.update_one({"id": inquiry_id}, {"$set": update_data})
    
    # Sync changes to linked sales inquiry if exists
    sales_inquiry_id = existing.get("sales_inquiry_id")
    if sales_inquiry_id and "items" in update_data:
        # Update sales inquiry items with purchase-specific data (cliche_costs, delivery_time, purchase_price)
        sales_inquiry = await db.sales_inquiries.find_one({"id": sales_inquiry_id})
        if sales_inquiry:
            sales_items = sales_inquiry.get("items", [])
            purchase_items = update_data.get("items", [])
            
            for p_item in purchase_items:
                # Find matching sales item by position_number
                for s_item in sales_items:
                    if s_item.get("position_number") == p_item.get("position_number"):
                        # Nur mitgeschickte Felder übernehmen: `.get()` hätte bei einem
                        # Teil-Update die Verkaufsanfrage geleert.
                        for key in SYNC_PURCHASE_TO_SALES_FIELDS:
                            if key in p_item:
                                s_item[key] = p_item[key]
                        if p_item.get("quantity"):
                            s_item["quantity"] = p_item.get("quantity")
                        break
            
            await db.sales_inquiries.update_one(
                {"id": sales_inquiry_id},
                {"$set": {"items": sales_items, "updated_at": datetime.now(timezone.utc).isoformat()}}
            )
    
    inquiry = await db.purchase_inquiries.find_one({"id": inquiry_id}, {"_id": 0})
    return inquiry


@router.delete("/purchase-inquiries/{inquiry_id}")
async def delete_purchase_inquiry(inquiry_id: str, current_user: User = Depends(get_current_user)):
    """Delete a purchase inquiry (admin only)"""
    db = get_db()
    
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    result = await db.purchase_inquiries.delete_one({"id": inquiry_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Purchase inquiry not found")
    return {"message": "Purchase inquiry deleted successfully"}


# ============================================================================
# PURCHASE ORDER ROUTES
# ============================================================================

@router.get("/purchase-orders")
async def get_purchase_orders(antwort: Response, q: str = "", jahr: int = 0,
                              skip: int = 0, limit: int = STANDARD_LISTE,
                              current_user: User = Depends(get_current_user)):
    """Bestellungen - Kappung siehe `helpers/listen` (AUDIT.md #41).

    Gesucht wird auch ueber den **Lieferanten**: die Bestellung ist der
    einzige Beleg, den man ueber ihn sucht.
    """
    db = get_db()
    filter_ = uebersicht_filter(
        such_filter(q, ("order_number", "supplier_name", "customer_name",
                        "project_number")),
        jahr_filter(jahr, "order_number"),
    )
    orders = await uebersicht(db, "purchase_orders", filter_, antwort=antwort,
                              skip=skip, limit=limit)

    # Einmal je Request laden statt pro Beleg
    cliche_multipliers = await load_cliche_multipliers(db)

    # Handle legacy data with missing required fields
    for order in orders:
        if not order.get("sales_quote_id"):
            order["sales_quote_id"] = order.get("quote_id", "unknown")
        if not order.get("quote_number"):
            order["quote_number"] = order.get("order_number", "N/A")
        if order.get("total_amount") is None:
            order["total_amount"] = bestellsumme(order.get("items", []), cliche_multipliers)
        if not order.get("customer_id"):
            order["customer_id"] = "unknown"
        if not order.get("customer_name"):
            order["customer_name"] = "Unbekannt"
        if not order.get("created_by"):
            order["created_by"] = "system"
    
    return orders


@router.get("/purchase-orders/search/by-number")
async def search_purchase_orders_by_number(q: str, current_user: User = Depends(get_current_user)):
    """Search purchase orders by order number"""
    db = get_db()
    
    orders = await db.purchase_orders.find(
        # Der Suchbegriff ist Text, kein Regex (AUDIT.md #27).
        {"order_number": suchmuster(q)},
        {"_id": 0}
    ).sort("created_at", -1).limit(20).to_list(20)
    
    # Return simplified list for dropdown
    return [{
        "id": order.get("id"),
        "order_number": order.get("order_number"),
        "customer_name": order.get("customer_name"),
        "created_at": order.get("created_at"),
        "items_count": len(order.get("items", []))
    } for order in orders]


async def mit_bestellsummen(db, order: dict) -> dict:
    """Netto, MwSt und Brutto der Bestellung, **beim Lesen berechnet**
    (CLAUDE.md 5.5g): ``net_total``, ``tax_rate``, ``tax_total``,
    ``gross_total``, ``tax_exempt``. Dieselbe Rechnung wie das Bestell-PDF
    (`utils.pricing.bestellsummen`, 0 % bei steuerfreiem Lieferanten).

    Additiv und nirgends gespeichert: ``total_amount`` bleibt der gespeicherte
    Nettobetrag. Die Endpunkte haengen an keinem ``response_model``, die
    Felder kommen also durch.
    """
    lieferant = None
    if order.get("supplier_id"):
        lieferant = await db.suppliers.find_one(
            {"id": order["supplier_id"]}, {"_id": 0, "is_vat_free": 1})
    steuerfrei = bool((lieferant or {}).get("is_vat_free"))
    netto, satz, steuer, brutto = bestellsummen(
        order.get("items") or [], await load_cliche_multipliers(db), steuerfrei=steuerfrei)
    order.update(net_total=netto, tax_rate=satz, tax_total=steuer, gross_total=brutto,
                 tax_exempt=steuerfrei)
    return order


@router.get("/purchase-orders/{order_id}")
async def get_purchase_order(order_id: str, current_user: User = Depends(get_current_user)):
    """Get a specific purchase order"""
    db = get_db()
    order = await db.purchase_orders.find_one({"id": order_id}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    # Die Namen zu `created_by`/`updated_by` und zu jedem Audit-Log-Eintrag
    # (AUDIT.md #35 - gespeichert ist nur die ID).
    order = await mit_namen(db, order)
    # Netto, MwSt und Brutto fuer die Detailseite (CLAUDE.md 5.5g).
    return await mit_bestellsummen(db, order)


#: Status, die `PUT /purchase-orders/{id}` weder setzt noch verlaesst (AUDIT.md #78).
STATUS_NICHT_PER_PUT = ("merged", "cancelled")

#: Aus diesen Status heraus ist `status: "ordered"` das "Bestellt" der
#: Detailseite: dann rechnen Versanddatum und Liefertermin mit dem jetzigen
#: Zeitpunkt neu (CLAUDE.md 5.5f). Ein Speichern einer schon bestellten
#: Bestellung schickt `ordered` unveraendert mit und darf nichts verschieben,
#: ebenso wenig ein Zurueck aus "Geliefert".
TERMINE_NEU_BEI_BESTELLT_AUS = ("draft", "pending")


@router.put("/purchase-orders/{order_id}")
async def update_purchase_order(order_id: str, order_update: PurchaseOrderUpdate, current_user: User = Depends(get_current_user)):
    """Update a purchase order"""
    db = get_db()
    # Geld und Mengen nie negativ (AUDIT.md #77).
    assert_keine_negativen_betraege(order_update.model_dump(exclude_none=True))
    
    existing = await db.purchase_orders.find_one({"id": order_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    # `merged` und `cancelled` sind keine Status, die man per Formular setzt
    # oder verlaesst (AUDIT.md #78): `merged` entsteht nur beim
    # Zusammenfuehren (mit `merged_into`), `cancelled` setzt kein Endpunkt.
    # Vorher hob "cancelled" die Doppelbestell-Sperre auf, und "merged" ohne
    # `merged_into` liess die Bestellung aus allen Filtern fallen; umgekehrt
    # holte ein beliebiger Status eine zusammengefuehrte Bestellung zurueck.
    if order_update.status is not None and order_update.status != existing.get("status"):
        if order_update.status in STATUS_NICHT_PER_PUT or existing.get("status") in STATUS_NICHT_PER_PUT:
            raise HTTPException(
                status_code=409,
                detail=(f"Status '{existing.get('status')}' -> '{order_update.status}' ist hier nicht "
                        "moeglich: zusammengefuehrte oder stornierte Bestellungen wechseln den "
                        "Status nicht ueber das Formular."),
            )
    
    update_data = {}
    zu_verknuepfen = []
    if order_update.status is not None:
        update_data["status"] = order_update.status
    if order_update.notes is not None:
        update_data["notes"] = order_update.notes
    # Bis 2026-11-25 fehlte das: das Modell nahm `internal_notes` an, der
    # Endpunkt verwarf es still - das Feld auf der Detailseite speicherte nie.
    if order_update.internal_notes is not None:
        update_data["internal_notes"] = order_update.internal_notes
    if order_update.folder_id is not None:
        # Ordner sind privat (AUDIT.md #30): ein Beleg darf nur in einen Ordner,
        # den dieser Nutzer auch sieht - sonst verschwindet er fuer ihn aus der
        # Uebersicht und taucht beim Besitzer unerwartet auf.
        await assert_ordner_zuweisbar(
            db, "order_folders", order_update.folder_id, current_user)
        update_data["folder_id"] = order_update.folder_id

    # -------- Lieferantenwechsel (Bestell-Ebene + Positions-Ebene) --------
    ALLOWED_SUPPLIER_CHANGE_STATUS = ("draft", "pending", "confirmed")
    order_supplier_changing = (
        order_update.supplier_id is not None
        and order_update.supplier_id != existing.get("supplier_id")
    )
    item_supplier_changing = False
    if order_update.items is not None:
        existing_items_list = existing.get("items") or []
        for i, new_it in enumerate(order_update.items):
            new_sid = new_it.get("supplier_id") if isinstance(new_it, dict) else getattr(new_it, "supplier_id", None)
            old_sid = existing_items_list[i].get("supplier_id") if i < len(existing_items_list) else None
            if new_sid != old_sid:
                item_supplier_changing = True
                break

    if (order_supplier_changing or item_supplier_changing) and existing.get("status") not in ALLOWED_SUPPLIER_CHANGE_STATUS:
        raise HTTPException(
            status_code=400,
            detail="Lieferantenwechsel ist nur bei Status 'draft', 'pending' oder 'confirmed' möglich.",
        )

    # Statuswechsel auf "ordered" zieht weiter unten die Auftragsbestätigung nach
    # sich. Die Vorbedingung dafür wird **vor** dem Schreiben geprüft: sonst
    # stünde die Bestellung nach dem 400 auf "bestellt", ohne dass es eine AB
    # gibt — und ein zweiter Versuch liefe ins Leere, weil der Status schon passt.
    if order_update.status == "ordered":
        quote_id = existing.get("sales_quote_id") or existing.get("quote_id")
        if quote_id:
            linked_quote = await db.sales_quotes.find_one({"id": quote_id}, {"_id": 0, "status": 1})
            if linked_quote and linked_quote.get("status") not in ("approved", "ordered"):
                raise HTTPException(
                    status_code=400,
                    detail="Das verknüpfte Angebot muss zuerst freigegeben werden, bevor eine Auftragsbestätigung erstellt werden kann",
                )

    if order_update.items is not None:
        # Nicht einfach `item.dict()`: `QuoteItem` kennt die Felder des
        # Wareneingangs nicht, und das ganze Array zu ersetzen loeschte sie
        # bei jedem Speichern - Ist-Menge, Mustermenge, Logistik-Kennzeichen,
        # dazu `quote_position_number`, an der die AB-Aufloesung haengt
        # (AUDIT.md #61).
        gespeicherte = []
        update_data["items"] = bewahre_serverfelder(
            order_update.items, existing.get("items") or [], QuoteItem,
            zuordnung=gespeicherte)
        # Die Notiz fuer den Lieferanten je Position (CLAUDE.md 5.5g):
        # `QuoteItem` prueft sie als Lesemodell nicht.
        positionsnotizen_pruefen(update_data["items"], existing.get("items"))
        # Der Artikel folgt der Spezifikation (seit 2026-11-12, CLAUDE.md
        # 5.5d) - aber nicht, wo schon Ware haengt, bei Lagerware und in einer
        # Sammelbestellung (409). Hier nur pruefen; verknuepft wird erst
        # direkt vor dem Schreiben.
        zu_verknuepfen = await _spezifikation_der_bestellung(
            db, existing, update_data["items"], gespeicherte)
        # Der Nettobetrag aus den Positionen, wie bei jedem Erzeuger (5.5g).
        update_data["total_amount"] = bestellsumme(
            update_data["items"], await load_cliche_multipliers(db))
        # Audit-Log: Änderungen an Positionen protokollieren
        from .helpers import build_item_audit_entries
        new_entries = build_item_audit_entries(
            existing.get("items") or [],
            update_data["items"],
            user_id=current_user.id,
            context="purchase_order_update",
        )
        if new_entries:
            existing_log = existing.get("audit_log") or []
            update_data["audit_log"] = existing_log + new_entries

    # Order-level supplier change: also propagate to all items
    if order_supplier_changing:
        update_data["supplier_id"] = order_update.supplier_id
        update_data["supplier_name"] = order_update.supplier_name
        items = update_data.get("items")
        if items is None:
            items = [dict(it) for it in (existing.get("items") or [])]
        for it in items:
            if isinstance(it, dict):
                it["supplier_id"] = order_update.supplier_id
                it["supplier_name"] = order_update.supplier_name
        update_data["items"] = items
        # Rebuild total_amount if items list was newly constructed
        if "total_amount" not in update_data:
            update_data["total_amount"] = bestellsumme(items, await load_cliche_multipliers(db))
        # Audit-log: order-level supplier change
        supplier_audit = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "user_id": current_user.id,
            "action": "supplier_change_order",
            "old_supplier_id": existing.get("supplier_id"),
            "old_supplier_name": existing.get("supplier_name"),
            "new_supplier_id": order_update.supplier_id,
            "new_supplier_name": order_update.supplier_name,
        }
        existing_log = update_data.get("audit_log") or existing.get("audit_log") or []
        update_data["audit_log"] = existing_log + [supplier_audit]

    if order_update.total_amount is not None and "total_amount" not in update_data:
        update_data["total_amount"] = order_update.total_amount
    # Neue Lieferdetails-Felder
    if order_update.delivery_method is not None:
        update_data["delivery_method"] = order_update.delivery_method
    # Versanddatum und Liefertermin (CLAUDE.md 5.5f): die KW folgt dem
    # Versanddatum wie bisher; ein geaenderter Wert ist von Hand gesetzt und
    # schaltet die Automatik dieses Felds ab, ein automatischer Liefertermin
    # folgt einem neuen Versanddatum. Unveraendert mitgeschickt (so speichert
    # die Detailseite) aendert nichts. Die Kennzeichen `*_auto` setzt nur der
    # Server - `PurchaseOrderUpdate` kennt sie nicht.
    update_data.update(termine_aus_formular(
        existing, order_update.shipping_date, order_update.delivery_date))
    if order_update.payment_terms is not None:
        update_data["payment_terms"] = order_update.payment_terms

    # "Bestellt": die automatischen Termine rechnen mit dem jetzigen Zeitpunkt
    # neu - nur die Felder, deren `*_auto` noch steht, und mit den Positionen,
    # wie sie nach diesem Aufruf stehen.
    if (order_update.status == "ordered"
            and existing.get("status") in TERMINE_NEU_BEI_BESTELLT_AUS):
        update_data.update(termine_bei_bestellt(
            {**existing, **update_data}, datetime.now(timezone.utc)))
        # Wann bestellt wurde - das Bestellvolumen im Dashboard zaehlt danach
        # (seit 2026-12-02, `services/dashboard_bereiche._bestellvolumen`);
        # ohne das Feld (Altbestand, Schnellanlage) gilt `created_at`.
        update_data["ordered_at"] = datetime.now(timezone.utc)

    update_data["updated_at"] = datetime.now(timezone.utc)

    # Bei Sammelbestellungen gehört eine Position fachlich ihrem Herkunftskunden,
    # nicht dem Sammel-Header — deshalb der Kunde je Position.
    await adopt_inline_attachments(
        db, update_data.get("items"), existing.get("customer_id"), current_user,
        item_customer_id=lambda it: it.get("source_customer_id"),
    )

    # Pruefen und Anlegen der AB je Angebot nacheinander (AUDIT.md #87) -
    # und die Sperre **vor** dem Statuswechsel: ein 409 laesst sonst eine
    # Bestellung auf "bestellt" ohne AB zurueck (CLAUDE.md 5.5d). Bei einer
    # Sammelbestellung je Angebot dahinter eine Sperre, in fester Reihenfolge.
    angebote_dahinter = (await angebote_der_bestellung(db, existing)
                         if order_update.status == "ordered" else [])
    async with AsyncExitStack() as sperren:
        for angebots_id in sorted(angebote_dahinter):
            await sperren.enter_async_context(ab_anlage_sperre(db, angebots_id))
        # Erst hier, nach allen Pruefungen (auch der AB-Sperre): der Schritt
        # legt Artikel im Produktstamm an, ein abgelehntes Speichern soll
        # keinen hinterlassen. Die Summe haengt nicht am Artikel.
        if zu_verknuepfen:
            await auto_link_articles(db, {"items": zu_verknuepfen})
        await db.purchase_orders.update_one({"id": order_id}, {"$set": update_data})
    
        # "Bestellt": die AB anlegen oder die Bestellung an die AB des Angebots
        # haengen - eine AB je Angebot (seit 2026-11-26, `_abs_bei_bestellt`).
        # (Die Freigabe des Angebots ist oben schon geprüft.)
        if order_update.status == "ordered":
            await _abs_bei_bestellt(db, existing, angebote_dahinter, current_user)
            # Erst jetzt ist das Angebot bestellt, nicht schon beim Anlegen
            # des Bestellentwurfs - bei einer Sammelbestellung jedes dahinter.
            for angebots_id in angebote_dahinter:
                await angebot_bestellt(db, angebots_id)

            # Auto-upgrade: Interessent → Kunde bei Auftragsbestätigung
            from .helpers import generate_customer_number
        
            # Collect all unique customer IDs (main + from items' source_customer_id for Sammelbestellungen)
            customer_ids_to_check = set()
            main_cid = existing.get("customer_id")
            if main_cid:
                customer_ids_to_check.add(main_cid)
            for item in existing.get("items", []):
                src_cid = item.get("source_customer_id")
                if src_cid:
                    customer_ids_to_check.add(src_cid)
        
            for cid in customer_ids_to_check:
                customer = await db.customers.find_one({"id": cid}, {"_id": 0})
                if customer and customer.get("customer_type") == "interessent":
                    new_number = await generate_customer_number()
                    await db.customers.update_one(
                        {"id": cid},
                        {"$set": {"customer_type": "kunde", "customer_number": new_number, "updated_at": datetime.now(timezone.utc)}}
                    )
    
    order = await db.purchase_orders.find_one({"id": order_id}, {"_id": 0})
    # Die Detailseite uebernimmt die Antwort - mit den Summen wie beim Lesen.
    return await mit_bestellsummen(db, order)


#: Nur aus diesen Status heraus wird eine Bestellung geloescht (2026-10-12).
#: Ab "Bestellt" liegt sie beim Lieferanten, AB und Angebotsstatus haengen an
#: ihr (CLAUDE.md 5.5d, 5.14); `merged` ist in einer Sammelbestellung
#: aufgegangen, `cancelled` setzt kein Endpunkt.
LOESCHBARE_BESTELLSTATUS = ("draft", "pending")

#: Eine Position, an der schon Ware haengt - Produktionsplan (`deliveries`,
#: `delivered_quantity`) oder Wareneingang (Ist-Menge, Muster, an die Logistik
#: gegeben). Als Bedingung fuer das bedingte Loeschen; die Meldung dazu baut
#: `_ware_an_der_bestellung` aus denselben Feldern.
_POSITION_MIT_WARE = {"$or": [
    {"deliveries.0": {"$exists": True}},
    {"delivered_quantity": {"$gt": 0}},
    {"received_quantity": {"$gt": 0}},
    {"sample_quantity": {"$gt": 0}},
    {"sent_to_logistics": True},
]}


def _menge_gesetzt(wert) -> bool:
    try:
        return float(wert or 0) > 0
    except (TypeError, ValueError):
        return False


#: Die Benennungen von `_ware_an_der_position`, in dieser Reihenfolge.
_LIEFERUNGEN, _WARENEINGANG, _MUSTER = (
    "Lieferungen im Produktionsplan", "Wareneingang", "Muster aus dem Wareneingang")


def _ware_an_der_position(it: dict) -> list[str]:
    """Was an einer Bestellposition schon an Ware haengt, kurz benannt - aus
    denselben Feldern wie `_POSITION_MIT_WARE`."""
    treffer = []
    if it.get("deliveries") or _menge_gesetzt(it.get("delivered_quantity")):
        treffer.append(_LIEFERUNGEN)
    if _menge_gesetzt(it.get("received_quantity")) or it.get("sent_to_logistics"):
        treffer.append(_WARENEINGANG)
    if _menge_gesetzt(it.get("sample_quantity")):
        treffer.append(_MUSTER)
    return treffer


def _ware_an_der_bestellung(order: dict) -> list[str]:
    """Lieferungen und Wareneingang an der Bestellung selbst, kurz benannt."""
    gefunden = set()
    for it in order.get("items") or []:
        gefunden.update(_ware_an_der_position(it))
    if _menge_gesetzt(order.get("total_delivered")):
        gefunden.add(_LIEFERUNGEN)
    if _menge_gesetzt(order.get("total_received")):
        gefunden.add(_WARENEINGANG)
    return [t for t in (_LIEFERUNGEN, _WARENEINGANG, _MUSTER) if t in gefunden]


def _ist_lagerware(item) -> bool:
    return bool(isinstance(item, dict)
                and (item.get("is_stock_item") or item.get("is_stock_shortfall")))


async def _spezifikation_der_bestellung(db, existing: dict, items: list,
                                        gespeicherte: list) -> list:
    """``PUT /purchase-orders/{id}``: der Artikel folgt der Spezifikation
    (seit 2026-11-12, CLAUDE.md 5.5d).

    ``gespeicherte`` ist je Position die gespeicherte, der
    ``bewahre_serverfelder`` sie zugeordnet hat (sonst ``None``).

    * Unveraenderte Spezifikation (Fingerprint): es gilt die **gespeicherte**
      ``variant_id``/``variant_number`` - ein veralteter Stand aus dem
      Browser zaehlt nicht. Eine bewusste Artikelwahl gibt es an der
      Bestellung nicht.
    * Geaendert: 409, wenn die Bestellung in einer Sammelbestellung
      aufgegangen ist, die Position Lagerware ist (``is_stock_item``,
      ``is_stock_shortfall``) oder schon Ware an ihr haengt (Felder der
      gespeicherten Position oder eine Verpackungsposition mit
      ``purchase_order_id`` + ``position_number``). Sonst neu verknuepfen.
    * Neue Position mit Produkt, ohne ``variant_id``, keine Lagerware:
      verknuepfen.
    * Positionen ohne Produkt bleiben, wie sie sind.

    Prueft nur und legt nichts an. Liefert die zu verknuepfenden Positionen
    (fuer ``auto_link_articles`` direkt vor dem Schreiben). Die AB bleibt
    unberuehrt - sie folgt dem Angebot.
    """
    zu_verknuepfen, geaendert = [], []
    for item, alt in zip(items, gespeicherte):
        if not isinstance(item, dict) or ohne_produkt(item):
            continue
        if alt is None:
            if not item.get("variant_id") and not _ist_lagerware(item):
                zu_verknuepfen.append(item)
            continue
        if not spez_geaendert(alt, item):
            verknuepfung_uebernehmen(item, alt)
            continue
        geaendert.append((item, alt))
    if not geaendert:
        return zu_verknuepfen

    def nummer(item, alt):
        return alt.get("position_number") or item.get("position_number") or "?"

    if existing.get("merged_into") or existing.get("status") == "merged":
        # `merged_into` traegt die **Nummer** der Sammelbestellung
        # (`helpers/merging.reserviere_quellen`), nicht ihre ID.
        sammel_text = (f"der Sammelbestellung {existing['merged_into']}"
                       if existing.get("merged_into") else "einer Sammelbestellung")
        positionen = ", ".join(str(nummer(it, alt)) for it, alt in geaendert)
        raise HTTPException(status_code=409, detail=(
            f"Position {positionen}: Die Spezifikation lässt sich nicht mehr ändern – "
            f"die Bestellung ist in {sammel_text} aufgegangen."))

    nummern = [alt.get("position_number") for _, alt in geaendert
               if alt.get("position_number") is not None]
    verpackt = set()
    if nummern and existing.get("id"):
        async for p in db.packing_items.find(
                {"purchase_order_id": existing["id"], "position_number": {"$in": nummern}},
                {"_id": 0, "position_number": 1}):
            verpackt.add(p.get("position_number"))

    meldungen, mit_ware = [], False
    for item, alt in geaendert:
        if _ist_lagerware(item) or _ist_lagerware(alt):
            meldungen.append(f"Position {nummer(item, alt)}: Lagerware – die Spezifikation "
                             "wird am Artikel gepflegt (Stammdaten → Produkte).")
            continue
        gruende = _ware_an_der_position(alt)
        if not gruende and alt.get("position_number") in verpackt:
            gruende = ["Logistik"]
        if gruende:
            mit_ware = True
            meldungen.append(f"Position {nummer(item, alt)}: Die Spezifikation lässt sich nicht "
                             "mehr ändern – zu dieser Position ist bereits Ware erfasst "
                             f"({', '.join(gruende)}).")
            continue
        zu_verknuepfen.append(item)
    if meldungen:
        if mit_ware:
            meldungen.append("Mengen, Preise und Notizen bleiben änderbar.")
        raise HTTPException(status_code=409, detail=" ".join(meldungen))
    return zu_verknuepfen


async def _folgebelege_der_bestellung(db, order: dict) -> list[str]:
    """Was an dieser Bestellung haengt - kurz benannt fuer die Meldung.

    Die AB nur ueber den Bestellbezug - als erste (`purchase_order_id`) oder
    angehaengt (`purchase_order_ids`, seit 2026-11-26), `bestellung_der_ab_filter`
    -, nicht ueber `find_confirmation_for_order`: dessen Rueckfall auf das
    Angebot findet eine AB, die am **Angebot** haengt. Die bleibt gueltig,
    wenn der Bestellentwurf geht, und nimmt das naechste "Bestellt" auf.
    """
    oid = order["id"]
    treffer = [
        f"AB {ab.get('confirmation_number') or '?'}"
        for ab in await db.order_confirmations.find(
            bestellung_der_ab_filter(oid), {"_id": 0, "confirmation_number": 1}).to_list(50)
    ]
    anzahl = await db.packing_items.count_documents({"purchase_order_id": oid})
    if anzahl:
        treffer.append(f"{anzahl} Verpackungsposition{'en' if anzahl != 1 else ''}")
    treffer += [
        f"Lieferschein {ls.get('delivery_note_number') or '?'}"
        for ls in await db.delivery_notes.find(
            {"purchase_order_id": oid}, {"_id": 0, "delivery_note_number": 1}).to_list(50)
    ]
    return treffer + _ware_an_der_bestellung(order)


def _loeschfilter(order_id: str) -> dict:
    """Geloescht wird nur, solange Status und Positionen stehen wie geprueft -
    sonst kaeme ein gleichzeitiges "Bestellt" oder eine Lieferung durch."""
    return {
        "id": order_id,
        "status": {"$in": list(LOESCHBARE_BESTELLSTATUS)},
        "merged_into": None,
        "items": {"$not": {"$elemMatch": _POSITION_MIT_WARE}},
        "total_delivered": {"$not": {"$gt": 0}},
        "total_received": {"$not": {"$gt": 0}},
    }


async def _quellen_freigeben(db, sammel: dict) -> list[str]:
    """Die Quellen einer geloeschten Sammelbestellung zurueck in den Ablauf.

    Ohne das blieben sie fuer immer `merged` mit einem `merged_into`, das ins
    Leere zeigt: weder bestell- noch kombinier- noch loeschbar, und ihr Angebot
    bliebe ueber `hat_bestellung` gesperrt. Der Status kommt aus
    `status_vor_zusammenfuehrung` (setzt `reserviere_quellen`); Quellen von vor
    2026-10-12 haben ihn nicht und werden Entwurf - eine Quelle war nie
    bestellt (`NICHT_KOMBINIERBARE_BESTELLSTATUS`, `BESTELLUNG_RUECKFALL`).

    Dieselbe Regel wie beim Sammelangebot, an einer Stelle:
    `helpers/merging.loese_sammelbeleg_auf`.
    """
    return await loese_sammelbeleg_auf(
        db.purchase_orders, sammel.get("order_number"), "order_number", BESTELLUNG_RUECKFALL)


@router.delete("/purchase-orders/{order_id}")
async def delete_purchase_order(order_id: str, current_user: User = Depends(get_current_user)):
    """Bestellung loeschen - nur als Entwurf und solange nichts an ihr haengt.

    Bis 2026-10-12 loeschte der Endpunkt bedingungslos, auch eine bestellte
    Bestellung. Die AB zeigte danach ins Leere, die Verpackungspositionen
    verloren ihre Bestellung, `find_confirmation_for_order` und
    `resolve_confirmation_items` liefen ins Leere, und das Angebot blieb
    "Bestellt", obwohl nichts mehr bestellt war. Vorbild ist
    `delete_sales_quote` (AUDIT.md #12).

    Eine **Sammelbestellung** gibt beim Loeschen ihre Quellen frei
    (`_quellen_freigeben`); eine **Quelle** selbst ist nicht loeschbar, solange
    sie in einer Sammelbestellung steckt.
    """
    db = get_db()

    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")

    order = await db.purchase_orders.find_one({"id": order_id}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    nummer = order.get("order_number") or order_id

    if order.get("merged_into"):
        raise HTTPException(
            status_code=409,
            detail=(f"Bestellung {nummer} ist in der Sammelbestellung {order['merged_into']} "
                    "aufgegangen. Löschen lässt sich nur die Sammelbestellung - das gibt "
                    "diese Bestellung wieder frei."),
        )
    status = order.get("status")
    if status not in LOESCHBARE_BESTELLSTATUS:
        raise HTTPException(
            status_code=409,
            detail=(f"Bestellung {nummer} im Status '{status}' kann nicht gelöscht werden. "
                    "Löschbar ist nur ein Entwurf ('draft' oder 'pending')."),
        )
    haengt_dran = await _folgebelege_der_bestellung(db, order)
    if haengt_dran:
        raise HTTPException(
            status_code=409,
            detail=f"An der Bestellung {nummer} hängen Folgebelege: " + ", ".join(haengt_dran),
        )

    result = await db.purchase_orders.delete_one(_loeschfilter(order_id))
    if result.deleted_count == 0:
        if await db.purchase_orders.find_one({"id": order_id}, {"_id": 1}) is None:
            raise HTTPException(status_code=404, detail="Purchase order not found")
        raise HTTPException(
            status_code=409,
            detail=f"Bestellung {nummer} wurde inzwischen geändert. Bitte neu laden.",
        )

    # Erst loeschen, dann freigeben: scheitert die Freigabe, sind die Quellen
    # nur blockiert. Andersherum stuende dieselbe Ware in Sammelbestellung und
    # Quelle zugleich im Ablauf.
    freigegeben = await _quellen_freigeben(db, order) if order.get("merged_from") else []
    return {"message": "Purchase order deleted successfully", "freigegeben": freigegeben}



@router.post("/purchase-orders/quick-create")
async def quick_create_purchase_order(payload: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Schnellanlage einer Bestellung direkt aus dem Produktionsplan.

    Body schema:
      - customer_id: str (required)
      - supplier_id: str (required)
      - delivery_week: int | None
      - delivery_year: int | None
      - status_target: 'draft' | 'ordered' (default 'draft')
      - create_sales_quote: bool (default False) – legt ein freigegebenes Schatten-
        Angebot mit `sales_quote_id` an, damit Folgebelege (AB → Lieferschein →
        Rechnung) wie üblich greifen.
      - items: List[item dict] – jede Position mit article_id, article_name,
        quantity, purchase_price_per_1000, sales_price_per_1000, Maße,
        Material-/Druckfeldern, optional template_id/template_version/template_values.
    """
    db = get_db()
    # Geld und Mengen nie negativ (AUDIT.md #77).
    assert_keine_negativen_betraege(payload)
    customer_id = optional_id(payload.get("customer_id"), "customer_id")
    supplier_id = optional_id(payload.get("supplier_id"), "supplier_id")
    items_in = payload.get("items") or []
    status_target = payload.get("status_target") or "draft"
    create_sales_quote = bool(payload.get("create_sales_quote"))
    # Optional eine vorhandene Projektnummer (nur Text, wie eine ID - kein
    # Operator, AUDIT.md #26); sonst wird unten eine gezogen.
    project_number = optional_id(payload.get("project_number"), "project_number")

    if not customer_id:
        raise HTTPException(status_code=400, detail="customer_id ist Pflicht")
    if not supplier_id:
        raise HTTPException(status_code=400, detail="supplier_id ist Pflicht")
    if not items_in:
        raise HTTPException(status_code=400, detail="Mindestens eine Position erforderlich")
    if status_target not in ("draft", "ordered"):
        raise HTTPException(status_code=400, detail="status_target muss 'draft' oder 'ordered' sein")

    # Load customer + supplier
    customer = await db.customers.find_one({"id": customer_id}, {"_id": 0})
    await loeschen.assert_kunde_aktiv(db, kunde=customer)
    if not customer:
        raise HTTPException(status_code=404, detail="Kunde nicht gefunden")
    supplier = await db.suppliers.find_one({"id": supplier_id}, {"_id": 0})
    if not supplier:
        raise HTTPException(status_code=404, detail="Lieferant nicht gefunden")

    # Resolve display names from real customer/supplier doc shapes
    def _cust_name(c):
        return (c.get("company")
                or " ".join(filter(None, [c.get("first_name"), c.get("last_name")])).strip()
                or c.get("name")
                or "")
    def _sup_name(s):
        return s.get("company") or s.get("name") or " ".join(filter(None, [s.get("first_name"), s.get("last_name")])).strip() or ""

    customer_display = _cust_name(customer)
    supplier_display = _sup_name(supplier)

    # Normalise items – fill required fields, compute totals
    processed_items = []
    for idx, raw in enumerate(items_in):
        if not raw.get("article_id"):
            raise HTTPException(status_code=400, detail=f"Position {idx + 1}: article_id fehlt")
        if not raw.get("article_name"):
            raise HTTPException(status_code=400, detail=f"Position {idx + 1}: article_name fehlt")
        qty = float(raw.get("quantity") or 0)
        if qty <= 0:
            raise HTTPException(status_code=400, detail=f"Position {idx + 1}: quantity muss > 0 sein")
        purchase_price = float(raw.get("purchase_price_per_1000") or 0)
        sales_price = float(raw.get("sales_price_per_1000") or 0)
        item = {
            **raw,
            "position_number": raw.get("position_number") or (idx + 1),
            "quantity": qty,
            "purchase_price_per_1000": purchase_price,
            "sales_price_per_1000": sales_price,
            # `unit_price` ist in `QuoteItem` ein **Pflichtfeld**, und
            # `PurchaseOrder.items` ist genau diese Liste. Ohne den Wert ließ
            # sich eine so angelegte Bestellung nie speichern — der PUT scheiterte
            # mit 422 („items.0.unit_price: Field required"). Wie in
            # `build_quote_item` ist es der **VK je Stück**; `total_price` bleibt
            # EK-basiert, so wie `convert-to-purchase-order` es auch anlegt.
            "unit_price": sales_price / 1000.0,
            "price_per_1000": raw.get("price_per_1000") or sales_price,
            "total_price": round(qty / 1000.0 * purchase_price, 2),
            "supplier_id": supplier_id,
            "supplier_name": supplier_display,
            "approved": True,
        }
        processed_items.append(item)

    # Variants-Auflösung (Fingerprint + Auto-Create) wie in sales.py
    from .sales import _auto_link_articles
    pseudo = {"items": processed_items}
    pseudo = await _auto_link_articles(db, pseudo)
    processed_items = pseudo["items"]
    # Nur mit Schatten-Angebot entsteht eine Angebotsposition; dann tragen
    # Angebot, AB und Bestellung dieselbe Nummer (CLAUDE.md 5.15).
    if create_sales_quote:
        await ergaenze_kunden_artikelnummern(db, customer_id, processed_items)

    qc_cliche_multipliers = await load_cliche_multipliers(db)
    total_amount = bestellsumme(processed_items, qc_cliche_multipliers)

    now = datetime.now(timezone.utc)
    order_number = await generate_order_number()
    # Ein eigener Vorgang (CLAUDE.md 5.14, seit 2026-10-13) - Schnellanlage aus
    # dem Produktionsplan wie Nachbestellen aus dem Lagerbestand. Dieselbe
    # Nummer steht an Bestellung, Schatten-Angebot und AB. Erst nach allen
    # Pruefungen (#122). Eine `purchase_inquiry_id` kennt der Rumpf nicht.
    if not project_number:
        project_number = await generate_project_number()
    po_id = str(uuid.uuid4())

    quote_id = None
    if create_sales_quote:
        # Schatten-Quote anlegen (approved), damit Folgebelege referenzieren können
        from .helpers import generate_quote_number
        q_id = str(uuid.uuid4())
        q_number = await generate_quote_number()
        quote_items = []
        for it in processed_items:
            qi = {**it}
            price_per_1000 = float(it.get("sales_price_per_1000") or 0)
            qty = it.get("quantity", 0)
            # unit_price ist überall der Preis JE STÜCK (vgl. sales.py convert-to-quote).
            # Hier stand vorher der Preis je 1000 – GET /sales-quotes rechnet daraus
            # per Backfill `price_per_1000 = unit_price * 1000` und kam damit auf das
            # 1000-fache der echten Summe.
            qi["price_per_1000"] = price_per_1000
            qi["unit_price"] = price_per_1000 / 1000 if price_per_1000 else 0
            qi["total_price"] = round(qty / 1000.0 * price_per_1000, 2)
            quote_items.append(qi)
        q_subtotal = round(sum(qi.get("total_price", 0) for qi in quote_items)
                           + sum_cliche(quote_items, qc_cliche_multipliers), 2)
        q_tax = round(q_subtotal * steuersatz(customer), 2)
        customer_name = customer_display
        quote_doc = {
            "id": q_id,
            "quote_number": q_number,
            "project_number": project_number,
            "customer_id": customer_id,
            "customer_name": customer_name,
            "customer_address": customer.get("address"),
            "items": quote_items,
            "subtotal": q_subtotal,
            "tax_amount": q_tax,
            "total_amount": round(q_subtotal + q_tax, 2),
            # Wird direkt bestellt, ist das Schatten-Angebot auch bestellt -
            # dieselbe Regel wie bei "Bestellt" (`angebot_bestellt`).
            "status": "ordered" if status_target == "ordered" else "approved",
            "approved": True,
            "purchase_order_id": po_id,
            "created_at": now,
            "updated_at": now,
            "created_by": current_user.id,
            # Schatten-Angebot: der Anlegende ist der Verkaeufer (CLAUDE.md 5.11).
            "seller_id": current_user.id,
            "source": "quick_create_from_production_plan",
        }
        await db.sales_quotes.insert_one(quote_doc)
        await merke_kunden_artikelnummern(db, customer_id, quote_items, current_user.id)
        quote_id = q_id

    order_doc = {
        "id": po_id,
        "order_number": order_number,
        "project_number": project_number,
        "customer_id": customer_id,
        "customer_name": customer_display,
        "supplier_id": supplier_id,
        "supplier_name": supplier_display,
        "items": processed_items,
        "total_amount": total_amount,
        "status": status_target,
        "sales_quote_id": quote_id,
        "delivery_week": payload.get("delivery_week"),
        "delivery_year": payload.get("delivery_year"),
        "created_at": now,
        "updated_at": now,
        "created_by": current_user.id,
        "source": "quick_create_from_production_plan",
    }
    await db.purchase_orders.insert_one(order_doc)

    # If status_target == "ordered" → auto-create order confirmation (analog zum PUT-Endpoint)
    if status_target == "ordered":
        from .helpers import generate_confirmation_number
        conf_number = await generate_confirmation_number()
        subtotal_oc = round(sum(float(it.get("quantity", 0)) / 1000.0 * float(it.get("sales_price_per_1000", 0)) for it in processed_items)
                            + sum_cliche(processed_items, qc_cliche_multipliers), 2)
        tax_oc = round(subtotal_oc * steuersatz(customer), 2)
        await db.order_confirmations.insert_one({
            "id": str(uuid.uuid4()),
            "confirmation_number": conf_number,
            "project_number": project_number,
            "customer_id": customer_id,
            "customer_name": customer_display,
            "items": processed_items,
            "subtotal": subtotal_oc,
            "tax_amount": tax_oc,
            "total_amount": round(subtotal_oc + tax_oc, 2),
            # Bestaetigt wie jede AB zu einer bestellten Bestellung (CLAUDE.md
            # 5.5e) - bis 2026-10-12 stand hier "pending".
            "status": "confirmed",
            "purchase_order_id": po_id,
            "sales_quote_id": quote_id,
            "created_at": now,
            "updated_at": now,
            "created_by": current_user.id,
            "seller_id": await verkaeufer_fuer_ab(db, quote_id, current_user.id),
        })

    return {"order_id": po_id, "order_number": order_number, "sales_quote_id": quote_id}


@router.post("/purchase-orders/combine")
async def combine_purchase_orders(data: dict, current_user: User = Depends(get_current_user)):
    """Combine multiple purchase orders into one. Orders must share the same supplier and be in draft/pending status."""
    db = get_db()
    order_ids = as_ids(data.get("order_ids"), "order_ids")
    
    if len(order_ids) < 2:
        raise HTTPException(status_code=400, detail="Mindestens 2 Bestellungen zum Kombinieren erforderlich")
    
    # Load all selected orders
    orders = []
    for oid in order_ids:
        order = await db.purchase_orders.find_one({"id": oid}, {"_id": 0})
        if not order:
            raise HTTPException(status_code=404, detail=f"Bestellung {oid} nicht gefunden")
        orders.append(order)
    
    # Validate: every order must have a supplier_id AND they must all match
    missing_supplier = [o["order_number"] for o in orders if not o.get("supplier_id")]
    if missing_supplier:
        raise HTTPException(
            status_code=400,
            detail=f"Folgende Bestellungen haben keinen Lieferanten zugeordnet und können nicht kombiniert werden: {', '.join(missing_supplier)}",
        )
    supplier_ids = set(o.get("supplier_id") for o in orders)
    if len(supplier_ids) > 1:
        raise HTTPException(status_code=400, detail="Alle Bestellungen müssen denselben Lieferanten haben")
    
    # Validate: all must be in combinable status (not ordered/delivered/completed/merged)
    non_combinable = [o["order_number"] for o in orders
                      if o.get("status") in NICHT_KOMBINIERBARE_BESTELLSTATUS]
    if non_combinable:
        raise HTTPException(status_code=400, detail=f"Folgende Bestellungen können nicht kombiniert werden (bereits versendet/abgeschlossen): {', '.join(non_combinable)}")
    
    # Validate: none already merged
    already_merged = [o["order_number"] for o in orders if o.get("merged_into")]
    if already_merged:
        raise HTTPException(status_code=400, detail=f"Folgende Bestellungen sind bereits zusammengeführt: {', '.join(already_merged)}")
    
    # Generate new order number
    new_order_number = await generate_order_number()
    
    # Combine all items, re-numbering positions
    combined_items = []
    pos = 1
    source_quote_numbers = []
    source_customer_names = set()
    
    for order in orders:
        source_customer_names.add(order.get("customer_name", ""))
        source_quote_numbers.append(order.get("quote_number", ""))
        for item in order.get("items", []):
            item_copy = dict(item)
            item_copy["position_number"] = pos
            # Tag origin
            item_copy["source_order_number"] = order["order_number"]
            item_copy["source_customer_id"] = order.get("customer_id", "")
            item_copy["source_customer_name"] = order.get("customer_name", "")
            combined_items.append(item_copy)
            pos += 1

    total_amount = bestellsumme(combined_items, await load_cliche_multipliers(db))
    # Beide Notizen der Quellen als „[BEST-Nr] Text" (CLAUDE.md 5.1d). Die
    # interne wurde bis 2026-11-25 verworfen.
    combined_notes = sammelnotiz(orders, "notes", "order_number")
    combined_internal = sammelnotiz(orders, "internal_notes", "order_number")
    
    # Use first order's supplier info
    first_with_supplier = next((o for o in orders if o.get("supplier_id")), orders[0])
    
    new_order = {
        "id": str(uuid.uuid4()),
        "order_number": new_order_number,
        "project_number": orders[0].get("project_number"),
        "parent_order_number": None,
        "sales_quote_id": orders[0].get("sales_quote_id", ""),
        "quote_number": ", ".join(dict.fromkeys(source_quote_numbers)),
        "customer_id": orders[0].get("customer_id", ""),
        "customer_name": ", ".join(sorted(source_customer_names)) if len(source_customer_names) > 1 else orders[0].get("customer_name", ""),
        "supplier_id": first_with_supplier.get("supplier_id"),
        "supplier_name": first_with_supplier.get("supplier_name"),
        "folder_id": orders[0].get("folder_id"),
        "items": combined_items,
        "total_amount": total_amount,
        "notes": combined_notes,
        "internal_notes": combined_internal,
        "status": "pending",
        "merged_into": None,
        "merged_from": [o["order_number"] for o in orders],
        "delivery_method": orders[0].get("delivery_method"),
        "delivery_date": None,
        "payment_terms": orders[0].get("payment_terms"),
        "shipping_date": None,
        "delivery_week": None,
        "delivery_year": None,
        "created_by": current_user.id,
        "created_at": datetime.now(timezone.utc),
        "updated_at": None
    }
    
    # **Erst reservieren, dann einfuegen** (AUDIT.md #15). Vorher lief es
    # andersherum, und der Status stand nur in einer vorgelagerten Pruefung,
    # nicht im Filter: zwei gleichzeitige Aufrufe ueber ueberlappende
    # Bestellungen erzeugten zwei Sammelbestellungen ueber dieselben Positionen.
    reserviert = await reserviere_quellen(
        db.purchase_orders, orders, new_order_number,
        {"status": {"$nin": list(NICHT_KOMBINIERBARE_BESTELLSTATUS)}},
        "order_number", "Bestellung",
    )

    try:
        await db.purchase_orders.insert_one(new_order)
    except Exception:
        # Sonst waeren die Quellen aus dem Ablauf, ohne dass es eine
        # Sammelbestellung gibt, auf die sie zeigen.
        await gib_quellen_frei(db.purchase_orders, reserviert, new_order_number)
        raise

    return {**new_order, "_id": None}


# ============================================================================
# PRODUCTION PLAN ROUTES
# ============================================================================

def _split_entry_id(entry_id: str):
    """Parse a production-plan entry_id.

    Returns (real_po_id, supplier_id_or_None). Erwartetes Format:
        `{po_id}::{supplier_id_or_none}::{suffix}`  (KW-Suffix ist optional)

    Robustness: Wird eine 2-Segment-ID übergeben und das zweite Segment sieht
    aus wie ein KW-Suffix ("rest" oder "{kw}-{year}"), wird supplier_id als None
    interpretiert (kein Split nach Lieferant). So bleibt der Item-Filter korrekt,
    selbst wenn ein Client noch das alte 2-Segment-Format sendet.
    """
    if "::" not in entry_id:
        return entry_id, None
    parts = entry_id.split("::")
    po_id = parts[0]
    sid_raw = parts[1] if len(parts) > 1 else None
    if sid_raw is None:
        return po_id, None
    # KW-Suffix am mittleren Segment (nur bei alten 2-Segment-IDs möglich)
    if sid_raw == "rest" or ("-" in sid_raw and sid_raw.replace("-", "").isdigit()):
        return po_id, None
    return po_id, (None if sid_raw == "none" else sid_raw)


@router.get("/production-plan", response_model=List[ProductionPlanEntry])
async def get_production_plan(
    week: int = None, 
    year: int = None,
    supplier_id: str = None,
    current_user: User = Depends(get_current_user)
):
    """Get production plan entries, optionally filtered by week, year, and supplier.

    Bei Bestellungen mit unterschiedlichen Positions-Lieferanten wird pro Lieferant
    ein separater Eintrag zurückgegeben. Die Entry-ID ist dann `{po_id}::{supplier_id}`.
    Mengen (quantity, total_delivered) werden pro Lieferant aggregiert.
    Der Filter `supplier_id` matcht Bestellungen, sobald irgendeine Position (oder der
    Header) diesen Lieferanten hat.
    """
    db = get_db()
    
    # Build query filter
    query = {}
    if week is not None and year is not None:
        query = {
            "$or": [
                {"delivery_week": week, "delivery_year": year},
                {"delivery_week": None},
                {"delivery_week": {"$exists": False}}
            ]
        }
    
    # Etappe 3.2: Wir filtern NICHT mehr auf DB-Ebene nach delivery_week/delivery_year,
    # weil eine Bestellung Lieferungen in beliebigen KWs haben kann. Der Post-Filter
    # nach Aufbau der Zeilen prüft KW/Jahr auf jeder erzeugten Zeile.
    status_filter = {"status": {"$in": ["ordered", "delivered", "completed"]}}
    filters = [status_filter]
    if supplier_id:
        # Matcht Header ODER irgendeine Position mit diesem Lieferanten
        filters.append({"$or": [
            {"supplier_id": supplier_id},
            {"items.supplier_id": supplier_id},
        ]})
    
    final_query = {"$and": filters} if len(filters) > 1 else filters[0]
    
    # **Vollstaendig** (AUDIT.md #41): der Produktionsplan ist eine
    # Arbeitsliste. Was hier fehlt, wird nicht produziert - und niemand sieht
    # es. Die Menge ist ueber den Status begrenzt und schrumpft mit der
    # Abarbeitung; sie waechst nicht wie ein Archiv.
    orders = await alle_dokumente(db, "purchase_orders", final_query,
                                  zweck="Der Produktionsplan")

    entries = []
    for order in orders:
        # Get customer number
        customer = await db.customers.find_one({"id": order.get("customer_id")})
        customer_number = customer.get("customer_number") if customer else None
        
        # Anonym: from order or customer neutral_labels
        anonymous = order.get("anonymous_labels")
        if anonymous is None and customer:
            anonymous = customer.get("neutral_labels", False)
        
        # RPT: check if any item has rpt_infos
        has_rpt = order.get("is_repeat_order")
        if has_rpt is None:
            # Check linked sales inquiry items for rpt_infos
            quote_id = order.get("sales_quote_id") or order.get("quote_id")
            if quote_id:
                quote = await db.sales_quotes.find_one({"id": quote_id}, {"_id": 0, "inquiry_id": 1})
                if quote and quote.get("inquiry_id"):
                    si = await db.sales_inquiries.find_one({"id": quote["inquiry_id"]}, {"_id": 0, "items": 1})
                    if si:
                        has_rpt = any(item.get("rpt_infos") for item in si.get("items", []))
            if has_rpt is None:
                has_rpt = False
        
        # KW aus Versanddatum, sonst aus dem Bestellkopf - eine Stelle mit dem
        # Zulauf im Lagerbestand (`utils/kalenderwoche.liefer_kw`).
        calc_week, calc_year = liefer_kw(order)
        # Fallback: Bestellungen ohne shipping_date UND ohne delivery_week/-year
        # (z. B. neue Bestellungen, die direkt auf "bestellt" gesetzt wurden) landen
        # in der aktuellen KW, damit sie im Produktionsplan überhaupt sichtbar sind.
        if calc_week is None or calc_year is None:
            from datetime import date as _dc
            _today = _dc.today()
            _y, _w, _ = _today.isocalendar()
            calc_week = calc_week or _w
            calc_year = calc_year or _y

        order_items = order.get("items") or []
        # Gruppierung nach Positions-Lieferant. Positionen ohne supplier_id fallen auf
        # den Header-Lieferanten zurück, damit "alt-Bestellungen" weiterhin funktionieren.
        header_sid = order.get("supplier_id")
        header_sname = order.get("supplier_name")
        groups: Dict[str, Dict[str, Any]] = {}
        for it in order_items:
            sid = it.get("supplier_id") or header_sid
            sname = it.get("supplier_name") or header_sname
            key = sid or "__none__"
            g = groups.setdefault(key, {"supplier_id": sid, "supplier_name": sname, "items": []})
            g["items"].append(it)
        if not groups:
            groups["__none__"] = {"supplier_id": header_sid, "supplier_name": header_sname, "items": []}

        split = len(groups) > 1

        for key, g in groups.items():
            if supplier_id and g["supplier_id"] != supplier_id:
                continue
            grp_items = g["items"]
            total_quantity = sum(item.get("quantity", 0) for item in grp_items)
            total_delivered_sum = sum(int(d.get("quantity") or 0) for it in grp_items for d in (it.get("deliveries") or []))
            first_item = grp_items[0] if grp_items else {}

            # -------- KW-Split (Etappe 3.2) --------
            # Aggregiere Lieferungs-Mengen pro (KW, Jahr).
            from datetime import date as _date
            kw_buckets: Dict[tuple, int] = {}
            for it in grp_items:
                for d in (it.get("deliveries") or []):
                    ddate = d.get("delivered_date")
                    if not ddate:
                        continue
                    try:
                        dt = _date.fromisoformat(str(ddate)[:10])
                        yr, wk, _wd = dt.isocalendar()
                        kw_buckets[(wk, yr)] = kw_buckets.get((wk, yr), 0) + int(d.get("quantity") or 0)
                    except (ValueError, TypeError):
                        continue

            def _base_entry_id() -> str:
                # Immer 3-Segment-Format `{poId}::{sid_or_none}::{suffix}` verwenden,
                # damit das mittlere Segment eindeutig die supplier_id ist. Sonst
                # würde `_split_entry_id` bei nicht-gesplitteten Bestellungen den
                # KW-/rest-Suffix als supplier_id missinterpretieren.
                return f"{order.get('id')}::{g['supplier_id'] or 'none'}"

            def _build_entry(row_id_suffix: str, quantity_in_kw: int, dw, dyr, is_remainder: bool):
                base = _base_entry_id()
                entry_id_final = f"{base}::{row_id_suffix}" if row_id_suffix else base
                return ProductionPlanEntry(
                    id=entry_id_final,
                    purchase_order_id=order.get("id"),
                    order_number=order.get("order_number"),
                    customer_number=customer_number,
                    customer_name=order.get("customer_name") or "Unbekannt",
                    supplier_name=g["supplier_name"],
                    supplier_id=g["supplier_id"],
                    is_printed=first_item.get("print_sides") not in [None, "none", ""],
                    anonymous_labels=anonymous or False,
                    is_repeat_order=has_rpt or False,
                    format=masse_text(first_item.get('width'), first_item.get('length')),
                    material=first_item.get("material"),
                    specifications=None,
                    quantity=total_quantity,
                    total_delivered=total_delivered_sum,
                    quantity_in_kw=quantity_in_kw,
                    is_remainder=is_remainder,
                    delivery_week=dw,
                    delivery_year=dyr,
                    notes=order.get("notes"),
                    internal_notes=order.get("internal_notes"),
                    created_at=order.get("created_at"),
                )

            # 1) Eine Zeile pro belegter KW-Lieferung
            for (wk, yr), qty in sorted(kw_buckets.items(), key=lambda x: (x[0][1], x[0][0])):
                entries.append(_build_entry(f"{wk}-{yr}", qty, wk, yr, False))

            # 2) Rest-Zeile in delivery_week (falls Bestellmenge > Summe Lieferungen
            #    ODER wenn noch keine Lieferung angelegt wurde). `quantity_in_kw` immer 0
            #    für die Rest-Zeile — es ist ja per Definition NICHT in dieser KW geliefert.
            #    Der offene Rest ergibt sich aus `quantity` (Bestellmenge) - `total_delivered`.
            #
            #    ACHTUNG: Nur anlegen, wenn in `calc_week` nicht bereits eine Lieferzeile
            #    dieser Gruppe steht. Sonst erschiene die Bestellung in derselben Woche
            #    zweimal — einmal als KW-Lieferung, einmal als Rest. Das trat bei jeder
            #    Teillieferung auf, weil `calc_week` ohne `delivery_week`/`shipping_date`
            #    auf die aktuelle KW zurückfällt und Lieferungen typischerweise genau
            #    dort eingetragen werden. Die verbleibende Zeile zeigt den offenen Rest
            #    weiterhin über `quantity` vs. `total_delivered`.
            rest = max(int(total_quantity) - int(total_delivered_sum), 0)
            if (rest > 0 or total_delivered_sum == 0) and (calc_week, calc_year) not in kw_buckets:
                entries.append(_build_entry("rest", 0, calc_week, calc_year, True))

    # Post-Filter: bei week+year nur Zeilen dieser KW behalten (KW-Split kann
    # Zeilen in eine andere KW als die des PO-delivery_week verschieben).
    if week is not None and year is not None:
        entries = [e for e in entries if e.delivery_week == week and e.delivery_year == year]
    return entries


@router.get("/production-plan/search")
async def search_production_plan(q: str, current_user: User = Depends(get_current_user)):
    """Suche im Produktionsplan ueber alle Wochen (aus `purchase_orders`).

    Stand bis 2026-09-25 in `settings.py` und hing damit am Waechter
    `settings`: wer den Produktionsplan sehen durfte, aber nicht die
    Einstellungen, bekam in der Suche 403. Hier gilt `purchase` wie fuer den
    Plan selbst.
    """
    if not q or len(q) < 2:
        return []
    
    db = get_db()
    # Fuenf Felder je Bestellung - der Suchbegriff ist Text (AUDIT.md #27).
    search_regex = suchmuster(q)
    
    # Search in purchase_orders (the real data source for production plan)
    query = {
        "$and": [
            {"status": {"$in": ["ordered", "delivered", "completed"]}},
            {"$or": [
                {"order_number": search_regex},
                {"customer_name": search_regex},
                {"notes": search_regex},
                # Dort steht seit 2026-11-25 der Vermerk einer KW-Verschiebung.
                {"internal_notes": search_regex},
                {"items.material": search_regex},
                {"items.article_name": search_regex}
            ]}
        ]
    }
    
    orders = await db.purchase_orders.find(query, {"_id": 0}).sort("created_at", -1).to_list(100)
    
    entries = []
    for order in orders:
        customer = await db.customers.find_one({"id": order.get("customer_id")})
        customer_number = customer.get("customer_number") if customer else None
        total_quantity = sum(item.get("quantity", 0) for item in order.get("items", []))
        total_delivered = sum(item.get("delivered_quantity", 0) or 0 for item in order.get("items", []))
        first_item = order.get("items", [{}])[0] if order.get("items") else {}
        
        anonymous = order.get("anonymous_labels")
        if anonymous is None and customer:
            anonymous = customer.get("neutral_labels", False)
        
        has_rpt = order.get("is_repeat_order") or False
        
        calc_week, calc_year = liefer_kw(order)
        
        entry = ProductionPlanEntry(
            id=order.get("id"),
            purchase_order_id=order.get("id"),
            order_number=order.get("order_number"),
            customer_number=customer_number,
            customer_name=order.get("customer_name") or "Unbekannt",
            supplier_name=order.get("supplier_name"),
            supplier_id=order.get("supplier_id"),
            is_printed=first_item.get("print_sides") not in [None, "none", ""],
            anonymous_labels=anonymous or False,
            is_repeat_order=has_rpt,
            format=masse_text(first_item.get('width'), first_item.get('length')),
            material=first_item.get("material"),
            specifications=None,
            quantity=total_quantity,
            total_delivered=total_delivered,
            delivery_week=calc_week,
            delivery_year=calc_year,
            notes=order.get("notes"),
            internal_notes=order.get("internal_notes"),
            created_at=order.get("created_at")
        )
        entries.append(entry)
    
    return entries


@router.get("/production-plan/{po_id}/items")
async def get_production_plan_items(po_id: str, current_user: User = Depends(get_current_user)):
    """Get items for a specific purchase order in production plan.

    Bei composite entry_id (`{po_id}::{supplier_id}`) werden nur die Positionen
    des jeweiligen Lieferanten zurückgegeben. Jede Position bekommt zusätzlich
    `_real_index` (der echte Index in der raw PO items[]-Liste), damit
    nachgelagerte Endpoints (Reorder, Deviation-Mail, Wareneingang-CRUD) den
    korrekten Positions-Index adressieren können.
    """
    db = get_db()

    real_po_id, sid_filter = _split_entry_id(po_id)
    order = await db.purchase_orders.find_one({"id": real_po_id})
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found")

    items = order.get("items", [])
    if sid_filter is not None:
        header_sid = order.get("supplier_id")
        return [{**it, "_real_index": i} for i, it in enumerate(items) if (it.get("supplier_id") or header_sid) == sid_filter]
    return [{**it, "_real_index": i} for i, it in enumerate(items)]


@router.get("/production-plan/{po_id}/order-items")
async def get_production_plan_order_items(po_id: str, current_user: User = Depends(get_current_user)):
    """Get items for a specific purchase order in production plan (alternative endpoint).

    Wie /items, aber Response als `{items: [...], customer: {...}}`. Enthält
    ebenfalls `_real_index` pro Position. Der Customer-Block liefert Name +
    (Order-Bestätigungs-)E-Mail für Downstream-Aktionen (Deviation-Mail).
    """
    db = get_db()

    real_po_id, sid_filter = _split_entry_id(po_id)
    order = await db.purchase_orders.find_one({"id": real_po_id})
    if not order:
        raise HTTPException(status_code=404, detail="Production plan entry not found")

    items = order.get("items", [])
    if sid_filter is not None:
        header_sid = order.get("supplier_id")
        filtered = [{**it, "_real_index": i} for i, it in enumerate(items) if (it.get("supplier_id") or header_sid) == sid_filter]
    else:
        filtered = [{**it, "_real_index": i} for i, it in enumerate(items)]

    # Kundendaten für Deviation-Mail auflösen
    customer = None
    if order.get("customer_id"):
        customer = await db.customers.find_one({"id": order["customer_id"]}, {"_id": 0}) or None
    customer_email = None
    if customer:
        emails = customer.get("emails") or []
        for kind in ("order_confirmation", "invoice"):
            for c in emails:
                if c.get("type") == kind and c.get("email"):
                    customer_email = c["email"]
                    break
            if customer_email:
                break
        customer_email = customer_email or customer.get("email_order_confirmation") or customer.get("email")

    return {
        "items": filtered,
        "customer": {
            "id": order.get("customer_id"),
            "name": order.get("customer_name"),
            "email": customer_email,
        },
    }


def _kw_der_zeile(order: dict, entry_id: str) -> tuple:
    """Die KW, die der Produktionsplan fuer diese Zeile anzeigt.

    Eine Lieferzeile traegt ihre KW im Suffix der ID (`{po}::{sid}::47-2026`),
    die Restzeile die KW der Bestellung (`liefer_kw`), ohne jede Angabe die
    laufende Woche - derselbe Rueckfall wie in `get_production_plan`. Die
    Seite schickt beim Speichern das ganze Formular samt dieser KW mit; nur
    eine **andere** KW ist eine Verschiebung.
    """
    teile = entry_id.split("::")
    suffix = teile[-1] if len(teile) > 1 else ""
    if "-" in suffix and suffix.replace("-", "").isdigit():
        woche, jahr = suffix.split("-", 1)
        return int(woche), int(jahr)
    kw, jahr = liefer_kw(order)
    if kw is None or jahr is None:
        heute_jahr, heute_kw, _ = date.today().isocalendar()
        kw, jahr = kw or heute_kw, jahr or heute_jahr
    return kw, jahr


def _als_jahr(wert):
    try:
        return int(wert) if wert not in (None, "") else None
    except (TypeError, ValueError):
        return None


@router.put("/production-plan/{entry_id}")
async def update_production_plan_entry(entry_id: str, entry_update: ProductionPlanEntryUpdate, current_user: User = Depends(get_current_user)):
    """Update a production plan entry.

    Bei composite entry_id (`{po_id}::{supplier_id}`) wird die zugrundeliegende
    Purchase-Order über die reine PO-ID aktualisiert – Metadaten (Notizen, KW,
    Wiederholung, Anonym) gelten immer für die gesamte Bestellung.
    """
    db = get_db()

    real_entry_id, _ = _split_entry_id(entry_id)
    order = await db.purchase_orders.find_one({"id": real_entry_id})
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found")

    update_data = {}
    if entry_update.notes is not None:
        update_data["notes"] = entry_update.notes
    if entry_update.delivery_week is not None or entry_update.delivery_year is not None:
        # KW-Verschiebung: das Versanddatum geht mit (CLAUDE.md 5.5f) -
        # Produktionsplan und Zulauf lesen zuerst `shipping_date`.
        bisher_kw, bisher_jahr = liefer_kw(order)
        kw = entry_update.delivery_week if entry_update.delivery_week is not None else bisher_kw
        jahr = (entry_update.delivery_year if entry_update.delivery_year is not None
                else _als_jahr(order.get("delivery_year")) or bisher_jahr
                or date.today().isocalendar()[0])
        if kw is None:
            # Nur ein Jahr, keine Woche - wie bisher
            update_data["delivery_year"] = jahr
        elif (kw, jahr) == _kw_der_zeile(order, entry_id):
            # Unveraendert mitgeschickt. Eine Bestellung ganz ohne KW haelt die
            # angezeigte Woche fest wie bisher, ohne Versanddatum.
            if bisher_kw is None or bisher_jahr is None:
                update_data["delivery_week"] = kw
                update_data["delivery_year"] = jahr
        else:
            try:
                update_data.update(termine_bei_kw_verschiebung(order, kw, jahr))
            except ValueError:
                raise HTTPException(status_code=422,
                                    detail=f"KW {kw} gibt es im Jahr {jahr} nicht")
    if entry_update.is_repeat_order is not None:
        update_data["is_repeat_order"] = entry_update.is_repeat_order
    if entry_update.anonymous_labels is not None:
        update_data["anonymous_labels"] = entry_update.anonymous_labels
    if entry_update.total_delivered is not None:
        update_data["total_delivered"] = entry_update.total_delivered

    update_data["updated_at"] = datetime.now(timezone.utc).isoformat()

    await db.purchase_orders.update_one({"id": real_entry_id}, {"$set": update_data})

    return {"message": "Production plan entry updated successfully"}


def _resolve_item_index(order: dict, entry_id: str, item_index: int):
    """Löst composite-entry-ID + Item-Index auf den realen Item-Index in der PO auf."""
    _, sid_filter = _split_entry_id(entry_id)
    items = order.get("items", [])
    if sid_filter is not None:
        header_sid = order.get("supplier_id")
        filtered_indices = [i for i, it in enumerate(items) if (it.get("supplier_id") or header_sid) == sid_filter]
        if item_index < 0 or item_index >= len(filtered_indices):
            raise HTTPException(status_code=400, detail="Invalid item index")
        return filtered_indices[item_index]
    if item_index < 0 or item_index >= len(items):
        raise HTTPException(status_code=400, detail="Invalid item index")
    return item_index


def _sync_item_delivered(item: dict) -> int:
    """Rechnet delivered_quantity und ready_for_incoming aus deliveries neu.

    Muss nach jedem CRUD auf deliveries aufgerufen werden, bevor gespeichert wird.
    """
    deliveries = item.get("deliveries") or []
    total = sum(int(d.get("quantity") or 0) for d in deliveries)
    item["delivered_quantity"] = total if total > 0 else None
    item["ready_for_incoming"] = total > 0
    return total


async def _persist_items(db, real_entry_id: str, order: dict, items: list):
    """Speichert die Items zurück und aktualisiert order.total_delivered und ggf. Status."""
    total_delivered = sum(int(it.get("delivered_quantity") or 0) for it in items)
    update_fields = {
        "items": items,
        "total_delivered": total_delivered,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    if total_delivered > 0 and order.get("status") == "ordered":
        update_fields["status"] = "delivered"
    await db.purchase_orders.update_one({"id": real_entry_id}, {"$set": update_fields})


@router.put("/production-plan/{entry_id}/items/{item_index}/delivered-quantity")
async def update_delivered_quantity(entry_id: str, item_index: int, data: dict, current_user: User = Depends(get_current_user)):
    """LEGACY: Setzt die gesamte gelieferte Menge auf einen einzelnen Wert.

    Intern wird das im neuen `deliveries`-Array abgebildet: bestehende
    Teillieferungen werden durch EINE Teillieferung mit dem übergebenen Wert
    ersetzt. Datum = heute. Für granulare Steuerung neue Endpoints unter
    `/deliveries` nutzen.
    """
    db = get_db()
    real_entry_id, _ = _split_entry_id(entry_id)
    order = await db.purchase_orders.find_one({"id": real_entry_id})
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    items = order.get("items", [])
    real_index = _resolve_item_index(order, entry_id, item_index)

    delivered_qty = data.get("delivered_quantity")
    if delivered_qty and int(delivered_qty) > 0:
        items[real_index]["deliveries"] = [{
            "id": str(uuid.uuid4()),
            "quantity": int(delivered_qty),
            "delivered_date": datetime.now(timezone.utc).date().isoformat(),
            "notes": None,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "created_by": current_user.id,
        }]
    else:
        items[real_index]["deliveries"] = []
    _sync_item_delivered(items[real_index])
    await _persist_items(db, real_entry_id, order, items)
    return {
        "message": "Delivered quantity updated",
        "ready_for_incoming": bool(items[real_index].get("ready_for_incoming")),
    }


def _boxen_aus_rumpf(data: dict) -> list:
    """Die Box-Zeilen einer Lieferung aus dem Rumpf (CLAUDE.md 5.5, „Boxen je
    Lieferung“), geprueft ueber `utils/boxen.boxen_pruefen`. Ungueltig gibt
    422 mit dem Feldpfad (``["boxes", 0, "count"]``)."""
    try:
        return boxen_pruefen(data.get("boxes"))
    except BoxenFehler as fehler:
        raise HTTPException(status_code=422,
                            detail=[{"loc": list(fehler.loc), "msg": fehler.msg}])


def _menge_aus_boxen(boxes: list, quantity) -> int:
    """Mit Box-Zeilen ist die Menge der Lieferung **ihre Summe**.

    Eine mitgeschickte Menge muss dazu passen, sonst 422 - der Server rechnet
    die Summe selbst, verwirft aber keine abweichende Angabe stillschweigend.
    Der Dialog zeigt die Summe im schreibgeschuetzten Mengenfeld und schickt
    genau sie mit; eine fehlende Menge (``None``/``""``) ist ebenso richtig.
    """
    summe = boxen_summe(boxes)
    if quantity is None or (isinstance(quantity, str) and not quantity.strip()):
        return summe
    try:
        passt = (not isinstance(quantity, bool)) and float(quantity) == summe
    except (TypeError, ValueError):
        passt = False
    if not passt:
        raise HTTPException(status_code=422, detail=[{
            "loc": ["quantity"],
            "msg": (f"Mit Box-Zeilen ist die Menge ihre Summe ({stueck_text(summe)} Stück); "
                    "die Menge bitte weglassen oder die Summe schicken."),
        }])
    return summe


@router.get("/production-plan/{entry_id}/items/{item_index}/deliveries")
async def list_deliveries(entry_id: str, item_index: int, current_user: User = Depends(get_current_user)):
    """Alle Teillieferungen einer Position auflisten."""
    db = get_db()
    real_entry_id, _ = _split_entry_id(entry_id)
    order = await db.purchase_orders.find_one({"id": real_entry_id})
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    real_index = _resolve_item_index(order, entry_id, item_index)
    return {"deliveries": order["items"][real_index].get("deliveries") or []}


@router.post("/production-plan/{entry_id}/items/{item_index}/deliveries")
async def add_delivery(entry_id: str, item_index: int, data: dict, current_user: User = Depends(get_current_user)):
    """Fügt eine neue Teillieferung zu einer Position hinzu.

    Body: {quantity: int, delivered_date: 'YYYY-MM-DD', notes?: str,
    boxes?: [{count: int, per_box: int}]}

    Mit Box-Zeilen (CLAUDE.md 5.5, „Boxen je Lieferung“) ist ``quantity``
    deren Summe; der Server rechnet sie selbst, eine abweichende Menge gibt 422.
    """
    db = get_db()
    real_entry_id, _ = _split_entry_id(entry_id)
    order = await db.purchase_orders.find_one({"id": real_entry_id})
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    items = order.get("items", [])
    real_index = _resolve_item_index(order, entry_id, item_index)

    boxes = _boxen_aus_rumpf(data)
    quantity = _menge_aus_boxen(boxes, data.get("quantity")) if boxes else data.get("quantity")
    delivered_date = data.get("delivered_date")
    if not quantity or int(quantity) <= 0:
        raise HTTPException(status_code=400, detail="quantity muss > 0 sein")
    if not delivered_date:
        raise HTTPException(status_code=400, detail="delivered_date ist erforderlich (YYYY-MM-DD)")

    entry = {
        "id": str(uuid.uuid4()),
        "quantity": int(quantity),
        "delivered_date": str(delivered_date)[:10],
        "notes": data.get("notes"),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "created_by": current_user.id,
    }
    if boxes:
        entry["boxes"] = boxes
    deliveries = items[real_index].get("deliveries") or []
    deliveries.append(entry)
    items[real_index]["deliveries"] = deliveries
    _sync_item_delivered(items[real_index])
    await _persist_items(db, real_entry_id, order, items)
    return {"message": "Teillieferung hinzugefügt", "delivery": entry, "deliveries": deliveries}


@router.put("/production-plan/{entry_id}/items/{item_index}/deliveries/{delivery_id}")
async def update_delivery(entry_id: str, item_index: int, delivery_id: str, data: dict, current_user: User = Depends(get_current_user)):
    """Aktualisiert eine bestehende Teillieferung.

    ``boxes`` im Rumpf ersetzt die Box-Zeilen der Lieferung, ``[]`` (oder
    ``null``) loescht sie; ohne den Schluessel bleiben sie stehen. Hat die
    Lieferung danach Box-Zeilen, ist ``quantity`` deren Summe - eine
    abweichende mitgeschickte Menge gibt 422 (CLAUDE.md 5.5).
    """
    db = get_db()
    real_entry_id, _ = _split_entry_id(entry_id)
    order = await db.purchase_orders.find_one({"id": real_entry_id})
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    items = order.get("items", [])
    real_index = _resolve_item_index(order, entry_id, item_index)

    neue_boxen = _boxen_aus_rumpf(data) if "boxes" in data else None
    deliveries = items[real_index].get("deliveries") or []
    for d in deliveries:
        if d.get("id") == delivery_id:
            if neue_boxen is not None:
                if neue_boxen:
                    d["boxes"] = neue_boxen
                else:
                    d.pop("boxes", None)
            if d.get("boxes"):
                d["quantity"] = _menge_aus_boxen(d["boxes"], data.get("quantity"))
            elif "quantity" in data and data["quantity"] is not None:
                q = int(data["quantity"])
                if q <= 0:
                    raise HTTPException(status_code=400, detail="quantity muss > 0 sein")
                d["quantity"] = q
            if "delivered_date" in data and data["delivered_date"]:
                d["delivered_date"] = str(data["delivered_date"])[:10]
            if "notes" in data:
                d["notes"] = data["notes"]
            d["updated_at"] = datetime.now(timezone.utc).isoformat()
            d["updated_by"] = current_user.id
            break
    else:
        raise HTTPException(status_code=404, detail="Teillieferung nicht gefunden")

    items[real_index]["deliveries"] = deliveries
    _sync_item_delivered(items[real_index])
    await _persist_items(db, real_entry_id, order, items)
    return {"message": "Teillieferung aktualisiert", "deliveries": deliveries}


@router.delete("/production-plan/{entry_id}/items/{item_index}/deliveries/{delivery_id}")
async def delete_delivery(entry_id: str, item_index: int, delivery_id: str, current_user: User = Depends(get_current_user)):
    """Löscht eine Teillieferung."""
    db = get_db()
    real_entry_id, _ = _split_entry_id(entry_id)
    order = await db.purchase_orders.find_one({"id": real_entry_id})
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    items = order.get("items", [])
    real_index = _resolve_item_index(order, entry_id, item_index)

    deliveries = items[real_index].get("deliveries") or []
    new_deliveries = [d for d in deliveries if d.get("id") != delivery_id]
    if len(new_deliveries) == len(deliveries):
        raise HTTPException(status_code=404, detail="Teillieferung nicht gefunden")
    items[real_index]["deliveries"] = new_deliveries
    _sync_item_delivered(items[real_index])
    await _persist_items(db, real_entry_id, order, items)
    return {"message": "Teillieferung gelöscht", "deliveries": new_deliveries}


# ============================================================================
# PURCHASE INQUIRY EMAIL ROUTES
# ============================================================================

async def render_purchase_inquiry_email(db, inquiry: dict, language: str, message: str, *,
                                        empfaenger, current_user, filter_supplier_id=None,
                                        selected_item_ids=None, rpt_selections=None,
                                        visible_file_ids=None):
    """E-Mail-HTML einer Einkaufsanfrage aufbauen (CLAUDE.md 5.9c).

    Wird von **Versand und Vorschau** genutzt - sonst zeigt die Vorschau
    irgendwann etwas anderes, als tatsaechlich rausgeht. Beide geben die
    Empfaenger mit: sie bestimmen die Anrede.

    Die Anrede kommt aus den Ansprechpartnern des Lieferanten **dieser Mail**:
    ``filter_supplier_id`` (der Dialog schickt je Lieferant eine eigene Mail
    und nennt ihn), sonst der Lieferant der Anfrage. Ohne beide neutral.

    ``message`` ist der Freitext aus dem Dialog; er steht als Absatz nach der
    Positionsliste. Bis 2026-10-13 schickte der Dialog stattdessen Einleitung
    und Schluss als `custom_text`, der hier zerlegt wurde; das gibt es nicht
    mehr - die Texte sind abgestimmt (`email_service.LIEFERANTENMAIL`).

    Ergaenzt die Positionen um die RPT-Angaben der verknuepften
    Verkaufsanfrage (veraendert ``inquiry["items"]``).

    ``current_user`` ist der Absender: sein persoenlicher Teil steht ueber dem
    Firmenblock der Signatur „Einkauf“ (CLAUDE.md 5.9c, „Mail-Signaturen“).

    Liefert ``(html, positions_html, inline_anhaenge)``; ``positions_html``
    ist der Positionsblock fuer die Auswahlansicht im Dialog,
    ``inline_anhaenge`` das Logo der Signatur (Versand: an ``send_email``,
    Vorschau: als ``data:`` eingesetzt).
    """
    from services import email_service
    from .helpers import load_templates_for_items
    from .helpers.signaturen import signatur_fuer_mail

    # RPT-Angaben: die **eigene Kopie** der Einkaufsposition hat Vorrang -
    # dort steht ein auf der Detailseite geaenderter Preis (seit 2026-11-26,
    # CLAUDE.md 5.5g; Altbestand aus `rpt_purchase_prices` uebernommen).
    # Vorher ersetzte die Mail sie immer durch die der Verkaufsanfrage, und
    # der geaenderte Preis kam nie beim Lieferanten an. Die Verkaufsanfrage
    # fuellt nur noch Positionen ohne eigene Angaben (je Position ueber
    # Variante bzw. Artikel zugeordnet, wie bisher).
    inquiry_items = inquiry.get("items", [])
    for pi_item in inquiry_items:
        pi_item["rpt_infos"] = rpt_der_einkaufsposition(pi_item)
    sales_inquiry_id = inquiry.get("sales_inquiry_id")
    if sales_inquiry_id and any(not pi.get("rpt_infos") for pi in inquiry_items):
        sales_inquiry = await db.sales_inquiries.find_one({"id": sales_inquiry_id}, {"_id": 0})
        if sales_inquiry:
            sales_items = sales_inquiry.get("items", [])
            for pi_item in inquiry_items:
                if pi_item.get("rpt_infos"):
                    continue
                pi_variant_id = pi_item.get("variant_id")
                pi_article_id = pi_item.get("article_id")
                for si_item in sales_items:
                    si_variant_id = si_item.get("variant_id")
                    si_article_id = si_item.get("article_id")
                    if (pi_variant_id and pi_variant_id == si_variant_id) or (
                            not pi_variant_id and pi_article_id and pi_article_id == si_article_id):
                        if si_item.get("rpt_infos"):
                            pi_item["rpt_infos"] = si_item["rpt_infos"]
                        break
    inquiry["items"] = inquiry_items

    supplier_data = None
    lieferant_id = filter_supplier_id or inquiry.get("supplier_id")
    if lieferant_id:
        supplier_data = await db.suppliers.find_one({"id": lieferant_id}, {"_id": 0})

    company_settings = await db.company_settings.find_one({}, {"_id": 0})

    product_settings = await db.product_settings.find_one({}, {"_id": 0}) or {}

    # Load dynamic Product-Templates for positions
    templates_map = await load_templates_for_items(inquiry.get('items') or [])
    email_service.set_templates_data(templates_map)

    article_translations = {}
    article_ids = list(set(item.get('article_id') for item in inquiry.get('items', []) if item.get('article_id')))
    if article_ids and language != "de":
        async for art in db.articles.find({"id": {"$in": article_ids}}, {"_id": 0, "id": 1, "translations": 1}):
            if art.get('translations', {}).get(language):
                article_translations[art['id']] = art['translations'][language]

    # Eine Kollegin in Kopie macht aus "Ahmet Bey, merhaba," keine
    # Sammelanrede: interne Adressen zaehlen fuer die Anrede nicht mit.
    interne = ()
    if len(empfaenger) > 1:
        _, _, interne = await erlaubte_adressen(db)

    signatur_html, inline_anhaenge = await signatur_fuer_mail(
        db, "inquiry", current_user, language, company_settings=company_settings or {})
    html = email_service.generate_purchase_inquiry_email_html(
        inquiry, supplier_data, language, filter_supplier_id,
        custom_message=message,
        product_settings=product_settings,
        article_translations=article_translations,
        selected_item_ids=selected_item_ids,
        rpt_selections=rpt_selections,
        visible_file_ids=visible_file_ids,
        empfaenger=empfaenger, interne=interne, signatur_html=signatur_html,
    )
    positions_html = email_service.generate_purchase_inquiry_positions_html(
        inquiry, language, filter_supplier_id, product_settings=product_settings,
        article_translations=article_translations, selected_item_ids=selected_item_ids,
        rpt_selections=rpt_selections)
    return html, positions_html, inline_anhaenge


@router.get("/purchase-inquiries/{inquiry_id}/email-preview")
async def get_purchase_inquiry_email_preview(inquiry_id: str, language: str = "de", filter_supplier_id: str = None, current_user: User = Depends(get_current_user)):
    """Get email preview for purchase inquiry with optional supplier filtering for RPT infos"""
    from services.email_service import vorschau_mit_logo

    db = get_db()
    inquiry = await db.purchase_inquiries.find_one({"id": inquiry_id}, {"_id": 0})
    if not inquiry:
        raise HTTPException(status_code=404, detail="Purchase inquiry not found")

    html_content, positions_html, inline_anhaenge = await render_purchase_inquiry_email(
        db, inquiry, language, "", empfaenger=[], current_user=current_user,
        filter_supplier_id=optional_id(filter_supplier_id, "filter_supplier_id"))

    return {
        "subject": f"Anfrage {inquiry.get('inquiry_number', '')}",
        # Das Logo der Signatur als data:-URI - ein cid: kann der Browser
        # nicht aufloesen (CLAUDE.md 5.9c). Nur in der Vorschau.
        "html": vorschau_mit_logo(html_content, inline_anhaenge),
        # Von wem die Mail kommt, wohin Antworten gehen (CLAUDE.md 5.9a).
        "absender": absender_anzeige(await absender_des_nutzers(get_db(), current_user)),
        "positions_html": positions_html,
        "language": language,
        "filter_supplier_id": filter_supplier_id
    }


@router.post("/purchase-inquiries/{inquiry_id}/email-preview")
async def preview_purchase_inquiry_email(inquiry_id: str, preview_data: dict, current_user: User = Depends(get_current_user)):
    """Vorschau der Anfrage-Mail, ohne zu versenden (CLAUDE.md 5.9c).

    Body: ``{"language", "message", "recipient_emails", "filter_supplier_id",
    "selected_item_ids", "rpt_selections", "selected_file_ids"}`` - dieselben
    Angaben wie beim Versand; die Empfaenger bestimmen die Anrede, ohne
    Pflicht und ungeprueft (die Vorschau verschickt nichts).
    """
    from services.email_service import vorschau_mit_logo

    db = get_db()
    inquiry = await db.purchase_inquiries.find_one({"id": inquiry_id}, {"_id": 0})
    if not inquiry:
        raise HTTPException(status_code=404, detail="Purchase inquiry not found")

    language = preview_data.get("language", "de")
    html_content, positions_html, inline_anhaenge = await render_purchase_inquiry_email(
        db, inquiry, language, preview_data.get("message", ""),
        empfaenger=vorschau_empfaenger(preview_data), current_user=current_user,
        filter_supplier_id=optional_id(preview_data.get("filter_supplier_id"), "filter_supplier_id"),
        selected_item_ids=preview_data.get("selected_item_ids"),
        rpt_selections=preview_data.get("rpt_selections"),
        # Die Vorschau zeigt dieselbe Anhaenge-Zeile wie die spaetere Mail.
        visible_file_ids=preview_data.get("selected_file_ids"))

    return {
        "subject": f"Anfrage {inquiry.get('inquiry_number', '')}",
        "html": vorschau_mit_logo(html_content, inline_anhaenge),
        # Von wem die Mail kommt, wohin Antworten gehen (CLAUDE.md 5.9a).
        "absender": absender_anzeige(await absender_des_nutzers(get_db(), current_user)),
        "positions_html": positions_html,
        "language": language
    }


@router.post("/purchase-inquiries/{inquiry_id}/send-email")
async def send_purchase_inquiry_email(inquiry_id: str, email_data: dict, current_user: User = Depends(get_current_user), schutz: Versandschutz = Depends(versandschutz)):
    """Send purchase inquiry via email with RPT info filtered by supplier"""
    from services import email_service

    db = get_db()
    inquiry = await db.purchase_inquiries.find_one({"id": inquiry_id}, {"_id": 0})
    if not inquiry:
        raise HTTPException(status_code=404, detail="Purchase inquiry not found")

    # Empfaenger pruefen (AUDIT.md #7). `alle_lieferanten`, weil der
    # Versand-Dialog der Einkaufsanfrage bewusst **alle** Lieferanten anbietet
    # und nicht nur die der Anfrage (CLAUDE.md 5.9) - eine Nachproduktion geht
    # regelmaessig an ein zweites Haus. Ausgeschlossen bleibt damit trotzdem
    # alles, was gar kein Geschaeftspartner ist.
    #
    # Mehrere Adressen in einem Aufruf gehen in **eine** Mail und sehen
    # einander. Genau deshalb buendelt die Oberflaeche nur Adressen **desselben
    # Lieferanten** (CLAUDE.md 5.9b): eine Anfrage geht regelmaessig an
    # mehrere Haeuser, und keines davon darf sehen, dass dieselbe Anfrage beim
    # Wettbewerber liegt. Hier kommt deshalb je Lieferant ein eigener Aufruf an.
    recipient_emails = empfaenger_liste(email_data)
    # Und der Server prueft es jetzt auch (AUDIT.md #140): alle externen
    # Adressen eines Aufrufs muessen zu einem Lieferanten gehoeren - zu dem,
    # fuer den der Inhalt zugeschnitten ist, wenn `filter_supplier_id` steht.
    filter_supplier_id = optional_id(email_data.get("filter_supplier_id"), "filter_supplier_id")
    herkuenfte = await pruefe_empfaenger_liste(
        db, recipient_emails, current_user, alle_lieferanten=True, nur_ein_haus=True,
        fuer_lieferant=filter_supplier_id)

    # Bremse und Wiederholungsschutz, vor dem Rendern (AUDIT.md #94).
    await schutz.pruefen(db, current_user, belegart="purchase_inquiry", beleg_id=inquiry_id,
                         empfaenger=recipient_emails, beleg="Die Einkaufsanfrage")

    language = email_data.get("language", "de")
    include_attachments = email_data.get("include_attachments", False)
    # Auswahl der Druckdaten aus dem Versand-Dialog, je Empfänger. `None` = der
    # alte Weg über `include_attachments` (siehe unten bei den Anhängen).
    selected_file_ids = email_data.get("selected_file_ids")

    # E-Mail-HTML über denselben Helper wie die Vorschau
    html_content, _, inline_anhaenge = await render_purchase_inquiry_email(
        db, inquiry, language, email_data.get("message", ""),
        empfaenger=recipient_emails, current_user=current_user,
        filter_supplier_id=filter_supplier_id,
        selected_item_ids=email_data.get("selected_item_ids"),
        rpt_selections=email_data.get("rpt_selections"),
        visible_file_ids=selected_file_ids)

    # Prepare attachments
    attachments = []
    
    # 1. Druckdaten der Positionen.
    #    `selected_file_ids` ist die Auswahl aus dem Versand-Dialog und gilt je
    #    Empfänger. Fehlt der Schlüssel ganz, greift der alte Alles-oder-nichts-
    #    Schalter `include_attachments` — daran hängen ältere Aufrufer und Tests.
    #    Eine *leere Liste* heißt dagegen ausdrücklich „keine Druckdaten".
    if selected_file_ids is not None or include_attachments:
        # Positions-Anhänge sind Referenzen auf `customer_files`; `resolve_attachment_contents`
        # lädt sie in EINEM Query nach und respektiert Legacy-Inline-Daten.
        item_attachments = []
        seen_refs = set()

        def _collect(source_items):
            for item in source_items or []:
                for att in item.get("attachments", []) or []:
                    # Dedupe über die Datei-Identität, nicht über den Dateinamen:
                    # dieselbe Datei kann in EA und verknüpfter VA referenziert sein.
                    key = att.get("file_id") or f"inline:{att.get('filename')}"
                    if key in seen_refs:
                        continue
                    seen_refs.add(key)
                    item_attachments.append(att)

        _collect(inquiry.get("items"))

        # Also check sales inquiry for attachments if linked
        if inquiry.get("sales_inquiry_id"):
            sales_inquiry = await db.sales_inquiries.find_one({"id": inquiry["sales_inquiry_id"]}, {"_id": 0})
            if sales_inquiry:
                _collect(sales_inquiry.get("items"))

        item_attachments = filter_attachments_by_file_ids(item_attachments, selected_file_ids)
        attachments.extend(await resolve_attachment_contents(db, item_attachments))


    # 2. Global email attachments - ALWAYS process if selected (independent of include_attachments checkbox)
    selected_attachment_ids = as_ids(
        email_data.get("attachment_ids") or email_data.get("selected_attachments"), "attachment_ids")
    if selected_attachment_ids:
        for att_id in selected_attachment_ids:
            email_att = await db.email_attachments.find_one({"id": att_id}, {"_id": 0})
            if email_att:
                file_content = email_att.get("file_data") or email_att.get("data")
                if file_content and email_att.get("filename"):
                    attachments.append({
                        "filename": email_att.get("filename"),
                        "content": file_content
                    })
    
    # 3. Custom file attachment (individueller Anhang)
    # Typ und Groesse pruefen (AUDIT.md #7).
    geprueft = clean_attachment(email_data.get("custom_attachment"))
    if geprueft:
        attachments.append(geprueft)
    
    betreff = f"Anfrage {inquiry.get('inquiry_number', '')}"
    # Das Logo der Signatur geht als Inline-Anhang mit (cid:) und
    # bewusst **nicht** in `attachments`: es ist Teil der Mail, kein
    # gewaehlter Anhang, und gehoert nicht ins Versandprotokoll.
    # Absender: der versendende Mitarbeiter (CLAUDE.md 5.9a).
    absender = await absender_des_nutzers(db, current_user)
    result = await email_service.send_email(
        absender=absender,
        to=recipient_emails,
        subject=betreff,
        html_content=html_content,
        attachments=attachments if attachments else None,
        inline_attachments=inline_anhaenge,
    )

    assert_mail_versendet(result, "Die Einkaufsanfrage")
    # Am Beleg steht der **Lieferant**, nicht der Kunde des Auftrags: die Mail
    # ging an ein Lieferantenhaus, und in einer Kundenauskunft (CLAUDE.md 5.12)
    # haette die Adresse genau die Bezugsquelle offengelegt, die
    # `INTERN_IM_KUNDENEXPORT` sonst herausnimmt.
    await protokolliere_viele(
        db, absender=absender, herkuenfte=herkuenfte, belegart="purchase_inquiry",
        beleg_id=inquiry_id,
        belegnummer=inquiry.get("inquiry_number"),
        betreff=betreff, anhaenge=attachments,
        nutzer_id=current_user.id,
        lieferant_id=filter_supplier_id)
    # Nur ein Entwurf wird "versendet" (AUDIT.md #142): ein zweiter Versand
    # nimmt Freigabe, Bestellung oder Zahlung nicht zurueck.
    await markiere_versendet(db, "purchase_inquiry", inquiry_id)
    
    return result


@router.get("/purchase-inquiries/{inquiry_id}/mails")
async def get_purchase_inquiry_mails(inquiry_id: str, current_user: User = Depends(get_current_user)):
    """Versandprotokoll: an wen ist dieser Beleg gegangen (AUDIT.md #7).

    Liegt bewusst in **diesem** Router: der Modul-Waechter (CLAUDE.md 5.8)
    haengt am Router, damit sieht das Protokoll nur, wer den Beleg selbst
    sehen darf. Ein eigener Sammel-Endpunkt haette dafuer ein eigenes Modul
    gebraucht, das es nicht gibt.
    """
    return await protokoll(get_db(), "purchase_inquiry", inquiry_id)

@router.put("/purchase-inquiries/{inquiry_id}/items/{item_index}/price-calculation")
async def save_price_calculation(inquiry_id: str, item_index: int, calc_data: dict, current_user: User = Depends(get_current_user)):
    """Save price calculation data for a specific item in a purchase inquiry"""
    db = get_db()
    
    inquiry = await db.purchase_inquiries.find_one({"id": inquiry_id}, {"_id": 0})
    if not inquiry:
        raise HTTPException(status_code=404, detail="Purchase inquiry not found")
    
    items = inquiry.get("items", [])
    if item_index < 0 or item_index >= len(items):
        raise HTTPException(status_code=404, detail="Item not found")
    
    # Verkaufspreis aus Kalkulation übernehmen
    selected_verkaufspreis = calc_data.pop("selected_verkaufspreis", None)
    
    # Speichere die Preiskalkulation im Item
    items[item_index]["price_calculation"] = calc_data
    if selected_verkaufspreis is not None:
        items[item_index]["sales_price_per_1000"] = selected_verkaufspreis
    
    # Update in der Datenbank
    await db.purchase_inquiries.update_one(
        {"id": inquiry_id},
        {"$set": {"items": items, "updated_at": datetime.now(timezone.utc)}}
    )
    
    # Auch in der Sales Inquiry aktualisieren wenn vorhanden
    sales_inquiry_id = inquiry.get("sales_inquiry_id")
    if sales_inquiry_id:
        sales_inquiry = await db.sales_inquiries.find_one({"id": sales_inquiry_id}, {"_id": 0})
        if sales_inquiry:
            sales_items = sales_inquiry.get("items", [])
            position_number = items[item_index].get("position_number")
            for i, s_item in enumerate(sales_items):
                if s_item.get("position_number") == position_number:
                    sales_items[i]["price_calculation"] = calc_data
                    if selected_verkaufspreis is not None:
                        sales_items[i]["price_per_1000"] = selected_verkaufspreis
                    break
            
            await db.sales_inquiries.update_one(
                {"id": sales_inquiry_id},
                {"$set": {"items": sales_items, "updated_at": datetime.now(timezone.utc)}}
            )
    
    return {"success": True, "message": "Price calculation saved"}


@router.put("/purchase-inquiries/{inquiry_id}/items/{item_index}/variants")
async def save_item_variants(inquiry_id: str, item_index: int, variants: list = Body(...), current_user: User = Depends(get_current_user)):
    """Preiszeilen einer Position speichern, mit ihrer Kalkulation.

    Einziger Aufrufer ist der Dialog „Alle kalkulieren“ (``AllCalcModal``).
    Seit 2026-11-27 (CLAUDE.md 5.4, ``utils/kalkulationszeilen``):

    * jede Zeile wird gegen ``ItemVariant`` geprueft und **typisiert**
      gespeichert - Zahlen als Zahl (auch „12,5“), Unlesbares ist ein 422;
      eine Zeile ohne ``id`` bekommt hier ihre feste;
    * ``_variants``/``_itemIndex`` fliegen aus ``price_calculation``, auch
      verschachtelt (bis dahin wuchs jede Zeile je Lauf um den Faktor 4);
    * hat die Position schon Zeilen, bleiben deren Material, Staerke, Verbund
      und Menge, wie sie gespeichert sind (Zuordnung ueber die ``id``, sonst
      bei gleicher Zeilenzahl ueber die Stelle). Ein alter Tab, der dort noch
      Kalkulationsnamen hineinschreibt, speichert seine Kalkulation, ohne die
      Zeile zu veraendern. Eine Zeile ohne Gegenstueck ist neu.
    """
    db = get_db()
    # Geld und Mengen nie negativ (AUDIT.md #77).
    assert_keine_negativen_betraege(variants)

    inquiry = await db.purchase_inquiries.find_one({"id": inquiry_id}, {"_id": 0})
    if not inquiry:
        raise HTTPException(status_code=404, detail="Purchase inquiry not found")

    items = inquiry.get("items", [])
    if item_index < 0 or item_index >= len(items):
        raise HTTPException(status_code=404, detail="Item not found")

    zeilen = _preiszeilen_zum_speichern(variants, items[item_index].get("variants") or [])
    assert_keine_negativen_betraege(zeilen)

    ergebnis = await db.purchase_inquiries.update_one(
        {"id": inquiry_id, f"items.{item_index}.position_number": items[item_index].get("position_number")},
        {"$set": {f"items.{item_index}.variants": zeilen, "updated_at": datetime.now(timezone.utc)}}
    )
    if not ergebnis.matched_count:
        raise HTTPException(status_code=409, detail="Die Positionen der Anfrage wurden inzwischen geändert. Bitte neu laden.")

    return {"success": True, "message": "Variants saved"}


def _preiszeilen_zum_speichern(variants: list, bestand: list) -> list:
    """Die Zeilen, wie ``save_item_variants`` sie speichert - oder 422."""
    fehler, gelesen = [], []
    for nr, zeile in enumerate(variants, start=1):
        if not isinstance(zeile, dict):
            fehler.append(f"Preiszeile {nr}: keine Zeile")
            continue
        zeile, unlesbar = zahlen_der_zeile(zeile)
        for feld, wert in unlesbar:
            fehler.append(f"Preiszeile {nr}: {FELDNAMEN.get(feld, feld)} „{wert}“ ist keine "
                          f"{'ganze ' if feld in GANZZAHLEN else ''}Zahl")
        gelesen.append(zeile)
    if fehler:
        raise HTTPException(status_code=422, detail="; ".join(fehler))

    bestand = [v for v in bestand if isinstance(v, dict)]
    zeilen, _ = identitaet_schuetzen(gelesen, bestand)

    aus = []
    for nr, zeile in enumerate(zeilen, start=1):
        zeile = dict(zeile)
        # Pflichtfelder ohne None im Modell: fehlt der Wert, gilt die Vorgabe
        # (``id`` neu, keine Menge, kein Verbund, keine Basis).
        for feld in ("id", "quantity", "compound_materials", "is_base"):
            if zeile.get(feld) in (None, ""):
                zeile.pop(feld, None)
        if isinstance(zeile.get("price_calculation"), dict):
            zeile["price_calculation"] = ohne_verschachtelung(zeile["price_calculation"])
        try:
            aus.append(ItemVariant(**zeile).model_dump())
        except ValidationError as exc:
            fehler += [f"Preiszeile {nr}: {'.'.join(str(t) for t in e['loc'])}: {e['msg']}"
                       for e in exc.errors()]
    if fehler:
        raise HTTPException(status_code=422, detail="; ".join(fehler))
    return aus


async def _lagerware_positionen(db, items: list) -> set:
    """``id()`` der Positionen, die Lagerware sind: mit ``is_stock_item``,
    oder ihr ``(article_id, variant_id)`` ist ein Lagerware-Stammsatz.

    Die Einkaufsanfrage kennt ``is_stock_item`` nicht (``PurchaseInquiryItem``
    verwirft es). "Nachbestellen" aus dem Lagerbestand legt die Position mit
    der Variante des Stammsatzes an, aber nicht zwingend mit derselben
    Spezifikation (das Formular belegt etwa die Farbanzahl mit "0" vor). Ein
    neuer Artikel dafuer stuende im Lager neben der Lagerware statt unter ihr.
    Ein Zugriff fuer alle Positionen.
    """
    from models.stock_article import normalize_variant_id

    ergebnis = {id(it) for it in items if it.get("is_stock_item")}
    produkte = sorted({it.get("article_id") for it in items
                       if isinstance(it.get("article_id"), str) and it.get("article_id")})
    if not produkte:
        return ergebnis
    stamm = {
        (sa.get("article_id"), normalize_variant_id(sa.get("variant_id")))
        async for sa in db.stock_articles.find(
            {"article_id": {"$in": produkte}}, {"_id": 0, "article_id": 1, "variant_id": 1})
    }
    for it in items:
        if (it.get("article_id"), normalize_variant_id(it.get("variant_id"))) in stamm:
            ergebnis.add(id(it))
    return ergebnis


@router.post("/purchase-inquiries/{inquiry_id}/convert-to-order")
async def convert_purchase_inquiry_to_order(inquiry_id: str, current_user: User = Depends(get_current_user)):
    """Einkaufsanfrage direkt in eine Bestellung überführen — nur fürs eigene Lager.

    Der normale Weg einer Einkaufsanfrage führt über ein **Angebot**: der Kunde
    soll sehen und freigeben, was ihn erwartet. Bei einer Nachbestellung ins
    eigene Lager gibt es aber keinen Kunden — dort wäre das Angebot eine Zusage
    an sich selbst und der Umweg reine Arbeit. Deshalb ist dieser Weg bewusst
    **auf den Lager-Kunden beschränkt**; für alle anderen bleibt es beim
    Angebot.

    Wie `convert-to-purchase-order` entsteht **je Lieferant** eine Bestellung
    (Unternummern `-1`, `-2`, …), immer als Entwurf.
    """
    from services.logistics_service import ensure_warehouse_customer
    import uuid as uuid_module

    db = get_db()
    inquiry = await db.purchase_inquiries.find_one({"id": inquiry_id}, {"_id": 0})
    if not inquiry:
        raise HTTPException(status_code=404, detail="Einkaufsanfrage nicht gefunden")

    warehouse = await ensure_warehouse_customer(db)
    if inquiry.get("customer_id") != warehouse["id"]:
        raise HTTPException(status_code=400, detail=(
            "Direkt bestellen geht nur bei Anfragen auf das eigene Lager. "
            "Für einen Kunden führt der Weg über das Angebot – er soll freigeben, "
            "was bestellt wird."
        ))

    source_items = inquiry.get("items") or []
    if not source_items:
        raise HTTPException(status_code=400, detail="Die Anfrage hat keine Positionen")

    ohne_lieferant = [str(i.get("position_number") or "?") for i in source_items
                      if not i.get("supplier_id")]
    if ohne_lieferant:
        raise HTTPException(status_code=400, detail=(
            f"Ohne Lieferant lässt sich nicht bestellen – Position(en) "
            f"{', '.join(ohne_lieferant)} ergänzen."
        ))

    now = datetime.now(timezone.utc)

    processed = []
    for idx, raw in enumerate(source_items):
        qty = float(raw.get("quantity") or 0)
        if qty <= 0:
            raise HTTPException(status_code=400,
                                detail=f"Position {raw.get('position_number') or idx + 1}: Menge fehlt")
        ek = float(raw.get("purchase_price_per_1000") or 0)
        vk = float(raw.get("sales_price_per_1000") or raw.get("price_per_1000") or 0)
        item = {k: v for k, v in raw.items()
                if k not in ("staffed_prices", "variants", "rpt_purchase_prices")}
        # RPT: die eigene Kopie der Einkaufsanfrage samt geaendertem Preis
        # (CLAUDE.md 5.5g), Altbestand aus `rpt_purchase_prices`.
        item["rpt_infos"] = rpt_der_einkaufsposition(raw)
        item.update({
            "id": str(uuid_module.uuid4()),
            "position_number": raw.get("position_number") or (idx + 1),
            "quantity": int(qty),
            "purchase_price_per_1000": ek,
            "price_per_1000": vk,
            # `unit_price` ist in `QuoteItem` Pflicht – fehlt es, lässt sich die
            # Bestellung später nicht speichern (siehe quick-create, 2026-08-17).
            "unit_price": vk / 1000.0,
            "total_price": round(qty / 1000.0 * ek, 2),
            "approved": True,
        })
        # Lieferzeit der bestellten Variante (Material/Staerke, Lieferant,
        # Menge), sonst bleibt die der Position (CLAUDE.md 5.5f). Die
        # Varianten selbst gehen nicht in die Bestellung.
        variante = lieferzeit_der_variante(raw, raw.get("supplier_id"), int(qty))
        if variante:
            item.update(variante)
        processed.append(item)

    # Der Artikel folgt der Spezifikation (seit 2026-11-12, CLAUDE.md 5.1b):
    # wie bei der Schnellanlage der passende Artikel, sonst ein neuer. Eine
    # veraltete `variant_id` (Spezifikation in der Anfrage geaendert) heilt
    # dabei. Nach allen Pruefungen, der Schritt legt Artikel an. Lagerware
    # bleibt bei ihrem Artikel - daran haengt der Bestand (CLAUDE.md 5.5c).
    lagerware = await _lagerware_positionen(db, processed)
    await auto_link_articles(
        db, {"items": [it for it in processed if id(it) not in lagerware]})

    # Die Nummer erst nach allen Pruefungen (AUDIT.md #122): eine Position
    # ohne Menge verbrauchte vorher eine BEST-Nummer.
    base_number = await generate_order_number()
    # Altbestand ohne Projektnummer bekommt hier eine, nachgetragen auch an der
    # Anfrage (2026-10-13) - sonst stuenden Anfrage und Bestellung ohne Vorgang.
    project_number = await projektnummer_der_anfrage(db, inquiry)
    cliche_multipliers = await load_cliche_multipliers(db)
    from collections import defaultdict
    groups = defaultdict(list)
    for item in processed:
        groups[item["supplier_id"]].append(item)

    created = []
    for sub_index, (supplier_id, items_for_supplier) in enumerate(groups.items(), start=1):
        number = base_number if len(groups) == 1 else f"{base_number}-{sub_index}"
        # Die Lieferzeit des Lieferanten steht nur im Stamm - einmal je Gruppe
        # laden und an jede Position schreiben, wie `convert-to-quote`. Sie
        # bleibt an der Bestellposition, damit "Bestellt" damit rechnen kann.
        lieferant = await db.suppliers.find_one(
            {"id": supplier_id}, {"_id": 0, "delivery_time_min": 1, "delivery_time_max": 1}) or {}
        for it in items_for_supplier:
            it["supplier_delivery_time_min"] = lieferant.get("delivery_time_min")
            it["supplier_delivery_time_max"] = lieferant.get("delivery_time_max")
        total = bestellsumme(items_for_supplier, cliche_multipliers)
        order = {
            "id": str(uuid_module.uuid4()),
            "order_number": number,
            "parent_order_number": None if len(groups) == 1 else base_number,
            "project_number": project_number,
            # Herkunft: die Bestellung stammt aus dieser Anfrage, nicht aus einem
            # Angebot. `sales_quote_id` bleibt bewusst leer.
            "purchase_inquiry_id": inquiry_id,
            "inquiry_number": inquiry.get("inquiry_number"),
            "sales_quote_id": None,
            "quote_number": "",
            "customer_id": inquiry.get("customer_id"),
            "customer_name": inquiry.get("customer_name") or warehouse.get("company"),
            "supplier_id": supplier_id,
            "supplier_name": items_for_supplier[0].get("supplier_name"),
            "items": items_for_supplier,
            "total_amount": total,
            "notes": inquiry.get("notes"),
            # Der Herkunftsvermerk stand schon immer hier; der interne Text der
            # Anfrage kommt dazu (CLAUDE.md 5.1d).
            "internal_notes": interne_notiz(
                inquiry.get("internal_notes"),
                f"Aus Einkaufsanfrage {inquiry.get('inquiry_number') or ''}",
                vermerk_ohne_text=True),
            "status": "draft",
            # Versanddatum, Liefertermin, KW und `*_auto` wie beim Angebot;
            # eine Wunsch-KW gibt es hier nicht (CLAUDE.md 5.5f).
            **kopffelder_der_termine(items_for_supplier, now),
            "created_at": now,
            "updated_at": now,
            "created_by": current_user.id,
            "source": "convert_from_purchase_inquiry",
        }
        await db.purchase_orders.insert_one(order)
        created.append({"order_id": order["id"], "order_number": number,
                        "supplier_name": order["supplier_name"]})

    await db.purchase_inquiries.update_one(
        {"id": inquiry_id}, {"$set": {"status": "ordered", "updated_at": now}})

    if len(created) == 1:
        return {"message": f"Bestellung {created[0]['order_number']} erstellt",
                "order_id": created[0]["order_id"],
                "order_number": created[0]["order_number"], "orders": created}
    return {"message": f"{len(created)} Bestellungen erstellt",
            "order_number": base_number, "orders": created}


@router.post("/purchase-inquiries/{inquiry_id}/convert-to-quote")
async def convert_purchase_inquiry_to_sales_quote(inquiry_id: str, current_user: User = Depends(get_current_user)):
    """Convert a purchase inquiry to a sales quote"""
    from .helpers import generate_quote_number
    from .settings import apply_cliche_cost_rounding
    import uuid as uuid_module
    
    db = get_db()
    inquiry = await db.purchase_inquiries.find_one({"id": inquiry_id}, {"_id": 0})
    if not inquiry:
        raise HTTPException(status_code=404, detail="Purchase inquiry not found")
    
    # Pflichtangaben je Position (Preis je Kombination, CLAUDE.md 5.4,
    # ``utils/preiszeilen_pflicht``): jede **angebotene** Preiszeile braucht
    # EK, Lieferant und Lieferzeit, nicht angebotene werden uebersprungen;
    # eine Position mit Zeilen braucht mindestens eine angebotene, und bei
    # Alternativen steht zu jeder Kombination aus Material x Druck eine
    # gespeicherte Zeile. Ohne Zeilen gelten die Felder der Position.
    missing = []
    for item in inquiry.get("items", []):
        pos = item.get("position_number", 1)
        fields = fehlende_preisangaben(item)
        if fields:
            missing.append(f"Position {pos}: {' | '.join(fields)}")
    if missing:
        raise HTTPException(status_code=400, detail="Pflichtfelder fehlen – " + " | ".join(missing))
    
    # Get the linked sales inquiry for customer data
    sales_inquiry = None
    if inquiry.get("sales_inquiry_id"):
        sales_inquiry = await db.sales_inquiries.find_one({"id": inquiry["sales_inquiry_id"]}, {"_id": 0})
    
    # Get business rules for cliche cost rounding
    business_rules = await db.business_rules.find_one()
    cliche_rounding_rules = None
    if business_rules and business_rules.get("cliche_cost_rounding", {}).get("apply_on_conversion", False):
        cliche_rounding_rules = business_rules.get("cliche_cost_rounding")
    
    quote_number = await generate_quote_number()
    # Wie bei convert-to-order: fehlt der Anfrage die Projektnummer (Altbestand),
    # wird sie nach den Pruefungen gezogen und an der Anfrage nachgetragen.
    project_number = await projektnummer_der_anfrage(db, inquiry)
    
    # Transform purchase inquiry items to sales quote items
    quote_items = []
    # Cache supplier delivery times to avoid repeated DB lookups
    supplier_cache = {}
    
    # Die Position entsteht wie auf allen anderen Wegen ueber `build_quote_item`
    # (seit 2026-11-25, CLAUDE.md 5.1b): `price_per_1000` ist der **VK**, der
    # Einkauf steht in `purchase_price_per_1000`, die Basis-Variante wird auf
    # Positionsebene gespiegelt. Bis dahin baute diese Stelle eine eigene
    # Fassung und schrieb den **EK** nach `price_per_1000` (den VK daneben in
    # `sales_price_per_1000`, das `QuoteItem` nicht kennt und die Freigabe
    # abstreift). Eine Position ohne Varianten stand damit auf Detailseite,
    # in den Summen, auf AB und Rechnung zum Einkaufspreis.
    from .sales import build_quote_item
    ohne_vk = []
    for item in inquiry.get("items", []):
        anfrage_pos = _anfrageposition(item, (sales_inquiry or {}).get("items") or [])
        # Der VK der Einkaufsanfrage (Kalkulation `selected_verkaufspreis`,
        # Formular, Verkaufsanfrage) - nie der Preis einer RPT-Angabe
        # (CLAUDE.md 5.5g). Ohne ihn nimmt `build_quote_item` den VK der
        # Basis-Variante, sonst bleibt der Preis 0 - nie der EK.
        # Die eigene Kopie der RPT-Angaben (mit einem auf der Detailseite
        # geaenderten Preis, CLAUDE.md 5.5g); der VK darf keinem Preis der
        # Kopie, der rohen Angaben und der Verkaufsposition gleichen.
        eigene_rpt = rpt_der_einkaufsposition(item)
        vk_price = ohne_ek_preis(item.get("sales_price_per_1000"), item,
                                 {"rpt_infos": eigene_rpt}, anfrage_pos)

        # Apply cliche cost rounding if enabled
        cliche_costs = item.get("cliche_costs") if item.get("cliche_costs") is not None else 0.0
        if cliche_costs and cliche_rounding_rules:
            cliche_costs = apply_cliche_cost_rounding(cliche_costs, cliche_rounding_rules)

        quote_item = await build_quote_item(db, {
            **item,
            "price_per_1000": vk_price,
            "purchase_price_per_1000": item.get("purchase_price_per_1000") or None,
            "cliche_costs": cliche_costs,
            "description": item.get("notes"),
            # Notiz und RPT-Angaben fuer den Lieferanten laufen weiter bis
            # aufs Bestell-PDF (CLAUDE.md 5.5g): die eigene Kopie der
            # Einkaufsanfrage, ohne sie (Altbestand) die der Verkaufsanfrage.
            "rpt_infos": eigene_rpt or (anfrage_pos or {}).get("rpt_infos") or [],
        }, position_number=item.get("position_number", 1), supplier_cache=supplier_cache)
        quote_item["cliche_costs_original"] = item.get("cliche_costs")  # Store original for reference
        quote_item["price_calculation"] = item.get("price_calculation")
        if ohne_verkaufspreis(quote_item):
            ohne_vk.append(quote_item["position_number"])
        quote_items.append(quote_item)
    
    # Recalculate totals including variant prices
    from .sales import recalculate_quote_totals
    ea_kunden_id = (inquiry.get("customer_id")
                    or (sales_inquiry.get("customer_id") if sales_inquiry else None))
    # Der Artikel folgt der Spezifikation (seit 2026-11-12, CLAUDE.md 5.1b):
    # der passende Artikel, sonst ein neuer - wie bei jedem anderen Weg zum
    # Angebot. Vorher blieb eine Position aus einer direkten Einkaufsanfrage
    # ohne gewaehlten Artikel fuer immer ohne, und eine in der Anfrage
    # geaenderte Spezifikation behielt den alten. Positionen ohne Produkt
    # ("unknown") bleiben ohne. Vor dem Ergaenzen: die gemerkte Kunden-
    # Artikelnummer gilt je Artikel (CLAUDE.md 5.15).
    await auto_link_articles(db, {"items": quote_items})
    await ergaenze_kunden_artikelnummern(db, ea_kunden_id, quote_items)
    subtotal, tax_amount, total_amount = recalculate_quote_totals(
        quote_items, customer=await steuer_kunde(db, ea_kunden_id), transport_costs=0)
    
    quote = {
        "id": str(uuid_module.uuid4()),
        "quote_number": quote_number,
        "project_number": project_number,
        "inquiry_id": inquiry.get("sales_inquiry_id"),
        "purchase_inquiry_id": inquiry_id,
        "customer_id": inquiry.get("customer_id") or (sales_inquiry.get("customer_id") if sales_inquiry else None),
        "customer_name": inquiry.get("customer_name") or (sales_inquiry.get("customer_name") if sales_inquiry else None),
        "items": quote_items,
        "subtotal": subtotal,
        "tax_amount": tax_amount,
        "total_amount": total_amount,
        "notes": inquiry.get("notes"),
        # Die Referenz des Kunden steht nur an der Verkaufsanfrage (CLAUDE.md
        # 5.5i) - die Einkaufsanfrage traegt sie nicht, sie geht nie zum
        # Lieferanten.
        "customer_reference": (sales_inquiry or {}).get("customer_reference"),
        # Intern bleibt intern und geht nicht verloren (CLAUDE.md 5.1d).
        "internal_notes": interne_notiz(
            inquiry.get("internal_notes"),
            f"Aus Einkaufsanfrage {inquiry.get('inquiry_number') or ''}"),
        "status": "draft",
        "created_at": datetime.now(timezone.utc),
        "created_by": current_user.id,
        # Verkaeufer ist, wer die Verkaufsanfrage dahinter angelegt hat - nicht
        # der Einkaeufer, der umwandelt (CLAUDE.md 5.11).
        "seller_id": await verkaeufer_aus_einkaufsanfrage(db, inquiry, current_user.id),
    }
    
    await db.sales_quotes.insert_one(quote)
    await merke_kunden_artikelnummern(db, ea_kunden_id, quote_items, current_user.id)
    
    # Update purchase inquiry status
    await db.purchase_inquiries.update_one(
        {"id": inquiry_id}, 
        {"$set": {"status": "quoted", "updated_at": datetime.now(timezone.utc).isoformat()}}
    )
    
    # Auto-trigger transport calculation in background
    import asyncio
    asyncio.ensure_future(_auto_calculate_transport(db, quote))
    
    # Positionen ohne Verkaufspreis: das Angebot entsteht, steht dort aber auf
    # 0 und ist bis zum Eintragen gesperrt (Freigabe, Versand, AB). Die
    # Oberflaeche nennt sie gleich nach dem Umwandeln.
    return {"message": "Sales quote created", "id": quote["id"], "quote_id": quote["id"],
            "quote_number": quote_number, "positions_without_price": ohne_vk}



async def _auto_calculate_transport(db, quote: dict):
    """Transportkalkulation direkt nach "Einkaufsanfrage -> Angebot".

    Dieselben Kombinationen und derselbe Payload wie der Transport-Dialog
    (``utils/transport_kombinationen``, gespiegelt aus dem Browser), damit
    der Dialog die Ergebnisse ueber ``titel == label`` wiederfindet. Bis
    2026-10-07 rechnete diese Stelle eigene Kombinationen: Gewicht als Gramm
    (1.000-fach zu klein), eine Menge je Position, ohne Warenwert. Fehlt das
    Gewicht an der Position, kommt es wie im Dialog aus dem Produkt.

    Auch Kombinationen ab der Frei-Haus-Grenze gehen an Make (seit
    2026-10-12), genau wie im Dialog. Ob eine Kombination frei Haus ist,
    entscheidet erst die Anzeige (``CombinationsTable``, ``TransportResultCard``)
    ueber den Warenwert. Vorher liess die Automatik sie weg; danach hatten im
    Dialog nur die Kombinationen unter der Grenze Preise.
    """
    import httpx
    from utils.transport_kombinationen import gewicht_aus_artikel, kombinationen

    try:
        customer_id = quote.get("customer_id")
        if not customer_id:
            return
        
        customer = await db.customers.find_one({"id": customer_id}, {"_id": 0})
        if not customer:
            return
        
        # Get PLZ from billing address
        ba = customer.get("billing_address") or {}
        postal_code = ba.get("postal_code", "") or ""
        plz = postal_code[:2] if postal_code else ""
        if not plz:
            return
        
        # Get country
        country_raw = (ba.get("country", "") or "").lower()
        country_map = {
            'deutschland': 'de', 'germany': 'de',
            'österreich': 'au', 'austria': 'au',
            'schweiz': 'ch', 'switzerland': 'ch',
            'niederlande': 'nl', 'netherlands': 'nl',
            'belgien': 'be', 'belgium': 'be',
            'frankreich': 'fr', 'france': 'fr',
            'dänemark': 'dk', 'denmark': 'dk',
            'schweden': 'swe', 'sweden': 'swe',
            'tschechien': 'cze', 'czech': 'cze',
            'türkei': 'tr', 'turkey': 'tr'
        }
        country = country_map.get(country_raw, country_raw[:2] if country_raw else 'de')

        items = quote.get("items") or []
        artikel = {}
        for item in items:
            artikel_id = item.get("article_id")
            if not item.get("weight_per_1000") and artikel_id and artikel_id not in artikel:
                artikel[artikel_id] = await db.articles.find_one(
                    {"id": artikel_id}, {"_id": 0, "variants": 1, "weight_per_1000": 1})
        combos = kombinationen([
            {**item, "weight_per_1000": gewicht_aus_artikel(item, artikel.get(item.get("article_id")))}
            for item in items
        ])
        if not combos:
            return

        results = []
        webhook_url = get_transport_webhook_url()
        payload = {
            "plz": plz,
            "gewicht_kombinationen": [
                # Zahlen als Text mit Komma, Felder wie im Transport-Dialog.
                {"label": c["label"], "positionen": c["positionen"],
                 "gewicht_kg": komma_text(c["gewicht_kg"]),
                 "warenwert_eur": komma_text(c["wert_eur"])}
                for c in combos
            ]
        }
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(webhook_url, json=payload)
        if response.status_code == 200:
            try:
                results = response.json()
            except Exception:
                results = []
        
        # Save results to quote
        transport_data = {
            "plz": plz,
            "country": country,
            "combinations": combos,
            "results": results if isinstance(results, list) else [],
            "calculated_at": datetime.now(timezone.utc).isoformat(),
            "auto_calculated": True
        }
        
        await db.sales_quotes.update_one(
            {"id": quote["id"]},
            {"$set": {"transport_calculation_data": transport_data}}
        )
    except Exception as e:
        # Nicht kritisch: das Angebot bleibt gültig, nur die Transportkosten fehlen.
        # Aber protokollieren – vorher war das ein blosses print() und der Ausfall
        # dieses Pfades ist deshalb lange niemandem aufgefallen.
        logger.warning(
            "Automatische Transportberechnung für Angebot %s fehlgeschlagen: %s",
            quote.get("id"), e, exc_info=True,
        )


# ============================================================================
# PURCHASE ORDER PDF & EMAIL ROUTES
# ============================================================================

async def _verkaufsanfrage_der_bestellung(db, order: dict) -> dict | None:
    """Die Verkaufsanfrage hinter einer Bestellung, oder ``None``.

    Ueber das Angebot (``inquiry_id``, wie `convert-to-quote` und
    Einkaufsanfrage -> Angebot ihn schreiben; ``sales_inquiry_id`` im Modell),
    sonst ueber die Einkaufsanfrage (`convert-to-order` aufs eigene Lager).
    """
    anfrage_id = None
    ea_id = order.get("purchase_inquiry_id")
    angebots_id = order.get("sales_quote_id") or order.get("quote_id")
    if angebots_id:
        angebot = await db.sales_quotes.find_one(
            {"id": angebots_id},
            {"_id": 0, "inquiry_id": 1, "sales_inquiry_id": 1, "purchase_inquiry_id": 1})
        if angebot:
            anfrage_id = angebot.get("inquiry_id") or angebot.get("sales_inquiry_id")
            ea_id = ea_id or angebot.get("purchase_inquiry_id")
    if not anfrage_id and ea_id:
        ea = await db.purchase_inquiries.find_one({"id": ea_id}, {"_id": 0, "sales_inquiry_id": 1})
        anfrage_id = (ea or {}).get("sales_inquiry_id")
    if not anfrage_id:
        return None
    return await db.sales_inquiries.find_one({"id": anfrage_id}, {"_id": 0, "items": 1})


def _anfrageposition(item: dict, anfragepositionen: list) -> dict | None:
    """Die Anfrageposition zu einer Bestellposition: ueber die
    Angebots-Positionsnummer (``quote_position_number``, aelter die
    Positionsnummer selbst; das Angebot uebernimmt die der Anfrage), passend
    zum Produkt - sonst die einzige Position desselben Produkts. Geraten wird
    nicht."""
    artikel = item.get("article_id")
    nummer = item.get("quote_position_number") or item.get("position_number")
    if nummer is not None:
        treffer = [p for p in anfragepositionen
                   if p.get("position_number") == nummer
                   and (not artikel or not p.get("article_id") or p.get("article_id") == artikel)]
        if len(treffer) == 1:
            return treffer[0]
    if artikel:
        treffer = [p for p in anfragepositionen if p.get("article_id") == artikel]
        if len(treffer) == 1:
            return treffer[0]
    return None


async def _einkaufspositionen_der_bestellung(db, order: dict) -> list:
    """Die Positionen der Einkaufsanfrage hinter einer Bestellung - ueber die
    Bestellung selbst (`convert-to-order`) oder ihr Angebot (Einkaufsanfrage
    -> Angebot). Leer ohne Einkaufsanfrage."""
    ea_id = order.get("purchase_inquiry_id")
    angebots_id = order.get("sales_quote_id") or order.get("quote_id")
    if not ea_id and angebots_id:
        angebot = await db.sales_quotes.find_one(
            {"id": angebots_id}, {"_id": 0, "purchase_inquiry_id": 1})
        ea_id = (angebot or {}).get("purchase_inquiry_id")
    if not ea_id:
        return []
    ea = await db.purchase_inquiries.find_one({"id": ea_id}, {"_id": 0, "items": 1})
    return [p for p in ((ea or {}).get("items") or []) if isinstance(p, dict)]


async def _rpt_aus_der_anfrage(db, order: dict) -> dict:
    """RPT-Angaben fuer Bestellpositionen **ohne** eigene ``rpt_infos``
    (Altbestand von vor dem 2026-10-21, CLAUDE.md 5.5g): ``{Index der
    Position: rpt_infos}`` - aus der Einkaufsanfrage, wenn sie eigene traegt
    (dort steht ein geaenderter Preis, seit 2026-11-26), sonst aus der
    Verkaufsanfrage.

    Positionen einer Sammelbestellung (``source_order_number``) bleiben
    aussen vor: sie stammen aus verschiedenen Vorgaengen, eine Zuordnung
    ueber die Anfrage der ersten Quelle waere geraten.
    """
    offen = [(index, item) for index, item in enumerate(order.get("items") or [])
             if isinstance(item, dict) and not item.get("rpt_infos")
             and not item.get("source_order_number")]
    if not offen:
        return {}
    ergebnis = {}
    einkauf = await _einkaufspositionen_der_bestellung(db, order)
    for index, item in offen:
        position = _anfrageposition(item, einkauf) if einkauf else None
        eigene = rpt_der_einkaufsposition(position) if position else []
        if eigene:
            ergebnis[index] = eigene
    offen = [(index, item) for index, item in offen if index not in ergebnis]
    if not offen:
        return ergebnis
    anfrage = await _verkaufsanfrage_der_bestellung(db, order)
    positionen = [p for p in ((anfrage or {}).get("items") or []) if isinstance(p, dict)]
    for index, item in offen:
        position = _anfrageposition(item, positionen) if positionen else None
        if position and position.get("rpt_infos"):
            ergebnis[index] = position["rpt_infos"]
    return ergebnis


async def bestell_pdf_html(db, order: dict) -> str:
    """HTML des Bestell-PDFs - fuer den Abruf und den Mailanhang dasselbe
    (CLAUDE.md 5.5g).

    **Immer in der Sprache des Lieferanten** (`sprache_des_lieferanten`),
    auch wenn die Mail in einer anderen Sprache rausgeht. Bis 2026-10-21
    war das PDF beim Abruf deutsch und im Mailanhang in der Mailsprache.

    Die Hinweise aus dem Laufzettel werden **bei jedem Abruf frisch
    gelesen** (CLAUDE.md 5.13): nichts davon steht an der Bestellung, der
    Laufzettel darf auch danach noch entstehen.

    Im Kopfblock steht der Anleger (``created_by``) ueber
    `helpers/bearbeiter.bearbeiter_des_belegs` - derselbe Helfer wie Angebot
    und Rechnung; seine Durchwahl, nicht die Firmennummer.
    """
    from services import pdf_service
    from .helpers import load_templates_for_items
    from .helpers.bearbeiter import bearbeiter_des_belegs

    supplier_data = None
    if order.get("supplier_id"):
        supplier_data = await db.suppliers.find_one({"id": order["supplier_id"]}, {"_id": 0})
    sprache = sprache_des_lieferanten(supplier_data)
    items = [it for it in (order.get("items") or []) if isinstance(it, dict)]

    company_settings = await db.company_settings.find_one({}, {"_id": 0})
    if company_settings:
        pdf_service.set_company_info(company_settings)

    # Beschriftungen der Optionen und Produktnamen in der Lieferantensprache.
    product_settings = await db.product_settings.find_one({}, {"_id": 0})
    artikel = []
    article_ids = sorted({it.get("article_id") for it in items if it.get("article_id")})
    if sprache != "de" and article_ids:
        artikel = await db.articles.find(
            {"id": {"$in": article_ids}}, {"_id": 0, "id": 1, "translations": 1},
        ).to_list(len(article_ids))
    pdf_service.set_translation_data(product_settings, artikel)
    pdf_service.set_templates_data(await load_templates_for_items(items))
    pdf_service.set_cliche_multipliers(await load_cliche_multipliers(db))

    hinweise = lieferanten_hinweise(await laufzettel_zu_beleg(db, order), sprache)
    return pdf_service.generate_purchase_order_html(
        order, supplier_data, language=sprache, laufzettel_hinweise=hinweise,
        kontext={"rpt": await _rpt_aus_der_anfrage(db, order),
                 "bearbeiter": await bearbeiter_des_belegs(db, order.get("created_by"))})


@router.get("/purchase-orders/{order_id}/pdf")
async def get_purchase_order_pdf(order_id: str, current_user: User = Depends(get_current_user)):
    """Bestell-PDF (CLAUDE.md 5.5g), in der Sprache des Lieferanten."""
    from services import pdf_service

    db = get_db()
    order = await db.purchase_orders.find_one({"id": order_id}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found")

    pdf = pdf_service.generate_pdf_bytes(await bestell_pdf_html(db, order))

    # `inline_pdf`: der Browser zeigt den Beleg im neuen Tab an, statt ihn in den
    # Download-Ordner zu legen (Frontend: `utils/downloadFile.openPdfInNewTab`).
    return inline_pdf(pdf, f"Bestellung_{order['order_number']}.pdf")


async def render_purchase_order_email(db, order: dict, language: str, message: str, *,
                                      empfaenger, current_user):
    """E-Mail-HTML einer Bestellung aufbauen (CLAUDE.md 5.9c).

    Wird von **Versand und Vorschau** genutzt – sonst zeigt die Vorschau
    irgendwann etwas anderes, als tatsächlich rausgeht. Beide geben die
    Empfänger mit: sie bestimmen die Anrede (Ansprechpartner des Lieferanten).

    ``current_user`` ist der Absender (persönlicher Teil über dem Firmenblock
    der Signatur „Einkauf“, CLAUDE.md 5.9c, „Mail-Signaturen“).

    Liefert ``(html, templates_map, supplier_data, inline_anhaenge)``. Die
    Mail selbst führt keine Positionen mehr; ``templates_map`` braucht der
    Versand fürs PDF, ``inline_anhaenge`` (das Logo der Signatur) geht an
    ``send_email`` bzw. wird in der Vorschau als ``data:`` eingesetzt.
    """
    from services import email_service
    from .helpers import load_templates_for_items
    from .helpers.signaturen import signatur_fuer_mail

    supplier_data = None
    if order.get("supplier_id"):
        supplier_data = await db.suppliers.find_one({"id": order["supplier_id"]}, {"_id": 0})

    company_settings = await db.company_settings.find_one({}, {"_id": 0})

    templates_map = await load_templates_for_items(order.get("items") or [])

    # Wie beim PDF: abgeleitet, nicht gespeichert (CLAUDE.md 5.13). Die
    # Sprache der **Hinweise** kommt aus dem Lieferantenstamm, nicht aus der
    # Sprachwahl des Versand-Dialogs — sie gehoeren zum Beleg und sollen auch
    # dann richtig stehen, wenn jemand die Mail auf Deutsch verschickt.
    hinweise = lieferanten_hinweise(
        await laufzettel_zu_beleg(db, order),
        sprache_des_lieferanten(supplier_data))

    # Interne Adressen zählen für die Anrede nicht mit (wie beim Angebot).
    interne = ()
    if len(empfaenger) > 1:
        _, _, interne = await erlaubte_adressen(db)

    signatur_html, inline_anhaenge = await signatur_fuer_mail(
        db, "order", current_user, language, company_settings=company_settings or {})
    html = email_service.generate_purchase_order_email_html(
        order, supplier_data, language=language, custom_message=message,
        laufzettel_hinweise=hinweise, empfaenger=empfaenger, interne=interne,
        signatur_html=signatur_html,
    )
    return html, templates_map, supplier_data, inline_anhaenge


@router.post("/purchase-orders/{order_id}/email-preview")
async def preview_purchase_order_email(order_id: str, preview_data: dict = Body(default={}), current_user: User = Depends(get_current_user)):
    """Bestell-E-Mail rendern, ohne zu versenden.

    Body: ``{"language", "message", "recipient_emails"}`` – die Empfänger
    bestimmen die Anrede wie beim Versand (CLAUDE.md 5.9c). Das Logo der
    Signatur steht in der Antwort als ``data:``-URI statt ``cid:``.
    """
    from services.email_service import vorschau_mit_logo

    db = get_db()
    order = await db.purchase_orders.find_one({"id": order_id}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found")

    language = preview_data.get("language", "de")
    message = preview_data.get("message", "")
    html, _, _, inline_anhaenge = await render_purchase_order_email(
        db, order, language, message, empfaenger=vorschau_empfaenger(preview_data),
        current_user=current_user)
    number = order.get("order_number", "")
    return {
        "subject": preview_data.get("subject") or f"Bestellung {number}",
        "html": vorschau_mit_logo(html, inline_anhaenge),
        # Von wem die Mail kommt, wohin Antworten gehen (CLAUDE.md 5.9a).
        "absender": absender_anzeige(await absender_des_nutzers(get_db(), current_user)),
        "language": language,
        "attachment_name": f"Bestellung_{number}.pdf",
    }


@router.post("/purchase-orders/{order_id}/send-email")
async def send_purchase_order_email(order_id: str, email_data: dict, current_user: User = Depends(get_current_user), schutz: Versandschutz = Depends(versandschutz)):
    """Send purchase order via email"""
    from services import email_service, pdf_service

    db = get_db()
    order = await db.purchase_orders.find_one({"id": order_id}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found")

    # Empfaenger pruefen (AUDIT.md #7): Adressformat, und danach die Frage,
    # ob die Adresse ueberhaupt zu diesem Beleg gehoert.
    recipient_emails = empfaenger_liste(email_data)
    herkuenfte = await pruefe_empfaenger_liste(
        db, recipient_emails, current_user,
        lieferanten_ids=(order.get("supplier_id"),))

    # Bremse und Wiederholungsschutz, vor dem Rendern (AUDIT.md #94).
    await schutz.pruefen(db, current_user, belegart="purchase_order", beleg_id=order_id,
                         empfaenger=recipient_emails, beleg="Die Bestellung")

    language = email_data.get("language", "de")
    subject = clean_subject(email_data.get("subject"), f"Bestellung {order['order_number']}")
    message = email_data.get("message", "")

    # E-Mail-HTML über denselben Helper wie die Vorschau. Die Mailsprache
    # gilt nur fuer den Mailtext.
    html_content, _templates_map, _supplier_data, inline_anhaenge = await render_purchase_order_email(
        db, order, language, message, empfaenger=recipient_emails, current_user=current_user)

    # Das angehaengte PDF entsteht wie beim Abruf - in der Sprache des
    # Lieferanten, mit Laufzettel-Hinweisen und RPT (CLAUDE.md 5.5g, 5.13).
    pdf_html = await bestell_pdf_html(db, order)
    pdf_bytes = pdf_service.generate_pdf_bytes(pdf_html)
    
    attachments = [{
        "filename": f"Bestellung_{order['order_number']}.pdf",
        "content": __import__('base64').b64encode(pdf_bytes).decode('utf-8')
    }]

    # Druckdaten der Positionen — nur die im Versand-Dialog ausgewählten.
    attachments.extend(await resolve_selected_print_files(
        db, "purchase_order", order_id, email_data.get("selected_file_ids")))

    # Saved attachments
    attachment_ids = as_ids(email_data.get("attachment_ids"), "attachment_ids")
    for att_id in attachment_ids:
        att = await db.email_attachments.find_one({"id": att_id}, {"_id": 0})
        if att and att.get("file_data"):
            attachments.append({"filename": att.get("filename", "attachment.pdf"), "content": att["file_data"]})
    
    # Custom one-time attachment
    # Typ und Groesse pruefen (AUDIT.md #7).
    geprueft = clean_attachment(email_data.get("custom_attachment"))
    if geprueft:
        attachments.append(geprueft)
    
    # Logo der Signatur inline (cid:), nicht in `attachments` - es
    # gehoert nicht ins Versandprotokoll (CLAUDE.md 5.9c).
    # Absender: der versendende Mitarbeiter (CLAUDE.md 5.9a).
    absender = await absender_des_nutzers(db, current_user)
    result = await email_service.send_email(
        absender=absender,
        to=recipient_emails,
        subject=subject,
        html_content=html_content,
        attachments=attachments,
        inline_attachments=inline_anhaenge,
    )

    assert_mail_versendet(result, "Die Bestellung")
    await protokolliere_viele(
        db, absender=absender, herkuenfte=herkuenfte, belegart="purchase_order", beleg_id=order_id,
        belegnummer=order.get("order_number"),
        betreff=subject, anhaenge=attachments,
        nutzer_id=current_user.id, lieferant_id=order.get("supplier_id"))
    # Kein Statuswechsel (AUDIT.md #142): `sent` gibt es fuer Bestellungen
    # nicht, und eine bestellte fiel damit aus Wareneingang und
    # Produktionsplan. Abgeschickt wird sie ueber "Bestellt" (§5.5d).
    await markiere_versendet(db, "purchase_order", order_id)
    
    return result


@router.get("/purchase-orders/{order_id}/mails")
async def get_purchase_order_mails(order_id: str, current_user: User = Depends(get_current_user)):
    """Versandprotokoll: an wen ist dieser Beleg gegangen (AUDIT.md #7).

    Liegt bewusst in **diesem** Router: der Modul-Waechter (CLAUDE.md 5.8)
    haengt am Router, damit sieht das Protokoll nur, wer den Beleg selbst
    sehen darf. Ein eigener Sammel-Endpunkt haette dafuer ein eigenes Modul
    gebraucht, das es nicht gibt.
    """
    return await protokoll(get_db(), "purchase_order", order_id)

@router.get("/purchase-orders/{order_id}/running-sheet")
async def get_purchase_order_running_sheet(order_id: str, current_user: User = Depends(get_current_user)):
    """Der Laufzettel des zugehoerigen Angebots, oder ``null``.

    Liegt bewusst in **diesem** Router: der Modul-Waechter (CLAUDE.md 5.8)
    haengt am Router. Der Endpunkt unter `/running-sheets/` gehoert zu `sales`;
    wer nur Einkauf darf, saehe dort ein 403 statt des Laufzettels.

    ``null`` ist ein gueltiges Ergebnis — ein Beleg darf ohne Laufzettel
    entstehen, und der Laufzettel darf danach noch kommen (CLAUDE.md 5.13).
    """
    db = get_db()
    beleg = await db.purchase_orders.find_one({"id": order_id}, {"_id": 0})
    if not beleg:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    return await laufzettel_zu_beleg(db, beleg)

