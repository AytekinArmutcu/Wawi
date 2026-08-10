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
