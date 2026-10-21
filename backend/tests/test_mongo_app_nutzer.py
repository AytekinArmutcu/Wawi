"""
Die Anwendung meldet sich nicht mehr als Mongo-Administrator an (AUDIT.md #119).

Bis 2026-09-25 stand in `docker-compose.server.yml`
`MONGO_URL: mongodb://admin:…`. Wer im Backend Code ausfuehren konnte, hatte
damit alle Rechte auf dem Datenbankserver: Nutzer anlegen, fremde
Datenbanken lesen, den Server herunterfahren. Jetzt verbindet sich das Backend
als `wawi_app` mit `readWrite` auf der einen Datenbank;
`deploy/mongo-app-nutzer.sh` legt ihn an oder setzt Passwort und Rolle neu.

Drei Ebenen:

* **Sucher** ueber Compose-Datei und Vorlage,
* **Skript-Pruefungen**, die ohne Datenbank abbrechen muessen,
* ein **echter Lauf** gegen einen Wegwerf-Container `mongo:8.0` (nur, wenn
  Docker laeuft und das Image da ist): Skript anlegen und erneut laufen
  lassen, dann `wawi_app` gegen seine Grenzen, und das **echte Backend** als
  `wawi_app` starten, einen Admin anlegen und sich anmelden.
"""
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest

from _testdaten import MONGO_WARTEZEIT, mongo_nicht_bereit

WURZEL = Path(__file__).resolve().parents[2]
BACKEND = WURZEL / "backend"
SKRIPT = WURZEL / "deploy" / "mongo-app-nutzer.sh"
ADMIN_PW = "Admin-" + uuid.uuid4().hex[:12]
APP_PW = uuid.uuid4().hex + uuid.uuid4().hex[:8]


def _msys(pfad: Path) -> str:
    text = pfad.as_posix()
    if re.match(r"^[A-Za-z]:/", text):
        return "/" + text[0].lower() + text[2:]
    return text


def _bash(skript: str, umgebung: dict = None, timeout=180):
    bash = shutil.which("bash")
    if not bash:
        pytest.skip("bash fehlt")
    env = {**os.environ, **(umgebung or {}), "MSYS_NO_PATHCONV": "1"}
    return subprocess.run([bash, "-c", skript], env=env, capture_output=True,
                          text=True, encoding="utf-8", timeout=timeout)


def _env_datei(ordner: Path, **werte) -> Path:
    datei = ordner / f"server-{uuid.uuid4().hex[:6]}.env"
    datei.write_text("".join(f"{k}={v}\n" for k, v in werte.items()), encoding="utf-8",
                     newline="\n")
    return datei


def _skript(env_datei: Path):
    return _bash(f'bash "{_msys(SKRIPT)}"', {"BACKUP_ENV_FILE": _msys(env_datei)})


# ---------------------------------------------------------------------------
# Sucher
# ---------------------------------------------------------------------------

def test_das_backend_meldet_sich_nicht_als_admin_an():
    quelle = (WURZEL / "docker-compose.server.yml").read_text(encoding="utf-8")
    url = re.search(r"^\s*MONGO_URL:\s*(\S+)", quelle, re.M).group(1)
    assert url.startswith("mongodb://wawi_app:${MONGO_APP_PASSWORD:?"), url
    assert "admin:" not in url.split("@")[0]


def test_die_vorlage_nennt_das_passwort():
    vorlage = (WURZEL / "deploy" / "server.env.example").read_text(encoding="utf-8")
    assert re.search(r"^MONGO_APP_PASSWORD=$", vorlage, re.M)
    assert "openssl rand -hex 32" in vorlage


def test_das_skript_gibt_kein_passwort_als_argument():
    zeilen = [z for z in SKRIPT.read_text(encoding="utf-8").splitlines()
              if not z.lstrip().startswith("#")]
    assert not [z for z in zeilen if "--password" in z or "pwd: '" in z]
    assert any("process.env.WAWI_APP_PW" in z for z in zeilen)


# ---------------------------------------------------------------------------
# Das Skript lehnt ab, bevor es die Datenbank anfasst
# ---------------------------------------------------------------------------

GLEICH = "gleich" + "x" * 30


@pytest.mark.parametrize("admin,passwort,grund", [
    ("admin-x", "", "fehlt"),
    ("admin-x", "kurz", "kuerzer als 24"),
    ("admin-x", "a@b:c/d" + "x" * 30, "nur Buchstaben"),
    (GLEICH, GLEICH, "Administrator-Passwort"),
])
def test_ungeeignete_passwoerter_werden_abgelehnt(tmp_path, admin, passwort, grund):
    lauf = _skript(_env_datei(tmp_path, MONGO_PASSWORD=admin, MONGO_APP_PASSWORD=passwort,
                              MONGO_CONTAINER="gibt-es-nicht"))
    assert lauf.returncode != 0
    assert grund in lauf.stderr, lauf.stderr


