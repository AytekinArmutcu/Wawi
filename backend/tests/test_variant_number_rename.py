"""
variant_name -> variant_number: jede Stufe der Belegkette fuehrt die
Artikelnummer als `variant_number` (kein `variant_name` mehr), und die
Rechnungs-Vorbelegung nimmt sie als `article_number`.

Bringt die ganze Kette selbst mit (`Testdaten.lieferkette`, CLAUDE.md §8).
Bis 2026-10-12 sah die Datei nur in die ersten drei bis fuenf Belege der
Datenbank, egal von wem, und sprang ohne liegengebliebene AB eines anderen
Tests aus. Dass dort eine Artikelnummer stand, pruefte sie nicht - nur, dass
kein `variant_name` mehr vorkam; auf einer leeren Datenbank also nichts.

Die Verkaufsanfrage ist hier nicht mehr dabei: `test_variant_name_fix.py`
prueft dort Nummer, Liste und Detail mit eigener Anfrage.
"""
import os

import pytest

from _testdaten import Testdaten, sitzung

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')
TIMEOUT = 30


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_Artikelnummer")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def kette(daten):
    return daten.lieferkette()


@pytest.fixture(scope="module")
def nummer(kette):
    """Die Artikelnummer, die `_auto_link_articles` beim Anlegen des
    Angebots vergeben hat - der Massstab fuer alle Folgebelege."""
    n = kette["angebot"]["items"][0].get("variant_number")
    assert n and len(n) == 7 and n.isdigit(), n
    return n


def _pruefe(position: dict, nummer: str, wo: str) -> None:
    assert "variant_name" not in position, f"{wo}: traegt noch variant_name"
    assert position.get("variant_number") == nummer, (wo, position.get("variant_number"))


def _lesen(daten, pfad, **params):
    r = daten.s.get(f"{BASE_URL}{pfad}", params=params, timeout=TIMEOUT)
    assert r.status_code == 200, f"{pfad}: {r.status_code} {r.text[:300]}"
    return r.json()


def test_angebot(daten, kette, nummer):
    angebot = _lesen(daten, f"/api/sales-quotes/{kette['angebot']['id']}")
    _pruefe(angebot["items"][0], nummer, "Angebot")


def test_bestellung(daten, kette, nummer):
    bestellung = _lesen(daten, f"/api/purchase-orders/{kette['bestellung']['id']}")
    _pruefe(bestellung["items"][0], nummer, "Bestellung")


def test_auftragsbestaetigung_liste_und_detail(daten, kette, nummer):
    liste = _lesen(daten, "/api/order-confirmations", q=kette["ab"]["confirmation_number"])
    eintrag = next(a for a in liste if a["id"] == kette["ab"]["id"])
    _pruefe(eintrag["items"][0], nummer, "AB (Liste)")
    detail = _lesen(daten, f"/api/order-confirmations/{kette['ab']['id']}")
    _pruefe(detail["items"][0], nummer, "AB (Detail)")


def test_verpackungsposition(daten, kette, nummer):
    position = _lesen(daten, f"/api/packing-items/{kette['verpackung'][0]['id']}")
    _pruefe(position, nummer, "Verpackungsposition")


def test_wareneingang(daten, kette, nummer):
    zeilen = [z for z in _lesen(daten, "/api/warehouse/incoming/items", show_all="true")
              if z["order_id"] == kette["bestellung"]["id"]]
    assert len(zeilen) == 1, zeilen
    _pruefe(zeilen[0], nummer, "Wareneingang")


def test_lieferschein(daten, kette, nummer):
    lieferschein = _lesen(daten, f"/api/delivery-notes/{kette['lieferschein_id']}")
    _pruefe(lieferschein["items"][0], nummer, "Lieferschein")


def test_rechnung_aus_dem_lieferschein(daten, kette, nummer):
    """Die Artikelnummer der Rechnungsposition ist die `variant_number`
    (`invoices.resolve_article_number`)."""
    vorbelegung = _lesen(daten, f"/api/invoices/prefill-from-delivery-note/{kette['lieferschein_id']}")
    position = vorbelegung["items"][0]
    _pruefe(position, nummer, "Rechnung aus Lieferschein")
    assert position.get("article_number") == nummer


def test_rechnung_aus_der_ab(daten, kette, nummer):
    vorbelegung = _lesen(daten, f"/api/invoices/prefill-from-order-confirmation/{kette['ab']['id']}")
    position = vorbelegung["items"][0]
    _pruefe(position, nummer, "Rechnung aus AB")
    assert position.get("article_number") == nummer


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
