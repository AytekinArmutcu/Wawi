"""Credit Note PDF Template - Rechnungskorrektur"""
from services.pdf_security import esc, esc_multiline
from utils.format import betrag


def render(*, base_styles, company_footer, company_header,
           credit_note, customer_name, customer_address, items_html,
           net_total, tax_total, gross_total, credit_note_date, reason):

    original_invoice_number = credit_note.get('original_invoice_number', '') or credit_note.get('original_invoice_id', '')
    settlement_type = credit_note.get('settlement_type', '')
    settlement_label = 'Verrechnung mit Rechnung' if settlement_type == 'verrechnung' else 'Auszahlung an Kunden' if settlement_type == 'auszahlung' else ''

    return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>Rechnungskorrektur {esc(credit_note.get('credit_note_number', ''))}</title>
            <style>{base_styles}</style>
        </head>
        <body>
            <div class="header">
                {company_header}
                <div class="document-info">
                    <div class="document-title" style="color: #059669;">RECHNUNGSKORREKTUR</div>
                    <p><strong>Korrekturnummer:</strong> {esc(credit_note.get('credit_note_number', ''))}</p>
                    <p><strong>Datum:</strong> {credit_note_date.strftime('%d.%m.%Y')}</p>
                    <p><strong>Zu Rechnung:</strong> {original_invoice_number}</p>
                    {f'<p><strong>Verrechnungsart:</strong> {settlement_label}</p>' if settlement_label else ''}
                </div>
            </div>
            
            <div class="address-box" style="border-left-color: #059669; background-color: #f0fdf4;">
                <strong>Empf\u00e4nger:</strong><br>
                {customer_name}<br>
                {customer_address}
            </div>
            
            <p><strong>Grund:</strong> {esc(reason)}</p>
            {f'<p>{esc_multiline(credit_note.get("reason_description", ""))}</p>' if credit_note.get('reason_description') else ''}
            
            <table class="items-table">
                <thead>
                    <tr>
                        <th style="width: 40%; background-color: #059669;">Beschreibung</th>
                        <th style="width: 10%; text-align: center; background-color: #059669;">Menge</th>
                        <th style="width: 15%; text-align: right; background-color: #059669;">Einzelpreis</th>
                        <th style="width: 10%; text-align: right; background-color: #059669;">MwSt.</th>
                        <th style="width: 15%; text-align: right; background-color: #059669;">Betrag</th>
                    </tr>
                </thead>
                <tbody>{items_html}</tbody>
            </table>
            
            <div class="totals">
                <table>
                    <tr><td>Nettobetrag:</td><td style="text-align: right;"><strong>{betrag(net_total)}</strong></td></tr>
                    <tr><td>MwSt.:</td><td style="text-align: right;"><strong>{betrag(tax_total)}</strong></td></tr>
                    <tr class="total-row" style="background-color: #f0fdf4;"><td>Korrekturbetrag:</td><td style="text-align: right;"><strong>{betrag(gross_total)}</strong></td></tr>
                </table>
            </div>
            
            {company_footer}
        </body>
        </html>
        """
