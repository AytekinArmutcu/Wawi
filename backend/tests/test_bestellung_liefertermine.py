"""Versanddatum und Liefertermin der Bestellung - der Weg durch die API.

`convert-to-purchase-order` setzt beide aus der laengsten Gesamt-Lieferzeit
der Positionen, `PUT /purchase-orders/{id}` erkennt eine Aenderung von Hand,
und "Bestellt" rechnet nur die noch automatischen Felder neu (CLAUDE.md §5.5f).
Eine KW-Verschiebung (Wareneingang, Produktionsplan) zieht das Versanddatum mit.
Einkaufsanfrage -> Bestellung (nur aufs eigene Lager) rechnet wie das Angebot,
mit der Lieferzeit des Lieferanten aus dem Stamm.
Die genaue Uhrzeitregel steht in `test_liefertermine.py`; hier wird nur grob
geprueft: der Versand ist ein Montag, N Wochen nach dem Montag dieser oder
der naechsten Woche.

Jeder Test bringt seine Daten mit (§8). Bestellte Bestellungen raeumt
`Testdaten.aufraeumen` samt AB ueber die Datenbank ab
(`bestellungen_direkt_entfernen`, braucht `MONGO_URL`/`DB_NAME`).
"""
import os
import sys
from datetime import date, datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung  # noqa: E402
from utils.kalenderwoche import liefer_kw  # noqa: E402

MARKE = "TEST_Liefertermine"


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), MARKE)
    yield d
    d.aufraeumen()


# ---------------------------------------------------------------- Helfer

def _datum(wert):
    return date.fromisoformat(str(wert)[:10]) if wert else None


def _heute():
    return datetime.now(timezone.utc).date()


def _pruefe_automatik(bestellung, wochen, vorher):
    """Versand = Montag, `wochen` Wochen nach dem Montag dieser oder der
    naechsten Woche; Liefertermin = Freitag der Folgewoche; KW folgt."""
    versand = _datum(bestellung["shipping_date"])
    assert versand is not None, bestellung
    assert versand.weekday() == 0, versand
    basis = vorher - timedelta(days=vorher.weekday())
    assert versand - basis in (timedelta(weeks=wochen), timedelta(weeks=wochen + 1)), \
        (versand, basis, wochen)
    termin = _datum(bestellung["delivery_date"])
    assert termin == versand + timedelta(days=11) and termin.weekday() == 4, (versand, termin)
    jahr, kw, _ = versand.isocalendar()
    assert (bestellung["delivery_week"], bestellung["delivery_year"]) == (kw, jahr)
    assert bestellung["shipping_date_auto"] is True
    assert bestellung["delivery_date_auto"] is True


def _bestellung_mit_lieferzeit(d, lieferzeiten=((3, 4),), lieferant_zeit=(1, 2)):
    """Freigegebenes Angebot -> Bestellentwurf, ein Lieferant fuer alle
    Positionen. Je Eintrag in `lieferzeiten` eine Position mit
    `delivery_time_min/max`; der Lieferant traegt `lieferant_zeit`."""
    felder = {}
    if lieferant_zeit:
        felder = {"delivery_time_min": lieferant_zeit[0], "delivery_time_max": lieferant_zeit[1]}
    lieferant = d.lieferant(**felder)
    positionen = []
    for nr, zeit in enumerate(lieferzeiten, start=1):
        zusatz = {}
        if zeit:
            zusatz = {"delivery_time_min": zeit[0], "delivery_time_max": zeit[1]}
        positionen.append(d.position(
            d.artikel(), position_number=nr, purchase_price_per_1000=80.0,
            supplier_id=lieferant["id"], supplier_name=lieferant["name"], **zusatz))
    angebot = d.angebot(positionen=positionen)
    d.freigeben(angebot["id"])
    vorher = _heute()
    return d.bestellen(angebot["id"]), vorher


