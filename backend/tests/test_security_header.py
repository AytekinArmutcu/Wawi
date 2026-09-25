"""
Security-Header am Reverse Proxy (AUDIT.md #25).

Gesetzt waren `X-Content-Type-Options`, `X-Frame-Options` und
`Referrer-Policy`. Es fehlten **HSTS**, eine **CSP** und die
`Permissions-Policy`; ausserdem verriet Caddy sich selbst im `Server`-Header.

Eine CSP war vorher nicht moeglich: `index.html` trug ein Inline-Skript (den
Emergent-Badge-Remover, der zudem jede Sekunde per `setInterval` lief), und
die Schriften kamen von Google. Beides ist weg - der Remover mit diesem Fix,
die Schriften mit #19 -, und damit traegt `script-src 'self'`.

Der Test bewacht genau diese Voraussetzung: **kommt je wieder ein Inline-Skript
in die Vorlage, faellt es hier auf, nicht erst beim Kunden im Browser.**

Reiner Unit-Test: gelesen werden die Konfigurationsdateien.
"""
import re
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[2]
CADDYFILE = WURZEL / "deploy" / "Caddyfile"
# Seit Vite (AUDIT.md #58) im Frontend-Wurzelverzeichnis, nicht mehr in `public/`.
INDEX_HTML = WURZEL / "frontend" / "index.html"


@pytest.fixture(scope="module")
def caddyfile() -> str:
    assert CADDYFILE.exists(), f"{CADDYFILE} fehlt"
    return CADDYFILE.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Die Header
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("header", [
    "X-Content-Type-Options",
    "X-Frame-Options",
    "Referrer-Policy",
    "Permissions-Policy",
    "Content-Security-Policy",
    "Strict-Transport-Security",
])
def test_header_ist_gesetzt(caddyfile, header):
    assert header in caddyfile, f"{header} fehlt im Caddyfile"


def test_server_header_wird_entfernt(caddyfile):
    """Sonst steht dort Caddy samt Version."""
    assert re.search(r"^\s*-Server\s*$", caddyfile, re.M)


def test_hsts_nur_ueber_tls(caddyfile):
    """Bei `SITE_ADDRESS=:80` laeuft der Stack als reines HTTP.

    Ein HSTS-Header ist dort entweder wirkungslos oder - hinter einem fremden
    TLS-Terminator auf derselben Domain - schaedlich fuer Nachbar-Hosts.
    """
    zeile = next(z for z in caddyfile.splitlines() if "Strict-Transport-Security" in z)
    assert "@" in zeile, "HSTS haengt an keinem Matcher, wird also immer gesetzt"
    matcher = zeile.split("@")[1].split()[0]
    definition = next(z for z in caddyfile.splitlines()
                      if z.strip().startswith(f"@{matcher} "))
    assert "https" in definition, f"Matcher prueft nicht auf TLS: {definition.strip()}"


def test_hsts_hat_eine_ernsthafte_dauer(caddyfile):
    m = re.search(r"Strict-Transport-Security \"max-age=(\d+)", caddyfile)
    assert m, "keine max-age"
    assert int(m.group(1)) >= 15552180, "max-age unter einem halben Jahr"


# ---------------------------------------------------------------------------
# Die CSP
# ---------------------------------------------------------------------------

def _csp(caddyfile: str) -> dict:
    m = re.search(r'Content-Security-Policy "(.*?)"', caddyfile, re.S)
    assert m, "CSP nicht gefunden"
    regeln = {}
    for teil in m.group(1).split(";"):
        teil = teil.strip()
        if not teil:
            continue
        name, *werte = teil.split()
        regeln[name] = werte
    return regeln


def test_csp_kommt_nicht_aus_einer_env_variablen(caddyfile):
    """`{$VAR:vorgabe}` faellt bei einer leer **gesetzten** Variablen nicht auf
    die Vorgabe zurueck, sondern erzeugt einen leeren Header - und ein leerer
    CSP-Header schaltet die Politik ab.

    Ein leeres Feld in `server.env` haette sie damit still ausgehebelt; mit
    `caddy adapt` nachgewiesen. Die Politik steht deshalb fest im Caddyfile.
    """
    zeile = next(z for z in caddyfile.splitlines() if "Content-Security-Policy" in z)
    assert "{$" not in zeile, "CSP haengt an einer Env-Variablen"


def test_csp_verbietet_inline_skripte(caddyfile):
    """Der Kern: genau das macht sie zum Schutz gegen XSS."""
    regeln = _csp(caddyfile)
    assert regeln["script-src"] == ["'self'"]
    assert "'unsafe-inline'" not in regeln["script-src"]
    assert "'unsafe-eval'" not in regeln["script-src"]


def test_csp_schliesst_die_grundlagen_ein(caddyfile):
    regeln = _csp(caddyfile)
    assert regeln["default-src"] == ["'self'"]
    assert regeln["object-src"] == ["'none'"]
    assert regeln["base-uri"] == ["'self'"]
    assert regeln["frame-ancestors"] == ["'self'"]
    assert regeln["form-action"] == ["'self'"]


def test_csp_erlaubt_was_die_anwendung_braucht(caddyfile):
    """Zu streng ist so schaedlich wie zu locker - dann schaltet es jemand ab."""
    regeln = _csp(caddyfile)
    # Tailwind und Radix setzen Styles zur Laufzeit am Element.
    assert "'unsafe-inline'" in regeln["style-src"]
    # Firmenlogo und Unterschrift liegen als Data-URI in den Einstellungen.
    assert "data:" in regeln["img-src"]
    # Vorschauen aus heruntergeladenen Dateien.
    assert "blob:" in regeln["img-src"]
    # Inter liegt seit #19 lokal.
    assert regeln["font-src"] == ["'self'"]
    # Die API teilt sich den Origin.
    assert regeln["connect-src"] == ["'self'"]


# ---------------------------------------------------------------------------
# Die Voraussetzung: keine Inline-Skripte
# ---------------------------------------------------------------------------

def test_keine_inline_skripte_in_der_vorlage():
    """`script-src 'self'` bricht bei jedem Inline-Skript.

    Der Emergent-Badge-Remover stand genau hier und lief zudem per
    `setInterval` jede Sekunde weiter.
    """
    html = INDEX_HTML.read_text(encoding="utf-8")
    inline = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>", html)
    assert not inline, f"Inline-Skript in index.html: {inline}"


def test_kein_emergent_rest_mehr():
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert "emergent" not in html.lower()


def test_keine_inline_eventhandler_in_der_vorlage():
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert not re.search(r"\son(click|load|error|submit)=", html, re.I)
