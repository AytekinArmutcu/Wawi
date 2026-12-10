"""Angebot -> Bestellung: die Schritte von ``convert-to-purchase-order``.

``routes/sales.py::convert_quote_to_purchase_order`` war mit rund 390 Zeilen
die laengste Funktion des Systems. Seit 2026-12-10 steht der Endpunkt als
Abfolge benannter Schritte da; die Schritte stehen hier. Der Umbau hat kein
Verhalten geaendert (Antwort, Statuscodes, Meldungen, geschriebene Dokumente).

1. ``angebot_zum_bestellen`` - vorhanden, freigegeben, noch nicht bestellt
   (404/400/409), ``freigegebene_positionen``
2. ``lagerware_aufteilen`` (mit ``lager_deckung``) und
   ``assert_etwas_zu_bestellen`` - was der freie Bestand deckt, wird nicht
   bestellt, die Fehlmenge schon
3. ``positionen_aufbereiten`` (je Position ``bestellposition``) - die bei der
   Freigabe gewaehlten Werte in die Position, Auswahl-Metadaten entfernen
4. ``durchnummerieren`` - fortlaufend, ``quote_position_number`` bleibt
5. ``wunsch_kw`` - aus dem Laufzettel, fuer die Termine ohne Lieferzeit
6. ``bestellungen_bauen`` (mit ``nach_lieferant_gruppieren``) - eine
   Bestellung je Lieferant, bei mehreren mit Unternummer ``BEST-…-1``
7. ``antwort_bauen`` - Zusatzschluessel nur, wenn es etwas zu melden gibt

**Die Belegnummer zieht der Endpunkt selbst, nach allen Schritten, die
ablehnen koennen** (CLAUDE.md 5.3, AUDIT.md #122). Alles ab Schritt 3 lehnt
nicht mehr ab; ``tests/test_bestellung_aus_angebot.py`` haelt das fest.

Dieses Modul importiert nichts aus ``routes/sales.py`` (Zirkelbezug); was der
Endpunkt von dort braucht (``_herkunft_der_bestellung``), reicht er herein.
"""
from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import datetime, timezone

from fastapi import HTTPException

from utils.liefertermine import kopffelder_der_termine
from utils.preiszeilen import gewaehlte_zeile, menge as zeilenmenge
from utils.pricing import (bestellposition_betrag, bestellsumme, effective_quantity,
                           klischee_fuer_bestellung)

from .artikel_verknuepfung import ohne_produkt, spez_geaendert
from .notizen import interne_notiz

#: Eigenschaften, die sich bei der Freigabe einzeln waehlen lassen
#: (``selected_<eigenschaft>``).
INDIVIDUELLE_EIGENSCHAFTEN = (
    'material', 'material_thickness', 'material_look',
    'print_sides', 'color_count', 'print_motif',
)
#: Ohne Einzelauswahl daraus gilt die gewaehlte Material- bzw. Druckalternative.
MATERIAL_EIGENSCHAFTEN = ('material', 'material_thickness', 'material_look')
DRUCK_EIGENSCHAFTEN = ('print_sides', 'color_count', 'print_motif')

#: Was nur ans Angebot gehoert und aus der Bestellposition entfernt wird -
#: dazu die ``selected_*``-Felder und alles auf ``_alternatives``.
NUR_IM_ANGEBOT = (
    'material_alternatives', 'processing_alternatives', 'print_alternatives', 'packaging_alternatives',
    'selected_material_alt', 'selected_processing_alt', 'selected_print_alt', 'selected_packaging_alt',
    'approved',
    # Die angebotene Hauptauswahl gehoert nur ans Angebot; die
    # Bestellung traegt die gewaehlte (`utils.preiszeilen.NUR_IM_ANGEBOT`).
    'offered_spec',
)

#: Gruppenschluessel der Positionen ohne Lieferant.
KEIN_LIEFERANT = "_no_supplier"


# ---------------------------------------------------------------------------
# Schritt 1: Pruefen
# ---------------------------------------------------------------------------

