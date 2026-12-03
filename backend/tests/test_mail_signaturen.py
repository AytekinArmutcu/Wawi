"""
Mail-Signaturen der Abteilungen (CLAUDE.md 5.9c, „Mail-Signaturen“).

Drei in der Oberflaeche pflegbare Firmensignaturen - ``einkauf``
(Einkaufsanfrage, Bestellung), ``verkauf`` (Angebot, AB), ``buchhaltung``
(Rechnung) -, aus festen Feldern zu einem Firmenblock mit Logo gesetzt,
darueber optional der persoenliche Teil des Absenders.

Teil 1 prueft die reinen Funktionen (`services/mail_signatur.py`, das
Eingabemodell), Teil 2 die API (`/api/mail-signatures`) und die
Mail-Vorschauen der fuenf Belege. **Kein Versand** (CLAUDE.md 5.9): nur
Vorschau-Endpunkte und Renderfunktionen. Jeder Test der API stellt den Stand
der Sammlung ``mail_signaturen`` wieder her, den er vorgefunden hat.
"""
import base64
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from pydantic import ValidationError  # noqa: E402

from models.mail_signatur import MailSignaturEingabe, SignaturVorschauEingabe  # noqa: E402
from models.settings import MAX_SIGNATUR_LOGO_BYTES, pruefe_signatur_logo  # noqa: E402
from services import mail_signatur as ms  # noqa: E402
from services.email_service import EmailService, vorschau_mit_logo  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
TIMEOUT = 30
braucht_db = pytest.mark.skipif(
    not (BASE_URL and os.environ.get("DB_NAME")),
    reason="braucht Backend und dessen Datenbank (REACT_APP_BACKEND_URL, DB_NAME)")

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
GIF = b"GIF89a" + b"\x00" * 32
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"></svg>'
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 16
VORGABE_PNG = (ms.SIGNATUREN / "einkauf-logo.png").read_bytes()
X = '<img src=x onerror="alert(1)">'


def _data(typ, roh):
    return f"data:image/{typ};base64,{base64.b64encode(roh).decode()}"


FIRMA = {"company_name": "Muster Verpackung GmbH", "phone": "+49 30 123456",
         "email": "info@muster.de", "website": "www.muster.de", "street": "Hauptstr. 1",
         "postal_code": "44787", "city": "Bochum", "iban": "DE00"}
NUTZER = {"first_name": "Max", "last_name": "Muster", "job_title": "Einkauf",
          "phone": "+49 30 123456-12"}


def _render(art, sprache="de", nutzer=NUTZER, firma=FIRMA, **aenderung):
    eintrag = {**ms.eintrag(art), **aenderung}
    return ms.signatur_html(art, eintrag=eintrag, firma=firma, nutzer=nutzer, sprache=sprache)


# ---------------------------------------------------------------------------
# Teil 1: Vorgaben und Eintrag
# ---------------------------------------------------------------------------

def test_vorgaben_je_art():
    einkauf, verkauf, buchhaltung = (ms.eintrag(a) for a in ms.ARTEN)
    assert ms.ARTEN == ("einkauf", "verkauf", "buchhaltung")
    assert einkauf["aktiv"] and einkauf["mit_person"]
    assert einkauf["bezeichnung"] == {"de": "Einkaufsabteilung", "en": "Purchasing department",
                                      "tr": "Satın alma departmanı"}
    assert einkauf["firma"] == "Enol Folien & Verpackungen GmbH"
    assert einkauf["telefon"] == "+49 (0)451 880 523 0"
    assert einkauf["email"] == "einkauf@enolfolien.de"
    assert verkauf["aktiv"] and verkauf["mit_person"]
    assert buchhaltung["aktiv"] and not buchhaltung["mit_person"]
    for e in (verkauf, buchhaltung):
        assert e["bezeichnung"] == {"de": "", "en": "", "tr": ""}
        assert all(e[f] == "" for f in ms.FELDER) and e["zusatz"] == ""
    assert all(e["logo_data"] is None and e["updated_at"] is None
               for e in (einkauf, verkauf, buchhaltung))
    # Jede Anfrage bekommt ihre eigene Kopie der Vorgaben.
    einkauf["bezeichnung"]["de"] = "veraendert"
    assert ms.eintrag("einkauf")["bezeichnung"]["de"] == "Einkaufsabteilung"


