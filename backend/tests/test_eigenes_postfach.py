"""
Versand ueber das eigene Postfach (SMTP, seit 2026-12-01, CLAUDE.md 5.9a).

Ein Mitarbeiter hinterlegt im Profil Benutzername, Passwort und
Absenderadresse seines Postfachs; seine Belegmails gehen dann per SMTP von
dort statt ueber Resend. Den Mailserver legt der Admin in den Firmendaten
fest, das Passwort steht verschluesselt am Nutzer (``SMTP_SECRET_KEY``).

**Hier wird nichts verschickt und keine Verbindung geoeffnet:** ``smtplib``
ist eine Attrappe, Resend ebenso, ``send-email`` wird nicht aufgerufen
(CLAUDE.md 5.9). Die Endpunkte laufen zweimal: in-process gegen eine
Attrappen-Datenbank (mit Schluessel, alle Faelle) und gegen die laufende API
(dort nur, was vor jeder Verbindung endet).
"""
import asyncio
import base64
import copy
import email
import logging
import os
import smtplib
import socket
import ssl
import sys
import uuid
from email import policy as email_policy
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "test-secret")

from models import User  # noqa: E402
from models.settings import CompanySettingsCreate, MailServerEingabe  # noqa: E402
from routes import auth as auth_routes  # noqa: E402
from routes import settings as settings_routes  # noqa: E402
from routes.helpers import auskunft, loeschen, mail_result, postfach, versand  # noqa: E402
from routes.helpers import versandschutz as vs  # noqa: E402
from routes.helpers.rate_limit import SlidingWindowLimiter  # noqa: E402
from services import absender as ab  # noqa: E402
from services import smtp_versand  # noqa: E402
from services.email_service import EmailService  # noqa: E402
from utils import geheimnis  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
TIMEOUT = 60
api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")

SCHLUESSEL = "test-schluessel-nur-fuer-pytest-0123456789abcdef"
NUTZER = {"id": "u-postfach", "first_name": "Jürgen", "last_name": "Groß",
          "email": "juergen@firma.example.com"}


@pytest.fixture
def schluessel(monkeypatch):
    monkeypatch.setenv(geheimnis.SCHLUESSEL_VARIABLE, SCHLUESSEL)
    return SCHLUESSEL


@pytest.fixture
def ohne_schluessel(monkeypatch):
    monkeypatch.delenv(geheimnis.SCHLUESSEL_VARIABLE, raising=False)


# ---------------------------------------------------------------------------
# Verschluesselung
# ---------------------------------------------------------------------------

def test_verschluesseln_hin_und_zurueck(schluessel):
    token = geheimnis.verschluesseln("geheim-Pässwort!")
    assert "geheim" not in token and token.isascii()
    assert geheimnis.entschluesseln(token) == "geheim-Pässwort!"
    assert geheimnis.verschluesseln("x") != geheimnis.verschluesseln("x"), "mit Zufall"


def test_ohne_oder_mit_zu_kurzem_schluessel_aus(monkeypatch, ohne_schluessel):
    assert not geheimnis.eingerichtet()
    assert geheimnis.SCHLUESSEL_VARIABLE in geheimnis.grund()
    with pytest.raises(geheimnis.GeheimnisFehler):
        geheimnis.verschluesseln("x")
    monkeypatch.setenv(geheimnis.SCHLUESSEL_VARIABLE, "kurz")
    assert not geheimnis.eingerichtet()
    assert "32" in geheimnis.grund()


def test_gewechselter_schluessel_ist_ein_sauberer_fehler(monkeypatch, schluessel):
    token = geheimnis.verschluesseln("geheim")
    monkeypatch.setenv(geheimnis.SCHLUESSEL_VARIABLE, "ein-ganz-anderer-schluessel-0123456789abcdef")
    with pytest.raises(geheimnis.NichtEntschluesselbar) as fehler:
        geheimnis.entschluesseln(token)
    assert "neu eintragen" in str(fehler.value)
    with pytest.raises(geheimnis.NichtEntschluesselbar):
        geheimnis.entschluesseln("kein-token")


# ---------------------------------------------------------------------------
# Absender und Nachricht
# ---------------------------------------------------------------------------

def _zugang(schluessel_gesetzt=True, port=587, bcc_self=False, passwort="pw-123"):
    enc = geheimnis.verschluesseln(passwort) if schluessel_gesetzt else "x"
    return ab.SmtpZugang(host="smtp.firma.example.com", port=port,
                         username="juergen", password_enc=enc, bcc_self=bcc_self)


def _absender(**kw):
    return ab.absender_smtp(NUTZER, "Muster GmbH & Co. KG", _zugang(**kw),
                            "verkauf@firma.example.com")


def test_absender_smtp(schluessel):
    a = _absender()
    assert a.weg == "SMTP" and a.adresse == a.reply_to == "verkauf@firma.example.com"
    assert a.from_kopf == '"Jürgen Groß – Muster GmbH & Co. KG" <verkauf@firma.example.com>'
    assert "password_enc" not in repr(a) and a.smtp.password_enc not in repr(a)
    assert ab.absender_smtp(NUTZER, "F", a.smtp, "keine adresse") is None


def _geparst(nachricht):
    roh = nachricht.as_bytes()
    assert roh.isascii(), "Koepfe und Teile 7-Bit"
    return email.message_from_bytes(roh, policy=email_policy.default), roh


