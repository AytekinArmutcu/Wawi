"""Schlanke Kundenauswahl und Kundennamen vom Server (seit 2026-11-24).

Anlass: Der Betreiber uebernimmt ueber 2.200 Kunden aus einem Altsystem.
`GET /customers` liefert hoechstens 2.000 volle Saetze, neueste zuerst; zehn
Stellen im Frontend luden diese Liste und filterten im Browser. Ab dem 2.001.
Kunden fehlten die aeltesten in jeder Auswahl, und Buchhaltung und Provisionen
fanden zu alten Belegen keinen Namen (CLAUDE.md §5.10, „Kundenauswahl“).

* `GET /customers/lookup` liefert **alle** waehlbaren Kunden, je Kunde nur die
  Felder der Auswahl - ohne Adressen, Ansprechpartner und Notizen.
* `helpers.kunden.mit_kundennamen` legt `customer_name` an Rechnung, Gutschrift
  und Provision, statt dass der Browser ihn in der Kundenliste sucht (und dort
  `company_name` las, das es am Kunden nicht gibt).
"""
import asyncio
import os
import sys
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from _testdaten import BASE_URL, TIMEOUT, Testdaten, direkt_entfernen, sitzung  # noqa: E402

MARKE = "TEST_Kundenauswahl"
AUSWAHL_FELDER = {
    "id", "customer_number", "name", "company", "first_name", "last_name",
    "city", "postal_code", "customer_type", "is_active", "is_internal_warehouse",
    "is_vat_free", "language", "has_email",
}


# ---------------------------------------------------------------------------
# Unit: Sortierung, Zeile, Namen
# ---------------------------------------------------------------------------

def _kunden():
    from routes.helpers import kunden
    return kunden


def test_sortierschluessel_umlaut_und_schreibweise():
    k = _kunden()
    namen = ["zebra", "Zange", "Äpfel", "Birne", "ameise", "Österreich AG", "Ober GmbH"]
    zeilen = [{"name": n, "customer_number": str(i)} for i, n in enumerate(namen)]
    sortiert = [z["name"] for z in k.auswahl_sortiert(zeilen)]
    # „Äpfel“ steht bei A, „zebra“ nach „Zange“, Gross-/Kleinschreibung egal.
    assert sortiert == ["ameise", "Äpfel", "Birne", "Ober GmbH", "Österreich AG", "Zange", "zebra"]
    assert k.sortierschluessel("Straße") == k.sortierschluessel("STRASSE")
    assert k.sortierschluessel("Élan") == "elan"


def test_ohne_namen_unten_gleicher_name_nach_nummer():
    k = _kunden()
    zeilen = [{"name": "", "customer_number": "K-1"},
              {"name": "Meier", "customer_number": "K-3"},
              {"name": "meier", "customer_number": "K-2"}]
    assert [z["customer_number"] for z in k.auswahl_sortiert(zeilen)] == ["K-2", "K-3", "K-1"]


def test_auswahl_zeile_person_ohne_firma_und_ohne_adressen():
    k = _kunden()
    zeile = k.auswahl_zeile({
        "id": "x", "customer_number": "K-1", "company": None,
        "first_name": "Erika", "last_name": "Muster",
        "billing_address": {"street": "Weg 1", "city": "Köln", "postal_code": "50667"},
        "delivery_addresses": [{"street": "Lager 2"}],
        "email_invoices": "rechnung@example.com",
        "contacts": [{"first_name": "A", "email": "a@example.com"}],
        "notes": "geheim", "is_vat_free": True, "language": "en",
    })
    assert set(zeile) == AUSWAHL_FELDER
    assert zeile["name"] == "Erika Muster"
    assert (zeile["city"], zeile["postal_code"]) == ("Köln", "50667")
    assert zeile["has_email"] is True and zeile["is_vat_free"] is True
    assert zeile["is_active"] is True  # Altbestand ohne Feld gilt als aktiv
    assert "rechnung@example.com" not in str(zeile) and "geheim" not in str(zeile)


