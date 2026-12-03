"""
DB-Reset mit Demobestand (`POST /settings/reset-database`, `seed_mode`,
CLAUDE.md 5.16).

Geprueft wird:

* **ohne Datenbank**: `seed_modus` - `seed_mode` vor `seed_data`, ohne
  `seed_mode` der alte Vertrag (wahr -> basic, falsch -> none), ein
  unbekannter Wert ist 422.
* **gegen eine eigene, leere Datenbank** (Harnisch und Hilfen aus
  `test_demo_seed.py`; nie die Datenbank des laufenden Backends). Der Reset
  laeuft in-process ueber die echten Router, mit Attrappen fuer Mailversand
  und Netzwerk:
  - ein untaugliches `DEMO_PASSWORD` lehnt vor dem Loeschen ab (409, nichts
    geloescht), ein unbekannter Modus mit 422;
  - `seed_mode: demo` leert und legt den Demobestand an, die Antwort traegt
    `demo` (Mengen, Schritte, `zugaenge_aktiv`) und kein Passwort;
  - danach verlangt jeder Reset die starke Bestaetigung (gebuchte Rechnungen);
  - `seed_data` ohne `seed_mode` wirkt wie bisher;
  - ein gescheiterter Schritt ist ein 500 mit dem Hinweis auf die teilweise
    gefuellte Datenbank, ohne Adresse im Log.
"""
import json
import os

import pytest

os.environ.setdefault("JWT_SECRET", "d" * 40)

from test_demo_seed import (DEMO_PASSWORT, _admin_anlegen, _env, _lauf,  # noqa: E402,F401
                            mongo)


# ---------------------------------------------------------------------------
# Ohne Datenbank
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("rumpf, modus", [
    ({}, "basic"),
    ({"seed_data": True}, "basic"),
    ({"seed_data": False}, "none"),
    ({"seed_mode": "none", "seed_data": True}, "none"),
    ({"seed_mode": "basic", "seed_data": False}, "basic"),
    ({"seed_mode": "demo", "seed_data": True}, "demo"),
    ({"seed_mode": None, "seed_data": False}, "none"),
])
def test_seed_modus(rumpf, modus):
    from routes.settings import seed_modus

    assert seed_modus(rumpf) == modus


@pytest.mark.parametrize("wert", ["DEMO", "voll", "", 1, True])
def test_unbekannter_modus_ist_422(wert):
    from fastapi import HTTPException

    from routes.settings import seed_modus

    with pytest.raises(HTTPException) as fehler:
        seed_modus({"seed_mode": wert})
    assert fehler.value.status_code == 422


def test_pruefung_vor_dem_loeschen():
    """Passwort und Admin werden geprueft, bevor das erste `delete_many` laeuft."""
    import inspect

    from routes import settings

    quelle = inspect.getsource(settings.reset_database)
    assert quelle.index("passwort_fehler") < quelle.index("delete_many")
    assert quelle.index("seed_modus(") < quelle.index("delete_many")


# ---------------------------------------------------------------------------
# Gegen eine eigene Datenbank
# ---------------------------------------------------------------------------

_HARNISCH = r"""
import asyncio, importlib, json, logging, os, sys

logging.basicConfig(level=logging.INFO, stream=sys.stderr)

es = importlib.import_module("services.email_service")
async def _keine_mail(*a, **k):
    raise RuntimeError("send_email im Reset")
es.EmailService.send_email = _keine_mail

import httpx
async def _kein_netz(self, request):
    raise RuntimeError("Netzwerk im Reset: " + str(request.url))
httpx.AsyncHTTPTransport.handle_async_request = _kein_netz

from motor.motor_asyncio import AsyncIOMotorClient
from routes import set_database
from services.demo_seed import baue_app

if os.environ.get("SEED_FEHLER"):
    from services.demo_seed import stammdaten
    from services.demo_seed.motor import SeedFehler
    async def _scheitert(m, passwort=None):
        await m.db.customers.insert_one({"id": "halb", "company": "Halb angelegt"})
        raise SeedFehler("POST /api/customers als verkauf: 500 kunde@geheim-firma.de")
    stammdaten.anlegen = _scheitert


async def main():
    from routes.helpers.auth import create_access_token, token_version

    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    set_database(db)
    admin = await db.users.find_one({"role": "admin"})
    h = {"Authorization": "Bearer " + create_access_token({"sub": admin["id"]},
                                                          version=token_version(admin))}
    c = httpx.AsyncClient(transport=httpx.ASGITransport(app=baue_app()), base_url="http://t",
                          timeout=300)
    aus = []
    for schritt in json.loads(os.environ["SCHRITTE"]):
        if "env" in schritt:
            if schritt["env"] is None:
                os.environ.pop("DEMO_PASSWORD", None)
            else:
                os.environ["DEMO_PASSWORD"] = schritt["env"]
            continue
        if "kunde" in schritt:
            await db.customers.insert_one({"id": schritt["kunde"], "company": "Vorher da"})
            continue
        r = await c.post("/api/settings/reset-database", headers=h, json=schritt["rumpf"])
        kunden = await db.customers.count_documents({"is_internal_warehouse": {"$ne": True}})
        aus.append({"status": r.status_code, "antwort": r.json(), "kunden": kunden,
                    "rechnungen": await db.invoices.count_documents({}),
                    "marke": await db.demo_seed.find_one({}, {"_id": 0, "status": 1})})
    await c.aclose()
    print("ERGEBNIS " + json.dumps(aus, default=str))

asyncio.run(main())
"""


