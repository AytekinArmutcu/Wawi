"""
Einkaufsanfrage und Bestellung an den Lieferanten (CLAUDE.md 5.9c,
„Einkaufsanfrage und Bestellung“).

Seit 2026-10-13: abgestimmte Texte in DE/EN/TR, eine persoenliche Anrede aus
den Ansprechpartnern des Lieferanten (Tuerkisch mit dem Vornamen) und die
Signatur der Einkaufsabteilung mit Logo als Inline-Anhang (``cid:``) - seit
2026-12-02 die pflegbare Signatur „Einkauf“ (`services/mail_signatur.py`,
mit ihren Vorgaben wie die fruehere feste Vorlage). Die
Bestellmail verliert grauen Kasten, Positionsliste und Nettobetrag; die
Anfrage behaelt ihre Positionsliste und bekommt den Freitext des Dialogs als
Absatz danach.

Teil 1 prueft die reinen Funktionen, Teil 2 die Vorschau ueber die API,
Teil 3 den Versand **in-process** mit `send_email` als Attrappe - nie
`send-email` ueber die API mit Empfaenger (CLAUDE.md 5.9).
"""
import asyncio
import base64
import os
from html import escape as html_escape

import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from services import mail_signatur  # noqa: E402
from services.email_service import (  # noqa: E402
    LIEFERANTEN_ANREDEN, LIEFERANTENMAIL, EmailService,
    anrede_lieferant, vorschau_mit_logo,
)

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
TIMEOUT = 30
STREIFEN = "3px solid #86154B"
LOGO_BYTES = (mail_signatur.SIGNATUREN / "einkauf-logo.png").read_bytes()
LOGO_CID = "signatur-logo-einkauf"


def _einkaufssignatur(sprache="de", nutzer=None):
    """Die Signatur „Einkauf“ mit ihren Vorgaben: ``(html, inline_anhaenge)``."""
    return mail_signatur.signatur_html(
        "einkauf", eintrag=mail_signatur.eintrag("einkauf"), firma={}, nutzer=nutzer,
        sprache=sprache)


def _einkaufs_logo():
    return _einkaufssignatur()[1][0]


# ---------------------------------------------------------------------------
# Teil 1: Anrede an den Lieferanten
# ---------------------------------------------------------------------------

def _lieferant(**felder):
    lieferant = {
        "name": "Folien A.S.", "email": "info@folien.com.tr",
        "email_inquiries": "teklif@folien.com.tr", "email_orders": "siparis@folien.com.tr",
        "email_print_data": "baski@folien.com.tr",
        "contacts": [
            {"salutation": "frau", "first_name": "Ayşe", "last_name": "Demir",
             "email": "ayse@folien.com.tr"},
            {"salutation": "herr", "first_name": "Mehmet", "last_name": "Kaya",
             "email": "mehmet@folien.com.tr"},
            {"salutation": None, "first_name": "Ohne", "last_name": "Anrede",
             "email": "ohne@folien.com.tr"},
            {"salutation": "keine", "first_name": "Kim", "last_name": "Neutral",
             "email": "kim@folien.com.tr"},
        ],
    }
    lieferant.update(felder)
    return lieferant


@pytest.mark.parametrize("sprache, frau, herr, neutral", [
    ("de", "Guten Tag Frau Demir,", "Guten Tag Herr Kaya,", "Guten Tag,"),
    ("en", "Dear Ms Demir,", "Dear Mr Kaya,", "Hello,"),
    ("tr", "Ayşe Hanım, merhaba,", "Mehmet Bey, merhaba,", "Merhaba,"),
])
def test_anrede_des_ansprechpartners(sprache, frau, herr, neutral):
    lieferant = _lieferant()
    assert anrede_lieferant(lieferant, ["ayse@folien.com.tr"], sprache) == frau
    assert anrede_lieferant(lieferant, ["Mehmet@Folien.com.TR "], sprache) == herr
    assert anrede_lieferant(lieferant, ["fremd@woanders.de"], sprache) == neutral


@pytest.mark.parametrize("feld", ["email", "email_inquiries", "email_orders", "email_print_data"])
def test_stammadresse_des_lieferanten_ist_neutral(feld):
    """Anders als beim Kunden: ein Postfach des Lieferanten ist kein Mensch."""
    adresse = _lieferant()[feld]
    for sprache, formen in LIEFERANTEN_ANREDEN.items():
        assert anrede_lieferant(_lieferant(), [adresse], sprache) == formen["neutral"]


