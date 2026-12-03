"""
Absender der Mails (seit 2026-11-26, CLAUDE.md 5.9a).

Wunsch des Kunden: die angezeigte Absenderadresse ist die des Versenders.
Vorher stand in jeder Mail "{Firmenname} <SENDER_EMAIL>", ohne Reply-To,
und der Firmenname war ein Zustand am Singleton `EmailService`.

* **Weg A**: ``"Vorname Nachname – Firma" <SENDER_EMAIL>``, ``reply_to`` =
  Adresse des Mitarbeiters.
* **Weg B** (``MAIL_FROM_DOMAINS``): die eigene Adresse als Absender, nur fuer
  freigegebene Domains.
* Kein geteilter Zustand, jeder Versender unter ``routes/`` gibt den Absender
  aus `helpers/versand.absender_des_nutzers` mit, das Protokoll haelt ihn fest.

**Hier wird nichts verschickt:** Resend ist eine Attrappe, ``send-email``
wird nicht aufgerufen (CLAUDE.md 5.9).
"""
import ast
import asyncio
import os
import sys
import uuid
from email.utils import getaddresses
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "test-secret")

from services import absender as ab  # noqa: E402
from services.email_service import EmailService  # noqa: E402
from routes.helpers import versand  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
TIMEOUT = 60
api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")

VERSAND = "angebote@versand.example.com"
NUTZER = {"first_name": "Vera", "last_name": "Verkauf", "email": "vera@firma.example.com"}


def _adressen(kopf: str) -> list:
    return [a for _, a in getaddresses([kopf]) if a]


# ---------------------------------------------------------------------------
# Der Helfer
# ---------------------------------------------------------------------------

def test_weg_a_anzeigename_und_antwort_an_den_mitarbeiter():
    a = ab.absender_fuer(NUTZER, "Muster GmbH", VERSAND, domains=set())
    assert a.from_kopf == f'"Vera Verkauf – Muster GmbH" <{VERSAND}>'
    assert (a.adresse, a.reply_to, a.weg) == (VERSAND, "vera@firma.example.com", "A")
    assert _adressen(a.from_kopf) == [VERSAND]


def test_weg_b_nur_mit_freigegebener_domain():
    b = ab.absender_fuer(NUTZER, "Muster GmbH", VERSAND, domains={"FIRMA.example.com"})
    assert b.from_kopf == '"Vera Verkauf – Muster GmbH" <vera@firma.example.com>'
    assert (b.weg, b.reply_to) == ("B", "vera@firma.example.com")
    # Exakte Domain: eine Subdomain oder eine andere zaehlt nicht.
    for domains in ({"example.com"}, {"mail.firma.example.com"}, {"anders.de"}, set()):
        assert ab.absender_fuer(NUTZER, "Muster GmbH", VERSAND, domains=domains).weg == "A", domains


def test_weg_b_aus_der_umgebung(monkeypatch):
    monkeypatch.setenv("MAIL_FROM_DOMAINS", " anders.de , Firma.Example.com ")
    assert ab.absender_fuer(NUTZER, "X", VERSAND).weg == "B"
    monkeypatch.setenv("MAIL_FROM_DOMAINS", "")
    assert ab.absender_fuer(NUTZER, "X", VERSAND).weg == "A"


def test_rueckfaelle():
    ohne_name = ab.absender_fuer({"email": "x@firma.example.com"}, "Muster GmbH", VERSAND, domains=set())
    assert ohne_name.from_kopf == f'"Muster GmbH" <{VERSAND}>'
    for email in (None, "", "kaputt", "a@b@c.de", "a b@c.de"):
        r = ab.absender_fuer({**NUTZER, "email": email}, "Muster GmbH", VERSAND,
                             domains={"c.de", "firma.example.com"})
        assert (r.reply_to, r.weg) == (None, "A"), email
    assert ab.absender_fuer(None, "", VERSAND).from_kopf == f'"Business Central" <{VERSAND}>'


@pytest.mark.parametrize("vorname,firma", [
    ("Eve\r\nBcc: opfer@x.de", "Muster GmbH"),
    ('Max "Boss"', "Muster, Soehne & Co"),
    ("Max <boss@fremd.de>", "Firma>, <x@y.de"),
    ("Max\\", "Muster\nX-Kopf: 1"),
    (" Zeile\u0000", "Firma\t​GmbH"),
])
def test_kopf_injektion_eine_adresse_kein_zweiter_kopf(vorname, firma):
    a = ab.absender_fuer({**NUTZER, "first_name": vorname}, firma, VERSAND, domains=set())
    assert "\r" not in a.from_kopf and "\n" not in a.from_kopf
    assert _adressen(a.from_kopf) == [VERSAND], a.from_kopf
    anzeige = a.from_kopf.rsplit(" <", 1)[0]
    assert anzeige.startswith('"') and anzeige.endswith('"')
    assert '"' not in anzeige[1:-1] and "<" not in anzeige and ">" not in anzeige