def _reset_lauf(url, name, schritte, **env):
    lauf = _lauf(["-c", _HARNISCH], _env(url, name, SCHRITTE=json.dumps(schritte), **env))
    assert lauf.returncode == 0, (lauf.stdout[-2000:], lauf.stderr[-4000:])
    zeile = next(z for z in lauf.stdout.splitlines() if z.startswith("ERGEBNIS "))
    return json.loads(zeile[len("ERGEBNIS "):]), lauf.stdout + lauf.stderr


def test_demobestand_ohne_passwort_und_folgereset(mongo):
    url, neue_db = mongo
    name, db = neue_db()
    _admin_anlegen(url, name)
    aus, text = _reset_lauf(url, name, [
        {"kunde": "vorher"},
        {"env": "zu-kurz"},
        {"rumpf": {"confirm": "RESET", "seed_mode": "demo"}},
        {"rumpf": {"confirm": "RESET", "seed_mode": "quatsch"}},
        {"env": None},
        {"rumpf": {"confirm": "RESET", "seed_mode": "demo", "seed_data": False}},
        {"rumpf": {"confirm": "RESET", "seed_mode": "none"}},
        {"rumpf": {"confirm": "RESET-INCLUDING-INVOICES", "seed_data": False}},
    ])
    kurz, quatsch, demo, gesperrt, leer = aus

    # Untaugliches Passwort: vor dem Loeschen abgelehnt, ohne das Passwort.
    assert kurz["status"] == 409, kurz
    assert "nichts gelöscht" in kurz["antwort"]["detail"]
    assert "DEMO_PASSWORD taugt nicht" in kurz["antwort"]["detail"]
    assert "zu-kurz" not in json.dumps(kurz["antwort"])
    assert kurz["kunden"] == 1

    assert quatsch["status"] == 422 and quatsch["kunden"] == 1

    # Demobestand: geleert und gefuellt, Zugaenge ohne Passwort deaktiviert.
    assert demo["status"] == 200, demo
    antwort = demo["antwort"]
    assert antwort["success"] is True
    assert antwort["demo"]["zugaenge_aktiv"] is False
    assert antwort["demo"]["mengen"]["kunden"] == 12
    assert antwort["demo"]["mengen"]["vorgaenge"] == 32
    assert antwort["demo"]["schritte"] > 30
    assert "Demobestand angelegt: 12 Kunden, 6 Lieferanten, 8 Produkte" in antwort["message"]
    assert "32 Vorgänge" in antwort["message"]
    assert antwort["details"]["customers"] == 1
    assert demo["kunden"] == 12 and demo["rechnungen"] > 0
    assert demo["marke"] == {"status": "fertig"}
    assert db.users.count_documents({"role": "employee", "is_active": False}) == 4

    # Nach dem Demobestand stehen gebuchte Rechnungen: das starke Wort.
    assert gesperrt["status"] == 409
    assert "RESET-INCLUDING-INVOICES" in gesperrt["antwort"]["detail"]
    assert gesperrt["kunden"] == 12

    # `seed_data: false` ohne `seed_mode` wie bisher: leer, Marke weg.
    assert leer["status"] == 200, leer
    assert "demo" not in leer["antwort"]
    assert leer["kunden"] == 0 and leer["rechnungen"] == 0 and leer["marke"] is None
    assert "zu-kurz" not in text


def test_demobestand_mit_passwort_und_beispieldaten_danach(mongo):
    url, neue_db = mongo
    name, db = neue_db()
    _admin_anlegen(url, name)
    aus, text = _reset_lauf(url, name, [
        {"rumpf": {"confirm": "RESET", "seed_mode": "demo"}},
        {"rumpf": {"confirm": "RESET-INCLUDING-INVOICES", "seed_mode": "basic"}},
    ], DEMO_PASSWORD=DEMO_PASSWORT)
    demo, basic = aus
    assert demo["status"] == 200, demo
    assert demo["antwort"]["demo"]["zugaenge_aktiv"] is True
    assert DEMO_PASSWORT not in json.dumps(demo["antwort"])
    assert DEMO_PASSWORT not in text
    assert db.users.count_documents({"role": "employee", "is_active": True}) == 4

    assert basic["status"] == 200, basic
    assert basic["kunden"] == 5 and basic["rechnungen"] == 0
    assert "demo" not in basic["antwort"]
    assert "5 Kunden, 5 Lieferanten, 5 Artikel" in basic["antwort"]["message"]


def test_gescheiterter_schritt_ist_500_mit_hinweis(mongo):
    url, neue_db = mongo
    name, db = neue_db()
    _admin_anlegen(url, name)
    aus, text = _reset_lauf(url, name, [
        {"rumpf": {"confirm": "RESET", "seed_mode": "demo"}},
    ], SEED_FEHLER="1")
    (fehler,) = aus
    assert fehler["status"] == 500, fehler
    detail = fehler["antwort"]["detail"]
    assert "teilweise gefüllt" in detail and "Reset wiederholen" in detail
    assert "geheim-firma" not in detail and "Traceback" not in detail
    # Die Marke bleibt auf "begonnen", der halbe Bestand steht.
    assert fehler["marke"] == {"status": "begonnen"} and fehler["kunden"] == 1
    # Im Log steht der Fehler, die Adresse nur als Domain.
    assert "Demobestand unvollstaendig" in text
    assert "kunde@geheim-firma.de" not in text and "…@geheim-firma.de" in text
