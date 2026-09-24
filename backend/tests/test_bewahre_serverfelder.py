"""
Bestellung speichern loescht keine Wareneingangsdaten mehr (AUDIT.md #61).

`PUT /purchase-orders/{id}` typisiert die Positionen als `List[QuoteItem]`.
Der Wareneingang schreibt aber Felder an die Position, die `QuoteItem` nicht
kennt (`received_quantity`, `sent_to_logistics`, `sample_quantity`,
`quote_position_number` ...). Pydantic verwirft sie, und der Endpunkt schrieb
danach das ganze Array zurueck - jedes Schmuecken einer Position loeschte die
Ist-Menge.

Reiner Unit-Test fuer `bewahre_serverfelder`, keine Datenbank. Den Weg durch
den echten Endpunkt prueft `test_bestellung_bewahrt_wareneingang.py`.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from models import QuoteItem  # noqa: E402
from routes.helpers.updates import bewahre_serverfelder  # noqa: E402


#: So sieht eine Bestellposition nach Wareneingang und Logistik in der
#: Datenbank aus. Die letzten sechs Felder kennt `QuoteItem` nicht.
def _gespeichert(pos: int, pid: str, **extra) -> dict:
    return {
        "id": pid,
        "position_number": pos,
        "article_id": f"art-{pos}",
        "article_name": f"Beutel {pos}",
        "quantity": 10000,
        "unit_price": 0.1,
        "total_price": 1000.0,
        "received_quantity": 9800 + pos,
        "sent_to_logistics": True,
        "sample_quantity": 100,
        "delivered_quantity": 10000,
        "quote_position_number": pos,
        "sales_price_per_1000": 150.0,
        **extra,
    }


def _vom_client(gespeichert: dict, **aenderung) -> QuoteItem:
    """Was der Endpunkt nach dem Parsen in der Hand hat."""
    return QuoteItem(**{**gespeichert, **aenderung})


SERVERFELDER = ("received_quantity", "sent_to_logistics", "sample_quantity",
                "delivered_quantity", "quote_position_number", "sales_price_per_1000")


def test_modell_verwirft_die_felder_wirklich():
    """Die Voraussetzung des Befunds - faellt dieser Test, ist der Helfer
    ueberfluessig geworden (z. B. weil `QuoteItem` die Felder aufgenommen hat)."""
    gedumpt = _vom_client(_gespeichert(1, "p1")).model_dump()
    for feld in SERVERFELDER:
        assert feld not in gedumpt, feld


def test_unbekannte_felder_bleiben_erhalten():
    """Der Kern: Schmuecken einer Position, alles andere bleibt."""
    alt = [_gespeichert(1, "p1"), _gespeichert(2, "p2")]
    neu = [_vom_client(alt[0], decoration_name="Kunde X"), _vom_client(alt[1])]

    ergebnis = bewahre_serverfelder(neu, alt, QuoteItem)

    for vorher, nachher in zip(alt, ergebnis):
        for feld in SERVERFELDER:
            assert nachher[feld] == vorher[feld], feld
    assert ergebnis[0]["decoration_name"] == "Kunde X"


def test_bekannte_felder_kommen_aus_dem_rumpf():
    """Was das Modell kennt, darf der Client weiterhin aendern."""
    alt = [_gespeichert(1, "p1")]
    neu = [_vom_client(alt[0], quantity=12000, article_name="Beutel neu")]

    ergebnis = bewahre_serverfelder(neu, alt, QuoteItem)

    assert ergebnis[0]["quantity"] == 12000
    assert ergebnis[0]["article_name"] == "Beutel neu"


def test_client_kann_serverfelder_nicht_setzen():
    """Ein mitgeschicktes `received_quantity` zaehlt nicht - weder ueber das
    Modell noch ueber ein rohes Objekt."""
    alt = [_gespeichert(1, "p1")]
    boese = {**alt[0], "received_quantity": 999999, "sent_to_logistics": False}

    for eingabe in (QuoteItem(**boese), boese):
        ergebnis = bewahre_serverfelder([eingabe], alt, QuoteItem)
        assert ergebnis[0]["received_quantity"] == alt[0]["received_quantity"]
        assert ergebnis[0]["sent_to_logistics"] is True


def test_werte_folgen_der_id_nicht_der_reihenfolge():
    """Umsortierte Positionen nehmen ihre eigenen Werte mit."""
    alt = [_gespeichert(1, "p1"), _gespeichert(2, "p2")]
    neu = [_vom_client(alt[1]), _vom_client(alt[0])]

    ergebnis = bewahre_serverfelder(neu, alt, QuoteItem)

    assert ergebnis[0]["id"] == "p2"
    assert ergebnis[0]["received_quantity"] == alt[1]["received_quantity"]
    assert ergebnis[1]["received_quantity"] == alt[0]["received_quantity"]


def test_neue_position_erbt_nichts():
    """Eine hinzugefuegte Position bekommt keine Ist-Menge vom Nachbarn."""
    alt = [_gespeichert(1, "p1")]
    neu = [_vom_client(alt[0]),
           QuoteItem(position_number=2, article_id="art-2", article_name="Neu",
                     quantity=500, unit_price=0.2, total_price=100.0)]

    ergebnis = bewahre_serverfelder(neu, alt, QuoteItem)

    for feld in SERVERFELDER:
        assert feld not in ergebnis[1], feld


def test_entfernte_position_verschwindet():
    """Wer eine Position loescht, bekommt sie nicht zurueck."""
    alt = [_gespeichert(1, "p1"), _gespeichert(2, "p2")]
    ergebnis = bewahre_serverfelder([_vom_client(alt[0])], alt, QuoteItem)
    assert [p["id"] for p in ergebnis] == ["p1"]


def test_altbestand_ohne_id_ueber_die_positionsnummer():
    """Alte Positionen ohne ID: der Client hat dann auch keine, und `QuoteItem`
    wuerfelt eine neue. Zugeordnet wird ueber die Positionsnummer."""
    alt = [_gespeichert(1, None), _gespeichert(2, None)]
    for a in alt:
        del a["id"]
    neu = [QuoteItem(**a) for a in alt]

    ergebnis = bewahre_serverfelder(neu, alt, QuoteItem)

    assert [p["received_quantity"] for p in ergebnis] == [9801, 9802]
    assert all(p["id"] for p in ergebnis)


def test_doppelte_positionsnummer_ohne_id_ordnet_nicht_zu():
    """Ist die Nummer nicht eindeutig, ist die Zuordnung geraten - dann lieber
    keine, als die Ist-Menge an die falsche Position zu haengen."""
    alt = [_gespeichert(1, None), _gespeichert(1, None, received_quantity=5)]
    for a in alt:
        del a["id"]

    ergebnis = bewahre_serverfelder([QuoteItem(**alt[0])], alt, QuoteItem)

    assert "received_quantity" not in ergebnis[0]


def test_mitgeschickte_id_faellt_nicht_auf_die_nummer_zurueck():
    """Eine unbekannte ID ist eine neue Position - auch wenn ihre Nummer
    zufaellig einer alten ohne ID entspricht."""
    alt = [_gespeichert(1, None)]
    del alt[0]["id"]
    neu = [_vom_client(alt[0], id="ganz-neu")]

    ergebnis = bewahre_serverfelder(neu, alt, QuoteItem)

    assert "received_quantity" not in ergebnis[0]


def _ohne_id(gespeichert: dict) -> QuoteItem:
    """Ein Client, der die Position ohne ID schickt - so wie jede Position aus
    der Schnellanlage, die keine ID vergibt."""
    daten = {k: v for k, v in gespeichert.items() if k != "id"}
    return QuoteItem(**daten)


def test_veralteter_client_ohne_id_behaelt_werte_und_id():
    """Die Position hat inzwischen eine ID, der Client kennt sie noch nicht
    (zweiter Tab, Stand vor dem ersten Speichern). Zugeordnet wird ueber die
    Nummer, und die Position behaelt ihre ID."""
    alt = [_gespeichert(1, "p1")]

    ergebnis = bewahre_serverfelder([_ohne_id(alt[0])], alt, QuoteItem)

    assert ergebnis[0]["id"] == "p1"
    assert ergebnis[0]["received_quantity"] == alt[0]["received_quantity"]


def test_beanspruchte_position_wird_nicht_doppelt_vergeben():
    """Nennt ein Eintrag die ID ausdruecklich, gehoert ihm die Position - ein
    zweiter Eintrag ohne ID mit derselben Nummer erbt nichts."""
    alt = [_gespeichert(1, "p1")]
    neu = [_vom_client(alt[0]), _ohne_id(alt[0])]

    ergebnis = bewahre_serverfelder(neu, alt, QuoteItem)

    assert ergebnis[0]["received_quantity"] == alt[0]["received_quantity"]
    assert "received_quantity" not in ergebnis[1]


def test_zwei_eintraege_ohne_id_teilen_keine_ist_menge():
    alt = [_gespeichert(1, None)]
    del alt[0]["id"]

    ergebnis = bewahre_serverfelder([QuoteItem(**alt[0]), QuoteItem(**alt[0])],
                                    alt, QuoteItem)

    assert ergebnis[0]["received_quantity"] == alt[0]["received_quantity"]
    assert "received_quantity" not in ergebnis[1]
