"""
Die Wiederherstellungsprobe hinterlaesst keine Datenbank (AUDIT.md #135).

`restore.sh --probe` spielte die Sicherung als `business_central_probe` ein
und liess sie danach stehen - nach jeder Uebung eine vollstaendige Kopie
aller Echtdaten, die niemand im Blick hat, bis sie jemand von Hand entfernt.

Jetzt raeumt eine Falle am Ende ab, auch wenn das Einspielen scheitert;
`--behalten` laesst die Kopie zum Nachsehen stehen. Zeigt `RESTORE_PROBE_DB`
auf die echte Datenbank, bricht das Skript ab.

Der Test faehrt das **echte** `deploy/restore.sh`: eine mit gpg
verschluesselte Sicherung, ein Wegwerf-Container `mongo:8.0` (nur, wenn
Docker laeuft und das Image schon da ist) und eine Attrappe fuer `id`, weil
das Skript root verlangt. Mit dem Container spricht die Vorbereitung direkt,
nicht ueber `deploy/mongo-zugang.sh` - so laeuft derselbe Test auch gegen den
Stand vor dem Fix.
"""
import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path

import pytest

from _testdaten import MONGO_WARTEZEIT, mongo_nicht_bereit

WURZEL = Path(__file__).resolve().parents[2]
RESTORE = WURZEL / "deploy" / "restore.sh"
PASSWORT = "Probe-" + uuid.uuid4().hex[:10]
QUELLE = "wawi_quelle"
#: Die Probe liest auch die Uploads (seit 2026-11-24).
VOLUMES = ("wawi_incoming_invoices", "wawi_freight_docs")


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


def _uploads(ordner: Path) -> str:
    """Leere Upload-Archive anlegen; liefert ihre Namen fuer `tar`."""
    for volume in VOLUMES:
        lauf = _bash(f'tar czf "{_msys(ordner / (volume + ".tar.gz"))}" -T /dev/null')
        assert lauf.returncode == 0, lauf.stderr
    return " ".join(f"{volume}.tar.gz" for volume in VOLUMES)


class Mongo:
    def __init__(self, docker, name):
        self.docker, self.name = docker, name

    def js(self, code: str) -> str:
        lauf = subprocess.run(
            [self.docker, "exec", self.name, "mongosh", "--quiet", "-u", "admin",
             "-p", PASSWORT, "--authenticationDatabase", "admin", "--eval", code],
            capture_output=True, text=True, encoding="utf-8", timeout=60)
        return lauf.stdout.strip()

    def datenbanken(self) -> set:
        return set(self.js("db.adminCommand({listDatabases: 1}).databases"
                           ".map(d => d.name).join(',')").split(","))


@pytest.fixture(scope="module")
def mongo():
    docker = shutil.which("docker")
    if not docker:
        pytest.skip("docker fehlt")
    if subprocess.run([docker, "image", "inspect", "mongo:8.0"],
                      capture_output=True, timeout=30).returncode != 0:
        pytest.skip("Image mongo:8.0 nicht vorhanden - wird nicht heruntergeladen")
    name = "wawi_test135_" + uuid.uuid4().hex[:8]
    start = subprocess.run(
        [docker, "run", "-d", "--rm", "--name", name,
         "-e", "MONGO_INITDB_ROOT_USERNAME=admin", "-e", "MONGO_INITDB_ROOT_PASSWORD",
         "mongo:8.0"],
        env={**os.environ, "MONGO_INITDB_ROOT_PASSWORD": PASSWORT},
        capture_output=True, text=True, timeout=60)
    if start.returncode != 0:
        pytest.skip(f"Container startet nicht: {start.stderr[-300:]}")
    m = Mongo(docker, name)
    try:
        frist = time.monotonic() + MONGO_WARTEZEIT
        while m.js("db.runCommand({ping: 1}).ok") != "1":
            if time.monotonic() > frist:
                pytest.fail(mongo_nicht_bereit(docker, name))
            time.sleep(1)
        m.js(f"db.getSiblingDB('{QUELLE}').invoices.insertMany([{{n: 1}}, {{n: 2}}, {{n: 3}}])")
        yield m
    finally:
        subprocess.run([docker, "rm", "-f", name], capture_output=True, timeout=60)


