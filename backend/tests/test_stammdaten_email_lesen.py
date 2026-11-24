"""
E-Mail-Adressen der Stammdaten werden beim Speichern geprueft, nicht beim
Lesen (seit 2026-11-24, CLAUDE.md 5.10).

Die Kundenliste baut bis zu 2.000 Kunden ueber `Customer(**…)`. Solange das
Lesemodell `EmailStr` fuehrte, lief jede Adresse - zwei am Kunden, eine je
Ansprechpartner - bei jedem Abruf erneut durch email-validator; das war der
Grossteil der Antwortzeit. Geprueft wird jetzt nur am Eingang
(`CustomerCreate`, `SupplierCreate`, `ContactPersonCreate`).

Gewollte Folge: ein Satz mit einer fehlerhaften Altadresse (direkt in der
Datenbank, etwa nach einem Import) ist lesbar - in der Liste und auf der
Detailseite. Speichern mit der fehlerhaften Adresse gibt 422 mit dem Feld,
nach der Korrektur 200.
"""
import os
import sys
import typing
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
from pydantic import BaseModel, EmailStr, ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")

from _testdaten import BASE_URL, TIMEOUT, direkt_entfernen, sitzung  # noqa: E402
from models import (  # noqa: E402
    ContactPerson, ContactPersonCreate, Customer, CustomerCreate, Supplier, SupplierCreate,
)

#: Die Lesemodelle: ohne `EmailStr`, auch nicht verschachtelt.
LESEMODELLE = (Customer, Supplier, ContactPerson)

#: Die Eingabemodelle und ihre Adressfelder: weiter `EmailStr`.
EINGABEMODELLE = {
    CustomerCreate: ("email_order_confirmation", "email_invoices"),
    SupplierCreate: ("email_inquiries", "email_orders", "email_print_data"),
    ContactPersonCreate: ("email",),
}


def _traegt_emailstr(annotation, gesehen=None) -> bool:
    """Steckt `EmailStr` in der Annotation - auch in Optional, List oder
    einem verschachtelten Modell?"""
    gesehen = set() if gesehen is None else gesehen
    if annotation is EmailStr:
        return True
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        if annotation in gesehen:
            return False
        gesehen.add(annotation)
        return any(_traegt_emailstr(f.annotation, gesehen)
                   for f in annotation.model_fields.values())
    return any(_traegt_emailstr(a, gesehen) for a in typing.get_args(annotation))


@pytest.mark.parametrize("modell", LESEMODELLE, ids=lambda m: m.__name__)
def test_lesemodell_ohne_emailstr(modell):
    felder = [name for name, f in modell.model_fields.items()
              if _traegt_emailstr(f.annotation)]
    assert not felder, f"{modell.__name__} prueft beim Lesen: {felder}"


@pytest.mark.parametrize("modell", list(EINGABEMODELLE), ids=lambda m: m.__name__)
def test_eingabemodell_prueft_weiter(modell):
    for feld in EINGABEMODELLE[modell]:
        assert _traegt_emailstr(modell.model_fields[feld].annotation), (modell.__name__, feld)


def test_eingabemodell_mit_ansprechpartnern_prueft_diese():
    """Die Ansprechpartner im Eingang laufen durch `ContactPersonCreate`."""
    for modell in (CustomerCreate, SupplierCreate):
        assert _traegt_emailstr(modell.model_fields["contacts"].annotation), modell.__name__


def test_der_sucher_sieht_emailstr():
    class Innen(BaseModel):
        email: typing.Optional[EmailStr] = None

    class Aussen(BaseModel):
        kontakte: typing.List[Innen] = []

    assert _traegt_emailstr(Aussen.model_fields["kontakte"].annotation)
    assert not _traegt_emailstr(typing.Optional[str])


def test_lesen_nimmt_kaputte_adresse_eingang_nicht():
    kunde = Customer(customer_number="K-1", first_name="A", last_name="B",
                     email_invoices="kein-at-zeichen",
                     contacts=[{"first_name": "C", "last_name": "D", "function": "buyer",
                                "email": "auch kaputt"}])
    assert kunde.email_invoices == "kein-at-zeichen"
    assert kunde.contacts[0].email == "auch kaputt"
    with pytest.raises(ValidationError) as fehler:
        CustomerCreate(first_name="A", last_name="B", email_invoices="kein-at-zeichen")
    assert "email_invoices" in str(fehler.value)
    with pytest.raises(ValidationError):
        CustomerCreate(first_name="A", last_name="B", contacts=[
            {"first_name": "C", "last_name": "D", "function": "buyer", "email": "auch kaputt"}])
    with pytest.raises(ValidationError):
        SupplierCreate(name="L", email_orders="kaputt@")


# ---------------------------------------------------------------------------
# Gegen die laufende API
# ---------------------------------------------------------------------------

braucht_api = pytest.mark.skipif(not BASE_URL or not os.environ.get("MONGO_URL"),
                                 reason="REACT_APP_BACKEND_URL oder MONGO_URL fehlt")

MARKE = f"TEST_EMAILLESEN_{uuid.uuid4().hex[:8]}"


@pytest.fixture(scope="module")
def s():
    sitz = sitzung()
    yield sitz
    direkt_entfernen("customers", filter_={"company": {"$regex": MARKE}})
    direkt_entfernen("suppliers", filter_={"name": {"$regex": MARKE}})


