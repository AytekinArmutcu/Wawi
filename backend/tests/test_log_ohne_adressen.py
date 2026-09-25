"""
Im Container-Log stehen keine Empfaengeradressen und keine Webhook-Antworten
(AUDIT.md #113).

Bei jedem gescheiterten Versand stand die volle Empfaengeradresse im Log, samt
Traceback, in dem die Fehlermeldung von Resend sie oft ein zweites Mal
enthielt. Der Transport-Webhook schrieb bis zu 500 Zeichen der rohen Antwort
von Make.com mit - dort koennen Namen und Anschriften aus der Anfrage
zurueckkommen. Das Log hat keine Loeschfrist.

Ohne Datenbank und ohne echten Versand: Resend und httpx werden ersetzt.
"""
import ast
import asyncio
import logging
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from utils.mail_guard import nur_domain  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("text, erwartet", [
    ("a.b@firma.de", "…@firma.de"),
    ("Anna <anna@x.co.uk>, bob@y.de", "Anna <…@x.co.uk>, …@y.de"),
    ('Invalid `to` field: "foo@bar.com"', 'Invalid `to` field: "…@bar.com"'),
    ("x@localhost", "…@localhost"),
    ("keine Adresse", "keine Adresse"),
])
def test_nur_domain(text, erwartet):
    assert nur_domain(text) == erwartet


def test_gescheiterter_versand_loggt_nur_die_domain(monkeypatch, caplog):
    import resend
    from services.email_service import EmailService

    def scheitert(params):
        raise Exception(f"Invalid `to` field: {params['to'][0]} is not allowed")

    monkeypatch.setattr(resend.Emails, "send", scheitert)
    dienst = EmailService()
    dienst.api_key = "re_test"
    with caplog.at_level(logging.DEBUG):
        ergebnis = asyncio.run(dienst.send_email(
            to=["erika.muster@kunde-gmbh.de", "einkauf@kunde-gmbh.de"],
            subject="Angebot", html_content="<p>x</p>"))
    assert ergebnis["success"] is False
    assert "erika.muster" not in caplog.text and "einkauf@" not in caplog.text
    assert "…@kunde-gmbh.de" in caplog.text, caplog.text
    # Die Oberflaeche bekommt die Meldung weiter ungekuerzt.
    assert "erika.muster@kunde-gmbh.de" in ergebnis["error"]


def test_webhook_fehler_loggt_nicht_die_antwort(monkeypatch, caplog):
    import httpx
    from fastapi import HTTPException

    from routes import logistics

    class Antwort:
        status_code = 500
        text = "Fehler bei Max Mustermann, Hafenstr. 1, 20457 Hamburg"

    class Client:
        def __init__(self, *a, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, *a, **kw): return Antwort()

    monkeypatch.setattr(httpx, "AsyncClient", Client)
    monkeypatch.setattr(logistics, "get_transport_webhook_url", lambda: "https://hook.example/abc")
    with caplog.at_level(logging.DEBUG), pytest.raises(HTTPException):
        asyncio.run(logistics.calculate_transport_webhook({"a": 1}, current_user=None))
    assert "Mustermann" not in caplog.text and "Hafenstr" not in caplog.text
    assert "HTTP 500" in caplog.text


def _logaufrufe(baum):
    for knoten in ast.walk(baum):
        if (isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Attribute)
                and knoten.func.attr in ("debug", "info", "warning", "error", "exception", "critical")
                and getattr(knoten.func.value, "id", "") in ("logger", "logging", "anmeldelog", "_log")):
            yield knoten


def test_sucher_keine_rohe_antwort_im_log():
    """Kein Log-Aufruf unter routes/ und services/ gibt `<antwort>.text` aus."""
    aufrufe, funde = 0, []
    for datei in list((BACKEND / "routes").rglob("*.py")) + list((BACKEND / "services").rglob("*.py")):
        for aufruf in _logaufrufe(ast.parse(datei.read_text(encoding="utf-8"))):
            aufrufe += 1
            for arg in aufruf.args[1:]:
                for teil in ast.walk(arg):
                    if isinstance(teil, ast.Attribute) and teil.attr in ("text", "content") \
                            and not (isinstance(arg, ast.Call) and getattr(arg.func, "id", "") == "len"):
                        funde.append(f"{datei.name}:{aufruf.lineno}")
    assert aufrufe > 20, f"Sucher findet kaum Log-Aufrufe ({aufrufe})"
    assert not funde, f"rohe Antwort im Log: {funde}"
