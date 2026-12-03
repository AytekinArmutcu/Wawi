"""
Preis-Helfer mit DB-Zugriff.

``utils/pricing.py`` bleibt eine reine Rechenbibliothek; alles, was aus der
Datenbank kommt, wird hier geladen und dort hineingereicht.
"""
import asyncio
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from ._state import get_db


async def load_cliche_multipliers(db=None) -> dict:
    """Klischee-Faktoren je Farbanzahl aus den Produkteinstellungen.

    Liefert ``{color_count_value: faktor}``. Optionen ohne gepflegten Faktor
    tauchen nicht auf – ``resolve_cliche_multiplier`` nimmt dann 1.
    """
    # Kein `db or get_db()`: Motor-Database-Objekte werfen bei Wahrheitstests
    # (NotImplementedError "compare with None instead").
    database = get_db() if db is None else db
    settings = await database.product_settings.find_one({}, {"_id": 0, "color_count_options": 1})
    if not settings:
        return {}

    multipliers = {}
    for opt in settings.get("color_count_options") or []:
        if not isinstance(opt, dict):
            continue
        value = opt.get("value")
        factor = opt.get("cliche_multiplier")
        if value is None or factor in (None, ""):
            continue
        try:
            factor = int(factor)
        except (TypeError, ValueError):
            continue
        if factor >= 1:
            multipliers[str(value)] = factor
    return multipliers


async def load_frei_haus_schwelle(db=None) -> float:
    """Die Freigrenze fuer Frei-Haus-Lieferungen aus den Geschaeftsregeln.

    ``business_rules.parcel_shipping.free_shipping_threshold``; ohne gepflegten
    Wert gilt die Vorgabe aus ``utils/pricing.FREI_HAUS_SCHWELLE``. Erreicht der
    Warenwert des Auftrags diese Grenze, wird die Fracht **nicht berechnet**
    (``utils.pricing.frachtbetrag``, CLAUDE.md 5.6b).
    """
    from utils.pricing import frei_haus_schwelle

    database = get_db() if db is None else db
    regeln = await database.business_rules.find_one({}, {"_id": 0, "parcel_shipping": 1})
    return frei_haus_schwelle(regeln)


async def belegfracht(db, beleg: dict | None, *, bestaetigt: bool = False) -> float:
    """Was einem Beleg an Fracht zu berechnen ist - Freigrenze eingerechnet.

    Der uebliche Einzeiler fuer Angebot, Auftragsbestaetigung und Rechnung.
    ``beleg`` braucht seine Positionen (``items``) und die Rechnerdaten
    (``transport_calculation_data``): entschieden wird ueber den Warenwert
    des Auftrags (`utils.pricing.auftrag_frei_haus`). ``bestaetigt=True`` fuer
    eine Auftragsbestaetigung (es zaehlt deren Menge) - auch dort, wo die
    Rechnung ihre Fracht aus der AB holt.
    """
    from utils.pricing import frachtbetrag

    return frachtbetrag(beleg, await load_frei_haus_schwelle(db), bestaetigt=bestaetigt)


# ---------------------------------------------------------------------------
# Fracht nur einmal je Auftrag (seit 2026-11-26, CLAUDE.md 5.6b)
# ---------------------------------------------------------------------------

#: Wie lange die Sperre je AB haelt, falls ihr Inhaber abbricht, und wie lange
#: ein zweiter Aufruf auf sie wartet.
FRACHT_SPERRE = timedelta(seconds=30)
FRACHT_WARTEN = 5.0


def _auftragsfilter(ab: dict) -> dict | None:
    """Rechnungen **desselben Auftrags**: dieselbe AB (``order_confirmation_id``);
    eine Rechnung ganz ohne AB-Bezug zaehlt ueber dasselbe Angebot
    (``sales_quote_id``). Zwei ABs eines Angebots (mehrere Lieferanten)
    bleiben getrennte Auftraege - das entscheidet die AB-Frage (Bericht
    2026-11-26, Teil B), nicht diese Regel."""
    ab_id = ab.get("id")
    angebot_id = ab.get("sales_quote_id") or ab.get("quote_id")
    zweige = []
    if isinstance(ab_id, str) and ab_id:
        zweige.append({"order_confirmation_id": ab_id})
    if isinstance(angebot_id, str) and angebot_id:
        zweige.append({"order_confirmation_id": {"$in": [None, ""]},
                       "sales_quote_id": angebot_id})
    return {"$or": zweige} if zweige else None