def test_nachricht_koepfe_umlaute_und_kein_bcc(schluessel):
    n = smtp_versand.baue_nachricht(
        absender=_absender(), to=["a@kunde.example.com", "b@kunde.example.com"],
        cc="c@kunde.example.com", subject="Angebot ANG-1 – Größe",
        html_content="<p>Sehr geehrte Frau Müller,</p><p>anbei &amp; mehr</p>")
    m, roh = _geparst(n)
    assert str(m["From"]) == '"Jürgen Groß – Muster GmbH & Co. KG" <verkauf@firma.example.com>'
    assert [a.addr_spec for a in m["To"].addresses] == ["a@kunde.example.com", "b@kunde.example.com"]
    assert str(m["Cc"]) == "c@kunde.example.com"
    assert str(m["Reply-To"]) == "verkauf@firma.example.com"
    assert str(m["Subject"]) == "Angebot ANG-1 – Größe"
    assert m["Date"] and m["Message-ID"].endswith("@firma.example.com>")
    assert b"Bcc" not in roh and b"bcc" not in roh.lower().split(b"\r\n\r\n")[0]
    text = m.get_body(("plain",)).get_content()
    assert "Sehr geehrte Frau Müller," in text and "anbei & mehr" in text and "<p>" not in text
    assert "Frau Müller" in m.get_body(("html",)).get_content()


def test_anhaenge_in_allen_formen_und_inline_bild(schluessel):
    pdf = b"%PDF-1.4 test"
    anhaenge = [
        {"filename": "Angebot.pdf", "content": base64.b64encode(pdf).decode()},
        {"filename": "roh.bin", "content": b"\x00\x01"},
        {"filename": "liste.txt", "content": list(b"Zeile")},
        {"filename": "alt.png", "content": "data:image/png;base64," + base64.b64encode(b"PNG").decode()},
        {"filename": "Prüfdruck\r\nX-Evil: 1.pdf", "content": base64.b64encode(pdf).decode()},
    ]
    logo = {"filename": "einkauf-logo.png", "content": base64.b64encode(b"\x89PNG").decode(),
            "content_type": "image/png", "content_id": "einkauf-logo"}
    n = smtp_versand.baue_nachricht(absender=_absender(), to="a@kunde.example.com", subject="S",
                                    html_content='<p>x</p><img src="cid:einkauf-logo">',
                                    attachments=anhaenge, inline_attachments=[logo])
    m, roh = _geparst(n)
    assert m.get_content_type() == "multipart/mixed"
    teile = {t.get_filename(): t for t in m.iter_attachments()}
    assert teile["Angebot.pdf"].get_content() == pdf
    assert teile["Angebot.pdf"].get_content_type() == "application/pdf"
    assert teile["roh.bin"].get_content() == b"\x00\x01"
    assert teile["liste.txt"].get_content() in ("Zeile", b"Zeile")
    assert teile["alt.png"].get_content() == b"PNG"
    assert "Prüfdruck" in "".join(teile), "Umlaut im Dateinamen bleibt"
    assert b"X-Evil: 1" not in roh.replace(b"\r\n ", b" ").split(b"\r\n\r\n")[0]
    bild = next(t for t in m.walk() if t["Content-ID"])
    assert bild["Content-ID"] == "<einkauf-logo>"
    assert any(t.get_content_type() == "multipart/related" for t in m.walk())


@pytest.mark.parametrize("feld", ["subject", "adresse"])
def test_zeilenumbruch_im_kopf_wird_abgewiesen(schluessel, feld):
    a = _absender()
    if feld == "adresse":
        a = ab.Absender(from_kopf="x", adresse="a@b.example.com\r\nBcc: x@y.example.com",
                        reply_to=None, weg="SMTP", anzeigename="X", smtp=a.smtp)
    with pytest.raises(smtp_versand.SmtpFehler):
        smtp_versand.baue_nachricht(absender=a, to="k@kunde.example.com",
                                    subject="S\r\nBcc: fremd@example.com" if feld == "subject" else "S",
                                    html_content="x")


def test_umschlag_mit_bcc_und_kopie_an_mich():
    assert smtp_versand.umschlag_empfaenger(["a@x.de", "B@x.de"], "c@x.de", ["b@x.de", "d@x.de"],
                                            "ich@x.de") == ["a@x.de", "B@x.de", "c@x.de", "d@x.de", "ich@x.de"]


# ---------------------------------------------------------------------------
# Transport mit Attrappe
# ---------------------------------------------------------------------------

class _Attrappe:
    """Steht fuer smtplib.SMTP bzw. SMTP_SSL - oeffnet keine Verbindung."""
    alle = []
    verhalten = {}

    def __init__(self, host, port, timeout=None, context=None, **_kw):
        if self.verhalten.get("verbinden"):
            raise self.verhalten["verbinden"]
        self.art = type(self).__name__
        self.host, self.port, self.timeout, self.kontext = host, port, timeout, context
        self.schritte = []
        self.daten = None
        _Attrappe.alle.append(self)

    def ehlo(self):
        self.schritte.append("ehlo")

    def has_extn(self, name):
        return name.lower() == "starttls" and not self.verhalten.get("ohne_starttls")

    def starttls(self, context=None):
        self.schritte.append("starttls")

    def login(self, benutzer, passwort):
        self.schritte.append(("login", benutzer, passwort))
        if self.verhalten.get("login"):
            raise self.verhalten["login"]

    def mail(self, adresse):
        self.schritte.append(("mail", adresse))
        return (250, b"ok")

    def rcpt(self, adresse):
        self.schritte.append(("rcpt", adresse))
        return (550, b"unbekannt") if adresse in self.verhalten.get("ablehnen", ()) else (250, b"ok")

    def data(self, inhalt):
        self.schritte.append("data")
        self.daten = inhalt
        return (250, b"ok")

    def rset(self):
        self.schritte.append("rset")

    def quit(self):
        self.schritte.append("quit")

    def close(self):
        self.schritte.append("close")


class _AttrappeSSL(_Attrappe):
    pass


@pytest.fixture
def attrappe(monkeypatch, schluessel):
    _Attrappe.alle = []
    _Attrappe.verhalten = {}
    monkeypatch.setattr(smtp_versand.smtplib, "SMTP", type("SMTP", (_Attrappe,), {}))
    monkeypatch.setattr(smtp_versand.smtplib, "SMTP_SSL", type("SMTP_SSL", (_AttrappeSSL,), {}))
    return _Attrappe


