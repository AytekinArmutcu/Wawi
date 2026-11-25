"""
"Weitere Masse hinzufuegen": gruppierte Positionen (`group_id`).

Positionen einer Gruppe werden nicht zusammengelegt, auch wenn sie dieselbe
Variante tragen (`deduplicate_inquiry_items` ueberspringt `group_id`), und sie
- bleiben in Verkaufs- und Einkaufsanfrage alle erhalten,
- stehen in der Mail unter einem Positionskopf mit nummerierten Massen,
- werden im Angebot wieder zu je einer eigenen Zeile.

Bis 2026-09-28 las die Datei VA-2026-00034/EA-2026-00021 und einen Kunden,
ein Produkt und eine Variante der Emergent-Sandbox. Jetzt entsteht alles im
Test; die gemischte Vorschau prueft die Zahl der Positionskoepfe, statt sie
nur auszugeben.
"""
import re
import uuid

import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung

MASSE = [(100, 200), (150, 300), (200, 400)]


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_WeitereMasse")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def produkt(daten):
    return daten.artikel(name="TEST_Headerbeutel")


def _gruppe(daten, produkt, gruppe, masse, variante):
    return [daten.position(produkt, position_number=i + 1, width=b, length=l, group_id=gruppe,
                           variant_id=variante, staffed_prices=[{"quantity": 10000 * (i + 1)}])
            for i, (b, l) in enumerate(masse)]


def _umwandeln(daten, va_id) -> dict:
    r = daten.s.post(f"{BASE_URL}/api/sales-inquiries/{va_id}/convert-to-purchase", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    ea_id = r.json()["purchase_inquiry_id"]
    daten.merken(f"/api/purchase-inquiries/{ea_id}")
    return daten.lesen(f"/api/purchase-inquiries/{ea_id}")


@pytest.fixture(scope="module")
def gruppiert(daten, produkt):
    gruppe = f"grp_test_{uuid.uuid4().hex[:8]}"
    # Dieselbe Varianten-ID an allen drei - genau das darf die Gruppe nicht verschmelzen.
    va = daten.verkaufsanfrage(positionen=_gruppe(daten, produkt, gruppe, MASSE, f"var-{gruppe}"))
    return {"gruppe": gruppe, "va": va, "ea": _umwandeln(daten, va["id"])}


def _breiten(items):
    return sorted(float(i["width"]) for i in items)


class TestGroupedPositionsSaved:

    def test_sales_inquiry_has_all_3_grouped_positions(self, daten, gruppiert):
        va = daten.lesen(f"/api/sales-inquiries/{gruppiert['va']['id']}")
        assert len(va["items"]) == 3
        assert {i["group_id"] for i in va["items"]} == {gruppiert["gruppe"]}
        assert _breiten(va["items"]) == [100.0, 150.0, 200.0]

    def test_purchase_inquiry_has_all_3_grouped_positions(self, gruppiert):
        items = gruppiert["ea"]["items"]
        assert len(items) == 3
        assert {i["group_id"] for i in items} == {gruppiert["gruppe"]}
        assert _breiten(items) == [100.0, 150.0, 200.0]


class TestEmailPreviewGrouping:

    def _vorschau(self, daten, ea_id):
        r = daten.s.get(f"{BASE_URL}/api/purchase-inquiries/{ea_id}/email-preview",
                        params={"language": "de"}, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        return r.json()

    def test_email_preview_shows_grouped_format(self, daten, gruppiert):
        html = self._vorschau(daten, gruppiert["ea"]["id"])["positions_html"]
        assert len(re.findall(r"Position\s+\d+", html)) == 1, "eine Gruppe, ein Positionskopf"
        # Seit 2026-11-25 steht eine Artikelnummer, die nicht fuer alle
        # Groessen gilt, an der jeweiligen Zeile: „1. (1234567) 100 x 200 mm“
        # (`email_service._gruppen_produkt`). Jede Groesse ist hier ein
        # eigener Artikel.
        zeilen = re.findall(
            r"<strong>(\d+)\.</strong>\s*(?:\(([^)]*)\)\s*)?(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)", html)
        assert [(int(n), float(b), float(l)) for n, _nr, b, l in zeilen] == [
            (i + 1, float(b), float(l)) for i, (b, l) in enumerate(MASSE)]
        nummern = [nr for _n, nr, _b, _l in zeilen]
        ea = daten.lesen(f"/api/purchase-inquiries/{gruppiert['ea']['id']}")
        erwartet = [i.get("variant_number") or "" for i in ea["items"]]
        if len(set(erwartet)) > 1:
            assert nummern == erwartet, "jede Groesse nennt ihre Artikelnummer"

    def test_full_email_html_has_grouped_format(self, daten, gruppiert):
        html = self._vorschau(daten, gruppiert["ea"]["id"])["html"]
        for n in (1, 2, 3):
            assert f"<strong>{n}.</strong>" in html


class TestNonGroupedPositionsSeparate:

    def test_mixed_grouped_and_ungrouped_positions(self, daten, produkt):
        gruppe = f"grp_mixed_{uuid.uuid4().hex[:8]}"
        positionen = _gruppe(daten, produkt, gruppe, MASSE[:2], f"var-{gruppe}")
        positionen.append(daten.position(produkt, position_number=3, width=200, length=400,
                                         staffed_prices=[{"quantity": 5000}]))
        va = daten.verkaufsanfrage(positionen=positionen)
        assert len([i for i in va["items"] if i.get("group_id")]) == 2

        ea = _umwandeln(daten, va["id"])
        r = daten.s.get(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}/email-preview",
                        params={"language": "de"}, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        # Die Gruppe unter einem Kopf, die einzelne Position unter einem eigenen.
        assert len(re.findall(r"Position\s+\d+", r.json()["positions_html"])) == 2


class TestQuoteConversion:

    def test_convert_purchase_inquiry_to_quote(self, daten, gruppiert):
        lieferant = daten.lieferant()
        ea = daten.lesen(f"/api/purchase-inquiries/{gruppiert['ea']['id']}")
        for item in ea["items"]:
            item.update(purchase_price_per_1000=10.0, supplier_id=lieferant["id"],
                        supplier_name=lieferant["name"], delivery_time_min=4, delivery_time_max=6)
        r = daten.s.put(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}", json={"items": ea["items"]},
                        timeout=TIMEOUT)
        assert r.status_code == 200, r.text

        r = daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}/convert-to-quote",
                         json={}, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        angebot_id = r.json()["quote_id"]
        daten.merken(f"/api/sales-quotes/{angebot_id}")
        # Jede Position der Gruppe wird eine eigene Angebotszeile.
        assert _breiten(daten.lesen(f"/api/sales-quotes/{angebot_id}")["items"]) == [100.0, 150.0, 200.0]
