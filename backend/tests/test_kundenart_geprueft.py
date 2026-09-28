"""Die Kundenart ist "kunde" oder "interessent" - nichts anderes.

`customer_type` war bis 2026-09-28 freier Text. Drei Stellen vergleichen
exakt mit "interessent": die Nummernvergabe (INT- statt K-), die
DATEV-Debitorenliste (Interessenten ausgenommen) und die Umwandlung zum
Kunden beim ersten Auftrag (sales.py, purchase.py). Ein "Interessent" mit
grossem I oder ein "lead" lief an allen dreien vorbei. Anlegen und Aendern
nehmen jetzt nur die zwei Werte, in beliebiger Schreibweise; leer heisst
"kunde". Das Lesemodell bleibt tolerant, damit ein Altbestand die
Kundenliste nicht reisst.
"""
import os
import sys
from pathlib import Path

import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")


@pytest.mark.parametrize("eingabe,erwartet", [
    ("kunde", "kunde"), ("interessent", "interessent"), (" Interessent ", "interessent"),
    ("KUNDE", "kunde"), (None, "kunde"), ("", "kunde"),
])
def test_erlaubte_werte(eingabe, erwartet):
    from models.customer import CustomerCreate
    k = CustomerCreate(first_name="A", last_name="B", customer_type=eingabe)
    assert k.customer_type == erwartet


@pytest.mark.parametrize("eingabe", ["lead", "Interessenten", "kund", 1])
def test_andere_werte_abgelehnt(eingabe):
    from pydantic import ValidationError
    from models.customer import CustomerCreate
    with pytest.raises(ValidationError):
        CustomerCreate(first_name="A", last_name="B", customer_type=eingabe)


def test_lesemodell_bleibt_tolerant():
    from models.customer import Customer
    assert Customer(customer_number="K-1", first_name="A", last_name="B", customer_type="alt").customer_type == "alt"


@pytest.fixture
def d():
    daten = Testdaten(sitzung(), "TEST_Kundenart")
    yield daten
    daten.aufraeumen()


def _anlegen(d, typ):
    return d.s.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "company": "TEST_Kundenart GmbH", "first_name": "Test", "last_name": "Kundenart",
        "customer_type": typ})


def test_api_lehnt_fremde_kundenart_ab(d):
    r = _anlegen(d, "lead")
    assert r.status_code == 422, r.text


def test_api_interessent_gross_geschrieben_bekommt_int_nummer(d):
    r = _anlegen(d, "Interessent")
    assert r.status_code == 200, r.text
    kunde = r.json()
    d.merken(f"/api/customers/{kunde['id']}")
    assert kunde["customer_type"] == "interessent"
    assert kunde["customer_number"].startswith("INT-")

    r = d.s.put(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT,
                json={**kunde, "customer_type": "lead"})
    assert r.status_code == 422, r.text