def _senden(a, **kw):
    args = dict(absender=a, to=["k@kunde.example.com"], subject="Angebot", html_content="<p>x</p>")
    args.update(kw)
    return asyncio.run(smtp_versand.senden(**args))


def test_587_starttls_vor_login_und_bcc_nur_im_umschlag(attrappe):
    erg = _senden(_absender(bcc_self=True), bcc=["archiv@firma.example.com"])
    assert erg["success"] and erg["recipients"] == ["k@kunde.example.com"]
    v = attrappe.alle[0]
    assert v.art == "SMTP" and (v.host, v.port, v.timeout) == ("smtp.firma.example.com", 587, 30)
    assert v.schritte.index("starttls") < next(i for i, s in enumerate(v.schritte)
                                               if isinstance(s, tuple) and s[0] == "login")
    assert ("login", "juergen", "pw-123") in v.schritte, "Passwort erst hier entschluesselt"
    rcpt = [s[1] for s in v.schritte if isinstance(s, tuple) and s[0] == "rcpt"]
    assert rcpt == ["k@kunde.example.com", "archiv@firma.example.com", "verkauf@firma.example.com"]
    kopf = v.daten.split(b"\r\n\r\n")[0]
    assert b"archiv@" not in kopf and b"Bcc" not in kopf
    assert v.schritte[-1] == "quit"


def test_465_nimmt_ssl_mit_zertifikatspruefung(attrappe):
    assert _senden(_absender(port=465))["success"]
    v = attrappe.alle[0]
    assert v.art == "SMTP_SSL" and "starttls" not in v.schritte
    assert isinstance(v.kontext, ssl.SSLContext) and v.kontext.verify_mode == ssl.CERT_REQUIRED


def test_ohne_starttls_kein_login(attrappe):
    attrappe.verhalten["ohne_starttls"] = True
    erg = _senden(_absender())
    assert not erg["success"] and "STARTTLS" in erg["error"]
    assert not any(isinstance(s, tuple) and s[0] == "login" for s in attrappe.alle[0].schritte)


@pytest.mark.parametrize("fehler, erwartet", [
    (smtplib.SMTPAuthenticationError(535, b"nein"), "App-Passwort"),
    (smtplib.SMTPServerDisconnected("weg"), "unerwartet beendet"),
])
def test_fehler_beim_login_werden_uebersetzt(attrappe, caplog, fehler, erwartet):
    attrappe.verhalten["login"] = fehler
    with caplog.at_level(logging.INFO):
        erg = _senden(_absender())
    assert erg == {"success": False, "reason": "send_failed", "error": erg["error"]}
    assert erwartet in erg["error"]
    assert "pw-123" not in caplog.text and "k@kunde.example.com" not in caplog.text
    assert "kunde.example.com" in caplog.text, "die Domain darf ins Log"
    with pytest.raises(HTTPException) as e:
        mail_result.assert_mail_versendet(erg, "Das Angebot")
    assert e.value.status_code == 502 and erwartet in e.value.detail
    assert "RESEND_API_KEY" not in e.value.detail


@pytest.mark.parametrize("fehler, erwartet", [
    (socket.timeout("timed out"), "Zeitüberschreitung"),
    (socket.gaierror(-2, "Name unbekannt"), "Servernamen"),
    (ConnectionRefusedError(111, "refused"), "nicht erreichbar"),
    (ssl.SSLCertVerificationError(1, "certificate verify failed"), "Zertifikat"),
])
def test_verbindungsfehler_werden_uebersetzt(attrappe, fehler, erwartet):
    attrappe.verhalten["verbinden"] = fehler
    erg = _senden(_absender())
    assert not erg["success"] and erwartet in erg["error"], erg


def test_teilablehnung_sendet_an_niemanden(attrappe):
    attrappe.verhalten["ablehnen"] = {"b@kunde.example.com"}
    erg = _senden(_absender(), to=["a@kunde.example.com", "b@kunde.example.com"])
    assert not erg["success"]
    assert "1 von 2" in erg["error"] and "an niemanden" in erg["error"]
    v = attrappe.alle[0]
    assert "data" not in v.schritte and "rset" in v.schritte


def test_unlesbares_passwort(attrappe, monkeypatch):
    a = _absender()
    monkeypatch.setenv(geheimnis.SCHLUESSEL_VARIABLE, "anderer-schluessel-0123456789abcdef-xyz")
    erg = _senden(a)
    assert not erg["success"] and "neu eintragen" in erg["error"]


# ---------------------------------------------------------------------------
# send_email waehlt den Weg - und faellt nicht auf Resend zurueck
# ---------------------------------------------------------------------------

@pytest.fixture
def resend_attrappe(monkeypatch):
    import resend
    gesendet = []
    monkeypatch.setattr(resend.Emails, "send",
                        staticmethod(lambda p: gesendet.append(p) or {"id": "r1"}))
    return gesendet


def test_send_email_nimmt_smtp_ohne_resend(attrappe, resend_attrappe):
    dienst = EmailService()
    dienst.api_key = None   # auch ohne Resend-Schluessel
    erg = asyncio.run(dienst.send_email(to="k@kunde.example.com", subject="S", html_content="x",
                                        absender=_absender()))
    assert erg["success"] and len(attrappe.alle) == 1 and resend_attrappe == []

    attrappe.verhalten["login"] = smtplib.SMTPAuthenticationError(535, b"nein")
    dienst.api_key = "re_attrappe"
    erg = asyncio.run(dienst.send_email(to="k@kunde.example.com", subject="S", html_content="x",
                                        absender=_absender()))
    assert not erg["success"] and resend_attrappe == [], "kein stiller Rueckfall auf Resend"

    ohne = ab.absender_fuer(NUTZER, "F", "versand@x.example.com", domains=set())
    assert asyncio.run(dienst.send_email(to="k@kunde.example.com", subject="S", html_content="x",
                                         absender=ohne))["success"]
    assert len(resend_attrappe) == 1, "ohne Zugang wie bisher ueber Resend"


