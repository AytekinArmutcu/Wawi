"""
Mail-Signaturen mit eigenem HTML (CLAUDE.md 5.9c, „Eigenes HTML“).

Eine Abteilungssignatur kann statt der festen Felder eigenes HTML tragen
(``modus: "html"``), ein Mitarbeiter - wenn der Admin es freigibt - eine
eigene HTML-Signatur im Profil. Das HTML ist fremder Inhalt und geht an
Kunden und Lieferanten: es laeuft beim Speichern **und** beim Rendern durch
`services/signatur_html.py` (nh3 mit Positivlisten).

Teil 1 prueft die reinen Funktionen (Bereinigung, Bericht, Platzhalter,
Regel), Teil 2 die API. **Kein Versand** (CLAUDE.md 5.9): nur Vorschau-
Endpunkte. Jeder Test der API stellt die Sammlung ``mail_signaturen`` (samt
Schalter) und die Signaturfelder des Admins wieder her.
"""
import base64
import os
import re
import sys
import uuid
from html.parser import HTMLParser
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from pydantic import ValidationError  # noqa: E402

from models.mail_signatur import MailSignaturEingabe  # noqa: E402
from services import mail_signatur as ms  # noqa: E402
from services import signatur_html as sh  # noqa: E402

# Fixtures und Helfer der Signatur-Tests: Anmeldung, Sicherung der Sammlung,
# die fuenf Belege fuer die Vorschauen.
from test_mail_signaturen import (  # noqa: E402,F401
    BASE_URL, FIRMA, GIF, JPEG, NUTZER, PNG, TIMEOUT, VORGABE_PNG, _anmelden, _data, _mongo,
    _put, admin, belege, braucht_db, gesichert,
)

# ---------------------------------------------------------------------------
# Werkzeug: ist das Ergebnis harmlos?
# ---------------------------------------------------------------------------

LINKS_ERLAUBT = ("https:", "http:", "mailto:", "tel:")


