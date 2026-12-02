"""
Angebots- und AB-Mail an den Kunden sind reine Anschreiben (CLAUDE.md 5.9c).

Bis 2026-10-13 wiederholte die Mail den Beleg: grauer Kasten mit Nummer,
Datum und Konditionen, die Positionsliste, die Nettosumme, die
Beleg-Anmerkungen und „Dies ist eine automatisch generierte Nachricht“ -
alles, was ohnehin im angehaengten PDF steht. Jetzt: Anrede, Einleitung,
Freitext aus dem Dialog, Schlusssatz, Grussformel, Signatur des Absenders.

Teil 1 prueft die reinen Funktionen ohne Backend (`anrede`, `signatur`,
`generate_customer_email_html`), Teil 2 den Weg ueber die API: Vorschau mit
Empfaengern, Signatur aus `PATCH /users/me`, Anrede am Kunden ueber `PUT`.
Teil 3 die Rechnungs-Mail nach demselben Muster (Markenname, Nummer, Datum,
Rueckfrage-Satz, Firma als Signatur), Teil 4 deren Vorschau ueber die API.
Kein Versand (CLAUDE.md 5.9) - nur die Vorschau.
"""
import ast
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from datetime import datetime, timezone  # noqa: E402

from services.email_service import (  # noqa: E402
    ANREDEN, KUNDENMAIL, EmailService, anrede, belegdatum,
    rechnungsfelder, signatur,
)
from services import mail_signatur  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
TIMEOUT = 30


# ---------------------------------------------------------------------------
# Teil 1: Anrede
# ---------------------------------------------------------------------------

def _kunde(**felder):
    kunde = {
        "company": "Muster GmbH", "first_name": "Karl", "last_name": "Kunde",
        "salutation": "herr",
        "email_order_confirmation": "ab@muster.de", "email_invoices": "rechnung@muster.de",
        "contacts": [
            {"salutation": "frau", "first_name": "Erika", "last_name": "Musterfrau",
             "email": "erika@muster.de"},
            {"salutation": "herr", "first_name": "Max", "last_name": "Mustermann",
             "email": "max@muster.de"},
            {"salutation": None, "first_name": "Ohne", "last_name": "Anrede",
             "email": "ohne@muster.de"},
            {"salutation": "keine", "first_name": "Kim", "last_name": "Neutral",
             "email": "kim@muster.de"},
        ],
    }
    kunde.update(felder)
    return kunde


@pytest.mark.parametrize("sprache, frau, herr, neutral", [
    ("de", "Sehr geehrte Frau Musterfrau", "Sehr geehrter Herr Mustermann",
     "Sehr geehrte Damen und Herren"),
    ("en", "Dear Ms Musterfrau", "Dear Mr Mustermann", "Dear Sir or Madam"),
    ("tr", "Sayın Musterfrau Hanım", "Sayın Mustermann Bey", "Sayın Yetkili"),
])
def test_anrede_des_ansprechpartners(sprache, frau, herr, neutral):
    kunde = _kunde()
    assert anrede(kunde, ["erika@muster.de"], sprache) == frau
    assert anrede(kunde, ["max@muster.de"], sprache) == herr
    assert anrede(kunde, ["fremd@woanders.de"], sprache) == neutral


def test_adresse_ohne_ruecksicht_auf_gross_klein():
    kunde = _kunde(contacts=[{"salutation": "frau", "last_name": "Musterfrau",
                              "email": "Erika.Musterfrau@Muster.de"}])
    assert anrede(kunde, ["  erika.MUSTERFRAU@muster.DE "]) == "Sehr geehrte Frau Musterfrau"


def test_zwei_empfaenger_heissen_neutral():
    assert anrede(_kunde(), ["erika@muster.de", "max@muster.de"]) == "Sehr geehrte Damen und Herren"


def test_interne_adresse_zaehlt_nicht_mit():
    """Die Kollegin in Kopie macht aus der persoenlichen keine Sammelanrede."""
    assert anrede(_kunde(), ["erika@muster.de", "ich@eigene-firma.de"],
                  interne=["Ich@Eigene-Firma.de"]) == "Sehr geehrte Frau Musterfrau"


def test_dieselbe_adresse_zweimal_ist_ein_empfaenger():
    assert anrede(_kunde(), ["erika@muster.de", "ERIKA@muster.de"]) == "Sehr geehrte Frau Musterfrau"


@pytest.mark.parametrize("adresse", ["ohne@muster.de", "kim@muster.de"])
def test_ansprechpartner_ohne_anrede_ist_neutral(adresse):
    """Auch wenn der Kunde selbst eine Anrede hat: die Adresse gehoert dem
    Ansprechpartner, nicht dem Kunden."""
    assert anrede(_kunde(), [adresse]) == "Sehr geehrte Damen und Herren"


