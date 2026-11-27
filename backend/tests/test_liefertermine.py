"""Versanddatum und Liefertermin einer Bestellung - die Regel (CLAUDE.md §5.5f).

Reine Unit-Tests ueber `utils/liefertermine`, ohne Backend und ohne
Datenbank. Den Weg durch die API (Anlegen, Aendern, "Bestellt") prueft
`test_bestellung_liefertermine.py`.

Alle Zeitpunkte stehen in UTC; daneben im Kommentar die deutsche Zeit.
"""
import os
import sys
from datetime import date, datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from utils import liefertermine as lt  # noqa: E402
from utils.liefertermine import (  # noqa: E402
    als_datum, gesamt_lieferzeit_wochen, kopffelder_der_termine, kw_aus_datum,
    laengste_lieferzeit, liefertermin, lieferzeit_der_variante, startmontag, termine_aus_formular, termine_bei_bestellt, termine_bei_kw_verschiebung,
    termine_der_bestellung, versanddatum,
)


def utc(*teile):
    return datetime(*teile, tzinfo=timezone.utc)


@pytest.fixture(params=["zoneinfo", "eu_regel"])
def zeitzone(request, monkeypatch):
    """Jeder Regel-Test laeuft zweimal: mit der Zeitzonendatenbank und mit dem
    Rueckfall nach der EU-Regel (nativer Start unter Windows ohne tzdata)."""
    if request.param == "zoneinfo":
        if lt._ZONE is None:
            pytest.skip("Keine Zeitzonendatenbank in dieser Umgebung")
    else:
        monkeypatch.setattr(lt, "_ZONE", None)
    return request.param


# ------------------------------------------------- Beispiele des Betreibers

#: (Zeitpunkt UTC, Wochen, Versanddatum, KW, Jahr, Liefertermin)
BEISPIELE = [
    # Di 13.10.2026 10:00 Berlin (Sommerzeit) -> laufende Woche
    (utc(2026, 10, 13, 8, 0), 6, date(2026, 11, 23), 48, 2026, date(2026, 12, 4)),
    # Di 13.10.2026 14:00 Berlin -> naechste Woche
    (utc(2026, 10, 13, 12, 0), 6, date(2026, 11, 30), 49, 2026, date(2026, 12, 11)),
    # Fr 16.10.2026 09:00 Berlin -> naechste Woche
    (utc(2026, 10, 16, 7, 0), 6, date(2026, 11, 30), 49, 2026, date(2026, 12, 11)),
    # Mo 19.10.2026 16:00 Berlin -> laufende Woche
    (utc(2026, 10, 19, 14, 0), 6, date(2026, 11, 30), 49, 2026, date(2026, 12, 11)),
]


@pytest.mark.parametrize("jetzt, wochen, versand, kw, jahr, termin", BEISPIELE)
def test_beispiele_des_betreibers(zeitzone, jetzt, wochen, versand, kw, jahr, termin):
    assert versanddatum(jetzt, wochen) == versand
    assert versand.weekday() == 0
    assert kw_aus_datum(versand) == (kw, jahr)
    assert liefertermin(versand) == termin
    assert termin.weekday() == 4
    assert termin - versand == timedelta(days=11)


def test_termine_der_bestellung_liefert_die_kopffelder(zeitzone):
    termine = termine_der_bestellung(
        [{"delivery_time_max": 4, "supplier_delivery_time_max": 2}], utc(2026, 10, 13, 8, 0))
    assert termine == {
        "shipping_date": utc(2026, 11, 23),
        "delivery_date": utc(2026, 12, 4),
        "delivery_week": 48,
        "delivery_year": 2026,
    }


# ------------------------------------------------------------ Startmontag

@pytest.mark.parametrize("jetzt, montag", [
    # Montag 00:30 Berlin (So 22:30 UTC) - in Berlin ist schon Montag
    (utc(2026, 10, 18, 22, 30), date(2026, 10, 19)),
    # Dienstag 00:30 Berlin (Mo 22:30 UTC)
    (utc(2026, 10, 19, 22, 30), date(2026, 10, 19)),
    # Dienstag 11:59:59 Berlin - gerade noch die laufende Woche
    (utc(2026, 10, 20, 9, 59, 59), date(2026, 10, 19)),
    # Dienstag 12:00:00 Berlin - schon die naechste
    (utc(2026, 10, 20, 10, 0, 0), date(2026, 10, 26)),
    # Mittwoch 08:00 Berlin
    (utc(2026, 10, 21, 6, 0), date(2026, 10, 26)),
    # Sonntag 23:30 Berlin (Winterzeit, 22:30 UTC)
    (utc(2026, 11, 1, 22, 30), date(2026, 11, 2)),
    # Montag 23:59 Berlin
    (utc(2026, 11, 2, 22, 59), date(2026, 11, 2)),
])
def test_startmontag(zeitzone, jetzt, montag):
    assert startmontag(jetzt) == montag


