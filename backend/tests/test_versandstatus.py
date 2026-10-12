"""
Ein Versand hebt nur einen Entwurf auf "versendet" (AUDIT.md #142).

Bis 2026-10-12 schrieb jeder Versender ``status: "sent"`` ohne Bedingung. Eine
bezahlte Rechnung stand danach wieder offen im Mahnwesen, eine bestellte
Bestellung fiel aus Wareneingang und Produktionsplan, ein freigegebenes
Angebot liess sich nicht mehr bestellen.

**Es wird in dieser Datei kein `send-email` aufgerufen** (CLAUDE.md 5.9).
Geprueft werden die Regel (`markiere_versendet`) gegen eine echte MongoDB,
die Verdrahtung ueber einen Sucher und die Reparatur des Altbestands.
"""
import ast
import asyncio
import os
import re
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers import versand  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]

#: Status, die weiter sind als "versendet". Keiner darf in `VERSAND_HEBT`
#: stehen - sonst nimmt eine Mail genau den Fortschritt zurueck.
WEITER_ALS_VERSENDET = {"approved", "ordered", "delivered", "completed", "merged",
                        "converted", "confirmed", "quoted", "paid", "overdue",
                        "storniert", "cancelled", "rejected"}


# ---------------------------------------------------------------------------
# Die Regel
# ---------------------------------------------------------------------------

def test_jede_belegart_des_protokolls_hat_eine_regel():
    assert set(versand.VERSAND_HEBT) == set(versand.BELEGARTEN)


def test_kein_fortgeschrittener_status_wird_zurueckgesetzt():
    falsch = {art: set(von) & WEITER_ALS_VERSENDET
              for art, von in versand.VERSAND_HEBT.items()
              if set(von) & WEITER_ALS_VERSENDET}
    assert not falsch, falsch


def test_die_bestellung_kennt_keinen_status_sent():
    """`sent` steht nicht in `PurchaseOrderStatus` - die Mail darf ihn nicht setzen."""
    from typing import get_args

    from models.purchase import PurchaseOrderStatus

    assert "sent" not in get_args(PurchaseOrderStatus)
    assert versand.VERSAND_HEBT["purchase_order"] == ()


# ---------------------------------------------------------------------------
# Der Sucher: setzt noch jemand "sent" selbst?
# ---------------------------------------------------------------------------

def _funktionen(datei: Path):
    quelle = datei.read_text(encoding="utf-8")
    for knoten in ast.walk(ast.parse(quelle)):
        if isinstance(knoten, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield knoten.name, (ast.get_source_segment(quelle, knoten) or "")


def _ohne_kommentare(code: str) -> str:
    return "\n".join(z for z in code.splitlines() if not z.lstrip().startswith("#"))


def _versender():
    for datei in sorted((BACKEND / "routes").rglob("*.py")):
        for name, quelle in _funktionen(datei):
            code = _ohne_kommentare(quelle)
            if "email_service.send_email(" in code:
                yield f"{datei.name}::{name}", code


#: `"status": "sent"` als zu **schreibender** Wert. Filter wie
#: `{"status": {"$in": ["pending", "sent"]}}` sind kein Treffer.
SCHREIBT_SENT = re.compile(r'"status"\s*:\s*"sent"')


def test_nur_der_helfer_setzt_sent():
    """Der naechste Versender soll nicht wieder bedingungslos zuruecksetzen."""
    treffer = []
    for datei in sorted((BACKEND / "routes").rglob("*.py")):
        quelle = datei.read_text(encoding="utf-8")
        # Die eine erlaubte Stelle - mit der Bedingung im Filter.
        for name, segment in _funktionen(datei):
            if name == "markiere_versendet":
                quelle = quelle.replace(segment, "")
        code = _ohne_kommentare(quelle)
        for zeile in code.splitlines():
            if SCHREIBT_SENT.search(zeile):
                treffer.append(f"{datei.name}: {zeile.strip()}")
    assert not treffer, "\n  ".join(treffer)


def test_der_sucher_sieht_das_alte_muster():
    alt = '        {"$set": {"status": "sent", "sent_at": jetzt}}'
    assert SCHREIBT_SENT.search(alt)
    assert not SCHREIBT_SENT.search('{"status": {"$in": ["pending", "sent"]}}')


def test_jeder_belegversand_vermerkt_ueber_den_helfer():
    """Ausgenommen ist die Abweichungs-Mail: sie ist kein Beleg mit Status."""
    offen = [name for name, code in _versender()
             if "markiere_versendet(" not in code
             and name != "warehouse.py::send_deviation_email"]
    assert not offen, offen
    assert len(list(_versender())) >= 6


def test_vermerkt_wird_erst_nach_der_erfolgspruefung():
    """Sonst stuende eine Mail als versendet, die Resend abgelehnt hat (#16)."""
    falsch = [name for name, code in _versender()
              if "markiere_versendet(" in code
              and code.index("markiere_versendet(") < code.index("assert_mail_versendet(")]
    assert not falsch, falsch


# ---------------------------------------------------------------------------
# Gegen eine echte MongoDB
# ---------------------------------------------------------------------------

def _mit_db(ablauf):
    """`ablauf(db)` in einer eigenen Wegwerf-Datenbank, die danach verschwindet."""
    from motor.motor_asyncio import AsyncIOMotorClient

    name = "wawi_versandstatus_" + uuid.uuid4().hex[:8]

    async def rahmen():
        client = AsyncIOMotorClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=4000)
        try:
            try:
                await client.admin.command("ping")
            except Exception as exc:  # pragma: no cover
                pytest.skip(f"Keine MongoDB erreichbar: {exc}")
            try:
                return await ablauf(client[name])
            finally:
                await client.drop_database(name)
        finally:
            client.close()

    return asyncio.run(rahmen())