def test_stammadresse_an_genau_einem_ansprechpartner_spricht_ihn_an():
    lieferant = _lieferant(contacts=[{"salutation": "herr", "first_name": "Ahmet",
                                      "last_name": "Yilmaz", "email": "siparis@folien.com.tr"}])
    assert anrede_lieferant(lieferant, ["siparis@folien.com.tr"], "tr") == "Ahmet Bey, merhaba,"


def test_mehrere_externe_empfaenger_sind_neutral():
    assert anrede_lieferant(_lieferant(), ["ayse@folien.com.tr", "mehmet@folien.com.tr"],
                            "tr") == "Merhaba,"
    assert anrede_lieferant(_lieferant(), ["ayse@folien.com.tr", "teklif@folien.com.tr"],
                            "de") == "Guten Tag,"


def test_interne_adresse_zaehlt_nicht_mit():
    assert anrede_lieferant(_lieferant(), ["ayse@folien.com.tr", "einkauf@eigene.de"], "de",
                            interne=["Einkauf@Eigene.de"]) == "Guten Tag Frau Demir,"


@pytest.mark.parametrize("adresse", ["ohne@folien.com.tr", "kim@folien.com.tr"])
def test_ansprechpartner_ohne_anrede_ist_neutral(adresse):
    assert anrede_lieferant(_lieferant(), [adresse], "tr") == "Merhaba,"


def test_tuerkisch_braucht_den_vornamen_deutsch_den_nachnamen():
    nur_nachname = _lieferant(contacts=[{"salutation": "herr", "first_name": " ",
                                         "last_name": "Kaya", "email": "m@folien.com.tr"}])
    assert anrede_lieferant(nur_nachname, ["m@folien.com.tr"], "tr") == "Merhaba,"
    assert anrede_lieferant(nur_nachname, ["m@folien.com.tr"], "de") == "Guten Tag Herr Kaya,"
    nur_vorname = _lieferant(contacts=[{"salutation": "frau", "first_name": "Ayşe",
                                        "last_name": "", "email": "a@folien.com.tr"}])
    assert anrede_lieferant(nur_vorname, ["a@folien.com.tr"], "tr") == "Ayşe Hanım, merhaba,"
    assert anrede_lieferant(nur_vorname, ["a@folien.com.tr"], "en") == "Hello,"


def test_sammeladresse_zweier_ansprechpartner_ist_neutral():
    lieferant = _lieferant(contacts=[
        {"salutation": "frau", "first_name": "A", "last_name": "A", "email": "x@folien.com.tr"},
        {"salutation": "herr", "first_name": "B", "last_name": "B", "email": "x@folien.com.tr"},
    ])
    assert anrede_lieferant(lieferant, ["x@folien.com.tr"], "de") == "Guten Tag,"


def test_ohne_lieferant_und_ohne_empfaenger_neutral():
    assert anrede_lieferant(None, ["ayse@folien.com.tr"], "tr") == "Merhaba,"
    assert anrede_lieferant(_lieferant(), [], "de") == "Guten Tag,"
    assert anrede_lieferant(_lieferant(), None, "en") == "Hello,"
    assert anrede_lieferant(_lieferant(), ["ayse@folien.com.tr"], "fr") == "Guten Tag Frau Demir,"


def test_namen_escaped():
    lieferant = _lieferant(contacts=[{"salutation": "herr", "first_name": "<b>A</b>",
                                      "last_name": "B & C", "email": "x@folien.com.tr"}])
    assert anrede_lieferant(lieferant, ["x@folien.com.tr"], "tr") == "&lt;b&gt;A&lt;/b&gt; Bey, merhaba,"
    assert anrede_lieferant(lieferant, ["x@folien.com.tr"], "de") == "Guten Tag Herr B &amp; C,"


def test_alle_sprachen_haben_alle_formen_mit_komma():
    for sprache, formen in LIEFERANTEN_ANREDEN.items():
        assert set(formen) == {"frau", "herr", "neutral"}, sprache
        assert all(f.endswith(",") for f in formen.values()), sprache


# ---------------------------------------------------------------------------
# Teil 1: Texte der Bestellung
# ---------------------------------------------------------------------------

#: Was seit 2026-10-13 nicht mehr in der Bestellmail steht.
WEGGEFALLEN = ("#f5f5f5", "Pos. ", "Nettobetrag", "Net total", "Net toplam",
               "automatisch generierte", "automatically generated", "otomatik",
               "Bestellnummer:", "Lieferart", "Zahlungsfrist", "EK/1000", "Sehr geehrte",
               "Bitte bestätigen Sie", "Saygılarımızla")

