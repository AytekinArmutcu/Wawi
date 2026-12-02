"""
Bremse und Wiederholungsschutz fuer den Mailversand (AUDIT.md #94).

Vorher: keine Ratenbegrenzung, kein Blick auf einen gerade erfolgten Versand,
und das PDF (bei Rechnungen samt ZUGFeRD-XML) wurde gerendert, bevor sich
herausstellte, dass gar kein Schluessel eingerichtet ist.

Unit-Tests gegen `helpers/versandschutz.py` mit einer Ersatz-Datenbank und
ein Sucher ueber die sechs Versender. **Kein `send-email`** (CLAUDE.md 5.9) -
die Pruefungen liegen alle vor dem Versand und brauchen ihn nicht.
"""
import ast
import asyncio
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers import versandschutz as vs  # noqa: E402
from routes.helpers.rate_limit import SlidingWindowLimiter  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
NUTZER = SimpleNamespace(id="nutzer-1")


class _Protokoll:
    def __init__(self, eintraege=()):
        self.eintraege = list(eintraege)
        self.anfragen = 0

    async def find_one(self, filter_, projektion=None, sort=None):
        self.anfragen += 1
        for e in sorted(self.eintraege, key=lambda e: e["sent_at"], reverse=True):
            if (e["document_type"] == filter_["document_type"]
                    and e["document_id"] == filter_["document_id"]
                    and e["recipient"] in filter_["recipient"]["$in"]
                    and e["sent_at"] >= filter_["sent_at"]["$gte"]):
                return e
        return None


def _db(eintraege=()):
    return SimpleNamespace(sent_emails=_Protokoll(eintraege))


@pytest.fixture(autouse=True)
def sauber(monkeypatch):
    monkeypatch.setattr(vs, "_mail_eingerichtet", lambda: True)

    async def _ohne_postfach(_db, _nutzer):
        return False
    # Eigenes Postfach (CLAUDE.md 5.9a) ist hier nie eingerichtet - eigene
    # Tests in test_eigenes_postfach.py.
    monkeypatch.setattr(vs, "_smtp_eingerichtet", _ohne_postfach)
    monkeypatch.setattr(vs, "mail_limiter", SlidingWindowLimiter(3, 600))
    vs._laufend.clear()
    yield
    vs._laufend.clear()


def _pruefen(schutz, db, **kw):
    args = dict(belegart="invoice", beleg_id="r1", empfaenger=["kunde@firma.de"])
    args.update(kw)
    return asyncio.run(schutz.pruefen(db, NUTZER, **args))


def _fehler(schutz, db, **kw):
    with pytest.raises(HTTPException) as e:
        _pruefen(schutz, db, **kw)
    return e.value


def test_ohne_schluessel_503_vor_allem_anderen(monkeypatch):
    monkeypatch.setattr(vs, "_mail_eingerichtet", lambda: False)
    db = _db()
    fehler = _fehler(vs.Versandschutz(), db)
    assert fehler.status_code == 503
    assert db.sent_emails.anfragen == 0
    assert vs.mail_limiter.retry_after(NUTZER.id) is None  # nichts gezaehlt


def test_bremse_je_nutzer():
    db = _db()
    for i in range(3):
        s = vs.Versandschutz()
        _pruefen(s, db, beleg_id=f"r{i}")
        s.freigeben()
    fehler = _fehler(vs.Versandschutz(), db, beleg_id="r9")
    assert fehler.status_code == 429
    assert int(fehler.headers["Retry-After"]) > 0
    # Ein anderer Nutzer ist davon nicht betroffen.
    asyncio.run(vs.Versandschutz().pruefen(db, SimpleNamespace(id="nutzer-2"),
                                           belegart="invoice", beleg_id="r9",
                                           empfaenger=["kunde@firma.de"]))


def test_doppelklick_waehrend_der_erste_noch_laeuft():
    """Das Protokoll sieht den nicht - es wird erst nach dem Versand geschrieben."""
    db = _db()
    erster = vs.Versandschutz()
    _pruefen(erster, db)
    fehler = _fehler(vs.Versandschutz(), db, empfaenger=["KUNDE@firma.de "])
    assert fehler.status_code == 409 and "gerade" in fehler.detail
    erster.freigeben()
    _pruefen(vs.Versandschutz(), db)


def test_laufender_vorgang_sperrt_nur_denselben_beleg_und_empfaenger():
    db = _db()
    _pruefen(vs.Versandschutz(), db)
    _pruefen(vs.Versandschutz(), db, beleg_id="r2")
    _pruefen(vs.Versandschutz(), db, empfaenger=["einkauf@firma.de"])


