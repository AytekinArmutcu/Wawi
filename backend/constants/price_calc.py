"""
Feste Preiskalkulations-Werte für die Produkt-Template-Zuordnung (Option-Mapping).

Diese Listen spiegeln die hartcodierten `priceCalcOptions` aus
`frontend/src/components/purchase/inquiry/calcUtils.js` ins Backend, damit das
Frontend über einen einzigen Endpoint alle erlaubten Kalk-Werte gruppiert
geliefert bekommt.

Verbundmaterial teilt sich den Material-Pool (User-Entscheidung).
"""
from typing import Dict, List

PRICE_CALC_MAPPING_OPTIONS: Dict[str, List[str]] = {
    "folientyp": [
        "2 KLAPPENBEUTEL", "FLACHBEUTEL", "HEADERBEUTEL", "BODENFALTENBEUTEL",
        "DRUCKVERSCHLUSSBEUTEL", "FLACHBAHN", "HAKENBEUTEL", "HALBSCHLAUCH",
        "POSTBAG", "SEITENFALTENBEUTEL", "SEITENTASCHENBEUTEL", "SPITZBEUTEL",
        "TRICHTERBEUTEL", "ZUSCHNITTE",
    ],
    "material": [
        "COEX", "OPP", "CPP", "LDPE", "PE Reg.", "MDPE", "Kraft Pap.", "HDPE",
    ],
    "klebverschluss": [
        "OHNE", "REVERSIBEL", "PERMANENT", "SUPER PER.", "HOTMELT",
        "2x REVERSIBEL", "2x PERMANENT", "2x SÜPER PER.",
    ],
    "stanzung": [
        "OHNE", "mit Euroloch", "mit Abgesch.Klappe", "mit Luftloch",
        "Daumenloch.", "mit Rillung", "mit griffsloch",
    ],
    "druck": [
        "OHNE", "GP-05PP", "1 FARBIG BARCODE-LOGO", "AB 2 FARBE",
    ],
    "inlay": ["MIT", "OHNE"],
}

# Reverse-Lookup: Kalk-Wert → Kalk-Kategorie.
# Wird genutzt, um bei einer Template-Option (die nur den Kalk-Wert speichert)
# zu ermitteln, in welches Kalk-Eingabefeld der Wert geschrieben werden soll.
# Verbundmaterial gilt als "material" (teilt sich den Pool).
CALC_VALUE_TO_CATEGORY: Dict[str, str] = {
    val: cat
    for cat, values in PRICE_CALC_MAPPING_OPTIONS.items()
    for val in values
}


def resolve_calc_category(calc_value: str) -> str | None:
    """Liefert die Kalk-Kategorie zu einem Kalk-Wert oder None, falls unbekannt."""
    if not calc_value:
        return None
    return CALC_VALUE_TO_CATEGORY.get(calc_value)