def test_ansprechpartner_ohne_nachnamen_ist_neutral():
    kunde = _kunde(contacts=[{"salutation": "frau", "last_name": "  ", "email": "e@muster.de"}])
    assert anrede(kunde, ["e@muster.de"]) == "Sehr geehrte Damen und Herren"


def test_zwei_ansprechpartner_mit_derselben_adresse_sind_neutral():
    """Eine Sammeladresse zweier Personen - wen von beiden ansprechen?"""
    kunde = _kunde(contacts=[
        {"salutation": "frau", "last_name": "A", "email": "info@muster.de"},
        {"salutation": "herr", "last_name": "B", "email": "info@muster.de"},
    ])
    assert anrede(kunde, ["info@muster.de"]) == "Sehr geehrte Damen und Herren"


@pytest.mark.parametrize("feld", ["email", "email_order_confirmation", "email_invoices"])
def test_stammadresse_spricht_den_kunden_an(feld):
    kunde = _kunde(**{feld: "kunde@muster.de"})
    assert anrede(kunde, ["Kunde@Muster.de"]) == "Sehr geehrter Herr Kunde"
    assert anrede(kunde, ["kunde@muster.de"], "en") == "Dear Mr Kunde"


@pytest.mark.parametrize("felder", [
    {"salutation": None}, {"salutation": "keine"}, {"last_name": ""},
])
def test_stammadresse_ohne_anrede_des_kunden_ist_neutral(felder):
    assert anrede(_kunde(**felder), ["ab@muster.de"]) == "Sehr geehrte Damen und Herren"


def test_ohne_kunde_und_ohne_empfaenger_neutral():
    assert anrede(None, ["erika@muster.de"]) == "Sehr geehrte Damen und Herren"
    assert anrede(_kunde(), []) == "Sehr geehrte Damen und Herren"
    assert anrede(_kunde(), None) == "Sehr geehrte Damen und Herren"


def test_unbekannte_sprache_ist_deutsch():
    assert anrede(_kunde(), ["erika@muster.de"], "fr") == "Sehr geehrte Frau Musterfrau"


def test_nachname_escaped():
    kunde = _kunde(contacts=[{"salutation": "herr", "last_name": "<b>Fett</b> & Co",
                              "email": "x@muster.de"}])
    assert anrede(kunde, ["x@muster.de"]) == "Sehr geehrter Herr &lt;b&gt;Fett&lt;/b&gt; &amp; Co"


def test_alle_sprachen_haben_alle_formen():
    for sprache, formen in ANREDEN.items():
        assert set(formen) == {"frau", "herr", "neutral"}, sprache


# ---------------------------------------------------------------------------
# Teil 1: Signatur
# ---------------------------------------------------------------------------

FIRMA = {"company_name": "Muster Verpackung GmbH", "phone": "+49 30 123456",
         "email": "info@muster-verpackung.de", "website": "www.muster-verpackung.de",
         "iban": "DE00 0000"}


def test_eigene_signatur_gilt_unveraendert():
    html = signatur({"first_name": "Max", "last_name": "Muster",
                     "email_signature": "  Max Muster\nVertrieb & Beratung\n"}, FIRMA)
    assert html == "Max Muster<br>Vertrieb &amp; Beratung"


def test_rueckfall_name_und_firmendaten_in_dieser_reihenfolge():
    html = signatur({"first_name": "Max", "last_name": "Muster", "email_signature": "  "}, FIRMA)
    assert html == ("Max Muster<br>Muster Verpackung GmbH<br>+49 30 123456"
                    "<br>info@muster-verpackung.de<br>www.muster-verpackung.de")
    assert "DE00" not in html, "nur die fuenf genannten Angaben"


def test_rueckfall_nur_gesetzte_zeilen():
    html = signatur({"first_name": "", "last_name": "Muster"},
                    {"company_name": "Firma", "phone": None, "email": "", "website": "w.de"})
    assert html == "Muster<br>Firma<br>w.de"


def test_ohne_alles_keine_signatur():
    assert signatur(None, None) == ""
    assert signatur({}, {}) == ""


def test_signatur_aus_dem_nutzermodell():
    """`render_quote_email` reicht `current_user` (ein `User`) durch, kein dict."""
    from models import User

    user = User(email="max@muster.de", role="employee", first_name="Max", last_name="Muster")
    assert signatur(user, {"company_name": "Firma"}) == "Max Muster<br>Firma"
    user.email_signature = "Gruss\nMax"
    assert signatur(user, {"company_name": "Firma"}) == "Gruss<br>Max"


