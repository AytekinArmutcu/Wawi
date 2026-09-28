"""Dunning Letter PDF Template - Professional German dunning/reminder letter"""

LEVEL_TITLES = {
    "zahlungserinnerung": "ZAHLUNGSERINNERUNG",
    "first_reminder": "1. MAHNUNG",
    "second_reminder": "2. MAHNUNG",
    "final_notice": "LETZTE MAHNUNG",
    "legal_action": "MAHNUNG – RECHTLICHE SCHRITTE",
}

LEVEL_INTROS = {
    "zahlungserinnerung": "bei der Durchsicht unserer Unterlagen haben wir festgestellt, dass die unten aufgeführte Rechnung noch nicht beglichen wurde. Wir möchten Sie freundlich daran erinnern, den offenen Betrag zu überweisen.",
    "first_reminder": "trotz unserer Zahlungserinnerung konnten wir leider noch keinen Zahlungseingang feststellen. Wir bitten Sie, den fälligen Betrag umgehend zu begleichen.",
    "second_reminder": "leider ist die unten aufgeführte Rechnung trotz unserer bisherigen Mahnungen immer noch nicht beglichen. Wir fordern Sie hiermit erneut auf, den offenen Betrag unverzüglich zu überweisen.",
    "final_notice": "trotz wiederholter Aufforderungen konnten wir keinen Zahlungseingang verbuchen. Wir fordern Sie hiermit letztmalig auf, den gesamten offenen Betrag innerhalb von 7 Tagen zu begleichen. Sollte die Zahlung nicht fristgerecht eingehen, werden wir ohne weitere Ankündigung rechtliche Schritte einleiten.",
    "legal_action": "wir haben Sie wiederholt zur Zahlung aufgefordert. Da trotz aller Mahnungen kein Zahlungseingang verzeichnet werden konnte, sehen wir uns gezwungen, die Angelegenheit an unsere Rechtsabteilung zu übergeben.",
}


from services.pdf_security import esc, esc_deep, esc_multiline
from utils.format import betrag