def test_eintrag_legt_das_dokument_ueber_die_vorgaben():
    e = ms.eintrag("einkauf", {"id": "x", "key": "einkauf", "aktiv": False,
                               "bezeichnung": {"en": "Buying"}, "firma": "",
                               "logo_data": "", "fremd": "egal"})
    assert e["aktiv"] is False and e["mit_person"] is True
    assert e["bezeichnung"] == {"de": "Einkaufsabteilung", "en": "Buying",
                                "tr": "Satın alma departmanı"}
    assert e["firma"] == "", "leer gespeichert heisst: Firmendaten"
    assert e["logo_data"] is None and "fremd" not in e and "id" not in e


def test_mit_aenderungen_nur_genannte_felder():
    basis = ms.eintrag("verkauf")
    basis["logo_data"] = _data("png", PNG)
    neu = ms.mit_aenderungen(basis, MailSignaturEingabe(firma="Neu", bezeichnung={"en": "Sales"}))
    assert neu["firma"] == "Neu" and neu["bezeichnung"] == {"de": "", "en": "Sales", "tr": ""}
    assert neu["logo_data"] == basis["logo_data"], "weggelassen = unveraendert"
    assert neu["aktiv"] is True
    assert ms.mit_aenderungen(basis, MailSignaturEingabe(logo_data=None))["logo_data"] is None
    assert ms.mit_aenderungen(basis, MailSignaturEingabe(logo_data=""))["logo_data"] is None
    assert ms.mit_aenderungen(basis, MailSignaturEingabe(aktiv=None))["aktiv"] is True
    assert ms.mit_aenderungen(basis, MailSignaturEingabe(firma=None))["firma"] == ""
    assert basis["firma"] == "", "die Basis bleibt unberuehrt"


def test_felder_fallen_auf_die_firmendaten_zurueck():
    assert ms.feld_vorgaben(FIRMA) == {
        "firma": "Muster Verpackung GmbH", "telefon": "+49 30 123456", "email": "info@muster.de",
        "website": "www.muster.de", "anschrift": "Hauptstr. 1, 44787 Bochum"}
    assert ms.feld_vorgaben({"street": "S", "city": "Ort"})["anschrift"] == "S, Ort"
    assert ms.feld_vorgaben({"postal_code": "1"})["anschrift"] == "1"
    assert ms.feld_vorgaben(None) == {f: "" for f in ms.FELDER}
    wirksam = ms.wirksame_felder({**ms.eintrag("verkauf"), "telefon": "0800 1"}, FIRMA)
    assert wirksam["telefon"] == "0800 1" and wirksam["firma"] == "Muster Verpackung GmbH"


@pytest.mark.parametrize("bezeichnung, sprache, erwartet", [
    ({"de": "Einkauf", "en": "Purchasing", "tr": "Satın alma"}, "tr", "Satın alma"),
    ({"de": "Einkauf", "en": "", "tr": ""}, "en", "Einkauf"),
    ({"de": "Einkauf", "en": "Purchasing", "tr": ""}, "fr", "Einkauf"),
    ({"de": "", "en": "Purchasing", "tr": ""}, "tr", ""),
    ({"de": "  ", "en": "", "tr": ""}, "de", ""),
])
def test_bezeichnung_je_sprache_mit_rueckfall(bezeichnung, sprache, erwartet):
    assert ms.bezeichnung_fuer({"bezeichnung": bezeichnung}, sprache) == erwartet


# ---------------------------------------------------------------------------
# Teil 1: die Regel
# ---------------------------------------------------------------------------

def test_aktiv_mit_person():
    html, _ = _render("verkauf")
    person, block = html.split("\n", 1)
    assert person == "<p>Max Muster<br>Einkauf<br>+49 30 123456-12</p>"
    assert block.startswith("<table") and block.endswith("</table>")
    assert ">Muster Verpackung GmbH</td>" in block
    assert "DE00" not in html, "nur die genannten Firmendaten"


def test_eigene_signatur_des_nutzers_ersetzt_den_namen():
    html, _ = _render("verkauf", nutzer={**NUTZER, "email_signature": " Max\nVertrieb & Co "})
    assert html.startswith("<p>Max<br>Vertrieb &amp; Co</p>\n<table")
    assert "Einkauf<br>" not in html


def test_aktiv_ohne_person():
    html, _ = _render("buchhaltung")
    assert html.startswith("<table") and "Max" not in html
    html, _ = _render("verkauf", mit_person=False)
    assert html.startswith("<table") and "Max" not in html


