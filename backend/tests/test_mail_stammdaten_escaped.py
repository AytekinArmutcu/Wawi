"""
Gespeicherte Stammdaten stehen escaped im Mail-HTML (AUDIT.md #72).

Fix #7 hat den Freitext des Versanddialogs escaped. Die Werte aus der
Datenbank liefen weiter roh in die Mail-Vorlagen: Produktname und
Artikelnummer, Liefer- und Zahlungsbedingungen, Notizen am Beleg und an der
Position, Optionslabels aus den Produkteinstellungen, Schmueckungen,
RPT-Angaben, Anhangsnamen und der eigene Firmenname. Wer Stammdaten pflegen
darf, setzte damit Markup in jede Mail, die ein Kollege spaeter verschickt -
und in die Vorschau im Versand-Dialog.

Der Test fuellt **jedes** Textfeld mit einer Markierung und verlangt, dass sie
in keiner Vorlage roh auftaucht, wohl aber escaped (sonst waere er leer
bestanden). Kein Versand - nur die Vorlagen (CLAUDE.md 5.9).
"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from services.email_service import (  # noqa: E402
    EmailService, einkaufssignatur, signatur, vorschau_mit_logo,
)

BACKEND = Path(__file__).resolve().parents[1]
X = '<img src=x onerror="alert(1)">'


def _position(**extra):
    pos = {
        "id": "p1", "position_number": X, "article_id": "a1",
        "article_name": X, "variant_number": X,
        "material": X, "material_thickness": X, "material_look": X,
        "print_sides": X, "color_count": X, "print_motif": X,
        "width": X, "length": X, "height": X, "bottom_fold": X,
        "decorations": {"material": X, "print_sides": X},
        "notes": X + "\nzweite Zeile",
        "quantity": 1000, "total_price": 12.5, "price_per_1000": 12.5,
        "staffed_prices": [{"quantity": 1000}, {"quantity": 5000}],
        "attachments": [{"file_id": "f1", "filename": X}, {"file_id": "f2", "display_name": X}],
        "rpt_infos": [{"order_number": X, "date": X, "quantity": 500,
                       "price_per_1000": 9, "supplier_id": "s1"}],
        "supplier_id": "s1",
    }
    pos.update(extra)
    return pos


def _optionen(schluessel):
    return [{"value": X, "label": X, "translations": {"en": X, "tr": X}}]


PRODUKT_EINSTELLUNGEN = {k: _optionen(k) for k in (
    "material_types", "material_look_options", "print_sides_options",
    "color_count_options", "print_motif_options")}

UEBERSETZUNGEN = {"a1": {"name": X, "variant_number": X}}


@pytest.fixture
def dienst():
    d = EmailService()
    d.set_company_name(X)
    return d


def _pruefen(html):
    # Die Einkaufssignatur ist Firmenvorlage aus dem Repo und traegt das Logo
    # als <img> (CLAUDE.md 5.9c) - sie zaehlt nicht, alles andere schon.
    for sig in (einkaufssignatur(), vorschau_mit_logo(einkaufssignatur())):
        html = html.replace(sig, "")
    assert "<img" not in html, html[max(0, html.find("<img") - 200):html.find("<img") + 80]
    assert "&lt;img" in html, "die Markierung kommt gar nicht vor - Test waere leer"


# Die Vorlage der Verkaufsanfrage (`generate_inquiry_email_html`) ist am
# 2026-10-13 entfallen: sie wurde nirgends mehr aufgerufen, nur noch hier.

#: Kunde, dessen Ansprechpartner und Stammdaten ueberall Markup tragen.
KUNDE_MIT_MARKUP = {
    "company": X, "first_name": X, "last_name": X, "salutation": "herr",
    "email_order_confirmation": "einkauf@kunde.de",
    "contacts": [{"salutation": "frau", "first_name": X, "last_name": X,
                  "email": "erika@kunde.de"}],
}


@pytest.mark.parametrize("belegart", ["quote", "confirmation"])
@pytest.mark.parametrize("sprache", ["de", "en", "tr"])
@pytest.mark.parametrize("empfaenger", ["erika@kunde.de", "einkauf@kunde.de"])
def test_angebot_und_ab(dienst, belegart, sprache, empfaenger):
    """Anschreiben an den Kunden (CLAUDE.md 5.9c): Nachname in der Anrede
    (Ansprechpartner und Kunde), Signatur, Firmenname und Freitext."""
    html = dienst.generate_customer_email_html(
        belegart, KUNDE_MIT_MARKUP, language=sprache, custom_message=X,
        empfaenger=[empfaenger],
        signatur_html=signatur({"email_signature": X}, {"company_name": X}))
    _pruefen(html)
    # Die Anrede ist persoenlich - sonst stuende der Nachname gar nicht drin.
    assert html.count("&lt;img") >= 3, "Nachname, Freitext und Signatur muessen escaped vorkommen"


def test_signatur_rueckfall_escaped():
    """Ohne eigene Signatur: Name und Firmendaten, jeder Teil escaped."""
    html = signatur({"first_name": X, "last_name": X},
                    {"company_name": X, "phone": X, "email": X, "website": X})
    _pruefen(html)
    assert html.count("&lt;img") == 6


#: Lieferant, dessen Ansprechpartner ueberall Markup tragen (Anrede, 5.9c).
LIEFERANT_MIT_MARKUP = {
    "company_name": X, "name": X, "email_orders": "bestellung@lieferant.de",
    "contacts": [{"salutation": "herr", "first_name": X, "last_name": X,
                  "email": "ahmet@lieferant.de"}],
}


@pytest.mark.parametrize("sprache", ["de", "en", "tr"])
def test_bestellung(dienst, sprache):
    """Seit 2026-10-13 ein Anschreiben (CLAUDE.md 5.9c): Nummer und
    Versanddatum im Satz, Hinweise, Notizen, Freitext, Name in der Anrede."""
    order = {"order_number": X, "order_date": X, "delivery_date": X, "shipping_date": X,
             "delivery_method": X, "payment_terms": X, "notes": X,
             "items": [_position(purchase_price_per_1000=10)]}
    html = dienst.generate_purchase_order_email_html(
        order, LIEFERANT_MIT_MARKUP, sprache, custom_message=X, laufzettel_hinweise=[X],
        empfaenger=["ahmet@lieferant.de"])
    _pruefen(html)
    # Anrede (Vor- bzw. Nachname), Nummer, Datum, Hinweis, Notiz, Freitext
    assert html.count("&lt;img") == 6, html


def _einkaufsanfrage():
    return {"inquiry_number": X, "notes": X, "items": [
        _position(),
        _position(id="g1", group_id="gr", width=100, length=200),
        _position(id="g2", group_id="gr", width=X, length=None),
        # Altform ohne rpt_infos: RPT-Angaben stehen flach an der Position
        _position(id="alt", rpt_infos=[], order_number=X, date=X, rpt_price_per_1000=7),
    ]}


@pytest.mark.parametrize("sprache", ["de", "en", "tr"])
def test_einkaufsanfrage(dienst, sprache):
    _pruefen(dienst.generate_purchase_inquiry_email_html(
        _einkaufsanfrage(), LIEFERANT_MIT_MARKUP, language=sprache,
        product_settings=PRODUKT_EINSTELLUNGEN, article_translations=UEBERSETZUNGEN,
        empfaenger=["ahmet@lieferant.de"]))


def test_einkaufsanfrage_mit_freitext(dienst):
    """Der Freitext aus dem Dialog (seit 2026-10-13 `custom_message`, vorher
    Einleitung und Schluss als `custom_intro`/`custom_closing`)."""
    html = dienst.generate_purchase_inquiry_email_html(
        _einkaufsanfrage(), custom_message=X, product_settings=PRODUKT_EINSTELLUNGEN)
    _pruefen(html)
    assert f"<p>{X.replace('<', '&lt;').replace('>', '&gt;')}</p>" in html


@pytest.mark.parametrize("sprache", ["de", "en"])
def test_einkaufsanfrage_vorschau(dienst, sprache):
    """Diese Bausteine landen **inline im App-DOM** (Versand-Dialog)."""
    _pruefen(dienst.generate_purchase_inquiry_positions_html(
        _einkaufsanfrage(), language=sprache, product_settings=PRODUKT_EINSTELLUNGEN,
        article_translations=UEBERSETZUNGEN))


def test_rpt_auswahl_und_lieferantenfilter(dienst):
    _pruefen(dienst.generate_purchase_inquiry_positions_html(
        _einkaufsanfrage(), filter_supplier_id="s1", rpt_selections={"p1": [0], "g1": [0]}))


def test_text_mail(dienst):
    _pruefen(dienst.text_to_html_email(X))


def test_zeilenumbrueche_und_zeichen_bleiben_lesbar(dienst):
    """Escapen heisst nicht verstuemmeln: `&` und Umbrueche kommen an."""
    order = {"order_number": "BEST-1 & 2", "notes": "Zeile 1\nZeile 2",
             "items": [_position(article_name="Beutel 10 x 20 & Co", position_number=1)]}
    html = dienst.generate_purchase_order_email_html(
        order, custom_message="Gruss\nan Mueller & Soehne")
    assert "Zeile 1<br>Zeile 2" in html
    assert "anbei unsere Bestellung BEST-1 &amp; 2." in html
    assert "<p>Gruss<br>an Mueller &amp; Soehne</p>" in html
    # Die Positionen stehen seit 2026-10-13 nur noch im PDF (CLAUDE.md 5.9c).
    assert "Beutel 10 x 20" not in html
    anfrage = dienst.generate_purchase_inquiry_email_html(
        {"items": [_position(article_name="Beutel 10 x 20 & Co", position_number=1,
                             attachments=[], rpt_infos=[])]})
    assert "Beutel 10 x 20 &amp; Co" in anfrage


def test_kundenmail_bleibt_lesbar(dienst):
    """Dasselbe fuer Freitext und Signatur der Angebotsmail."""
    html = dienst.generate_customer_email_html(
        "quote", {}, custom_message="Zeile 1\nZeile 2 & Co",
        signatur_html=signatur({"email_signature": "Max Muster\nMueller & Soehne"}))
    assert "Zeile 1<br>Zeile 2 &amp; Co" in html
    assert "Max Muster<br>Mueller &amp; Soehne" in html


def test_absender_bleibt_unescaped():
    """Der Firmenname im From-Kopf ist kein HTML - dort waere `&amp;` falsch."""
    d = EmailService()
    d.set_company_name("Mueller & Soehne")
    assert d._format_sender().startswith("Mueller & Soehne <")


def test_vorschau_im_frontend_strenger_gesaeubert():
    """Die beiden Vorschauen, die inline im App-DOM stehen, laufen ueber
    `sanitizeMailPreview` - nicht ueber DOMPurify in der Standardeinstellung,
    das `<style>`, `<form>` und frei positionierte Elemente stehen laesst."""
    src = BACKEND.parent / "frontend" / "src"
    for datei in ("components/purchase/inquiry/PurchaseInquiryEmailModal.js",
                  "components/warehouse/deviation/DeviationEmailModal.js"):
        text = (src / datei).read_text(encoding="utf-8")
        assert "sanitizeMailPreview(" in text, datei
        assert "DOMPurify.sanitize(" not in text, datei
    helfer = (src / "utils" / "mailPreview.js").read_text(encoding="utf-8")
    for tag in ("'style'", "'form'", "'input'", "'svg'"):
        assert tag in helfer
