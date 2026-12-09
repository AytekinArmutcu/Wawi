"""Rechnungs-PDF (CLAUDE.md 5.6f) - Aufbau nach dem Muster der Betreiberin
("RG 474846 KD 5844"), wie Gutschrift (5.6d) und Storno (5.6e).

Logo rechts oben (auf jeder Seite), links die unterstrichene Absenderzeile
und die Rechnungsanschrift des Kunden, rechts daneben der Kopfblock wie im
Angebot (`kopfblock.py`: Bearbeiter, Rechnungs-Nr., Rechnungsdatum, Telefon,
Fax, E-Mail), dann "RECHNUNG" mit drei umrandeten Kaesten (Lieferschein und
Referenz, Bestellung, Kunde - Nummer und Datum stehen nur im Kopfblock), die
Positionstabelle (Pos., Menge, Artikelbezeichnung mit der Artikelnummer unter
dem Produktnamen, Preis/1.000, Gesamtpreis - CLAUDE.md 7, `artikelnummer.py`),
das Seitenende mit Leistungsdatum und den Angaben (Lieferung, Zahlungsart
samt Fristen und Skonto, Foliengewicht, Lieferanschrift), darunter links AGB-Satz und
Eigentumsvorbehalt, rechts daneben die Summen, danach die Bemerkungen, und die
Fusszeile im Seitenrand.

**Umbruch:** Zusammen bleiben nur Summen (bis zum Endbetrag) und AGB-Saetze
(`.abschluss`, eine Tabellenzeile). Leistungsdatum und Angaben duerfen sich
davon und von der Positionstabelle trennen: der Umbruch darf zwischen zwei
Angaben-Zeilen fallen (je Zeile unteilbar, das Leistungsdatum bleibt bei der
ersten). So bleibt bei Platz alles auf der Seite der Positionen, statt dass
der ganze Schlussblock auf die naechste rutscht.

`fusszeile` ist die gemeinsame Fusszeile von Rechnung, Gutschrift, Storno,
AB und Angebot - keine zweite Variante.

Alle Werte kommen escaped bzw. als fertiges HTML aus
`PDFService.generate_invoice_html`; hier wird nur zusammengesetzt.
"""
from utils.format import money_de

from .artikelnummer import ARTIKELNUMMER_CSS
from .kaesten import KAESTEN_CSS, kasten
from .kopfblock import anschriften, kopfblock_css
from .brief import FALZMARKEN_HTML, brief_css


#: Beschriftungen der Fusszeile je Sprache. Deutsch fuer alle Kundenbelege;
#: en/tr braucht nur das Bestell-PDF, das in der Sprache des Lieferanten steht
#: (CLAUDE.md 5.5g).
FUSS_TEXTE = {
    "de": {"tel": "Tel.", "fax": "Fax", "web": "Web", "email": "Email",
           "director": "Geschäftsführer", "register": "Handelsregister",
           "vat_id": "USt-ID-Nr"},
    "en": {"tel": "Phone", "fax": "Fax", "web": "Web", "email": "Email",
           "director": "Managing Director", "register": "Commercial register",
           "vat_id": "VAT ID"},
    "tr": {"tel": "Tel.", "fax": "Faks", "web": "Web", "email": "E-posta",
           "director": "Genel Müdür", "register": "Ticaret sicili",
           "vat_id": "KDV No"},
}