async def fracht_schon_berechnet(db, ab: dict | None) -> dict | None:
    """Die erste **andere** Ausgangsrechnung desselben Auftrags, die schon
    Fracht traegt - ``{"invoice_id", "invoice_number", "betrag"}`` - oder
    ``None``.

    Es zaehlt jede Ausgangsrechnung mit ``transport_costs > 0``, **auch ein
    Entwurf** (sonst entstuenden zwei Entwuerfe mit Fracht). Nicht zaehlen
    eine stornierte Rechnung (``status: storniert``) und der Stornobeleg
    (``is_storno``): nach einem Storno traegt die naechste Rechnung die
    Fracht wieder. Gutschriften stehen in ``credit_notes`` und aendern daran
    nichts - eine Gutschrift ueber die Fracht ist ein Erlass, keine
    Aufforderung, sie erneut zu berechnen.
    """
    filter_ = _auftragsfilter(ab or {})
    if filter_ is None:
        return None
    treffer = await db.invoices.find(
        {**filter_, "invoice_type": "outgoing", "transport_costs": {"$gt": 0},
         "status": {"$ne": "storniert"}, "is_storno": {"$ne": True}},
        {"_id": 0, "id": 1, "invoice_number": 1, "transport_costs": 1, "created_at": 1},
    ).sort("created_at", 1).to_list(1)
    if not treffer:
        return None
    rechnung = treffer[0]
    return {"invoice_id": rechnung.get("id"), "invoice_number": rechnung.get("invoice_number"),
            "betrag": round(float(rechnung.get("transport_costs") or 0), 2)}


async def rechnungsfracht(db, ab: dict | None) -> tuple:
    """Die Fracht einer **Rechnung** zu einer AB: ``(betrag, schon_berechnet)``.

    Die eine Stelle fuer beide Vorbelegungen und die automatische Rechnung.
    Erst die Frei-Haus-Regel (`belegfracht`, Warenwert des ganzen Auftrags);
    bleibt Fracht, steht sie nur auf der **ersten** Rechnung des Auftrags
    (Entscheidung des Betreibers, 2026-11-26). Gibt es schon eine
    (`fracht_schon_berechnet`), ist der Betrag 0 und ``schon_berechnet``
    nennt sie - die Vorbelegung zeigt es im Formular an.
    """
    fracht = await belegfracht(db, ab, bestaetigt=True)
    if fracht <= 0:
        return fracht, None
    schon = await fracht_schon_berechnet(db, ab)
    if schon:
        return 0.0, schon
    return fracht, None


@asynccontextmanager
async def fracht_sperre(db, ab_id):
    """Pruefen und Anlegen einer Rechnung mit Fracht **nacheinander** je AB.

    Zwei Lieferungen desselben Auftrags, gleichzeitig „abgeholt“, saehen
    sonst beide keine Rechnung mit Fracht und berechneten sie beide. Die
    Sperre haengt an der AB (``fracht_rechnung_sperre``, kein Modellfeld -
    `PUT` kann sie nicht setzen), bedingt gesetzt, nur mit dem eigenen Token
    geloest, nach `FRACHT_SPERRE` verfallen (wie `ab_anlage_sperre`).

    Liefert ``True``, wenn gesperrt wurde. Wer nach `FRACHT_WARTEN` Sekunden
    nicht drankommt, bekommt ``False`` und schreibt **keine** Fracht: im
    Zweifel lieber einmal zu wenig (die Rechnung ist ein Entwurf und laesst
    sich ergaenzen) als zweimal beim Kunden. Ohne AB gibt es nichts zu
    sperren (``True``).
    """
    if not isinstance(ab_id, str) or not ab_id:
        yield True
        return
    token = str(uuid.uuid4())
    frist = time.monotonic() + FRACHT_WARTEN
    while True:
        jetzt = datetime.now(timezone.utc)
        gesetzt = await db.order_confirmations.update_one(
            {"id": ab_id,
             "$or": [{"fracht_rechnung_sperre": None},
                     {"fracht_rechnung_sperre.seit": {"$lt": jetzt - FRACHT_SPERRE}}]},
            {"$set": {"fracht_rechnung_sperre": {"token": token, "seit": jetzt}}},
        )
        if gesetzt.matched_count:
            break
        if not await db.order_confirmations.find_one({"id": ab_id}, {"_id": 1}):
            yield True
            return
        if time.monotonic() > frist:
            yield False
            return
        await asyncio.sleep(0.1)
    try:
        yield True
    finally:
        await db.order_confirmations.update_one(
            {"id": ab_id, "fracht_rechnung_sperre.token": token},
            {"$set": {"fracht_rechnung_sperre": None}},
        )