BESTELLUNG = {"order_number": "BEST-2026-00042", "shipping_date": datetime(2026, 11, 23),
              "order_date": "2026-10-13", "delivery_method": "LKW", "payment_terms": "30 Tage",
              "delivery_date": "2026-12-04",
              "items": [{"position_number": 1, "article_name": "Seitenfaltenbeutel",
                         "quantity": 5000, "purchase_price_per_1000": 80, "total_price": 400}]}


@pytest.mark.parametrize("sprache, saetze", [
    ("de", ["<p>Guten Tag Frau Demir,</p>",
            "<p>anbei unsere Bestellung BEST-2026-00042. Bitte nehmen Sie sie so in die "
            "Produktion, dass sie am 23.11.2026 bei Ihnen versandt wird.</p>",
            "<p><strong>Anmerkungen:</strong><br>Neutrale Etiketten.<br>Palette 1,20 m</p>",
            "<p>Bitte schnell.</p>",
            "<p>Vielen Dank im Voraus.</p>", "<p>Mit freundlichen Grüßen</p>"]),
    ("en", ["<p>Dear Ms Demir,</p>",
            "<p>please find attached our order BEST-2026-00042. Please schedule production so "
            "that it ships from your site on 23/11/2026.</p>",
            "<p><strong>Notes:</strong><br>Neutrale Etiketten.<br>Palette 1,20 m</p>",
            "<p>Bitte schnell.</p>",
            "<p>Thank you in advance.</p>", "<p>Kind regards</p>"]),
    ("tr", ["<p>Ayşe Hanım, merhaba,</p>",
            "<p>BEST-2026-00042 numaralı siparişimiz ektedir. 23.11.2026 tarihinde sizden sevk "
            "edilecek şekilde üretime alınmasını rica ediyorum.</p>",
            "<p><strong>Notlar:</strong><br>Neutrale Etiketten.<br>Palette 1,20 m</p>",
            "<p>Bitte schnell.</p>",
            "<p>Şimdiden teşekkür ederiz.</p>", "<p>İyi çalışmalar</p>"]),
])
def test_bestellung_texte_und_reihenfolge(sprache, saetze):
    signatur = _einkaufssignatur(sprache)[0]
    html = EmailService().generate_purchase_order_email_html(
        {**BESTELLUNG, "notes": "Palette 1,20 m"}, _lieferant(), sprache, "Bitte schnell.",
        ["Neutrale Etiketten."], empfaenger=["ayse@folien.com.tr"], signatur_html=signatur)
    stellen = [html.find(s) for s in saetze] + [html.find(signatur)]
    assert all(s >= 0 for s in stellen), list(zip(saetze, stellen))
    assert stellen == sorted(stellen), "Anrede, Einleitung, Hinweise, Freitext, Schluss, Gruss, Signatur"
    for wort in WEGGEFALLEN:
        assert wort not in html, wort
    assert "Seitenfaltenbeutel" not in html and "400" not in html, "Positionen nur im PDF"
    assert "max-width: 600px" in html and "10pt" in html


@pytest.mark.parametrize("sprache, termin", [
    ("de", "Bitte nehmen Sie sie so in die Produktion"),
    ("en", "Please schedule production"),
    ("tr", "tarihinde sizden sevk"),
])
def test_ohne_versanddatum_entfaellt_der_zweite_satz(sprache, termin):
    for leer in (None, "", "  "):
        html = EmailService().generate_purchase_order_email_html(
            {**BESTELLUNG, "shipping_date": leer}, None, sprache)
        einleitung = LIEFERANTENMAIL["order"][sprache]["einleitung"].format(nummer="BEST-2026-00042")
        assert f"<p>{einleitung}</p>" in html, html
        assert termin not in html


@pytest.mark.parametrize("wert, de, en", [
    (datetime(2026, 11, 23), "23.11.2026", "23/11/2026"),
    (datetime(2026, 11, 23, tzinfo=timezone.utc), "23.11.2026", "23/11/2026"),
    ("2026-11-23T00:00:00Z", "23.11.2026", "23/11/2026"),
    ("2026-11-23", "23.11.2026", "23/11/2026"),
])
def test_versanddatum_je_sprache(wert, de, en):
    dienst = EmailService()
    assert f"am {de} bei Ihnen" in dienst.generate_purchase_order_email_html(
        {**BESTELLUNG, "shipping_date": wert}, None, "de")
    assert f"on {en}." in dienst.generate_purchase_order_email_html(
        {**BESTELLUNG, "shipping_date": wert}, None, "en")
    assert f"{de} tarihinde" in dienst.generate_purchase_order_email_html(
        {**BESTELLUNG, "shipping_date": wert}, None, "tr")