# ---------------------------------------------------------------------------
# Attrappen-Datenbank fuer Helfer und Endpunkte
# ---------------------------------------------------------------------------

def _setzen(dok, pfad, wert):
    teile = pfad.split(".")
    for teil in teile[:-1]:
        dok = dok.setdefault(teil, {})
    dok[teile[-1]] = wert


class _Sammlung:
    def __init__(self, docs=()):
        self.docs = [copy.deepcopy(d) for d in docs]
        self.anfragen = 0

    @staticmethod
    def _passt(dok, filt):
        for k, v in (filt or {}).items():
            if isinstance(v, dict) and "$type" in v:
                if not isinstance(dok.get(k), dict):
                    return False
            elif dok.get(k) != v:
                return False
        return True

    async def find_one(self, filt=None, projection=None, **_kw):
        self.anfragen += 1
        for d in self.docs:
            if self._passt(d, filt):
                return copy.deepcopy(d)
        return None

    async def update_one(self, filt, update, **_kw):
        for d in self.docs:
            if self._passt(d, filt):
                for k, v in update.get("$set", {}).items():
                    _setzen(d, k, v)
                for k in update.get("$unset", {}):
                    d.pop(k, None)
                return SimpleNamespace(modified_count=1)
        return SimpleNamespace(modified_count=0)

    async def insert_one(self, dok):
        self.docs.append(dict(dok))


def _db(host="smtp.firma.example.com", port=587, smtp=None):
    firma = {"company_name": "Muster GmbH"}
    if host:
        firma.update(smtp_host=host, smtp_port=port)
    nutzer = dict(NUTZER, role="employee")
    if smtp is not None:
        nutzer["smtp"] = smtp
    return SimpleNamespace(company_settings=_Sammlung([firma]), users=_Sammlung([nutzer]),
                           sent_emails=_Sammlung())


def _daten(**kw):
    d = {"username": "juergen", "password_enc": geheimnis.verschluesseln("pw-123"),
         "from_address": "verkauf@firma.example.com", "bcc_self": False}
    d.update(kw)
    return d


def test_absender_des_nutzers_waehlt_smtp_nur_wenn_alles_da_ist(schluessel):
    a = asyncio.run(versand.absender_des_nutzers(_db(smtp=_daten()), NUTZER))
    assert a.weg == "SMTP" and a.adresse == "verkauf@firma.example.com" and a.smtp.port == 587
    # ohne Absenderadresse: die Adresse des Zugangs
    a = asyncio.run(versand.absender_des_nutzers(_db(smtp=_daten(from_address=None)), NUTZER))
    assert a.weg == "SMTP" and a.adresse == NUTZER["email"]
    for db in (_db(host=None, smtp=_daten()), _db(smtp=_daten(username="")),
               _db(smtp=None), _db(port=25, smtp=_daten())):
        assert asyncio.run(versand.absender_des_nutzers(db, NUTZER)).weg == "A"


def test_ohne_schluessel_kein_blick_auf_den_nutzer(ohne_schluessel):
    db = _db(smtp={"username": "x", "password_enc": "y"})
    a = asyncio.run(versand.absender_des_nutzers(db, NUTZER))
    assert a.weg == "A" and db.users.anfragen == 0


def test_protokoll_nennt_den_versandweg_aber_keinen_zugang(schluessel):
    db = _db(smtp=_daten())
    a = asyncio.run(versand.absender_des_nutzers(db, NUTZER))
    eintrag = asyncio.run(versand.protokolliere(
        db, belegart="sales_quote", beleg_id="q1", belegnummer="ANG-1",
        empfaenger="k@kunde.example.com", herkunft="stamm", betreff="S", anhaenge=[],
        nutzer_id=NUTZER["id"], absender=a))
    assert eintrag["versandweg"] == "smtp" and eintrag["sender_address"] == "verkauf@firma.example.com"
    assert "juergen" not in str(eintrag) and a.smtp.password_enc not in str(eintrag)
    resend = asyncio.run(versand.protokolliere(
        db, belegart="sales_quote", beleg_id="q1", belegnummer="ANG-1",
        empfaenger="k@kunde.example.com", herkunft="stamm", betreff="S", anhaenge=[],
        nutzer_id=NUTZER["id"], absender=None))
    assert resend["versandweg"] == "resend"
    assert versand.absender_anzeige(a) == {"from": a.from_kopf, "reply_to": a.reply_to}


def test_versandschutz_sperrt_smtp_nutzer_ohne_resend_nicht_aus(monkeypatch, schluessel):
    monkeypatch.setattr(vs, "_mail_eingerichtet", lambda: False)
    monkeypatch.setattr(vs, "mail_limiter", SlidingWindowLimiter(1, 600))
    vs._laufend.clear()
    nutzer = User(**dict(NUTZER, role="employee"))
    schutz = vs.Versandschutz()
    try:
        asyncio.run(schutz.pruefen(_db(smtp=_daten()), nutzer, belegart="invoice",
                                   beleg_id="r1", empfaenger=["k@kunde.example.com"]))
        # ... die Bremse gilt trotzdem
        with pytest.raises(HTTPException) as e:
            asyncio.run(vs.Versandschutz().pruefen(_db(smtp=_daten()), nutzer, belegart="invoice",
                                                   beleg_id="r2", empfaenger=["k@kunde.example.com"]))
        assert e.value.status_code == 429
        with pytest.raises(HTTPException) as e:
            asyncio.run(vs.Versandschutz().pruefen(_db(smtp=None), nutzer, belegart="invoice",
                                                   beleg_id="r3", empfaenger=["k@kunde.example.com"]))
        assert e.value.status_code == 503
    finally:
        schutz.freigeben()
        vs._laufend.clear()


