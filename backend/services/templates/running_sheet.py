"""Running Sheet PDF Template"""


from services.pdf_security import esc, esc_deep, esc_multiline

def render(*, company_info, sheet, articles_html, sheet_date, sheet_number):
    # Der Laufzettel setzt seine Werte an rund zwanzig Stellen direkt ein
    # (AUDIT.md #5). `articles_html` kommt fertig und bleibt unberuehrt.
    sheet = esc_deep(sheet)
    primary_color = "#86154B"
    return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>Laufzettel {sheet_number}</title>
            <style>
                @page {{ size: A4 landscape; margin: 8mm; }}
                body {{ font-family: Arial, sans-serif; font-size: 8pt; margin: 0; padding: 0; color: #1f2937; }}
                .header {{ display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 8px; padding-bottom: 6px; border-bottom: 2px solid {primary_color}; }}
                .company-info {{ }}
                .company-name {{ color: {primary_color}; font-size: 12pt; font-weight: bold; margin: 0; }}
                .company-details {{ color: #6b7280; font-size: 7pt; }}
                .document-badge {{ text-align: right; }}
                .document-title {{ background: {primary_color}; color: white; font-size: 12pt; font-weight: bold; padding: 5px 15px; display: inline-block; }}
                .document-number {{ font-size: 10pt; font-weight: bold; color: {primary_color}; margin-top: 3px; }}
                .document-date {{ color: #6b7280; font-size: 8pt; }}
                .main-content {{ display: flex; gap: 8px; }}
                .column {{ flex: 1; }}
                .section {{ border: 1px solid #d1d5db; border-radius: 4px; padding: 6px 8px; margin-bottom: 6px; }}
                .section-gray {{ background: #f9fafb; }}
                .section-light {{ background: #f0f9ff; }}
                .section-title {{ font-weight: bold; font-size: 7pt; color: {primary_color}; text-transform: uppercase; margin-bottom: 5px; padding-bottom: 3px; border-bottom: 1px solid {primary_color}; }}
                .field-row {{ display: flex; margin-bottom: 3px; }}
                .field-label {{ width: 70px; font-size: 7pt; color: #6b7280; }}
                .field-value {{ flex: 1; font-size: 8pt; font-weight: 500; border-bottom: 1px dotted #d1d5db; min-height: 12px; }}
                .bottom-section {{ display: flex; gap: 8px; margin-top: 8px; }}
                .articles-box {{ flex: 2; }}
                .misc-box {{ flex: 1; }}
                .articles-table {{ width: 100%; border-collapse: collapse; font-size: 8pt; }}
                .articles-table th {{ background: {primary_color}; color: white; padding: 4px 6px; text-align: left; font-size: 7pt; text-transform: uppercase; }}
                .articles-table th:nth-child(4), .articles-table th:nth-child(5) {{ text-align: right; }}
                .footer {{ margin-top: 8px; padding-top: 5px; border-top: 1px solid #e5e7eb; text-align: center; color: #6b7280; font-size: 6pt; }}
            </style>
        </head>
        <body>
            <div class="header">
                <div class="company-info">
                    <div class="company-name">{company_info['name']}</div>
                    <div class="company-details">
                        {company_info.get('street', '')} | {company_info.get('postal_code', '')} {company_info.get('city', '')} | 
                        {f"Tel: {company_info['phone']} | " if company_info.get('phone') else ''}{company_info.get('email', '')}
                    </div>
                </div>
                <div class="document-badge">
                    <div class="document-title">LAUFZETTEL</div>
                    <div class="document-number">{sheet_number}</div>
                    <div class="document-date">{sheet_date.strftime('%d.%m.%Y')}</div>
                </div>
            </div>
            
            <div class="main-content">
                <div class="column">
                    <div class="section section-gray">
                        <div class="section-title">Kunde</div>
                        <div class="field-row"><span class="field-label">Kunde:</span><span class="field-value">{sheet.get('customer_name', '')}</span></div>
                        <div class="field-row"><span class="field-label">Land:</span><span class="field-value">{sheet.get('country', '')}</span></div>
                        <div class="field-row"><span class="field-label">Kontakt:</span><span class="field-value">{sheet.get('contact_person', '')}</span></div>
                        <div class="field-row"><span class="field-label">Kunden-Nr.:</span><span class="field-value">{sheet.get('customer_number', '')}</span></div>
                        <div class="field-row"><span class="field-label">Referenz:</span><span class="field-value">{sheet.get('customer_reference', '')}</span></div>
                    </div>
                </div>
                <div class="column">
                    <div class="section section-gray">
                        <div class="section-title">Versand & Lager</div>
                        <div class="field-row"><span class="field-label">Lieferadr.:</span><span class="field-value">{sheet.get('delivery_address', '')}</span></div>
                        <div class="field-row"><span class="field-label">Land:</span><span class="field-value">{sheet.get('delivery_country', '')}</span></div>
                        <div class="field-row"><span class="field-label">Etiketten:</span><span class="field-value">{sheet.get('labels', '')}</span></div>
                        <div class="field-row"><span class="field-label">Versand:</span><span class="field-value">{sheet.get('shipping_conditions', '')}</span></div>
                        <div class="field-row"><span class="field-label">Lieferbed.:</span><span class="field-value">{sheet.get('delivery_terms', '')}</span></div>
                        <div class="field-row"><span class="field-label">Anlieferzeiten:</span><span class="field-value">{sheet.get('delivery_time', '')}</span></div>
                        <div class="field-row"><span class="field-label">KW-Wunsch:</span><span class="field-value">{sheet.get('calendar_week_request', '')}</span></div>
                        <div class="field-row"><span class="field-label">Muster:</span><span class="field-value">{sheet.get('sample_enol', '')}</span></div>
                    </div>
                </div>
                <div class="column">
                    <div class="section section-light">
                        <div class="section-title">Druck</div>
                        <div class="field-row"><span class="field-label">Freigabe:</span><span class="field-value">{sheet.get('print_approval', '')}</span></div>
                    </div>
                    <div class="section section-light">
                        <div class="section-title">Faktura</div>
                        <div class="field-row"><span class="field-label">AB Mail:</span><span class="field-value">{sheet.get('order_confirmation_email', '')}</span></div>
                        <div class="field-row"><span class="field-label">RG Mail:</span><span class="field-value">{sheet.get('invoice_email', '')}</span></div>
                    </div>
                </div>
                <div class="column">
                    <div class="section section-gray" style="height: calc(100% - 12px);">
                        <div class="section-title">Zahlungsbedingungen</div>
                        <div style="font-size: 8pt; min-height: 60px;">{sheet.get('payment_terms', '')}</div>
                    </div>
                </div>
            </div>
            
            <div class="bottom-section">
                <div class="articles-box">
                    <div class="section">
                        <div class="section-title">Artikel</div>
                        <table class="articles-table">
                            <thead>
                                <tr>
                                    <th style="width: 30%;">Artikelname</th>
                                    <th style="width: 25%;">Info</th>
                                    <th style="width: 20%;">Material</th>
                                    <th style="width: 12%; text-align: right;">Menge</th>
                                    <th style="width: 13%; text-align: right;">Preis/1000</th>
                                </tr>
                            </thead>
                            <tbody>{articles_html}</tbody>
                        </table>
                    </div>
                </div>
                <div class="misc-box">
                    <div class="section section-gray" style="height: calc(100% - 12px);">
                        <div class="section-title">Sonstiges</div>
                        <div style="font-size: 8pt; min-height: 40px;">{sheet.get('miscellaneous', '') or sheet.get('notes', '')}</div>
                    </div>
                </div>
            </div>
            
            <div class="footer">
                <strong>{company_info['name']}</strong> | 
                {company_info.get('street', '')} | {company_info.get('postal_code', '')} {company_info.get('city', '')}
                {f" | USt-IdNr.: {company_info['tax_number']}" if company_info.get('tax_number') else ''}
            </div>
        </body>
        </html>
        """
