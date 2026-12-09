"""
Nutzertexte in Belegen werden escaped, und PDFs holen keine Ressourcen
(AUDIT.md #5).

Die Belege entstehen aus f-Strings. Ohne Escaping schliesst ein ``<`` im
Firmennamen oder Artikeltext das umgebende Element, und alles Weitere ist
Markup. Zusammen mit dem fehlenden ``url_fetcher`` liess sich damit

    Musterfirma<a rel="attachment" href="file:///proc/self/environ">.</a>

als Firmenname hinterlegen - jedes Angebot an diesen Kunden haette die
Umgebungsvariablen des Servers als Anhang mitgeliefert.

Geprueft wird das **erzeugte HTML**, nicht das gerenderte PDF: das Escaping
sitzt in der HTML-Erzeugung, und so braucht der Test weder WeasyPrint noch
funktionierende Schriftbibliotheken.
"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from services.pdf_security import (  # noqa: E402
    BlockedResourceError,
    esc,
    esc_multiline,
    restricted_url_fetcher,
)

#: Auffaellig und eindeutig - taucht das roh im HTML auf, ist die Stelle offen.
PAYLOAD = '<b>PWNED</b>'
ESCAPED = '&lt;b&gt;PWNED&lt;/b&gt;'


# ---------------------------------------------------------------------------
# Ressourcen-Filter
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("url", [
    "file:///etc/passwd",
    "file:///C:/Windows/win.ini",
    "http://127.0.0.1:8001/health",
    "https://angreifer.example/x.png",
    "ftp://irgendwo/x",
    "//netzwerkpfad/x",
])
def test_externe_ressourcen_werden_blockiert(url):
    with pytest.raises(BlockedResourceError):
        restricted_url_fetcher(url)


def test_eingebettete_daten_bleiben_erlaubt():
    """Das Firmenlogo liegt als data:-URI in den Einstellungen."""
    ergebnis = restricted_url_fetcher(
        "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    )
    assert ergebnis  # WeasyPrint bekommt eine Antwort mit den Bilddaten
    try:
        assert ergebnis.read().startswith(b"\x89PNG")
    finally:
        ergebnis.close()



@pytest.mark.parametrize("src", [
    "https://firma.example/logo.png",
    "file:///etc/passwd",
])
def test_blockiertes_bild_bricht_das_pdf_nicht_ab(src, caplog):
    """Ein blockiertes Bild fehlt im PDF, der Beleg entsteht trotzdem.

    Seit WeasyPrint 70 liest `weasyprint.urls.fetch` nach jeder Ablehnung
    `url_fetcher._fail_on_errors`. Solange `restricted_url_fetcher` eine
    blanke Funktion war, gab es das Attribut nicht: jedes Beleg-PDF mit einem
    Firmenlogo als Web-Adresse endete in einem 500 (Server, 2026-09-28).
    Kein Skip bei AttributeError - genau das war der Fehler.
    """
    try:
        from services.pdf_service import pdf_service
    except OSError as exc:  # pragma: no cover
        pytest.skip(f"WeasyPrint-Bibliotheken fehlen: {exc}")
    html = f'<html><body><img src="{src}" style="width:40px"/><p>Beleg</p></body></html>'
    with caplog.at_level("WARNING"):
        pdf = pdf_service.generate_pdf_bytes(html)
    assert pdf.startswith(b"%PDF")
    assert b"/Image" not in pdf, "blockiertes Bild ist trotzdem im PDF"
    assert "blockiert" in caplog.text


def test_abrufer_ist_ein_urlfetcher_der_nicht_abbricht():
    """WeasyPrint erwartet einen `URLFetcher`; `_fail_on_errors` muss aus
    bleiben, sonst reisst ein einzelnes Bild den ganzen Beleg mit."""
    from weasyprint.urls import URLFetcher
    assert isinstance(restricted_url_fetcher, URLFetcher)
    assert restricted_url_fetcher._fail_on_errors is False

def test_kein_veralteter_fetcher():
    """`default_url_fetcher` ist seit WeasyPrint 68 veraltet und folgte
    Weiterleitungen (AUDIT.md #51) - der Filter nutzt `URLFetcher` ohne."""
    from services import pdf_security

    quelle = Path(pdf_security.__file__).read_text(encoding="utf-8")
    assert "import default_url_fetcher" not in quelle and "default_url_fetcher(" not in quelle
    assert pdf_security.restricted_url_fetcher._allowed_protocols == {"data"}


def test_alle_weasyprint_aufrufe_nutzen_den_filter():
    """Ein vergessener Aufruf waere das Loch, um das es hier geht."""
    wurzel = Path(__file__).resolve().parents[1]
    treffer = []
    for datei in wurzel.rglob("*.py"):
        if "tests" in datei.parts or ".venv" in datei.parts:
            continue
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            if "weasyprint.HTML(" in zeile and "url_fetcher" not in zeile:
                treffer.append(f"{datei.relative_to(wurzel)}:{nr}")
    assert not treffer, "WeasyPrint ohne url_fetcher: " + ", ".join(treffer)


# ---------------------------------------------------------------------------
# Escape-Helfer
# ---------------------------------------------------------------------------

def test_esc_grundfaelle():
    assert esc('<b>x</b>') == '&lt;b&gt;x&lt;/b&gt;'
    assert esc(None) == ''
    assert esc(0) == '0'
    assert esc('a & b') == 'a &amp; b'


def test_esc_escaped_auch_anfuehrungszeichen():
    """Werte landen auch in Attributen (src, alt) - ohne das braeche man aus."""
    assert '"' not in esc('x" onerror="alert(1)')


def test_esc_multiline_behaelt_umbrueche():
    assert esc_multiline("Zeile1\nZeile2") == "Zeile1<br>Zeile2"
    assert esc_multiline("<b>x</b>\ny") == "&lt;b&gt;x&lt;/b&gt;<br>y"


# ---------------------------------------------------------------------------
# Erzeugtes Beleg-HTML
# ---------------------------------------------------------------------------

def _kunde():
    return {
        "company": f"Musterfirma{PAYLOAD}",
        "first_name": f"Vor{PAYLOAD}",
        "last_name": f"Nach{PAYLOAD}",
        "billing_address": {
            "street": f"Strasse{PAYLOAD}",
            "postal_code": f"12345{PAYLOAD}",
            "city": f"Stadt{PAYLOAD}",
            "country": f"Land{PAYLOAD}",
        },
    }


def _position(nr=1):
    return {
        "position_number": nr,
        "article_name": f"Beutel{PAYLOAD}",
        "article_number": f"ART{PAYLOAD}",
        "variant_number": f"VAR{PAYLOAD}",
        "description": f"Beschreibung{PAYLOAD}",
        "quantity": 1000,
        "price_per_1000": 100.0,
        "unit_price": 0.1,
        "total_price": 100.0,
        "tax_rate": 19,
        "material": f"Material{PAYLOAD}",
        "material_look": f"Look{PAYLOAD}",
        "print_motif": f"Motiv{PAYLOAD}",
        "print_sides": f"Seiten{PAYLOAD}",
        "color_count": f"Farben{PAYLOAD}",
        "notes": f"Notiz{PAYLOAD}",
    }


def _service():
    from services.pdf_service import PDFService
    s = PDFService()
    s.set_company_info({
        "company_name": f"EigeneFirma{PAYLOAD}",
        "street": f"EigeneStrasse{PAYLOAD}",
        "city": f"EigeneStadt{PAYLOAD}",
        "postal_code": "11111",
        "phone": f"Tel{PAYLOAD}",
        "email": f"mail{PAYLOAD}@x.de",
        "managing_director": f"Chef{PAYLOAD}",
        "iban": f"DE00{PAYLOAD}",
    })
    return s


def _pruefe(html: str, wo: str):
    """Kein rohes Markup aus Nutzerdaten, und die escapte Form ist da."""
    assert PAYLOAD not in html, f"{wo}: ungeescapter Nutzertext im HTML"
    assert ESCAPED in html, f"{wo}: Nutzertext taucht gar nicht auf - Test trifft nicht"


def test_rechnung():
    rechnung = {
        "invoice_number": f"AR-2026-00001{PAYLOAD}",
        "invoice_date": "2026-01-01",
        "due_date": "2026-01-31",
        "items": [_position()],
        "notes": f"Bemerkung{PAYLOAD}",
        "delivery_terms": f"Lieferbedingung{PAYLOAD}",
        "ordered_by": f"Besteller{PAYLOAD}",
        "customer_vat_id": f"DE{PAYLOAD}",
        "delivery_note_number": f"LS{PAYLOAD}",
        # seit 2026-10-22 (CLAUDE.md 5.6f) auch Referenz, Bestelldatum als
        # Text, Zahlungsart, Foliengewicht und Lieferanschrift
        "internal_reference": f"Ref{PAYLOAD}",
        "ordered_date": f"am{PAYLOAD}",
        "payment_method_text": f"Zahlung{PAYLOAD}",
        "foil_weight": f"1 kg{PAYLOAD}",
        "delivery_address_name": f"Lager{PAYLOAD}",
        "delivery_address_street": f"Weg{PAYLOAD}",
        "delivery_address_city": f"Ort{PAYLOAD}",
        "transport_costs": 10.0,
        "transport_provider": f"Spedition{PAYLOAD}",
    }
    rechnung["items"][0]["article_id"] = "a"
    kunde = {**_kunde(), "customer_number": f"K{PAYLOAD}"}
    kontext = {"produkte": {"a": {"customs_tariff_number": f"39{PAYLOAD}"}},
               "zahlungsart": f"Ziel{PAYLOAD}"}
    html = _service().generate_invoice_html(rechnung, kunde, kontext)
    _pruefe(html, "Rechnung")
    for wert in ("Ref", "am", "Zahlung", "1 kg", "Lager", "Weg", "Ort", "Spedition", "K", "39"):
        assert f"{wert}{ESCAPED}" in html, wert


def test_angebot():
    angebot = {
        "quote_number": f"ANG-2026-00001{PAYLOAD}",
        "items": [_position()],
        "notes": f"Bemerkung{PAYLOAD}",
        "subtotal": 100.0, "tax_amount": 19.0, "total_amount": 119.0,
    }
    _pruefe(_service().generate_sales_quote_html(angebot, _kunde()), "Angebot")


def _transportdaten():
    """`transport_calculation_data` ist ein freies dict am Angebot, ueber
    `PUT /sales-quotes/{id}` ungeprueft beschreibbar (AUDIT.md #74). Seit
    2026-10-21 stehen daraus die Versandkosten je Stueckzahl im Angebot
    (CLAUDE.md 5.5i): Anbietername der Auswahl und Paketdienste."""
    eins = f"Pos. 1 – Beutel{PAYLOAD} (1.000 Stk)"
    zwei = f"Pos. 1 – Beutel{PAYLOAD} (2.000 Stk)"
    return {
        "country": "de",
        "combinations": [
            {"label": eins, "wert_eur": 100, "gewicht_kg": 10},
            {"label": zwei, "wert_eur": 200, "gewicht_kg": 30},
            {"label": f"Ohne Auswahl{PAYLOAD}", "wert_eur": 200},
        ],
        "combo_selections": {eins: {
            "finalPrice": 55, "basePrice": 40, "baseName": f"Spedition{PAYLOAD}",
            "palette": 12, "paletteKey": f"x{PAYLOAD}", "express": 8,
            "ndSlot": f"bis 10 Uhr{PAYLOAD}"}},
        "results": [{"titel": zwei, "daten": [{"dpd_1paket": "7,00"}]}],
    }


def _angebot_mit_transport(daten):
    pos = _position()
    pos.update(quantity=1000, staffed_prices=[{"quantity": 1000}, {"quantity": 2000}])
    return {"quote_number": "ANG-2026-00001", "items": [pos],
            "transport_calculation_data": daten}


def test_angebot_versandkosten():
    regeln = {"parcel_shipping": {"providers": [
        {"name": f"DPD{PAYLOAD}", "key": "dpd_1paket", "max_per_parcel": 25}]}}
    html = _service().generate_sales_quote_html(
        _angebot_mit_transport(_transportdaten()), _kunde(), business_rules=regeln)
    _pruefe(html, "Angebot mit Transport")
    for teil in ("Spedition", "DPD"):
        assert f"{teil}{ESCAPED}" in html, teil
    assert "55,00 €" in html and "14,00 €" in html     # 2 Pakete je 7,00 €


def test_versandkosten_ueberleben_text_an_zahlenstellen():
    """Vorher ein 500 beim PDF: `"abc" >= 900` bzw. `format("abc", ",.2f")`."""
    daten = _transportdaten()
    daten["combinations"][0]["wert_eur"] = "viel"
    daten["combinations"][1]["gewicht_kg"] = "schwer"
    daten["combo_selections"][f"Pos. 1 – Beutel{PAYLOAD} (1.000 Stk)"].update(
        finalPrice="55", palette="x", express=None)
    daten["results"] = ["kaputt", {"titel": None, "daten": "nein"}]
    daten["selected_for_quote"] = ["a", None, 0, 1]
    html = _service().generate_sales_quote_html(_angebot_mit_transport(daten), _kunde())
    assert "55,00 €" in html


def test_auftragsbestaetigung():
    ab = {
        "confirmation_number": f"AB-2026-00001{PAYLOAD}",
        "items": [_position()],
        "notes": f"Bemerkung{PAYLOAD}",
        "subtotal": 100.0, "tax_amount": 19.0, "total_amount": 119.0,
    }
    _pruefe(_service().generate_order_confirmation_html(ab, _kunde()), "Auftragsbestaetigung")


def test_gutschrift():
    gs = {
        "credit_note_number": f"GS-2026-00001{PAYLOAD}",
        "items": [_position()],
        "notes": f"Bemerkung{PAYLOAD}",
        "reason": f"Grund{PAYLOAD}",
    }
    _pruefe(_service().generate_credit_note_html(gs, _kunde()), "Gutschrift")


def _lieferant():
    return {
        "name": f"Lieferant{PAYLOAD}",
        "street": f"LStrasse{PAYLOAD}",
        "postal_code": "54321",
        "city": f"LStadt{PAYLOAD}",
        "country": f"LLand{PAYLOAD}",
        "contacts": [{"first_name": f"LVor{PAYLOAD}", "last_name": f"LNach{PAYLOAD}",
                      "email": f"l{PAYLOAD}@x.de", "is_primary": True}],
    }


def test_bestellung():
    bestellung = {
        "order_number": f"BEST-2026-00001{PAYLOAD}",
        "items": [_position()],
        "notes": f"Bemerkung{PAYLOAD}",
        "subtotal": 100.0, "tax_amount": 19.0, "total_amount": 119.0,
    }
    _pruefe(_service().generate_purchase_order_html(bestellung, _lieferant()), "Bestellung")


def test_mahnung():
    """Der Mahnbrief eines Mahnlaufs (CLAUDE.md 5.6c): Kunde, Belegnummer,
    Unterzeichner und Firmendaten."""
    kontext = {
        "kunde": {**_kunde(), "customer_number": f"K{PAYLOAD}"},
        "zeilen": [{"datum": "2026-01-01", "beleg_nr": f"AR-2026-00001{PAYLOAD}",
                    "netto": 100.0, "steuer": 19.0, "brutto": 119.0, "bezahlt": 0,
                    "tage_offen": 30, "stufe": 2}],
        "datum": "2026-02-01", "frist": "2026-02-07",
        "unterzeichner": {"salutation": "frau", "first_name": f"Vor{PAYLOAD}",
                          "last_name": f"Nach{PAYLOAD}"},
    }
    _pruefe(_service().generate_dunning_html(kontext), "Mahnung")


def test_laufzettel():
    """Die Vorlage nach dem Word-Muster (CLAUDE.md 5.13): jedes Textfeld des
    Laufzettels und jeder Wert aus dem Kontext. Firmendaten stehen nicht
    darauf (ohne Logo, ohne Fusszeile)."""
    textfelder = ("quote_number", "customer_name", "country", "contact_person",
                  "customer_number", "customer_reference", "print_approval",
                  "delivery_address", "delivery_country", "labels", "shipping_conditions",
                  "sample_enol", "delivery_terms", "order_confirmation_email",
                  "invoice_email", "payment_terms", "miscellaneous")
    zettel = {feld: f"{feld}{PAYLOAD}" for feld in textfelder}
    zettel["articles"] = [{"article_name": f"Beutel{PAYLOAD}", "info": f"Info{PAYLOAD}",
                           "material": f"Material{PAYLOAD}", "quantity": 1000, "price": 1.0}]
    kontext = {"betreuer": f"B{PAYLOAD}", "angebots_nr": f"ANG{PAYLOAD}",
               "kunden_nr": f"K{PAYLOAD}", "anlieferzeiten": f"WA{PAYLOAD}",
               "zahlungsbedingungen": f"Z{PAYLOAD}",
               "bestellungen": [{"lieferant": f"L{PAYLOAD}", "nummern": [f"BEST{PAYLOAD}"]}],
               "positionen": [{"variant_number": f"VAR{PAYLOAD}", "width": 1, "length": 2,
                               "header_size": f"H{PAYLOAD}"}]}
    html = _service().generate_running_sheet_html(zettel, kontext)
    _pruefe(html, "Laufzettel")
    # Angebots-Nr., Kunden-Nr. und Zahlungsbedingungen kommen aus dem Kontext.
    vom_laufzettel = [f for f in textfelder
                      if f not in ("quote_number", "customer_number", "payment_terms")]
    for wert in [*vom_laufzettel, "Beutel", "Info", "Material", "Betreuer: B", "ANG", "( ) L",
                 "BEST", "Art.nr. VAR", "WA: WA", "1 x 2 + H", ">Z", ">K"]:
        assert f"{wert}{ESCAPED}" in html, wert
    assert "EigeneFirma" not in html


def test_packliste():
    """Seit 2026-10-21 aus `generate_picklist_html` (CLAUDE.md 7 „Pickliste-PDF“).
    Vorher baute die Route das HTML selbst; die alte Vorlage einer „Packing
    List“ rief niemand mehr auf."""
    pi = {"id": "pi", "customer_number": f"K{PAYLOAD}", "customer_name": f"Kunde{PAYLOAD}",
          "order_number": f"BEST{PAYLOAD}", "article_name": f"Beutel{PAYLOAD}",
          "variant_number": f"VAR{PAYLOAD}", "delivery_week_customer": f"4{PAYLOAD}",
          "pack_type": f"palette{PAYLOAD}", "quantity_production": 1000, "status": "offen"}
    kontext = {"bestellpositionen": {"pi": _position()},
               "boxen": {"pi": {"boxes": [{"count": 1, "per_box": 1000}], "box_count": 1}}}
    _pruefe(_service().generate_picklist_html([pi], kontext), "Pickliste")


def test_lieferschein():
    """Seit 2026-10-20 aus `generate_delivery_note_html` (CLAUDE.md 5.15).
    Vorher setzte die Route den Absender und die Notiz roh ins HTML."""
    zeile = {"position_number": 1, "article_name": f"Beutel{PAYLOAD}", "quantity": 100,
             "notes": f"Notiz{PAYLOAD}"}
    lieferschein = {"delivery_note_number": f"LS{PAYLOAD}", "notes": f"Bemerkung{PAYLOAD}",
                    "items": [zeile]}
    kontext = {
        "absender": {"name": f"Absender{PAYLOAD}", "strasse": f"Strasse{PAYLOAD}"},
        "empfaenger": {"name": f"Kunde{PAYLOAD}", "ort": f"Stadt{PAYLOAD}"},
        "kopf": {"referenz": f"Referenz{PAYLOAD}", "bestellt_von": f"Besteller{PAYLOAD}"},
        "positionen": [{"zeile": zeile, "verpackung": {"id": "pi"}, "ab_position": _position(),
                        "produkt": {"customs_tariff_number": f"39{PAYLOAD}"}}],
    }
    _pruefe(_service().generate_delivery_note_html(lieferschein, kontext), "Lieferschein")