def test_sommerzeit_und_winterzeit_am_dienstag(zeitzone):
    # 10:30 UTC ist im Juli 12:30 in Berlin -> naechste Woche
    assert startmontag(utc(2026, 7, 14, 10, 30)) == date(2026, 7, 20)
    # ... im Januar 11:30 in Berlin -> laufende Woche
    assert startmontag(utc(2026, 1, 13, 10, 30)) == date(2026, 1, 12)


def test_umstellungstage(zeitzone):
    # Sommerzeit ab So 29.03.2026 01:00 UTC; Di 31.03. 10:00 UTC = 12:00 Berlin
    assert startmontag(utc(2026, 3, 31, 10, 0)) == date(2026, 4, 6)
    assert startmontag(utc(2026, 3, 31, 9, 59)) == date(2026, 3, 30)
    # Winterzeit ab So 25.10.2026 01:00 UTC; Di 27.10. 10:59 UTC = 11:59 Berlin
    assert startmontag(utc(2026, 10, 27, 10, 59)) == date(2026, 10, 26)
    assert startmontag(utc(2026, 10, 27, 11, 0)) == date(2026, 11, 2)


def test_ohne_zeitzone_gilt_utc(zeitzone):
    # So liefert MongoDB gespeicherte Zeitpunkte zurueck.
    assert startmontag(datetime(2026, 10, 20, 9, 59)) == date(2026, 10, 19)
    assert startmontag(datetime(2026, 10, 20, 10, 0)) == date(2026, 10, 26)


def test_jahreswechsel(zeitzone):
    # Di 15.12.2026 10:00 Berlin, 2 Wochen -> Mo 28.12.2026 in KW 53/2026
    versand = versanddatum(utc(2026, 12, 15, 9, 0), 2)
    assert versand == date(2026, 12, 28)
    assert kw_aus_datum(versand) == (53, 2026)
    assert liefertermin(versand) == date(2027, 1, 8)
    # Mi 23.12.2026, 2 Wochen -> Mo 11.01.2027, KW 2/2027
    versand = versanddatum(utc(2026, 12, 23, 9, 0), 2)
    assert versand == date(2027, 1, 11)
    assert kw_aus_datum(versand) == (2, 2027)
    assert liefertermin(versand) == date(2027, 1, 22)
    # Silvester 23:30 Berlin (22:30 UTC) ist Donnerstag -> Mo 04.01.2027
    assert startmontag(utc(2026, 12, 31, 22, 30)) == date(2027, 1, 4)


def test_eu_regel_stimmt_mit_der_zeitzonendatenbank_ueberein():
    if lt._ZONE is None:
        pytest.skip("Keine Zeitzonendatenbank in dieser Umgebung")
    jetzt = utc(2025, 1, 1)
    while jetzt < utc(2028, 1, 1):
        assert lt._nach_eu_regel(jetzt).utcoffset() == jetzt.astimezone(lt._ZONE).utcoffset(), jetzt
        jetzt += timedelta(minutes=53)


def test_eu_regel_an_den_grenzen():
    assert lt._nach_eu_regel(utc(2026, 3, 29, 0, 59)).utcoffset() == timedelta(hours=1)
    assert lt._nach_eu_regel(utc(2026, 3, 29, 1, 0)).utcoffset() == timedelta(hours=2)
    assert lt._nach_eu_regel(utc(2026, 10, 25, 0, 59)).utcoffset() == timedelta(hours=2)
    assert lt._nach_eu_regel(utc(2026, 10, 25, 1, 0)).utcoffset() == timedelta(hours=1)


# ------------------------------------------------------------ Liefertermin

