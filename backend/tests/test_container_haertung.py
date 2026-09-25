"""
Die Container des Server-Stacks sind gehaertet (AUDIT.md #106).

Vorher fehlten `no-new-privileges`, `cap_drop` und `read_only` ganz, und das
Backend-Image trug `build-essential` und `curl` mit sich - wer im Backend Code
ausfuehren konnte, fand dort einen Compiler und ein Download-Werkzeug.

Geprueft wird:

* das **Dockerfile**: zwei Stufen, der Compiler nur in der Baustufe, im
  fertigen Image weder `build-essential` noch `curl`, der Healthcheck ohne
  `curl`,
* die **Compose-Dateien**, so wie Docker sie liest (`docker compose config`):
  jeder Dienst mit `no-new-privileges` und `cap_drop: ALL`, nur die benannten
  Capabilities zurueck, schreibgeschuetzt mit `tmpfs` fuer /tmp (seit dem Caddy-Test auch
  Caddy), und kein Healthcheck, der noch `curl` braucht.

Der Lauf der gehaerteten Container selbst (PDF-Erzeugung, Schreiben in die
Datenbank, Healthcheck) steht im Aenderungs-Log; er braucht einen Image-Bau
und gehoert nicht in jeden Testlauf.
"""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[2]
DOCKERFILE = WURZEL / "backend" / "Dockerfile"

#: Capabilities, die ein Dienst zurueckbekommen darf - und warum.
ERLAUBT = {
    "mongodb": {"CHOWN", "SETUID", "SETGID", "DAC_OVERRIDE"},  # Entrypoint, gosu
    "backend": set(),
    "frontend": {"CHOWN", "SETUID", "SETGID"},  # nginx-Master gibt Worker ab
    "caddy": {"NET_BIND_SERVICE"},  # Ports 80/443
}
#: Ohne schreibgeschuetztes Dateisystem. Leer, seit Caddy mit dem echten Image
#: getestet ist (test_caddy.py).
OHNE_READ_ONLY: set = set()


def _stufen() -> list:
    """Die Stufen des Dockerfiles als Text, ohne Kommentarzeilen."""
    zeilen = [z for z in DOCKERFILE.read_text(encoding="utf-8").splitlines()
              if not z.lstrip().startswith("#")]
    text = "\n".join(zeilen)
    return re.split(r"(?m)^FROM ", text)[1:]


def test_das_image_hat_zwei_stufen():
    stufen = _stufen()
    assert len(stufen) == 2, f"{len(stufen)} Stufen"
    assert stufen[0].startswith("python:3.11-slim AS bau")
    assert "build-essential" in stufen[0]
    assert "COPY --from=bau /opt/venv /opt/venv" in stufen[1]


def test_im_fertigen_image_kein_compiler_und_kein_curl():
    laufzeit = _stufen()[-1]
    for werkzeug in ("build-essential", "gcc", "curl", "wget"):
        assert not re.search(rf"\b{werkzeug}\b", laufzeit), f"{werkzeug} im Laufzeit-Image"
    assert "USER appuser" in laufzeit


def _compose(datei: str) -> dict:
    docker = shutil.which("docker")
    if not docker:
        pytest.skip("docker fehlt")
    env = {**os.environ, "MONGO_PASSWORD": "x", "MONGO_APP_PASSWORD": "y",
           "JWT_SECRET": "x", "SITE_ADDRESS": ":80"}
    lauf = subprocess.run(
        [docker, "compose", "-p", "wawi-pruef", "-f", str(WURZEL / datei),
         "config", "--format", "json"],
        capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
    if lauf.returncode != 0 and "Cannot connect" in lauf.stderr:
        pytest.skip("docker antwortet nicht")
    assert lauf.returncode == 0, lauf.stderr
    return json.loads(lauf.stdout)["services"]


@pytest.fixture(scope="module")
def server():
    return _compose("docker-compose.server.yml")


def test_jeder_dienst_ist_bekannt(server):
    assert set(server) == set(ERLAUBT), "neuer Dienst? Haertung und ERLAUBT pflegen"


@pytest.mark.parametrize("dienst", sorted(ERLAUBT))
def test_keine_neuen_rechte(server, dienst):
    assert "no-new-privileges:true" in (server[dienst].get("security_opt") or [])


@pytest.mark.parametrize("dienst", sorted(ERLAUBT))
def test_alle_capabilities_weg_nur_die_noetigen_zurueck(server, dienst):
    assert server[dienst].get("cap_drop") == ["ALL"]
    assert set(server[dienst].get("cap_add") or []) == ERLAUBT[dienst]


@pytest.mark.parametrize("dienst", sorted(set(ERLAUBT) - OHNE_READ_ONLY))
def test_schreibgeschuetzt_mit_tmp(server, dienst):
    assert server[dienst].get("read_only") is True
    assert "/tmp" in (server[dienst].get("tmpfs") or [])


@pytest.mark.parametrize("datei", ["docker-compose.server.yml", "docker-compose.yml"])
def test_kein_healthcheck_braucht_curl(datei):
    for name, dienst in _compose(datei).items():
        pruefung = " ".join((dienst.get("healthcheck") or {}).get("test") or [])
        if name == "backend":
            assert "curl" not in pruefung, f"{datei}: {name} prueft mit curl"