# ---------------------------------------------------------------------------
# Endpunkte in-process (mit Schluessel, alle Faelle)
# ---------------------------------------------------------------------------

@pytest.fixture
def endpunkte(monkeypatch, schluessel):
    db = _db()
    monkeypatch.setattr(auth_routes, "get_db", lambda: db)
    from routes.helpers import rate_limit
    rate_limit.smtp_test_limiter.clear()
    nutzer = User(**dict(NUTZER, role="employee"))
    return db, nutzer


def _lauf(coro):
    return asyncio.run(coro)


def _ohne_geheimnis(antwort, db):
    text = str(antwort)
    assert "password" not in text.replace("passwort_lesbar", "")
    smtp = db.users.docs[0].get("smtp") or {}
    if smtp.get("password_enc"):
        assert smtp["password_enc"] not in text


def test_endpunkte_speichern_lesen_entfernen(endpunkte):
    db, nutzer = endpunkte
    E = auth_routes.SmtpZugangEingabe
    stand = _lauf(auth_routes.smtp_lesen(nutzer))
    assert stand["verfuegbar"] and not stand["eingerichtet"]
    assert stand["server"] == {"host": "smtp.firma.example.com", "port": 587,
                               "verschluesselung": "STARTTLS"}
    assert stand["from_address_vorgabe"] == NUTZER["email"]

    for rumpf, teil in ((E(username="juergen"), "Passwort fehlt"),
                        (E(username=""), "Benutzername"),
                        (E(username="a\nb", password="x"), "Steuerzeichen"),
                        (E(username="j", password="x" * 1025), "1024"),
                        (E(username="j", password="x", from_address="kein@"), "Absenderadresse")):
        with pytest.raises(HTTPException) as e:
            _lauf(auth_routes.smtp_speichern(rumpf, nutzer))
        assert e.value.status_code == 422 and teil in e.value.detail, (rumpf, e.value.detail)

    stand = _lauf(auth_routes.smtp_speichern(E(username="juergen", password="pw-123"), nutzer))
    assert stand["eingerichtet"] and stand["passwort_lesbar"] is True
    assert stand["from_address"] is None and stand["bcc_self"] is False
    gespeichert = db.users.docs[0]["smtp"]
    assert geheimnis.entschluesseln(gespeichert["password_enc"]) == "pw-123"
    assert "pw-123" not in str(gespeichert)
    _ohne_geheimnis(stand, db)

    # ohne Passwort: unveraendert; nur bcc_self geaendert -> verified_at bleibt
    gespeichert["verified_at"] = "2026-12-01T10:00:00+00:00"
    enc = gespeichert["password_enc"]
    stand = _lauf(auth_routes.smtp_speichern(E(username="juergen", bcc_self=True), nutzer))
    assert db.users.docs[0]["smtp"]["password_enc"] == enc and stand["bcc_self"] is True
    assert stand["verified_at"] == "2026-12-01T10:00:00+00:00"
    # neue Absenderadresse -> nicht mehr getestet
    stand = _lauf(auth_routes.smtp_speichern(
        E(username="juergen", from_address="verkauf@firma.example.com"), nutzer))
    assert stand["verified_at"] is None and stand["from_address"] == "verkauf@firma.example.com"
    assert stand["bcc_self"] is True, "nicht genannt = unveraendert"

    stand = _lauf(auth_routes.smtp_entfernen(nutzer))
    assert not stand["eingerichtet"] and "smtp" not in db.users.docs[0]


def test_endpunkte_ohne_server_oder_schluessel_503(endpunkte, monkeypatch):
    db, nutzer = endpunkte
    db.company_settings.docs[0].pop("smtp_host")
    stand = _lauf(auth_routes.smtp_lesen(nutzer))
    assert not stand["verfuegbar"] and "Mailserver" in stand["grund"] and stand["server"] is None
    for aufruf in (auth_routes.smtp_speichern(
            auth_routes.SmtpZugangEingabe(username="j", password="p"), nutzer),
            auth_routes.smtp_testen(nutzer)):
        with pytest.raises(HTTPException) as e:
            _lauf(aufruf)
        assert e.value.status_code == 503 and "Mailserver" in e.value.detail
    monkeypatch.delenv(geheimnis.SCHLUESSEL_VARIABLE)
    db.company_settings.docs[0]["smtp_host"] = "smtp.firma.example.com"
    assert geheimnis.SCHLUESSEL_VARIABLE in _lauf(auth_routes.smtp_lesen(nutzer))["grund"]


def test_testmail_nur_an_mich_und_gebremst(endpunkte, monkeypatch):
    db, nutzer = endpunkte
    with pytest.raises(HTTPException) as e:
        _lauf(auth_routes.smtp_testen(nutzer))
    assert e.value.status_code == 409

    _lauf(auth_routes.smtp_speichern(auth_routes.SmtpZugangEingabe(
        username="juergen", password="pw-123", from_address="verkauf@firma.example.com"), nutzer))
    gesendet = []
    ergebnis = {"success": True}

    async def senden(**kw):
        gesendet.append(kw)
        return dict(ergebnis) if ergebnis["success"] else {
            "success": False, "reason": "send_failed", "error": smtp_versand.ANMELDUNG_ABGELEHNT}
    monkeypatch.setattr(smtp_versand, "senden", senden)

    stand = _lauf(auth_routes.smtp_testen(nutzer))
    assert gesendet[0]["to"] == ["verkauf@firma.example.com"], "nur an die eigene Adresse"
    assert gesendet[0]["absender"].smtp is not None
    assert stand["verified_at"] and "verkauf@firma.example.com" in stand["message"]

    ergebnis["success"] = False
    with pytest.raises(HTTPException) as e:
        _lauf(auth_routes.smtp_testen(nutzer))
    assert e.value.status_code == 502 and "App-Passwort" in e.value.detail
    assert db.users.docs[0]["smtp"]["verified_at"] is None

    for _ in range(3):
        with pytest.raises(HTTPException):
            _lauf(auth_routes.smtp_testen(nutzer))
    with pytest.raises(HTTPException) as e:
        _lauf(auth_routes.smtp_testen(nutzer))
    assert e.value.status_code == 429 and e.value.headers.get("Retry-After")
    assert len(gesendet) == 5


