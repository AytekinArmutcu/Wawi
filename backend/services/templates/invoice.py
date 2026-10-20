"""Invoice PDF Template - Professional German invoice matching ENOL design"""

from services.pdf_security import esc, esc_multiline
from utils.format import money_de


def fusszeile(*, company_name, company_street, company_plz_city, company_phone,
              company_fax, company_email, company_info, primary) -> str:
    """Die dreispaltige Fusszeile der Rechnung: Firma und Kontakt | Bank |
    Geschaeftsfuehrer, Register, USt-IdNr.

    Auch die Gutschrift (CLAUDE.md 5.6d) setzt sie ein - eine Fusszeile fuer
    beide, keine zweite Variante. Alle Werte sind schon escaped
    (`PDFService.set_company_info`/`_extract_company_display`).
    """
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
                        {f'<div>Tel.: {company_phone}</div>' if company_phone else ''}
                        {f'<div>Fax: {company_fax}</div>' if company_fax else ''}
                        {f'<div>Web: {website}</div>' if website else ''}
                        {f'<div>Email: {company_email}</div>' if company_email else ''}
                    </td>
                    <td style="vertical-align: top; width: 33%; padding-right: 12px;">
                        {f'<div><strong>{bank_name}</strong></div>' if bank_name else ''}
                        {f'<div>IBAN: {iban}</div>' if iban else ''}
                        {f'<div>BIC/Swift: {bic}</div>' if bic else ''}
                    </td>
                    <td style="vertical-align: top; width: 33%;">
                        {f'<div>Geschäftsführer: {managing_director}</div>' if managing_director else ''}
                        {f'<div>Handelsregister: {commercial_register} {register_number}</div>' if commercial_register else ''}
                        {f'<div>USt-ID-Nr: {company_vat}</div>' if company_vat else ''}
                    </td>
                </tr>
            </table>"""


def render(*, invoice, customer_name, customer_address,
           items_html, net_total, tax_total, gross_total,
           invoice_date, due_date, primary, company_name,
           company_street, company_plz_city, company_phone,
           company_fax, company_email, logo_html, company_info,
           tax_rows_html="", tax_notes=()):

    is_storno = invoice.get('is_storno', False)
    storno_of_number = esc(invoice.get('storno_of_invoice_number', ''))
    doc_title = "STORNORECHNUNG" if is_storno else "RECHNUNG"
    doc_label = "Stornorechnung" if is_storno else "Rechnung"

    sender_line = f"{company_name} | {company_street} | {company_plz_city}"
    invoice_number = esc(invoice.get('invoice_number', ''))
    delivery_note = esc(invoice.get('delivery_note_number', ''))
    ordered_by = esc(invoice.get('ordered_by', ''))
    ordered_date = esc(invoice.get('ordered_date', ''))
    if ordered_date and hasattr(ordered_date, 'strftime'):
        ordered_date = ordered_date.strftime('%d.%m.%Y')
    elif ordered_date and isinstance(ordered_date, str) and 'T' in ordered_date:
        try:
            from datetime import datetime
            ordered_date = datetime.fromisoformat(ordered_date.replace('Z', '+00:00')).strftime('%d.%m.%Y')
        except ValueError:
            pass  # kein ISO-Datum: der Text bleibt, wie er ist
    reference = esc(invoice.get('internal_reference', ''))
    customer_number = invoice.get('customer_id', '')[:8] if invoice.get('customer_id') else ''
    customer_vat = esc(invoice.get('customer_vat_id', ''))
    delivery_terms = esc(invoice.get('delivery_terms', ''))
    payment_text = esc(invoice.get('payment_method_text', ''))
    foil_weight = esc(invoice.get('foil_weight', ''))
    notes = esc_multiline(invoice.get('notes', ''))

    # Delivery address
    da_name = esc(invoice.get('delivery_address_name', ''))
    da_street = esc(invoice.get('delivery_address_street', ''))
    da_city = esc(invoice.get('delivery_address_city', ''))
    da_country = esc(invoice.get('delivery_address_country', ''))
    delivery_addr_html = ""
    if da_name or da_street:
        da_parts = [p for p in [da_name, da_street, da_city, da_country] if p]
        delivery_addr_html = "<br>".join(da_parts)

    # Steuerzeilen: der Aufrufer liefert je Steuersatz eine Zeile. Fällt das aus
    # (Altaufrufe), bleibt die Summenzeile ohne Steueraufschlüsselung stehen statt
    # wie früher pauschal 19 % zu behaupten.
    if not tax_rows_html:
        tax_rows_html = f"""
                        <tr>
                            <td style="padding: 3px 0; color: #666;">zzgl. MwSt</td>
                            <td style="padding: 3px 0; text-align: right;">{money_de(tax_total)}</td>
                        </tr>"""

    tax_notes_html = ""
    if tax_notes:
        notes_html = "<br>".join(esc(n) for n in tax_notes if n)
        if notes_html:
            tax_notes_html = (
                '<div style="font-size: 8.5px; color: #444; margin-bottom: 10px;">'
                f'{notes_html}</div>'
            )

    # Payment section
    payment_section = ""
    payment_parts = []
    if delivery_terms:
        payment_parts.append(f"""
            <div style="display: flex; gap: 40px; margin-bottom: 6px;">
                <span style="color: #666; min-width: 120px;">Lieferung:</span>
                <span style="font-weight: 600;">{delivery_terms}</span>
            </div>""")
    if payment_text:
        payment_parts.append(f"""
            <div style="display: flex; gap: 40px; margin-bottom: 6px;">
                <span style="color: #666; min-width: 120px;">Zahlungsart:</span>
                <span>{payment_text}</span>
            </div>""")
    if foil_weight:
        payment_parts.append(f"""
            <div style="display: flex; gap: 40px; margin-bottom: 6px;">
                <span style="color: #666; min-width: 120px;">Foliengewicht:</span>
                <span>{foil_weight}</span>
            </div>""")
    if delivery_addr_html:
        payment_parts.append(f"""
            <div style="display: flex; gap: 40px; margin-bottom: 6px;">
                <span style="color: #666; min-width: 120px;">Lieferung an:</span>
                <span>{delivery_addr_html}</span>
            </div>""")
    if payment_parts:
        payment_section = f"""
            <div style="margin-top: 20px; padding: 12px 0; border-top: 1px solid #e0e0e0; font-size: 9px;">
                {''.join(payment_parts)}
            </div>"""

    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>{doc_label} {invoice_number}</title>
        <style>
            @page {{ margin: 18mm 15mm 25mm 15mm; }}
            body {{ font-family: Arial, Helvetica, sans-serif; font-size: 10px; color: #333; line-height: 1.4; margin: 0; }}
        </style>
    </head>
    <body>
        <!-- HEADER: Logo right, Company left -->
        <table style="width: 100%; margin-bottom: 8px;">
            <tr>
                <td style="vertical-align: top; width: 60%;">
                    <div style="font-size: 14px; font-weight: 700; color: {primary};">{company_name}</div>
                </td>
                <td style="vertical-align: top; text-align: right; width: 40%;">
                    {logo_html}
                </td>
            </tr>
        </table>

        <!-- Sender line (small, above customer address) -->
        <div style="font-size: 7px; color: #999; border-bottom: 1px solid #ccc; padding-bottom: 2px; margin-bottom: 8px;">
            {sender_line}
        </div>

        <!-- Customer address block -->
        <div style="font-size: 10px; line-height: 1.5; margin-bottom: 20px; min-height: 80px;">
            {customer_name}<br>
            {customer_address}
        </div>

        <!-- Titel -->
        <div style="font-size: 16px; font-weight: 700; color: {primary}; margin-bottom: 12px; letter-spacing: 1px;">{doc_title}</div>
        {'<div style="font-size: 9px; color: #666; margin-bottom: 12px;">Storno zu Rechnung: <strong>' + storno_of_number + '</strong></div>' if is_storno and storno_of_number else ''}

        <!-- Metadata block (3 columns) -->
        <table style="width: 100%; font-size: 9px; margin-bottom: 16px; border-collapse: collapse;">
            <tr>
                <td style="vertical-align: top; width: 33%; padding-right: 12px;">
                    <table style="border-collapse: collapse; width: 100%;">
                        <tr>
                            <td style="color: #666; padding: 2px 0; white-space: nowrap;">Rechnungs-Nr.</td>
                            <td style="padding: 2px 0 2px 12px; font-weight: 600;">{invoice_number}</td>
                        </tr>
                        <tr>
                            <td style="color: #666; padding: 2px 0; white-space: nowrap;">Rechnungs-Datum</td>
                            <td style="padding: 2px 0 2px 12px;">{invoice_date.strftime('%d.%m.%Y')}</td>
                        </tr>
                        <tr>
                            <td style="color: #666; padding: 2px 0; white-space: nowrap;">Lieferschein-Nr.</td>
                            <td style="padding: 2px 0 2px 12px;">{delivery_note}</td>
                        </tr>
                    </table>
                </td>
                <td style="vertical-align: top; width: 33%; padding-right: 12px;">
                    <table style="border-collapse: collapse; width: 100%;">
                        <tr>
                            <td style="color: #666; padding: 2px 0; white-space: nowrap;">Bestellt von</td>
                            <td style="padding: 2px 0 2px 12px;">{ordered_by}</td>
                        </tr>
                        <tr>
                            <td style="color: #666; padding: 2px 0; white-space: nowrap;">Bestellt am</td>
                            <td style="padding: 2px 0 2px 12px;">{ordered_date}</td>
                        </tr>
                        <tr>
                            <td style="color: #666; padding: 2px 0; white-space: nowrap;">Referenz</td>
                            <td style="padding: 2px 0 2px 12px;">{reference}</td>
                        </tr>
                    </table>
                </td>
                <td style="vertical-align: top; width: 33%;">
                    <table style="border-collapse: collapse; width: 100%;">
                        <tr>
                            <td style="color: #666; padding: 2px 0; white-space: nowrap;">Kunden-Nr.</td>
                            <td style="padding: 2px 0 2px 12px;">{customer_number}</td>
                        </tr>
                        <tr>
                            <td style="color: #666; padding: 2px 0; white-space: nowrap;">USt-Nr.</td>
                            <td style="padding: 2px 0 2px 12px;">{customer_vat}</td>
                        </tr>
                    </table>
                </td>
            </tr>
        </table>

        <!-- Divider -->
        <div style="border-top: 2px solid {primary}; margin-bottom: 4px;"></div>

        <!-- Items table -->
        <table style="width: 100%; border-collapse: collapse; font-size: 9px;">
            <thead>
                <tr style="border-bottom: 1px solid #ccc;">
                    <th style="text-align: left; padding: 6px 4px; font-weight: 600; width: 5%; color: #666;">Pos.</th>
                    <th style="text-align: right; padding: 6px 4px; font-weight: 600; width: 12%; color: #666;">Menge</th>
                    <th style="text-align: left; padding: 6px 4px; font-weight: 600; width: 10%; color: #666;">Art.-Nr.</th>
                    <th style="text-align: left; padding: 6px 4px; font-weight: 600; width: 43%; color: #666;">Artikelbezeichnung</th>
                    <th style="text-align: right; padding: 6px 4px; font-weight: 600; width: 15%; color: #666;">Preis/1.000</th>
                    <th style="text-align: right; padding: 6px 4px; font-weight: 600; width: 15%; color: #666;">Gesamtpreis</th>
                </tr>
            </thead>
            <tbody>
                {items_html}
            </tbody>
        </table>

        <!-- Divider -->
        <div style="border-top: 1px solid #ccc; margin-top: 4px;"></div>

        <!-- Leistungsdatum note -->
        <div style="font-size: 8px; color: #666; margin-top: 8px; margin-bottom: 12px;">
            Das Rechnungsdatum entspricht dem Leistungsdatum.
        </div>

        <!-- Totals (right-aligned) -->
        <table style="width: 100%; font-size: 10px; margin-bottom: 8px;">
            <tr>
                <td style="width: 65%;"></td>
                <td style="width: 35%;">
                    <table style="width: 100%; border-collapse: collapse;">
                        <tr>
                            <td style="padding: 3px 0; color: #666;">Nettobetrag</td>
                            <td style="padding: 3px 0; text-align: right; font-weight: 600;">{money_de(net_total)}</td>
                        </tr>
                        {tax_rows_html}
                        <tr style="border-top: 1px solid #333;">
                            <td style="padding: 6px 0 3px; font-weight: 700; font-size: 11px;">Endbetrag</td>
                            <td style="padding: 6px 0 3px; text-align: right; font-weight: 700; font-size: 11px;">{money_de(gross_total)}</td>
                        </tr>
                    </table>
                </td>
            </tr>
        </table>

        {tax_notes_html}

        {payment_section}

        <!-- Notes -->
        {f'<div style="margin-top: 10px; font-size: 9px; color: #555;">{notes}</div>' if notes else ''}

        <!-- Legal text -->
        <div style="margin-top: 16px; font-size: 7.5px; color: #888; border-top: 1px solid #e0e0e0; padding-top: 8px;">
            Es gelten unsere allgemeinen Verkaufs-, Lieferungs- und Zahlungsbedingungen.<br>
            Sämtliche Ware bleibt bis zur vollständigen Bezahlung unser Eigentum.
        </div>

        <!-- FOOTER: 3-column -->
        <div style="position: fixed; bottom: 0; left: 0; right: 0; padding: 10px 15mm; border-top: 2px solid {primary}; font-size: 7.5px; color: #555;">
            {fusszeile(company_name=company_name, company_street=company_street,
                       company_plz_city=company_plz_city, company_phone=company_phone,
                       company_fax=company_fax, company_email=company_email,
                       company_info=company_info, primary=primary)}
        </div>
    </body>
    </html>
    """
