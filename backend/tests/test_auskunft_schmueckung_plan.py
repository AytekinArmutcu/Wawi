"""
Schmueckungen und Alt-Produktionsplan in Auskunft und Loeschen (AUDIT.md #117).

Zwei Sammlungen galten als „ohne Personenbezug" und fehlten deshalb in der
Auskunft und im Loeschen:

* `decorated_articles` - kundenspezifische Schmueckungen, mit Kunden-ID und
  Kundenname, dazu der **Klarname** des anlegenden Mitarbeiters;
* `production_plan` - Altbestand, jeder Eintrag mit Kundenname und -nummer.

Unit-Teil direkt gegen die Helfer auf einer Wegwerf-Datenbank, dazu ein
Integrationsteil gegen die laufende API (Schmueckung anlegen und bearbeiten).
"""
import asyncio
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

from routes.helpers import auskunft, loeschen  # noqa: E402

MONGO_URL = os.environ["MONGO_URL"]
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30


def _mit_db(ablauf):
    async def _lauf():
        client = AsyncIOMotorClient(MONGO_URL, serverSelectionTimeoutMS=4000)
        name = "wawi_schmueckung_test_" + uuid.uuid4().hex[:8]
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


async def _kunde(db, mit_plan=True):
    kunde = {"id": "k-" + uuid.uuid4().hex[:6], "customer_number": "K-2026-00123",
             "company": "Muster GmbH"}
    await db.customers.insert_one(dict(kunde))
    await db.decorated_articles.insert_one({
        "id": "d1", "decorated_number": "VA-1", "decoration_name": "Logo oben",
        "customer_id": kunde["id"], "customer_name": "Muster GmbH",
        "decorations": {"print_sides": "nur oben"},
        "created_by": "u1", "created_by_name": "Erika Beispiel"})
    if mit_plan:
        await db.production_plan.insert_one({
            "id": "pp1", "customer_number": kunde["customer_number"],
            "customer_name": "Muster GmbH", "delivery_week": 40})
    return kunde


def test_kundenauskunft_findet_beide():
    async def ablauf(db):
        kunde = await _kunde(db)
        return await auskunft.sammle(db, auskunft.KUNDE, [kunde["id"], kunde["customer_number"]])

    daten, _ = _mit_db(ablauf)
    assert daten["decorated_articles"]["eintraege"][0]["decoration_name"] == "Logo oben"
    assert daten["production_plan"]["eintraege"][0]["id"] == "pp1"
    # Der Klarname des Mitarbeiters geht nicht an den Kunden (#116).
    assert "Erika Beispiel" not in repr(daten)


def test_mitarbeiterauskunft_findet_die_schmueckung():
    async def ablauf(db):
        await _kunde(db, mit_plan=False)
        await db.users.insert_one({"id": "u1", "email": "erika@wawi.de"})
        return await auskunft.sammle(db, auskunft.MITARBEITER, ["u1", "erika@wawi.de"])

    daten, _ = _mit_db(ablauf)
    kopf = daten["decorated_articles"]["eintraege"][0]
    assert kopf["id"] == "d1"
    assert "decorations" not in kopf, "nur der Belegkopf"


def test_loeschen_nimmt_die_schmueckungen_mit():
    async def ablauf(db):
        kunde = await _kunde(db, mit_plan=False)
        ergebnis = await loeschen.loesche_geschaeftspartner(
            db, sammlung="customers", satz=kunde, fundstellen=auskunft.KUNDE,
            werte=[kunde["id"], kunde["customer_number"]], pseudonym=loeschen.kunde_pseudonym)
        return ergebnis, await db.decorated_articles.count_documents({})

    ergebnis, rest = _mit_db(ablauf)
    assert rest == 0
    # Schmueckungen sind keine Belege: ohne weitere Spuren ist der Kunde ganz weg.
    assert ergebnis["art"] == "geloescht"
    assert ergebnis["entfernt"]["decorated_articles"] == 1


def test_alter_produktionsplan_haelt_den_kunden_als_beleg():
    async def ablauf(db):
        kunde = await _kunde(db)
        return await loeschen.loesche_geschaeftspartner(
            db, sammlung="customers", satz=kunde, fundstellen=auskunft.KUNDE,
            werte=[kunde["id"], kunde["customer_number"]], pseudonym=loeschen.kunde_pseudonym)

    ergebnis = _mit_db(ablauf)
    assert ergebnis["art"] == "pseudonymisiert"
    assert "production_plan" in ergebnis["belege"]


# ---------------------------------------------------------------------------
# Gegen die laufende API: kein Klarname mehr am Datensatz
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def admin():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    s.me = r.json()["user"]["id"]
    return s


def test_schmueckung_speichert_nur_die_id(admin):
    daten = {"customer_id": "k-" + uuid.uuid4().hex[:6], "decoration_name": "Test " + uuid.uuid4().hex[:6],
             "decorations": {"material": "recycelt"},
             "created_by": "jemand-anderes", "created_by_name": "Falscher Name"}
    r = admin.post(f"{BASE_URL}/api/decorated-articles", json=daten, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    neu = r.json()
    try:
        assert neu["created_by"] == admin.me
        assert neu["created_by_name"] is None
        r = admin.put(f"{BASE_URL}/api/decorated-articles/{neu['id']}", timeout=TIMEOUT,
                      json={**daten, "decorations": {"material": "neu"}})
        assert r.status_code == 200, r.text
        assert r.json()["created_by"] == admin.me and r.json()["created_by_name"] is None
    finally:
        admin.delete(f"{BASE_URL}/api/decorated-articles/{neu['id']}", timeout=TIMEOUT)
