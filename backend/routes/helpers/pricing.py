"""
Preis-Helfer mit DB-Zugriff.

``utils/pricing.py`` bleibt eine reine Rechenbibliothek; alles, was aus der
Datenbank kommt, wird hier geladen und dort hineingereicht.
"""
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
    Warenwert der gewaehlten Transportkombination diese Grenze, wird die Fracht
    **nicht berechnet** (``utils.pricing.frachtbetrag``).
    """
    from utils.pricing import FREI_HAUS_SCHWELLE

    database = get_db() if db is None else db
    regeln = await database.business_rules.find_one({}, {"_id": 0, "parcel_shipping": 1})
    wert = ((regeln or {}).get("parcel_shipping") or {}).get("free_shipping_threshold")
    try:
        return float(wert)
    except (TypeError, ValueError):
        return float(FREI_HAUS_SCHWELLE)


async def belegfracht(db, beleg: dict | None) -> float:
    """Was einem Beleg an Fracht zu berechnen ist - Freigrenze eingerechnet.

    Der uebliche Einzeiler fuer Angebot, Auftragsbestaetigung und Rechnung.
    """
    from utils.pricing import frachtbetrag

    return frachtbetrag(beleg, await load_frei_haus_schwelle(db))
