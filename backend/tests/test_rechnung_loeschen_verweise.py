"""Eine geloeschte Rechnung laesst keine Verweise auf sich zurueck.

Kein laufender Dienst noetig: der Endpunkt wird direkt aufgerufen, die
Datenbank ist eine **Attrappe** im Speicher. Damit laeuft der Test ueberall und
fasst keinen echten Bestand an (CLAUDE.md §5.5a-Fallstrick).

Hintergrund: Am 2026-09-18 wurde INV-2026-00001 geloescht. Der Frachtsatz
1234567890 trug danach weiter `invoice_number: "INV-2026-00001"` — die Karte im
Warenausgang behauptete eine Rechnung, die es nicht mehr gab. Aufgeraeumt wurde
das von Hand; der Endpunkt tut es jetzt selbst.

Braucht `JWT_SECRET` im Environment, weil der Import `routes/` nachzieht
(CLAUDE.md §8).
"""
import asyncio
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("JWT_SECRET", "test-secret-fuer-den-import")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from models.user import User, UserRole  # noqa: E402
from routes.helpers import _state  # noqa: E402
from routes.invoices import delete_invoice, folgebelege_der_rechnung  # noqa: E402
from fastapi import HTTPException  # noqa: E402


class _Ergebnis:
    def __init__(self, modified_count):
        self.modified_count = modified_count


class _Sammlung:
    """Gerade so viel Mongo, wie der Endpunkt anfasst."""

    def __init__(self, docs=None):
        self.docs = list(docs or [])

    def _passt(self, doc, query):
        return all(doc.get(k) == v for k, v in query.items())

    async def find_one(self, query, _projection=None):
        return next((d for d in self.docs if self._passt(d, query)), None)

    def find(self, query, _projection=None):
        treffer = [d for d in self.docs if self._passt(d, query)]

        class _Cursor:
            async def to_list(self, _n):
                return treffer

        return _Cursor()

    async def update_one(self, query, update):
        doc = await self.find_one(query)
        if not doc:
            return _Ergebnis(0)
        doc.update(update["$set"])
        return _Ergebnis(1)

    async def update_many(self, query, update):
        treffer = [d for d in self.docs if self._passt(d, query)]
        for d in treffer:
            d.update(update["$set"])
        return _Ergebnis(len(treffer))

    async def delete_one(self, query):
        doc = await self.find_one(query)
        if doc:
            self.docs.remove(doc)
        return _Ergebnis(1 if doc else 0)

    async def count_documents(self, query):
        return len([d for d in self.docs if self._passt(d, query)])


class _Db:
    def __init__(self, **sammlungen):
        for name in ("invoices", "registered_freight", "credit_notes",
                     "dunning_processes", "commissions"):
            setattr(self, name, _Sammlung(sammlungen.get(name)))


ADMIN = User(id="u1", email="a@example.com", role=UserRole.ADMIN,
             first_name="A", last_name="B")

RECHNUNG = {"id": "r1", "invoice_number": "INV-2026-00001", "status": "draft",
            "invoice_type": "outgoing"}


def _lauf(db, rechnungs_id="r1"):
    _state.set_database(db)
    return asyncio.run(delete_invoice(rechnungs_id, ADMIN))


def test_die_fracht_zeigt_danach_auf_keine_rechnung_mehr():
    """Der Fall vom 2026-09-18, nachgestellt."""
    db = _Db(
        invoices=[dict(RECHNUNG)],
        registered_freight=[{"id": "f1", "freight_number": "1234567890",
                             "invoice_id": "r1", "invoice_number": "INV-2026-00001"}],
    )
    ergebnis = _lauf(db)
    assert ergebnis["frachten_ohne_rechnung"] == 1
    fracht = db.registered_freight.docs[0]
    assert fracht["invoice_id"] is None and fracht["invoice_number"] is None
    # Die Fracht selbst bleibt — sie ist ohne Rechnung vollstaendig gueltig.
    assert fracht["freight_number"] == "1234567890"
    assert db.invoices.docs == []