#: (Belegart, Sammlung, Status vorher, Status nachher)
FAELLE = [
    ("sales_quote", "sales_quotes", "draft", "sent"),
    ("sales_quote", "sales_quotes", "sent", "sent"),
    ("sales_quote", "sales_quotes", "approved", "approved"),
    ("sales_quote", "sales_quotes", "ordered", "ordered"),
    ("order_confirmation", "order_confirmations", "draft", "sent"),
    ("order_confirmation", "order_confirmations", "confirmed", "confirmed"),
    ("order_confirmation", "order_confirmations", "cancelled", "cancelled"),
    ("purchase_inquiry", "purchase_inquiries", "pending", "sent"),
    ("purchase_inquiry", "purchase_inquiries", "ordered", "ordered"),
    ("purchase_inquiry", "purchase_inquiries", "quoted", "quoted"),
    ("invoice", "invoices", "draft", "sent"),
    ("invoice", "invoices", "paid", "paid"),
    ("invoice", "invoices", "overdue", "overdue"),
    ("invoice", "invoices", "storniert", "storniert"),
    ("purchase_order", "purchase_orders", "draft", "draft"),
    ("purchase_order", "purchase_orders", "ordered", "ordered"),
    ("purchase_order", "purchase_orders", "delivered", "delivered"),
]


@pytest.mark.parametrize("belegart,sammlung,vorher,nachher", FAELLE)
def test_ein_versand_setzt_nur_einen_entwurf_auf_versendet(belegart, sammlung, vorher, nachher):
    async def ablauf(db):
        await db[sammlung].insert_one({"id": "b1", "status": vorher})
        gewechselt = await versand.markiere_versendet(db, belegart, "b1")
        return gewechselt, await db[sammlung].find_one({"id": "b1"}, {"_id": 0})

    gewechselt, doc = _mit_db(ablauf)
    assert doc["status"] == nachher
    assert gewechselt is (vorher != nachher)
    # Der Versand selbst steht an **jedem** Beleg, auch ohne Statuswechsel.
    assert doc.get("sent_at") is not None


def test_ein_anderer_beleg_bleibt_unberuehrt():
    async def ablauf(db):
        await db.invoices.insert_many([{"id": "r1", "status": "draft"},
                                       {"id": "r2", "status": "draft"}])
        await versand.markiere_versendet(db, "invoice", "r1")
        return await db.invoices.find_one({"id": "r2"}, {"_id": 0})

    doc = _mit_db(ablauf)
    assert doc["status"] == "draft" and "sent_at" not in doc


# ---------------------------------------------------------------------------
# Reparatur des Altbestands
# ---------------------------------------------------------------------------

#: Eine Rechnung ueber 1.000 EUR netto, 1.190 EUR brutto (19 %, ohne Kunde).
POSITION = [{"quantity": 1000, "unit_price": 1.0, "total_price": 1000.0, "tax_rate": 19}]


