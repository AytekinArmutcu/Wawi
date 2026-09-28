"""Eine abgelehnte Kundenanlage verbraucht keine Kundennummer.

`POST /customers` zog die Nummer bis 2026-09-28 vor der Pruefung des
Handelsvertreters. Ein unbekannter oder geloeschter Vertreter lehnte mit
422/409 ab, die Nummer war trotzdem weg - eine Luecke im Kreis, entgegen der
Regel "Nummer erst nach allen Pruefungen" (CLAUDE.md 5.3). Der Sucher in
test_nummer_nach_pruefung.py sah das nicht, weil die Absage in der
Hilfsfunktion `_vertreter_pruefen` steht.
"""
import re

import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture
def d():
    daten = Testdaten(sitzung(), "TEST_Kundennummer_Pruefung")
    yield daten
    daten.aufraeumen()


def _laufende(nummer: str) -> int:
    return int(re.search(r"(\d+)$", nummer).group(1))


@pytest.mark.parametrize("typ", ["kunde", "interessent"])
def test_unbekannter_vertreter_verbraucht_keine_nummer(d, typ):
    def anlegen(**felder):
        return d.s.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
            "company": "TEST_Kundennummer_Pruefung GmbH", "first_name": "Test",
            "last_name": "Pruefung", "customer_type": typ, **felder})

    r = anlegen()
    assert r.status_code == 200, r.text
    erster = r.json()
    d.merken(f"/api/customers/{erster['id']}")

    abgelehnt = anlegen(sales_representative="gibt-es-nicht")
    assert abgelehnt.status_code == 422, abgelehnt.text

    r = anlegen()
    assert r.status_code == 200, r.text
    zweiter = r.json()
    d.merken(f"/api/customers/{zweiter['id']}")

    assert _laufende(zweiter["customer_number"]) == _laufende(erster["customer_number"]) + 1, \
        (erster["customer_number"], zweiter["customer_number"])
