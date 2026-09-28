"""
Wareneingang -> Logistik: Positionen derselben Bestellung teilen sich eine Palette.

`POST /warehouse/incoming/send-to-logistics` gibt allen offenen
Verpackungspositionen einer Bestellung dieselbe `freight_group_id`, sobald es
mindestens zwei sind - auch wenn die zweite spaeter nachkommt. Eine einzelne
Position bleibt ohne Gruppe. Ohne erfasste Ist-Menge geht nichts raus.

Bis 2026-09-28 schrieb die Datei ihre Bestellung direkt in die Datenbank, mit
einer Positionsstruktur aus der Emergent-Zeit (nur `delivered_quantity`, keine
Ist-Menge) - der heutige Wareneingang gab davon nichts weiter. Die zweite
Klasse las TEST-GROUP-001 aus der Sandbox. Jetzt entsteht die Bestellung ueber
die API und der Wareneingang wird erfasst wie im Betrieb.
"""
import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_Palette")
    yield d
    d.aufraeumen()


def _bestellung(daten, mengen, eingang) -> dict:
    """Bestellte Bestellung mit je einer Position je Menge; `eingang` gibt je
    Position an, ob die Ist-Menge erfasst wird."""
    lieferant = daten.lieferant()
    angebot = daten.angebot(positionen=[
        daten.position(daten.artikel(), position_number=i + 1, quantity=m,
                       purchase_price_per_1000=30.0, supplier_id=lieferant["id"],
                       supplier_name=lieferant["name"])
        for i, m in enumerate(mengen)])
    daten.freigeben(angebot["id"])
    best = daten.bestellen(angebot["id"])
    r = daten.s.put(f"{BASE_URL}/api/purchase-orders/{best['id']}", json={"status": "ordered"},
                    timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    for i, (menge, erfassen) in enumerate(zip(mengen, eingang)):
        if not erfassen:
            continue
        for r in (
            daten.s.put(f"{BASE_URL}/api/production-plan/{best['id']}/items/{i}/delivered-quantity",
                        json={"delivered_quantity": menge}, timeout=TIMEOUT),
            daten.s.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT,
                        json={"items": [{"order_id": best["id"], "item_index": i,
                                         "delivered_quantity": menge}]}),
        ):
            assert r.status_code == 200, r.text
    return best


def _senden(daten, best, *indizes) -> list:
    r = daten.s.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", timeout=TIMEOUT,
                     json={"items": [{"order_id": best["id"], "item_index": i} for i in indizes]})
    assert r.status_code == 200, r.text
    return r.json()["results"]


def _verpackung(daten, best) -> list:
    r = daten.s.get(f"{BASE_URL}/api/packing-items", params={"limit": 500}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return [p for p in r.json() if p.get("purchase_order_id") == best["id"]]


class TestPaletteAutoGrouping:

    def test_send_multiple_items_creates_shared_palette_group(self, daten):
        best = _bestellung(daten, [10000, 15000], [True, True])
        assert all(r.get("sent") is True for r in _senden(daten, best, 0, 1))
        gruppen = {p.get("freight_group_id") for p in _verpackung(daten, best)}
        assert len(gruppen) == 1 and None not in gruppen, gruppen

    def test_send_second_item_joins_existing_group(self, daten):
        best = _bestellung(daten, [10000, 15000], [True, True])
        _senden(daten, best, 0)
        assert [p.get("freight_group_id") for p in _verpackung(daten, best)] == [None]
        _senden(daten, best, 1)
        gruppen = {p.get("freight_group_id") for p in _verpackung(daten, best)}
        assert len(gruppen) == 1 and None not in gruppen, gruppen

    def test_single_item_order_no_grouping(self, daten):
        best = _bestellung(daten, [10000], [True])
        _senden(daten, best, 0)
        assert [p.get("freight_group_id") for p in _verpackung(daten, best)] == [None]

    def test_items_without_received_quantity_not_sent(self, daten):
        best = _bestellung(daten, [10000, 5000], [True, False])
        erste, zweite = _senden(daten, best, 0, 1)
        assert erste.get("sent") is True
        assert zweite.get("error") == "No received quantity"
        assert len(_verpackung(daten, best)) == 1


class TestIncomingItemsPerOrder:

    def test_get_items_grouped_by_order(self, daten):
        best = _bestellung(daten, [10000, 20000, 30000], [True, True, True])
        r = daten.s.get(f"{BASE_URL}/api/warehouse/incoming/items", params={"show_all": "true"},
                        timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        eigene = [i for i in r.json() if i["order_id"] == best["id"]]
        assert sorted(i["item_index"] for i in eigene) == [0, 1, 2]
        assert all(i["order_number"] == best["order_number"] for i in eigene)

    def test_send_alle_an_logistik_groups_items(self, daten):
        best = _bestellung(daten, [10000, 20000, 30000], [True, True, True])
        assert all(r.get("sent") is True for r in _senden(daten, best, 0, 1, 2))
        r = daten.s.get(f"{BASE_URL}/api/warehouse/incoming/items", params={"show_all": "true"},
                        timeout=TIMEOUT)
        assert all(i["sent_to_logistics"] for i in r.json() if i["order_id"] == best["id"])
        assert len({p.get("freight_group_id") for p in _verpackung(daten, best)}) == 1