def test_abhaengigkeit_gibt_auch_nach_einer_ausnahme_frei():
    async def ablauf():
        gen = vs.versandschutz()
        schutz = await gen.__anext__()
        await schutz.pruefen(_db(), NUTZER, belegart="invoice", beleg_id="r1",
                             empfaenger="kunde@firma.de")
        assert vs._laufend
        with pytest.raises(RuntimeError):
            await gen.athrow(RuntimeError("PDF kaputt"))
    asyncio.run(ablauf())
    assert not vs._laufend


def test_gerade_eben_verschickt():
    vor_20s = datetime.now(timezone.utc) - timedelta(seconds=20)
    db = _db([{"document_type": "invoice", "document_id": "r1",
               "recipient": "kunde@firma.de", "sent_at": vor_20s}])
    fehler = _fehler(vs.Versandschutz(), db)
    assert fehler.status_code == 409
    assert "kunde@firma.de" in fehler.detail and "Sekunden" in fehler.detail


def test_nach_einer_minute_geht_es_wieder():
    vor_2min = datetime.now(timezone.utc) - timedelta(minutes=2)
    db = _db([{"document_type": "invoice", "document_id": "r1",
               "recipient": "kunde@firma.de", "sent_at": vor_2min}])
    _pruefen(vs.Versandschutz(), db)


def test_andere_adresse_und_anderer_beleg_sind_frei():
    jetzt = datetime.now(timezone.utc)
    db = _db([{"document_type": "invoice", "document_id": "r1",
               "recipient": "kunde@firma.de", "sent_at": jetzt}])
    _pruefen(vs.Versandschutz(), db, empfaenger=["buchhaltung@firma.de"])
    _pruefen(vs.Versandschutz(), db, beleg_id="r2")


def test_abweichungsmail_ohne_protokollabgleich():
    """Zwei Positionen derselben Bestellung gehen legitim kurz nacheinander an
    denselben Kunden; das Protokoll kennt die Position nicht."""
    db = _db([{"document_type": "purchase_order", "document_id": "b1",
               "recipient": "kunde@firma.de", "sent_at": datetime.now(timezone.utc)}])
    _pruefen(vs.Versandschutz(), db, belegart="deviation", beleg_id="b1#0",
             protokoll_belegart="")
    _pruefen(vs.Versandschutz(), db, belegart="deviation", beleg_id="b1#1",
             protokoll_belegart="")
    assert db.sent_emails.anfragen == 0


# ---------------------------------------------------------------------------
# Sucher: jeder Versender prueft - nach dem Empfaenger, vor dem Rendern
# ---------------------------------------------------------------------------

RENDERN = ("generate_", "render_", "_prepare_pdf_service", "abweichungs_mail_html",
           "_abweichung_aus_rumpf")


def _versender() -> dict:
    """``{"datei:funktion": (kopf, rumpf)}`` - der Rumpf ohne Docstring, der
    nennt manche der gesuchten Namen nur."""
    gefunden = {}
    for datei in sorted((BACKEND / "routes").glob("*.py")):
        quelle = datei.read_text(encoding="utf-8")
        for knoten in ast.walk(ast.parse(quelle)):
            if not isinstance(knoten, ast.AsyncFunctionDef):
                continue
            code = ast.get_source_segment(quelle, knoten)
            if "email_service.send_email(" not in code:
                continue
            anweisungen = knoten.body
            if (anweisungen and isinstance(anweisungen[0], ast.Expr)
                    and isinstance(getattr(anweisungen[0], "value", None), ast.Constant)):
                anweisungen = anweisungen[1:]
            kopf = quelle.splitlines()[knoten.lineno - 1]
            rumpf = "\n".join(ast.get_source_segment(quelle, a) for a in anweisungen)
            gefunden[f"{datei.name}:{knoten.name}"] = (kopf, rumpf)
    return gefunden


VERSENDER = _versender()


def test_alle_sechs_versender_gefunden():
    assert len(VERSENDER) == 6, sorted(VERSENDER)


@pytest.mark.parametrize("name", sorted(VERSENDER))
def test_versender_prueft_vor_dem_rendern(name):
    kopf, code = VERSENDER[name]
    assert "Depends(versandschutz)" in kopf, f"{name}: Abhaengigkeit fehlt"
    assert "schutz.pruefen(" in code, f"{name}: ruft den Versandschutz nicht"
    pruef = code.index("schutz.pruefen(")
    empf = max(code.find("pruefe_empfaenger(", 0, pruef), code.find("pruefe_empfaenger_liste(", 0, pruef))
    assert 0 < empf < pruef, f"{name}: erst den Empfaenger pruefen, dann den Versandschutz"
    for wort in RENDERN:
        stelle = code.find(wort)
        assert stelle == -1 or stelle > pruef, f"{name}: `{wort}` laeuft vor dem Versandschutz"