def test_liefertermin_ist_der_freitag_der_folgewoche():
    assert liefertermin(date(2026, 11, 23)) == date(2026, 12, 4)
    # Ein von Hand gesetztes Versanddatum muss kein Montag sein.
    assert liefertermin(date(2026, 11, 25)) == date(2026, 12, 4)
    assert liefertermin(date(2026, 11, 29)) == date(2026, 12, 4)
    assert liefertermin("2026-11-30") == date(2026, 12, 11)
    assert liefertermin(datetime(2026, 11, 30, 0, 0)) == date(2026, 12, 11)
    assert liefertermin(None) is None
    assert liefertermin("irgendwann") is None


def test_kw_aus_datum():
    assert kw_aus_datum(date(2026, 11, 23)) == (48, 2026)
    assert kw_aus_datum(datetime(2026, 11, 23, 0, 0)) == (48, 2026)
    assert kw_aus_datum("2026-11-23T00:00:00") == (48, 2026)
    assert kw_aus_datum("2027-01-01") == (53, 2026)
    assert kw_aus_datum(None) == (None, None)
    assert kw_aus_datum("irgendwann") == (None, None)


def test_als_datum_liest_das_datum_wie_es_dasteht():
    assert als_datum("2026-11-23T00:00:00+01:00") == date(2026, 11, 23)
    assert als_datum(datetime(2026, 11, 23, 23, 30, tzinfo=timezone.utc)) == date(2026, 11, 23)
    assert als_datum("") is None


# ------------------------------------------------------- Gesamt-Lieferzeit

@pytest.mark.parametrize("position, wochen", [
    ({"delivery_time_min": 3, "delivery_time_max": 4,
      "supplier_delivery_time_min": 1, "supplier_delivery_time_max": 2}, 6),
    # Fehlt *_max, gilt *_min - je Teil
    ({"delivery_time_min": 3, "supplier_delivery_time_max": 2}, 5),
    ({"delivery_time_max": 4, "supplier_delivery_time_min": 1}, 5),
    # Ein Teil allein
    ({"delivery_time_max": 4}, 4),
    ({"supplier_delivery_time_min": 2}, 2),
    # Text und angebrochene Wochen
    ({"delivery_time_max": "4", "supplier_delivery_time_max": "1,5"}, 6),
    ({"delivery_time_max": 2.2}, 3),
    # 0 und leer sind keine Angabe - wie in der Anzeige am Angebot
    ({"delivery_time_max": 0, "delivery_time_min": 3}, 3),
    ({"delivery_time_max": 0, "supplier_delivery_time_max": None}, None),
    ({"delivery_time_max": "", "supplier_delivery_time_min": "kurz"}, None),
    ({}, None),
])
def test_gesamt_lieferzeit(position, wochen):
    assert gesamt_lieferzeit_wochen(position) == wochen


def test_gesamt_lieferzeit_ohne_dict():
    assert gesamt_lieferzeit_wochen(None) is None


def test_laengste_lieferzeit_gewinnt():
    positionen = [
        {"delivery_time_max": 4, "supplier_delivery_time_max": 2},
        {"delivery_time_max": 7, "supplier_delivery_time_max": 2},
        {},
    ]
    assert laengste_lieferzeit(positionen) == 9
    assert laengste_lieferzeit([{}, {"delivery_time_min": 0}]) is None
    assert laengste_lieferzeit(None) is None
    assert termine_der_bestellung([{}], utc(2026, 10, 13, 8, 0)) is None


# ------------------------------------------------- Kopffelder beim Anlegen

def test_kopffelder_mit_lieferzeit(zeitzone):
    assert kopffelder_der_termine(
        [{"delivery_time_max": 4, "supplier_delivery_time_max": 2}],
        utc(2026, 10, 13, 8, 0), (51, 2026)) == {
        "shipping_date": utc(2026, 11, 23), "delivery_date": utc(2026, 12, 4),
        "delivery_week": 48, "delivery_year": 2026,
        "shipping_date_auto": True, "delivery_date_auto": True,
    }


def test_kopffelder_ohne_lieferzeit():
    jetzt = utc(2026, 10, 13, 8, 0)
    # Mit Wunsch-KW (Angebot mit Laufzettel)
    assert kopffelder_der_termine([{}], jetzt, (51, 2026)) == {
        "shipping_date": None, "delivery_date": None,
        "delivery_week": 51, "delivery_year": 2026,
        "shipping_date_auto": True, "delivery_date_auto": True,
    }
    # Ohne (Einkaufsanfrage)
    leer = kopffelder_der_termine([{}], jetzt)
    assert leer["shipping_date"] is None and leer["delivery_week"] is None
    assert leer["shipping_date_auto"] is True and leer["delivery_date_auto"] is True


