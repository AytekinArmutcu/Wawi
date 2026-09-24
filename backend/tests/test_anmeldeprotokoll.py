"""
Anmeldungen hinterlassen eine Spur (AUDIT.md #79).

Der Login schrieb keine einzige Logzeile - weder bei Erfolg noch beim
Fehlversuch noch beim Greifen der Sperre. Nach einem Vorfall liess sich nicht
beantworten, wer sich wann angemeldet oder wer Passwoerter durchprobiert hat.

Die Tests laufen im Prozess gegen eine Ersatz-Datenbank und lesen das Log
ueber `caplog` mit. Geprueft wird auch die Datensparsamkeit: keine
E-Mail-Adresse, und eine unbekannte Adresse nur als Fingerabdruck.
"""
import logging
import os
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers import _state  # noqa: E402
from routes.helpers.auth import hash_password  # noqa: E402
from routes.helpers.rate_limit import (  # noqa: E402
    login_account_global_limiter, login_account_limiter, login_ip_limiter,
    password_change_limiter,
)

PASSWORT = "Richtiges-Passwort-79"
HASH = hash_password(PASSWORT)


class _Users:
    def __init__(self, nutzer):
        self.nutzer = nutzer

    async def find_one(self, filter_, projektion=None, **kw):
        for n in self.nutzer:
            if all(n.get(k) == v for k, v in filter_.items()):
                return dict(n)
        return None


class _DB:
    def __init__(self, nutzer):
        self.users = _Users(nutzer)


@pytest.fixture
def umgebung(caplog):
    adresse = f"anna-{uuid.uuid4().hex[:6]}@firma.de"
    nutzer = {"id": "nutzer-anna", "email": adresse, "password_hash": HASH,
              "role": "employee", "is_active": True, "first_name": "Anna"}
    # Erst importieren: der erste Import von `server` setzt die echte Datenbank.
    from starlette.testclient import TestClient
    from server import app
    vorher = _state.get_db()
    _state.set_database(_DB([nutzer]))
    for limiter in (login_ip_limiter, login_account_limiter, login_account_global_limiter,
                    password_change_limiter):
        limiter.clear()

    client = TestClient(app)
    caplog.set_level(logging.INFO, logger="wawi.anmeldung")
    yield client, adresse, caplog
    _state.set_database(vorher)
    for limiter in (login_ip_limiter, login_account_limiter, login_account_global_limiter,
                    password_change_limiter):
        limiter.clear()


def _zeilen(caplog):
    return [r.getMessage() for r in caplog.records if r.name == "wawi.anmeldung"]


def test_erfolg_steht_mit_nutzer_id_im_log(umgebung):
    client, adresse, caplog = umgebung
    r = client.post("/api/auth/login", json={"email": adresse, "password": PASSWORT})
    assert r.status_code == 200, r.text
    zeilen = _zeilen(caplog)
    assert zeilen == ["Anmeldung erfolgreich nutzer=nutzer-anna"]


def test_falsches_passwort_mit_herkunft(umgebung):
    client, adresse, caplog = umgebung
    r = client.post("/api/auth/login", json={"email": adresse, "password": "falsch-falsch-1"})
    assert r.status_code == 401
    zeile, = _zeilen(caplog)
    assert zeile.startswith("Anmeldung fehlgeschlagen grund=passwort ip=")
    assert zeile.endswith("konto=nutzer-anna")


def test_unbekannte_adresse_nur_als_fingerabdruck(umgebung):
    """Im Adressfeld landet gelegentlich das Passwort - es darf nie im Log stehen."""
    client, _, caplog = umgebung
    versehen = "MeinGeheimesPasswort!2026"
    client.post("/api/auth/login", json={"email": f"{versehen}@x.de", "password": "egal-egal-12"})
    client.post("/api/auth/login", json={"email": f"{versehen}@x.de", "password": "egal-egal-12"})
    zeilen = _zeilen(caplog)
    assert len(zeilen) == 2 and all("grund=unbekannt" in z for z in zeilen)
    assert versehen not in " ".join(zeilen)
    # Zweimal dieselbe Adresse, derselbe Fingerabdruck - Versuche lassen sich zusammenfuehren.
    assert zeilen[0].split("konto=")[1] == zeilen[1].split("konto=")[1]
    assert zeilen[0].split("konto=")[1].startswith("h:")


def test_sperre_steht_im_log(umgebung):
    client, adresse, caplog = umgebung
    for _ in range(10):
        client.post("/api/auth/login", json={"email": adresse, "password": "falsch-falsch-1"})
    r = client.post("/api/auth/login", json={"email": adresse, "password": PASSWORT})
    assert r.status_code == 429
    gesperrt = [z for z in _zeilen(caplog) if z.startswith("Anmeldung gesperrt")]
    assert gesperrt and "sperre=konto+herkunft" in gesperrt[-1]


def test_keine_adresse_im_protokoll(umgebung):
    client, adresse, caplog = umgebung
    client.post("/api/auth/login", json={"email": adresse, "password": PASSWORT})
    client.post("/api/auth/login", json={"email": adresse, "password": "falsch-falsch-1"})
    assert adresse not in " ".join(_zeilen(caplog))