# ---------------------------------------------------------------------------
# Echter Lauf
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def mongo(tmp_path_factory):
    docker = shutil.which("docker")
    if not docker:
        pytest.skip("docker fehlt")
    if subprocess.run([docker, "image", "inspect", "mongo:8.0"],
                      capture_output=True, timeout=30).returncode != 0:
        pytest.skip("Image mongo:8.0 nicht vorhanden - wird nicht heruntergeladen")
    name = "wawi_test119_" + uuid.uuid4().hex[:8]
    start = subprocess.run(
        [docker, "run", "-d", "--rm", "--name", name, "-p", "127.0.0.1::27017",
         "-e", "MONGO_INITDB_ROOT_USERNAME=admin", "-e", "MONGO_INITDB_ROOT_PASSWORD",
         "mongo:8.0"],
        env={**os.environ, "MONGO_INITDB_ROOT_PASSWORD": ADMIN_PW},
        capture_output=True, text=True, timeout=60)
    if start.returncode != 0:
        pytest.skip(f"Container startet nicht: {start.stderr[-300:]}")
    try:
        port = subprocess.run([docker, "port", name, "27017"], capture_output=True,
                              text=True, timeout=30).stdout.strip().rsplit(":", 1)[-1]
        from pymongo import MongoClient
        admin = MongoClient(f"mongodb://admin:{ADMIN_PW}@127.0.0.1:{port}/?authSource=admin",
                            serverSelectionTimeoutMS=2000)
        frist = time.monotonic() + MONGO_WARTEZEIT
        while True:
            try:
                admin.admin.command("ping")
                break
            except Exception:
                if time.monotonic() > frist:
                    pytest.fail(mongo_nicht_bereit(docker, name))
                time.sleep(1)
        ordner = tmp_path_factory.mktemp("app119")
        env = _env_datei(ordner, MONGO_PASSWORD=ADMIN_PW, MONGO_APP_PASSWORD=APP_PW,
                         MONGO_CONTAINER=name, DB_NAME="business_central")
        yield {"name": name, "port": port, "admin": admin, "env": env, "ordner": ordner}
        admin.close()
    finally:
        subprocess.run([docker, "rm", "-f", name], capture_output=True, timeout=60)


def _app(port, passwort=APP_PW):
    from pymongo import MongoClient
    return MongoClient(f"mongodb://wawi_app:{passwort}@127.0.0.1:{port}/business_central"
                       "?authSource=admin", serverSelectionTimeoutMS=3000)


@pytest.fixture(scope="module")
def eingerichtet(mongo):
    erster = _skript(mongo["env"])
    assert erster.returncode == 0, erster.stdout + erster.stderr
    assert "angelegt" in erster.stdout
    zweiter = _skript(mongo["env"])
    assert zweiter.returncode == 0 and "aktualisiert" in zweiter.stdout, zweiter.stderr
    return mongo


def test_wawi_app_liest_und_schreibt_seine_datenbank(eingerichtet):
    client = _app(eingerichtet["port"])
    db = client["business_central"]
    db.probe.insert_one({"id": "x"})
    db.probe.create_index("id", unique=True)
    assert db.probe.count_documents({}) == 1
    db.probe.drop()
    client.close()


def test_wawi_app_darf_nichts_ausserhalb(eingerichtet):
    from pymongo.errors import OperationFailure

    client = _app(eingerichtet["port"])
    with pytest.raises(OperationFailure):
        client["andere_datenbank"].x.insert_one({"a": 1})
    with pytest.raises(OperationFailure):
        client["andere_datenbank"].x.find_one()
    # `listDatabases` darf jeder - MongoDB zeigt aber nur, worauf er Rechte hat.
    eingerichtet["admin"]["andere_datenbank"].x.insert_one({"geheim": True})
    try:
        assert set(client.list_database_names()) <= {"business_central"}
    finally:
        eingerichtet["admin"].drop_database("andere_datenbank")
    with pytest.raises(OperationFailure):
        client.admin.command("createUser", "eindringling", pwd="x" * 30, roles=["root"])
    client.close()


def test_ein_neues_passwort_ersetzt_das_alte(eingerichtet):
    from pymongo.errors import OperationFailure

    neu = uuid.uuid4().hex + uuid.uuid4().hex[:8]
    env = _env_datei(eingerichtet["ordner"], MONGO_PASSWORD=ADMIN_PW, MONGO_APP_PASSWORD=neu,
                     MONGO_CONTAINER=eingerichtet["name"], DB_NAME="business_central")
    assert _skript(env).returncode == 0
    try:
        with pytest.raises(OperationFailure):
            _app(eingerichtet["port"]).business_central.command("ping")
        assert _app(eingerichtet["port"], neu).business_central.command("ping")["ok"] == 1
    finally:
        assert _skript(eingerichtet["env"]).returncode == 0


