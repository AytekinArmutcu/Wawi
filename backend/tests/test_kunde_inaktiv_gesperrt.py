"""
„Kunde inaktiv" sperrt Neuanlage und Mailversand (AUDIT.md #95).

`is_active` liess sich am Kunden setzen, wurde aber nirgends gelesen. Fuer
Art. 18 und Art. 21 DSGVO - Einschraenkung der Verarbeitung und Widerspruch -
gab es damit keinen technischen Weg ausser der unumkehrbaren
Pseudonymisierung. Ein Kunde, der gesperrt werden sollte, stand weiter in
jeder Auswahlliste, und Belege sowie Mails gingen weiter an ihn.

Jetzt gilt:

* **Neuanlage** mit frei gewaehltem Kunden - Verkaufs- und Einkaufsanfrage,
  Angebot (direkt und als Sammelangebot), Schnellbestellung, Rechnung,
  Auslagern an einen Kunden - antwortet mit 409, **vor** der Belegnummer.
* **Mailversand** an den Kunden (Angebot, AB, Rechnung, Abweichung) scheitert
  mit 409 in `versand.erlaubte_adressen`.
* Bestehende Vorgaenge laufen weiter (Anfrage -> Angebot -> AB, `pick-stock`).
* Die **Auswahlfelder** im Frontend blenden inaktive Kunden aus; die
  Kundenliste selbst bleibt vollstaendig (Namen alter Belege).
* Wieder auf aktiv gesetzt, ist die Sperre aufgehoben.

`send-email` wird hier **nicht** aufgerufen (CLAUDE.md 5.9) - die Mailsperre
wird an `erlaubte_adressen` auf einer Wegwerf-Datenbank geprueft.
"""
import asyncio
import inspect
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
FRONTEND = BACKEND.parent / "frontend" / "src"
MONGO_URL = os.environ["MONGO_URL"]
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
MARKE = f"TESTINAKTIV{uuid.uuid4().hex[:8].upper()}"


# ---------------------------------------------------------------------------
# Die Regel
# ---------------------------------------------------------------------------

def _mit_db(ablauf):
    async def _lauf():
        client = AsyncIOMotorClient(MONGO_URL, serverSelectionTimeoutMS=4000)
        name = "wawi_inaktiv_test_" + uuid.uuid4().hex[:8]
        try:
            try:
                await client.admin.command("ping")
            except Exception as exc:  # pragma: no cover
                pytest.skip(f"Keine MongoDB erreichbar: {exc}")
            return await ablauf(client[name])
        finally:
            await client.drop_database(name)
            client.close()
    return asyncio.run(_lauf())


def test_ein_inaktiver_kunde_wird_abgelehnt():
    from routes.helpers import loeschen

    async def ablauf(db):
        await db.customers.insert_many([
            {"id": "k-aus", "is_active": False}, {"id": "k-an", "is_active": True},
            {"id": "k-alt"},  # Altbestand ohne Feld gilt als aktiv
        ])
        ergebnisse = {}
        for kunde_id in ("k-aus", "k-an", "k-alt", None, "gibt-es-nicht"):
            try:
                await loeschen.assert_kunde_aktiv(db, kunde_id)
                ergebnisse[kunde_id] = "ok"
            except HTTPException as fehler:
                ergebnisse[kunde_id] = fehler.status_code
        return ergebnisse

    assert _mit_db(ablauf) == {"k-aus": 409, "k-an": "ok", "k-alt": "ok",
                               None: "ok", "gibt-es-nicht": "ok"}


def test_ein_inaktiver_kunde_bekommt_keine_post():
    """Alle Kundenmails laufen durch `erlaubte_adressen`."""
    from routes.helpers import versand

    async def ablauf(db):
        await db.customers.insert_many([
            {"id": "k-aus", "is_active": False, "email_invoices": "rg@aus.example.com"},
            {"id": "k-an", "is_active": True, "email_invoices": "rg@an.example.com"},
        ])
        adressen, _, _ = await versand.erlaubte_adressen(db, kunden_ids=("k-an",))
        with pytest.raises(HTTPException) as fehler:
            await versand.erlaubte_adressen(db, kunden_ids=("k-aus",))
        return adressen, fehler.value.status_code

    adressen, status = _mit_db(ablauf)
    assert "rg@an.example.com" in adressen
    assert status == 409