def test_person_ohne_angaben_bleibt_weg():
    html, _ = _render("verkauf", nutzer={})
    assert html.startswith("<table") and "<p>" not in html


def test_abgeschaltet_gilt_die_fruehere_signatur():
    """Nicht aktiv: nur der persoenliche Teil in der frueheren Form, samt
    Rueckfall auf die Firmendaten - eine Mail ohne Signatur gibt es nicht."""
    html, anhaenge = _render("einkauf", aktiv=False)
    assert html == ("<p>Max Muster<br>Muster Verpackung GmbH<br>+49 30 123456"
                    "<br>info@muster.de<br>www.muster.de</p>")
    assert anhaenge == []
    html, _ = _render("buchhaltung", aktiv=False, nutzer={"email_signature": "Gruss\nMax"})
    assert html == "<p>Gruss<br>Max</p>"
    assert _render("verkauf", aktiv=False, nutzer=None, firma={})[0] == ""


def test_ohne_jede_angabe_kein_block():
    html, anhaenge = ms.signatur_html("verkauf", eintrag=ms.eintrag("verkauf"), firma={},
                                      nutzer=None)
    assert html == "" and anhaenge == []


def test_ohne_bezeichnung_rueckt_die_firma_in_die_titelzeile():
    html, _ = _render("verkauf", nutzer=None)
    titel = 'font-size:18px;line-height:22px;font-weight:700;color:#22222a;mso-line-height-rule:exactly;">'
    assert f"{titel}Muster Verpackung GmbH</td>" in html
    html, _ = _render("verkauf", nutzer=None, bezeichnung={"de": "Vertrieb", "en": "", "tr": ""})
    assert f"{titel}Vertrieb</td>" in html
    assert 'padding-top:1px;font-size:12px;line-height:17px;color:#6e6e78;' \
           'mso-line-height-rule:exactly;">Muster Verpackung GmbH</td>' in html


def test_zusatz_unter_dem_block_mit_umbruechen():
    html, _ = _render("buchhaltung", zusatz="Geschäftsführer: A & B\nHRB 1234")
    assert ">Geschäftsführer: A &amp; B<br>HRB 1234</td></tr></table>" in html
    assert html.index(">Hauptstr. 1, 44787 Bochum<") < html.index("HRB 1234")


# ---------------------------------------------------------------------------
# Teil 1: Logo
# ---------------------------------------------------------------------------

def test_logo_rueckfallkette():
    eigenes = _data("jpeg", JPEG)
    firmenlogo = _data("png", PNG)
    firma = {**FIRMA, "logo_data": firmenlogo}
    assert ms.logo_wahl("verkauf", {"logo_data": eigenes}, firma)[0] == "eigen"
    assert ms.logo_wahl("verkauf", {"logo_data": None}, firma) == (
        "firma", "png", base64.b64encode(PNG).decode())
    assert ms.logo_wahl("einkauf", {"logo_data": None}, firma)[:2] == ("vorgabe", "png")
    assert ms.logo_wahl("einkauf", {"logo_data": eigenes}, firma)[:2] == ("eigen", "jpeg")
    assert ms.logo_wahl("buchhaltung", {"logo_data": None}, FIRMA) == ("kein", None, None)


@pytest.mark.parametrize("firmenlogo", [
    _data("svg+xml", SVG), _data("webp", WEBP), _data("png", PNG + b"\x00" * MAX_SIGNATUR_LOGO_BYTES),
    _data("png", JPEG), "data:image/png;base64,kaputt!", "https://firma.de/logo.png",
])
def test_untaugliches_firmenlogo_heisst_kein_logo(firmenlogo):
    """SVG und WebP zeigen viele Mailprogramme nicht, zu Grosses sprengt jede
    Mail; eine Adresse (`logo_url`) wird nie abgerufen."""
    firma = {**FIRMA, "logo_data": firmenlogo, "logo_url": "https://firma.de/logo.png"}
    assert ms.logo_wahl("verkauf", {"logo_data": None}, firma) == ("kein", None, None)
    html, anhaenge = ms.signatur_html("verkauf", eintrag=ms.eintrag("verkauf"), firma=firma,
                                      nutzer=None)
    assert "<img" not in html and "#ddaec1" not in html and anhaenge == []
    assert "firma.de/logo" not in html