def test_die_frist_des_versandprotokolls_geht_als_wawi_app(eingerichtet):
    """AUDIT.md #120: anlegen, aendern, entfernen - mit readWrite allein.

    Deshalb aendert ``versandprotokoll_frist`` ueber Entfernen und Neuanlegen:
    ``collMod`` darf ``wawi_app`` nicht, das haelt der Test ebenfalls fest.
    """
    import asyncio

    from motor.motor_asyncio import AsyncIOMotorClient
    from pymongo.errors import OperationFailure

    os.environ.setdefault("JWT_SECRET", "t" * 40)
    sys.path.insert(0, str(BACKEND))
    from routes.helpers.versand import FRIST_INDEX, versandprotokoll_frist

    async def lauf():
        client = AsyncIOMotorClient(
            f"mongodb://wawi_app:{APP_PW}@127.0.0.1:{eingerichtet['port']}/business_central"
            "?authSource=admin", serverSelectionTimeoutMS=3000)
        db = client["business_central"]
        try:
            assert await versandprotokoll_frist(db, 2192) == "angelegt"
            with pytest.raises(OperationFailure):
                await db.command("collMod", "sent_emails",
                                 index={"name": FRIST_INDEX, "expireAfterSeconds": 60})
            assert await versandprotokoll_frist(db, 30) == "geaendert"
            info = (await db.sent_emails.index_information())[FRIST_INDEX]
            assert info["expireAfterSeconds"] == 30 * 86400
            assert await versandprotokoll_frist(db, None) == "entfernt"
        finally:
            client.close()

    asyncio.run(lauf())


def _freier_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_das_echte_backend_laeuft_als_wawi_app(eingerichtet):
    """Start (Indizes, Lager-Kunde), Admin anlegen, anmelden - alles als wawi_app."""
    import requests

    port = _freier_port()
    url = f"mongodb://wawi_app:{APP_PW}@127.0.0.1:{eingerichtet['port']}/business_central?authSource=admin"
    env = {**os.environ, "MONGO_URL": url, "DB_NAME": "business_central",
           "JWT_SECRET": "t" * 40, "RESEND_API_KEY": "", "PYTHONPATH": str(BACKEND),
           "SENT_EMAILS_AUFBEWAHRUNG_TAGE": "2192"}
    log = eingerichtet["ordner"] / "backend.log"
    with open(log, "w", encoding="utf-8") as ausgabe:
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "server:app", "--host", "127.0.0.1",
             "--port", str(port)], cwd=BACKEND, env=env, stdout=ausgabe, stderr=subprocess.STDOUT)
    try:
        for _ in range(60):
            try:
                if requests.get(f"http://127.0.0.1:{port}/health", timeout=2).status_code == 200:
                    break
            except requests.RequestException:
                pass
            time.sleep(1)
        else:
            pytest.fail("Backend startet nicht:\n" + log.read_text(encoding="utf-8")[-2000:])

        email, passwort = "chef119@example.com", "Chef-119-" + uuid.uuid4().hex[:10]
        anlage = subprocess.run(
            [sys.executable, "-m", "scripts.create_admin", "--email", email], cwd=BACKEND,
            env={**env, "ADMIN_PASSWORD": passwort}, capture_output=True, text=True,
            encoding="utf-8", timeout=120)
        assert anlage.returncode == 0, anlage.stdout + anlage.stderr
        r = requests.post(f"http://127.0.0.1:{port}/api/auth/login",
                          json={"email": email, "password": passwort}, timeout=30)
        assert r.status_code == 200, r.text
        kopf = {"Authorization": f"Bearer {r.json()['access_token']}"}
        r = requests.post(f"http://127.0.0.1:{port}/api/customers", headers=kopf, timeout=30,
                          json={"company": "Probe 119 GmbH", "first_name": "P", "last_name": "K"})
        assert r.status_code == 200, r.text
    finally:
        server.terminate()
        server.wait(timeout=30)

    protokoll = log.read_text(encoding="utf-8")
    assert "not authorized" not in protokoll.lower() and "unauthorized" not in protokoll.lower(), \
        protokoll[-2000:]
    indizes = eingerichtet["admin"].business_central.users.index_information()
    assert len(indizes) > 1, "der Start hat keine Indizes angelegt"
    frist = eingerichtet["admin"].business_central.sent_emails.index_information()
    assert frist["sent_email_frist"]["expireAfterSeconds"] == 2192 * 86400, \
        "der Start hat die Frist des Versandprotokolls nicht gesetzt (#120)"