def test_testmail_mit_unlesbarem_passwort_verbindet_nicht(endpunkte, monkeypatch):
    db, nutzer = endpunkte
    db.users.docs[0]["smtp"] = {"username": "j", "password_enc": "kaputt", "from_address": None}
    monkeypatch.setattr(smtp_versand, "senden", None)   # wuerde beim Aufruf scheitern
    with pytest.raises(HTTPException) as e:
        _lauf(auth_routes.smtp_testen(nutzer))
    assert e.value.status_code == 409 and "neu eintragen" in e.value.detail


# ---------------------------------------------------------------------------
# Firmendaten, Auskunft, Loeschen
# ---------------------------------------------------------------------------

_FIRMA = {"company_name": "F", "street": "S", "postal_code": "1", "city": "C"}


@pytest.mark.parametrize("host, port, erwartet", [
    ("smtp.firma.de", None, ("smtp.firma.de", 587)),
    (" SMTP.Firma.de. ", 465, ("smtp.firma.de", 465)),
    ("", 465, (None, None)),
    (None, None, (None, None)),
])
def test_firmendaten_mailserver_gueltig(host, port, erwartet):
    m = CompanySettingsCreate(**_FIRMA, smtp_host=host, smtp_port=port)
    assert (m.smtp_host, m.smtp_port) == erwartet


@pytest.mark.parametrize("host, port", [
    ("smtp.firma.de", 25), ("smtp.firma.de", 2525), ("smtp://smtp.firma.de", 587),
    ("smtp.firma.de/pfad", 587), ("smtp firma.de", 587), ("smtp.firma.de:587", 587),
    ("a" * 254, 587),
])
def test_firmendaten_mailserver_ungueltig(host, port):
    with pytest.raises(ValueError):
        CompanySettingsCreate(**_FIRMA, smtp_host=host, smtp_port=port)


def test_firmendaten_ohne_mailserver_im_rumpf_bleibt_er(monkeypatch):
    db = SimpleNamespace(company_settings=_Sammlung([
        dict(_FIRMA, id="f1", smtp_host="smtp.firma.de", smtp_port=465)]))
    monkeypatch.setattr(settings_routes, "get_db", lambda: db)
    admin = User(id="a1", email="admin@firma.example.com", role="admin")
    _lauf(settings_routes.update_company_settings(CompanySettingsCreate(**_FIRMA), admin))
    assert (db.company_settings.docs[0]["smtp_host"], db.company_settings.docs[0]["smtp_port"]) \
        == ("smtp.firma.de", 465)
    _lauf(settings_routes.update_company_settings(
        CompanySettingsCreate(**_FIRMA, smtp_host=None), admin))
    assert db.company_settings.docs[0]["smtp_host"] is None


# Eigener Endpunkt fuer den Reiter Einstellungen → E-Mail → Mailserver.

@pytest.mark.parametrize("host, port, erwartet", [
    ("smtp.firma.de", None, ("smtp.firma.de", 587)),
    (" SMTP.Firma.de. ", 465, ("smtp.firma.de", 465)),
    ("", 465, (None, None)),
])
def test_mailserver_eingabe_gleiche_regeln(host, port, erwartet):
    m = MailServerEingabe(smtp_host=host, smtp_port=port)
    assert (m.smtp_host, m.smtp_port) == erwartet
    assert issubclass(CompanySettingsCreate, MailServerEingabe), "eine Regel, nicht zwei"
    with pytest.raises(ValueError):
        MailServerEingabe(smtp_host="smtp.firma.de", smtp_port=25)
    with pytest.raises(ValueError):
        MailServerEingabe(smtp_host="smtp://smtp.firma.de", smtp_port=587)


def test_mailserver_endpunkt_schreibt_nur_den_server(monkeypatch):
    firma = dict(_FIRMA, id="f1", iban="DE00", smtp_host=None, smtp_port=None)
    db = SimpleNamespace(company_settings=_Sammlung([firma]))
    monkeypatch.setattr(settings_routes, "get_db", lambda: db)
    admin = User(id="a1", email="admin@firma.example.com", role="admin")
    antwort = _lauf(settings_routes.update_mail_server(
        MailServerEingabe(smtp_host="smtp.firma.de"), admin))
    assert antwort == {"smtp_host": "smtp.firma.de", "smtp_port": 587}
    dok = db.company_settings.docs[0]
    assert (dok["smtp_host"], dok["smtp_port"], dok["iban"]) == ("smtp.firma.de", 587, "DE00")
    assert "updated_at" in dok
    # Leer schaltet ab
    antwort = _lauf(settings_routes.update_mail_server(MailServerEingabe(smtp_host=""), admin))
    assert antwort == {"smtp_host": None, "smtp_port": None}
    assert db.company_settings.docs[0]["smtp_host"] is None