def test_logo_als_inline_anhang_und_cid():
    for typ, roh, endung in (("png", PNG, "png"), ("jpeg", JPEG, "jpg"), ("gif", GIF, "gif")):
        html, anhaenge = _render("verkauf", logo_data=_data(typ, roh))
        assert anhaenge == [{"filename": f"signatur-logo-verkauf.{endung}",
                             "content": base64.b64encode(roh).decode(),
                             "content_type": f"image/{typ}",
                             "content_id": "signatur-logo-verkauf"}]
        assert '<img src="cid:signatur-logo-verkauf" alt="Logo" width="78"' in html
        assert "max-width:78px" in html, "ein grosses Logo sprengt die Mail nicht"
        assert "data:" not in html, "die Mail selbst traegt nur den cid:-Verweis"
    _, anhaenge = _render("einkauf")
    assert base64.b64decode(anhaenge[0]["content"]) == VORGABE_PNG


def test_vorschau_ersetzt_jedes_cid():
    _, a1 = _render("verkauf", logo_data=_data("gif", GIF))
    _, a2 = _render("einkauf")
    html = '<img src="cid:signatur-logo-verkauf"><img src="cid:signatur-logo-einkauf">'
    vorschau = vorschau_mit_logo(html, a1 + a2)
    assert "cid:" not in vorschau
    assert f'src="data:image/gif;base64,{base64.b64encode(GIF).decode()}"' in vorschau
    assert 'src="data:image/png;base64,' in vorschau
    assert vorschau_mit_logo(html, ()) == html


def test_vorschau_dokument():
    html = ms.vorschau_dokument("einkauf", eintrag=ms.eintrag("einkauf"), firma=FIRMA,
                                nutzer=NUTZER, sprache="tr")
    assert html.startswith("<!DOCTYPE html>") and html.rstrip().endswith("</html>")
    assert "<p>İyi çalışmalar</p>" in html and "Satın alma departmanı" in html
    assert "cid:" not in html and 'src="data:image/png;base64,' in html
    html = ms.vorschau_dokument("buchhaltung", eintrag=ms.eintrag("buchhaltung"), firma=FIRMA,
                                nutzer=NUTZER, sprache="en")
    assert "<p>Kind regards</p>" in html and "Max" not in html


# ---------------------------------------------------------------------------
# Teil 1: Links und Escaping
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("telefon, href", [
    ("+49 (0)451 880 523 0", "tel:+4904518805230"),
    ("0451 / 88 05", "tel:04518805"),
    ("+49 30 1-2", "tel:+493012"),
    ("Zentrale", None),
    ('" onclick="x()', None),
])
def test_tel_link(telefon, href):
    assert ms.tel_link(telefon) == href


@pytest.mark.parametrize("website, href", [
    ("www.firma.de", "https://www.firma.de"),
    ("firma.de/kontakt?a=1#x", "https://firma.de/kontakt?a=1#x"),
    ("http://firma.de", "http://firma.de"),
    ("HTTPS://Firma.de/", "https://Firma.de/"),
    ("javascript:alert(1)", None),
    ("data:text/html;base64,PGI+", None),
    ('firma.de/" onmouseover="x()', None),
    ("firma.de/<b>", None),
    ("firma de", None),
    ("ftp://firma.de", None),
    ("localhost", None),
])
def test_website_link(website, href):
    assert ms.website_link(website) == href


def test_mail_link_nur_fuer_gueltige_adressen():
    assert ms.mail_link("einkauf@firma.de") == "mailto:einkauf@firma.de"
    assert ms.mail_link('a"@b.de') is None and ms.mail_link("keine Adresse") is None


def test_boesartige_werte_werden_text():
    html, _ = _render("verkauf", telefon="Zentrale", email="kein@", website="javascript:alert(1)")
    assert ('<span style="color:#6e6e78;text-decoration:none;white-space:nowrap;">'
            'javascript:alert(1)</span>') in html

    assert ">Zentrale</span>" in html and ">kein@</span>" in html
    assert "href=\"javascript" not in html and "href=\"data:" not in html


