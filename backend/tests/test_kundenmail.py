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

from services.email_service import (  # noqa: E402
    ANREDEN, KUNDENMAIL, EmailService, anrede, signatur,
)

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
        empfaenger=["erika@muster.de"], signatur_html="Max Muster<br>Firma")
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
        EmailService().generate_customer_email_html("invoice", None)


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
