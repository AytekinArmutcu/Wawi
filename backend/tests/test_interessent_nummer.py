"""Interessenten bekommen eine INT-Nummer, auf jedem Weg (CLAUDE.md §5.3).

Die Oberflaeche legt Interessenten ueber `POST /customers/quick-create` an -
richtig mit INT-Nummer. `POST /customers` mit `customer_type: "interessent"`
vergab bis 2026-09-28 trotzdem eine K-Nummer: ein Interessent mit
Kundennummer, der aus dem DATEV-Export faellt (Interessenten sind dort
ausgenommen) und bei der spaeteren Umwandlung eine zweite K-Nummer bekommt.
"""
import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_INT_Nummer")
    yield d
    d.aufraeumen()


def test_interessent_ueber_customers_bekommt_int(daten):
    kunde = daten.kunde(customer_type="interessent")
    assert kunde["customer_type"] == "interessent"
    assert kunde["customer_number"].startswith("INT-"), kunde["customer_number"]


def test_kunde_bekommt_weiter_k(daten):
    assert daten.kunde()["customer_number"].startswith("K-")
    assert daten.kunde(customer_type="kunde")["customer_number"].startswith("K-")


def test_quick_create_bleibt_int(daten):
    assert daten.interessent()["customer_number"].startswith("INT-")


def test_eigene_nummer_bleibt_stehen(daten):
    """Wer eine Nummer mitschickt, behaelt sie - wie bisher."""
    r = daten.s.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "customer_type": "interessent", "customer_number": "INT-HAND-0001",
        "company": "TEST_INT_Nummer Hand", "first_name": "T", "last_name": "Hand"})
    assert r.status_code == 200, r.text
    daten.merken(f"/api/customers/{r.json()['id']}")
    assert r.json()["customer_number"] == "INT-HAND-0001"