def test_umlaute_und_kaufmanns_und_bleiben():
    a = ab.absender_fuer({**NUTZER, "first_name": "Jürgen", "last_name": "Groß"},
                         "Müller & Söhne", VERSAND, domains=set())
    assert a.from_kopf == f'"Jürgen Groß – Müller & Söhne" <{VERSAND}>'   # kein &amp; (5.9a)


def test_laenge_begrenzt():
    a = ab.absender_fuer({**NUTZER, "first_name": "A" * 300}, "B" * 300, VERSAND, domains=set())
    assert len(a.from_kopf.rsplit(" <", 1)[0]) <= ab.MAX_NAME + 2


# ---------------------------------------------------------------------------
# send_email reicht from/reply_to an Resend durch - ohne geteilten Zustand
# ---------------------------------------------------------------------------

@pytest.fixture
def resend_attrappe(monkeypatch):
    import resend
    gesendet = []

    def senden(params):
        gesendet.append(dict(params))
        return {"id": f"attrappe-{len(gesendet)}"}

    monkeypatch.setattr(resend.Emails, "send", staticmethod(senden))
    dienst = EmailService()
    dienst.api_key = "re_attrappe"   # nur fuer die Attrappe
    return dienst, gesendet


def test_send_email_reicht_absender_durch(resend_attrappe):
    dienst, gesendet = resend_attrappe
    a = ab.absender_fuer(NUTZER, "Muster GmbH", VERSAND, domains=set())
    assert asyncio.run(dienst.send_email(to="kunde@kunde.example.com", subject="S",
                                         html_content="<p>x</p>", absender=a))["success"]
    assert gesendet[0]["from"] == a.from_kopf
    assert gesendet[0]["reply_to"] == "vera@firma.example.com"
    ohne_antwort = ab.absender_fuer({"first_name": "X"}, "F", VERSAND, domains=set())
    asyncio.run(dienst.send_email(to="k@k.example.com", subject="S", html_content="x",
                                  absender=ohne_antwort))
    assert "reply_to" not in gesendet[1]


def test_zwei_gleichzeitige_versender_bekommen_je_ihren_absender(resend_attrappe):
    dienst, gesendet = resend_attrappe
    eins = ab.absender_fuer(NUTZER, "Muster GmbH", VERSAND, domains=set())
    zwei = ab.absender_fuer({"first_name": "Emil", "last_name": "Einkauf",
                             "email": "emil@firma.example.com"}, "Muster GmbH", VERSAND, domains=set())

    async def beide():
        await asyncio.gather(*[
            dienst.send_email(to=f"k{i}@k.example.com", subject=str(i), html_content="x",
                              absender=eins if i % 2 else zwei) for i in range(10)])
    asyncio.run(beide())
    for p in gesendet:
        erwartet = eins if int(p["subject"]) % 2 else zwei
        assert (p["from"], p["reply_to"]) == (erwartet.from_kopf, erwartet.reply_to)
    assert dienst.company_name == "Business Central", "kein Zustand am Dienst"


class _Sammlung:
    def __init__(self, inhalt=None):
        self.inhalt, self.eingefuegt = inhalt, []

    async def find_one(self, *_a, **_k):
        return self.inhalt

    async def insert_one(self, dok):
        self.eingefuegt.append(dok)


class _Db:
    def __init__(self, firma):
        self.company_settings = _Sammlung({"company_name": firma})
        self.sent_emails = _Sammlung()


def test_absender_des_nutzers_und_protokoll():
    db = _Db("Muster GmbH")

    async def ablauf():
        a = await versand.absender_des_nutzers(db, NUTZER)
        await versand.protokolliere_viele(
            db, herkuenfte={"k@kunde.example.com": "stamm", "l@kunde.example.com": "domain"},
            belegart="sales_quote", beleg_id="q1", belegnummer="ANG-1", betreff="S",
            anhaenge=[], nutzer_id="u1", absender=a)
        return a
    a = asyncio.run(ablauf())
    assert a.from_kopf.startswith('"Vera Verkauf – Muster GmbH" <')
    assert len(db.sent_emails.eingefuegt) == 2
    for eintrag in db.sent_emails.eingefuegt:
        assert (eintrag["sender_address"], eintrag["reply_to"]) == (a.adresse, "vera@firma.example.com")
    assert versand.absender_anzeige(a) == {"from": a.from_kopf, "reply_to": a.reply_to}


