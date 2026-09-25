"""
Start und Ende laufen ueber `lifespan`, nicht mehr ueber `@app.on_event`.

`on_event` ist seit FastAPI 0.93 veraltet, schrieb bei jedem Start eine
Warnung, und ein kuenftiges Update entfernt es. Dann liefen weder die
Start-Indizes (#101, #86, #87 …) noch der Worker fuer geplante Sendungen - und
nichts meldete es.

Geprueft wird:

* ein **Sucher**: kein `@app.on_event` mehr, `FastAPI(..., lifespan=lifespan)`,
* ein **echter Lauf** in einem eigenen Prozess gegen eine Wegwerf-Datenbank:
  der Start legt Lager-Kunde und Indizes an, der Worker laeuft, am Ende ist er
  beendet und der Client geschlossen - und es erscheint keine Warnung zu
  `on_event`.
"""
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
SERVER = BACKEND / "server.py"


def _codezeilen():
    return [z for z in SERVER.read_text(encoding="utf-8").splitlines()
            if z.strip() and not z.lstrip().startswith("#")]


def test_kein_on_event_mehr():
    treffer = [z for z in _codezeilen() if re.match(r"\s*@app\.on_event", z)]
    assert not treffer, treffer


def test_die_app_bekommt_den_lifespan():
    quelle = SERVER.read_text(encoding="utf-8")
    assert re.search(r"app = FastAPI\((?:[^()]|\([^()]*\))*lifespan=lifespan", quelle)
    assert "await startup_event()" in quelle and "await shutdown_event()" in quelle


_LAUF = r"""
import json, sys, warnings
warnings.simplefilter("always")
gefangen = []
warnings.showwarning = lambda m, *a, **k: gefangen.append(str(m))
import server
from starlette.testclient import TestClient
aus = {}
with TestClient(server.app) as c:
    aus["health"] = c.get("/health").status_code
    task = server.app.state.scheduler_task
    aus["worker_laeuft"] = not task.done()
aus["worker_beendet"] = task.done()
aus["on_event_warnung"] = [w for w in gefangen if "on_event" in w]
print(json.dumps(aus))
"""


def test_start_und_ende_ueber_lifespan():
    from pymongo import MongoClient
    from pymongo.errors import PyMongoError

    mongo_url = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
    try:
        MongoClient(mongo_url, serverSelectionTimeoutMS=3000).admin.command("ping")
    except PyMongoError as exc:
        pytest.skip(f"Keine MongoDB erreichbar: {exc}")
    db_name = "wawi_lifespan_test_" + uuid.uuid4().hex[:8]
    env = {**os.environ, "MONGO_URL": mongo_url, "DB_NAME": db_name,
           "JWT_SECRET": "l" * 40, "RESEND_API_KEY": ""}
    try:
        lauf = subprocess.run([sys.executable, "-c", _LAUF], cwd=BACKEND, env=env,
                              capture_output=True, text=True, encoding="utf-8", timeout=180)
        assert lauf.returncode == 0, lauf.stderr[-3000:]
        aus = json.loads(lauf.stdout.strip().splitlines()[-1])
        assert aus["health"] == 200
        assert aus["worker_laeuft"], "der Worker ist nicht gestartet"
        assert aus["worker_beendet"], "der Worker lief nach dem Ende weiter (#125)"
        assert aus["on_event_warnung"] == [], aus["on_event_warnung"]

        db = MongoClient(mongo_url)[db_name]
        assert db.customers.count_documents({"is_internal_warehouse": True}) == 1, \
            "der Start hat den Lager-Kunden nicht angelegt"
        assert "user_email" in db.users.index_information(), "Start-Indizes fehlen"
    finally:
        MongoClient(mongo_url).drop_database(db_name)
