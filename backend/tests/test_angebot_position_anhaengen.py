"""
`POST /sales-quotes/{id}/items`: eine Position an ein bestehendes Angebot.

Bis 2026-10-07 schickte „Position hinzufügen" das ganze Angebot per `PUT`
zurück. Dort läuft kein `_auto_link_articles`: eine neue Spezifikation kam
ohne Artikel ins Angebot, und auch später entstand keiner. Dazu überschrieb
der Dialog eine zwischenzeitliche Änderung eines anderen Nutzers.

Geprüft wird:
  * neue Spezifikation -> neuer Artikel am Produkt, verknüpft,
  * bekannte Spezifikation -> derselbe Artikel, kein zweiter,
  * Positionsnummer vom Server, Template-Werte und Summe stimmen,
  * kein Anhängen an ein zusammengeführtes Angebot, kein unbekanntes Produkt,
    kein negativer Preis.

**Es wird nie `send-email` aufgerufen.**
"""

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
    d = Testdaten(s, "TEST_PosAnhaengen")
    yield d
    d.aufraeumen()


def _anhaengen(daten, angebot_id, position):
    return daten.s.post(f"{BASE_URL}/api/sales-quotes/{angebot_id}/items",
                        json=position, timeout=TIMEOUT)


def _varianten(daten, artikel_id):
    return daten.lesen(f"/api/articles/{artikel_id}").get("variants") or []


def test_neue_spezifikation_legt_einen_artikel_an(daten):
    produkt = daten.artikel()
    angebot = daten.angebot(positionen=[daten.position(produkt)])
    vorher = _varianten(daten, produkt["id"])
    assert len(vorher) == 1, "die Direktanlage verknuepft Position 1"

    neu = daten.position(produkt, width=150, length=250, quantity=10000,
                         price_per_1000=80.0, position_number=99,
                         template_values={"verschluss": "zip"})
    r = _anhaengen(daten, angebot["id"], neu)
    assert r.status_code == 200, r.text
    item = r.json()["item"]

    # Die Nummer vergibt der Server, nicht der Aufrufer.
    assert item["position_number"] == 2
    nachher = _varianten(daten, produkt["id"])
    assert len(nachher) == 2, "keine neue Variante fuer die neue Spezifikation"
    assert item["variant_id"] in {v["id"] for v in nachher}
    assert item["variant_number"]

    gelesen = daten.lesen(f"/api/sales-quotes/{angebot['id']}")
    assert [p["position_number"] for p in gelesen["items"]] == [1, 2]
    zweite = gelesen["items"][1]
    assert zweite["template_values"] == {"verschluss": "zip"}
    assert zweite["width"] == 150 and zweite["price_per_1000"] == 80.0
    # 5.000 x 120 €/1.000 + 10.000 x 80 €/1.000
    assert gelesen["subtotal"] == pytest.approx(600 + 800)


def test_bekannte_spezifikation_nimmt_den_artikel(daten):
    produkt = daten.artikel()
    angebot = daten.angebot(positionen=[daten.position(produkt)])
    erste = daten.lesen(f"/api/sales-quotes/{angebot['id']}")["items"][0]

    r = _anhaengen(daten, angebot["id"], daten.position(produkt, quantity=20000))
    assert r.status_code == 200, r.text
    assert r.json()["item"]["variant_id"] == erste["variant_id"]
    assert len(_varianten(daten, produkt["id"])) == 1


def test_zusammengefuehrtes_angebot_nimmt_keine_position(daten):
    kunde = daten.kunde()
    a = daten.angebot(kunde=kunde)
    b = daten.angebot(kunde=kunde)
    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/combine",
                     json={"quote_ids": [a["id"], b["id"]]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    sammel = r.json().get("id") or r.json().get("quote_id")
    if sammel:
        daten.merken(f"/api/sales-quotes/{sammel}")

    vorher = daten.lesen(f"/api/sales-quotes/{a['id']}")["items"]
    r = _anhaengen(daten, a["id"], daten.position(daten.artikel()))
    assert r.status_code == 409, r.text
    assert daten.lesen(f"/api/sales-quotes/{a['id']}")["items"] == vorher


def test_unbekanntes_produkt_und_negativer_preis(daten):
    angebot = daten.angebot()
    fremd = daten.position({"id": "gibt-es-nicht", "name": "Phantom"})
    assert _anhaengen(daten, angebot["id"], fremd).status_code == 404

    negativ = daten.position(daten.artikel(), price_per_1000=-5)
    assert _anhaengen(daten, angebot["id"], negativ).status_code == 422
    assert len(daten.lesen(f"/api/sales-quotes/{angebot['id']}")["items"]) == 1


def test_unbekanntes_angebot(daten):
    r = _anhaengen(daten, "gibt-es-nicht", daten.position(daten.artikel()))
    assert r.status_code == 404