def test_ohne_hinweise_kein_hinweisblock_und_kein_leerer_absatz():
    html = EmailService().generate_purchase_order_email_html(BESTELLUNG, None, "de", "  ")
    assert "Anmerkungen" not in html
    assert "<p></p>" not in html
    assert html.count("<p>") == 4, "Anrede, Einleitung, Schluss, Gruss"


def test_bestelltexte_vollstaendig():
    for sprache, t in LIEFERANTENMAIL["order"].items():
        assert set(t) == {"einleitung", "termin", "schluss", "gruss"}, sprache
        assert "{nummer}" in t["einleitung"] and "{datum}" in t["termin"]
    for sprache, t in LIEFERANTENMAIL["inquiry"].items():
        assert set(t) == {"einleitung", "schluss", "gruss"}, sprache


# ---------------------------------------------------------------------------
# Teil 1: Texte der Einkaufsanfrage
# ---------------------------------------------------------------------------

ANFRAGE = {
    "inquiry_number": "EA-2026-00007", "notes": "Allgemeine Anmerkung zur Anfrage",
    "items": [{
        "id": "p1", "position_number": 1, "article_name": "Flachbeutel", "variant_number": "1234567",
        "width": 100, "length": 200, "quantity": 5000,
        "staffed_prices": [{"quantity": 5000}, {"quantity": 10000}],
        "notes": "Positionsnotiz",
        "attachments": [{"file_id": "f1", "filename": "druck.pdf"}],
        "rpt_infos": [{"order_number": "RPT-0815", "date": "2026-01-02", "quantity": 3000,
                       "price_per_1000": 9}],
    }],
}


@pytest.mark.parametrize("sprache, saetze", [
    ("de", ["<p>Guten Tag Herr Kaya,</p>",
            "<p>für die folgenden Beutel bitte ich um Ihr Preisangebot und den Versandtermin:</p>",
            STREIFEN, "Allgemeine Anmerkung zur Anfrage", "<p>Bitte bis Freitag.</p>",
            "<p>Vielen Dank im Voraus.</p>", "<p>Mit freundlichen Grüßen</p>"]),
    ("en", ["<p>Dear Mr Kaya,</p>",
            "<p>please quote your price and shipping date for the following bags:</p>",
            STREIFEN, "Allgemeine Anmerkung zur Anfrage", "<p>Bitte bis Freitag.</p>",
            "<p>Thank you in advance.</p>", "<p>Kind regards</p>"]),
    ("tr", ["<p>Mehmet Bey, merhaba,</p>",
            "<p>aşağıdaki torbalar için fiyat teklifinizi ve sevk tarihini belirtmenizi rica "
            "ediyorum.</p>",
            STREIFEN, "Allgemeine Anmerkung zur Anfrage", "<p>Bitte bis Freitag.</p>",
            "<p>Şimdiden teşekkür ederiz.</p>", "<p>İyi çalışmalar</p>"]),
])
def test_anfrage_texte_und_reihenfolge(sprache, saetze):
    signatur = _einkaufssignatur(sprache)[0]
    html = EmailService().generate_purchase_inquiry_email_html(
        ANFRAGE, _lieferant(), sprache, custom_message="Bitte bis Freitag.",
        empfaenger=["mehmet@folien.com.tr"], signatur_html=signatur)
    stellen = [html.find(s) for s in saetze] + [html.find(signatur)]
    assert all(s >= 0 for s in stellen), list(zip(saetze, stellen))
    assert stellen == sorted(stellen), \
        "Anrede, Einleitung, Positionen, Anmerkungen, Freitext, Schluss, Gruss, Signatur"
    for alt in ("Sehr geehrte", "Dear Sir or Madam", "Sayın Yetkili", "Bitte senden Sie uns",
                "anbei erhalten Sie unsere Anfrage", "Saygılarımızla", "Best regards"):
        assert alt not in html, alt