def test_jedes_feld_escaped():
    eintrag = {"aktiv": True, "mit_person": True, "bezeichnung": {"de": X, "en": X, "tr": X},
               "firma": X, "telefon": X, "email": X, "website": X, "anschrift": X,
               "zusatz": X, "logo_data": None}
    html, _ = ms.signatur_html("verkauf", eintrag=eintrag, firma={}, sprache="de",
                               nutzer={"first_name": X, "job_title": X, "phone": X})
    assert "<img" not in html
    assert html.count("&lt;img") == 3 + 7


# ---------------------------------------------------------------------------
# Teil 1: Eingabe
# ---------------------------------------------------------------------------

def test_eingabe_bereinigt():
    e = SignaturVorschauEingabe(firma="  F  ", zusatz="a\r\nb\rc", email="", telefon=None,
                                bezeichnung={"de": " Vertrieb "})
    assert e.firma == "F" and e.zusatz == "a\nb\nc" and e.email == "" and e.telefon == ""
    assert e.bezeichnung.de == "Vertrieb" and e.language == "de"
    assert e.model_fields_set >= {"firma", "zusatz", "email", "telefon", "bezeichnung"}
    assert MailSignaturEingabe(logo_data=_data("jpg", JPEG)).logo_data.startswith(
        "data:image/jpeg;base64,")
    assert MailSignaturEingabe(logo_data="").logo_data is None


@pytest.mark.parametrize("rumpf", [
    {"firma": "x" * 201}, {"telefon": "1" * 61}, {"website": "w" * 201},
    {"anschrift": "a" * 301}, {"zusatz": "z" * 1001}, {"bezeichnung": {"de": "b" * 121}},
    {"email": "keine adresse"}, {"email": "a@b.de" + "x" * 320},
    {"firma": "Tab\tdrin"}, {"anschrift": "Zeile\nzwei"}, {"zusatz": "a\x00b"},
    {"telefon": "0800​1"}, {"firma": 5},
    {"logo_data": _data("svg+xml", SVG)}, {"logo_data": _data("webp", WEBP)},
    {"logo_data": _data("png", PNG + b"\x00" * MAX_SIGNATUR_LOGO_BYTES)},
    {"logo_data": _data("png", JPEG)}, {"logo_data": "https://firma.de/logo.png"},
    {"logo_data": "data:image/png;base64,!!"},
])
def test_eingabe_abgelehnt(rumpf):
    with pytest.raises(ValidationError):
        MailSignaturEingabe(**rumpf)


def test_vorschau_sprache():
    with pytest.raises(ValidationError):
        SignaturVorschauEingabe(language="fr")
    assert SignaturVorschauEingabe(language=None).language == "de"


def test_logo_genau_an_der_grenze():
    assert pruefe_signatur_logo(_data("png", PNG + b"\x00" * (MAX_SIGNATUR_LOGO_BYTES - len(PNG))))
    with pytest.raises(ValueError, match="500 KB"):
        pruefe_signatur_logo(_data("png", PNG + b"\x00" * (MAX_SIGNATUR_LOGO_BYTES - len(PNG) + 1)))


def test_signatur_ist_ein_block_ohne_umschliessenden_absatz():
    html, _ = _render("verkauf")
    mail = EmailService().generate_customer_email_html("quote", None, signatur_html=html)
    assert "<p><table" not in mail and "<p><p>" not in mail
    assert mail.rstrip().endswith("</table>\n</body>\n</html>")


# ---------------------------------------------------------------------------
# Teil 2: gegen die laufende API
# ---------------------------------------------------------------------------

def _mongo():
    from pymongo import MongoClient

    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    return client, client[os.environ.get("DB_NAME", "business_central")]


@pytest.fixture
def gesichert():
    """Der vorgefundene Stand der Sammlung - danach genau so zurueck (ein
    Dokument, das es vorher nicht gab, wird entfernt)."""
    client, db = _mongo()
    vorher = list(db.mail_signaturen.find({}))
    try:
        yield db
    finally:
        db.mail_signaturen.delete_many({"_id": {"$nin": [d["_id"] for d in vorher]}})
        for dokument in vorher:
            db.mail_signaturen.replace_one({"_id": dokument["_id"]}, dokument, upsert=True)
        client.close()


def _anmelden(email, passwort):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": passwort},
               timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s, r.json()["user"]


@pytest.fixture(scope="module")
def admin():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    return _anmelden(os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
                     os.environ.get("TEST_ADMIN_PASSWORD", "admin123"))


