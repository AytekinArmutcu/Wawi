"""
Die API-Doku ist nur mit `API_DOCS=1` erreichbar (AUDIT.md #105).

`/docs`, `/redoc` und `/openapi.json` waren immer aktiv. Auf dem Server
verbarg sie nur, dass Caddy ausschliesslich `/api/*` weiterleitet - eine
Compose-Zeile trennte das vollstaendige Schema aller Endpunkte von der
Oeffentlichkeit.

`server.py` liest die Variable beim Import; jeder Fall laeuft deshalb in
einem eigenen Prozess.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
WURZEL = BACKEND.parent

_PROBE = """
from starlette.testclient import TestClient
import server
c = TestClient(server.app)
print(c.get('/docs').status_code, c.get('/redoc').status_code, c.get('/openapi.json').status_code,
      c.get('/health').status_code)
"""


def _status(api_docs):
    env = {**os.environ, "JWT_SECRET": "test-secret",
           "MONGO_URL": os.environ.get("MONGO_URL", "mongodb://localhost:27017"),
           "DB_NAME": "wawi_nie_benutzt"}
    env.pop("API_DOCS", None)
    if api_docs is not None:
        env["API_DOCS"] = api_docs
    ergebnis = subprocess.run([sys.executable, "-c", _PROBE], cwd=BACKEND, env=env,
                              capture_output=True, text=True, timeout=120)
    assert ergebnis.returncode == 0, ergebnis.stderr[-2000:]
    return ergebnis.stdout.split()[-4:]


@pytest.mark.parametrize("wert", [None, "", "0", "nein"])
def test_ohne_freigabe_keine_doku(wert):
    assert _status(wert) == ["404", "404", "404", "200"]


@pytest.mark.parametrize("wert", ["1", "true"])
def test_mit_freigabe_doku_da(wert):
    assert _status(wert) == ["200", "200", "200", "200"]


def test_nur_der_dev_stack_schaltet_sie_ein():
    dev = (WURZEL / "docker-compose.yml").read_text(encoding="utf-8")
    server = (WURZEL / "docker-compose.server.yml").read_text(encoding="utf-8")
    assert "API_DOCS=1" in dev
    assert "API_DOCS" not in server