# ---------------------------------------------------------------------------
# Teil 1: das Anschreiben
# ---------------------------------------------------------------------------

#: Was seit 2026-10-13 nicht mehr in der Mail steht, in allen drei Sprachen.
WEGGEFALLEN = (
    "Angebotsnummer", "Gültig bis", "Nettobetrag", "zzgl. gesetzl. MwSt.", "Anmerkungen",
    "automatisch generierte", "Quotation No.", "Net total", "automatically generated",
    "Teklif No", "Net toplam", "otomatik", "Pos. ", "#f5f5f5", "#fff3cd",
)


@pytest.mark.parametrize("belegart", ["quote", "confirmation"])
@pytest.mark.parametrize("sprache", ["de", "en", "tr"])
def test_texte_je_belegart_und_sprache(belegart, sprache):
    t = KUNDENMAIL[belegart][sprache]
    html = EmailService().generate_customer_email_html(
        belegart, _kunde(), language=sprache, custom_message="Bitte beachten: Lieferung KW 12.",
        empfaenger=["erika@muster.de"], signatur_html="<p>Max Muster<br>Firma</p>")

    anrede_text = ANREDEN[sprache]["frau"].format(name="Musterfrau")
    teile = [f"<p>{anrede_text},</p>", f"<p>{t['einleitung']}</p>",
             "<p>Bitte beachten: Lieferung KW 12.</p>", f"<p>{t['schluss']}</p>",
             f"<p>{t['gruss']}</p>", "<p>Max Muster<br>Firma</p>"]
    stellen = [html.find(teil) for teil in teile]
    assert all(s >= 0 for s in stellen), list(zip(teile, stellen))
    assert stellen == sorted(stellen), "Reihenfolge: Anrede, Einleitung, Freitext, Schluss, Gruss, Signatur"
    for wort in WEGGEFALLEN:
        assert wort not in html, wort
    assert "max-width: 600px" in html and "Arial" in html and "10pt" in html


@pytest.mark.parametrize("belegart, sprache, satz", [
    ("quote", "de", "vielen Dank für Ihre Anfrage. Anbei erhalten Sie unser freibleibendes Angebot."),
    ("quote", "de", "Bei Rückfragen stehen wir Ihnen jederzeit gerne zur Verfügung."),
    ("quote", "en", "thank you for your enquiry. Please find attached our non-binding quotation."),
    ("quote", "en", "Should you have any questions, please do not hesitate to contact us."),
    ("quote", "tr", "talebiniz için teşekkür ederiz. Bağlayıcı olmayan teklifimizi ekte bulabilirsiniz."),
    ("quote", "tr", "Sorularınız için her zaman hizmetinizdeyiz."),
    ("confirmation", "de", "vielen Dank für Ihre Bestellung, anbei die gewünschte Auftragsbestätigung."),
    ("confirmation", "de", "Wir bitten um genaue Prüfung. Spätere Beanstandungen können leider nicht akzeptiert werden."),
    ("confirmation", "en", "thank you for your order. Please find attached your order confirmation."),
    ("confirmation", "en", "We kindly ask you to check it carefully. Later complaints cannot be accepted."),
    ("confirmation", "tr", "siparişiniz için teşekkür ederiz, talep ettiğiniz sipariş onayı ektedir."),
    ("confirmation", "tr", "Lütfen dikkatle kontrol edin. Sonraki itirazlar kabul edilemez."),
])
def test_abgestimmte_saetze_woertlich(belegart, sprache, satz):
    html = EmailService().generate_customer_email_html(belegart, None, language=sprache)
    assert satz in html


@pytest.mark.parametrize("sprache, gruss", [("de", "Mit freundlichen Grüßen"),
                                            ("en", "Kind regards"), ("tr", "Saygılarımızla")])
def test_grussformel(sprache, gruss):
    for belegart in KUNDENMAIL:
        assert f"<p>{gruss}</p>" in EmailService().generate_customer_email_html(
            belegart, None, language=sprache)


def test_ohne_freitext_und_signatur_kein_leerer_absatz():
    html = EmailService().generate_customer_email_html("quote", None, custom_message="   ")
    assert "<p></p>" not in html
    assert html.count("<p>") == 4


def test_freitext_escaped_mit_umbruechen():
    html = EmailService().generate_customer_email_html(
        "confirmation", None, custom_message='Zeile 1\n<a href="x">Link</a> & mehr')
    assert "<p>Zeile 1<br>&lt;a href=\"x\"&gt;Link&lt;/a&gt; &amp; mehr</p>" in html
    assert "<a href" not in html


