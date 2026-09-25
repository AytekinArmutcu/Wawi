"""
Die Kunden- und Lieferantenauskunft gibt keine Daten Dritter heraus
(AUDIT.md #115, #116).

Die Auskunft nach Art. 15 geht an den Kunden bzw. Lieferanten hinaus. Sie
enthielt:

* #115 - Provisionssatz, Provisionsbetrag und den Handelsvertreter zu seinen
  Rechnungen: eine Angabe ueber eine andere Person und eine
  Kalkulationsgroesse;
* #116 - die E-Mail-Adressen eigener Mitarbeiter (`user_email` in
  Alt-Eintraegen der Aenderungshistorie) und den zustaendigen
  Vertriebsmitarbeiter (`sales_representative`).

Direkt gegen `auskunft.sammle` auf einer Wegwerf-Datenbank.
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

from routes.helpers import auskunft  # noqa: E402

MONGO_URL = os.environ["MONGO_URL"]
MITARBEITER = "vertrieb.meier@wawi-firma.de"


def _mit_db(ablauf):
    async def _lauf():
        client = AsyncIOMotorClient(MONGO_URL, serverSelectionTimeoutMS=4000)
        name = "wawi_auskunft_dritte_" + uuid.uuid4().hex[:8]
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


def test_kundenauskunft_ohne_mitarbeiter_und_provision():
    async def ablauf(db):
        kid, knr = "k-" + uuid.uuid4().hex[:6], "K-2026-00099"
        await db.customers.insert_one({"id": kid, "customer_number": knr, "company": "Muster GmbH",
                                       "sales_representative": "Herr Meier (Vertrieb)"})
        await db.order_confirmations.insert_one({
            "id": "ab1", "customer_id": kid, "confirmation_number": "AB-2026-00001",
            "created_at": datetime.now(timezone.utc),
            "audit_log": [{"action": "created", "user_id": "u1", "user_email": MITARBEITER}]})
        await db.invoices.insert_one({"id": "r1", "customer_id": kid, "invoice_number": "AR-2026-00001",
                                      "audit_log": [{"user_email": MITARBEITER}]})
        await db.commissions.insert_one({
            "id": "p1", "customer_id": kid, "invoice_id": "r1", "partner_id": "hv1",
            "partner_name": "Handelsvertretung Schulz", "commission_rate": 3.0,
            "commission_amount": 123.45, "invoice_amount": 4115.0, "status": "calculated"})
        return await auskunft.sammle(db, auskunft.KUNDE, [kid, knr])

    daten, _ = _mit_db(ablauf)
    alles = repr(daten)
    for verboten in (MITARBEITER, "Herr Meier", "Handelsvertretung Schulz", "123.45", "hv1"):
        assert verboten not in alles, verboten
    # Was zum Kunden gehoert, bleibt.
    provision = daten["commissions"]["eintraege"][0]
    assert provision["invoice_id"] == "r1" and provision["invoice_amount"] == 4115.0
    # Wie beim Einkaufspreis: das Feld bleibt als Hinweis stehen, der Wert nicht.
    assert str(provision["commission_rate"]).startswith("<Inhalt nicht Teil der Auskunft")
    assert daten["customers"]["eintraege"][0]["company"] == "Muster GmbH"
    assert daten["order_confirmations"]["eintraege"][0]["audit_log"][0]["user_id"] == "u1"


def test_lieferantenauskunft_ohne_mitarbeiter():
    async def ablauf(db):
        await db.suppliers.insert_one({"id": "l1", "name": "Folien AG"})
        await db.purchase_orders.insert_one({
            "id": "b1", "supplier_id": "l1", "order_number": "BEST-2026-00001",
            "audit_log": [{"user_email": MITARBEITER, "action": "ordered"}]})
        return await auskunft.sammle(db, auskunft.LIEFERANT, ["l1"])

    daten, _ = _mit_db(ablauf)
    assert MITARBEITER not in repr(daten)
    assert daten["purchase_orders"]["eintraege"][0]["audit_log"][0]["action"] == "ordered"


def test_jede_fundstelle_beider_tabellen_filtert_mitarbeiter():
    """Auch eine spaeter ergaenzte Fundstelle - die Tabellen werden umgebaut."""
    for tabelle in (auskunft.KUNDE, auskunft.LIEFERANT):
        for f in tabelle:
            assert set(auskunft.MITARBEITERANGABEN) <= set(f.intern), f.sammlung


def test_eigene_auskunft_des_handelsvertreters_bleibt_vollstaendig():
    """Seine Provision ist *seine* Angabe - in seiner Auskunft steht sie."""
    fundstelle = next(f for f in auskunft.PARTNER if f.sammlung == "commissions")
    assert "commission_amount" not in fundstelle.intern
