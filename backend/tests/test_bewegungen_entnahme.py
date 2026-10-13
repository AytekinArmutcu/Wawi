"""Eine Entnahme über mehrere Lose ist **eine** Entnahme (CLAUDE.md §5.5a).

`perform_lager_pick` nimmt per FIFO aus mehreren Losen und bucht je Los einen
Abgang. Seit 2026-10-13 tragen alle Abgänge derselben Entnahme dieselbe
`entnahme_id`; die Bewegungsliste von `GET /internal-warehouse-stock` reicht
sie durch, dazu je Bewegung die Los-Kennung (`lot_created_at`,
`lot_order_number`). Der Lagerbestand-Tab fasst darüber zu einer Zeile
zusammen. Eine Korrektur trägt keine `entnahme_id`.

Aufgeräumt wird wie in `test_lager_pick.py`: nur Positionen mit
Test-Artikel-ID (`art-…`), echte Artikel tragen UUIDs.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung  # noqa: E402

MARKE = "TEST_Entnahme"
ARTIKEL = "art-ENTNAHME"
VARIANTE = "var-ENTNAHME"


def _aufraeumen_positionen(s):
    r = s.get(f"{BASE_URL}/api/packing-items", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    for item in r.json():
        if str(item.get("article_id") or "") == ARTIKEL:
            s.delete(f"{BASE_URL}/api/packing-items/{item['id']}", timeout=TIMEOUT)


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    d = Testdaten(sitzung(), MARKE)
    _aufraeumen_positionen(d.s)
    yield d
    # Erst die Positionen (auch die neue beim Zielkunden), dann der Kunde.
    _aufraeumen_positionen(d.s)
    d.aufraeumen()


def _lager(d) -> dict:
    r = d.s.get(f"{BASE_URL}/api/customers/internal-warehouse", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _los(d, lager, menge, order_number=None) -> dict:
    daten = {
        "customer_id": lager["id"],
        "customer_name": lager.get("company") or lager.get("last_name"),
        "customer_number": lager["customer_number"],
        "article_id": ARTIKEL,
        "article_name": "Artikel Entnahme",
        "variant_id": VARIANTE,
        "variant_number": VARIANTE,
        "quantity_production": menge,
        "quantity_packed": 0,
        "status": "offen",
        "width": 200, "length": 300,
    }
    if order_number:
        daten["order_number"] = order_number
    r = d.s.post(f"{BASE_URL}/api/packing-items", json=daten, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _bewegungen(d) -> list:
    r = d.s.get(f"{BASE_URL}/api/internal-warehouse-stock", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    zeile = next(z for z in r.json()["items"] if z["article_id"] == ARTIKEL)
    return zeile["movements"]


def test_entnahme_ueber_zwei_lose_traegt_eine_kennung(daten):
    lager = _lager(daten)
    ziel = daten.kunde()
    los1 = _los(daten, lager, 3_000, order_number="BEST-TEST-ENTNAHME")
    los2 = _los(daten, lager, 9_000)

    r = daten.s.post(f"{BASE_URL}/api/packing-items/lager-pick", timeout=TIMEOUT, json={
        "article_id": ARTIKEL, "variant_id": VARIANTE, "quantity": 10_000,
        "customer_id": ziel["id"],
    })
    assert r.status_code == 200, r.text
    antwort = r.json()
    assert antwort["consumed_qty"] == 10_000

    abgaenge = [m for m in _bewegungen(daten) if m["type"] == "out"]
    assert len(abgaenge) == 2, abgaenge
    kennungen = {m["entnahme_id"] for m in abgaenge}
    assert len(kennungen) == 1 and None not in kennungen
    # Die Kennung ist die ID der neuen Zielposition.
    assert kennungen == {antwort["new_item_id"]}
    assert sum(m["quantity"] for m in abgaenge) == -10_000
    assert sorted(m["quantity"] for m in abgaenge) == [-7_000, -3_000]

    je_los = {m["item_id"]: m for m in abgaenge}
    assert set(je_los) == {los1["id"], los2["id"]}
    for m in abgaenge:
        assert m["lot_created_at"], m
    assert je_los[los1["id"]]["lot_order_number"] == "BEST-TEST-ENTNAHME"
    assert je_los[los2["id"]]["lot_order_number"] is None

    # Der Zugang bleibt je Los zurückgerechnet und trägt keine Kennung.
    zugaenge = [m for m in _bewegungen(daten) if m["type"] == "in"]
    assert sorted(m["quantity"] for m in zugaenge) == [3_000, 9_000]
    assert all("entnahme_id" not in m or m["entnahme_id"] is None for m in zugaenge)

    # Eine Korrektur ist keine Entnahme.
    r = daten.s.post(f"{BASE_URL}/api/packing-items/lager-correct", timeout=TIMEOUT, json={
        "packing_item_id": los2["id"], "quantity": 1_500, "note": "Inventur",
        "quantity_before": 2_000,
    })
    assert r.status_code == 200, r.text
    korrektur = next(m for m in _bewegungen(daten) if m["type"] == "correction")
    assert korrektur["quantity"] == -500
    assert korrektur["entnahme_id"] is None


def test_zwei_entnahmen_haben_verschiedene_kennungen(daten):
    lager = _lager(daten)
    ziel = daten.kunde()
    _aufraeumen_positionen(daten.s)
    _los(daten, lager, 5_000)
    for menge in (1_000, 2_000):
        r = daten.s.post(f"{BASE_URL}/api/packing-items/lager-pick", timeout=TIMEOUT, json={
            "article_id": ARTIKEL, "variant_id": VARIANTE, "quantity": menge,
            "customer_id": ziel["id"],
        })
        assert r.status_code == 200, r.text

    abgaenge = [m for m in _bewegungen(daten) if m["type"] == "out"]
    assert len(abgaenge) == 2
    assert len({m["entnahme_id"] for m in abgaenge}) == 2
