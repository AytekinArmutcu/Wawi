"""Den Laufzettel eines Folgebelegs finden.

Der Laufzettel haengt am **Angebot** (`running_sheets.quote_id`), und jeder
Folgebeleg traegt die Angebots-ID mit: die Bestellung als `sales_quote_id`
(Pflichtfeld), die Auftragsbestaetigung und die Rechnung optional. Damit ist er
von ueberall erreichbar, ohne dass irgendetwas kopiert werden muesste
(CLAUDE.md 5.13).

**Gelesen wird je Beleg im eigenen Fachrouter**, nicht ueber den
`/running-sheets/`-Endpunkt aus `sales.py`. Der haengt am Modul `sales`; wer nur
Einkauf darf, saehe auf der Bestellseite sonst ein 403 statt des Laufzettels.
Dieselbe Ueberlegung wie beim Versandprotokoll (CLAUDE.md 5.9a).
"""
from __future__ import annotations

#: Woher ein Beleg seine Angebots-ID traegt. Die Bestellung nennt sie anders
#: als der Laufzettel selbst, deshalb die Liste statt eines festen Namens.
ANGEBOTSFELDER = ("sales_quote_id", "quote_id")


def angebots_id(beleg: dict | None) -> str | None:
    """Die Angebots-ID eines Belegs, egal unter welchem Namen sie dort steht."""
    for feld in ANGEBOTSFELDER:
        wert = (beleg or {}).get(feld)
        if wert:
            return wert
    return None


async def laufzettel_zu_angebot(db, quote_id: str | None) -> dict | None:
    """Der Laufzettel eines Angebots, oder ``None``."""
    if not quote_id:
        return None
    return await db.running_sheets.find_one({"quote_id": quote_id}, {"_id": 0})


async def laufzettel_zu_beleg(db, beleg: dict | None) -> dict | None:
    """Der Laufzettel zu einer Bestellung, AB oder Rechnung.

    Ohne Angebotsbezug oder ohne Laufzettel ``None`` — beides ist erlaubt und
    kein Fehler. Eine Bestellung darf ohne Laufzettel entstehen, und der
    Laufzettel darf danach noch kommen.
    """
    return await laufzettel_zu_angebot(db, angebots_id(beleg))


async def kundenreferenz(db, laufzettel: dict | None, *belege) -> str:
    """Die Kundenreferenz eines Vorgangs (seit 2026-11-26, CLAUDE.md 5.13):
    die des **Laufzettels**, sonst die ``customer_reference`` des Angebots
    hinter dem ersten Beleg, der eins kennt (`angebots_id`), sonst leer.

    Die eine Stelle fuer AB, Lieferschein und Rechnung - vorher kam die
    Referenz dort nur aus dem Laufzettel, und ohne ihn blieb das Feld leer,
    obwohl das Angebot sie trug. Kopiert wird nichts; nur die Rechnung
    speichert den Wert ohnehin als ``internal_reference``.
    """
    referenz = str((laufzettel or {}).get("customer_reference") or "").strip()
    if referenz:
        return referenz
    gesehen = set()
    for beleg in belege:
        quote_id = angebots_id(beleg)
        if not quote_id or quote_id in gesehen or not isinstance(quote_id, str):
            continue
        gesehen.add(quote_id)
        angebot = await db.sales_quotes.find_one(
            {"id": quote_id}, {"_id": 0, "customer_reference": 1})
        referenz = str((angebot or {}).get("customer_reference") or "").strip()
        if referenz:
            return referenz
    return ""


