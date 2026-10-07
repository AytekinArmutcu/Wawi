"""
Die 7-stellige Artikelnummer lässt sich im Produktstamm ändern - nie doppelt.

`PUT /articles/{id}/variants/{variant_id}/number` (seit 2026-10-07):
  * genau 7 Ziffern, sonst 422,
  * eine Nummer, die ein anderer Artikel trägt, gibt 409 und ändert nichts,
  * offene Angebote übernehmen die neue Nummer, ein freigegebenes behält die
    alte (so wurde es dem Kunden bestätigt),
  * das Produktformular (`PUT /articles`) und `add-variant` kommen an der
    Prüfung nicht vorbei.

**Es wird nie `send-email` aufgerufen.**
"""
import secrets

import pytest
import requests

from tests._testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    try:
        s = sitzung()
    except requests.RequestException as exc:
        pytest.skip(f"Backend nicht erreichbar: {exc}")
    d = Testdaten(s, "TEST_Artikelnummer")
    yield d
    d.aufraeumen()


def _freie_nummer():
    return "9" + "".join(str(secrets.randbelow(10)) for _ in range(6))


def _umbenennen(daten, produkt_id, variant_id, nummer):
    return daten.s.put(
        f"{BASE_URL}/api/articles/{produkt_id}/variants/{variant_id}/number",
        json={"article_number_7": nummer}, timeout=TIMEOUT)


def _variante(daten, produkt_id):
    varianten = daten.lesen(f"/api/articles/{produkt_id}")["variants"]
    assert len(varianten) == 1
    return varianten[0]


def test_nummer_aendern_zieht_offene_angebote_nach(daten):
    produkt = daten.artikel()
    kunde = daten.kunde()
    offen = daten.angebot(kunde=kunde, positionen=[daten.position(produkt)])
    bestaetigt = daten.angebot(kunde=kunde, positionen=[daten.position(produkt)])
    daten.freigeben(bestaetigt["id"])
    variante = _variante(daten, produkt["id"])
    alt = variante["article_number_7"]
    neu = _freie_nummer()

    r = _umbenennen(daten, produkt["id"], variante["id"], neu)
    assert r.status_code == 200, r.text
    assert r.json()["vorher"] == alt
    assert r.json()["nachgezogen"]["sales_quotes"] == 1

    nachher = _variante(daten, produkt["id"])
    assert nachher["article_number_7"] == neu
    # Der automatisch vergebene Name ist die Nummer und geht mit.
    assert nachher["name"] == neu
    assert daten.lesen(f"/api/sales-quotes/{offen['id']}")["items"][0]["variant_number"] == neu
    assert daten.lesen(f"/api/sales-quotes/{bestaetigt['id']}")["items"][0]["variant_number"] == alt


def test_vergebene_nummer_gibt_409(daten):
    erstes = daten.artikel()
    zweites = daten.artikel()
    daten.angebot(positionen=[daten.position(erstes), daten.position(zweites, position_number=2)])
    a = _variante(daten, erstes["id"])
    b = _variante(daten, zweites["id"])

    r = _umbenennen(daten, zweites["id"], b["id"], a["article_number_7"])
    assert r.status_code == 409, r.text
    assert erstes["name"] in r.json()["detail"]
    assert _variante(daten, zweites["id"])["article_number_7"] == b["article_number_7"]


@pytest.mark.parametrize("nummer", ["12345", "12345678", "12a4567", " ", "١٢٣٤٥٦٧"])
def test_nur_sieben_ziffern(daten, nummer):
    produkt = daten.artikel()
    daten.angebot(positionen=[daten.position(produkt)])
    v = _variante(daten, produkt["id"])
    assert _umbenennen(daten, produkt["id"], v["id"], nummer).status_code == 422
    assert _variante(daten, produkt["id"])["article_number_7"] == v["article_number_7"]


def test_produktformular_aendert_die_nummer_nicht(daten):
    produkt = daten.artikel()
    daten.angebot(positionen=[daten.position(produkt)])
    gelesen = daten.lesen(f"/api/articles/{produkt['id']}")
    alt = gelesen["variants"][0]["article_number_7"]
    gelesen["variants"][0]["article_number_7"] = _freie_nummer()
    r = daten.s.put(f"{BASE_URL}/api/articles/{produkt['id']}", json=gelesen, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert _variante(daten, produkt["id"])["article_number_7"] == alt


def test_neuer_artikel_mit_vergebener_nummer(daten):
    erstes = daten.artikel()
    daten.angebot(positionen=[daten.position(erstes)])
    belegt = _variante(daten, erstes["id"])["article_number_7"]
    zweites = daten.artikel()

    r = daten.s.post(f"{BASE_URL}/api/articles/{zweites['id']}/add-variant",
                     json={"article_number_7": belegt, "width": 333, "length": 444},
                     timeout=TIMEOUT)
    assert r.status_code == 409, r.text
    r = daten.s.post(f"{BASE_URL}/api/articles/{zweites['id']}/add-variant",
                     json={"article_number_7": "abc", "width": 333, "length": 444},
                     timeout=TIMEOUT)
    assert r.status_code == 422, r.text
    assert (daten.lesen(f"/api/articles/{zweites['id']}").get("variants") or []) == []


def test_unbekannter_artikel(daten):
    produkt = daten.artikel()
    assert _umbenennen(daten, produkt["id"], "gibt-es-nicht", _freie_nummer()).status_code == 404
    assert _umbenennen(daten, "gibt-es-nicht", "x", _freie_nummer()).status_code == 404