def render(*, dunning, invoice, customer_name, customer_address,
           primary, company_name, company_street, company_plz_city,
           company_phone, company_fax, company_email, logo_html, company_info):
    """Render dunning letter HTML."""
    dunning = esc_deep(dunning)
    invoice = esc_deep(invoice)
    from datetime import datetime as dt

    level = dunning.get("dunning_level", "zahlungserinnerung")
    doc_title = LEVEL_TITLES.get(level, "MAHNUNG")
    intro_text = LEVEL_INTROS.get(level, LEVEL_INTROS["first_reminder"])

    sender_line = f"{company_name} | {company_street} | {company_plz_city}"
    dunning_number = dunning.get("dunning_number", "")
    dunning_date = dunning.get("dunning_date") or dunning.get("created_at")
    if dunning_date and hasattr(dunning_date, 'strftime'):
        dunning_date_str = dunning_date.strftime('%d.%m.%Y')
    elif dunning_date and isinstance(dunning_date, str):
        try:
            dunning_date_str = dt.fromisoformat(dunning_date.replace('Z', '+00:00')).strftime('%d.%m.%Y')
        except Exception:
            dunning_date_str = str(dunning_date)[:10]
    else:
        dunning_date_str = dt.now().strftime('%d.%m.%Y')

    invoice_number = invoice.get("invoice_number", "")
    invoice_date = invoice.get("invoice_date")
    if invoice_date and hasattr(invoice_date, 'strftime'):
        invoice_date_str = invoice_date.strftime('%d.%m.%Y')
    elif invoice_date and isinstance(invoice_date, str):
        try:
            invoice_date_str = dt.fromisoformat(invoice_date.replace('Z', '+00:00')).strftime('%d.%m.%Y')
        except Exception:
            invoice_date_str = str(invoice_date)[:10]
    else:
        invoice_date_str = "-"

    due_date = invoice.get("due_date")
    if due_date and hasattr(due_date, 'strftime'):
        due_date_str = due_date.strftime('%d.%m.%Y')
    elif due_date and isinstance(due_date, str):
        try:
            due_date_str = dt.fromisoformat(due_date.replace('Z', '+00:00')).strftime('%d.%m.%Y')
        except Exception:
            due_date_str = str(due_date)[:10]
    else:
        due_date_str = "-"

    due_amount = dunning.get("due_amount", 0)
    dunning_fee = dunning.get("dunning_fee", 0)
    interest_amount = dunning.get("interest_amount", 0)
    total_due = due_amount + dunning_fee + interest_amount
    days_overdue = dunning.get("days_overdue", 0)

    # Company info
    managing_director = company_info.get('managing_director', '')
    commercial_register = company_info.get('commercial_register', '')
    register_number = company_info.get('commercial_register_number', '')
    company_vat = company_info.get('tax_number', '')
    bank_name = company_info.get('bank_name', '')
    iban = company_info.get('iban', '')
    bic = company_info.get('bic', '')

    # Severity color
    if level in ("final_notice", "legal_action"):
        severity_color = "#dc2626"
    elif level == "second_reminder":
        severity_color = "#ea580c"
    elif level == "first_reminder":
        severity_color = "#d97706"
    else:
        severity_color = primary

    # Costs table rows
    costs_rows = f"""
        <tr>
            <td style="padding: 8px 12px; border-bottom: 1px solid #e5e5e5;">Offener Rechnungsbetrag (brutto)</td>
            <td style="padding: 8px 12px; text-align: right; border-bottom: 1px solid #e5e5e5; font-weight: 600;">{betrag(due_amount)}</td>
        </tr>"""
    if dunning_fee > 0:
        costs_rows += f"""
        <tr>
            <td style="padding: 8px 12px; border-bottom: 1px solid #e5e5e5;">Mahngebühr</td>
            <td style="padding: 8px 12px; text-align: right; border-bottom: 1px solid #e5e5e5;">{betrag(dunning_fee)}</td>
        </tr>"""
    if interest_amount > 0:
        costs_rows += f"""
        <tr>
            <td style="padding: 8px 12px; border-bottom: 1px solid #e5e5e5;">Verzugszinsen ({days_overdue} Tage)</td>
            <td style="padding: 8px 12px; text-align: right; border-bottom: 1px solid #e5e5e5;">{betrag(interest_amount)}</td>
        </tr>"""

    notes = dunning.get("notes", "")
    notes_html = f'<p style="margin-top: 20px; font-size: 9px; color: #666;">Anmerkung: {notes}</p>' if notes else ""

    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>{doc_title} {dunning_number}</title>
        <style>
            @page {{ margin: 18mm 15mm 25mm 15mm; }}
            body {{ font-family: Arial, Helvetica, sans-serif; font-size: 10px; color: #333; line-height: 1.4; margin: 0; }}
        </style>
    </head>
    <body>
        <!-- HEADER -->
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

        <!-- Sender line -->
        <div style="font-size: 7px; color: #999; border-bottom: 1px solid #ccc; padding-bottom: 2px; margin-bottom: 8px;">
            {sender_line}
        </div>

        <!-- Customer address -->
        <div style="font-size: 10px; line-height: 1.5; margin-bottom: 20px; min-height: 80px;">
            {customer_name}<br>
            {customer_address}
        </div>

        <!-- Title -->
        <div style="font-size: 16px; font-weight: 700; color: {severity_color}; margin-bottom: 12px; letter-spacing: 1px;">
            {doc_title}
        </div>

        <!-- Metadata -->
        <table style="width: 100%; font-size: 9px; margin-bottom: 16px; border-collapse: collapse;">
            <tr>
                <td style="vertical-align: top; width: 50%; padding-right: 12px;">
                    <table style="border-collapse: collapse; width: 100%;">
                        <tr>
                            <td style="color: #666; padding: 2px 0;">Mahnungs-Nr.</td>
                            <td style="padding: 2px 0 2px 12px; font-weight: 600;">{dunning_number}</td>
                        </tr>
                        <tr>
                            <td style="color: #666; padding: 2px 0;">Datum</td>
                            <td style="padding: 2px 0 2px 12px;">{dunning_date_str}</td>
                        </tr>
                        <tr>
                            <td style="color: #666; padding: 2px 0;">Mahnstufe</td>
                            <td style="padding: 2px 0 2px 12px; font-weight: 600; color: {severity_color};">{doc_title}</td>
                        </tr>
                    </table>
                </td>
                <td style="vertical-align: top; width: 50%;">
                    <table style="border-collapse: collapse; width: 100%;">
                        <tr>
                            <td style="color: #666; padding: 2px 0;">Rechnungs-Nr.</td>
                            <td style="padding: 2px 0 2px 12px; font-weight: 600;">{invoice_number}</td>
                        </tr>
                        <tr>
                            <td style="color: #666; padding: 2px 0;">Rechnungsdatum</td>
                            <td style="padding: 2px 0 2px 12px;">{invoice_date_str}</td>
                        </tr>
                        <tr>
                            <td style="color: #666; padding: 2px 0;">Fällig seit</td>
                            <td style="padding: 2px 0 2px 12px; color: #dc2626; font-weight: 600;">{due_date_str} ({days_overdue} Tage)</td>
                        </tr>
                    </table>
                </td>
            </tr>
        </table>

        <!-- Letter text -->
        <div style="margin: 20px 0; font-size: 10px; line-height: 1.6;">
            <p>Sehr geehrte Damen und Herren,</p>
            <p>{intro_text}</p>
        </div>

        <!-- Costs table -->
        <table style="width: 100%; border-collapse: collapse; margin: 20px 0; font-size: 10px;">
            <thead>
                <tr style="background: #f5f5f5;">
                    <th style="padding: 8px 12px; text-align: left; font-weight: 600; border-bottom: 2px solid {severity_color};">Position</th>
                    <th style="padding: 8px 12px; text-align: right; font-weight: 600; border-bottom: 2px solid {severity_color};">Betrag</th>
                </tr>
            </thead>
            <tbody>
                {costs_rows}
            </tbody>
            <tfoot>
                <tr style="background: #f9f9f9;">
                    <td style="padding: 10px 12px; font-weight: 700; font-size: 11px; border-top: 2px solid {severity_color};">Gesamtforderung</td>
                    <td style="padding: 10px 12px; text-align: right; font-weight: 700; font-size: 11px; border-top: 2px solid {severity_color}; color: {severity_color};">{betrag(total_due)}</td>
                </tr>
            </tfoot>
        </table>

        <!-- Payment info -->
        <div style="margin: 20px 0; font-size: 10px; line-height: 1.6;">
            <p>Bitte überweisen Sie den Gesamtbetrag unter Angabe der Rechnungsnummer <strong>{invoice_number}</strong> auf folgendes Konto:</p>
            <div style="background: #f8f8f8; padding: 12px; border-radius: 4px; margin: 10px 0; font-size: 9px;">
                <strong>{bank_name}</strong><br>
                IBAN: <span style="font-family: monospace; font-weight: 600;">{iban}</span><br>
                BIC: <span style="font-family: monospace;">{bic}</span>
            </div>
        </div>

        {notes_html}

        <div style="margin-top: 30px; font-size: 10px;">
            <p>Mit freundlichen Grüßen</p>
            <p style="margin-top: 20px; font-weight: 600;">{company_name}</p>
        </div>

        <!-- Footer -->
        <div style="position: fixed; bottom: 0; left: 0; right: 0; padding: 8px 15mm; border-top: 1px solid #e0e0e0; font-size: 7px; color: #999;">
            <table style="width: 100%;">
                <tr>
                    <td style="vertical-align: top; width: 30%;">
                        {company_name}<br>{company_street}<br>{company_plz_city}
                    </td>
                    <td style="vertical-align: top; width: 25%;">
                        {'GF: ' + managing_director + '<br>' if managing_director else ''}
                        {commercial_register + ' ' + register_number + '<br>' if commercial_register else ''}
                        {'USt-IdNr.: ' + company_vat if company_vat else ''}
                    </td>
                    <td style="vertical-align: top; width: 25%;">
                        {'Tel.: ' + company_phone + '<br>' if company_phone else ''}
                        {'Fax: ' + company_fax + '<br>' if company_fax else ''}
                        {company_email}
                    </td>
                    <td style="vertical-align: top; width: 20%;">
                        {bank_name}<br>
                        {'IBAN: ' + iban + '<br>' if iban else ''}
                        {'BIC: ' + bic if bic else ''}
                    </td>
                </tr>
            </table>
        </div>
    </body>
    </html>
    """