@pytest.mark.parametrize("satz, erwartet", [
    ({}, False),
    ({"email_order_confirmation": "  "}, False),
    ({"email_order_confirmation": "ab@example.com"}, True),
    ({"email_invoices": "re@example.com"}, True),
    ({"contacts": [{"email": None}, {"email": ""}]}, False),
    ({"contacts": [{"email": None}, {"email": "k@example.com"}]}, True),
    ({"contacts": None, "billing_address": None}, False),
])
def test_has_email(satz, erwartet):
    assert _kunden().hat_adresse(satz) is erwartet


class _Cursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def __aiter__(self):
        return self._aiter()

    async def _aiter(self):
        for d in self._docs:
            yield d


class _Sammlung:
    def __init__(self, docs):
        self.docs = docs
        self.aufrufe = []

    def find(self, filter_, projektion=None):
        self.aufrufe.append(filter_)
        ids = set(filter_["id"]["$in"])
        return _Cursor(d for d in self.docs if d["id"] in ids)


class _Db:
    def __init__(self, docs):
        self.customers = _Sammlung(docs)


def test_mit_kundennamen_ein_zugriff_und_regeln():
    k = _kunden()
    db = _Db([
        {"id": "firma", "company": "Muster GmbH", "first_name": "Erika", "last_name": "Muster"},
        {"id": "person", "company": "", "first_name": "Max", "last_name": "Meier"},
    ])
    belege = [
        {"id": 1, "customer_id": "firma"},
        {"id": 2, "customer_id": "person"},
        {"id": 3, "customer_id": "firma", "customer_name": "So verschickt"},
        {"id": 4, "customer_id": "gibt-es-nicht"},
        {"id": 5},
    ]
    ergebnis = asyncio.run(k.mit_kundennamen(db, belege))
    assert len(db.customers.aufrufe) == 1                         # ein Zugriff
    assert ergebnis[0]["customer_name"] == "Muster GmbH"          # Firma, nicht Person
    assert ergebnis[1]["customer_name"] == "Max Meier"
    assert ergebnis[2]["customer_name"] == "So verschickt"        # gespeichert bleibt
    assert "customer_name" not in ergebnis[3]                     # unbekannt: kein Feld
    assert "customer_name" not in ergebnis[4]
    # Einzelnes Dokument kommt einzeln zurueck, ohne Abfrage, wenn nichts fehlt.
    einzeln = asyncio.run(k.mit_kundennamen(db, {"customer_id": "firma"}))
    assert einzeln["customer_name"] == "Muster GmbH"
    asyncio.run(k.mit_kundennamen(db, [{"customer_name": "x", "customer_id": "firma"}]))
    assert len(db.customers.aufrufe) == 2


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def s():
    return sitzung()


@pytest.fixture(scope="module")
def daten(s):
    d = Testdaten(s, MARKE)
    yield d
    d.aufraeumen()