def rechnungsangaben(laufzettel: dict | None, kunde: dict | None,
                     referenz: str | None = None) -> dict:
    """Lieferbedingung, Zahlungstext und "Bestellt von" fuer eine Rechnung.

    **Laufzettel vor Kundenstamm**: der Laufzettel haelt fest, was mit dem
    Kunden fuer diesen Auftrag vereinbart wurde (CLAUDE.md 5.13). Bis
    2026-09-28 stand die Regel dreimal da - in der Vorbelegung aus der AB
    (dort Kundenstamm zuerst), aus dem Lieferschein (Laufzettel zuerst), und
    die automatische Rechnung beim Warenausgang setzte die Felder gar nicht.
    "Bestellt von" ist am Laufzettel `contact_person`.

    Dazu die Nummer des Kunden (`customer_vat_id`, "USt-Nr." auf der PDF):
    USt-ID, sonst Steuernummer. Die automatische Rechnung beim Warenausgang
    setzte sie bis 2026-09-28 nicht, die Zeile blieb dort leer.

    Und die **Referenz** (`internal_reference`, Kasten 2 des Rechnungs-PDFs,
    CLAUDE.md 5.6f): die Kundenreferenz des Laufzettels (`customer_reference`),
    wie auf AB und Lieferschein. Seit 2026-11-26 gibt der Aufrufer sie als
    ``referenz`` aus :func:`kundenreferenz` mit (Laufzettel, sonst Angebot);
    ohne den Parameter gilt nur der Laufzettel. Bis 2026-10-22 trugen beide
    Vorbelegungen dort die Projektnummer (bzw. die AB-Nummer) ein, die
    automatische Rechnung nichts.
    """
    lz, k = laufzettel or {}, kunde or {}
    return {
        "customer_vat_id": k.get("vat_id") or k.get("tax_number") or "",
        "delivery_terms": lz.get("delivery_terms") or k.get("delivery_terms") or "",
        "payment_method_text": (lz.get("payment_terms") or lz.get("payment_method_text")
                                or k.get("payment_terms_text") or ""),
        "ordered_by": lz.get("ordered_by") or lz.get("contact_person") or "",
        "internal_reference": (str(referenz).strip() if referenz is not None
                               else str(lz.get("customer_reference") or "").strip()),
    }


# ---------------------------------------------------------------------------
# Laufzettel einer Picklisten-Position (seit 2026-11-11)
# ---------------------------------------------------------------------------

def _laufzettel_waehlen(position: dict, nach_angebot: dict, nach_id: dict) -> dict | None:
    """Die Regel, einmal: **zuerst ueber das Angebot** der Position
    (`quote_id` -> `running_sheets.quote_id`), sonst ueber eine gesetzte
    `running_sheet_id`, die es noch gibt.

    Das Angebot zuerst, weil die Position ihre `running_sheet_id` nur beim
    Schritt "an die Logistik geben" kopiert bekommt; ein spaeter angelegter
    Laufzettel fehlte dort (CLAUDE.md 5.13: abgeleitet, nicht kopiert).
    """
    gefunden = nach_angebot.get(position.get("quote_id")) if position.get("quote_id") else None
    if gefunden is None and position.get("running_sheet_id"):
        gefunden = nach_id.get(position["running_sheet_id"])
    return gefunden


async def _laufzettel_laden(db, positionen: list, projektion: dict) -> tuple[dict, dict]:
    """Zwei Zugriffe fuer alle Positionen: je Angebot und je ID."""
    quote_ids = sorted({p.get("quote_id") for p in positionen if p.get("quote_id")})
    sheet_ids = sorted({p.get("running_sheet_id") for p in positionen if p.get("running_sheet_id")})
    nach_angebot: dict = {}
    nach_id: dict = {}
    if quote_ids:
        for s in await db.running_sheets.find(
                {"quote_id": {"$in": quote_ids}}, projektion).to_list(len(quote_ids)):
            nach_angebot.setdefault(s.get("quote_id"), s)
    if sheet_ids:
        for s in await db.running_sheets.find(
                {"id": {"$in": sheet_ids}}, projektion).to_list(len(sheet_ids)):
            nach_id[s.get("id")] = s
    return nach_angebot, nach_id


async def laufzettel_der_positionen(db, positionen: list) -> dict:
    """``{packing_item_id: bool}``: hat die Position einen Laufzettel?

    Fuer das Kennzeichen `has_running_sheet` der Pickliste, beim Lesen
    abgeleitet und nirgends gespeichert. Ohne Zugriff je Position.
    """
    projektion = {"_id": 0, "id": 1, "quote_id": 1}
    nach_angebot, nach_id = await _laufzettel_laden(db, positionen, projektion)
    return {p.get("id"): _laufzettel_waehlen(p, nach_angebot, nach_id) is not None
            for p in positionen if p.get("id")}


async def laufzettel_der_position(db, position: dict | None) -> dict | None:
    """Der ganze Laufzettel einer Picklisten-Position, oder ``None``.

    Dieselbe Regel wie das Kennzeichen (`_laufzettel_waehlen`), damit der
    Knopf nie aktiv ist, wenn der Abruf danach 404 antwortet.
    """
    if not position:
        return None
    nach_angebot, nach_id = await _laufzettel_laden(db, [position], {"_id": 0})
    return _laufzettel_waehlen(position, nach_angebot, nach_id)