# --------------------------------------------- Variante der Einkaufsposition

def _ea_position(**felder):
    position = {
        "supplier_id": "L1", "quantity": 25000, "material": "pe", "material_thickness": 50,
        "delivery_time_min": 3, "delivery_time_max": 4,
        "variants": [
            {"supplier_id": "L1", "quantity": 10000, "material": "pe",
             "material_thickness": 50, "delivery_time_min": 2, "delivery_time_max": 3},
            {"supplier_id": "L1", "quantity": 25000, "material": "pe",
             "material_thickness": 50.0, "delivery_time_min": 5, "delivery_time_max": 7},
            {"supplier_id": "L2", "quantity": 25000, "material": "pe",
             "material_thickness": 50, "delivery_time_min": 9, "delivery_time_max": 10},
            {"supplier_id": "L1", "quantity": 25000, "material": "ldpe",
             "material_thickness": 50, "delivery_time_min": 11, "delivery_time_max": 12},
        ],
    }
    position.update(felder)
    return position


def test_variante_mit_material_lieferant_und_menge_gewinnt():
    assert lieferzeit_der_variante(_ea_position(), "L1", 25000) == {
        "delivery_time_min": 5, "delivery_time_max": 7}
    assert lieferzeit_der_variante(_ea_position(), "L2", "25000") == {
        "delivery_time_min": 9, "delivery_time_max": 10}
    assert lieferzeit_der_variante(_ea_position(material="ldpe"), "L1", 25000) == {
        "delivery_time_min": 11, "delivery_time_max": 12}


def test_ohne_passende_variante_gilt_die_position():
    # Andere Menge, anderer Lieferant, anderes Material, andere Staerke
    assert lieferzeit_der_variante(_ea_position(), "L1", 30000) is None
    assert lieferzeit_der_variante(_ea_position(), "L3", 25000) is None
    assert lieferzeit_der_variante(_ea_position(material="hdpe"), "L1", 25000) is None
    assert lieferzeit_der_variante(_ea_position(material_thickness=60), "L1", 25000) is None
    # Ohne Varianten, ohne Menge, ohne Position
    assert lieferzeit_der_variante(_ea_position(variants=[]), "L1", 25000) is None
    assert lieferzeit_der_variante(_ea_position(), "L1", None) is None
    assert lieferzeit_der_variante(None, "L1", 25000) is None


def test_passende_variante_ohne_lieferzeit_zaehlt_nicht():
    position = _ea_position(variants=[{"supplier_id": "L1", "quantity": 25000,
                                       "material": "pe", "material_thickness": 50}])
    assert lieferzeit_der_variante(position, "L1", 25000) is None


def test_variante_je_druck_und_nur_angeboten():
    """Preis je Kombination (Schritt B): Zeilen je Material x Druck x Menge.
    Die passende Zeile folgt dem Druck der Position (``zeile_passt``), eine
    nicht angebotene zaehlt nicht, eine Altzeile gilt fuer jeden Druck."""
    zeile = lambda druck, farben, dt, **x: {
        "supplier_id": "L1", "quantity": 25000, "material": "pe", "material_thickness": 50,
        "print_sides": druck, "color_count": farben, "key_version": 2,
        "delivery_time_min": dt, "delivery_time_max": dt + 1, **x}
    position = _ea_position(print_sides="one_sided", color_count="2", variants=[
        zeile("two_sided", "4", 8), zeile("one_sided", "2", 5)])
    assert lieferzeit_der_variante(position, "L1", 25000) == {"delivery_time_min": 5, "delivery_time_max": 6}
    position.update(print_sides="two_sided", color_count="4")
    assert lieferzeit_der_variante(position, "L1", 25000) == {"delivery_time_min": 8, "delivery_time_max": 9}
    # nicht angeboten: zaehlt nicht
    position["variants"][0]["is_offered"] = False
    assert lieferzeit_der_variante(position, "L1", 25000) is None
    # Altzeile (key_version 1) ohne Druck: Joker
    position["variants"] = [{"supplier_id": "L1", "quantity": 25000, "material": "pe",
                             "material_thickness": 50, "delivery_time_min": 2, "delivery_time_max": 3}]
    assert lieferzeit_der_variante(position, "L1", 25000) == {"delivery_time_min": 2, "delivery_time_max": 3}


# ------------------------------------------- Aenderung ueber das Formular

