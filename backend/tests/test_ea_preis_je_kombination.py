"""
Einkaufsanfrage mit Preiszeilen je Material x Druck x Menge (Preis je
Kombination, Schritt B, CLAUDE.md 5.4).

Die Zeilen baut der Browser (`shared/preiszeilenErzeugen.preiszeilenDerPosition`)
- hier ueber Node aus der echten Datei, damit Server und Oberflaeche an
denselben Zeilen geprueft werden. Geprueft wird:

* Speichern: Zeilen mit ``key_version`` 2, Optik, Druck, ``is_offered`` und
  ohne Menge bleiben ueber GET -> PUT -> GET erhalten;
* ``convert-to-quote``: fehlende Angabe an einer angebotenen Zeile -> 400 mit
  Material, Druck und Menge; eine nicht angebotene Zeile ohne Preis geht durch
  und steht mit ``is_offered: false`` im Angebot; keine Zeile angeboten -> 400;
  eine Kombination ohne gespeicherte Zeile -> 400;
* Angebots-Detailseite und Angebots-PDF antworten mit solchen Zeilen (200).

Kein send-email, kein Make-Webhook (die Transportkalkulation laeuft ohne
``MAKE_TRANSPORT_WEBHOOK_URL`` ins Leere).
"""
import copy

import pytest

from _node import js_aufrufen
from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung

ERZEUGEN = "components/shared/preiszeilenErzeugen.js"

ALTERNATIVEN = {
    "material_alternatives": [{"material": "hdpe", "material_thickness": 30}],
    "print_alternatives": [{"print_sides": "two_sided", "color_count": "4"}],
}


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_EaPreisJeKombination")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def lieferant(daten):
    return daten.lieferant()


def _erzeugen(position, bestand=None):
    return js_aufrufen(ERZEUGEN, "preiszeilenDerPosition", [[position, bestand or []]])[0]


def _bepreisen(zeilen, lieferant):
    return [{**z, "purchase_price_per_1000": 50.0 + i, "supplier_id": lieferant["id"],
             "supplier_name": lieferant["name"], "delivery_time_min": 3, "delivery_time_max": 4}
            for i, z in enumerate(zeilen)]


def _anfrage(daten, **felder):
    werte = {"material": "ldpe", "material_thickness": 50, "print_sides": "one_sided",
             "color_count": "2", "quantity": 10000,
             "staffed_prices": [{"quantity": 10000}, {"quantity": 20000}], **ALTERNATIVEN}
    werte.update(felder)
    return daten.einkaufsanfrage(positionen=[daten.position(daten.artikel(), **werte)])


def _speichern(daten, ea_id, zeilen):
    ea = daten.lesen(f"/api/purchase-inquiries/{ea_id}")
    items = copy.deepcopy(ea["items"])
    items[0]["variants"] = zeilen
    r = daten.s.put(f"{BASE_URL}/api/purchase-inquiries/{ea_id}", json={"items": items}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return daten.lesen(f"/api/purchase-inquiries/{ea_id}")["items"][0]


def _umwandeln(daten, ea_id):
    r = daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea_id}/convert-to-quote", timeout=TIMEOUT)
    if r.status_code == 200:
        daten.merken(f"/api/sales-quotes/{r.json()['quote_id']}")
    return r


IDENTITAET = ("material", "material_thickness", "print_sides", "color_count", "print_motif",
              "material_look", "quantity", "key_version", "is_offered")


def _identitaeten(zeilen):
    return [tuple(z.get(f) for f in IDENTITAET) for z in zeilen]


def test_zeilen_mit_druck_bleiben_ueber_get_put_get(daten, lieferant):
    ea = _anfrage(daten)
    position = daten.lesen(f"/api/purchase-inquiries/{ea['id']}")["items"][0]
    zeilen = _bepreisen(_erzeugen(position), lieferant)
    assert len(zeilen) == 8 and {z["key_version"] for z in zeilen} == {2}
    gespeichert = _speichern(daten, ea["id"], zeilen)
    assert _identitaeten(gespeichert["variants"]) == _identitaeten(zeilen)
    assert {(z["print_sides"], z["color_count"]) for z in gespeichert["variants"]} == {
        ("one_sided", "2"), ("two_sided", "4")}
    # noch einmal speichern, was GET geliefert hat: unveraendert
    zweimal = _speichern(daten, ea["id"], gespeichert["variants"])
    assert _identitaeten(zweimal["variants"]) == _identitaeten(zeilen)
    # und der Abgleich im Browser erkennt sie alle wieder (EK bleibt)
    wieder = _erzeugen(zweimal, zweimal["variants"])
    assert [z["purchase_price_per_1000"] for z in wieder] == [z["purchase_price_per_1000"] for z in zeilen]


