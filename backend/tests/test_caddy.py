"""
Caddy: Zugriffslog ohne Token, schreibgeschuetzt gestartet (AUDIT.md #79, #106).

Bis 2026-09-25 gab es kein Zugriffslog - ein Vorfall liess sich nicht
nachverfolgen. Es fehlte bewusst, weil ein Log die Download-Tokens aus dem
Query-String (`?token=…`) mitschriebe und die Filtersyntax erst mit dem echten
Caddy zu pruefen war. Ebenso blieb Caddy bei der Haertung (#106) ohne
`read_only`, weil das Image lokal nicht vorlag.

Dieser Test nimmt das **echte** `caddy:2-alpine` (nur, wenn Docker laeuft und
das Image schon da ist; heruntergeladen wird nichts):

* `caddy validate` gegen `deploy/Caddyfile`,
* Caddy mit den Haertungsschaltern aus `docker-compose.server.yml`
  (`read_only`, tmpfs /tmp, `cap_drop: ALL` + NET_BIND_SERVICE,
  `no-new-privileges`) vor zwei Platzhaltern fuer Backend und Frontend
  (`caddy respond` aus demselben Image),
* eine Anfrage mit Token, Authorization-Kopf und Cookie - im Log steht die
  Anfrage, aber keins der drei Geheimnisse.
"""
import json
import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[2]
CADDYFILE = WURZEL / "deploy" / "Caddyfile"
BILD = "caddy:2-alpine"
TOKEN, KOPF, KEKS = "GEHEIMTOKEN" + uuid.uuid4().hex[:6], "GEHEIMKOPF" + uuid.uuid4().hex[:6], \
    "GEHEIMKEKS" + uuid.uuid4().hex[:6]


def _docker():
    docker = shutil.which("docker")
    if not docker:
        pytest.skip("docker fehlt")
    if subprocess.run([docker, "image", "inspect", BILD], capture_output=True,
                      timeout=30).returncode != 0:
        pytest.skip(f"Image {BILD} nicht vorhanden - wird nicht heruntergeladen")
    return docker


def _pfad_fuer_docker(pfad: Path) -> str:
    return str(pfad)


def _lauf(*argumente, timeout=120):
    return subprocess.run(list(argumente), capture_output=True, text=True, encoding="utf-8",
                          timeout=timeout, env={**os.environ, "MSYS_NO_PATHCONV": "1"})


def test_die_caddyfile_ist_gueltig():
    docker = _docker()
    lauf = _lauf(docker, "run", "--rm", "-e", "SITE_ADDRESS=:80",
                 "-v", f"{_pfad_fuer_docker(CADDYFILE)}:/etc/caddy/Caddyfile:ro",
                 BILD, "caddy", "validate", "--config", "/etc/caddy/Caddyfile",
                 "--adapter", "caddyfile")
    assert "Valid configuration" in lauf.stdout + lauf.stderr, lauf.stderr[-2000:]


def test_die_caddyfile_hat_ein_gefiltertes_zugriffslog():
    quelle = CADDYFILE.read_text(encoding="utf-8")
    assert "log {" in quelle and "format filter {" in quelle
    assert "replace token" in quelle


@pytest.fixture(scope="module")
def caddy():
    docker = _docker()
    netz = "wawi-caddy-test-" + uuid.uuid4().hex[:6]
    namen = [f"{netz}-backend", f"{netz}-frontend", f"{netz}-caddy"]
    _lauf(docker, "network", "create", netz)
    try:
        for name, alias, port in ((namen[0], "backend", 8001), (namen[1], "frontend", 3000)):
            lauf = _lauf(docker, "run", "-d", "--name", name, "--network", netz,
                         "--network-alias", alias, BILD,
                         "caddy", "respond", "--listen", f":{port}", "--body", alias)
            assert lauf.returncode == 0, lauf.stderr
        # Dieselben Schalter wie `caddy` in docker-compose.server.yml.
        lauf = _lauf(docker, "run", "-d", "--name", namen[2], "--network", netz,
                     "-p", "127.0.0.1::80", "-e", "SITE_ADDRESS=:80",
                     "--read-only", "--tmpfs", "/tmp",
                     "--security-opt", "no-new-privileges:true",
                     "--cap-drop", "ALL", "--cap-add", "NET_BIND_SERVICE",
                     "-v", f"{_pfad_fuer_docker(CADDYFILE)}:/etc/caddy/Caddyfile:ro",
                     BILD)
        assert lauf.returncode == 0, lauf.stderr
        port = _lauf(docker, "port", namen[2], "80").stdout.strip().rsplit(":", 1)[-1]
        yield {"docker": docker, "name": namen[2], "url": f"http://127.0.0.1:{port}"}
    finally:
        _lauf(docker, "rm", "-f", *namen)
        _lauf(docker, "network", "rm", netz)


def _anfragen(caddy):
    import requests

    for _ in range(40):
        try:
            requests.get(caddy["url"] + "/", timeout=2)
            break
        except requests.RequestException:
            time.sleep(0.5)
    api = requests.get(caddy["url"] + f"/api/probe?token={TOKEN}&x=1",
                       headers={"Authorization": f"Bearer {KOPF}", "Cookie": f"sitzung={KEKS}"},
                       timeout=10)
    seite = requests.get(caddy["url"] + "/", timeout=10)
    time.sleep(1)
    log = _lauf(caddy["docker"], "logs", caddy["name"]).stderr + \
        _lauf(caddy["docker"], "logs", caddy["name"]).stdout
    return api, seite, log


def test_caddy_laeuft_gehaertet_und_leitet_weiter(caddy):
    api, seite, _ = _anfragen(caddy)
    assert api.status_code != 502, "Caddy erreicht das Backend nicht"
    assert seite.status_code != 502, "Caddy erreicht das Frontend nicht"
    assert api.headers.get("X-Content-Type-Options") == "nosniff"
    zustand = _lauf(caddy["docker"], "inspect", "-f",
                    "{{.State.Running}} {{.HostConfig.ReadonlyRootfs}}", caddy["name"])
    assert zustand.stdout.strip() == "true true"


def test_das_zugriffslog_nennt_die_anfrage_aber_kein_geheimnis(caddy):
    _, _, log = _anfragen(caddy)
    zeilen = [json.loads(z) for z in log.splitlines()
              if z.startswith("{") and "/api/probe" in z]
    assert zeilen, "keine Zugriffszeile fuer /api/probe im Log:\n" + log[-2000:]
    zeile = zeilen[-1]
    assert "x=1" in zeile["request"]["uri"], "andere Parameter sollen stehen bleiben"
    assert "token=ENTFERNT" in zeile["request"]["uri"]
    for geheimnis in (TOKEN, KOPF, KEKS):
        assert geheimnis not in log, f"{geheimnis[:10]}… steht im Log"