@pytest.fixture(scope="module")
def sicherung(mongo, tmp_path_factory):
    """Eine Sicherung im Format von `backup.sh`: tar.gz mit Manifest und
    Mongo-Archiv, symmetrisch mit gpg verschluesselt."""
    ordner = tmp_path_factory.mktemp("sicherung")
    inhalt = ordner / "inhalt"
    inhalt.mkdir()
    with open(inhalt / "mongodb.archive.gz", "wb") as ziel:
        lauf = subprocess.run(
            [mongo.docker, "exec", mongo.name, "mongodump", "-u", "admin", "-p", PASSWORT,
             "--authenticationDatabase", "admin", "--db", QUELLE, "--archive", "--gzip",
             "--quiet"], stdout=ziel, stderr=subprocess.PIPE, timeout=120)
    assert lauf.returncode == 0, lauf.stderr
    (inhalt / "MANIFEST.txt").write_text("Testsicherung AUDIT.md #135\n", encoding="utf-8")
    passphrase = ordner / "backup.passphrase"
    passphrase.write_text("test-passphrase-135\n", encoding="utf-8")
    gnupg = ordner / "gnupg"
    gnupg.mkdir()
    datei = ordner / "wawi-test.tar.gz.gpg"
    lauf = _bash(
        f'cd "{_msys(inhalt)}" && tar czf - MANIFEST.txt mongodb.archive.gz {_uploads(inhalt)} '
        f'| gpg --batch --quiet --symmetric --pinentry-mode loopback '
        f'--passphrase-file "{_msys(passphrase)}" -o "{_msys(datei)}"',
        {"GNUPGHOME": _msys(gnupg)})
    assert lauf.returncode == 0, lauf.stderr

    attrappen = ordner / "bin"
    attrappen.mkdir()
    (attrappen / "id").write_text('#!/usr/bin/env bash\necho 0\n', encoding="utf-8",
                                  newline="\n")
    (attrappen / "id").chmod(0o755)
    return {"datei": datei, "passphrase": passphrase, "gnupg": gnupg, "bin": attrappen,
            "ordner": ordner}


def _probe(mongo, sicherung, *schalter, probe_db=None):
    env_datei = sicherung["ordner"] / f"server-{uuid.uuid4().hex[:6]}.env"
    zeilen = [f"MONGO_PASSWORD={PASSWORT}", f"MONGO_CONTAINER={mongo.name}",
              f"DB_NAME={QUELLE}", f"BACKUP_PASSPHRASE_FILE={_msys(sicherung['passphrase'])}"]
    if probe_db:
        zeilen.append(f"RESTORE_PROBE_DB={probe_db}")
    env_datei.write_text("\n".join(zeilen) + "\n", encoding="utf-8", newline="\n")
    return _bash(
        f'export PATH="{_msys(sicherung["bin"])}:$PATH"; '
        f'bash "{_msys(RESTORE)}" --datei "{_msys(sicherung["datei"])}" '
        + " ".join(schalter),
        {"BACKUP_ENV_FILE": _msys(env_datei), "GNUPGHOME": _msys(sicherung["gnupg"])})


def test_die_probe_gelingt_und_raeumt_ab(mongo, sicherung):
    lauf = _probe(mongo, sicherung, "--probe")
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr
    assert "davon 3 Rechnungen" in lauf.stdout, lauf.stdout
    datenbanken = mongo.datenbanken()
    assert f"{QUELLE}_probe" not in datenbanken, "die Probe-Kopie ist liegen geblieben"
    assert QUELLE in datenbanken, "die echte Datenbank ist weg"


def test_mit_behalten_bleibt_sie_zum_nachsehen(mongo, sicherung):
    lauf = _probe(mongo, sicherung, "--probe", "--behalten")
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr
    try:
        assert f"{QUELLE}_probe" in mongo.datenbanken()
        assert "dropDatabase" in lauf.stdout, "der Hinweis zum Aufraeumen fehlt"
    finally:
        mongo.js(f"db.getSiblingDB('{QUELLE}_probe').dropDatabase()")


def test_auch_eine_gescheiterte_probe_raeumt_ab(mongo, sicherung):
    """Scheitert das Einspielen, bleibt keine halbe Kopie stehen."""
    kaputt = sicherung["ordner"] / "kaputt"
    kaputt.mkdir(exist_ok=True)
    (kaputt / "MANIFEST.txt").write_text("kaputt\n", encoding="utf-8")
    (kaputt / "mongodb.archive.gz").write_bytes(b"kein archiv")
    datei = sicherung["ordner"] / "kaputt.tar.gz.gpg"
    lauf = _bash(
        f'cd "{_msys(kaputt)}" && tar czf - MANIFEST.txt mongodb.archive.gz {_uploads(kaputt)} '
        f'| gpg --batch --quiet --yes --symmetric --pinentry-mode loopback '
        f'--passphrase-file "{_msys(sicherung["passphrase"])}" -o "{_msys(datei)}"',
        {"GNUPGHOME": _msys(sicherung["gnupg"])})
    assert lauf.returncode == 0, lauf.stderr
    # Eine halbe Kopie aus einem abgebrochenen Lauf
    mongo.js(f"db.getSiblingDB('{QUELLE}_probe').invoices.insertOne({{halb: true}})")

    lauf = _probe(mongo, {**sicherung, "datei": datei}, "--probe")
    assert lauf.returncode != 0, "das kaputte Archiv muss scheitern"
    assert f"{QUELLE}_probe" not in mongo.datenbanken()


def test_die_probe_darf_nicht_die_echte_datenbank_sein(mongo, sicherung):
    lauf = _probe(mongo, sicherung, "--probe", probe_db=QUELLE)
    assert lauf.returncode != 0
    assert "echte Datenbank" in lauf.stdout + lauf.stderr
    assert mongo.js(f"db.getSiblingDB('{QUELLE}').invoices.countDocuments({{}})") == "3"
