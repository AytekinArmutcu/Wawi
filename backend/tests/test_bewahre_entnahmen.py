"""
Die Entnahmefelder einer AB-Position gehoeren `pick-stock` (AUDIT.md #62).

`PUT /order-confirmations/{id}` schrieb die Positionen als rohe Liste. Damit
liessen sich `picked_quantity` und `stock_picks` zuruecksetzen, und
`pick-stock` entnahm dieselbe Lagerware ein zweites Mal.

Reiner Unit-Test fuer `bewahre_entnahmen` und `entnahme_bedingung`, keine
Datenbank. Den Weg durch die echten Endpunkte prueft
`test_ab_entnahme_bleibt.py`.
"""
import os
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers.updates import bewahre_entnahmen, entnahme_bedingung  # noqa: E402


def _ausgelagert(pid="p1", menge=4000):
    return {"id": pid, "article_name": "Lagerbeutel", "quantity": 4000,
            "picked_quantity": menge,
            "stock_picks": [{"quantity": menge, "packing_item_id": "pi-1"}]}


def test_zuruecksetzen_wirkt_nicht():
    """Der Kern des Befunds."""
    alt = [_ausgelagert()]
    neu = [{**alt[0], "picked_quantity": 0, "stock_picks": []}]
    ergebnis = bewahre_entnahmen(neu, alt)
    assert ergebnis[0]["picked_quantity"] == 4000
    assert ergebnis[0]["stock_picks"] == alt[0]["stock_picks"]


def test_weggelassene_entnahme_bleibt():
    """Ein Client, der die Felder gar nicht schickt, loescht sie nicht."""
    alt = [_ausgelagert()]
    neu = [{"id": "p1", "article_name": "Lagerbeutel", "quantity": 4000}]
    assert bewahre_entnahmen(neu, alt)[0]["picked_quantity"] == 4000


def test_andere_felder_kommen_aus_dem_rumpf():
    alt = [_ausgelagert()]
    neu = [{**alt[0], "quantity": 5000, "notes": "neu"}]
    ergebnis = bewahre_entnahmen(neu, alt)
    assert ergebnis[0]["quantity"] == 5000 and ergebnis[0]["notes"] == "neu"


def test_neue_position_bringt_keine_entnahme_mit():
    alt = [_ausgelagert()]
    neu = [alt[0], {"id": "neu", "quantity": 100, "picked_quantity": 100,
                    "stock_picks": [{"quantity": 100}]}]
    ergebnis = bewahre_entnahmen(neu, alt)
    assert "picked_quantity" not in ergebnis[1]
    assert "stock_picks" not in ergebnis[1]


def test_doppelte_id_bekommt_die_entnahme_nur_einmal():
    alt = [_ausgelagert()]
    ergebnis = bewahre_entnahmen([alt[0], dict(alt[0])], alt)
    assert ergebnis[0]["picked_quantity"] == 4000
    assert "picked_quantity" not in ergebnis[1]


def test_ausgelagerte_position_laesst_sich_nicht_entfernen():
    """Geloescht und neu angelegt gaelte sie als nicht entnommen."""
    alt = [_ausgelagert(), {"id": "p2", "article_name": "Anderes", "quantity": 100}]
    with pytest.raises(HTTPException) as fehler:
        bewahre_entnahmen([alt[1]], alt)
    assert fehler.value.status_code == 409
    assert "Lagerbeutel" in fehler.value.detail
    assert "4.000 Stk." in fehler.value.detail


def test_nicht_ausgelagerte_position_bleibt_entfernbar():
    alt = [_ausgelagert(), {"id": "p2", "quantity": 100, "picked_quantity": 0}]
    assert [p["id"] for p in bewahre_entnahmen([alt[0]], alt)] == ["p1"]


def test_kaputte_position_wird_abgelehnt():
    with pytest.raises(HTTPException) as fehler:
        bewahre_entnahmen(["kein objekt"], [])
    assert fehler.value.status_code == 422


def test_bedingung_haelt_den_gelesenen_stand_fest():
    alt = [_ausgelagert(), {"id": "p2", "quantity": 1}, {"quantity": 1}]
    assert entnahme_bedingung(alt) == [
        {"items": {"$elemMatch": {"id": "p1", "picked_quantity": 4000}}},
        {"items": {"$elemMatch": {"id": "p2", "picked_quantity": None}}},
    ]