async def angebot_zum_bestellen(db, quote_id: str) -> dict:
    """Schritt 1: Das Angebot lesen und pruefen, dass es bestellt werden darf.

    404 ohne Angebot, 400 ohne Freigabe (``approved`` oder ``ordered``), 409
    wenn es zu ihm schon eine nicht stornierte Bestellung gibt. Liefert das
    Angebot ohne ``_id``.
    """
    quote = await db.sales_quotes.find_one({"id": quote_id}, {"_id": 0})
    if not quote:
        raise HTTPException(status_code=404, detail="Sales quote not found")

    # Check: Angebot muss freigegeben oder bereits bestellt sein
    if quote.get("status") not in ("approved", "ordered"):
        raise HTTPException(status_code=400, detail="Angebot muss zuerst freigegeben werden, bevor eine Bestellung erstellt werden kann")

    # Nicht zweimal bestellen (AUDIT.md #12). Der Status `ordered` ist hier
    # ausdruecklich erlaubt - gedacht als Wiederholung nach einem Abbruch.
    # Ohne diese Pruefung erzeugte ein zweiter Klick aber einen kompletten
    # zweiten Bestellsatz mit neuer BEST-Nummer ueber dieselben Positionen,
    # und der Wareneingang legte dazu doppelte Packing-Items an.
    schon_bestellt = await db.purchase_orders.find(
        {"sales_quote_id": quote_id, "status": {"$ne": "cancelled"}},
        {"_id": 0, "order_number": 1},
    ).to_list(50)
    if schon_bestellt:
        nummern = ", ".join(b.get("order_number") or "?" for b in schon_bestellt)
        raise HTTPException(
            status_code=409,
            detail=f"Zu diesem Angebot gibt es bereits Bestellungen: {nummern}",
        )
    return quote


def freigegebene_positionen(quote: dict) -> list:
    """Die Positionen des Angebots ohne ausdruecklich abgewaehlte
    (``approved is False``); ohne ``items`` die alten ``positions``."""
    positionen = quote.get("items", []) or quote.get("positions", [])
    return [item for item in positionen if item.get("approved") is not False]


# ---------------------------------------------------------------------------
# Schritt 2: Lagerware
# ---------------------------------------------------------------------------

def lager_deckung(lagerware: list, freier_bestand: dict) -> tuple:
    """Wie viel jeder Lagerware-Position der freie Bestand deckt.

    ``freier_bestand`` ist ``{(article_id, variant_id oder None): Menge}``.
    Ein Bestand bedient mehrere Positionen derselben Ware nur einmal, in der
    Reihenfolge der Positionen. Liefert ``(meldung, fehlmengen)``: je Position
    eine Zeile fuer ``skipped_stock_items`` und je ungedeckter Position eine
    Kopie mit der Fehlmenge als ``quantity`` und ``is_stock_shortfall``.

    Die Fehlmenge behaelt **die Positionsnummer des Angebots** -
    ``resolve_confirmation_items`` loest die Auftragsbestaetigung darueber
    wieder auf die volle Angebotsposition auf, der Kunde sieht also seine
    gekaufte Menge und nicht diesen Rest.
    """
    rest_stock = dict(freier_bestand)
    meldung, fehlmengen = [], []
    for item in lagerware:
        key = (item.get("article_id"), item.get("variant_id") or None)
        quantity = effective_quantity(item)
        available = int(rest_stock.get(key, 0))
        deckung = min(quantity, max(0, available))
        rest_stock[key] = available - deckung
        fehlmenge = quantity - deckung

        meldung.append({
            "position_number": item.get("position_number"),
            "article_name": item.get("article_name"),
            "quantity": quantity,
            "from_stock": deckung,
            "shortfall": fehlmenge,
        })
        if fehlmenge <= 0:
            continue

        shortfall = dict(item)
        shortfall["quantity"] = fehlmenge
        shortfall["is_stock_shortfall"] = True
        fehlmengen.append(shortfall)
    return meldung, fehlmengen