def _lookup(s, **params):
    r = s.get(f"{BASE_URL}/api/customers/lookup", params=params, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r


def test_lookup_felder_ohne_adressen(s, daten):
    kunde = daten.kunde(
        notes="Interne Notiz Auswahl",
        email_invoices="rechnung@auswahl-test.example.com",
        contacts=[{"first_name": "Ka", "last_name": "Kontakt", "function": "buyer",
                   "email": "kontakt@auswahl-test.example.com"}],
        delivery_addresses=[{"address_type": "delivery", "street": "Lagerweg 9",
                             "postal_code": "20095", "city": "Hamburg", "country": "DE"}],
    )
    r = _lookup(s, q=kunde["customer_number"])
    zeilen = [z for z in r.json() if z["id"] == kunde["id"]]
    assert len(zeilen) == 1, r.json()
    zeile = zeilen[0]
    assert set(zeile) == AUSWAHL_FELDER
    assert zeile["name"] == kunde["company"]
    assert (zeile["city"], zeile["postal_code"]) == ("Berlin", "10115")
    assert zeile["has_email"] is True
    text = str(zeile)
    for geheim in ("rechnung@", "kontakt@", "Lagerweg", "Interne Notiz", "Teststr"):
        assert geheim not in text, geheim


def test_lookup_has_email_falsch_ohne_adresse(s, daten):
    kunde = daten.kunde(contacts=[], email_invoices=None, email_order_confirmation=None)
    zeile = next(z for z in _lookup(s, q=kunde["customer_number"]).json() if z["id"] == kunde["id"])
    assert zeile["has_email"] is False


def test_lookup_ohne_q_vollstaendig_inaktive_und_lager_dabei(s, daten):
    inaktiv = daten.kunde(is_active=False)
    r = _lookup(s)
    alle = r.json()
    zeile = next((z for z in alle if z["id"] == inaktiv["id"]), None)
    assert zeile is not None and zeile["is_active"] is False
    lager = [z for z in alle if z["is_internal_warehouse"]]
    assert len(lager) == 1, lager
    assert int(r.headers["X-Total-Count"]) == len(alle)
    assert "X-Truncated" not in r.headers
    # Sortiert nach Anzeigename (die Regel steht als Unit-Test oben).
    from routes.helpers.kunden import auswahl_sortiert
    assert [z["id"] for z in auswahl_sortiert(alle)] == [z["id"] for z in alle]


def test_lookup_ohne_pseudonymisierte(s, daten):
    kunde = daten.kunde()
    rechnung = _rechnung(s, kunde)
    try:
        r = s.delete(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        ids = {z["id"] for z in _lookup(s).json()}
        assert kunde["id"] not in ids
        # Der Name des pseudonymisierten Firmenkunden bleibt an der Rechnung.
        liste = s.get(f"{BASE_URL}/api/invoices", params={"q": rechnung["invoice_number"]},
                      timeout=TIMEOUT).json()
        assert [x["customer_name"] for x in liste if x["id"] == rechnung["id"]] == [kunde["company"]]
    finally:
        s.delete(f"{BASE_URL}/api/invoices/{rechnung['id']}", timeout=TIMEOUT)


def test_lookup_limit_kappt_mit_kopfzeilen(s, daten):
    daten.kunde()
    daten.kunde()
    r = _lookup(s, limit=1)
    assert len(r.json()) == 1
    assert r.headers.get("X-Truncated") == "true"
    assert int(r.headers["X-Total-Count"]) >= 2


def test_lookup_wird_nicht_als_kunden_id_gelesen(s):
    """`/customers/lookup` steht vor `/customers/{customer_id}` - sonst kaeme
    ein 404 „Customer not found“."""
    from server import app
    from _routen import api_routen

    pfade = [r.path for r in api_routen(app) if "GET" in (getattr(r, "methods", None) or ())]
    assert pfade.index("/api/customers/lookup") < pfade.index("/api/customers/{customer_id}")
    assert isinstance(_lookup(s, limit=1).json(), list)


# ---------------------------------------------------------------------------
# API: Namen an Rechnung, Gutschrift, Provision
# ---------------------------------------------------------------------------

def _rechnung(s, kunde):
    r = s.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": kunde["id"],
        "items": [{"article_name": f"{MARKE} Beutel", "quantity": 1000,
                   "price_per_1000": 50.0, "tax_rate": 19.0}]})
    assert r.status_code == 200, r.text
    return r.json()


def _roh(sammlung, dok_id):
    from pymongo import MongoClient

    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    try:
        return client[os.environ.get("DB_NAME", "business_central")][sammlung].find_one(
            {"id": dok_id}, {"_id": 0})
    finally:
        client.close()


@pytest.fixture(scope="module")
def firmenbelege(s, daten):
    """Firmenkunde **mit** Ansprechperson: die alte Anzeige las
    `company_name`, fand nichts und zeigte die Person."""
    kunde = daten.kunde(company=f"{MARKE} Firma GmbH", first_name="Erika", last_name="Ansprech")
    rechnung = _rechnung(s, kunde)
    r = s.post(f"{BASE_URL}/api/credit-notes", timeout=TIMEOUT, json={
        "original_invoice_id": rechnung["id"], "reason": "discount",
        "items": [{"article_name": f"{MARKE} Beutel", "quantity": 1000,
                   "price_per_1000": 5.0, "tax_rate": 19.0}]})
    assert r.status_code == 200, r.text
    gutschrift = r.json()
    r = s.post(f"{BASE_URL}/api/commission-partners", timeout=TIMEOUT,
               json={"name": f"{MARKE} Vertreter"})
    assert r.status_code == 200, r.text
    partner = r.json()
    r = s.post(f"{BASE_URL}/api/commissions", timeout=TIMEOUT,
               json={"partner_id": partner["id"], "invoice_id": rechnung["id"]})
    assert r.status_code == 200, r.text
    provision = r.json()
    yield {"kunde": kunde, "rechnung": rechnung, "gutschrift": gutschrift, "provision": provision}
    # Gutschrift und Provision haben keinen DELETE-Endpunkt; sie haengen an
    # der Rechnung und muessen vor ihr gehen.
    direkt_entfernen("commissions", [provision["id"]])
    direkt_entfernen("credit_notes", [gutschrift["id"]])
    s.delete(f"{BASE_URL}/api/invoices/{rechnung['id']}", timeout=TIMEOUT)
    s.delete(f"{BASE_URL}/api/commission-partners/{partner['id']}", timeout=TIMEOUT)