def fusszeile(*, company_name, company_street, company_plz_city, company_phone,
              company_fax, company_email, company_info, primary, sprache="de") -> str:
    """Die dreispaltige Fusszeile der Rechnung: Firma und Kontakt | Bank |
    Geschaeftsfuehrer, Register, USt-IdNr.

    Auch Gutschrift (CLAUDE.md 5.6d), Storno, AB, Angebot und Bestellung
    (5.5g) setzen sie ein - eine Fusszeile fuer alle, keine zweite Variante.
    ``sprache`` (de/en/tr, Rueckfall de) waehlt nur die Beschriftungen; ohne
    sie ist die Ausgabe die deutsche. Alle Werte sind schon escaped
    (`PDFService.set_company_info`/`_extract_company_display`).
    """
    t = FUSS_TEXTE.get(sprache) or FUSS_TEXTE["de"]
    company_info = company_info or {}
    managing_director = company_info.get('managing_director', '')
    commercial_register = company_info.get('commercial_register', '')
    register_number = company_info.get('commercial_register_number', '')
    company_vat = company_info.get('tax_number', '')
    bank_name = company_info.get('bank_name', '')
    iban = company_info.get('iban', '')
    bic = company_info.get('bic', '')
    website = company_info.get('website', '')
    return f"""
            <table style="width: 100%; border-collapse: collapse;">
                <tr>
                    <td style="vertical-align: top; width: 33%; padding-right: 12px;">
                        <div style="font-weight: 700; color: {primary}; margin-bottom: 3px;">{company_name}</div>
                        {f'<div>{company_street}</div>' if company_street else ''}
                        {f'<div>{company_plz_city}</div>' if company_plz_city else ''}
                        {f'<div>{t["tel"]}: {company_phone}</div>' if company_phone else ''}
                        {f'<div>{t["fax"]}: {company_fax}</div>' if company_fax else ''}
                        {f'<div>{t["web"]}: {website}</div>' if website else ''}
                        {f'<div>{t["email"]}: {company_email}</div>' if company_email else ''}
                    </td>
                    <td style="vertical-align: top; width: 33%; padding-right: 12px;">
                        {f'<div><strong>{bank_name}</strong></div>' if bank_name else ''}
                        {f'<div>IBAN: {iban}</div>' if iban else ''}
                        {f'<div>BIC/Swift: {bic}</div>' if bic else ''}
                    </td>
                    <td style="vertical-align: top; width: 33%;">
                        {f'<div>{t["director"]}: {managing_director}</div>' if managing_director else ''}
                        {f'<div>{t["register"]}: {commercial_register} {register_number}</div>' if commercial_register else ''}
                        {f'<div>{t["vat_id"]}: {company_vat}</div>' if company_vat else ''}
                    </td>
                </tr>
            </table>"""


T = {
    "title": "RECHNUNG",
    "kopf": {"bearbeiter": "Bearbeiter:", "nummer": "Rechnungs-Nr.:", "datum": "Rechnungsdatum:",
             "tel": "Tel.:", "fax": "Fax:", "email": "E-Mail:"},
    "lieferschein": "Lieferschein-Nr.",
    "bestellt_von": "Bestellt von", "bestellt_am": "Bestellt am", "referenz": "Referenz",
    "kunden_nr": "Kunden-Nr.", "ust_nr": "USt-Nr.",
    "pos": "Pos.", "menge": "Menge", "bezeichnung": "Artikelbezeichnung",
    "preis": "Preis/1.000", "gesamt": "Gesamtpreis",
    "leistung": "Das Rechnungsdatum entspricht dem Leistungsdatum.",
    "lieferung": "Lieferung:", "zahlungsart": "Zahlungsart:",
    "foliengewicht": "Foliengewicht:", "lieferung_an": "Lieferung an:",
    "agb": "Es gelten unsere allgemeinen Verkaufs-, Lieferungs- und Zahlungsbedingungen.",
    "eigentum": "Sämtliche Ware bleibt bis zur vollständigen Bezahlung unser Eigentum.",
    "netto": "Nettobetrag", "endbetrag": "Endbetrag",
}

#: Platzhalter fuer eine leere Lieferung oder Zahlungsart, wie auf Gutschrift
#: und Storno (`credit_note.LEER`).
LEER = "------------"


