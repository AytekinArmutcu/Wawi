"""Order Confirmation PDF Template - matches Sales Quote design"""
from services.pdf_security import esc, esc_multiline

LANG = {
    "de": {
        "title": "AUFTRAGSBESTÄTIGUNG",
        "conf_nr": "AB-Nr.", "date": "Datum", "quote_ref": "Angebots-Nr.",
        "tel": "Tel", "fax": "Fax", "email": "E-Mail",
        "pos": "Pos", "article": "Artikel / Beschreibung", "quantity": "Menge",
        "unit_price": "Stückpreis", "total": "Gesamt",
        "net": "Nettobetrag", "vat": "MwSt. ({satz}%)", "vat_exempt": "MwSt.",
        "gross": "Gesamtbetrag",
        "transport": "Transportkosten", "notes": "Bemerkungen", "director": "Geschäftsführer",
    },
}


def render(*, confirmation, customer_name, customer_address, items_html,
           net_total, tax_total, gross_total, confirmation_date,
           primary, company_name, company_street, company_plz_city,
           company_phone, company_fax, company_email, logo_html, company_info,
           free_threshold=900,
           tax_rate=19.0, tax_exempt=False, tax_exemption_reason=None):
    t = LANG["de"]

    # Steuerzeile aus dem tatsaechlichen Steuerfall (AUDIT.md #17) - die AB ist
    # die Zusage an den Kunden und muss denselben Endbetrag nennen wie die
    # Rechnung danach. Die AB gibt es nur auf Deutsch.
    if tax_exempt:
        vat_label = tax_exemption_reason or t.get("vat_exempt", "MwSt.")
    else:
        vat_label = t["vat"].format(satz=f"{float(tax_rate):g}")

    ci = company_info
    footer_parts = [f"<strong>{ci.get('name', company_name)}</strong>"]
    addr = f"{ci.get('street', company_street)}, {ci.get('postal_code', '')} {ci.get('city', '')}".strip().strip(',')
    if addr:
        footer_parts.append(addr)
    if ci.get('phone'):
        footer_parts.append(f"{t['tel']}: {ci['phone']}")
    if ci.get('fax'):
        footer_parts.append(f"{t['fax']}: {ci['fax']}")
    if ci.get('email'):
        footer_parts.append(ci['email'])
    row1 = " | ".join(footer_parts)

    legal_parts = []
    if ci.get('managing_director'):
        legal_parts.append(f"{t['director']}: {ci['managing_director']}")
    if ci.get('commercial_register'):
        reg = ci['commercial_register']
        if ci.get('commercial_register_number'):
            reg += f" {ci['commercial_register_number']}"
        legal_parts.append(reg)
    if ci.get('tax_number'):
        legal_parts.append(f"USt-IdNr.: {ci['tax_number']}")
    row2 = " | ".join(legal_parts) if legal_parts else ""

    bank_parts = []
    if ci.get('bank_name'):
        bank_parts.append(ci['bank_name'])
    if ci.get('iban'):
        bank_parts.append(f"IBAN: {ci['iban']}")
    if ci.get('bic'):
        bank_parts.append(f"BIC: {ci['bic']}")
    row3 = " | ".join(bank_parts) if bank_parts else ""

    transport_html = ""
    transport_costs = confirmation.get('transport_costs')
    if transport_costs:
        # Check if this is a Frei-Haus situation based on selected combo value
        is_free_haus = False
        tcd = confirmation.get('transport_calculation_data') or {}
        combinations = tcd.get('combinations', [])
        combo_selections = tcd.get('combo_selections', {})
        if combinations and combo_selections:
            for combo in combinations:
                label = combo.get('label', '') or combo.get('titel', '')
                if label in combo_selections:
                    value = float(combo.get('wert_eur', 0) or 0)
                    if value >= free_threshold:
                        is_free_haus = True
                    break
        if is_free_haus:
            transport_html = f'<tr><td style="padding: 5px 20px; color: #6b7280;">{t["transport"]}:</td><td style="padding: 5px 0; text-align: right; color: #16a34a; font-weight: 600;">0,00 € (Frei Haus)</td></tr>'
        else:
            transport_html = f'<tr><td style="padding: 5px 20px; color: #6b7280;">{t["transport"]}:</td><td style="padding: 5px 0; text-align: right;">{float(transport_costs):.2f} €</td></tr>'

    quote_ref_html = ""
    if confirmation.get('quote_number'):
        quote_ref_html = f'<tr><td style="color: #6b7280; padding: 3px 12px 3px 0;">{t["quote_ref"]}:</td><td style="padding: 3px 0;">{confirmation["quote_number"]}</td></tr>'

    return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>{t['title']} {esc(confirmation.get('confirmation_number', ''))}</title>
            <style>
                @page {{ size: A4; margin: 18mm 20mm 22mm 20mm; }}
                body {{ font-family: 'Segoe UI', Arial, sans-serif; font-size: 10px; line-height: 1.5; color: #374151; margin: 0; padding: 0; }}
            </style>
        </head>
        <body>
            <!-- Logo rechts oben -->
            <table style="width: 100%; margin-bottom: 10px;">
                <tr>
                    <td style="width: 60%;"></td>
                    <td style="width: 40%; text-align: right; vertical-align: top;">
                        {logo_html}
                    </td>
                </tr>
            </table>

            <!-- Absenderzeile -->
            <div style="font-size: 7px; color: #9ca3af; border-bottom: 1px solid #d1d5db; padding-bottom: 4px; margin-bottom: 6px;">
                {company_name} · {company_street} · {company_plz_city}
            </div>

            <!-- Empfänger + Dokumentinfo -->
            <table style="width: 100%; margin-bottom: 30px;">
                <tr>
                    <td style="width: 55%; vertical-align: top; padding-top: 8px;">
                        <div style="font-weight: 600; font-size: 12px; color: #1f2937;">{customer_name}</div>
                        <div style="color: #6b7280; font-size: 10px; margin-top: 4px; line-height: 1.6;">{customer_address}</div>
                    </td>
                    <td style="width: 45%; vertical-align: top; padding-top: 8px;">
                        <table style="margin-left: auto; font-size: 9px; border-collapse: collapse;">
                            <tr><td style="color: #6b7280; padding: 3px 12px 3px 0;">{t['conf_nr']}:</td><td style="font-weight: 600; padding: 3px 0;">{esc(confirmation.get('confirmation_number', ''))}</td></tr>
                            <tr><td style="color: #6b7280; padding: 3px 12px 3px 0;">{t['date']}:</td><td style="font-weight: 600; padding: 3px 0;">{confirmation_date.strftime('%d.%m.%Y')}</td></tr>
                            {quote_ref_html}
                            {f'<tr><td style="color: #6b7280; padding: 3px 12px 3px 0;">{t["tel"]}:</td><td style="padding: 3px 0;">{company_phone}</td></tr>' if company_phone else ''}
                            {f'<tr><td style="color: #6b7280; padding: 3px 12px 3px 0;">{t["fax"]}:</td><td style="padding: 3px 0;">{company_fax}</td></tr>' if company_fax else ''}
                            {f'<tr><td style="color: #6b7280; padding: 3px 12px 3px 0;">{t["email"]}:</td><td style="padding: 3px 0;">{company_email}</td></tr>' if company_email else ''}
                        </table>
                    </td>
                </tr>
            </table>

            <!-- Items Table -->
            <table style="width: 100%; border-collapse: collapse; margin-bottom: 25px;">
                <thead>
                    <tr style="background: {primary}; color: white;">
                        <th style="padding: 10px 8px; text-align: left; font-size: 9px; font-weight: 600; width: 5%;">{t['pos']}</th>
                        <th style="padding: 10px 8px; text-align: left; font-size: 9px; font-weight: 600; width: 50%;">{t['article']}</th>
                        <th style="padding: 10px 8px; text-align: right; font-size: 9px; font-weight: 600; width: 15%;">{t['quantity']}</th>
                        <th style="padding: 10px 8px; text-align: right; font-size: 9px; font-weight: 600; width: 15%;">{t['unit_price']}</th>
                        <th style="padding: 10px 8px; text-align: right; font-size: 9px; font-weight: 600; width: 15%;">{t['total']}</th>
                    </tr>
                </thead>
                <tbody>{items_html}</tbody>
            </table>

            <!-- Totals -->
            <table style="margin-left: auto; font-size: 10px;">
                <tr><td style="padding: 5px 20px; color: #6b7280;">{t['net']}:</td><td style="padding: 5px 0; text-align: right;">{net_total:.2f} €</td></tr>
                <tr><td style="padding: 5px 20px; color: #6b7280;">{vat_label}:</td><td style="padding: 5px 0; text-align: right;">{tax_total:.2f} €</td></tr>
                {transport_html}
                <tr style="border-top: 2px solid {primary};">
                    <td style="padding: 10px 20px; font-weight: 700; font-size: 12px;">{t['gross']}:</td>
                    <td style="padding: 10px 0; text-align: right; font-weight: 700; font-size: 12px; color: {primary};">{gross_total:.2f} €</td>
                </tr>
            </table>

            {f'<div style="margin-top: 25px; padding: 12px; background: #f9fafb; border-left: 3px solid {primary}; font-size: 9px; line-height: 1.6;"><strong>{t["notes"]}:</strong><br>{esc_multiline(confirmation.get("notes", ""))}</div>' if confirmation.get('notes') else ''}

            <!-- Footer -->
            <div style="position: fixed; bottom: 0; left: 0; right: 0; font-size: 6.5px; color: #6b7280; border-top: 1px solid #d1d5db; padding: 6px 20mm 0 20mm; line-height: 1.6;">
                <div style="text-align: center;">{row1}</div>
                {f'<div style="text-align: center;">{row2}</div>' if row2 else ''}
                {f'<div style="text-align: center;">{row3}</div>' if row3 else ''}
            </div>
        </body>
        </html>
        """