def test_rechnungsliste_traegt_firmennamen(s, firmenbelege):
    rechnung = firmenbelege["rechnung"]
    liste = s.get(f"{BASE_URL}/api/invoices", params={"q": rechnung["invoice_number"]},
                  timeout=TIMEOUT).json()
    assert [x["customer_name"] for x in liste if x["id"] == rechnung["id"]] == [
        f"{MARKE} Firma GmbH"]
    assert not _roh("invoices", rechnung["id"]).get("customer_name")


def test_gutschriften_tragen_firmennamen(s, firmenbelege):
    gs = firmenbelege["gutschrift"]
    liste = s.get(f"{BASE_URL}/api/credit-notes", params={"q": gs["credit_note_number"]},
                  timeout=TIMEOUT).json()
    assert [x.get("customer_name") for x in liste if x["id"] == gs["id"]] == [
        f"{MARKE} Firma GmbH"]
    einzeln = s.get(f"{BASE_URL}/api/credit-notes/{gs['id']}", timeout=TIMEOUT).json()
    assert einzeln["customer_name"] == f"{MARKE} Firma GmbH"
    assert "customer_name" not in _roh("credit_notes", gs["id"])


def test_provisionen_tragen_firmennamen(s, firmenbelege):
    prov = firmenbelege["provision"]
    r = s.get(f"{BASE_URL}/api/commissions", params={"limit": 10000}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert [x.get("customer_name") for x in r.json() if x["id"] == prov["id"]] == [
        f"{MARKE} Firma GmbH"]
    assert "customer_name" not in _roh("commissions", prov["id"])


def test_lieferschein_und_ab_auswahl_tragen_namen(s, daten):
    """Die Auswahl „Aus Lieferschein“/„Aus AB“ im Rechnungsformular zeigt den
    Namen vom Beleg; Altbelege ohne `customer_name` bekommen ihn beim Lesen."""
    from pymongo import MongoClient

    kunde = daten.kunde(company=f"{MARKE} AB GmbH", first_name="Otto", last_name="Person")
    angebot = daten.angebot(kunde=kunde)
    ab = daten.auftragsbestaetigung(angebot["id"])
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    try:
        client[os.environ.get("DB_NAME", "business_central")].order_confirmations.update_one(
            {"id": ab["id"]}, {"$unset": {"customer_name": ""}})
    finally:
        client.close()
    liste = s.get(f"{BASE_URL}/api/order-confirmations",
                  params={"q": ab["confirmation_number"]}, timeout=TIMEOUT).json()
    assert [x.get("customer_name") for x in liste if x["id"] == ab["id"]] == [f"{MARKE} AB GmbH"]
    assert "customer_name" not in _roh("order_confirmations", ab["id"])
    # Lieferscheine: derselbe Helfer an `GET /delivery-notes` (Code-Pruefung,
    # eine Lieferkette waere hier unverhaeltnismaessig).
    quelle = (Path(__file__).resolve().parents[1] / "routes" / "logistics.py").read_text(
        encoding="utf-8")
    rumpf = quelle.split("async def get_delivery_notes(", 1)[1].split("\n@router", 1)[0]
    assert "mit_kundennamen(" in rumpf


def test_requests_bleibt_erreichbar():
    """Sicherung gegen einen Tippfehler in BASE_URL: ohne Backend waeren die
    API-Tests oben alle mit Verbindungsfehler rot, nicht uebersprungen."""
    assert requests.get(f"{BASE_URL}/health", timeout=TIMEOUT).status_code == 200