class _Pruefer(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags, self.attribute, self.kommentare = [], [], 0

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attribute.extend((tag, name, wert or "") for name, wert in attrs)

    handle_startendtag = handle_starttag

    def handle_comment(self, data):
        self.kommentare += 1


def _harmlos(html: str) -> None:
    """Nichts Ausfuehrbares: nur erlaubte Tags und Attribute, kein ``on*``,
    Links nur mit erlaubtem Schema, Bilder nur ``cid:``, kein verbotenes CSS,
    keine Kommentare."""
    p = _Pruefer()
    p.feed(html)
    p.close()
    assert set(p.tags) <= sh.ERLAUBTE_TAGS, html
    assert p.kommentare == 0, html
    for tag, name, wert in p.attribute:
        assert not name.startswith("on"), html
        assert name in sh.ALLGEMEINE_ATTRIBUTE | sh.TAG_ATTRIBUTE.get(tag, frozenset()) | {"rel"}, html
        if name == "href":
            assert wert.strip().lower().startswith(LINKS_ERLAUBT), html
        if name == "src":
            assert wert.startswith("cid:"), html
        if name == "style":
            assert not re.search(r"url\(|expression|position|background-image|javascript", wert,
                                 re.I), html
    klein = html.lower()
    for verboten in ("<script", "<iframe", "<svg", "<style", "<base", "<meta", "<form",
                     "<object", "<link", "javascript:", "data:"):
        assert verboten not in klein, (verboten, html)


# ---------------------------------------------------------------------------
# Teil 1: Bereinigung
# ---------------------------------------------------------------------------

XSS = [
    "<script>alert(1)</script>",
    "<img src=x onerror=alert(1)>",
    '<a href="javascript:alert(1)">x</a>',
    '<a href="JaVaScRiPt:alert(1)">x</a>',
    '<a href=" javascript:alert(1)">x</a>',
    '<a href="java&#x09;script:alert(1)">x</a>',
    '<a href="&#106;avascript:alert(1)">x</a>',
    '<a href="data:text/html;base64,PHNjcmlwdD4=">x</a>',
    '<img src="data:image/png;base64,iVBORw0KGgo=">',
    "<svg onload=alert(1)><circle r=1 /></svg>",
    '<iframe src="https://example.com"></iframe>',
    "<style>@import url(https://example.com/x.css);</style>",
    '<span style="background:url(https://example.com/x.png)">x</span>',
    '<span style="background-image:url(javascript:alert(1))">x</span>',
    '<span style="position:fixed;top:0;left:0">x</span>',
    '<span style="width:expression(alert(1))">x</span>',
    '<span style="color:red;w\\69dth:u\\72l(x)">x</span>',
    "<!--[if mso]><table><tr><td>Outlook</td></tr></table><![endif]-->",
    '<base href="https://example.com/">',
    '<meta http-equiv="refresh" content="0;url=https://example.com">',
    '<form action="https://example.com"><input name="p"><button>Los</button></form>',
    '<div><b><i>offen<table><tr><td><a href="javascript:x">',
    '<p onclick="x" class="c" id="i" data-x="1">p</p>',
    '<a href="https://example.com" onmouseover="alert(1)" target="_blank">ok</a>',
    '<object data="x.swf"></object><embed src="x.swf">',
    '<link rel="stylesheet" href="https://example.com/x.css">',
    '<table background="https://example.com/x.png"><tr><td>t</td></tr></table>',
    '<a href="cid:signatur-logo-verkauf">x</a>',
    '<img src="//example.com/x.png">',
    '<math><mi xlink:href="javascript:alert(1)">x</mi></math>',
    '<noscript><img src=x onerror=alert(1)></noscript>',
    '"><script>alert(1)</script>',
]


@pytest.mark.parametrize("roh", XSS)
def test_xss_faellt_beim_speichern_und_beim_rendern(roh):
    sauber, entfernt = sh.bereinigen(roh)
    _harmlos(sauber)
    _harmlos(sh.rendern(roh, {}))
    _harmlos(sh.rendern(sauber, {}))
    assert entfernt, f"nichts gemeldet fuer {roh!a}"


def test_escapter_text_bleibt_text():
    sauber, entfernt = sh.bereinigen("<p>&lt;script&gt;alert(1)&lt;/script&gt;</p>")
    assert sauber == "<p>&lt;script&gt;alert(1)&lt;/script&gt;</p>"
    assert entfernt == []


def test_bericht_benennt_das_typische():
    _, entfernt = sh.bereinigen(
        '<script>x</script><p onclick="a">x</p><a href="#" onclick="b">y</a>'
        '<img src="https://example.com/i.png"><span style="color:red;position:fixed">z</span>'
        '<!-- c --><img src="data:image/png;base64,AA"><a href="javascript:x">j</a>')
    assert entfernt == ["script (1)", "Attribut onclick (2)", "unsicherer Link (2)",
                        "externes Bild (1)", "Stil position (1)",
                        "eingebettetes Bild (data:) (1)", "Kommentar (1)"]


def test_dokumentgeruest_und_kopf_fallen_still_weg():
    sauber, entfernt = sh.bereinigen(
        '<!DOCTYPE html><html><head><title>Signatur</title><meta charset="utf-8">'
        '<style>p{color:red}</style></head><body><p>Max</p></body></html>')
    assert sauber == "<p>Max</p>"
    assert entfernt == ["title (1)", "meta (1)", "style (1)"]


GENERATOR = (
    '<table cellpadding="0" cellspacing="0" border="0" role="presentation" '
    'style="vertical-align: -webkit-baseline-middle; font-size: medium; '
    'font-family: Arial;">'
    '<tbody><tr><td style="padding: 0px 12px 0px 0px;" valign="top">'
    '<h3 color="#000000" style="margin: 0px; font-size: 18px; color: rgb(0, 0, 0);">'
    '<span>Max Muster</span></h3>'
    '<p style="margin: 0px; color: rgb(0, 0, 0); font-size: 14px; line-height: 22px;">'
    'Einkauf</p></td>'
    '<td width="30"><div style="width: 30px;"></div></td>'
    '<td><a href="tel:+4930123456" style="color: rgb(0, 0, 0); text-decoration: none;">'
    '<span>+49 30 123456</span></a><br>'
    '<a href="https://www.linkedin.com/company/x" style="display: inline-block; padding: 0px;" '
    'class="social" target="_blank">'
    '<img src="https://cdn2.hubspot.net/hubfs/53/tools/email-signature-generator/icons/'
    'linkedin-icon-2x.png" alt="linkedin" height="24" style="max-width: 135px; display: block;">'
    '</a>'
    '<a href="mailto:max@muster.de"><img src="https://cdn.example.com/mail.png" width="16"></a>'
    '</td></tr></tbody></table>')


def test_typische_generator_signatur():
    sauber, entfernt = sh.bereinigen(GENERATOR)
    _harmlos(sauber)
    assert entfernt == ["Attribut color (1)", "Attribut class (1)", "Attribut target (1)",
                        "externes Bild (2)"]
    # Tabelle, Abstaende, Farben und Links bleiben - optisch gleich bis auf die Icons.
    for bleibt in ('cellpadding="0"', 'cellspacing="0"', 'border="0"', 'role="presentation"',
                   'valign="top"', 'width="30"', "padding:0px 12px 0px 0px",
                   "font-size:18px", "color:rgb(0, 0, 0)", "line-height:22px",
                   'href="tel:+4930123456"', 'href="https://www.linkedin.com/company/x"',
                   'href="mailto:max@muster.de"', "Max Muster", "+49 30 123456"):
        assert bleibt in sauber, bleibt
    assert "<img" not in sauber and "hubspot" not in sauber
    assert sh.bereinigen(sauber) == (sauber, []), "Bereinigen ist idempotent"


def test_hoechstlaenge():
    assert sh.bereinigen("x" * sh.MAX_HTML)[0] == "x" * sh.MAX_HTML
    with pytest.raises(ValueError, match="höchstens 20.000 Zeichen"):
        sh.bereinigen("x" * (sh.MAX_HTML + 1))
    with pytest.raises(ValidationError):
        MailSignaturEingabe(html="x" * (sh.MAX_HTML + 1))
    with pytest.raises(ValidationError):
        MailSignaturEingabe(html=5)
    with pytest.raises(ValidationError):
        MailSignaturEingabe(modus="pdf")
    assert sh.bereinigen(None) == ("", []) and sh.bereinigen("   ") == ("", [])


# ---------------------------------------------------------------------------
# Teil 1: Platzhalter
# ---------------------------------------------------------------------------

def test_platzhalter_ueberstehen_das_speichern():
    roh = ('<img src="{{logo}}" alt="Logo"><a href="{{ website }}">{{website}}</a>'
           '<a href="mailto:{{email}}">{{ email }}</a><img src="{{website}}">')
    sauber, entfernt = sh.bereinigen(roh)
    assert '<img src="{{logo}}" alt="Logo">' in sauber
    assert 'href="{{ website }}"' in sauber and 'href="mailto:{{email}}"' in sauber
    assert sauber.count("<img") == 1, "nur {{logo}} ist als Bildquelle erlaubt"
    assert entfernt == ["Bild mit ungültiger Quelle (1)"]


def test_platzhalter_werte_sind_escaped_und_werden_neu_geprueft():
    werte = {"name": '"><script>alert(1)</script>', "firma": "M & S", "website": "javascript:alert(1)"}
    html = sh.rendern('<p title="{{name}}">{{ name }} – {{firma}} {{unbekannt}} {{Name}}</p>'
                      '<a href="{{website}}">w</a><a href="https://x.de/{{firma}}">f</a>',
                      werte, links={"website": None})
    _harmlos(html)
    assert "&lt;script&gt;" in html and "M &amp; S" in html
    assert "{{unbekannt}}" in html and "{{Name}}" in html, "unbekannte bleiben als Text stehen"
    assert '<a rel="noopener noreferrer">w</a>' in html, "javascript: faellt beim Rendern heraus"
    # Ohne Linkform: der Wert selbst - ein `javascript:` fiele auch dann heraus.
    html = sh.rendern('<a href="{{website}}">w</a>', {"website": "javascript:alert(1)"})
    assert "javascript" not in html


def test_platzhalter_der_signatur():
    eintrag = {**ms.eintrag("verkauf"), "bezeichnung": {"de": "Vertrieb", "en": "Sales", "tr": ""},
               "telefon": "0800 1"}
    werte, links = ms.platzhalter("verkauf", eintrag, FIRMA,
                                  {**NUTZER, "email": "max@muster.de"}, "en")
    assert werte == {
        "name": "Max Muster", "vorname": "Max", "nachname": "Muster", "funktion": "Einkauf",
        "durchwahl": "+49 30 123456-12", "email": "max@muster.de", "bezeichnung": "Sales",
        "firma": "Muster Verpackung GmbH", "telefon": "0800 1", "website": "www.muster.de",
        "anschrift": "Hauptstr. 1, 44787 Bochum"}
    assert links == {"website": "https://www.muster.de", "email": "mailto:max@muster.de",
                     "telefon": "tel:08001", "durchwahl": "tel:+493012345612"}
    werte, _ = ms.platzhalter("verkauf", eintrag, FIRMA, {**NUTZER, "email": "max@muster.de"},
                              "de", absender_email="postfach@muster.de")
    assert werte["email"] == "postfach@muster.de", "die Adresse des eigenen Postfachs"
    assert set(werte) | {"logo"} == set(ms.PLATZHALTER)


def _abteilung(art, html, **mehr):
    return {**ms.eintrag(art), "modus": "html", "html": sh.bereinigen(html)[0], **mehr}


def test_abteilungs_html_mit_platzhaltern_und_links():
    html, anhaenge = ms.signatur_html(
        "buchhaltung", firma=FIRMA, nutzer={**NUTZER, "email": "max@muster.de"},
        eintrag=_abteilung("buchhaltung",
                           '<table><tr><td>{{firma}}<br><a href="{{website}}">{{website}}</a>'
                           '<br><a href="{{email}}">{{email}}</a><br>'
                           '<a href="{{telefon}}">{{telefon}}</a></td></tr></table>'))
    assert anhaenge == [], "ohne {{logo}} kein Logo-Anhang"
    assert "Muster Verpackung GmbH" in html
    assert '<a href="https://www.muster.de" rel="noopener noreferrer">www.muster.de</a>' in html
    assert '<a href="mailto:max@muster.de" rel="noopener noreferrer">max@muster.de</a>' in html
    assert '<a href="tel:+4930123456" rel="noopener noreferrer">+49 30 123456</a>' in html
    assert "<p>" not in html, "Buchhaltung: ohne persoenlichen Teil"
    _harmlos(html)


def test_logo_nur_wenn_verwendet():
    logo = _data("png", PNG)
    eintrag = _abteilung("verkauf", '<img src="{{logo}}" alt="Logo" width="80"><p>{{firma}}</p>',
                         logo_data=logo, mit_person=False)
    html, anhaenge = ms.signatur_html("verkauf", eintrag=eintrag, firma=FIRMA, nutzer=NUTZER)
    assert '<img src="cid:signatur-logo-verkauf" alt="Logo" width="80">' in html
    assert anhaenge == [ms.logo_anhang("verkauf", "png", logo.split(",", 1)[1])]

    # Ohne Logo (kein eigenes, keins in den Firmendaten): das img faellt weg.
    eintrag["logo_data"] = None
    html, anhaenge = ms.signatur_html("verkauf", eintrag=eintrag, firma=FIRMA, nutzer=NUTZER)
    assert "<img" not in html and anhaenge == [] and "Muster Verpackung GmbH" in html

    # {{logo}} als Text: kein Bild, kein Anhang.
    eintrag = _abteilung("einkauf", "<p>{{logo}}{{firma}}</p>")
    html, anhaenge = ms.signatur_html("einkauf", eintrag=eintrag, firma={}, nutzer=None)
    assert anhaenge == [] and "cid:" not in html

    # Einkauf: das mitgelieferte Logo.
    eintrag = _abteilung("einkauf", '<img src="{{logo}}">')
    html, anhaenge = ms.signatur_html("einkauf", eintrag=eintrag, firma={}, nutzer=None)
    assert anhaenge[0]["content"] == base64.b64encode(VORGABE_PNG).decode()


def test_regel_des_abteilungs_html():
    abteilung = _abteilung("verkauf", "<div>Block {{firma}}</div>")
    # Mit Person: persoenlicher Teil darueber, dann das eigene HTML statt des Firmenblocks.
    html, _ = ms.signatur_html("verkauf", eintrag=abteilung, firma=FIRMA, nutzer=NUTZER)
    assert html == "<p>Max Muster<br>Einkauf<br>+49 30 123456-12</p>\n" \
                   "<div>Block Muster Verpackung GmbH</div>"
    # Leeres HTML: wie die festen Felder.
    leer = {**abteilung, "html": ""}
    assert ms.signatur_html("verkauf", eintrag=leer, firma=FIRMA, nutzer=NUTZER) == \
        ms.signatur_html("verkauf", eintrag={**leer, "modus": "felder"}, firma=FIRMA, nutzer=NUTZER)
    # Modus Felder: ein gespeichertes HTML bleibt liegen, gilt aber nicht.
    html, _ = ms.signatur_html("verkauf", eintrag={**abteilung, "modus": "felder"}, firma=FIRMA,
                               nutzer=NUTZER)
    assert "Block" not in html and "<table" in html
    # Nicht aktiv: wie bisher, nur der persoenliche Teil.
    html, anhaenge = ms.signatur_html("verkauf", eintrag={**abteilung, "aktiv": False},
                                      firma=FIRMA, nutzer=NUTZER)
    assert "Block" not in html and anhaenge == []


def test_gespeichertes_html_wird_beim_rendern_erneut_bereinigt():
    """Auch ein an der Bereinigung vorbei in die Datenbank geratenes HTML."""
    eintrag = {**ms.eintrag("verkauf"), "modus": "html", "mit_person": False,
               "html": '<script>alert(1)</script><p onclick="x">ok</p>'
                       '<img src="https://example.com/t.png">'}
    html, anhaenge = ms.signatur_html("verkauf", eintrag=eintrag, firma=FIRMA, nutzer=NUTZER)
    assert html == "<p>ok</p>" and anhaenge == []


PROFIL = {**NUTZER, "email": "max@muster.de", "email_signature": "Text-Signatur",
          "email_signature_modus": "html",
          "email_signature_html": sh.bereinigen(
              '<table><tr><td><img src="{{logo}}" width="40"></td>'
              '<td><b>{{name}}</b><br>{{funktion}} · <a href="{{email}}">{{email}}</a>'
              '</td></tr></table>')[0]}


def test_profil_html_nur_mit_schalter():
    eintrag = ms.eintrag("einkauf")
    ohne, _ = ms.signatur_html("einkauf", eintrag=eintrag, firma={}, nutzer=PROFIL)
    assert "<p>Text-Signatur</p>" in ohne and "<b>Max Muster</b>" not in ohne
    mit, anhaenge = ms.signatur_html("einkauf", eintrag=eintrag, firma={}, nutzer=PROFIL,
                                     html_erlaubt=True)
    assert "Text-Signatur" not in mit
    assert mit.startswith("<table><tbody><tr><td><img src=\"cid:signatur-logo-einkauf\"")
    assert "<b>Max Muster</b><br>Einkauf · " in mit
    assert '<a href="mailto:max@muster.de" rel="noopener noreferrer">max@muster.de</a>' in mit
    assert "Einkaufsabteilung" in mit, "der Firmenblock darunter"
    assert len(anhaenge) == 1, "Profil und Block teilen sich ein Logo"
    _harmlos(mit)

    # Modus Text: das HTML bleibt liegen und gilt nicht.
    text, _ = ms.signatur_html("einkauf", eintrag=eintrag, firma={}, html_erlaubt=True,
                               nutzer={**PROFIL, "email_signature_modus": "text"})
    assert "<p>Text-Signatur</p>" in text
    # Ohne persoenlichen Teil (Buchhaltung): auch kein Profil-HTML.
    html, _ = ms.signatur_html("buchhaltung", eintrag=ms.eintrag("buchhaltung"), firma=FIRMA,
                               nutzer=PROFIL, html_erlaubt=True)
    assert "Max Muster" not in html


def test_profil_html_auch_beim_rueckfall():
    """Abteilungssignatur abgeschaltet: der persoenliche Teil allein - mit
    Schalter das Profil-HTML, dessen {{logo}} das Logo dieser Signatur nimmt."""
    eintrag = {**ms.eintrag("verkauf"), "aktiv": False, "logo_data": _data("jpeg", JPEG)}
    html, anhaenge = ms.signatur_html("verkauf", eintrag=eintrag, firma=FIRMA, nutzer=PROFIL,
                                      html_erlaubt=True, absender_email="postfach@muster.de")
    assert 'src="cid:signatur-logo-verkauf"' in html and "postfach@muster.de" in html
    assert [a["content_type"] for a in anhaenge] == ["image/jpeg"]
    html, anhaenge = ms.signatur_html("verkauf", eintrag=eintrag, firma=FIRMA, nutzer=PROFIL)
    assert html == "<p>Text-Signatur</p>" and anhaenge == []


def test_absenderadresse_nur_bei_bedarf():
    assert not ms.braucht_absender_email(ms.eintrag("verkauf"), PROFIL, False)
    assert ms.braucht_absender_email(ms.eintrag("verkauf"), PROFIL, True)
    assert ms.braucht_absender_email(_abteilung("verkauf", "<p>{{ email }}</p>"), NUTZER, False)
    assert not ms.braucht_absender_email(
        {**_abteilung("verkauf", "<p>{{ email }}</p>"), "modus": "felder"}, NUTZER, False)


def test_eintrag_und_aenderungen():
    e = ms.eintrag("verkauf", {"modus": "html", "html": "<p>x</p>"})
    assert e["modus"] == "html" and e["html"] == "<p>x</p>"
    assert ms.eintrag("verkauf", {"modus": "pdf", "html": 5})["modus"] == "felder"
    bericht = []
    neu = ms.mit_aenderungen(e, MailSignaturEingabe(html='<p onclick="x">y</p><script>z</script>'),
                             bericht=bericht)
    assert neu["html"] == "<p>y</p>" and neu["modus"] == "html"
    assert bericht == ["Attribut onclick (1)", "script (1)"]
    assert ms.mit_aenderungen(e, MailSignaturEingabe(modus=None))["modus"] == "html"
    assert ms.mit_aenderungen(e, MailSignaturEingabe(html=None))["html"] == ""
    assert ms.mit_aenderungen(e, MailSignaturEingabe(firma="F"))["html"] == "<p>x</p>"
    assert {"modus", "html"} <= set(ms.SCHLUESSEL)
    assert ms.antwort("verkauf", e, FIRMA)["modus"] == "html"


def test_pseudonym_leert_die_html_signatur():
    from routes.helpers import loeschen

    neu = loeschen.mitarbeiter_pseudonym({"id": "u-1", "email": "max@firma.de"})
    assert neu["email_signature_html"] is None and neu["email_signature_modus"] == "text"


# ---------------------------------------------------------------------------
# Teil 2: API
# ---------------------------------------------------------------------------

#: Die Signaturfelder des Admins, die die Profiltests veraendern.
PROFILFELDER = ("email_signature", "email_signature_html", "email_signature_modus")


@pytest.fixture
def profil_gesichert(admin):
    """Die Signaturfelder des Admins - danach genau so zurueck."""
    _, nutzer = admin
    client, db = _mongo()
    vorher = db.users.find_one({"id": nutzer["id"]}, {"_id": 0}) or {}
    try:
        yield db
    finally:
        setzen = {f: vorher[f] for f in PROFILFELDER if f in vorher}
        weg = {f: "" for f in PROFILFELDER if f not in vorher}
        aenderung = {**({"$set": setzen} if setzen else {}), **({"$unset": weg} if weg else {})}
        if aenderung:
            db.users.update_one({"id": nutzer["id"]}, aenderung)
        client.close()


def _schalter(s, an: bool):
    r = s.put(f"{BASE_URL}/api/mail-signature-options", json={"mitarbeiter_html": an},
              timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json() == {"mitarbeiter_html": an}


@pytest.fixture(scope="module")
def mitarbeiter(admin):
    """Ein Mitarbeiter mit Einstellungsrecht (kein Admin) und einer ohne."""
    s, _ = admin
    passwort = f"Signatur-Html-{uuid.uuid4().hex[:8]}"
    zugaenge, angelegt = {}, []
    for name, recht in (("ohne", False), ("mit", True)):
        email = f"signatur-html-{name}-{uuid.uuid4().hex[:8]}@example.com"
        r = s.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
            "email": email, "password": passwort, "role": "employee",
            "first_name": "Html", "last_name": name.title(),
            "permissions": {"can_view_sales": True, "can_view_settings": recht,
                            "can_edit_settings": recht}})
        assert r.status_code in (200, 201), r.text
        angelegt.append(r.json()["id"])
        zugaenge[name] = (_anmelden(email, passwort)[0], r.json()["id"])
    try:
        yield zugaenge
    finally:
        for nutzer_id in angelegt:
            s.delete(f"{BASE_URL}/api/users/{nutzer_id}", timeout=TIMEOUT)