@pytest.fixture(scope="module")
def mitarbeiter(admin):
    """Zwei Mitarbeiter: ohne Einstellungsrecht und mit (aber kein Admin)."""
    s, _ = admin
    passwort = f"Signatur-Test-{uuid.uuid4().hex[:8]}"
    zugaenge, angelegt = {}, []
    for name, recht in (("ohne", False), ("mit", True)):
        email = f"signatur-{name}-{uuid.uuid4().hex[:8]}@example.com"
        r = s.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
            "email": email, "password": passwort, "role": "employee",
            "first_name": "Signatur", "last_name": name.title(),
            "permissions": {"can_view_sales": True, "can_view_settings": recht,
                            "can_edit_settings": recht}})
        assert r.status_code in (200, 201), r.text
        angelegt.append(r.json()["id"])
        zugaenge[name] = _anmelden(email, passwort)[0]
    try:
        yield zugaenge
    finally:
        for nutzer_id in angelegt:
            s.delete(f"{BASE_URL}/api/users/{nutzer_id}", timeout=TIMEOUT)


def _liste(s):
    r = s.get(f"{BASE_URL}/api/mail-signatures", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return {e["key"]: e for e in r.json()}


def _put(s, art, **rumpf):
    return s.put(f"{BASE_URL}/api/mail-signatures/{art}", json=rumpf, timeout=TIMEOUT)


@braucht_db
def test_liste_der_drei(admin, gesichert):
    s, _ = admin
    gesichert.mail_signaturen.delete_many({})
    eintraege = _liste(s)
    assert list(eintraege) == ["einkauf", "verkauf", "buchhaltung"]
    firma = s.get(f"{BASE_URL}/api/company-settings", timeout=TIMEOUT).json()
    for art, e in eintraege.items():
        assert set(e) == {"key", "titel", "belege", "aktiv", "mit_person", "bezeichnung",
                          "firma", "telefon", "email", "website", "anschrift", "zusatz",
                          "logo_data", "logo_quelle", "vorgaben", "updated_at",
                          "modus", "html"}, art
        assert e["modus"] == "felder" and e["html"] == "", art
        assert e["vorgaben"] == ms.feld_vorgaben(firma)
        assert e["updated_at"] is None and e["logo_data"] is None, "nichts geseedet"
    assert eintraege["einkauf"]["titel"] == "Einkauf"
    assert eintraege["einkauf"]["belege"] == "Einkaufsanfrage, Bestellung"
    assert eintraege["verkauf"]["belege"] == "Angebot, Auftragsbestätigung"
    assert eintraege["buchhaltung"]["belege"] == "Rechnung"
    assert eintraege["einkauf"]["logo_quelle"] == "vorgabe"
    assert eintraege["einkauf"]["bezeichnung"]["tr"] == "Satın alma departmanı"
    assert eintraege["buchhaltung"]["mit_person"] is False
    assert gesichert.mail_signaturen.count_documents({}) == 0, "Lesen legt nichts an"


@braucht_db
def test_speichern_und_lesen(admin, gesichert):
    s, _ = admin
    logo = _data("png", PNG)
    r = _put(s, "verkauf", aktiv=True, mit_person=False,
             bezeichnung={"de": "Vertrieb", "en": "Sales", "tr": "Satış"}, firma="F & Co",
             telefon="0800 1", email="vertrieb@firma.de", website="firma.de", anschrift="A 1",
             zusatz="Zeile 1\nZeile 2", logo_data=logo, unbekannt="wird ignoriert")
    assert r.status_code == 200, r.text
    gespeichert = r.json()
    assert gespeichert["logo_quelle"] == "eigen" and gespeichert["logo_data"] == logo
    assert gespeichert["firma"] == "F & Co" and gespeichert["mit_person"] is False
    assert gespeichert["updated_at"]
    # `html_entfernt` gibt es nur in der Antwort des Speicherns.
    assert gespeichert.pop("html_entfernt") == []
    assert _liste(s)["verkauf"] == gespeichert

    dok = gesichert.mail_signaturen.find_one({"key": "verkauf"})
    assert dok["id"] and "updated_by" not in dok and "unbekannt" not in dok

    # Weggelassen bleibt; die Bezeichnung nur in der genannten Sprache.
    r = _put(s, "verkauf", firma="", bezeichnung={"en": "Sales team"})
    assert r.status_code == 200, r.text
    e = r.json()
    assert e["firma"] == "" and e["logo_data"] == logo and e["telefon"] == "0800 1"
    assert e["bezeichnung"] == {"de": "Vertrieb", "en": "Sales team", "tr": "Satış"}
    assert gesichert.mail_signaturen.find_one({"key": "verkauf"})["id"] == dok["id"]

    # Logo entfernen: zurueck auf das Firmenlogo bzw. keins.
    r = _put(s, "verkauf", logo_data=None)
    assert r.status_code == 200 and r.json()["logo_data"] is None
    assert r.json()["logo_quelle"] in ("firma", "kein")
    assert gesichert.mail_signaturen.count_documents({"key": "verkauf"}) == 1


@braucht_db
@pytest.mark.parametrize("rumpf", [
    {"firma": "x" * 201}, {"zusatz": "z" * 1001}, {"email": "keine adresse"},
    {"logo_data": _data("svg+xml", SVG)},
    {"logo_data": _data("png", PNG + b"\x00" * MAX_SIGNATUR_LOGO_BYTES)},
    {"bezeichnung": {"de": "b" * 121}}, {"telefon": "a\u0007b"},
])
def test_ungueltige_eingaben(admin, gesichert, rumpf):
    s, _ = admin
    vorher = gesichert.mail_signaturen.find_one({"key": "einkauf"})
    r = _put(s, "einkauf", **rumpf)
    assert r.status_code == 422, r.text
    r = s.post(f"{BASE_URL}/api/mail-signatures/einkauf/preview", json=rumpf, timeout=TIMEOUT)
    assert r.status_code == 422, r.text
    assert gesichert.mail_signaturen.find_one({"key": "einkauf"}) == vorher


@braucht_db
def test_unbekannter_schluessel(admin, gesichert):
    s, _ = admin
    assert _put(s, "lager", firma="x").status_code == 404
    r = s.post(f"{BASE_URL}/api/mail-signatures/lager/preview", json={}, timeout=TIMEOUT)
    assert r.status_code == 404
    assert gesichert.mail_signaturen.count_documents({"key": "lager"}) == 0


@braucht_db
def test_vorschau_schreibt_nichts(admin, gesichert):
    s, nutzer = admin
    gesichert.mail_signaturen.delete_many({"key": "einkauf"})
    vorher = _liste(s)
    r = s.post(f"{BASE_URL}/api/mail-signatures/einkauf/preview", timeout=TIMEOUT,
               json={"language": "en", "bezeichnung": {"en": "Buying & more"}, "zusatz": "HRB 1"})
    assert r.status_code == 200, r.text
    html = r.json()["html"]
    assert html.startswith("<!DOCTYPE html>") and "<p>Kind regards</p>" in html
    assert ">Buying &amp; more</td>" in html and ">HRB 1</td>" in html
    assert "cid:" not in html
    assert f'src="data:image/png;base64,{base64.b64encode(VORGABE_PNG).decode()}"' in html
    name = " ".join(filter(None, (nutzer.get("first_name"), nutzer.get("last_name"))))
    if name and not nutzer.get("email_signature"):
        assert f"<p>{name}" in html, "der persoenliche Teil mit dem aufrufenden Nutzer"
    assert _liste(s) == vorher
    assert gesichert.mail_signaturen.count_documents({"key": "einkauf"}) == 0

    # Ein eigenes Logo im ungespeicherten Stand; ohne Firmenlogo keins.
    r = s.post(f"{BASE_URL}/api/mail-signatures/buchhaltung/preview", timeout=TIMEOUT,
               json={"logo_data": _data("gif", GIF)})
    assert f'src="data:image/gif;base64,{base64.b64encode(GIF).decode()}"' in r.json()["html"]
    r = s.post(f"{BASE_URL}/api/mail-signatures/einkauf/preview", json={"language": "fr"},
               timeout=TIMEOUT)
    assert r.status_code == 422


@braucht_db
def test_rechte(admin, mitarbeiter, gesichert):
    ohne, mit = mitarbeiter["ohne"], mitarbeiter["mit"]
    assert ohne.get(f"{BASE_URL}/api/mail-signatures", timeout=TIMEOUT).status_code == 403
    assert _put(ohne, "verkauf", firma="x").status_code == 403
    assert ohne.post(f"{BASE_URL}/api/mail-signatures/verkauf/preview", json={},
                     timeout=TIMEOUT).status_code == 403
    # Mit Einstellungsrecht lesen und vorschauen, speichern nur Admins - wie
    # die Firmendaten.
    assert mit.get(f"{BASE_URL}/api/mail-signatures", timeout=TIMEOUT).status_code == 200
    assert mit.post(f"{BASE_URL}/api/mail-signatures/verkauf/preview", json={},
                    timeout=TIMEOUT).status_code == 200
    assert _put(mit, "verkauf", firma="x").status_code == 403
    assert gesichert.mail_signaturen.find_one({"key": "verkauf", "firma": "x"}) is None


@pytest.fixture(scope="module")
def belege(admin):
    """Angebot, AB, Einkaufsanfrage, Bestellung und Rechnung fuer die Vorschauen."""
    from _testdaten import Testdaten

    s, _ = admin
    daten = Testdaten(s, f"TEST_Signatur_{uuid.uuid4().hex[:6]}")
    lieferant = daten.lieferant()
    kunde = daten.kunde()
    position = daten.position(daten.artikel(), supplier_id=lieferant["id"],
                              supplier_name=lieferant["name"], purchase_price_per_1000=80.0)
    angebot = daten.angebot(kunde=kunde, positionen=[dict(position)])
    anfrage = daten.einkaufsanfrage(positionen=[dict(position)])
    ab = daten.auftragsbestaetigung(angebot["id"])
    zweites = daten.angebot(kunde=kunde, positionen=[dict(position)])
    daten.freigeben(zweites["id"])
    bestellung = daten.bestellen(zweites["id"])
    r = s.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": kunde["id"], "payment_terms": "net_30",
        "notes": daten.marke,
        "items": [{"article_name": "TEST_Beutel", "quantity": 10000, "price_per_1000": 10.0,
                   "total_price": 100.0, "tax_rate": 19.0}]})
    assert r.status_code in (200, 201), r.text
    rechnung = r.json()
    daten.merken(f"/api/invoices/{rechnung['id']}")
    try:
        yield {
            "verkauf": [f"/sales-quotes/{angebot['id']}/email-preview",
                        f"/order-confirmations/{ab['id']}/email-preview"],
            "einkauf": [f"/purchase-inquiries/{anfrage['id']}/email-preview",
                        f"/purchase-orders/{bestellung['id']}/email-preview"],
            "buchhaltung": [f"/invoices/{rechnung['id']}/email-preview"],
        }
    finally:
        daten.aufraeumen()


