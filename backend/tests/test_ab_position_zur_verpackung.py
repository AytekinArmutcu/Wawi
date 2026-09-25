"""
Versandte Ware findet ihre AB-Position (AUDIT.md #67).

Die Auto-Rechnung im Warenausgang und "Rechnung aus Lieferschein" ordneten
jede Verpackungsposition ueber `article_id` einer AB-Position zu - dem
Produkt, nicht dem Artikel. Zwei Positionen desselben Produkts bekamen den
Preis und die Masse der zuletzt eingetragenen. Und die Menge fiel auf ein
Feld `quantity` zurueck, das eine Verpackungsposition nicht hat: Lagerware
stand mit Menge 0 auf der Rechnung.

Reiner Unit-Test fuer `helpers/confirmations`, keine Datenbank. Den Weg
durch die echten Endpunkte prueft `test_rechnung_je_position.py`.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers.confirmations import (  # noqa: E402
    ab_position_zur_verpackung,
    ab_zur_verpackung,
    versandte_menge,
)

#: Eine AB mit zwei Positionen **desselben Produkts** - zwei Groessen, zwei
#: Preise. Genau der Fall, an dem die Zuordnung ueber `article_id` scheiterte.
AB = {
    "id": "ab-1",
    "items": [
        {"position_number": 1, "quote_position_number": 1, "article_id": "beutel",
         "variant_id": "v-klein", "width": 100, "sales_price_per_1000": 150.0},
        {"position_number": 2, "quote_position_number": 2, "article_id": "beutel",
         "variant_id": "v-gross", "width": 300, "sales_price_per_1000": 300.0},
    ],
}

#: Die Bestellung dazu: ihre Positionsnummern muessen nicht die des Angebots
#: sein - hier liegen sie absichtlich vertauscht.
BESTELLPOSITIONEN = {
    "best-1": {
        1: {"position_number": 1, "quote_position_number": 2},
        2: {"position_number": 2, "quote_position_number": 1},
    },
}


def _aus_wareneingang(bestell_pos: int, **extra) -> dict:
    return {"purchase_order_id": "best-1", "position_number": bestell_pos,
            "order_confirmation_id": "ab-1", "article_id": "beutel", **extra}


def test_zwei_positionen_desselben_produkts():
    """Der Kern des Befunds: jede Position bekommt ihren eigenen Preis."""
    klein = ab_position_zur_verpackung(_aus_wareneingang(2), AB, BESTELLPOSITIONEN)
    gross = ab_position_zur_verpackung(_aus_wareneingang(1), AB, BESTELLPOSITIONEN)
    assert klein["sales_price_per_1000"] == 150.0 and klein["width"] == 100
    assert gross["sales_price_per_1000"] == 300.0 and gross["width"] == 300


def test_zuordnung_folgt_der_angebotsnummer_nicht_der_bestellnummer():
    """Bestellposition 1 ist Angebotsposition 2 - die AB-Position 2 gilt."""
    treffer = ab_position_zur_verpackung(_aus_wareneingang(1), AB, BESTELLPOSITIONEN)
    assert treffer["position_number"] == 2


def test_altbestand_ohne_quote_position_number():
    """Aeltere Belege tragen die Angebotsnummer in `position_number`."""
    ab = {"id": "ab-1", "items": [
        {"position_number": 1, "article_id": "beutel", "sales_price_per_1000": 150.0},
        {"position_number": 2, "article_id": "beutel", "sales_price_per_1000": 300.0},
    ]}
    bestellung = {"best-1": {1: {"position_number": 1}, 2: {"position_number": 2}}}
    assert ab_position_zur_verpackung(
        _aus_wareneingang(2), ab, bestellung)["sales_price_per_1000"] == 300.0


def test_lagerentnahme_ueber_die_ab_positionsnummer():
    """`pick-stock` legt die Position ohne Bestellung an, aber mit der
    Positionsnummer **der AB**."""
    pi = {"order_confirmation_id": "ab-1", "position_number": 2, "article_id": "beutel"}
    assert ab_position_zur_verpackung(pi, AB, {})["sales_price_per_1000"] == 300.0


def test_rueckfall_auf_eindeutige_variante():
    pi = {"article_id": "beutel", "variant_id": "v-gross"}
    assert ab_position_zur_verpackung(pi, AB, {})["position_number"] == 2


def test_mehrdeutiges_produkt_wird_nicht_geraten():
    """Ohne Bezug und ohne Variante ist `beutel` zweideutig - lieber keine
    Position (die Rechnung meldet die Zeile dann als "ohne Preis") als die
    falsche."""
    pi = {"article_id": "beutel"}
    assert ab_position_zur_verpackung(pi, AB, {}) is None


def test_mehrdeutige_variante_faellt_nicht_aufs_produkt_durch():
    ab = {"id": "ab-1", "items": [
        {"position_number": 1, "article_id": "beutel", "variant_id": "v"},
        {"position_number": 2, "article_id": "beutel", "variant_id": "v"},
    ]}
    assert ab_position_zur_verpackung({"article_id": "beutel", "variant_id": "v"}, ab, {}) is None


def test_eindeutiges_produkt_bleibt_zugeordnet():
    """Der Normalfall aus dem Altbestand darf nicht leiden: gibt es das
    Produkt nur einmal in der AB, gilt diese Position."""
    ab = {"id": "ab-1", "items": [{"position_number": 1, "article_id": "beutel",
                                   "sales_price_per_1000": 150.0}]}
    assert ab_position_zur_verpackung({"article_id": "beutel"}, ab, {})["position_number"] == 1


def test_jede_position_gegen_ihre_eigene_ab():
    """Eine Fracht kann Ware aus zwei ABs tragen."""
    andere = {"id": "ab-2", "items": [{"position_number": 1}]}
    abs_ = {"ab-1": AB, "ab-2": andere}
    assert ab_zur_verpackung({"order_confirmation_id": "ab-2"}, abs_, AB) is andere
    assert ab_zur_verpackung({}, abs_, AB) is AB


# ---------------------------------------------------------------------------
# Menge
# ---------------------------------------------------------------------------

def test_kommissionierte_menge_gilt():
    assert versandte_menge({"quantity_packed": 9800, "quantity_production": 10000}) == 9800


def test_ohne_kommissionierte_menge_die_menge_der_position():
    """Lagerware aus `perform_lager_pick` traegt nur `quantity_production`."""
    assert versandte_menge({"quantity_production": 4000}) == 4000
    assert versandte_menge({"quantity_packed": 0, "quantity_production": 4000}) == 4000


def test_ein_feld_quantity_zaehlt_nicht():
    """Das Feld gibt es an der Verpackungsposition nicht - der fruehere
    Rueckfall darauf ergab immer 0."""
    assert versandte_menge({"quantity": 999}) == 0