@braucht_db
def test_html_modus_speichern_und_lesen(admin, gesichert):
    s, _ = admin
    r = _put(s, "verkauf", modus="html",
             html='<script>alert(1)</script><p onclick="x">{{firma}}</p>'
                  '<img src="https://example.com/i.png"><img src="{{logo}}">')
    assert r.status_code == 200, r.text
    e = r.json()
    assert e["modus"] == "html"
    assert e["html"] == '<p>{{firma}}</p><img src="{{logo}}">'
    assert e["html_entfernt"] == ["script (1)", "Attribut onclick (1)", "externes Bild (1)"]
    gelesen = s.get(f"{BASE_URL}/api/mail-signatures", timeout=TIMEOUT).json()
    verkauf = next(x for x in gelesen if x["key"] == "verkauf")
    assert "html_entfernt" not in verkauf and verkauf["html"] == e["html"]
    dok = gesichert.mail_signaturen.find_one({"key": "verkauf"})
    assert dok["html"] == e["html"] and dok["modus"] == "html" and "html_entfernt" not in dok

    # Nur der Modus: das HTML bleibt; ohne html-Feld ist der Bericht leer.
    r = _put(s, "verkauf", modus="felder")
    assert r.json()["html"] == e["html"] and r.json()["html_entfernt"] == []
    assert _put(s, "verkauf", modus="pdf").status_code == 422


