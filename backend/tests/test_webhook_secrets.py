"""
Make.com-Webhook-URLs stehen nicht mehr im Code (AUDIT.md #2).

Eine Webhook-URL ist ein Zugangsdatum: wer sie kennt, loest das Szenario aus
und verbraucht das Kontingent. Bis 2026-09-09 stand

* die URL der **Transportkalkulation** als Vorgabe in
  `routes/helpers/logistics.py` - also im Repo, das aus einer fremden Sandbox
  stammt,
* die URL der **Preiskalkulation** in `frontend/src/.../calcUtils.js` - also
  im Browser-Bundle, bei jedem, der die Seite je geladen hat.

Reiner Unit-Test, keine Datenbank und kein Netz.
"""
import os
import re
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers.logistics import (  # noqa: E402
    get_price_calc_webhook_url,
    get_transport_webhook_url,
    maskiere_webhook,
)

WURZEL = Path(__file__).resolve().parents[2]

#: Eine Make.com-Webhook-URL erkennt man am Host plus dem langen Schluessel.
MAKE_URL = re.compile(r"hook\.[a-z0-9]+\.make\.com/[A-Za-z0-9]{10,}")

#: Der eine Token, der im Quelltext stehen darf: eine Reihe `x`. Die
#: Maskierung braucht zum Pruefen irgendeine URL dieser Form - aber eben keine
#: echte. Bis 2026-09-10 stand in `test_fehlermeldungen.py` ein **echter**
#: Schluessel, und dieser Test schlug deswegen bei jedem Lauf fehl. Er ging im
#: Rauschen der datenabhaengigen Fehler unter - der Alarm war richtig, nur hat
#: ihn niemand gelesen.
PLATZHALTER = re.compile(r"hook\.[a-z0-9]+\.make\.com/x{10,}$")


# ---------------------------------------------------------------------------
# Keine URL mehr im Quelltext
# ---------------------------------------------------------------------------

def _quelldateien():
    for unterordner, endungen in (("backend", (".py",)), ("frontend/src", (".js", ".jsx"))):
        basis = WURZEL / unterordner
        if not basis.exists():
            continue
        for datei in basis.rglob("*"):
            if datei.suffix in endungen and "node_modules" not in datei.parts:
                yield datei


def test_keine_webhook_url_im_quelltext():
    """Der Kern des Befunds - fuer Backend **und** Frontend."""
    treffer = []
    for datei in _quelldateien():
        if datei.name == Path(__file__).name:
            continue
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            fund = MAKE_URL.search(zeile)
            if fund and not PLATZHALTER.match(fund.group(0)):
                treffer.append(f"{datei.relative_to(WURZEL)}:{nr}")
    assert not treffer, "Webhook-URL im Quelltext: " + ", ".join(treffer)


def test_frontend_ruft_make_nicht_mehr_direkt():
    """Der Aufruf laeuft ueber das Backend, sonst waere die URL wieder im Bundle."""
    calc = WURZEL / "frontend/src/components/purchase/inquiry/calcUtils.js"
    inhalt = calc.read_text(encoding="utf-8")
    assert "make.com" not in inhalt
    assert "PRICE_CALC_ENDPOINT" in inhalt

    modal = WURZEL / "frontend/src/components/purchase/inquiry/AllCalcModal.js"
    inhalt = modal.read_text(encoding="utf-8")
    assert "WEBHOOK_URL" not in inhalt, "alter Direktaufruf noch vorhanden"
    assert "PRICE_CALC_ENDPOINT" in inhalt


# ---------------------------------------------------------------------------
# Ohne Umgebungsvariable: sauberer Fehler statt stiller Rueckfall
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("variable, funktion", [
    ("MAKE_TRANSPORT_WEBHOOK_URL", get_transport_webhook_url),
    ("MAKE_PRICECALC_WEBHOOK_URL", get_price_calc_webhook_url),
])
def test_ohne_variable_kommt_503(variable, funktion, monkeypatch):
    monkeypatch.delenv(variable, raising=False)
    with pytest.raises(HTTPException) as exc:
        funktion()
    assert exc.value.status_code == 503
    assert variable in exc.value.detail


@pytest.mark.parametrize("variable, funktion", [
    ("MAKE_TRANSPORT_WEBHOOK_URL", get_transport_webhook_url),
    ("MAKE_PRICECALC_WEBHOOK_URL", get_price_calc_webhook_url),
])
def test_mit_variable_wird_sie_benutzt(variable, funktion, monkeypatch):
    monkeypatch.setenv(variable, "  https://hook.eu2.make.com/abc  ")
    assert funktion() == "https://hook.eu2.make.com/abc"


def test_leere_variable_zaehlt_als_fehlend(monkeypatch):
    monkeypatch.setenv("MAKE_TRANSPORT_WEBHOOK_URL", "   ")
    with pytest.raises(HTTPException):
        get_transport_webhook_url()


# ---------------------------------------------------------------------------
# Logzeilen
# ---------------------------------------------------------------------------

def test_maskierung_zeigt_den_schluessel_nicht():
    """Die URL ist selbst das Geheimnis - sie darf nicht ins Log."""
    maskiert = maskiere_webhook("https://hook.eu2.make.com/xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx")
    assert "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx" not in maskiert
    assert "hook.eu2.make.com" in maskiert


def test_maskierung_ohne_wert():
    assert maskiere_webhook("") == "(nicht gesetzt)"
