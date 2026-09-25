"""
Das Versandprotokoll bekommt eine Aufbewahrungsfrist (AUDIT.md #120).

`sent_emails` haelt Empfaengeradresse, Betreff und Anhangsnamen jeder
versandten Mail fest (CLAUDE.md 5.9a) - bis 2026-09-25 unbegrenzt, ohne jeden
Mechanismus, das zu aendern. Die Frist selbst ist eine Entscheidung des
Betreibers; der Code stellt nur den Weg bereit:
`SENT_EMAILS_AUFBEWAHRUNG_TAGE` -> ablaufender Index `sent_email_frist` auf
`sent_at`. Leer heisst wie bisher: nichts laeuft ab.

Geprueft wird:

* das Lesen der Variablen, auch was abgelehnt wird,
* der Index-Lebenslauf gegen eine Wegwerf-Datenbank (anlegen, aendern,
  entfernen, unveraendert lassen),
* dass MongoDB tatsaechlich loescht - ein alter Eintrag verschwindet, ein
  frischer bleibt (dauert bis zu einer Minute, so oft laeuft der Abraeumer),
* der Start: `SENT_EMAILS_AUFBEWAHRUNG_TAGE` wirkt, ein unlesbarer Wert haelt
  ihn an,
* die Weitergabe der Variablen im Server-Stack.

Dass das auch als `wawi_app` (nur `readWrite`, AUDIT.md #119) geht, prueft
`test_mongo_app_nutzer.py` gegen einen Wegwerf-Container.
"""
import asyncio
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

os.environ.setdefault("JWT_SECRET", "frist-test-" + "x" * 30)

BACKEND = Path(__file__).resolve().parents[1]
WURZEL = BACKEND.parent
sys.path.insert(0, str(BACKEND))

from routes.helpers.versand import (FRIST_INDEX, FRIST_VARIABLE,  # noqa: E402
                                    aufbewahrung_tage, protokolliere,
                                    versandprotokoll_frist)

MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")


# ---------------------------------------------------------------------------
# Die Variable
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("wert", [None, "", "   "])
def test_leer_heisst_keine_frist(wert):
    assert aufbewahrung_tage(wert) is None


@pytest.mark.parametrize("wert,tage", [("2192", 2192), (" 30 ", 30), ("1", 1)])
def test_ganze_tage_werden_gelesen(wert, tage):
    assert aufbewahrung_tage(wert) == tage


@pytest.mark.parametrize("wert", ["0", "-1", "6 Jahre", "2.5", "sechs", "1e3"])
def test_unlesbares_wird_abgelehnt(wert):
    with pytest.raises(ValueError, match=FRIST_VARIABLE):
        aufbewahrung_tage(wert)


# ---------------------------------------------------------------------------
# Der Index
# ---------------------------------------------------------------------------

@pytest.fixture
def db():
    from motor.motor_asyncio import AsyncIOMotorClient
    from pymongo import MongoClient
    from pymongo.errors import PyMongoError

    try:
        MongoClient(MONGO_URL, serverSelectionTimeoutMS=3000).admin.command("ping")
    except PyMongoError as exc:
        pytest.skip(f"Keine MongoDB erreichbar: {exc}")
    name = "wawi_frist_test_" + uuid.uuid4().hex[:8]
    schleife = asyncio.new_event_loop()
    client = AsyncIOMotorClient(MONGO_URL, io_loop=schleife)
    try:
        yield schleife, client[name]
    finally:
        schleife.run_until_complete(client.drop_database(name))
        client.close()
        schleife.close()


def _index(schleife, db):
    return schleife.run_until_complete(db.sent_emails.index_information()).get(FRIST_INDEX)


def test_der_index_folgt_der_frist(db):
    schleife, datenbank = db

    def frist(tage):
        return schleife.run_until_complete(versandprotokoll_frist(datenbank, tage))

    assert frist(None) == "keine"
    assert _index(schleife, datenbank) is None

    assert frist(2192) == "angelegt"
    index = _index(schleife, datenbank)
    assert index["key"] == [("sent_at", 1)]
    assert index["expireAfterSeconds"] == 2192 * 86400

    assert frist(2192) == "unveraendert"
    assert frist(30) == "geaendert"
    assert _index(schleife, datenbank)["expireAfterSeconds"] == 30 * 86400

    assert frist(None) == "entfernt"
    assert _index(schleife, datenbank) is None
    # Die uebrigen Indizes bleiben unberuehrt - hier ist nur _id_ uebrig.
    assert set(schleife.run_until_complete(datenbank.sent_emails.index_information())) == {"_id_"}