def render(*, nummer, datum, kopf, absenderzeile, customer_name, customer_address,
           logo_html, items_html, lieferung, zahlungsart, fristen_html, foliengewicht,
           lieferung_an_html, net_total, tax_rows_html, gross_total, tax_notes_html,
           notes_html, company, company_info, primary):
    """HTML der Rechnung (CLAUDE.md 5.6f).

    ``kopf``: escaped - fuer den Kopfblock ``bearbeiter``, ``tel``, ``fax``,
    ``email`` (`kopfblock.kopfwerte`), fuer die Kaesten ``lieferschein_nr``,
    ``bestellt_von``, ``bestellt_am``, ``referenz``, ``kunden_nr``,
    ``ust_nr``. ``nummer`` und ``datum`` stehen nur im Kopfblock.
    ``fristen_html``: die Zeilen unter der Zahlungsart (Skonto, Faelligkeit),
    ``lieferung_an_html`` die Lieferadresse als Zeilen - beides fertiges HTML.
    ``company``: Anzeige der Firmendaten aus `_extract_company_display` (schon
    escaped), fuer die Fusszeile. ``net_total``/``gross_total`` sind die Summen aus `utils/tax`.
    """
    kopfblock = anschriften(f"{customer_name}<br>{customer_address}",
                            beschriftungen=T["kopf"], nummer=nummer, datum=datum, kopf=kopf)
    # Nummer und Datum stehen nur im Kopfblock (Entscheidung des Betreibers,
    # keine Dopplung); Kasten 1 traegt Lieferschein-Nr. und Referenz.
    kasten1 = kasten([(T["lieferschein"], kopf.get("lieferschein_nr", "")),
                      (T["referenz"], kopf.get("referenz", ""))])
    kasten2 = kasten([(T["bestellt_von"], kopf.get("bestellt_von", "")),
                      (T["bestellt_am"], kopf.get("bestellt_am", ""))])
    kasten3 = kasten([(T["kunden_nr"], kopf.get("kunden_nr", "")),
                      (T["ust_nr"], kopf.get("ust_nr", ""))])
    fuss = fusszeile(
        company_name=company.get("company_name", ""),
        company_street=company.get("company_street", ""),
        company_plz_city=company.get("company_plz_city", ""),
        company_phone=company.get("company_phone", ""),
        company_fax=company.get("company_fax", ""),
        company_email=company.get("company_email", ""),
        company_info=company_info, primary=primary,
    )

    angaben = [
        f'<tr><td class="al">{T["lieferung"]}</td><td>{lieferung or LEER}</td></tr>',
        f'<tr><td class="al">{T["zahlungsart"]}</td>'
        f'<td><div>{zahlungsart or LEER}</div>{fristen_html}</td></tr>',
    ]
    if foliengewicht:
        angaben.append(f'<tr><td class="al">{T["foliengewicht"]}</td><td>{foliengewicht}</td></tr>')
    if lieferung_an_html:
        angaben.append(f'<tr><td class="al">{T["lieferung_an"]}</td><td>{lieferung_an_html}</td></tr>')
    bemerkungen = f'<div class="bemerkungen">{notes_html}</div>' if notes_html else ""

    return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>Rechnung {nummer}</title>
            <style>
                @page {{
                    size: A4;
                    margin: 36mm 15mm 36mm 25mm;
                    @top-right {{ content: element(kopf); vertical-align: middle; }}
                    @bottom-left {{ content: element(fuss); vertical-align: top; width: 100%; }}
                }}
                body {{ font-family: Arial, Helvetica, sans-serif; font-size: 10px; line-height: 1.4; color: #111827; margin: 0; padding: 0; }}
                .kopf {{ position: running(kopf); text-align: right; }}
                .fuss {{ position: running(fuss); width: 100%; padding-top: 8px; border-top: 2px solid {primary}; font-size: 7.5px; color: #555; }}
                .absender {{ font-size: 7px; text-decoration: underline; margin-bottom: 4px; }}
                .absender .firma {{ color: {primary}; font-weight: 700; }}
                {kopfblock_css(primary)}
                {brief_css(rand_oben=36)}
                h1 {{ font-size: 20px; font-weight: 700; margin: 16px 0 6px 0; letter-spacing: 0.3px; }}
                {KAESTEN_CSS}
                .positionen {{ width: 100%; border-collapse: collapse; margin-top: 30px; }}
                .positionen th {{ text-align: left; font-size: 11px; font-weight: 700; padding: 0 4px 2px 4px; border-bottom: 1.5px solid #111827; }}
                .positionen td {{ padding: 6px 4px 2px 4px; vertical-align: top; font-size: 10px; }}
                .positionen tr {{ page-break-inside: avoid; }}
                .positionen .r {{ text-align: right; white-space: nowrap; }}
                {ARTIKELNUMMER_CSS}
                .abstand {{ margin-top: 11px; }}
                .ende {{ margin-top: 16px; }}
                .leistung {{ border-top: 1.5px solid #111827; padding-top: 4px; font-size: 11px; page-break-after: avoid; }}
                .angaben {{ border-collapse: collapse; margin-top: 4px; }}
                .angaben tr {{ page-break-inside: avoid; }}
                .angaben td {{ padding: 1px 0; vertical-align: top; font-size: 11px; }}
                .angaben .al {{ font-size: 8.5px; font-weight: 700; width: 140px; padding-top: 2px; }}
                .abschluss {{ width: 100%; border-collapse: collapse; margin-top: 6px; border-top: 1.5px solid #111827; page-break-inside: avoid; }}
                .abschluss td {{ vertical-align: top; padding-top: 6px; }}
                .agb {{ font-size: 8px; line-height: 1.6; width: 62%; padding-right: 12px; }}
                .summen {{ width: 100%; border-collapse: collapse; font-size: 11px; }}
                .summen td {{ padding: 1px 0; }}
                .summen .r {{ text-align: right; white-space: nowrap; }}
                .summen .endbetrag td {{ font-weight: 700; padding-top: 6px; padding-bottom: 3px; border-top: 1px solid #111827; border-bottom: 3px double #111827; }}
                .hinweise {{ font-size: 8.5px; color: #444; margin-top: 8px; }}
                .bemerkungen {{ margin-top: 10px; font-size: 10px; }}
            </style>
        </head>
        <body>
            {FALZMARKEN_HTML}
            <div class="kopf">{logo_html}</div>
            <div class="fuss">{fuss}</div>

            <div class="absender">{absenderzeile}</div>
            {kopfblock}

            <h1>{T['title']}</h1>
            <table class="kaesten">
                <tr>
                    <td class="kasten">{kasten1}</td>
                    <td class="kasten">{kasten2}</td>
                    <td class="kasten">{kasten3}</td>
                </tr>
            </table>

            <table class="positionen">
                <thead>
                    <tr>
                        <th style="width: 6%;">{T['pos']}</th>
                        <th class="r" style="width: 10%;">{T['menge']}</th>
                        <th style="width: 56%;">{T['bezeichnung']}</th>
                        <th class="r" style="width: 14%;">{T['preis']}</th>
                        <th class="r" style="width: 14%;">{T['gesamt']}</th>
                    </tr>
                </thead>
                <tbody>{items_html}</tbody>
            </table>

            <div class="ende">
                <div class="leistung">{T['leistung']}</div>
                <table class="angaben">{''.join(angaben)}</table>
                <table class="abschluss">
                    <tr>
                        <td class="agb">{T['agb']}<br>{T['eigentum']}</td>
                        <td>
                            <table class="summen">
                                <tr><td>{T['netto']}</td><td class="r">{money_de(net_total)}</td></tr>
                                {tax_rows_html}
                                <tr class="endbetrag"><td>{T['endbetrag']}</td><td class="r">{money_de(gross_total)}</td></tr>
                            </table>
                            {tax_notes_html}
                        </td>
                    </tr>
                </table>
            </div>
            {bemerkungen}
        </body>
        </html>
        """