@braucht_db
def test_belegvorschauen_tragen_den_firmenblock(admin, belege, gesichert):
    """Angebot, AB, Einkaufsanfrage, Bestellung und Rechnung: Versand und
    Vorschau bauen die Signatur ueber denselben Weg (`signatur_fuer_mail`)."""
    s, _ = admin
    marke = f"Signatur-{uuid.uuid4().hex[:6]}"
    logos = {"einkauf": ("png", PNG), "verkauf": ("jpeg", JPEG), "buchhaltung": ("gif", GIF)}
    for art, (typ, roh) in logos.items():
        r = _put(s, art, aktiv=True, mit_person=False, zusatz=f"{marke}-{art}",
                 bezeichnung={"de": f"{marke} {art}", "en": "", "tr": ""},
                 logo_data=_data(typ, roh))
        assert r.status_code == 200, r.text
    for art, pfade in belege.items():
        typ, roh = logos[art]
        for pfad in pfade:
            r = s.post(f"{BASE_URL}/api{pfad}", json={"language": "en"}, timeout=TIMEOUT)
            assert r.status_code == 200, f"{pfad}: {r.text}"
            html = r.json()["html"]
            assert f">{marke} {art}</td>" in html, f"{pfad}: Bezeichnung (Rueckfall auf de)"
            assert f">{marke}-{art}</td>" in html, pfad
            assert f'src="data:image/{typ};base64,{base64.b64encode(roh).decode()}"' in html, pfad
            assert "cid:" not in html, pfad
            for andere in set(logos) - {art}:
                assert f"{marke}-{andere}" not in html, f"{pfad}: falsche Signatur {andere}"

    # Abgeschaltet: kein Block, kein Logo - die fruehere persoenliche Signatur.
    assert _put(s, "buchhaltung", aktiv=False).status_code == 200
    html = s.post(f"{BASE_URL}/api{belege['buchhaltung'][0]}", json={},
                  timeout=TIMEOUT).json()["html"]
    assert marke not in html and "<img" not in html