def test_anfrage_behaelt_ihre_positionsliste():
    """RPT-Zeilen, Staffeln, Druckdaten-Namen und Notizen wie vor 2026-10-13."""
    html = EmailService().generate_purchase_inquiry_email_html(ANFRAGE, None, "de")
    for teil in ("Position 1", "<strong>Flachbeutel</strong> (1234567)", "100 x 200 mm",
                 "5.000 Stk | 10.000 Stk", "RPT-0815", "Positionsnotiz",
                 "Anhänge: druck.pdf"):
        assert teil in html, teil
    # Die ausgewaehlten Druckdaten: abgewaehlte Dateien nennt die Mail nicht.
    ohne = EmailService().generate_purchase_inquiry_email_html(ANFRAGE, None, "de",
                                                              visible_file_ids=[])
    assert "druck.pdf" not in ohne


def test_anfrage_freitext_escaped_ohne_leeren_absatz():
    dienst = EmailService()
    html = dienst.generate_purchase_inquiry_email_html(
        ANFRAGE, None, "de", custom_message='Zeile 1\n<a href="x">Link</a> & mehr')
    assert '<p>Zeile 1<br>&lt;a href="x"&gt;Link&lt;/a&gt; &amp; mehr</p>' in html
    assert "<a href=\"x\"" not in html
    assert "<p></p>" not in dienst.generate_purchase_inquiry_email_html(
        ANFRAGE, None, "de", custom_message="   ")


def test_unbekannte_belegart():
    with pytest.raises(ValueError):
        EmailService().generate_supplier_email_html("credit_note")


# ---------------------------------------------------------------------------
# Teil 1: Signatur und Logo
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("sprache, abteilung", [
    ("de", "Einkaufsabteilung"), ("en", "Purchasing department"), ("tr", "Satın alma departmanı")])
def test_vorgaben_wie_die_fruehere_feste_vorlage(sprache, abteilung):
    """Ohne gespeichertes Dokument sieht die Signatur „Einkauf“ aus wie die
    fruehere feste `einkauf.html`: dieselben Angaben, Links und Logo."""
    html, _ = _einkaufssignatur(sprache)
    for teil in (f">{abteilung}</td>", ">Enol Folien &amp; Verpackungen GmbH</td>",
                 '<a href="tel:+4904518805230"', ">+49 (0)451 880 523 0</a>",
                 '<a href="mailto:einkauf@enolfolien.de"',
                 '<a href="https://www.enolfolien.de"', ">www.enolfolien.de</a>",
                 ">Rapsacker 13 23556 Lübeck</td>", f'src="cid:{LOGO_CID}"', 'width="78"',
                 "#ddaec1", "#8a1444"):
        assert teil in html, teil


@pytest.mark.parametrize("sprache", ["de", "en", "tr"])
def test_signatur_steht_am_ende_beider_mails(sprache):
    dienst = EmailService()
    signatur = _einkaufssignatur(sprache)[0]
    for html in (dienst.generate_purchase_order_email_html(BESTELLUNG, None, sprache,
                                                           signatur_html=signatur),
                 dienst.generate_purchase_inquiry_email_html(ANFRAGE, None, sprache,
                                                             signatur_html=signatur)):
        assert html.rstrip().endswith(f"{signatur}\n</body>\n</html>")
        assert f"cid:{LOGO_CID}" in html
        assert "data:image/png" not in html, "die Mail selbst behaelt den cid:-Verweis"
    ohne = dienst.generate_purchase_order_email_html(BESTELLUNG, None, sprache)
    assert "<table" not in ohne and "cid:" not in ohne, "ohne Signatur keine"


def test_logo_als_inline_anhang():
    anhang = _einkaufs_logo()
    assert anhang == {"filename": "signatur-logo-einkauf.png", "content": anhang["content"],
                      "content_type": "image/png", "content_id": LOGO_CID}
    assert base64.b64decode(anhang["content"]) == LOGO_BYTES
    anhang["content_id"] = "veraendert"
    assert _einkaufs_logo()["content_id"] == LOGO_CID, "jedes Mal ein neues dict"


def test_vorschau_setzt_das_logo_als_data_uri_ein():
    signatur, anhaenge = _einkaufssignatur()
    html = vorschau_mit_logo(
        EmailService().generate_purchase_order_email_html(BESTELLUNG, signatur_html=signatur),
        anhaenge)
    assert "cid:" not in html
    praefix = 'src="data:image/png;base64,'
    start = html.index(praefix) + len(praefix)
    assert base64.b64decode(html[start:html.index('"', start)]) == LOGO_BYTES
    assert vorschau_mit_logo(None) == ""
    assert vorschau_mit_logo("<img src=\"cid:x\">") == "<img src=\"cid:x\">", \
        "ohne Anhaenge bleibt das HTML"