@braucht_db
def test_vorschau_mit_html(admin, gesichert):
    s, _ = admin
    r = s.post(f"{BASE_URL}/api/mail-signatures/einkauf/preview", timeout=TIMEOUT,
               json={"modus": "html", "mit_person": False,
                     "html": '<p style="position:fixed;color:red">{{firma}} '
                             '<a href="{{website}}">Web</a></p><img src="{{logo}}" alt="L">'
                             '<iframe src="https://example.com"></iframe>'})
    assert r.status_code == 200, r.text
    daten = r.json()
    assert daten["entfernt"] == ["Stil position (1)", "iframe (1)"]
    html = daten["html"]
    assert '<p style="color:red">Enol Folien &amp; Verpackungen GmbH ' in html
    assert 'href="https://www.enolfolien.de"' in html
    assert f'src="data:image/png;base64,{base64.b64encode(VORGABE_PNG).decode()}"' in html
    assert "<iframe" not in html and "position" not in html
    assert gesichert.mail_signaturen.find_one({"key": "einkauf", "modus": "html"}) is None


@braucht_db
def test_html_hoechstens_20000_zeichen(admin, gesichert):
    s, _ = admin
    zu_lang = "<p>" + "x" * 20_000 + "</p>"
    assert _put(s, "verkauf", modus="html", html=zu_lang).status_code == 422
    r = s.post(f"{BASE_URL}/api/mail-signatures/verkauf/preview", json={"html": zu_lang},
               timeout=TIMEOUT)
    assert r.status_code == 422
    assert gesichert.mail_signaturen.find_one({"key": "verkauf", "html": zu_lang}) is None
    assert _put(s, "verkauf", html="x" * 20_000).status_code == 200