def _db():
    from pymongo import MongoClient
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    return client, client[os.environ.get("DB_NAME", "business_central")]


def _direkt_einfuegen(sammlung: str, doc: dict) -> None:
    client, db = _db()
    try:
        db[sammlung].insert_one(dict(doc))
    finally:
        client.close()


def _kontakt(email: str) -> dict:
    return {"id": str(uuid.uuid4()), "first_name": "Erika", "last_name": "Muster",
            "function": "buyer", "email": email, "is_primary": True}


@braucht_api
def test_kunde_mit_kaputter_altadresse(s):
    jetzt = datetime.now(timezone.utc)
    kunde_id = str(uuid.uuid4())
    _direkt_einfuegen("customers", {
        "id": kunde_id, "customer_number": f"K-{MARKE}", "customer_type": "kunde",
        "company": f"{MARKE} Kunde", "first_name": "Max", "last_name": "Import",
        "email_order_confirmation": "ab@import", "email_invoices": "rechnung at import.de",
        "contacts": [_kontakt("einkauf@@import.de")], "delivery_addresses": [],
        "is_active": True, "geloescht_am": None, "created_at": jetzt, "updated_at": jetzt,
    })

    # Lesbar: in der Liste und auf der Detailseite.
    liste = s.get(f"{BASE_URL}/api/customers", params={"q": MARKE}, timeout=TIMEOUT)
    assert liste.status_code == 200, liste.text
    assert [k["id"] for k in liste.json()] == [kunde_id]
    detail = s.get(f"{BASE_URL}/api/customers/{kunde_id}", timeout=TIMEOUT)
    assert detail.status_code == 200, detail.text
    kunde = detail.json()
    assert kunde["email_invoices"] == "rechnung at import.de"
    assert kunde["contacts"][0]["email"] == "einkauf@@import.de"

    # Speichern mit der kaputten Adresse: 422 mit dem Feld.
    rumpf = {k: kunde[k] for k in ("company", "first_name", "last_name",
                                   "email_order_confirmation", "email_invoices", "contacts")}
    r = s.put(f"{BASE_URL}/api/customers/{kunde_id}", json=rumpf, timeout=TIMEOUT)
    assert r.status_code == 422, r.text
    felder = {tuple(f["loc"]) for f in r.json()["detail"]}
    assert ("body", "email_order_confirmation") in felder, felder
    assert ("body", "email_invoices") in felder, felder
    assert ("body", "contacts", 0, "email") in felder, felder

    # Nach der Korrektur: 200, gespeichert ist die korrigierte Adresse.
    rumpf.update(email_order_confirmation="ab@import.de", email_invoices="rechnung@import.de")
    rumpf["contacts"][0]["email"] = "einkauf@import.de"
    r = s.put(f"{BASE_URL}/api/customers/{kunde_id}", json=rumpf, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["email_invoices"] == "rechnung@import.de"
    assert r.json()["contacts"][0]["email"] == "einkauf@import.de"


@braucht_api
def test_neuer_kunde_mit_kaputter_adresse_abgelehnt(s):
    r = s.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "company": f"{MARKE} Neu", "first_name": "A", "last_name": "B",
        "email_invoices": "kaputt"})
    assert r.status_code == 422, r.text
    r = s.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "company": f"{MARKE} Neu", "first_name": "A", "last_name": "B",
        "contacts": [{"first_name": "C", "last_name": "D", "function": "buyer",
                      "email": "kaputt"}]})
    assert r.status_code == 422, r.text


@braucht_api
def test_lieferant_mit_kaputter_altadresse(s):
    jetzt = datetime.now(timezone.utc)
    lieferant_id = str(uuid.uuid4())
    _direkt_einfuegen("suppliers", {
        "id": lieferant_id, "supplier_number": f"L-{MARKE}", "name": f"{MARKE} Lieferant",
        "email_inquiries": "anfrage@", "email_orders": "bestellung(at)import.de",
        "email_print_data": None, "contacts": [_kontakt("druck@@import.de")],
        "is_active": True, "geloescht_am": None, "created_at": jetzt, "updated_at": jetzt,
    })

    liste = s.get(f"{BASE_URL}/api/suppliers", timeout=TIMEOUT)
    assert liste.status_code == 200, liste.text
    assert lieferant_id in [l["id"] for l in liste.json()]
    detail = s.get(f"{BASE_URL}/api/suppliers/{lieferant_id}", timeout=TIMEOUT)
    assert detail.status_code == 200, detail.text
    lieferant = detail.json()
    assert lieferant["email_orders"] == "bestellung(at)import.de"

    rumpf = {k: lieferant[k] for k in ("name", "email_inquiries", "email_orders",
                                       "email_print_data", "contacts")}
    r = s.put(f"{BASE_URL}/api/suppliers/{lieferant_id}", json=rumpf, timeout=TIMEOUT)
    assert r.status_code == 422, r.text
    felder = {tuple(f["loc"]) for f in r.json()["detail"]}
    assert ("body", "email_inquiries") in felder, felder
    assert ("body", "email_orders") in felder, felder
    assert ("body", "contacts", 0, "email") in felder, felder

    rumpf.update(email_inquiries="anfrage@import.de", email_orders="bestellung@import.de")
    rumpf["contacts"][0]["email"] = "druck@import.de"
    r = s.put(f"{BASE_URL}/api/suppliers/{lieferant_id}", json=rumpf, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["email_orders"] == "bestellung@import.de"