def test_mongodb_loescht_alte_eintraege_und_behaelt_frische(db):
    """Der echte Schreiber, ein Eintrag zurueckdatiert - dann wartet der Test
    auf den Abraeumer von MongoDB (laeuft alle 60 Sekunden)."""
    schleife, datenbank = db

    def eintrag(nummer):
        return schleife.run_until_complete(protokolliere(
            datenbank, belegart="sales_quote", beleg_id=f"q-{nummer}", belegnummer=nummer,
            empfaenger="kunde@example.com", herkunft="stamm", betreff="Angebot",
            anhaenge=[], nutzer_id="u-1", kunde_id="k-1"))

    alt, frisch = eintrag("ANG-ALT"), eintrag("ANG-NEU")
    schleife.run_until_complete(datenbank.sent_emails.update_one(
        {"id": alt["id"]}, {"$set": {"sent_at": datetime.now(timezone.utc) - timedelta(days=40)}}))
    schleife.run_until_complete(versandprotokoll_frist(datenbank, 30))

    ende = time.monotonic() + 150
    while time.monotonic() < ende:
        if schleife.run_until_complete(datenbank.sent_emails.count_documents({"id": alt["id"]})) == 0:
            break
        time.sleep(3)
    else:
        pytest.fail("der zurueckdatierte Eintrag ist nach 150 s noch da")
    assert schleife.run_until_complete(
        datenbank.sent_emails.count_documents({"id": frisch["id"]})) == 1


# ---------------------------------------------------------------------------
# Der Start
# ---------------------------------------------------------------------------

_START = r"""
import server
from starlette.testclient import TestClient
with TestClient(server.app) as c:
    print("health", c.get("/health").status_code)
"""


def _starten(db_name, frist):
    env = {**os.environ, "MONGO_URL": MONGO_URL, "DB_NAME": db_name,
           "JWT_SECRET": "f" * 40, "RESEND_API_KEY": "", FRIST_VARIABLE: frist}
    return subprocess.run([sys.executable, "-c", _START], cwd=BACKEND, env=env,
                          capture_output=True, text=True, encoding="utf-8", timeout=180)


def test_der_start_setzt_die_frist_und_lehnt_unsinn_ab():
    from pymongo import MongoClient
    from pymongo.errors import PyMongoError

    try:
        MongoClient(MONGO_URL, serverSelectionTimeoutMS=3000).admin.command("ping")
    except PyMongoError as exc:
        pytest.skip(f"Keine MongoDB erreichbar: {exc}")
    db_name = "wawi_frist_start_" + uuid.uuid4().hex[:8]
    client = MongoClient(MONGO_URL)
    try:
        lauf = _starten(db_name, "2192")
        assert lauf.returncode == 0 and "health 200" in lauf.stdout, lauf.stderr[-3000:]
        index = client[db_name].sent_emails.index_information()[FRIST_INDEX]
        assert index["expireAfterSeconds"] == 2192 * 86400

        lauf = _starten(db_name, "")
        assert lauf.returncode == 0, lauf.stderr[-3000:]
        assert FRIST_INDEX not in client[db_name].sent_emails.index_information()

        lauf = _starten(db_name, "6 Jahre")
        assert lauf.returncode != 0, "ein unlesbarer Wert darf den Start nicht passieren"
        assert FRIST_VARIABLE in lauf.stderr
    finally:
        client.drop_database(db_name)
        client.close()


def test_der_server_stack_reicht_die_variable_durch():
    compose = (WURZEL / "docker-compose.server.yml").read_text(encoding="utf-8")
    assert f"{FRIST_VARIABLE}: ${{{FRIST_VARIABLE}:-}}" in compose
    vorlage = (WURZEL / "deploy" / "server.env.example").read_text(encoding="utf-8")
    assert f"\n{FRIST_VARIABLE}=\n" in vorlage.replace("\r\n", "\n"), \
        "die Vorlage soll die Variable leer fuehren - die Frist legt der Betreiber fest"