@braucht_db
def test_optionen(admin, mitarbeiter, gesichert):
    s, _ = admin
    gesichert.mail_signaturen.delete_many({"key": "optionen"})
    r = s.get(f"{BASE_URL}/api/mail-signature-options", timeout=TIMEOUT)
    assert r.status_code == 200 and r.json() == {"mitarbeiter_html": False}, "Vorgabe: aus"
    _schalter(s, True)
    assert s.get(f"{BASE_URL}/api/mail-signature-options",
                 timeout=TIMEOUT).json() == {"mitarbeiter_html": True}
    assert [e["key"] for e in s.get(f"{BASE_URL}/api/mail-signatures", timeout=TIMEOUT).json()] \
        == ["einkauf", "verkauf", "buchhaltung"], "die Optionen sind keine Signatur"
    assert s.put(f"{BASE_URL}/api/mail-signature-options", json={"mitarbeiter_html": "ja"},
                 timeout=TIMEOUT).status_code == 422

    mit, _ = mitarbeiter["mit"]
    ohne, _ = mitarbeiter["ohne"]
    assert mit.get(f"{BASE_URL}/api/mail-signature-options", timeout=TIMEOUT).status_code == 200
    assert mit.put(f"{BASE_URL}/api/mail-signature-options", json={"mitarbeiter_html": False},
                   timeout=TIMEOUT).status_code == 403
    assert ohne.get(f"{BASE_URL}/api/mail-signature-options", timeout=TIMEOUT).status_code == 403
    assert gesichert.mail_signaturen.find_one({"key": "optionen"})["mitarbeiter_html"] is True