def test_fehlende_angabe_an_angebotener_zeile_gibt_400(daten, lieferant):
    ea = _anfrage(daten)
    position = daten.lesen(f"/api/purchase-inquiries/{ea['id']}")["items"][0]
    zeilen = _bepreisen(_erzeugen(position), lieferant)
    ziel = next(i for i, z in enumerate(zeilen)
                if z["material"] == "hdpe" and z["print_sides"] == "two_sided" and z["quantity"] == 20000)
    zeilen[ziel]["purchase_price_per_1000"] = None
    _speichern(daten, ea["id"], zeilen)
    r = _umwandeln(daten, ea["id"])
    assert r.status_code == 400, r.text
    detail = r.json()["detail"]
    assert "Pflichtfelder fehlen" in detail
    assert "hdpe 30 µ, Druck two_sided / 4 Farben, 20.000 Stk: EK/1.000" in detail, detail


def test_nicht_angebotene_zeile_ohne_preis_geht_ins_angebot(daten, lieferant):
    ea = _anfrage(daten)
    position = daten.lesen(f"/api/purchase-inquiries/{ea['id']}")["items"][0]
    zeilen = _bepreisen(_erzeugen(position), lieferant)
    for z in zeilen:
        if z["material"] == "hdpe" and z["print_sides"] == "two_sided":
            z.update(is_offered=False, purchase_price_per_1000=None, supplier_id=None,
                     supplier_name=None, delivery_time_min=None, delivery_time_max=None)
    _speichern(daten, ea["id"], zeilen)
    r = _umwandeln(daten, ea["id"])
    assert r.status_code == 200, r.text
    angebot = daten.lesen(f"/api/sales-quotes/{r.json()['quote_id']}")
    varianten = angebot["items"][0]["variants"]
    assert len(varianten) == 8
    aus = [v for v in varianten if v["is_offered"] is False]
    assert {(v["material"], v["print_sides"]) for v in aus} == {("hdpe", "two_sided")}
    assert all(v["key_version"] == 2 for v in varianten)
    pdf = daten.s.get(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/pdf", timeout=60)
    assert pdf.status_code == 200, pdf.text[:300]
    assert pdf.content[:5] == b"%PDF-"


def test_keine_zeile_angeboten_gibt_400(daten, lieferant):
    ea = _anfrage(daten)
    position = daten.lesen(f"/api/purchase-inquiries/{ea['id']}")["items"][0]
    zeilen = [{**z, "is_offered": False} for z in _bepreisen(_erzeugen(position), lieferant)]
    _speichern(daten, ea["id"], zeilen)
    r = _umwandeln(daten, ea["id"])
    assert r.status_code == 400, r.text
    assert "keine Zeile angeboten" in r.json()["detail"]


def test_kombination_ohne_gespeicherte_zeile_gibt_400(daten, lieferant):
    """Die Druck-Alternative kam nach dem Speichern dazu - der Server laesst
    sie nicht ungeprueft durch."""
    ea = _anfrage(daten, print_alternatives=[])
    position = daten.lesen(f"/api/purchase-inquiries/{ea['id']}")["items"][0]
    _speichern(daten, ea["id"], _bepreisen(_erzeugen(position), lieferant))
    stand = daten.lesen(f"/api/purchase-inquiries/{ea['id']}")
    items = copy.deepcopy(stand["items"])
    items[0]["print_alternatives"] = ALTERNATIVEN["print_alternatives"]
    r = daten.s.put(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}", json={"items": items}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    r = _umwandeln(daten, ea["id"])
    assert r.status_code == 400, r.text
    assert "Druck two_sided / 4 Farben: keine Preiszeile" in r.json()["detail"]


def test_ohne_menge_zeilen_bleiben_und_das_angebot_antwortet(daten, lieferant):
    ea = _anfrage(daten, quantity=0, staffed_prices=[], print_alternatives=[])
    position = daten.lesen(f"/api/purchase-inquiries/{ea['id']}")["items"][0]
    zeilen = _bepreisen(_erzeugen(position), lieferant)
    assert [(z["material"], z["quantity"]) for z in zeilen] == [("ldpe", None), ("hdpe", None)]
    gespeichert = _speichern(daten, ea["id"], zeilen)
    assert [z["quantity"] for z in gespeichert["variants"]] == [None, None]
    r = _umwandeln(daten, ea["id"])
    assert r.status_code == 200, r.text
    angebot = daten.lesen(f"/api/sales-quotes/{r.json()['quote_id']}")
    assert [v["quantity"] for v in angebot["items"][0]["variants"]] == [None, None]
    pdf = daten.s.get(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/pdf", timeout=60)
    assert pdf.status_code == 200, pdf.text[:300]