def test_send_email_haengt_inline_bilder_an(monkeypatch):
    """`send_email` reicht beide Listen als `attachments` an Resend weiter -
    ohne Netz: `resend.Emails.send` ist eine Attrappe."""
    import resend

    gesendet = []
    monkeypatch.setattr(resend.Emails, "send", lambda params: gesendet.append(params) or {"id": "x"})
    dienst = EmailService()
    dienst.api_key = "re_test"
    pdf = {"filename": "Bestellung.pdf", "content": "UERG"}
    ergebnis = asyncio.run(dienst.send_email(
        to=["a@b.de"], subject="S", html_content="<p>x</p>", attachments=[pdf],
        inline_attachments=[_einkaufs_logo()]))
    assert ergebnis["success"] is True
    anhaenge = gesendet[0]["attachments"]
    assert [a["filename"] for a in anhaenge] == ["Bestellung.pdf", "signatur-logo-einkauf.png"]
    assert anhaenge[1]["content_id"] == LOGO_CID
    assert "content_id" not in anhaenge[0]

    gesendet.clear()
    asyncio.run(dienst.send_email(to="a@b.de", subject="S", html_content="x"))
    assert "attachments" not in gesendet[0], "ohne Anhaenge kein leeres Feld"


# ---------------------------------------------------------------------------
# Teil 2: Vorschau ueber die API (nie Versand)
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
    daten = Testdaten(s, f"TEST_Lieferantenmail_{uuid.uuid4().hex[:6]}")
    zusatz = uuid.uuid4().hex[:6]
    ayse = f"Ayse.Demir-{zusatz}@lieferant-test.example.com"
    mehmet = f"mehmet-{zusatz}@lieferant-test.example.com"
    lieferant = daten.lieferant(contacts=[
        {"salutation": "Frau", "first_name": "Ayşe", "last_name": "Demir",
         "function": "buyer", "email": ayse},
        {"salutation": "herr", "first_name": "Mehmet", "last_name": "Kaya",
         "function": "buyer", "email": mehmet},
    ])
    position = daten.position(daten.artikel(name=f"TEST_Lieferantenbeutel_{zusatz}"),
                              supplier_id=lieferant["id"], supplier_name=lieferant["name"],
                              purchase_price_per_1000=80.0)
    anfrage = daten.einkaufsanfrage(positionen=[dict(position)])
    angebot = daten.angebot(positionen=[dict(position)])
    daten.freigeben(angebot["id"])
    bestellung = daten.bestellen(angebot["id"])
    try:
        yield {"s": daten.s, "daten": daten, "admin": admin, "lieferant": lieferant,
               "ayse": ayse, "mehmet": mehmet, "anfrage": anfrage, "bestellung": bestellung}
    finally:
        daten.aufraeumen()