async def lagerware_aufteilen(db, positionen: list) -> tuple:
    """Schritt 2: Lagerware wird nicht bestellt, **soweit sie im Lager liegt**.

    Sie wird ueber die Auftragsbestaetigung entnommen. Was der freie Bestand
    nicht deckt, muss aber sehr wohl bestellt werden, sonst fiele die
    Fehlmenge still unter den Tisch und der Kunde bekaeme weniger, als er
    gekauft hat. Fehlt der Fehlmenge ein Lieferant, kommt er aus dem
    Lagerware-Stammsatz.

    Liefert ``(zu_bestellen, lager_meldung)``: die uebrigen Positionen, dahinter
    die Fehlmengen; und je Lagerware-Position eine Zeile fuer
    ``skipped_stock_items`` (leer ohne Lagerware).
    """
    from services.logistics_service import get_free_stock_quantities

    lagerware = [item for item in positionen if item.get("is_stock_item")]
    uebrige = [item for item in positionen if not item.get("is_stock_item")]

    free_stock = await get_free_stock_quantities(
        db, [(i.get("article_id"), i.get("variant_id") or None) for i in lagerware])
    meldung, fehlmengen = lager_deckung(lagerware, free_stock)

    for shortfall in fehlmengen:
        if not shortfall.get("supplier_id") and shortfall.get("stock_article_id"):
            master = await db.stock_articles.find_one(
                {"id": shortfall["stock_article_id"]}, {"_id": 0, "supplier_id": 1, "supplier_name": 1})
            if master:
                shortfall["supplier_id"] = master.get("supplier_id")
                shortfall["supplier_name"] = master.get("supplier_name")

    return uebrige + fehlmengen, meldung


def assert_etwas_zu_bestellen(zu_bestellen: list, lager_meldung: list) -> None:
    """400, wenn nach Schritt 2 nichts zu bestellen bleibt - mit eigener
    Meldung, wenn die Lagerware vollstaendig aus dem Bestand kommt.

    Der Status des Angebots bleibt dabei bewusst unveraendert: ``ordered``
    behauptete, es gaebe eine Bestellung.
    """
    if zu_bestellen:
        return
    if lager_meldung:
        raise HTTPException(status_code=400, detail=(
            "Dieses Angebot besteht nur aus Lagerware und der Bestand deckt sie "
            "vollständig – hier ist nichts zu bestellen. Die Ware wird über die "
            "Auftragsbestätigung ausgelagert (Schaltfläche „Lagerware auslagern“)."
        ))
    raise HTTPException(status_code=400, detail="Keine freigegebenen Positionen vorhanden")


# ---------------------------------------------------------------------------
# Schritt 3: Positionen aufbereiten
# ---------------------------------------------------------------------------

def _einzelwerte_uebernehmen(item: dict, position: dict) -> None:
    """Die bei der Freigabe gewaehlten Einzelwerte (``selected_<eigenschaft>``)
    in die Position; ohne Einzelauswahl einer Gruppe die gewaehlte Material-
    bzw. Druckalternative (altes System)."""
    for prop in INDIVIDUELLE_EIGENSCHAFTEN:
        selected_key = f"selected_{prop}"
        if selected_key in item and item[selected_key] is not None:
            position[prop] = item[selected_key]

    if not any(f"selected_{p}" in item for p in MATERIAL_EIGENSCHAFTEN):
        selected_mat_alt = item.get("selected_material_alt")
        if selected_mat_alt is not None and selected_mat_alt >= 0:
            mat_alts = item.get("material_alternatives", [])
            if selected_mat_alt < len(mat_alts):
                alt = mat_alts[selected_mat_alt]
                position["material"] = alt.get("material", position.get("material"))
                position["material_thickness"] = alt.get("material_thickness", position.get("material_thickness"))
                if alt.get("material_look") is not None:
                    position["material_look"] = alt.get("material_look", position.get("material_look"))

    if not any(f"selected_{p}" in item for p in DRUCK_EIGENSCHAFTEN):
        selected_print_alt = item.get("selected_print_alt")
        if selected_print_alt is not None and selected_print_alt >= 0:
            print_alts = item.get("print_alternatives", [])
            if selected_print_alt < len(print_alts):
                alt = print_alts[selected_print_alt]
                if alt.get("print_sides") is not None:
                    position["print_sides"] = alt.get("print_sides", position.get("print_sides"))
                if alt.get("color_count") is not None:
                    position["color_count"] = alt.get("color_count", position.get("color_count"))
                if alt.get("print_motif") is not None:
                    position["print_motif"] = alt.get("print_motif", position.get("print_motif"))


def _auswahl_entfernen(position: dict) -> None:
    """Alternativen und Auswahl-Metadaten aus der Bestellposition entfernen:
    ``NUR_IM_ANGEBOT``, ``selected_<eigenschaft>(_source)`` und zur Sicherheit
    jeden uebrigen Schluessel auf ``selected_`` bzw. ``_alternatives``."""
    keys_to_remove = list(NUR_IM_ANGEBOT)
    keys_to_remove.extend([f"selected_{p}" for p in INDIVIDUELLE_EIGENSCHAFTEN])
    keys_to_remove.extend([f"selected_{p}_source" for p in INDIVIDUELLE_EIGENSCHAFTEN])
    for key in keys_to_remove:
        position.pop(key, None)

    extra_keys = [k for k in list(position.keys()) if k.startswith('selected_') or k.endswith('_alternatives')]
    for k in extra_keys:
        del position[k]
    position.pop('approved', None)


