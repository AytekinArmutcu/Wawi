"""
Die Pseudonymisierung eines Mitarbeiters erfasst auch Altbelege (AUDIT.md #90).

Altbelege tragen statt der Nutzer-ID die **E-Mail-Adresse** (AUDIT.md #35):
`created_by`/`updated_by` der Bestellung, `audit_log[].user_email`,
`uploaded_by` der Eingangsrechnung, `created_by_email` an Musterbewegungen,
`changed_by` im Statusverlauf der Fracht. Dazu stehen Klarnamen als Kopie
neben der Kennung: `uploaded_by_name` an Kundendateien, `created_by_name` an
alten Schmueckungen.

Die Auskunft sucht die Adressen, `loesche_mitarbeiter` fasste nur den Satz in
`users` an. Solange `migrate_nutzer_ids` nicht gelaufen war, stand die Adresse
eines ausgeschiedenen Mitarbeiters danach weiter in den Belegen.

Direkt gegen den Dienst auf einer Wegwerf-Datenbank.
"""
import asyncio
import inspect
import json
import os
import re
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

from routes.helpers import auskunft, loeschen  # noqa: E402

MONGO_URL = os.environ["MONGO_URL"]

ALT = {"id": "u-alt-" + uuid.uuid4().hex[:6], "email": "hans.alt@firma-test.example.com",
       "first_name": "Hans", "last_name": "Altmann", "role": "employee", "is_active": True,
       "password_hash": "x"}
ANDERE = {"id": "u-andere-" + uuid.uuid4().hex[:6], "email": "eva.anders@firma-test.example.com",
          "first_name": "Eva", "last_name": "Anders", "role": "employee", "is_active": True,
          "password_hash": "x"}


def _mit_db(ablauf):
    async def _lauf():
        client = AsyncIOMotorClient(MONGO_URL, serverSelectionTimeoutMS=4000)
        name = "wawi_mitarbeiterloeschen_test_" + uuid.uuid4().hex[:8]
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


def _belege(nutzer: dict) -> dict:
    """Je Sammlung ein Altbeleg, wie ihn der Code vor #35 geschrieben hat."""
    adresse, kennung = nutzer["email"], nutzer["id"]
    name = f"{nutzer['first_name']} {nutzer['last_name']}"
    return {
        "purchase_orders": {"created_by": adresse, "updated_by": adresse,
                            "audit_log": [{"user_email": adresse, "field": "quantity"},
                                          {"user_id": "u-dritter", "field": "price"}]},
        "order_confirmations": {"created_by": kennung,
                                "audit_log": [{"user_email": adresse, "field": "quantity"}]},
        "incoming_invoices": {"uploaded_by": adresse},
        "invoices": {"created_by": adresse},
        "sample_movements": {"created_by": kennung, "created_by_email": adresse},
        "registered_freight": {"created_by": kennung,
                               "outgoing_status_history": [{"changed_by": adresse,
                                                            "to_status": "ready"}]},
        "customer_files": {"uploaded_by": kennung, "uploaded_by_name": name},
        "decorated_articles": {"created_by": adresse, "created_by_name": name},
    }


async def _anlegen(db):
    await db.users.insert_many([dict(ALT), dict(ANDERE)])
    for nutzer in (ALT, ANDERE):
        for sammlung, beleg in _belege(nutzer).items():
            await db[sammlung].insert_one({"id": f"{sammlung}-{nutzer['id']}", **beleg})


async def _alles(db) -> str:
    """Der Inhalt aller Sammlungen ausser `users` als Text."""
    teile = []
    for sammlung in sorted(await db.list_collection_names()):
        if sammlung == "users":
            continue
        async for doc in db[sammlung].find({}, {"_id": 0}):
            teile.append(json.dumps(doc, default=str, ensure_ascii=False))
    return "\n".join(teile)


def test_adresse_und_name_verschwinden_aus_allen_altbelegen():
    async def ablauf(db):
        await _anlegen(db)
        ergebnis = await loeschen.loesche_mitarbeiter(db, dict(ALT))
        return ergebnis, await _alles(db)

    ergebnis, inhalt = _mit_db(ablauf)
    assert ergebnis["art"] == "pseudonymisiert"
    assert ALT["email"] not in inhalt, "die Adresse steht noch in einem Altbeleg"
    assert "Hans Altmann" not in inhalt, "der Klarname steht noch neben der Kennung"