@braucht_db
def test_profil_html_nur_mit_freigabe(admin, mitarbeiter, gesichert, profil_gesichert):
    s, nutzer = admin
    _schalter(s, False)
    for rumpf in ({"email_signature_modus": "html"}, {"email_signature_html": "<p>x</p>"}):
        r = s.patch(f"{BASE_URL}/api/users/me", json=rumpf, timeout=TIMEOUT)
        assert r.status_code == 409, r.text
        assert "nicht freigegeben" in r.json()["detail"]
    # Leeren und Text gehen immer.
    r = s.patch(f"{BASE_URL}/api/users/me", timeout=TIMEOUT,
                json={"email_signature_html": "", "email_signature_modus": "text"})
    assert r.status_code == 200, r.text
    assert r.json()["email_signature_html"] is None and r.json()["signatur_html_erlaubt"] is False

    _schalter(s, True)
    r = s.patch(f"{BASE_URL}/api/users/me", timeout=TIMEOUT, json={
        "email_signature_modus": "html",
        "email_signature_html": '<p onmouseover="x">{{name}}</p><script>y</script>'})
    assert r.status_code == 200, r.text
    antwort = r.json()
    assert antwort["email_signature_html"] == "<p>{{name}}</p>"
    assert antwort["email_signature_modus"] == "html"
    assert antwort["email_signature_html_entfernt"] == ["Attribut onmouseover (1)", "script (1)"]
    assert antwort["signatur_html_erlaubt"] is True

    r = s.get(f"{BASE_URL}/api/users/{nutzer['id']}", timeout=TIMEOUT)
    assert r.json()["email_signature_html"] == "<p>{{name}}</p>"
    assert r.json()["signatur_html_erlaubt"] is True
    assert r.json()["email_signature_html_entfernt"] is None

    assert s.patch(f"{BASE_URL}/api/users/me", json={"email_signature_modus": "pdf"},
                   timeout=TIMEOUT).status_code == 422
    assert s.patch(f"{BASE_URL}/api/users/me", json={"email_signature_html": "x" * 20_001},
                   timeout=TIMEOUT).status_code == 422

    # Ausschalten: das HTML bleibt liegen.
    _schalter(s, False)
    r = s.get(f"{BASE_URL}/api/users/{nutzer['id']}", timeout=TIMEOUT)
    assert r.json()["email_signature_html"] == "<p>{{name}}</p>"
    assert r.json()["signatur_html_erlaubt"] is False

    # Der Admin setzt die Felder eines anderen nicht ueber `PUT /users/{id}`.
    _, andere_id = mitarbeiter["ohne"]
    r = s.put(f"{BASE_URL}/api/users/{andere_id}", timeout=TIMEOUT, json={
        "email_signature_html": "<p>fremd</p>", "email_signature_modus": "html",
        "first_name": "Html"})
    assert r.status_code == 200, r.text
    satz = profil_gesichert.users.find_one({"id": andere_id})
    assert satz.get("email_signature_html") is None
    assert satz.get("email_signature_modus") in (None, "text")
    # Fremde Zugaenge tragen den Schalter nicht.
    assert s.get(f"{BASE_URL}/api/users/{andere_id}",
                 timeout=TIMEOUT).json()["signatur_html_erlaubt"] is None