def test_fremde_frachten_bleiben_unberuehrt():
    """Geraeumt wird ueber die **ID**, nicht ueber die Nummer."""
    db = _Db(
        invoices=[dict(RECHNUNG)],
        registered_freight=[
            {"id": "f1", "invoice_id": "r1", "invoice_number": "INV-2026-00001"},
            {"id": "f2", "invoice_id": "r2", "invoice_number": "INV-2026-00003"},
        ],
    )
    assert _lauf(db)["frachten_ohne_rechnung"] == 1
    assert db.registered_freight.docs[1]["invoice_number"] == "INV-2026-00003"


def test_das_original_eines_stornos_zeigt_nicht_ins_leere():
    """Sonst bliebe die Rechnung dauerhaft kaputt.

    Ein Storno hat selbst den Status `sent` und ist damit loeschbar. Sein
    Original steht auf `storniert` — einem Endstand, aus dem `assert_aenderbar`
    keine Aenderung mehr zulaesst (§5.6a). Ein Verweis auf ein geloeschtes
    Dokument waere dort nicht mehr zu heilen.
    """
    db = _Db(invoices=[
        {"id": "s1", "invoice_number": "SR-2026-00001", "status": "sent",
         "invoice_type": "outgoing", "storno_of_invoice_id": "r9"},
        {"id": "r9", "invoice_number": "INV-2026-00009", "status": "storniert",
         "invoice_type": "outgoing", "storno_invoice_id": "s1",
         "storno_invoice_number": "SR-2026-00001"},
    ])
    ergebnis = _lauf(db, "s1")
    assert ergebnis["original_verweis_geloest"] == 1
    original = db.invoices.docs[0]
    assert original["storno_invoice_id"] is None
    assert original["storno_invoice_number"] is None
    # Der Vorgang hat stattgefunden - geloescht wurde das Dokument, nicht die
    # Stornierung. Ausserdem verhindert genau das ein zweites Storno.
    assert original["status"] == "storniert"


def test_ohne_verweise_passiert_nichts_ueberfluessiges():
    db = _Db(invoices=[dict(RECHNUNG)], registered_freight=[{"id": "f1"}])
    ergebnis = _lauf(db)
    assert ergebnis["frachten_ohne_rechnung"] == 0
    assert ergebnis["original_verweis_geloest"] == 0


def test_eine_provision_verhindert_das_loeschen():
    """`Commission.invoice_id` ist Pflichtfeld.

    Ohne die Rechnung behauptet die Provisionsabrechnung eine Beteiligung an
    einem Verkauf, den es nicht mehr gibt — sie zeigt dort „Unknown" statt
    einer Belegnummer. Die Provision stand bis 2026-09-18 nicht in der Liste
    der Folgebelege; das war eine Luecke.
    """
    db = _Db(invoices=[dict(RECHNUNG)],
             commissions=[{"id": "c1", "invoice_id": "r1", "commission_amount": 42.0}])
    with pytest.raises(HTTPException) as fehler:
        _lauf(db)
    assert fehler.value.status_code == 409
    assert "42.0" in fehler.value.detail
    # Und die Rechnung steht noch.
    assert len(db.invoices.docs) == 1


def test_folgebelege_nennen_jede_gattung():
    db = _Db(
        credit_notes=[{"original_invoice_id": "r1", "credit_note_number": "GS-1"}],
        dunning_processes=[{"invoice_id": "r1", "dunning_number": "MH-1"}],
        commissions=[{"invoice_id": "r1", "commission_amount": 10.0}],
    )
    treffer = asyncio.run(folgebelege_der_rechnung(db, {"id": "r1"}))
    assert "GS-1" in treffer and "MH-1" in treffer
    assert any("Provision" in t for t in treffer)


def test_nur_admins_duerfen_loeschen():
    db = _Db(invoices=[dict(RECHNUNG)])
    _state.set_database(db)
    mitarbeiter = User(id="u2", email="m@example.com", role=UserRole.EMPLOYEE,
                       first_name="M", last_name="N")
    with pytest.raises(HTTPException) as fehler:
        asyncio.run(delete_invoice("r1", mitarbeiter))
    assert fehler.value.status_code == 403
    assert len(db.invoices.docs) == 1