def test_wer_es_war_bleibt_als_kennung():
    async def ablauf(db):
        await _anlegen(db)
        await loeschen.loesche_mitarbeiter(db, dict(ALT))
        return (await db.purchase_orders.find_one({"id": f"purchase_orders-{ALT['id']}"}),
                await db.registered_freight.find_one({"id": f"registered_freight-{ALT['id']}"}),
                await db.sample_movements.find_one({"id": f"sample_movements-{ALT['id']}"}))

    bestellung, fracht, bewegung = _mit_db(ablauf)
    assert bestellung["created_by"] == ALT["id"] and bestellung["updated_by"] == ALT["id"]
    assert bestellung["audit_log"][0] == {"user_id": ALT["id"], "field": "quantity"}
    assert bestellung["audit_log"][1] == {"user_id": "u-dritter", "field": "price"}
    assert fracht["outgoing_status_history"][0]["changed_by"] == ALT["id"]
    assert "created_by_email" not in bewegung and bewegung["created_by"] == ALT["id"]


def test_die_belege_anderer_mitarbeiter_bleiben_unberuehrt():
    async def ablauf(db):
        await _anlegen(db)
        vorher = {s: await db[s].find_one({"id": f"{s}-{ANDERE['id']}"}, {"_id": 0})
                  for s in _belege(ANDERE)}
        await loeschen.loesche_mitarbeiter(db, dict(ALT))
        nachher = {s: await db[s].find_one({"id": f"{s}-{ANDERE['id']}"}, {"_id": 0})
                   for s in _belege(ANDERE)}
        return vorher, nachher

    vorher, nachher = _mit_db(ablauf)
    assert vorher == nachher


def test_die_auskunft_findet_die_belege_auch_danach():
    """Nach dem Umstellen steht dort die ID - die Auskunft muss sie finden,
    auch in den Verlaeufen (`audit_log.user_id`, `changed_by`)."""
    async def ablauf(db):
        await _anlegen(db)
        await loeschen.loesche_mitarbeiter(db, dict(ALT))
        daten, _ = await auskunft.sammle(db, auskunft.MITARBEITER, [ALT["id"]])
        return daten

    daten = _mit_db(ablauf)
    for sammlung in _belege(ALT):
        assert sammlung in daten, f"{sammlung} fehlt in der Auskunft nach dem Loeschen"


def test_zweiter_lauf_aendert_nichts():
    async def ablauf(db):
        await _anlegen(db)
        await loeschen.loesche_mitarbeiter(db, dict(ALT))
        return await loeschen.adressen_durch_kennung(db, auskunft.MITARBEITER, dict(ALT))

    assert _mit_db(ablauf) == {}


def test_das_umstellen_laeuft_ueber_die_auskunftstabelle():
    """Keine eigene Sammlungsliste - dieselbe Regel wie beim Kunden."""
    quelle = inspect.getsource(loeschen.adressen_durch_kennung)
    code = "\n".join(z for z in quelle.splitlines() if not z.lstrip().startswith("#"))
    assert "for fundstelle in fundstellen" in code
    assert not re.findall(r"db\.([a-z_]{4,})\.", code)
    assert "auskunft.MITARBEITER" in inspect.getsource(loeschen.loesche_mitarbeiter)


def test_namensfelder_nur_fuer_sammlungen_der_auskunft():
    felder = {f.sammlung: f.felder for f in auskunft.MITARBEITER}
    for sammlung, (kennung, _) in loeschen.NAME_NEBEN_KENNUNG.items():
        assert kennung in felder.get(sammlung, ()), f"{sammlung}.{kennung} fehlt in MITARBEITER"


def test_punkt_pfade_sind_verlaeufe():
    """`_adress_update` behandelt einen Punkt-Pfad als Array. Ein
    verschachteltes Objekt dort ergaebe einen Fehler beim Loeschen."""
    erlaubt = {"audit_log", "outgoing_status_history", "stock_movements",
               "items.stock_picks"}
    for fundstelle in auskunft.MITARBEITER:
        for feld in fundstelle.felder:
            if "." in feld:
                assert feld.rsplit(".", 1)[0] in erlaubt, f"{fundstelle.sammlung}.{feld}"