# ---------------------------------------------------------------------------
# Sucher: jeder Versender gibt den Absender mit
# ---------------------------------------------------------------------------

def _versender() -> dict:
    gefunden = {}
    for datei in sorted((BACKEND / "routes").rglob("*.py")):
        quelle = datei.read_text(encoding="utf-8")
        for knoten in ast.walk(ast.parse(quelle)):
            if isinstance(knoten, (ast.FunctionDef, ast.AsyncFunctionDef)):
                code = ast.get_source_segment(quelle, knoten)
                if "email_service.send_email(" in code:
                    gefunden[f"{datei.name}::{knoten.name}"] = code
    return gefunden


VERSENDER = _versender()


def test_alle_sechs_versender_gefunden():
    assert len(VERSENDER) == 6, sorted(VERSENDER)


@pytest.mark.parametrize("name", sorted(VERSENDER))
def test_versender_gibt_den_absender_mit(name):
    code = VERSENDER[name]
    assert "absender = await absender_des_nutzers(db, current_user)" in code, name
    aufrufe = code.split("email_service.send_email(")[1:]
    assert aufrufe and all("absender=absender" in a.split(")")[0] for a in aufrufe), name
    assert "absender=absender" in code.split("await protokolliere")[1].split(")")[0], name
    assert "set_company_name" not in code, name


def test_keine_route_setzt_den_firmennamen_am_dienst():
    for datei in (BACKEND / "routes").rglob("*.py"):
        assert "set_company_name(" not in datei.read_text(encoding="utf-8"), datei


# ---------------------------------------------------------------------------
# Ueber die API: Vorschau, Auskunft, Loeschen
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def admin():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    from _testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_MailAbsender")
    login = requests.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT, json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")}).json()
    d.ich = login["user"]
    yield d
    d.aufraeumen()


@api
def test_vorschau_nennt_absender_und_antwortadresse(admin):
    angebot = admin.angebot()
    r = admin.s.post(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/email-preview",
                     json={"language": "de"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    absender = r.json()["absender"]
    assert absender["reply_to"] == admin.ich["email"]
    assert len(_adressen(absender["from"])) == 1


def _mongo():
    from pymongo import MongoClient
    if not os.environ.get("MONGO_URL"):
        pytest.skip("MONGO_URL fehlt")
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=4000)
    return client, client[os.environ.get("DB_NAME", "business_central")]


@api
def test_auskunft_und_loeschen(admin):
    email = f"mitarbeiter-{uuid.uuid4().hex[:6]}@absender-test.example.com"
    nutzer = admin.s.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": email, "password": "Absender-Test-2026!", "role": "employee",
        "first_name": "Mia", "last_name": "Mitarbeiter", "permissions": {"can_view_sales": True}}).json()
    kunde = admin.kunde()
    client, db = _mongo()
    eintrag_id = str(uuid.uuid4())
    try:
        db.sent_emails.insert_one({
            "id": eintrag_id, "dispatch_id": eintrag_id, "document_type": "sales_quote",
            "document_id": "x", "document_number": "ANG-TEST", "recipient": "k@kunde-test.example.com",
            "co_recipients": [], "herkunft": "stamm", "subject": "S", "attachments": [],
            "sent_by": nutzer["id"], "sender_address": email, "reply_to": email,
            "customer_id": kunde["id"]})
        # Die Kundenauskunft gibt die Adresse des Mitarbeiters nicht heraus ...
        r = admin.s.get(f"{BASE_URL}/api/customers/{kunde['id']}/export", timeout=TIMEOUT)
        assert r.status_code == 200 and "ANG-TEST" in r.text, r.text[:300]
        assert email not in r.text
        # ... die Auskunft ueber ihn schon.
        r = admin.s.get(f"{BASE_URL}/api/users/{nutzer['id']}/export", timeout=TIMEOUT)
        assert r.status_code == 200, r.text[:300]
        assert '"reply_to"' in r.text and "ANG-TEST" in r.text
        # Beim Loeschen wird seine Adresse durch seine Kennung ersetzt.
        r = admin.s.delete(f"{BASE_URL}/api/users/{nutzer['id']}", timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        nachher = db.sent_emails.find_one({"id": eintrag_id})
        assert (nachher["reply_to"], nachher["sender_address"]) == (nutzer["id"], nutzer["id"])
    finally:
        db.sent_emails.delete_one({"id": eintrag_id})
        client.close()