def _bestand(**felder):
    bestand = {
        "shipping_date": datetime(2026, 11, 23), "delivery_date": datetime(2026, 12, 4),
        "delivery_week": 48, "delivery_year": 2026,
        "shipping_date_auto": True, "delivery_date_auto": True,
    }
    bestand.update(felder)
    return bestand


def test_unveraendert_mitgeschickt_aendert_nichts():
    update = termine_aus_formular(_bestand(), datetime(2026, 11, 23), datetime(2026, 12, 4))
    assert "shipping_date_auto" not in update
    assert "delivery_date_auto" not in update
    assert als_datum(update["shipping_date"]) == date(2026, 11, 23)
    assert als_datum(update["delivery_date"]) == date(2026, 12, 4)
    # Auch als Text, wie `{...order}` ihn schickt
    update = termine_aus_formular(_bestand(), "2026-11-23T00:00:00", "2026-12-04T00:00:00")
    assert "shipping_date_auto" not in update and "delivery_date_auto" not in update


def test_nichts_mitgeschickt_schreibt_nichts():
    assert termine_aus_formular(_bestand()) == {}


def test_versanddatum_von_hand_liefertermin_folgt():
    update = termine_aus_formular(_bestand(), datetime(2026, 12, 7), datetime(2026, 12, 4))
    assert update["shipping_date_auto"] is False
    assert (update["delivery_week"], update["delivery_year"]) == (50, 2026)
    assert update["delivery_date"] == utc(2026, 12, 18)
    assert "delivery_date_auto" not in update


def test_vorschlag_der_detailseite_laesst_die_automatik_an():
    # Die Detailseite schlaegt zum neuen Versanddatum den Liefertermin vor.
    update = termine_aus_formular(_bestand(), datetime(2026, 12, 7), datetime(2026, 12, 18))
    assert update["shipping_date_auto"] is False
    assert "delivery_date_auto" not in update
    assert als_datum(update["delivery_date"]) == date(2026, 12, 18)


def test_liefertermin_von_hand():
    update = termine_aus_formular(_bestand(), datetime(2026, 11, 23), datetime(2026, 12, 9))
    assert update["delivery_date_auto"] is False
    assert als_datum(update["delivery_date"]) == date(2026, 12, 9)
    assert "shipping_date_auto" not in update


def test_beides_von_hand_in_einem_aufruf():
    update = termine_aus_formular(_bestand(), datetime(2026, 12, 7), datetime(2026, 12, 23))
    assert update["shipping_date_auto"] is False
    assert update["delivery_date_auto"] is False
    assert als_datum(update["delivery_date"]) == date(2026, 12, 23)


def test_liefertermin_von_hand_bleibt_bei_neuem_versanddatum():
    bestand = _bestand(delivery_date=datetime(2026, 12, 9), delivery_date_auto=False)
    update = termine_aus_formular(bestand, datetime(2026, 12, 14), datetime(2026, 12, 9))
    assert update["shipping_date_auto"] is False
    assert als_datum(update["delivery_date"]) == date(2026, 12, 9)
    assert "delivery_date_auto" not in update


def test_altbestand_ohne_kennzeichen_folgt_nicht():
    bestand = {"shipping_date": datetime(2026, 11, 23), "delivery_date": datetime(2026, 12, 1)}
    update = termine_aus_formular(bestand, datetime(2026, 11, 30), datetime(2026, 12, 1))
    assert update["shipping_date_auto"] is False
    assert als_datum(update["delivery_date"]) == date(2026, 12, 1)
    # Erstes Versanddatum ueberhaupt
    update = termine_aus_formular({}, datetime(2026, 11, 30), None)
    assert update["shipping_date_auto"] is False
    assert (update["delivery_week"], update["delivery_year"]) == (49, 2026)
    assert "delivery_date" not in update


# ---------------------------------------------------------------- Bestellt

POSITIONEN = [{"delivery_time_max": 4, "supplier_delivery_time_max": 2}]


def test_bestellt_rechnet_beide_automatischen_felder_neu(zeitzone):
    bestand = _bestand(items=POSITIONEN)
    # Mo 19.10.2026 16:00 Berlin
    update = termine_bei_bestellt(bestand, utc(2026, 10, 19, 14, 0))
    assert update == {
        "shipping_date": utc(2026, 11, 30), "delivery_week": 49, "delivery_year": 2026,
        "delivery_date": utc(2026, 12, 11),
    }


