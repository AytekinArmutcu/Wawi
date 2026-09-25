"""
Fehlermeldungen verraten keine Interna (AUDIT.md #46).

Zwei Stellen standen im Befund:

* ``email_service`` gab ``str(e)`` von Resend bis zum Client durch,
* ``logistics.py`` schrieb die **Webhook-URL** und ganze Antwort-Bodies von
  Make.com ins Log. Die URL ist selbst das Zugangsdatum: wer sie hat, loest
  das Szenario aus.

Beides ist mit #2 (Maskierung, URL nicht mehr im Code) und #16 (Fehlertext
gekuerzt, vollstaendig nur ins Log) erledigt. Dieser Test haelt es fest -
sonst schleicht sich ein `detail=str(e)` beim naechsten Umbau wieder ein.

Was **bleiben** darf: Meldungen ueber die Eingabe des Aufrufers. „Ungueltiges
Datumsformat: …" beschreibt, was der Client geschickt hat, nicht wie der
Server innen aussieht.

Reiner Unit-Test.
"""
import inspect
import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

BACKEND = Path(__file__).resolve().parents[1]

#: Meldungen, die bewusst den Eingabefehler des Aufrufers nennen.
ERLAUBT = (
    "Ungültiges Datumsformat",
    "Angebot unvollständig",
    "Sammelangebot unvollständig",
    "laesst sich nicht auswerten",   # die Gewichtsformel des Nutzers (#29)
)


def test_keine_rohen_ausnahmetexte_an_den_client():
    muster = re.compile(r"detail=f?\"[^\"]*\{(?:e|exc|error|fehler)\}")
    treffer = []
    for ordner in ("routes", "services"):
        for datei in (BACKEND / ordner).rglob("*.py"):
            for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
                if not muster.search(zeile):
                    continue
                if any(ok in zeile for ok in ERLAUBT):
                    continue
                treffer.append(f"{datei.name}:{nr}: {zeile.strip()}")
    assert not treffer, "Ausnahmetext geht an den Client:\n  " + "\n  ".join(treffer)


def test_webhook_url_wird_im_log_maskiert():
    """Die URL ist selbst das Geheimnis (CLAUDE.md 8)."""
    from routes import logistics

    quelle = inspect.getsource(logistics)
    for nr, zeile in enumerate(quelle.splitlines(), 1):
        if "logger." in zeile and "webhook_url" in zeile:
            assert "maskiere_webhook(" in zeile, f"unmaskiert in Zeile {nr}: {zeile.strip()}"


def test_antwort_bodies_werden_gekuerzt_geloggt():
    """Ein ganzer Make.com-Body im Log ist weder lesbar noch harmlos.

    Seit AUDIT.md #113 kommt die Antwort gar nicht mehr ins Log, nur ihre
    Laenge - `len(response.text …)` ist deshalb erlaubt. An den Client geht sie
    weiter nur gekuerzt (`[:`). Der Sucher ueber die Log-Aufrufe selbst steht in
    `test_log_ohne_adressen.py`.
    """
    from routes import logistics

    quelle = inspect.getsource(logistics)
    for zeile in quelle.splitlines():
        rest = zeile.replace('len(response.text or "")', "")
        if "response.text" in rest and "logger." not in rest and "[:" not in rest:
            pytest.fail(f"ungekuerzter Body: {zeile.strip()}")


def test_mailfehler_geht_gekuerzt_raus_und_ohne_adressen_ins_log():
    """Aus #16: `str(e)` von Resend landete ungekuerzt beim Client.

    Frueher hiess die Regel „vollstaendig ins Log". Seit AUDIT.md #113 gehen
    dorthin nur die Domains, der Fehlertyp und die ebenso gekuerzte Meldung -
    Adressen sind personenbezogen, und das Log hat keine Frist. Das Verhalten
    prueft `test_log_ohne_adressen.py` mit einem echten Fehlschlag.
    """
    # `from services import email_service` liefert die **Instanz**, nicht das
    # Modul - der Name ist im Paket doppelt vergeben.
    from services.email_service import EmailService

    quelle = inspect.getsource(EmailService.send_email)
    logzeilen = [z for z in quelle.splitlines() if "logger." in z or "nur_domain(" in z]
    assert any("nur_domain(" in z for z in logzeilen), "Fehler ohne Domain-Kuerzung im Log"
    assert "logger.exception" not in quelle, "der Traceback traegt die Adresse ein zweites Mal"
    fehlerzeile = next(z for z in quelle.splitlines() if '"error": str(e)' in z)
    assert "[:300]" in fehlerzeile, f"nicht gekuerzt: {fehlerzeile.strip()}"


def test_maskierung_zeigt_den_schluessel_nicht():
    from routes.helpers.logistics import maskiere_webhook

    maskiert = maskiere_webhook("https://hook.eu2.make.com/xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx")
    assert "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx" not in maskiert