def _variante_uebernehmen(item: dict, position: dict) -> None:
    """Die freigegebene Menge und - mit Varianten - die freigegebene Zeile
    (Lieferant, Lieferzeiten, VK, EK, Kalkulation) in die Position.

    Die Freigabe waehlt eine Staffelmenge; sie steht in ``selected_quantity``,
    ``quantity`` bleibt die angebotene Basismenge. Ohne diese Uebernahme
    bestellte und produzierte man die **falsche** Menge - und zwar immer dann,
    wenn die Position keine Varianten hat.

    Die Zeile waehlt dieselbe Regel wie Summe, AB und Rechnung
    (``utils.preiszeilen.gewaehlte_zeile``, seit 2026-11-27): die Position mit
    den wirksamen Werten nach den ``selected_*``-Uebernahmen (dort sind die
    ``selected_*``-Felder schon entfernt, deshalb die Menge ausdruecklich).
    Eine unlesbare Menge ist keine Freigabe (dann gaelte die Basiszeile).
    """
    position["quantity"] = effective_quantity(item)

    variants = position.get("variants", [])
    selected_qty = item.get("selected_quantity")
    if not (variants and selected_qty):
        return
    best_variant = (gewaehlte_zeile({**position, "selected_quantity": selected_qty})
                    if zeilenmenge(selected_qty) is not None else None)
    if not best_variant:
        return

    position["quantity"] = selected_qty
    if best_variant.get("supplier_id"):
        position["supplier_id"] = best_variant["supplier_id"]
        position["supplier_name"] = best_variant.get("supplier_name")
    for feld in ("delivery_time_min", "delivery_time_max",
                 "supplier_delivery_time_min", "supplier_delivery_time_max"):
        if best_variant.get(feld) is not None:
            position[feld] = best_variant[feld]
    if best_variant.get("selected_vk_per_1000") is not None:
        position["price_per_1000"] = best_variant["selected_vk_per_1000"]
    if best_variant.get("purchase_price_per_1000") is not None:
        position["purchase_price_per_1000"] = best_variant["purchase_price_per_1000"]
    if best_variant.get("price_calculation"):
        position["price_calculation"] = best_variant["price_calculation"]


def bestellposition(item: dict) -> tuple:
    """Aus einer Angebotsposition die Bestellposition (neue ``id``).

    Liefert ``(position, umverknuepfen)``. ``umverknuepfen`` ist wahr, wenn die
    Uebernahmen aus ``selected_*`` und den Alternativen die Spezifikation
    geaendert haben (die Oberflaeche schreibt diese Felder seit der Freigabe
    per PUT nicht mehr, per API geht es noch): dann gehoert die
    Bestellposition zu einem anderen Artikel als die Angebotsposition, sonst
    bliebe die ``variant_id`` des Angebots. Lagerware nie.

    Der Positionsbetrag ist immer EK x Menge, ohne EK 0 - nie der VK
    (``bestellposition_betrag``). Das Klischee rechnet mit dem **Einkauf**;
    ist er unbekannt, bleibt der Betrag leer und die Position traegt
    ``cliche_ek_pruefen`` (CLAUDE.md 5.4).
    """
    position = dict(item)
    position["id"] = str(uuid.uuid4())

    _einzelwerte_uebernehmen(item, position)
    umverknuepfen = bool(not item.get("is_stock_item") and not ohne_produkt(position)
                         and spez_geaendert(item, position))
    _auswahl_entfernen(position)
    _variante_uebernehmen(item, position)

    position["total_price"] = bestellposition_betrag(
        position.get("quantity"), position.get("purchase_price_per_1000"))

    # Varianten und Staffelmengen nicht in die Bestellung uebernehmen
    position.pop("variants", None)
    position.pop("staffed_prices", None)

    klischee, pruefen = klischee_fuer_bestellung(item)
    position["cliche_costs"] = klischee
    if pruefen:
        position["cliche_ek_pruefen"] = True
    else:
        position.pop("cliche_ek_pruefen", None)
    return position, umverknuepfen


