"""
Die Empfaengeradresse ueberlebt die Loeschung des Kunden nicht (AUDIT.md #83).

`belege_bereinigen` entfernte `contact_person` & Co. aus den Belegen. Das
Versandprotokoll fuehrt aber keines dieser Felder: die Klartextadresse des
Ansprechpartners in `sent_emails.recipient` (und in `co_recipients`) blieb
stehen, ebenso AB- und Rechnungsadresse am Laufzettel - obwohl sie am
Stammsatz gerade geloescht wurden.

Jetzt wird die Adresse im Protokoll auf ihre Domain gekuerzt (`…@firma.de`):
„ging ein Beleg an eine fremde Domain?" bleibt beantwortbar. Am Laufzettel
verschwinden beide Adressen.

Direkt gegen den Dienst auf einer Wegwerf-Datenbank.
"""
import asyncio
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

from routes.helpers import auskunft, loeschen  # noqa: E402

MONGO_URL = os.environ["MONGO_URL"]


def _mit_db(ablauf):
    async def _lauf():
        client = AsyncIOMotorClient(MONGO_URL, serverSelectionTimeoutMS=4000)
        name = "wawi_loeschadresse_test_" + uuid.uuid4().hex[:8]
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


def _mail(kunde_id, empfaenger, mit=()):
    return {"id": str(uuid.uuid4()), "document_type": "sales_quote", "document_id": "q1",
            "recipient": empfaenger, "co_recipients": list(mit), "herkunft": "stamm",
            "subject": "Angebot ANG-2026-00001", "sent_by": "u1",
            "sent_at": datetime.now(timezone.utc), "customer_id": kunde_id}


async def _kunde_mit_post(db):
    kunde = {"id": "k-" + uuid.uuid4().hex[:6], "customer_number": "K-2026-00077",
             "company": "Muster GmbH", "first_name": "Erika", "last_name": "Muster",
             "email_order_confirmation": "ab@muster.de", "email_invoices": "rechnung@muster.de"}
    fremd = {"id": "k-fremd", "customer_number": "K-2026-00078"}
    await db.customers.insert_many([kunde, dict(fremd)])
    await db.sales_quotes.insert_one({"id": "q1", "customer_id": kunde["id"],
                                      "contact_person": "Erika Muster", "notes": "gedruckt"})
    await db.running_sheets.insert_one({
        "id": "rs1", "quote_id": "q1", "customer_number": kunde["customer_number"],
        "order_confirmation_email": "ab@muster.de", "invoice_email": "rechnung@muster.de",
        "delivery_address": "Hafenstr. 1"})
    await db.sent_emails.insert_many([
        _mail(kunde["id"], "erika.muster@muster.de", ["einkauf@muster.de", "kollege@wawi.de"]),
        _mail(kunde["id"], "einkauf@muster.de", ["erika.muster@muster.de", "kollege@wawi.de"]),
        _mail(fremd["id"], "max@anderer.de"),
    ])
    return kunde


def test_loeschen_kuerzt_adressen_und_leert_den_laufzettel():
    async def ablauf(db):
        kunde = await _kunde_mit_post(db)
        ergebnis = await loeschen.loesche_geschaeftspartner(
            db, sammlung="customers", satz=kunde, fundstellen=auskunft.KUNDE,
            werte=[kunde["id"], kunde["customer_number"]], pseudonym=loeschen.kunde_pseudonym)
        mails = await db.sent_emails.find({}, {"_id": 0}).to_list(None)
        laufzettel = await db.running_sheets.find_one({"id": "rs1"}, {"_id": 0})
        angebot = await db.sales_quotes.find_one({"id": "q1"}, {"_id": 0})
        return ergebnis, mails, laufzettel, angebot, kunde

    ergebnis, mails, laufzettel, angebot, kunde = _mit_db(ablauf)
    assert ergebnis["art"] == "pseudonymisiert"
    eigene = [m for m in mails if m["customer_id"] == kunde["id"]]
    assert sorted(m["recipient"] for m in eigene) == ["…@muster.de", "…@muster.de"]
    for m in eigene:
        assert m["co_recipients"] and all(a.startswith("…@") for a in m["co_recipients"])
        assert "…@wawi.de" in m["co_recipients"]
    # Die Mail eines anderen Kunden bleibt unberuehrt.
    assert [m["recipient"] for m in mails if m["customer_id"] == "k-fremd"] == ["max@anderer.de"]
    # Laufzettel: Adressen weg, der Rest bleibt.
    assert "order_confirmation_email" not in laufzettel and "invoice_email" not in laufzettel
    assert laufzettel["delivery_address"] == "Hafenstr. 1"
    # Der Beleg wie bisher: Ansprechpartner weg, gedruckter Text bleibt.
    assert "contact_person" not in angebot and angebot["notes"] == "gedruckt"
    # Nirgends steht die Klartextadresse noch.
    alles = repr(mails) + repr(laufzettel)
    for adresse in ("erika.muster@", "einkauf@", "ab@muster.de", "rechnung@muster.de"):
        assert adresse not in alles, adresse


def test_zweiter_lauf_aendert_nichts():
    async def ablauf(db):
        kunde = await _kunde_mit_post(db)
        werte = [kunde["id"], kunde["customer_number"]]
        await loeschen.belege_bereinigen(db, auskunft.KUNDE, werte, ohne=("customers",))
        erst = await db.sent_emails.find({}, {"_id": 0}).sort("id").to_list(None)
        nochmal = await loeschen.belege_bereinigen(db, auskunft.KUNDE, werte, ohne=("customers",))
        dann = await db.sent_emails.find({}, {"_id": 0}).sort("id").to_list(None)
        return erst, dann, nochmal

    erst, dann, nochmal = _mit_db(ablauf)
    assert erst == dann
    assert "sent_emails" not in nochmal


def test_felder_nur_fuer_sammlungen_der_auskunft():
    """Was hier gekuerzt oder geleert wird, muss die Auskunft auch finden."""
    sammlungen = {f.sammlung for tabelle in (auskunft.KUNDE, auskunft.LIEFERANT)
                  for f in tabelle}
    for sammlung in list(loeschen.BELEG_GEHT_JE_SAMMLUNG) + list(loeschen.AUF_DOMAIN):
        assert sammlung in sammlungen, sammlung
