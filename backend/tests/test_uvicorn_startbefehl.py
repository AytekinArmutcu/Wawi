"""Die Startbefehle aus Dockerfile und Dev-Compose kommen bei uvicorn so an wie gemeint.

uvicorn liest seine Schalter ueber click. click 8.3 hat die Behandlung von
Schaltern mit Vorgabewert umgebaut; unser uvicorn (0.25) ist deutlich aelter.
Ein Schalter, der still seine Bedeutung verliert, faellt im Betrieb niemandem
auf - `--no-access-log` schriebe wieder Token ins Log (AUDIT.md #9),
`--workers 1` haelt die Login-Bremse zusammen (CLAUDE.md §5.8), ohne
`--proxy-headers` zaehlte sie alle Nutzer als den Proxy.

Geprueft wird, was uvicorn aus der Befehlszeile an `uvicorn.run` weitergibt;
gestartet wird dabei nichts.
"""
import json
import re
from pathlib import Path

import pytest
from click.testing import CliRunner

uvicorn_main = pytest.importorskip("uvicorn.main")

WURZEL = Path(__file__).resolve().parents[2]


def _cmd_aus_dockerfile() -> list:
    text = (WURZEL / "backend" / "Dockerfile").read_text(encoding="utf-8")
    zeile = [z for z in text.splitlines() if z.startswith("CMD ")][-1]
    return json.loads(zeile[4:])


def _command_aus_dev_compose() -> list:
    text = (WURZEL / "docker-compose.yml").read_text(encoding="utf-8")
    treffer = re.search(r"^\s*command:\s*(\[.*\]|.+)$", text, re.M)
    wert = treffer.group(1).strip()
    return json.loads(wert) if wert.startswith("[") else wert.split()


def _was_uvicorn_versteht(args: list, monkeypatch) -> dict:
    gesehen = {}

    def run(app, **kwargs):
        gesehen["app"] = app
        gesehen.update(kwargs)

    monkeypatch.setattr(uvicorn_main, "run", run)
    ergebnis = CliRunner().invoke(uvicorn_main.main, args[1:])
    assert ergebnis.exit_code == 0, ergebnis.output
    return gesehen


def test_dockerfile_cmd(monkeypatch):
    args = _cmd_aus_dockerfile()
    assert args[0] == "uvicorn"
    k = _was_uvicorn_versteht(args, monkeypatch)
    assert k["app"] == "server:app"
    assert (k["host"], k["port"], k["workers"]) == ("0.0.0.0", 8001, 1)
    assert k["proxy_headers"] is True
    assert k["forwarded_allow_ips"] == "*"
    assert k["access_log"] is False
    assert k["reload"] is False


def test_dev_compose_command(monkeypatch):
    args = _command_aus_dev_compose()
    assert args[0] == "uvicorn"
    k = _was_uvicorn_versteht(args, monkeypatch)
    assert k["app"] == "server:app"
    assert k["reload"] is True


def test_vorgaben_ohne_schalter(monkeypatch):
    k = _was_uvicorn_versteht(["uvicorn", "server:app"], monkeypatch)
    assert k["access_log"] is True
    assert k["reload"] is False
    assert k["workers"] is None