def positionen_aufbereiten(angebotspositionen: list) -> tuple:
    """Schritt 3: Je Angebotsposition die Bestellposition (``bestellposition``).

    Liefert ``(positionen, umverknuepfen)``; ``umverknuepfen`` sind **dieselben**
    Objekte wie in ``positionen`` - ``auto_link_articles`` setzt die
    Verknuepfung an ihnen, und sie landet so in der Bestellung.
    """
    positionen, umverknuepfen = [], []
    for item in angebotspositionen:
        position, neu_verknuepfen = bestellposition(item)
        if neu_verknuepfen:
            umverknuepfen.append(position)
        positionen.append(position)
    return positionen, umverknuepfen


# ---------------------------------------------------------------------------
# Schritt 4: Durchnummerieren
# ---------------------------------------------------------------------------

def durchnummerieren(positionen: list) -> list:
    """Schritt 4: In der Reihenfolge des Angebots sortieren und fortlaufend
    durchnummerieren (an Ort und Stelle; liefert dieselbe Liste).

    Die Fehlmengen-Positionen wurden hinten angehaengt. Wird Lagerware aus dem
    Bestand gedeckt, fehlt ihre Position in der Bestellung - vorher begann der
    Beleg dann sichtbar bei „Position 2“. Die Nummer des Angebots bleibt als
    ``quote_position_number`` erhalten: darueber findet die
    Auftragsbestaetigung ihre Angebotsposition zurueck.
    """
    positionen.sort(key=lambda i: i.get("position_number") or 0)
    for neue_nummer, position in enumerate(positionen, start=1):
        position["quote_position_number"] = position.get("position_number")
        position["position_number"] = neue_nummer
    return positionen


# ---------------------------------------------------------------------------
# Schritt 5: Wunsch-KW
# ---------------------------------------------------------------------------

def wunsch_kw(laufzettel) -> tuple:
    """Schritt 5: Die Wunsch-KW aus dem Laufzettel als ``(kw, jahr)`` - das
    laufende Jahr -, ohne ``(None, None)``. Sie gilt nur noch, wenn keine
    Position der Bestellung eine Lieferzeit traegt (CLAUDE.md 5.5f)."""
    if laufzettel and laufzettel.get("calendar_week_request"):
        return laufzettel["calendar_week_request"], datetime.now(timezone.utc).year
    return None, None


# ---------------------------------------------------------------------------
# Schritt 6: Bestellungen bauen
# ---------------------------------------------------------------------------

def nach_lieferant_gruppieren(positionen: list) -> dict:
    """Die Positionen je ``supplier_id``, in der Reihenfolge des ersten
    Auftretens; ohne Lieferant (auch ``""``) unter ``KEIN_LIEFERANT``."""
    gruppen = defaultdict(list)
    for item in positionen:
        gruppen[item.get("supplier_id") or KEIN_LIEFERANT].append(item)
    return gruppen


def _bestellung(*, quote: dict, quote_id: str, order_number: str, parent_order_number,
                supplier_id, supplier_name, items: list, total_amount, termine: dict,
                angelegt_von, herkunft: dict) -> dict:
    """Ein Bestellentwurf aus dem Angebot (die Feldfolge ist die des
    gespeicherten Dokuments)."""
    return {
        "id": str(uuid.uuid4()),
        "order_number": order_number,
        "project_number": quote.get("project_number"),
        "parent_order_number": parent_order_number,
        "sales_quote_id": quote_id,
        "quote_id": quote_id,
        "quote_number": quote.get("quote_number", ""),
        "customer_id": quote.get("customer_id"),
        "customer_name": quote.get("customer_name"),
        "supplier_id": supplier_id,
        "supplier_name": supplier_name,
        "items": items,
        "total_amount": total_amount,
        "notes": quote.get("notes"),
        "internal_notes": interne_notiz(quote.get("internal_notes"), "Aus Angebot"),
        "status": "draft",
        **termine,
        "created_at": datetime.now(timezone.utc),
        "created_by": angelegt_von,
        **herkunft,
    }