def _put(d, bestellung, **felder):
    r = d.s.put(f"{BASE_URL}/api/purchase-orders/{bestellung['id']}", json=felder, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _speichern(d, bestellung, shipping_date, delivery_date):
    """Wie die Detailseite speichert: beide Termine immer mit."""
    return _put(d, bestellung, shipping_date=shipping_date, delivery_date=delivery_date)


def _datenbank():
    url = os.environ.get("MONGO_URL")
    if not url:
        pytest.skip("MONGO_URL fehlt - Bestellung laesst sich nicht vordatieren")
    from pymongo import MongoClient

    client = MongoClient(url, serverSelectionTimeoutMS=3000)
    return client, client[os.environ.get("DB_NAME", "business_central")]


def _direkt_setzen(bestellung, **felder):
    """Termine an der Bestellung direkt setzen, ohne die Kennzeichen anzufassen -
    so wird sichtbar, ob "Bestellt" neu rechnet."""
    client, db = _datenbank()
    try:
        db.purchase_orders.update_one({"id": bestellung["id"]}, {"$set": felder})
    finally:
        client.close()


ALT = {"shipping_date": datetime(2020, 1, 6), "delivery_date": datetime(2020, 1, 17),
       "delivery_week": 2, "delivery_year": 2020}


# ------------------------------------------------------- (a) Anlegen

def test_anlegen_rechnet_versand_und_liefertermin(daten):
    # Position: 3-4 Wochen, Lieferant 1-2 Wochen -> 4 + 2 = 6
    bestellung, vorher = _bestellung_mit_lieferzeit(daten)
    _pruefe_automatik(bestellung, 6, vorher)


def test_laengste_lieferzeit_gewinnt(daten):
    # 4 + 2 = 6 und 7 + 2 = 9 Wochen; eine Position ohne eigene Zeit hat nur
    # die des Lieferanten (2)
    bestellung, vorher = _bestellung_mit_lieferzeit(daten, lieferzeiten=((3, 4), (5, 7), None))
    assert len(bestellung["items"]) == 3
    _pruefe_automatik(bestellung, 9, vorher)


def test_je_bestellung_die_eigene_lieferzeit(daten):
    """Zwei Lieferanten -> zwei Bestellungen, jede mit ihrer laengsten Zeit."""
    schnell = daten.lieferant()
    langsam = daten.lieferant(delivery_time_min=1, delivery_time_max=2)
    positionen = [
        daten.position(daten.artikel(), position_number=1, purchase_price_per_1000=80.0,
                       supplier_id=schnell["id"], supplier_name=schnell["name"],
                       delivery_time_min=2, delivery_time_max=4),
        daten.position(daten.artikel(), position_number=2, purchase_price_per_1000=80.0,
                       supplier_id=langsam["id"], supplier_name=langsam["name"],
                       delivery_time_min=3, delivery_time_max=5),
    ]
    angebot = daten.angebot(positionen=positionen)
    daten.freigeben(angebot["id"])
    vorher = _heute()
    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/convert-to-purchase-order",
                     timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    bestellungen = {}
    for eintrag in r.json()["orders"]:
        daten.merken(f"/api/purchase-orders/{eintrag['order_id']}")
        b = daten.lesen(f"/api/purchase-orders/{eintrag['order_id']}")
        bestellungen[b["supplier_id"]] = b
    _pruefe_automatik(bestellungen[schnell["id"]], 4, vorher)
    _pruefe_automatik(bestellungen[langsam["id"]], 7, vorher)


def test_freigegebene_variante_bestimmt_die_lieferzeit(daten):
    """Die Freigabe waehlt die Staffel 25.000 - deren Variante liefert in 8
    Wochen, die Basisvariante (auf Positionsebene gespiegelt) in 4."""
    lieferant = daten.lieferant()
    varianten = Testdaten.varianten(lieferant, mengen=(10000, 25000), ek=(90.0, 80.0))
    varianten[1]["delivery_time_max"] = 8
    angebot = daten.angebot(positionen=[daten.position(
        daten.artikel(), quantity=10000, supplier_id=lieferant["id"],
        supplier_name=lieferant["name"], purchase_price_per_1000=90.0, variants=varianten)])
    gelesen = daten.lesen(f"/api/sales-quotes/{angebot['id']}")
    for item in gelesen["items"]:
        item["approved"] = True
        item["selected_quantity"] = 25000
    r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", json=gelesen, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/approve", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    vorher = _heute()
    bestellung = daten.bestellen(angebot["id"])
    assert bestellung["items"][0]["quantity"] == 25000
    _pruefe_automatik(bestellung, 8, vorher)


# ----------------------------------------- (b) Versanddatum von Hand

def test_versanddatum_von_hand_liefertermin_und_kw_folgen(daten):
    bestellung, _ = _bestellung_mit_lieferzeit(daten)
    neu = _datum(bestellung["shipping_date"]) + timedelta(days=9)  # ein Mittwoch
    ergebnis = _speichern(daten, bestellung, neu.isoformat(), bestellung["delivery_date"])
    assert _datum(ergebnis["shipping_date"]) == neu
    assert ergebnis["shipping_date_auto"] is False
    # Der Liefertermin ist noch automatisch und folgt: Freitag der Folgewoche
    assert ergebnis["delivery_date_auto"] is True
    assert _datum(ergebnis["delivery_date"]) == neu - timedelta(days=neu.weekday()) + timedelta(days=11)
    jahr, kw, _ = neu.isocalendar()
    assert (ergebnis["delivery_week"], ergebnis["delivery_year"]) == (kw, jahr)


def test_unveraendert_speichern_laesst_die_automatik_an(daten):
    bestellung, _ = _bestellung_mit_lieferzeit(daten)
    ergebnis = _speichern(daten, bestellung, bestellung["shipping_date"], bestellung["delivery_date"])
    assert ergebnis["shipping_date_auto"] is True
    assert ergebnis["delivery_date_auto"] is True
    assert _datum(ergebnis["shipping_date"]) == _datum(bestellung["shipping_date"])
    assert _datum(ergebnis["delivery_date"]) == _datum(bestellung["delivery_date"])


def test_kennzeichen_kommen_nicht_vom_client(daten):
    bestellung, _ = _bestellung_mit_lieferzeit(daten)
    ergebnis = _put(daten, bestellung, shipping_date_auto=False, delivery_date_auto=False,
                    notes="nur eine Notiz")
    assert ergebnis["shipping_date_auto"] is True
    assert ergebnis["delivery_date_auto"] is True


def test_vorschlag_der_detailseite_laesst_den_liefertermin_automatisch(daten):
    bestellung, _ = _bestellung_mit_lieferzeit(daten)
    neu = _datum(bestellung["shipping_date"]) + timedelta(weeks=1)
    vorschlag = neu + timedelta(days=11)
    ergebnis = _speichern(daten, bestellung, neu.isoformat(), vorschlag.isoformat())
    assert ergebnis["shipping_date_auto"] is False
    assert ergebnis["delivery_date_auto"] is True
    assert _datum(ergebnis["delivery_date"]) == vorschlag


# ----------------------------------------- (c) Liefertermin von Hand

def test_liefertermin_von_hand_bleibt_stehen(daten):
    bestellung, _ = _bestellung_mit_lieferzeit(daten)
    versand = _datum(bestellung["shipping_date"])
    eigener = versand + timedelta(days=16)
    ergebnis = _speichern(daten, bestellung, bestellung["shipping_date"], eigener.isoformat())
    assert ergebnis["delivery_date_auto"] is False
    assert ergebnis["shipping_date_auto"] is True
    assert _datum(ergebnis["delivery_date"]) == eigener

    # Ein spaeteres Versanddatum zieht ihn nicht mehr mit
    spaeter = versand + timedelta(weeks=2)
    ergebnis = _speichern(daten, bestellung, spaeter.isoformat(), ergebnis["delivery_date"])
    assert _datum(ergebnis["shipping_date"]) == spaeter
    assert ergebnis["shipping_date_auto"] is False
    assert _datum(ergebnis["delivery_date"]) == eigener
    assert ergebnis["delivery_date_auto"] is False


# ------------------------------------------------------- (d) Bestellt

def test_bestellt_rechnet_automatische_termine_neu(daten):
    bestellung, _ = _bestellung_mit_lieferzeit(daten)
    _direkt_setzen(bestellung, **ALT)
    vorher = _heute()
    ergebnis = _put(daten, bestellung, status="ordered")
    assert ergebnis["status"] == "ordered"
    _pruefe_automatik(ergebnis, 6, vorher)

    # Ein weiteres Speichern der bestellten Bestellung schickt "ordered"
    # unveraendert mit - das verschiebt nichts mehr.
    _direkt_setzen(bestellung, **ALT)
    ergebnis = _put(daten, bestellung, status="ordered", notes="nachgetragen")
    assert _datum(ergebnis["shipping_date"]) == date(2020, 1, 6)
    assert _datum(ergebnis["delivery_date"]) == date(2020, 1, 17)


def test_bestellt_laesst_ein_versanddatum_von_hand_stehen(daten):
    bestellung, _ = _bestellung_mit_lieferzeit(daten)
    eigenes = _datum(bestellung["shipping_date"]) + timedelta(weeks=3)
    _speichern(daten, bestellung, eigenes.isoformat(), bestellung["delivery_date"])
    # Liefertermin vordatieren, Kennzeichen bleibt automatisch
    _direkt_setzen(bestellung, delivery_date=datetime(2020, 1, 17))
    ergebnis = _put(daten, bestellung, status="ordered")
    assert _datum(ergebnis["shipping_date"]) == eigenes
    assert ergebnis["shipping_date_auto"] is False
    jahr, kw, _ = eigenes.isocalendar()
    assert (ergebnis["delivery_week"], ergebnis["delivery_year"]) == (kw, jahr)
    # Der automatische Liefertermin folgt dem gueltigen Versanddatum
    assert _datum(ergebnis["delivery_date"]) == eigenes + timedelta(days=11)
    assert ergebnis["delivery_date_auto"] is True


def test_bestellt_laesst_einen_liefertermin_von_hand_stehen(daten):
    bestellung, _ = _bestellung_mit_lieferzeit(daten)
    eigener = _datum(bestellung["delivery_date"]) + timedelta(days=5)
    _speichern(daten, bestellung, bestellung["shipping_date"], eigener.isoformat())
    _direkt_setzen(bestellung, shipping_date=ALT["shipping_date"],
                   delivery_week=ALT["delivery_week"], delivery_year=ALT["delivery_year"])
    vorher = _heute()
    ergebnis = _put(daten, bestellung, status="ordered")
    versand = _datum(ergebnis["shipping_date"])
    basis = vorher - timedelta(days=vorher.weekday())
    assert versand - basis in (timedelta(weeks=6), timedelta(weeks=7))
    assert ergebnis["shipping_date_auto"] is True
    assert _datum(ergebnis["delivery_date"]) == eigener
    assert ergebnis["delivery_date_auto"] is False


# ------------------------------------------------ (e) ohne Lieferzeit

def test_ohne_lieferzeit_gilt_die_wunsch_kw_des_laufzettels(daten):
    lieferant = daten.lieferant()
    kunde = daten.kunde()
    angebot = daten.angebot(kunde=kunde, positionen=[daten.position(
        daten.artikel(), purchase_price_per_1000=80.0,
        supplier_id=lieferant["id"], supplier_name=lieferant["name"])])
    daten.freigeben(angebot["id"])
    daten._anlegen("/api/running-sheets", {
        "quote_id": angebot["id"], "customer_name": kunde["company"],
        "calendar_week_request": 51})
    bestellung = daten.bestellen(angebot["id"])
    assert bestellung.get("shipping_date") is None
    assert bestellung.get("delivery_date") is None
    assert bestellung["delivery_week"] == 51
    assert bestellung["delivery_year"] == datetime.now(timezone.utc).year
    # Ohne Lieferzeit ist nichts von Hand gesetzt - die Automatik steht
    assert bestellung["shipping_date_auto"] is True
    assert bestellung["delivery_date_auto"] is True

    # "Bestellt" findet ebenfalls keine Lieferzeit und laesst alles stehen
    ergebnis = _put(daten, bestellung, status="ordered")
    assert ergebnis.get("shipping_date") is None
    assert ergebnis.get("delivery_date") is None
    assert ergebnis["delivery_week"] == 51


def test_ohne_lieferzeit_und_ohne_laufzettel_bleibt_alles_leer(daten):
    bestellung, _ = _bestellung_mit_lieferzeit(daten, lieferzeiten=(None,), lieferant_zeit=None)
    assert bestellung.get("shipping_date") is None
    assert bestellung.get("delivery_date") is None
    assert bestellung.get("delivery_week") is None


# ------------------------------------------------- (f) KW-Verschiebung

def _spaeter(bestellung, wochen):
    """(KW, Jahr, Montag) `wochen` Wochen nach dem Versanddatum."""
    neu = _datum(bestellung["shipping_date"]) + timedelta(weeks=wochen)
    jahr, kw, _ = neu.isocalendar()
    return kw, jahr, neu - timedelta(days=neu.weekday())


def _verschieben(d, bestellung, kw, jahr):
    return d.s.put(f"{BASE_URL}/api/warehouse/incoming/shift-item", timeout=TIMEOUT, json={
        "order_id": bestellung["id"], "new_week": kw, "new_year": jahr, "reason": "Test"})


def _plan_speichern(d, eintrag_id, **felder):
    """Wie `ProductionPlanPage.saveEdit`: das ganze Formular."""
    formular = {"is_repeat_order": False, "anonymous_labels": False, "total_delivered": 0}
    formular.update(felder)
    return d.s.put(f"{BASE_URL}/api/production-plan/{eintrag_id}", json=formular, timeout=TIMEOUT)


def _im_plan(d, bestellung, kw, jahr):
    r = d.s.get(f"{BASE_URL}/api/production-plan", params={"week": kw, "year": jahr},
                timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return any(e.get("order_number") == bestellung["order_number"] for e in r.json())


def test_shift_item_zieht_das_versanddatum_mit(daten):
    bestellung, _ = _bestellung_mit_lieferzeit(daten)
    kw, jahr, montag = _spaeter(bestellung, 2)
    r = _verschieben(daten, bestellung, kw, jahr)
    assert r.status_code == 200, r.text
    assert "Verschoben von KW" in r.json()["message"]
    b = daten.lesen(f"/api/purchase-orders/{bestellung['id']}")
    assert _datum(b["shipping_date"]) == montag
    assert b["shipping_date_auto"] is False
    assert (b["delivery_week"], b["delivery_year"]) == (kw, jahr)
    # Der automatische Liefertermin folgt
    assert _datum(b["delivery_date"]) == montag + timedelta(days=11)
    assert b["delivery_date_auto"] is True
    assert liefer_kw(b) == (kw, jahr)
    # Seit 2026-11-25 intern - `notes` steht auf Bestell-PDF und -Mail.
    assert "Verschoben von KW" in b["internal_notes"]
    assert "Verschoben von KW" not in (b.get("notes") or "")


def test_shift_item_laesst_einen_liefertermin_von_hand_stehen(daten):
    bestellung, _ = _bestellung_mit_lieferzeit(daten)
    eigener = _datum(bestellung["delivery_date"]) + timedelta(days=3)
    _speichern(daten, bestellung, bestellung["shipping_date"], eigener.isoformat())
    kw, jahr, montag = _spaeter(bestellung, 3)
    r = _verschieben(daten, bestellung, kw, jahr)
    assert r.status_code == 200, r.text
    b = daten.lesen(f"/api/purchase-orders/{bestellung['id']}")
    assert _datum(b["shipping_date"]) == montag
    assert b["shipping_date_auto"] is False
    assert _datum(b["delivery_date"]) == eigener
    assert b["delivery_date_auto"] is False


def test_shift_item_auf_eine_woche_die_es_nicht_gibt(daten):
    bestellung, _ = _bestellung_mit_lieferzeit(daten)
    r = _verschieben(daten, bestellung, 53, 2027)
    assert r.status_code == 422, r.text
    b = daten.lesen(f"/api/purchase-orders/{bestellung['id']}")
    assert b["shipping_date_auto"] is True
    assert _datum(b["shipping_date"]) == _datum(bestellung["shipping_date"])


def test_produktionsplan_verschiebung_zieht_das_versanddatum_mit(daten):
    bestellung, _ = _bestellung_mit_lieferzeit(daten)
    bestellung = _put(daten, bestellung, status="ordered")
    alt_kw, alt_jahr = bestellung["delivery_week"], bestellung["delivery_year"]
    eintrag = f"{bestellung['id']}::{bestellung.get('supplier_id') or 'none'}::rest"
    assert _im_plan(daten, bestellung, alt_kw, alt_jahr)

    # Unveraendert gespeichert - die Seite schickt die angezeigte KW mit
    r = _plan_speichern(daten, eintrag, delivery_week=alt_kw, delivery_year=alt_jahr)
    assert r.status_code == 200, r.text
    b = daten.lesen(f"/api/purchase-orders/{bestellung['id']}")
    assert b["shipping_date_auto"] is True
    assert _datum(b["shipping_date"]) == _datum(bestellung["shipping_date"])

    kw, jahr, montag = _spaeter(bestellung, 2)
    r = _plan_speichern(daten, eintrag, delivery_week=kw, delivery_year=jahr)
    assert r.status_code == 200, r.text
    b = daten.lesen(f"/api/purchase-orders/{bestellung['id']}")
    assert _datum(b["shipping_date"]) == montag
    assert b["shipping_date_auto"] is False
    assert (b["delivery_week"], b["delivery_year"]) == (kw, jahr)
    assert _datum(b["delivery_date"]) == montag + timedelta(days=11)
    assert b["delivery_date_auto"] is True
    assert liefer_kw(b) == (kw, jahr)
    # Der Produktionsplan zeigt die Bestellung in der neuen KW, nicht mehr in der alten
    assert _im_plan(daten, bestellung, kw, jahr)
    assert not _im_plan(daten, bestellung, alt_kw, alt_jahr)


def test_produktionsplan_verschiebung_laesst_einen_liefertermin_von_hand_stehen(daten):
    bestellung, _ = _bestellung_mit_lieferzeit(daten)
    eigener = _datum(bestellung["delivery_date"]) + timedelta(days=3)
    _speichern(daten, bestellung, bestellung["shipping_date"], eigener.isoformat())
    kw, jahr, montag = _spaeter(bestellung, 1)
    if jahr != bestellung["delivery_year"]:
        pytest.skip("Die Woche liegt im naechsten Jahr - dieser Fall braucht das Jahr")
    # Ohne Jahr: es gilt das bisherige
    r = _plan_speichern(daten, bestellung["id"], delivery_week=kw)
    assert r.status_code == 200, r.text
    b = daten.lesen(f"/api/purchase-orders/{bestellung['id']}")
    assert _datum(b["shipping_date"]) == montag
    assert b["shipping_date_auto"] is False
    assert _datum(b["delivery_date"]) == eigener
    assert b["delivery_date_auto"] is False


def test_produktionsplan_verschiebung_auf_eine_woche_die_es_nicht_gibt(daten):
    bestellung, _ = _bestellung_mit_lieferzeit(daten)
    r = _plan_speichern(daten, bestellung["id"], delivery_week=53, delivery_year=2027)
    assert r.status_code == 422, r.text
    b = daten.lesen(f"/api/purchase-orders/{bestellung['id']}")
    assert b["shipping_date_auto"] is True


# ------------------------------------- (g) Einkaufsanfrage -> Bestellung

@pytest.fixture(scope="module")
def lager(daten):
    r = daten.s.get(f"{BASE_URL}/api/internal-warehouse-stock", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()["warehouse_customer"]


def _ea_bestellen(d, lager, positionen):
    """Einkaufsanfrage aufs eigene Lager -> `convert-to-order`; je Lieferant
    eine Bestellung, nach Lieferant."""
    ea = d.einkaufsanfrage(kunde=lager, positionen=positionen)
    vorher = _heute()
    r = d.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}/convert-to-order",
                 json={}, timeout=TIMEOUT)
    assert r.status_code in (200, 201), r.text
    bestellungen = {}
    for eintrag in r.json()["orders"]:
        d.merken(f"/api/purchase-orders/{eintrag['order_id']}")
        b = d.lesen(f"/api/purchase-orders/{eintrag['order_id']}")
        bestellungen[b["supplier_id"]] = b
    return bestellungen, vorher


def _ea_position(d, lieferant, **felder):
    return d.position(d.artikel(), purchase_price_per_1000=40.0,
                      supplier_id=lieferant["id"], supplier_name=lieferant["name"], **felder)


def test_einkaufsanfrage_rechnet_mit_der_lieferzeit_aus_dem_stamm(daten, lager):
    lieferant = daten.lieferant(delivery_time_min=1, delivery_time_max=2)
    bestellungen, vorher = _ea_bestellen(daten, lager, [
        _ea_position(daten, lieferant, delivery_time_min=3, delivery_time_max=4)])
    bestellung = bestellungen[lieferant["id"]]
    item = bestellung["items"][0]
    # Die Lieferzeit des Lieferanten steht an der Bestellposition
    assert (item["supplier_delivery_time_min"], item["supplier_delivery_time_max"]) == (1, 2)
    # Position 4 + Lieferant 2 Wochen
    _pruefe_automatik(bestellung, 6, vorher)


def test_einkaufsanfrage_je_lieferant_die_eigene_lieferzeit(daten, lager):
    mit_stamm = daten.lieferant(delivery_time_min=1, delivery_time_max=2)
    ohne_stamm = daten.lieferant()
    bestellungen, vorher = _ea_bestellen(daten, lager, [
        _ea_position(daten, mit_stamm, position_number=1, delivery_time_min=3, delivery_time_max=4),
        _ea_position(daten, ohne_stamm, position_number=2, delivery_time_min=2, delivery_time_max=5),
    ])
    _pruefe_automatik(bestellungen[mit_stamm["id"]], 6, vorher)
    _pruefe_automatik(bestellungen[ohne_stamm["id"]], 5, vorher)
    item = bestellungen[ohne_stamm["id"]]["items"][0]
    assert item["supplier_delivery_time_min"] is None
    assert item["supplier_delivery_time_max"] is None


def test_einkaufsanfrage_nimmt_die_bestellte_variante(daten, lager):
    """Bestellt werden 25.000 - deren Variante liefert in 6-8 Wochen, die
    Position selbst sagt 2-3."""
    lieferant = daten.lieferant()
    varianten = Testdaten.varianten(lieferant, mengen=(10000, 25000), ek=(45.0, 40.0))
    varianten[1]["delivery_time_min"], varianten[1]["delivery_time_max"] = 6, 8
    bestellungen, vorher = _ea_bestellen(daten, lager, [_ea_position(
        daten, lieferant, quantity=25000, delivery_time_min=2, delivery_time_max=3,
        variants=varianten)])
    bestellung = bestellungen[lieferant["id"]]
    item = bestellung["items"][0]
    assert (item["delivery_time_min"], item["delivery_time_max"]) == (6, 8)
    assert not item.get("variants")
    _pruefe_automatik(bestellung, 8, vorher)


def test_einkaufsanfrage_ohne_passende_variante_gilt_die_position(daten, lager):
    lieferant = daten.lieferant()
    varianten = Testdaten.varianten(lieferant, mengen=(10000, 25000), ek=(45.0, 40.0))
    bestellungen, vorher = _ea_bestellen(daten, lager, [_ea_position(
        daten, lieferant, quantity=30000, delivery_time_min=2, delivery_time_max=5,
        variants=varianten)])
    bestellung = bestellungen[lieferant["id"]]
    assert (bestellung["items"][0]["delivery_time_min"],
            bestellung["items"][0]["delivery_time_max"]) == (2, 5)
    _pruefe_automatik(bestellung, 5, vorher)


def test_einkaufsanfrage_ohne_lieferzeit_bleibt_leer(daten, lager):
    lieferant = daten.lieferant()
    bestellungen, _ = _ea_bestellen(daten, lager, [_ea_position(daten, lieferant)])
    bestellung = bestellungen[lieferant["id"]]
    assert bestellung.get("shipping_date") is None
    assert bestellung.get("delivery_date") is None
    assert bestellung.get("delivery_week") is None
    assert bestellung["shipping_date_auto"] is True
    assert bestellung["delivery_date_auto"] is True