@braucht_db
def test_belegvorschauen_mit_eigenem_html(admin, belege, gesichert, profil_gesichert):
    """Angebot mit Profil-HTML, Bestellung und Rechnung mit Abteilungs-HTML."""
    s, nutzer = admin
    marke = f"Html-{uuid.uuid4().hex[:6]}"
    _schalter(s, True)
    r = s.patch(f"{BASE_URL}/api/users/me", timeout=TIMEOUT, json={
        "email_signature_modus": "html",
        "email_signature_html": f'<div class="x">{marke}-profil {{{{vorname}}}}</div>'})
    assert r.status_code == 200, r.text
    assert _put(s, "verkauf", aktiv=True, mit_person=True, modus="felder").status_code == 200
    assert _put(s, "einkauf", aktiv=True, mit_person=False, modus="html",
                html=f'<p>{marke}-einkauf {{{{firma}}}}</p><img src="{{{{logo}}}}">',
                logo_data=_data("gif", GIF)).status_code == 200
    assert _put(s, "buchhaltung", aktiv=True, mit_person=False, modus="html",
                html=f"<p>{marke}-buchhaltung</p>").status_code == 200

    def vorschau(pfad):
        r = s.post(f"{BASE_URL}/api{pfad}", json={"language": "de"}, timeout=TIMEOUT)
        assert r.status_code == 200, f"{pfad}: {r.text}"
        return r.json()["html"]

    angebot = vorschau(belege["verkauf"][0])
    vorname = nutzer.get("first_name") or ""
    assert f"<div>{marke}-profil {vorname}" in angebot, "class faellt weg, {{vorname}} ersetzt"
    assert "{{vorname}}" not in angebot
    bestellung = vorschau(belege["einkauf"][1])
    assert f"<p>{marke}-einkauf " in bestellung
    assert f'src="data:image/gif;base64,{base64.b64encode(GIF).decode()}"' in bestellung
    assert f"{marke}-profil" not in bestellung, "Einkauf hier ohne persoenlichen Teil"
    assert f"<p>{marke}-buchhaltung</p>" in vorschau(belege["buchhaltung"][0])

    # Schalter aus: das Angebot zeigt wieder die Text-Signatur.
    _schalter(s, False)
    assert f"{marke}-profil" not in vorschau(belege["verkauf"][0])
