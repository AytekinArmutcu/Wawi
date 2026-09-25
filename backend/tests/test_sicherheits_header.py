"""
Sicherheits-Header auch ohne Caddy (AUDIT.md #108).

Alle Sicherheits-Header setzte allein Caddy. Der Dev-Stack und jeder Betrieb
ohne Caddy liefen ohne `nosniff`, Framing-Schutz und Inhaltsregeln. Jetzt
setzen Backend (`utils/sicherheits_header.py`) und Frontend-nginx
(`frontend/nginx.conf`) dieselben Werte als zweite Lage.

Drei Stellen mit denselben Werten laufen auseinander, sobald jemand eine
aendert - der Test haelt sie gegeneinander.
"""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from starlette.applications import Starlette  # noqa: E402
from starlette.responses import PlainTextResponse  # noqa: E402
from starlette.routing import Route  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

from utils.sicherheits_header import (  # noqa: E402
    CONTENT_SECURITY_POLICY, SICHERHEITS_HEADER, SicherheitsHeader,
)

WURZEL = Path(__file__).resolve().parents[2]


def _caddy_header():
    quelle = (WURZEL / "deploy" / "Caddyfile").read_text(encoding="utf-8")
    block = quelle[quelle.index("\theader {"):]
    block = block[:block.index("\n\t}")]
    werte = {}
    for zeile in block.splitlines():
        zeile = zeile.strip()
        if not zeile or zeile.startswith("#") or zeile.startswith("-") or zeile.startswith("header"):
            continue
        name, _, wert = zeile.partition(" ")
        werte[name.lower()] = wert.strip().strip('"')
    return werte


def _nginx_header():
    quelle = (WURZEL / "frontend" / "nginx.conf").read_text(encoding="utf-8")
    return {m.group(1).lower(): m.group(2)
            for m in re.finditer(r'add_header\s+([\w-]+)\s+"([^"]*)"\s+always;', quelle)}


def test_backend_setzt_die_header():
    from server import app

    antwort = TestClient(app).get("/health")
    for name, wert in SICHERHEITS_HEADER.items():
        assert antwort.headers.get(name) == wert, name


def test_eigener_header_eines_endpunkts_bleibt():
    async def seite(request):
        return PlainTextResponse("x", headers={"X-Frame-Options": "DENY"})

    app = Starlette(routes=[Route("/", seite)])
    app.add_middleware(SicherheitsHeader)
    antwort = TestClient(app).get("/")
    assert antwort.headers["x-frame-options"] == "DENY"
    assert antwort.headers.get_list("x-frame-options") == ["DENY"], "kein doppelter Header"
    assert antwort.headers["x-content-type-options"] == "nosniff"


def test_backend_wie_caddy():
    caddy = _caddy_header()
    assert caddy, "Header-Block im Caddyfile nicht gefunden"
    for name, wert in SICHERHEITS_HEADER.items():
        assert caddy.get(name) == wert, f"{name}: Backend und Caddy verschieden"


def test_nginx_wie_caddy():
    caddy, nginx = _caddy_header(), _nginx_header()
    assert set(SICHERHEITS_HEADER) <= set(nginx), "nginx setzt nicht alle Header"
    for name in SICHERHEITS_HEADER:
        wert = nginx[name]
        if name == "content-security-policy":
            # Einzige Abweichung: die Backend-Adresse fuer den Dev-Stack.
            wert = wert.replace(" __API_ORIGIN__", "")
        assert wert == caddy[name], f"{name}: nginx und Caddy verschieden"


def test_dockerfile_setzt_die_backend_adresse_ein():
    """Ohne Ersetzung stuende `__API_ORIGIN__` im Header - der Browser ignorierte
    die ungueltige Quelle, im Dev-Stack scheiterten dann alle API-Aufrufe."""
    quelle = (WURZEL / "frontend" / "Dockerfile").read_text(encoding="utf-8")
    assert "__API_ORIGIN__" in quelle and "REACT_APP_BACKEND_URL" in quelle
    endstufe = quelle[quelle.rindex("FROM "):]
    assert "ARG REACT_APP_BACKEND_URL" in endstufe, "das Build-Argument muss in der nginx-Stufe stehen"


def test_csp_ohne_unsichere_skripte():
    assert "script-src 'self'" in CONTENT_SECURITY_POLICY
    assert "unsafe-eval" not in CONTENT_SECURITY_POLICY
    assert "'unsafe-inline'" not in CONTENT_SECURITY_POLICY.split("style-src")[0]