async def _bestand(db):
    """Je Zeile der Tabelle in `repair_versandstatus` ein Beleg, dazu die Spuren."""
    await db.purchase_orders.insert_many([
        {"id": "po-lief", "order_number": "BEST-1", "status": "sent", "total_delivered": 500},
        {"id": "po-ab", "order_number": "BEST-2", "status": "sent"},
        {"id": "po-angebot", "order_number": "BEST-3", "status": "sent",
         "sales_quote_id": "q-ab", "items": [{"quote_position_number": 1}]},
        {"id": "po-nichts", "order_number": "BEST-4", "status": "sent"},
        {"id": "po-ok", "order_number": "BEST-5", "status": "ordered"},
        # Bestellung zu einem freigegebenen Angebot (siehe unten).
        {"id": "po-zu-q", "order_number": "BEST-6", "status": "ordered",
         "sales_quote_id": "q-bestellt"},
        # Bestellung aus einer Einkaufsanfrage.
        {"id": "po-aus-ea", "order_number": "BEST-7", "status": "draft",
         "purchase_inquiry_id": "ea-bestellt"},
    ])
    await db.order_confirmations.insert_many([
        {"id": "ab-1", "purchase_order_id": "po-ab", "items": []},
        {"id": "ab-2", "sales_quote_id": "q-ab", "items": [{"quote_position_number": 1}]},
    ])
    await db.sales_quotes.insert_many([
        {"id": "q-merged", "quote_number": "ANG-1", "status": "sent", "merged_into": "ANG-9"},
        {"id": "q-bestellt", "quote_number": "ANG-2", "status": "sent", "approved": True},
        {"id": "q-frei", "quote_number": "ANG-3", "status": "sent", "approved": True},
        {"id": "q-offen", "quote_number": "ANG-4", "status": "sent", "approved": False},
        {"id": "q-aus-ea", "quote_number": "ANG-5", "status": "draft",
         "purchase_inquiry_id": "ea-angeboten"},
    ])
    await db.invoices.insert_many([
        {"id": "r-storno", "invoice_number": "AR-1", "status": "sent", "items": POSITION,
         "storno_invoice_id": "sr-1", "storno_invoice_number": "SR-1"},
        {"id": "r-bezahlt", "invoice_number": "AR-2", "status": "sent", "items": POSITION,
         "payments": [{"amount": 1190.0}]},
        {"id": "r-skonto", "invoice_number": "AR-3", "status": "sent", "items": POSITION,
         "payments": [{"amount": 1166.2, "skonto_applied": True, "skonto_amount": 23.8}]},
        {"id": "r-gemahnt", "invoice_number": "AR-4", "status": "sent", "items": POSITION},
        {"id": "r-teil", "invoice_number": "AR-5", "status": "sent", "items": POSITION,
         "payments": [{"amount": 500.0}]},
        {"id": "r-offen", "invoice_number": "AR-6", "status": "sent", "items": POSITION},
    ])
    await db.dunning_processes.insert_one({"id": "m-1", "invoice_id": "r-gemahnt"})
    await db.purchase_inquiries.insert_many([
        {"id": "ea-bestellt", "inquiry_number": "EA-1", "status": "sent"},
        {"id": "ea-angeboten", "inquiry_number": "EA-2", "status": "sent"},
        {"id": "ea-offen", "inquiry_number": "EA-3", "status": "sent"},
    ])


ERWARTET = {
    "purchase_orders": {"po-lief": "delivered", "po-ab": "ordered",
                        "po-angebot": "ordered", "po-nichts": "draft",
                        "po-ok": "ordered", "po-zu-q": "ordered", "po-aus-ea": "draft"},
    "sales_quotes": {"q-merged": "merged", "q-bestellt": "ordered", "q-frei": "approved",
                     "q-offen": "sent", "q-aus-ea": "draft"},
    "invoices": {"r-storno": "storniert", "r-bezahlt": "paid", "r-skonto": "paid",
                 "r-gemahnt": "overdue", "r-teil": "sent", "r-offen": "sent"},
    "purchase_inquiries": {"ea-bestellt": "ordered", "ea-angeboten": "quoted",
                           "ea-offen": "sent"},
}


async def _status(db) -> dict:
    return {s: {d["id"]: d["status"] async for d in db[s].find({}, {"_id": 0})}
            for s in ERWARTET}


def test_die_reparatur_leitet_den_status_aus_den_spuren_her():
    from scripts.repair_versandstatus import reparieren

    async def ablauf(db):
        await _bestand(db)
        vorher = await _status(db)
        probe = await reparieren(db, ausgabe=lambda *_: None)
        nach_probe = await _status(db)
        echt = await reparieren(db, anwenden=True, ausgabe=lambda *_: None)
        nachher = await _status(db)
        zweiter = await reparieren(db, anwenden=True, ausgabe=lambda *_: None)
        return vorher, probe, nach_probe, echt, nachher, zweiter

    vorher, probe, nach_probe, echt, nachher, zweiter = _mit_db(ablauf)

    assert nach_probe == vorher, "der Probelauf hat geschrieben"
    assert probe == echt
    assert nachher == ERWARTET
    # Was sich nicht belegen laesst, wird gemeldet und nicht angefasst.
    assert echt["invoices"]["pruefen"] == ["AR-5"]
    # Idempotent: der zweite Lauf findet nichts mehr zu aendern.
    assert all(not e["geaendert"] for e in zweiter.values())