def test_unbekannte_belegart():
    with pytest.raises(ValueError):
        EmailService().generate_customer_email_html("credit_note", None)


def test_unbekannte_sprache_ist_deutsch():
    html = EmailService().generate_customer_email_html("quote", None, language="fr")
    assert KUNDENMAIL["quote"]["de"]["einleitung"] in html


def test_versand_und_vorschau_geben_empfaenger_und_absender_mit():
    """Vorschau = Versand: jeder Aufruf von `render_quote_email` nennt
    Belegart, Absender (Signatur) und Empfaenger (Anrede)."""
    baum = ast.parse((BACKEND / "routes" / "sales.py").read_text(encoding="utf-8"))
    aufrufe = [k for k in ast.walk(baum) if isinstance(k, ast.Call)
               and isinstance(k.func, ast.Name) and k.func.id == "render_quote_email"]
    assert len(aufrufe) == 4, "Vorschau und Versand fuer Angebot und AB"
    for aufruf in aufrufe:
        namen = {kw.arg for kw in aufruf.keywords}
        assert {"belegart", "current_user", "empfaenger"} <= namen, aufruf.lineno


def test_alte_verkaufsanfrage_vorlage_ist_weg():
    """`generate_inquiry_email_html` rief seit langem niemand mehr auf."""
    assert not hasattr(EmailService, "generate_inquiry_email_html")
    assert not hasattr(EmailService, "generate_quote_email_html")


# ---------------------------------------------------------------------------
# Teil 2: ueber die API (Vorschau, nie Versand)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def api():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    from _testdaten import Testdaten, sitzung

    s = sitzung()
    r = s.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT, json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
    })
    assert r.status_code == 200, r.text
    admin = r.json()["user"]
    daten = Testdaten(s, f"TEST_Kundenmail_{uuid.uuid4().hex[:6]}")
    zusatz = uuid.uuid4().hex[:6]
    kontakt = f"Erika.Musterfrau-{zusatz}@kunde-test.example.com"
    kunde = daten.kunde(
        salutation="Herr",
        email_order_confirmation=f"ab-{zusatz}@kunde-test.example.com",
        contacts=[{"salutation": "frau", "first_name": "Erika", "last_name": "Musterfrau",
                   "function": "buyer", "email": kontakt}],
    )
    angebot = daten.angebot(kunde=kunde)
    vorher = admin.get("email_signature")
    try:
        yield {"s": daten.s, "daten": daten, "admin": admin, "kunde": kunde,
               "kontakt": kontakt, "angebot": angebot}
    finally:
        daten.s.patch(f"{BASE_URL}/api/users/me", json={"email_signature": vorher},
                      timeout=TIMEOUT)
        daten.aufraeumen()