def test_mailserver_endpunkt_admin_und_firmendaten_noetig(monkeypatch):
    db = SimpleNamespace(company_settings=_Sammlung([]))
    monkeypatch.setattr(settings_routes, "get_db", lambda: db)
    mitarbeiter = User(id="m1", email="ma@firma.example.com", role="employee")
    with pytest.raises(HTTPException) as e:
        _lauf(settings_routes.update_mail_server(MailServerEingabe(smtp_host="smtp.firma.de"),
                                                 mitarbeiter))
    assert e.value.status_code == 403
    admin = User(id="a1", email="admin@firma.example.com", role="admin")
    with pytest.raises(HTTPException) as e:
        _lauf(settings_routes.update_mail_server(MailServerEingabe(smtp_host="smtp.firma.de"), admin))
    assert e.value.status_code == 409 and "Einstellungen → Unternehmen" in e.value.detail
    assert db.company_settings.docs == []


def test_hinweis_ohne_server_nennt_den_reiter(monkeypatch):
    monkeypatch.setattr(postfach.geheimnis, "grund", lambda: None)
    verfuegbar, grund = postfach.verfuegbarkeit(None)
    assert not verfuegbar and "Einstellungen → E-Mail → Mailserver" in grund


def test_auskunft_und_loeschen_ohne_passwort():
    zugang = next(f for f in auskunft.MITARBEITER if f.sammlung == "users")
    assert "smtp.password_enc" in zugang.ohne
    assert "password_enc" in auskunft.IMMER_OHNE
    sauber = auskunft.ohne_blobs({"smtp": {"username": "j", "password_enc": "gAAAA-geheim"}})
    assert "gAAAA-geheim" not in str(sauber) and sauber["smtp"]["username"] == "j"
    quelle = (BACKEND / "routes" / "helpers" / "loeschen.py").read_text(encoding="utf-8")
    assert '"$unset": {"smtp": ""}' in quelle


def test_smtp_steht_in_keinem_nutzermodell():
    from models import UserUpdate
    for modell in (User, UserUpdate):
        assert "smtp" not in modell.model_fields
    u = User(**dict(NUTZER, role="employee", smtp={"password_enc": "x"}))
    assert "smtp" not in u.model_dump()


# ---------------------------------------------------------------------------
# Gegen die laufende API - nur, was vor jeder Verbindung endet
# ---------------------------------------------------------------------------

def _anmelden(email_, passwort):
    r = requests.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT,
                      json={"email": email_, "password": passwort})
    assert r.status_code == 200, r.text
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s, r.json()


def _mongo():
    if not os.environ.get("MONGO_URL"):
        return None, None
    from pymongo import MongoClient
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=4000)
    return client, client[os.environ.get("DB_NAME", "business_central")]


@pytest.fixture(scope="module")
def konten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    from _testdaten import sitzung
    admin = sitzung()
    adresse = f"postfach-{uuid.uuid4().hex[:8]}@postfach-test.example.com"
    passwort = "Postfach-Test-2026!"
    r = admin.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": adresse, "password": passwort, "role": "employee",
        "first_name": "Paula", "last_name": "Postfach"})
    assert r.status_code == 200, r.text
    nutzer_id = r.json()["id"]
    ma, login = _anmelden(adresse, passwort)
    client, db = _mongo()
    firma_vorher = db.company_settings.find_one({}, {"_id": 0, "id": 1, "smtp_host": 1, "smtp_port": 1}) \
        if db is not None else None
    yield SimpleNamespace(admin=admin, ma=ma, id=nutzer_id, adresse=adresse, login=login, db=db)
    # Aufraeumen: Firmendaten exakt zurueck, Mitarbeiter pseudonymisieren.
    if db is not None and firma_vorher is not None:
        setzen = {k: firma_vorher[k] for k in ("smtp_host", "smtp_port") if k in firma_vorher}
        weg = {k: "" for k in ("smtp_host", "smtp_port") if k not in firma_vorher}
        db.company_settings.update_one({"id": firma_vorher.get("id")},
                                       {k: v for k, v in (("$set", setzen), ("$unset", weg)) if v})
    admin.delete(f"{BASE_URL}/api/users/{nutzer_id}", timeout=TIMEOUT)
    if db is not None:
        assert "smtp" not in db.users.find_one({"id": nutzer_id}), "Loeschen nimmt das Postfach mit"
        client.close()


def _kein_passwort(antwort_text: str):
    assert "password_enc" not in antwort_text and "gAAAA" not in antwort_text