def _vorschau(s, pfad, **rumpf):
    r = s.post(f"{BASE_URL}/api{pfad}", json=rumpf, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()["html"]


def _einkauf(s):
    """Der gespeicherte Stand der Signatur „Einkauf“ (CLAUDE.md 5.9c,
    „Mail-Signaturen“) - die Erwartungen richten sich danach, statt ihn zu
    aendern."""
    r = s.get(f"{BASE_URL}/api/mail-signatures", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return next(e for e in r.json() if e["key"] == "einkauf")


def _mit_logo_als_data_uri(html):
    assert f"cid:{LOGO_CID}" not in html
    assert 'src="data:image/' in html


@braucht_api
def test_anrede_am_ansprechpartner_des_lieferanten_gespeichert(api):
    kontakte = api["lieferant"]["contacts"]
    assert [k["salutation"] for k in kontakte] == ["frau", "herr"], \
        "Gross geschrieben angenommen, klein gespeichert"
    gelesen = api["daten"].lesen(f"/api/suppliers/{api['lieferant']['id']}")
    assert gelesen["contacts"][0]["salutation"] == "frau"


@braucht_api
def test_anfrage_vorschau(api):
    s, ea, lid = api["s"], api["anfrage"], api["lieferant"]["id"]
    pfad = f"/purchase-inquiries/{ea['id']}/email-preview"

    html = _vorschau(s, pfad, language="tr", recipient_emails=[api["ayse"].lower()],
                     filter_supplier_id=lid, message="Teşekkürler & selam")
    assert "<p>Ayşe Hanım, merhaba,</p>" in html
    assert "aşağıdaki torbalar için fiyat teklifinizi" in html
    assert html.index(STREIFEN) < html.index("<p>Teşekkürler &amp; selam</p>") \
        < html.index("<p>Şimdiden teşekkür ederiz.</p>")
    einkauf = _einkauf(s)
    if einkauf["aktiv"]:
        abteilung = einkauf["bezeichnung"]["tr"] or einkauf["bezeichnung"]["de"]
        if abteilung:
            assert html_escape(abteilung) in html
        _mit_logo_als_data_uri(html)

    html = _vorschau(s, pfad, recipient_emails=[api["mehmet"]], filter_supplier_id=lid)
    assert "<p>Guten Tag Herr Kaya,</p>" in html

    # Ohne filter_supplier_id gilt der Lieferant der Anfrage - hier keiner.
    assert "<p>Guten Tag,</p>" in _vorschau(s, pfad, recipient_emails=[api["mehmet"]])
    # Zwei Ansprechpartner: neutral; ohne Empfaenger (keine Pflicht): neutral.
    assert "<p>Hello,</p>" in _vorschau(s, pfad, language="en", filter_supplier_id=lid,
                                        recipient_emails=[api["ayse"], api["mehmet"]])
    assert "<p>Guten Tag,</p>" in _vorschau(s, pfad)
    if api["admin"].get("email"):
        html = _vorschau(s, pfad, language="en", filter_supplier_id=lid,
                         recipient_emails=[api["ayse"], api["admin"]["email"]])
        assert "<p>Dear Ms Demir,</p>" in html, "interne Adresse zaehlt nicht mit"

    r = s.post(f"{BASE_URL}/api{pfad}", json={"recipient_emails": "a@b.de"}, timeout=TIMEOUT)
    assert r.status_code == 422
    r = s.post(f"{BASE_URL}/api{pfad}", json={"filter_supplier_id": {"$ne": None}},
               timeout=TIMEOUT)
    assert r.status_code == 422, "eine ID aus dem Rumpf geht nie roh in eine Query"

    r = s.get(f"{BASE_URL}/api{pfad}", params={"language": "de"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    if einkauf["aktiv"]:
        _mit_logo_als_data_uri(r.json()["html"])
    assert STREIFEN in r.json()["positions_html"]
    assert "<table" not in r.json()["positions_html"], "der Positionsblock bleibt ohne Signatur"


@braucht_api
def test_bestell_vorschau(api):
    s, bestellung = api["s"], api["bestellung"]
    pfad = f"/purchase-orders/{bestellung['id']}/email-preview"
    nummer = bestellung["order_number"]
    assert not bestellung.get("shipping_date"), "ohne Lieferzeit kein Versanddatum (5.5f)"

    html = _vorschau(s, pfad, recipient_emails=[api["ayse"]], message="Danke")
    assert "<p>Guten Tag Frau Demir,</p>" in html
    assert f"<p>anbei unsere Bestellung {nummer}.</p>" in html
    assert "<p>Danke</p>" in html
    assert "TEST_Lieferantenbeutel" not in html and "Nettobetrag" not in html
    if _einkauf(s)["aktiv"]:
        _mit_logo_als_data_uri(html)

    r = s.put(f"{BASE_URL}/api/purchase-orders/{bestellung['id']}",
              json={"shipping_date": "2026-11-23T00:00:00"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    html = _vorschau(s, pfad, language="tr", recipient_emails=[api["mehmet"]])
    assert "<p>Mehmet Bey, merhaba,</p>" in html
    assert (f"<p>{nummer} numaralı siparişimiz ektedir. 23.11.2026 tarihinde sizden sevk "
            "edilecek şekilde üretime alınmasını rica ediyorum.</p>") in html
    html = _vorschau(s, pfad, language="en", recipient_emails=[api["lieferant"]["email_orders"]])
    assert "<p>Hello,</p>" in html, "das Bestell-Postfach ist kein Mensch"
    assert "ships from your site on 23/11/2026." in html

    r = s.post(f"{BASE_URL}/api{pfad}", json={"recipient_emails": "a@b.de"}, timeout=TIMEOUT)
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# Teil 3: Versand in-process, `send_email` als Attrappe
# ---------------------------------------------------------------------------

def _versenden(endpunkt, beleg_id, rumpf, monkeypatch):
    """Ruft die Versand-Route direkt auf, gegen dieselbe Datenbank wie das
    Backend (`MONGO_URL`/`DB_NAME`), mit einer Attrappe statt Resend.
    Liefert ``(aufrufe, protokoll)``; raeumt die Protokolleintraege ab."""
    from motor.motor_asyncio import AsyncIOMotorClient

    from models import User
    from routes.helpers import _state
    from routes.helpers.versandschutz import Versandschutz
    from services import email_service

    aufrufe = []

    async def attrappe(**kwargs):
        aufrufe.append(kwargs)
        return {"success": True, "email_id": "attrappe", "recipients": kwargs["to"]}

    monkeypatch.setattr(email_service, "send_email", attrappe)
    monkeypatch.setattr(email_service, "api_key", "re_attrappe")
    nutzer = User(email="versandtest@example.com", role="admin", first_name="Test")

    async def lauf():
        client = AsyncIOMotorClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
        db = client[os.environ.get("DB_NAME", "business_central")]
        vorher = _state.get_db()
        _state.set_database(db)
        schutz = Versandschutz()
        try:
            await endpunkt(beleg_id, rumpf, current_user=nutzer, schutz=schutz)
            return await db.sent_emails.find({"document_id": beleg_id}, {"_id": 0}).to_list(None)
        finally:
            schutz.freigeben()
            await db.sent_emails.delete_many({"document_id": beleg_id})
            _state.set_database(vorher)
            client.close()

    return aufrufe, asyncio.run(lauf())


braucht_db = pytest.mark.skipif(not (BASE_URL and os.environ.get("DB_NAME")),
                                reason="braucht Backend und dessen Datenbank (DB_NAME)")


def _inline_logo_wie_gespeichert(api, aufruf):
    """Das Logo der Signatur „Einkauf“ geht als Inline-Anhang mit und steht
    als ``cid:`` in der Mail - solange die Signatur aktiv ist (mit den
    Vorgaben immer: ohne eigenes Logo das mitgelieferte)."""
    if not _einkauf(api["s"])["aktiv"]:
        assert aufruf["inline_attachments"] == []
        return
    assert f'src="cid:{LOGO_CID}"' in aufruf["html_content"]
    [logo] = aufruf["inline_attachments"]
    assert logo["content_id"] == LOGO_CID and logo["content_type"].startswith("image/")
    assert base64.b64decode(logo["content"]), "Base64 des Logos"



@braucht_db
def test_bestellung_versand_mit_inline_logo_ohne_protokoll(api, monkeypatch):
    from routes.purchase import send_purchase_order_email

    bestellung = api["bestellung"]
    aufrufe, protokoll = _versenden(send_purchase_order_email, bestellung["id"], {
        "recipient_emails": [api["ayse"]], "language": "de", "message": "Bitte bestaetigen"},
        monkeypatch)
    assert len(aufrufe) == 1
    aufruf = aufrufe[0]
    assert aufruf["to"] == [api["ayse"]]
    assert "<p>Guten Tag Frau Demir,</p>" in aufruf["html_content"]
    assert "<p>Bitte bestaetigen</p>" in aufruf["html_content"]
    _inline_logo_wie_gespeichert(api, aufruf)
    assert "data:image/" not in aufruf["html_content"]
    namen = [a["filename"] for a in aufruf["attachments"]]
    assert namen == [f"Bestellung_{bestellung['order_number']}.pdf"]
    assert [e["attachments"] for e in protokoll] == [namen], "das Logo zaehlt nicht als Anhang"


@braucht_db
def test_anfrage_versand_mit_freitext_und_inline_logo(api, monkeypatch):
    from routes.purchase import send_purchase_inquiry_email

    ea = api["anfrage"]
    aufrufe, protokoll = _versenden(send_purchase_inquiry_email, ea["id"], {
        "recipient_emails": [api["mehmet"]], "language": "tr",
        "filter_supplier_id": api["lieferant"]["id"], "message": "Acil lütfen",
        "selected_file_ids": []}, monkeypatch)
    assert len(aufrufe) == 1
    html = aufrufe[0]["html_content"]
    assert "<p>Mehmet Bey, merhaba,</p>" in html
    assert html.index(STREIFEN) < html.index("<p>Acil lütfen</p>")
    assert "TEST_Lieferantenbeutel" in html, "die Anfrage behaelt ihre Positionen"
    _inline_logo_wie_gespeichert(api, aufrufe[0])
    assert aufrufe[0]["attachments"] is None, "keine Druckdaten gewaehlt"
    assert [e["attachments"] for e in protokoll] == [[]]
    assert protokoll[0]["supplier_id"] == api["lieferant"]["id"]