def bestellungen_bauen(*, quote: dict, quote_id: str, positionen: list, order_number: str,
                       multiplikatoren: dict, wunsch: tuple, jetzt: datetime,
                       angelegt_von, herkunft: dict) -> list:
    """Schritt 6: Die Bestellentwuerfe, noch nicht gespeichert.

    Ein Lieferant (oder keiner) -> eine Bestellung mit ``order_number``.
    Mehrere -> je Lieferant eine mit Unternummer ``<order_number>-1``, ``-2``
    … in der Reihenfolge des ersten Auftretens, ``parent_order_number`` ist
    die Basisnummer. Der Nettobetrag kommt je Bestellung aus ``bestellsumme``
    (CLAUDE.md 5.5g); Versanddatum, Liefertermin und KW aus der laengsten
    Lieferzeit ihrer Positionen, sonst leer mit der Wunsch-KW
    (``utils/liefertermine.kopffelder_der_termine``).
    """
    gemeinsam = {"quote": quote, "quote_id": quote_id, "angelegt_von": angelegt_von,
                 "herkunft": herkunft}
    gruppen = nach_lieferant_gruppieren(positionen)

    if len(gruppen) <= 1:
        return [_bestellung(
            **gemeinsam,
            order_number=order_number,
            parent_order_number=None,
            supplier_id=positionen[0].get("supplier_id") if positionen else None,
            supplier_name=positionen[0].get("supplier_name") if positionen else None,
            items=positionen,
            total_amount=bestellsumme(positionen, multiplikatoren),
            termine=kopffelder_der_termine(positionen, jetzt, wunsch),
        )]

    bestellungen = []
    for sub_index, (sid, items_for_supplier) in enumerate(gruppen.items(), start=1):
        bestellungen.append(_bestellung(
            **gemeinsam,
            order_number=f"{order_number}-{sub_index}",
            parent_order_number=order_number,
            supplier_id=sid if sid != KEIN_LIEFERANT else None,
            supplier_name=items_for_supplier[0].get("supplier_name") if items_for_supplier else None,
            items=items_for_supplier,
            total_amount=bestellsumme(items_for_supplier, multiplikatoren),
            termine=kopffelder_der_termine(items_for_supplier, jetzt, wunsch),
        ))
    return bestellungen


# ---------------------------------------------------------------------------
# Schritt 7: Antwort
# ---------------------------------------------------------------------------

def antwort_bauen(bestellungen: list, order_number: str, lager_meldung: list) -> dict:
    """Schritt 7: Die Antwort an die Oberflaeche.

    Eine Bestellung: ``order_id`` und ``order_number``; mehrere: ``orders``
    (je ``order_id``, ``order_number``, ``supplier_name`` oder „Ohne
    Lieferant“) und die Basisnummer. ``skipped_stock_items`` (samt Hinweis in
    ``message``) und ``cliche_ek_offen`` nur, wenn es etwas zu melden gibt -
    bei einem Angebot ohne Lagerware darf sich die Antwortform nicht aendern.
    """
    # Positionen, deren Klischee-Einkauf nicht bekannt ist - die Detailseite
    # des Angebots meldet sie (wie `skipped_stock_items`).
    cliche_ek_offen = [
        {"order_number": bestellung["order_number"],
         "position_number": pos.get("position_number"),
         "article_name": pos.get("article_name")}
        for bestellung in bestellungen
        for pos in bestellung["items"]
        if pos.get("cliche_ek_pruefen")
    ]

    if len(bestellungen) == 1:
        result = {"message": "Quote converted to purchase order",
                  "order_id": bestellungen[0]["id"],
                  "order_number": bestellungen[0]["order_number"]}
    else:
        result = {"message": f"{len(bestellungen)} Bestellungen erstellt",
                  "orders": [{"order_id": b["id"], "order_number": b["order_number"],
                              "supplier_name": b["supplier_name"] or "Ohne Lieferant"}
                             for b in bestellungen],
                  "order_number": order_number}

    if lager_meldung:
        result["skipped_stock_items"] = lager_meldung
        aus_lager = sum(i["from_stock"] for i in lager_meldung)
        fehlt = sum(i["shortfall"] for i in lager_meldung)
        hinweis = (f" · Lagerware: {aus_lager} Stk. aus dem Bestand "
                   "(über die Auftragsbestätigung auslagern)")
        if fehlt:
            hinweis += f", {fehlt} Stk. fehlten und wurden mitbestellt"
        result["message"] += hinweis
    if cliche_ek_offen:
        result["cliche_ek_offen"] = cliche_ek_offen
    return result