# ---------------------------------------------------------------------------
# Sucher: jede Neuanlage prueft, und zwar vor der Nummer
# ---------------------------------------------------------------------------

ANLAGEN = {
    "sales": ("create_sales_inquiry", "create_sales_quote", "combine_sales_quotes"),
    "purchase": ("create_purchase_inquiry", "quick_create_purchase_order"),
    "invoices": ("create_invoice",),
    "logistics": ("lager_pick",),
}


def _funktion(modul, name):
    import importlib
    return getattr(importlib.import_module(f"routes.{modul}"), name)


@pytest.mark.parametrize("modul,name", [(m, n) for m, ns in ANLAGEN.items() for n in ns])
def test_jede_neuanlage_prueft_den_kunden(modul, name):
    quelle = inspect.getsource(_funktion(modul, name))
    assert "assert_kunde_aktiv" in quelle, f"{modul}.{name} prueft den Kunden nicht"
    nummer = quelle.find("await generate_")
    if nummer != -1:
        assert quelle.index("assert_kunde_aktiv") < nummer, \
            f"{modul}.{name}: erst die Nummer, dann die Sperre - das hinterliesse eine Luecke"


AUSWAHLEN = (
    "components/accounting/modals/InvoiceFormModal.js",
    "components/logistics/LagerPickModal.jsx",
    "components/purchase/purchase-inquiries/InquiryForm.js",
    "components/sales/quote/EmailModal.js",
    "components/sales/quote/form/useQuoteForm.js",
    "components/sales/salesinquiry/useSalesInquiries.js",
)


@pytest.mark.parametrize("datei", AUSWAHLEN)
def test_die_auswahlfelder_blenden_inaktive_aus(datei):
    assert "waehlbareKunden(" in (FRONTEND / datei).read_text(encoding="utf-8")


def test_der_frontendhelfer_behaelt_den_gewaehlten():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from _node import js_aufrufen

    kunden = [{"id": "a"}, {"id": "b", "is_active": False}, {"id": "c", "is_active": True}]
    ergebnis = js_aufrufen("utils/kundenAuswahl.js", "waehlbareKunden",
                           [[kunden], [kunden, "b"], [None]])
    assert [[k["id"] for k in liste] for liste in ergebnis] == [["a", "c"], ["a", "b", "c"], []]


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=30)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    yield s
    s.close()


@braucht_api
def test_inaktiv_gesperrt_aktiv_wieder_frei(session):
    r = session.post(f"{BASE_URL}/api/customers", timeout=30, json={
        "company": f"{MARKE} GmbH", "first_name": "Inga", "last_name": "Inaktiv",
        "customer_type": "kunde", "is_active": False,
    })
    assert r.status_code == 200, r.text
    kunde = r.json()
    anfragen = []
    try:
        assert kunde["is_active"] is False

        r = session.post(f"{BASE_URL}/api/sales-inquiries", timeout=30,
                         json={"customer_id": kunde["id"], "items": [], "notes": MARKE})
        assert r.status_code == 409, r.text
        assert "inaktiv" in r.json()["detail"]
        r = session.post(f"{BASE_URL}/api/purchase-inquiries", timeout=30,
                         json={"customer_id": kunde["id"], "items": [], "notes": MARKE})
        assert r.status_code == 409, r.text

        # In der Kundenliste steht er weiter - mit Kennzeichen.
        liste = session.get(f"{BASE_URL}/api/customers", timeout=60).json()
        assert any(k["id"] == kunde["id"] and k["is_active"] is False for k in liste)

        # Wieder aktiv: die Sperre ist aufgehoben.
        satz = session.get(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=30).json()
        satz["is_active"] = True
        r = session.put(f"{BASE_URL}/api/customers/{kunde['id']}", json=satz, timeout=30)
        assert r.status_code == 200, r.text
        r = session.post(f"{BASE_URL}/api/sales-inquiries", timeout=30,
                         json={"customer_id": kunde["id"], "items": [], "notes": MARKE})
        assert r.status_code == 200, r.text
        anfragen.append(r.json()["id"])
    finally:
        for anfrage_id in anfragen:
            session.delete(f"{BASE_URL}/api/sales-inquiries/{anfrage_id}", timeout=30)
        session.delete(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=30)