def test_bestellt_laesst_ein_versanddatum_von_hand_stehen(zeitzone):
    bestand = _bestand(items=POSITIONEN, shipping_date=datetime(2026, 12, 7),
                       shipping_date_auto=False)
    update = termine_bei_bestellt(bestand, utc(2026, 10, 19, 14, 0))
    # Der Liefertermin folgt dem gueltigen Versanddatum.
    assert update == {"delivery_date": utc(2026, 12, 18)}


def test_bestellt_laesst_einen_liefertermin_von_hand_stehen(zeitzone):
    bestand = _bestand(items=POSITIONEN, delivery_date=datetime(2026, 12, 23),
                       delivery_date_auto=False)
    update = termine_bei_bestellt(bestand, utc(2026, 10, 19, 14, 0))
    assert "delivery_date" not in update
    assert update["shipping_date"] == utc(2026, 11, 30)


def test_bestellt_ohne_lieferzeit_laesst_alles_stehen(zeitzone):
    bestand = {"shipping_date": None, "delivery_date": None, "delivery_week": 51,
               "delivery_year": 2026, "shipping_date_auto": True, "delivery_date_auto": True,
               "items": [{}]}
    assert termine_bei_bestellt(bestand, utc(2026, 10, 19, 14, 0)) == {}


def test_bestellt_ohne_kennzeichen_aendert_nichts(zeitzone):
    bestand = {"shipping_date": datetime(2026, 11, 23), "items": POSITIONEN}
    assert termine_bei_bestellt(bestand, utc(2026, 10, 19, 14, 0)) == {}


# ------------------------------------------------------- KW-Verschiebung

def test_kw_verschiebung_zieht_das_versanddatum_mit():
    update = termine_bei_kw_verschiebung(_bestand(), 50, 2026)
    assert update == {
        "shipping_date": utc(2026, 12, 7), "shipping_date_auto": False,
        "delivery_week": 50, "delivery_year": 2026,
        "delivery_date": utc(2026, 12, 18),
    }


def test_kw_verschiebung_laesst_einen_liefertermin_von_hand_stehen():
    update = termine_bei_kw_verschiebung(_bestand(delivery_date_auto=False), 50, 2026)
    assert "delivery_date" not in update
    assert update["shipping_date"] == utc(2026, 12, 7)
    assert update["shipping_date_auto"] is False
    # Altbestand ohne Kennzeichen gilt als von Hand
    assert "delivery_date" not in termine_bei_kw_verschiebung({}, 50, 2026)


def test_kw_verschiebung_ueber_den_jahreswechsel():
    update = termine_bei_kw_verschiebung(_bestand(), 53, 2026)
    assert update["shipping_date"] == utc(2026, 12, 28)
    assert (update["delivery_week"], update["delivery_year"]) == (53, 2026)
    assert update["delivery_date"] == utc(2027, 1, 8)
    assert kw_aus_datum(update["shipping_date"]) == (53, 2026)
    update = termine_bei_kw_verschiebung(_bestand(), 1, 2027)
    assert update["shipping_date"] == utc(2027, 1, 4)


@pytest.mark.parametrize("kw, jahr", [(53, 2027), (0, 2026), (54, 2026)])
def test_kw_verschiebung_auf_eine_woche_die_es_nicht_gibt(kw, jahr):
    with pytest.raises(ValueError):
        termine_bei_kw_verschiebung(_bestand(), kw, jahr)


# ------------------------------------------------ Spiegel zum Frontend

def test_liefertermin_gespiegelt_im_frontend():
    """`frontend/src/utils/liefertermine.js` schlaegt beim Aendern des
    Versanddatums denselben Liefertermin vor, den der Server setzt."""
    from _node import js_aufrufen

    tage = [date(2025, 12, 1) + timedelta(days=i) for i in range(800)]
    faelle = [[t.isoformat()] for t in tage] + [[f"{tage[5].isoformat()}T00:00:00"]]
    erwartet = [liefertermin(t).isoformat() for t in tage] + [liefertermin(tage[5]).isoformat()]
    assert js_aufrufen("utils/liefertermine.js", "liefertermin", faelle) == erwartet
    # Unlesbares gibt auf beiden Seiten nichts
    assert js_aufrufen("utils/liefertermine.js", "liefertermin",
                       [[""], ["irgendwann"], ["2026-02-30"], [None]]) == [None] * 4
    assert liefertermin("irgendwann") is None
