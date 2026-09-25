"""
Der Entwicklungs-Stack verschickt keine echte Post (AUDIT.md #71).

`docker-compose.server.yml` setzt `RESEND_API_KEY` bewusst leer.
`docker-compose.yml` setzte die Variable gar nicht, mountete aber `./backend`
- und `server.py` laedt `backend/.env` mit `override=False`. Alles, was
Compose nicht setzt, kam damit aus der lokalen Datei, samt Resend-Schluessel:
ein Klick auf "Angebot senden" im lokalen Docker ging an die echte Adresse im
Datensatz.

Reiner Unit-Test, kein Docker. Er haelt die Compose-Datei fest und belegt den
Mechanismus, auf dem der Fix steht.
"""
import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

WURZEL = Path(__file__).resolve().parents[2]


def _backend_umgebung(datei: str) -> str:
    """Der `environment:`-Block des Backend-Dienstes als Text."""
    text = (WURZEL / datei).read_text(encoding="utf-8")
    dienst = text.split("\n  backend:", 1)[1]
    dienst = re.split(r"\n  [a-z_]+:\n", dienst, maxsplit=1)[0]
    return dienst.split("environment:", 1)[1].split("volumes:", 1)[0]


@pytest.mark.parametrize("variable", ["RESEND_API_KEY", "SENDER_EMAIL"])
def test_dev_stack_setzt_die_mailvariablen_leer(variable):
    """Nicht weglassen: fehlt die Zeile, fuellt `load_dotenv` sie aus
    `backend/.env` auf."""
    umgebung = _backend_umgebung("docker-compose.yml")
    assert f"- {variable}=${{{variable}:-}}" in umgebung, umgebung


@pytest.mark.parametrize("variable", ["RESEND_API_KEY", "SENDER_EMAIL"])
def test_server_stack_bleibt_wie_er_ist(variable):
    assert f"{variable}: ${{{variable}:-}}" in _backend_umgebung("docker-compose.server.yml")


def test_eine_leer_gesetzte_variable_ueberlebt_load_dotenv(tmp_path, monkeypatch):
    """Der Mechanismus, auf dem der Fix steht: `override=False` laesst eine
    **vorhandene** Variable stehen, auch wenn sie leer ist."""
    from dotenv import load_dotenv

    datei = tmp_path / ".env"
    datei.write_text("RESEND_API_KEY=re_echt_und_gueltig\n", encoding="utf-8")
    monkeypatch.setenv("RESEND_API_KEY", "")
    load_dotenv(datei, override=False)
    assert os.environ["RESEND_API_KEY"] == ""

    monkeypatch.delenv("RESEND_API_KEY")
    load_dotenv(datei, override=False)
    assert os.environ["RESEND_API_KEY"] == "re_echt_und_gueltig", \
        "Gegenprobe: ohne die Zeile in Compose kaeme der Schluessel durch"


def test_leerer_absender_faellt_auf_die_vorgabe_zurueck(monkeypatch):
    """Beide Compose-Dateien setzen `SENDER_EMAIL` leer, wenn sie fehlt -
    `os.environ.get(..., vorgabe)` gab dann "" als Absender."""
    from services.email_service import EmailService

    monkeypatch.setenv("SENDER_EMAIL", "")
    assert EmailService().sender_email == "onboarding@resend.dev"
    monkeypatch.setenv("SENDER_EMAIL", "rechnung@firma.de")
    assert EmailService().sender_email == "rechnung@firma.de"


def test_ohne_schluessel_meldet_der_versand_nicht_eingerichtet(monkeypatch):
    """Was ein Klick im Dev-Stack jetzt bekommt - und nicht mehr: eine Mail."""
    import asyncio

    from services.email_service import EmailService

    monkeypatch.setenv("RESEND_API_KEY", "")
    ergebnis = asyncio.new_event_loop().run_until_complete(
        EmailService().send_email(to="kunde@example.com", subject="x", html_content="<p>x</p>"))
    assert ergebnis["success"] is False and ergebnis["reason"] == "not_configured"