def _vorschau(s, pfad, **rumpf):
    r = s.post(f"{BASE_URL}/api{pfad}", json=rumpf, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()["html"]


@braucht_api
def test_anrede_am_kunden_gespeichert(api):
    s, kunde = api["s"], api["kunde"]
    assert kunde["salutation"] == "herr", "Gross geschrieben angenommen, klein gespeichert"
    assert kunde["contacts"][0]["salutation"] == "frau"

    gelesen = s.get(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT).json()
    gelesen["salutation"] = "frau"
    r = s.put(f"{BASE_URL}/api/customers/{kunde['id']}", json=gelesen, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    zurueck = s.get(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT).json()
    assert zurueck["salutation"] == "frau"
    assert zurueck["contacts"][0]["salutation"] == "frau"

    gelesen["salutation"] = ""
    r = s.put(f"{BASE_URL}/api/customers/{kunde['id']}", json=gelesen, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["salutation"] is None, "leer heisst: keine Angabe"

    gelesen["salutation"] = "Divers"
    r = s.put(f"{BASE_URL}/api/customers/{kunde['id']}", json=gelesen, timeout=TIMEOUT)
    assert r.status_code == 422, r.text

    gelesen["salutation"] = "herr"
    r = s.put(f"{BASE_URL}/api/customers/{kunde['id']}", json=gelesen, timeout=TIMEOUT)
    assert r.status_code == 200, r.text


@braucht_api
def test_signatur_ueber_das_profil(api):
    s = api["s"]
    r = s.patch(f"{BASE_URL}/api/users/me", json={"email_signature": "  Max Muster\nVertrieb  "},
                timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["email_signature"] == "Max Muster\nVertrieb"

    r = s.patch(f"{BASE_URL}/api/users/me", json={"email_signature": "x" * 2001}, timeout=TIMEOUT)
    assert r.status_code == 422
    r = s.patch(f"{BASE_URL}/api/users/me", json={"email_signature": 5}, timeout=TIMEOUT)
    assert r.status_code == 422

    r = s.patch(f"{BASE_URL}/api/users/me", json={"email_signature": ""}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["email_signature"] is None


@braucht_api
def test_angebotsvorschau_mit_anrede_und_signatur(api):
    s, angebot = api["s"], api["angebot"]
    marke = f"Signatur-{uuid.uuid4().hex[:6]}"
    r = s.patch(f"{BASE_URL}/api/users/me",
                json={"email_signature": f"{marke}\n<b>Vertrieb</b>"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    pfad = f"/sales-quotes/{angebot['id']}/email-preview"
    html = _vorschau(s, pfad, recipient_emails=[api["kontakt"].lower()])
    assert "Sehr geehrte Frau Musterfrau," in html
    assert f"{marke}<br>&lt;b&gt;Vertrieb&lt;/b&gt;" in html
    assert "freibleibendes Angebot" in html
    assert angebot["quote_number"] not in html, "Belegdaten stehen nur im PDF"
    assert "Nettobetrag" not in html

    # Englisch, und eine interne Adresse daneben aendert nichts.
    html = _vorschau(s, pfad, language="en",
                     recipient_emails=[api["kontakt"], api["admin"]["email"]])
    assert "Dear Ms Musterfrau," in html

    # Ohne Empfaenger (die Vorschau braucht keinen) und mit zweien: neutral.
    assert "Sehr geehrte Damen und Herren," in _vorschau(s, pfad)
    zwei = [api["kontakt"], api["kunde"]["email_order_confirmation"]]
    assert "Sehr geehrte Damen und Herren," in _vorschau(s, pfad, recipient_emails=zwei)

    # Stammadresse des Kunden: der Kunde selbst.
    html = _vorschau(s, pfad, recipient_emails=[api["kunde"]["email_order_confirmation"]])
    assert f"Sehr geehrter Herr {api['kunde']['last_name']}," in html

    r = s.post(f"{BASE_URL}/api{pfad}", json={"recipient_emails": "a@b.de"}, timeout=TIMEOUT)
    assert r.status_code == 422


@braucht_api
def test_ab_vorschau(api):
    s, daten = api["s"], api["daten"]
    ab = daten.auftragsbestaetigung(api["angebot"]["id"])
    html = _vorschau(s, f"/order-confirmations/{ab['id']}/email-preview",
                     recipient_emails=[api["kontakt"]], message="Lieferung wie besprochen.")
    assert "Sehr geehrte Frau Musterfrau," in html
    assert "anbei die gewünschte Auftragsbestätigung" in html
    assert "Spätere Beanstandungen" in html
    assert "<p>Lieferung wie besprochen.</p>" in html
    assert ab["confirmation_number"] not in html


@braucht_api
def test_signatur_rueckfall_in_der_vorschau(api):
    s = api["s"]
    r = s.patch(f"{BASE_URL}/api/users/me", json={"email_signature": None}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    html = _vorschau(s, f"/sales-quotes/{api['angebot']['id']}/email-preview")
    name = " ".join(filter(None, [api["admin"].get("first_name"), api["admin"].get("last_name")]))
    if name:
        assert f"<p>{name}" in html
    assert "<p>Mit freundlichen Grüßen</p>" in html


# ---------------------------------------------------------------------------
# Teil 3: die Rechnungs-Mail
# ---------------------------------------------------------------------------

RECHNUNG = {"invoice_number": "AR-2026-00042", "invoice_date": datetime(2026, 10, 13, 9, 30),
            "created_at": datetime(2026, 1, 2)}
FIRMENDATEN = {"company_name": "Muster Verpackung GmbH", "brand_name": "Muster Pack",
               "street": "Hauptstr. 1", "postal_code": "44787", "city": "Bochum",
               "email": "info@muster.de", "invoice_email": "rechnung@muster.de",
               "phone": "+49 234 1", "website": "muster.de", "iban": "DE00"}


def _buchhaltungssignatur(firma, sprache="de", nutzer=None):
    """Die Signatur „Buchhaltung“ mit ihren Vorgaben (CLAUDE.md 5.9c,
    „Mail-Signaturen“): Firmenblock aus den Firmendaten, ohne Person."""
    html, _ = mail_signatur.signatur_html(
        "buchhaltung", eintrag=mail_signatur.eintrag("buchhaltung"), firma=firma,
        nutzer=nutzer, sprache=sprache)
    return html


def _rechnungsmail(firma=FIRMENDATEN, sprache="de", rechnung=RECHNUNG, nutzer=None, **extra):
    return EmailService().generate_customer_email_html(
        "invoice", _kunde(), language=sprache, empfaenger=["erika@muster.de"],
        felder=rechnungsfelder(rechnung, firma, sprache),
        signatur_html=_buchhaltungssignatur(firma, sprache, nutzer), **extra)


@pytest.mark.parametrize("sprache, saetze", [
    ("de", ["<p>Sehr geehrte Frau Musterfrau,</p>",
            "<p>herzlichen Dank für Ihre Bestellung bei Muster Pack!</p>",
            "<p>Anbei erhalten Sie Ihre Rechnung AR-2026-00042 vom 13.10.2026.</p>",
            "<p>Bitte bis Freitag.</p>",
            "<p>Bei Rückfragen stehen wir Ihnen gerne unter rechnung@muster.de oder unter "
            "+49 234 1 zur Verfügung.</p>",
            "<p>Mit freundlichen Grüßen</p>",
            ">Muster Verpackung GmbH</td>", ">Hauptstr. 1, 44787 Bochum</td>"]),
    ("en", ["<p>Dear Ms Musterfrau,</p>",
            "<p>thank you very much for your order with Muster Pack!</p>",
            "<p>Please find attached your invoice AR-2026-00042 dated 13/10/2026.</p>",
            "<p>Bitte bis Freitag.</p>",
            "<p>Should you have any questions, please contact us at rechnung@muster.de or on "
            "+49 234 1.</p>",
            "<p>Kind regards</p>",
            ">Muster Verpackung GmbH</td>", ">Hauptstr. 1, 44787 Bochum</td>"]),
    ("tr", ["<p>Sayın Musterfrau Hanım,</p>",
            "<p>Muster Pack'e verdiğiniz sipariş için çok teşekkür ederiz!</p>",
            "<p>13.10.2026 tarihli AR-2026-00042 numaralı faturanız ektedir.</p>",
            "<p>Bitte bis Freitag.</p>",
            "<p>Sorularınız için rechnung@muster.de adresinden veya +49 234 1 numarasından "
            "bize ulaşabilirsiniz.</p>",
            "<p>Saygılarımızla</p>",
            ">Muster Verpackung GmbH</td>", ">Hauptstr. 1, 44787 Bochum</td>"]),
])
def test_rechnung_texte_und_reihenfolge(sprache, saetze):
    html = _rechnungsmail(sprache=sprache, custom_message="Bitte bis Freitag.")
    stellen = [html.find(s) for s in saetze]
    assert all(s >= 0 for s in stellen), list(zip(saetze, stellen))
    assert stellen == sorted(stellen)
    for wort in WEGGEFALLEN + ("#86154B", "<h2", "DE00", "muster.de</p>"):
        assert wort not in html, wort


def test_tuerkisches_apostroph_steht_in_der_vorlage():
    """Der Apostroph gehoert zur Vorlage und bleibt Text; escaped wird nur der
    eingesetzte Markenname."""
    assert "Muster Pack'e " in _rechnungsmail(sprache="tr")
    html = _rechnungsmail({**FIRMENDATEN, "brand_name": "A'B"}, "tr")
    assert "A&#x27;B'e " in html


@pytest.mark.parametrize("sprache, wert, erwartet", [
    ("de", datetime(2026, 3, 4, 23, 59), "04.03.2026"),
    ("tr", datetime(2026, 3, 4), "04.03.2026"),
    ("en", datetime(2026, 3, 4), "04/03/2026"),
    ("de", "2026-03-04T10:00:00Z", "04.03.2026"),
    ("en", "2026-03-04T10:00:00+00:00", "04/03/2026"),
    ("de", datetime(2026, 3, 4, 23, 30, tzinfo=timezone.utc), "04.03.2026"),
    ("de", "Ende des Monats", "Ende des Monats"),
    ("de", None, ""),
    ("de", "  ", ""),
])
def test_belegdatum(sprache, wert, erwartet):
    """Wie das PDF: das gespeicherte Datum, ohne Zeitzonenrechnung."""
    assert belegdatum(wert, sprache) == erwartet


def test_datum_faellt_auf_created_at_zurueck():
    felder = rechnungsfelder({"invoice_number": "AR-1", "created_at": "2026-01-02T08:00:00"}, {})
    assert felder["datum"] == "02.01.2026"


@pytest.mark.parametrize("sprache, mail_satz, telefon_satz", [
    ("de", "Bei Rückfragen stehen wir Ihnen gerne unter rechnung@muster.de zur Verfügung.",
     "Bei Rückfragen stehen wir Ihnen gerne unter +49 234 1 zur Verfügung."),
    ("en", "Should you have any questions, please contact us at rechnung@muster.de.",
     "Should you have any questions, please contact us on +49 234 1."),
    ("tr", "Sorularınız için rechnung@muster.de adresinden bize ulaşabilirsiniz.",
     "Sorularınız için +49 234 1 numarasından bize ulaşabilirsiniz."),
])
def test_rueckfrage_nur_mit_dem_vorhandenen_weg(sprache, mail_satz, telefon_satz):
    nur_mail = _rechnungsmail({**FIRMENDATEN, "phone": None}, sprache)
    assert f"<p>{mail_satz}</p>" in nur_mail
    nur_telefon = _rechnungsmail({**FIRMENDATEN, "invoice_email": None, "email": None}, sprache)
    assert f"<p>{telefon_satz}</p>" in nur_telefon
    for html in (nur_mail, nur_telefon):
        for oder in (" oder ", " or ", " veya "):
            assert oder not in html


@pytest.mark.parametrize("sprache", ["de", "en", "tr"])
def test_rueckfrage_entfaellt_ohne_mail_und_telefon(sprache):
    html = _rechnungsmail({**FIRMENDATEN, "phone": "", "invoice_email": None, "email": None},
                          sprache)
    for form in KUNDENMAIL["invoice"][sprache]["schluss"].values():
        assert form.split("{")[0] not in html
    assert "<p></p>" not in html
    assert f"<p>{KUNDENMAIL['invoice'][sprache]['gruss']}</p>" in html


def test_rueckfaelle_markenname_und_rechnungsmail():
    felder = rechnungsfelder(RECHNUNG, {**FIRMENDATEN, "brand_name": "  ", "invoice_email": None})
    assert felder["marke"] == "Muster Verpackung GmbH"
    assert felder["mail"] == "info@muster.de"
    html = _rechnungsmail({**FIRMENDATEN, "brand_name": None, "invoice_email": ""})
    assert "Bestellung bei Muster Verpackung GmbH!" in html
    assert "unter info@muster.de oder" in html


def test_rechnung_signatur_ist_die_firma_nicht_der_absender():
    """Die Signatur „Buchhaltung“ zeigt mit ihren Vorgaben keine Person
    (`mit_person: false`), nur den Firmenblock am Ende der Mail."""
    html = _rechnungsmail(nutzer={"first_name": "Max", "last_name": "Absender",
                                  "email_signature": "Max Absender\nVertrieb"})
    assert "Max" not in html and "Absender" not in html and "Muster Pack<br>" not in html
    assert html.rstrip().endswith("</table>\n</body>\n</html>")
    assert html.index("<p>Mit freundlichen Grüßen</p>") < html.index(">Muster Verpackung GmbH</td>")


@pytest.mark.parametrize("sprache", ["de", "en", "tr"])
def test_markup_in_firmendaten_nirgends_roh(sprache):
    x = '<img src=x onerror="alert(1)">'
    firma = {k: x for k in ("company_name", "brand_name", "street", "postal_code", "city",
                            "phone", "website")}
    firma.update(invoice_email=x, email=x)
    html = EmailService().generate_customer_email_html(
        "invoice", None, language=sprache, custom_message=x,
        felder=rechnungsfelder({"invoice_number": x, "invoice_date": x}, firma, sprache),
        signatur_html=_buchhaltungssignatur(firma, sprache))
    assert "<img" not in html
    # Marke, Nummer, Datum, Mail, Telefon, Freitext - und im Firmenblock
    # Firma, Telefon, E-Mail, Website und die Anschrift (Strasse, PLZ, Ort).
    assert html.count("&lt;img") == 13
    assert 'href="tel:1"' in html, "nur die Ziffern des Telefons im Link"
    assert "mailto:" not in html and "https://" not in html, "kein Link aus Markup"


def test_rechnungstexte_vollstaendig():
    for sprache, t in KUNDENMAIL["invoice"].items():
        assert set(t) == {"einleitung", "beleg", "schluss", "gruss"}, sprache
        assert set(t["schluss"]) == {"beide", "mail", "telefon"}, sprache
        assert "{marke}" in t["einleitung"]
        assert "{nummer}" in t["beleg"] and "{datum}" in t["beleg"]
        assert "{mail}" in t["schluss"]["beide"] and "{telefon}" in t["schluss"]["beide"]


# ---------------------------------------------------------------------------
# Teil 4: Rechnungs-Vorschau ueber die API (nie Versand)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def rechnung_api(api):
    s, daten = api["s"], api["daten"]
    vorher = s.get(f"{BASE_URL}/api/company-settings", timeout=TIMEOUT)
    assert vorher.status_code == 200, vorher.text
    vorher = vorher.json()
    neu = {**vorher, "company_name": "Kundenmail Test GmbH", "brand_name": "KM-Marke",
           "street": "Teststr. 9", "postal_code": "10115", "city": "Berlin",
           "email": "info@kundenmail-test.example.com",
           "invoice_email": "rechnung@kundenmail-test.example.com", "phone": "030 999"}
    r = s.put(f"{BASE_URL}/api/company-settings", json=neu, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    try:
        r = s.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
            "invoice_type": "outgoing", "customer_id": api["kunde"]["id"],
            "payment_terms": "net_30", "notes": daten.marke,
            "items": [{"article_name": "TEST_Beutel", "quantity": 10000,
                       "price_per_1000": 10.0, "total_price": 100.0, "tax_rate": 19.0}]})
        assert r.status_code in (200, 201), r.text
        rechnung = r.json()
        daten.merken(f"/api/invoices/{rechnung['id']}")
        yield {**api, "rechnung": rechnung}
    finally:
        r = s.put(f"{BASE_URL}/api/company-settings", json=vorher, timeout=TIMEOUT)
        assert r.status_code == 200, r.text


@braucht_api
def test_firmendaten_speichern_marke_und_rechnungsmail(rechnung_api):
    s = rechnung_api["s"]
    firma = s.get(f"{BASE_URL}/api/company-settings", timeout=TIMEOUT).json()
    assert firma["brand_name"] == "KM-Marke"
    assert firma["invoice_email"] == "rechnung@kundenmail-test.example.com"


def test_leere_firmenfelder_werden_none():
    """Das Formular schickt `""` - fuer `EmailStr` sonst ein 422."""
    from models.settings import CompanySettingsCreate

    daten = CompanySettingsCreate(company_name="F", street="S", postal_code="1", city="O",
                                  brand_name="  ", invoice_email="")
    assert daten.brand_name is None and daten.invoice_email is None


@braucht_api
def test_rechnungsvorschau(rechnung_api):
    s, rechnung = rechnung_api["s"], rechnung_api["rechnung"]
    pfad = f"/invoices/{rechnung['id']}/email-preview"
    r = s.post(f"{BASE_URL}/api{pfad}", timeout=TIMEOUT,
               json={"recipient_emails": [rechnung_api["kontakt"]], "message": "Danke & Gruss"})
    assert r.status_code == 200, r.text
    body = r.json()
    html = body["html"]
    datum = belegdatum(rechnung["invoice_date"], "de")
    assert datum
    assert "Sehr geehrte Frau Musterfrau," in html
    assert "herzlichen Dank für Ihre Bestellung bei KM-Marke!" in html
    assert f"Anbei erhalten Sie Ihre Rechnung {rechnung['invoice_number']} vom {datum}." in html
    assert "<p>Danke &amp; Gruss</p>" in html
    assert ("unter rechnung@kundenmail-test.example.com oder unter 030 999 zur Verfügung."
            in html)
    # Signatur „Buchhaltung“ (CLAUDE.md 5.9c, „Mail-Signaturen“): mit leeren
    # Feldern gelten die Firmendaten.
    buchhaltung = next(e for e in s.get(f"{BASE_URL}/api/mail-signatures", timeout=TIMEOUT).json()
                       if e["key"] == "buchhaltung")
    if buchhaltung["aktiv"] and not buchhaltung["firma"] and not buchhaltung["anschrift"]:
        assert ">Kundenmail Test GmbH</" in html
        assert ">Teststr. 9, 10115 Berlin</td>" in html

    assert body["subject"] == f"Rechnung {rechnung['invoice_number']}"
    assert body["attachment_name"] == f"Rechnung_{rechnung['invoice_number']}.pdf"
    assert body["language"] == "de"

    en = s.post(f"{BASE_URL}/api{pfad}", timeout=TIMEOUT,
                json={"language": "en", "recipient_emails": [rechnung_api["kontakt"]]}).json()
    assert "Dear Ms Musterfrau," in en["html"]
    assert f"dated {belegdatum(rechnung['invoice_date'], 'en')}." in en["html"]

    # Ohne Empfaenger (keine Pflicht) neutral; kein Listenwert ist ein 422.
    neutral = s.post(f"{BASE_URL}/api{pfad}", json={}, timeout=TIMEOUT)
    assert neutral.status_code == 200 and "Sehr geehrte Damen und Herren," in neutral.json()["html"]
    assert s.post(f"{BASE_URL}/api{pfad}", json={"recipient_emails": "a@b.de"},
                  timeout=TIMEOUT).status_code == 422
    assert s.post(f"{BASE_URL}/api/invoices/{uuid.uuid4()}/email-preview", json={},
                  timeout=TIMEOUT).status_code == 404