@api
def test_api_stand_und_ohne_einrichtung(konten):
    r = konten.ma.get(f"{BASE_URL}/api/auth/smtp", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    stand = r.json()
    for feld in ("verfuegbar", "grund", "server", "eingerichtet", "username", "from_address",
                 "bcc_self", "verified_at", "updated_at"):
        assert feld in stand
    assert stand["eingerichtet"] is False
    _kein_passwort(r.text)
    # Noch nichts hinterlegt: die Testmail endet vor jeder Verbindung.
    r = konten.ma.post(f"{BASE_URL}/api/auth/smtp/test", timeout=TIMEOUT)
    assert r.status_code in (409, 503), r.text
    assert konten.ma.delete(f"{BASE_URL}/api/auth/smtp", timeout=TIMEOUT).status_code == 200
    if not stand["verfuegbar"]:
        r = konten.ma.put(f"{BASE_URL}/api/auth/smtp", timeout=TIMEOUT,
                          json={"username": "x", "password": "y"})
        assert r.status_code == 503 and r.json()["detail"] == stand["grund"]


@api
def test_api_firmendaten_nehmen_nur_465_und_587(konten):
    firma = konten.admin.get(f"{BASE_URL}/api/company-settings", timeout=TIMEOUT).json()
    rumpf = {k: firma.get(k) for k in ("company_name", "street", "postal_code", "city")}
    for host, port in (("smtp.postfach-test.example.com", 25), ("smtp://x.example.com", 587)):
        r = konten.admin.put(f"{BASE_URL}/api/company-settings", timeout=TIMEOUT,
                             json={**rumpf, "smtp_host": host, "smtp_port": port})
        assert r.status_code == 422, r.text


@api
def test_api_mailserver_endpunkt(konten):
    """PUT /company-settings/mail-server: Rundlauf, 422, 403 - und die
    Firmendaten ohne smtp_* lassen den Mailserver stehen. Danach exakt der
    vorgefundene Stand."""
    url = f"{BASE_URL}/api/company-settings/mail-server"
    vorher = konten.admin.get(f"{BASE_URL}/api/company-settings", timeout=TIMEOUT).json()
    alt = {"smtp_host": vorher.get("smtp_host") or "", "smtp_port": vorher.get("smtp_port")}
    try:
        r = konten.admin.put(url, timeout=TIMEOUT,
                             json={"smtp_host": "SMTP.Mailserver-Test.example.com", "smtp_port": 465})
        assert r.status_code == 200, r.text
        assert r.json() == {"smtp_host": "smtp.mailserver-test.example.com", "smtp_port": 465}
        firma = konten.admin.get(f"{BASE_URL}/api/company-settings", timeout=TIMEOUT).json()
        assert (firma["smtp_host"], firma["smtp_port"]) == ("smtp.mailserver-test.example.com", 465)
        assert firma["company_name"] == vorher["company_name"]

        # Firmendaten ohne smtp_* speichern -> Mailserver bleibt
        rumpf = {k: firma.get(k) for k in ("company_name", "street", "postal_code", "city")}
        r = konten.admin.put(f"{BASE_URL}/api/company-settings", timeout=TIMEOUT, json=rumpf)
        assert r.status_code == 200, r.text
        assert r.json()["smtp_host"] == "smtp.mailserver-test.example.com"

        for rumpf in ({"smtp_host": "smtp.mailserver-test.example.com", "smtp_port": 25},
                      {"smtp_host": "smtp://x.example.com", "smtp_port": 587}):
            r = konten.admin.put(url, timeout=TIMEOUT, json=rumpf)
            assert r.status_code == 422, r.text

        r = konten.ma.put(url, timeout=TIMEOUT, json={"smtp_host": "", "smtp_port": None})
        assert r.status_code == 403, r.text
        firma = konten.admin.get(f"{BASE_URL}/api/company-settings", timeout=TIMEOUT).json()
        assert firma["smtp_host"] == "smtp.mailserver-test.example.com"
    finally:
        r = konten.admin.put(url, timeout=TIMEOUT, json=alt)
        assert r.status_code == 200, r.text


@api
def test_api_eingerichtet_ohne_verbindung(konten):
    """Nur mit SMTP_SECRET_KEY im Backend: speichern, lesen, kein Passwort in
    irgendeiner Antwort, `PUT /users/{id}` setzt kein smtp, die Testmail
    endet bei unlesbarem Passwort vor der Verbindung."""
    if konten.db is None:
        pytest.skip("MONGO_URL fehlt")
    stand = konten.ma.get(f"{BASE_URL}/api/auth/smtp", timeout=TIMEOUT).json()
    if stand["grund"] and "SMTP_SECRET_KEY" in stand["grund"]:
        pytest.skip("Backend ohne SMTP_SECRET_KEY - nur der Fall 'nicht eingerichtet' geprueft")
    firma = konten.db.company_settings.find_one({}, {"_id": 0, "id": 1})
    konten.db.company_settings.update_one(
        {"id": firma["id"]}, {"$set": {"smtp_host": "smtp.postfach-test.invalid", "smtp_port": 587}})

    r = konten.ma.put(f"{BASE_URL}/api/auth/smtp", timeout=TIMEOUT, json={
        "username": "paula", "password": "Postfach-Geheim-123", "bcc_self": True})
    assert r.status_code == 200, r.text
    assert r.json()["eingerichtet"] and r.json()["verfuegbar"]
    assert "Postfach-Geheim-123" not in r.text
    _kein_passwort(r.text)
    enc = konten.db.users.find_one({"id": konten.id})["smtp"]["password_enc"]
    assert enc and "Postfach-Geheim" not in enc

    for antwort in (konten.ma.get(f"{BASE_URL}/api/auth/smtp", timeout=TIMEOUT),
                    konten.ma.get(f"{BASE_URL}/api/users/{konten.id}", timeout=TIMEOUT),
                    konten.admin.get(f"{BASE_URL}/api/users", timeout=TIMEOUT),
                    requests.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT, json={
                        "email": konten.adresse, "password": "Postfach-Test-2026!"}),
                    konten.ma.get(f"{BASE_URL}/api/users/{konten.id}/export", timeout=TIMEOUT)):
        assert antwort.status_code == 200, antwort.text[:300]
        assert enc not in antwort.text and "Postfach-Geheim-123" not in antwort.text
        assert '"password_enc"' not in antwort.text
    export = konten.ma.get(f"{BASE_URL}/api/users/{konten.id}/export", timeout=TIMEOUT).text
    assert "paula" in export, "Benutzername darf in die Auskunft"

    # PUT /users/{id} kann smtp nicht setzen
    r = konten.admin.put(f"{BASE_URL}/api/users/{konten.id}", timeout=TIMEOUT,
                         json={"first_name": "Paula", "smtp": {"username": "fremd", "password_enc": "x"}})
    assert r.status_code == 200, r.text
    assert konten.db.users.find_one({"id": konten.id})["smtp"]["username"] == "paula"

    # Unlesbares Passwort: die Testmail endet vor der Verbindung.
    konten.db.users.update_one({"id": konten.id}, {"$set": {"smtp.password_enc": "kaputt"}})
    r = konten.ma.post(f"{BASE_URL}/api/auth/smtp/test", timeout=TIMEOUT)
    assert r.status_code == 409 and "neu eintragen" in r.json()["detail"], r.text

    r = konten.ma.delete(f"{BASE_URL}/api/auth/smtp", timeout=TIMEOUT)
    assert r.status_code == 200 and r.json()["eingerichtet"] is False
