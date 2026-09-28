"""Purchase Order PDF Template - matching sales quote style"""

LANG = {
    "de": {
        "order_nr": "Bestell-Nr.", "date": "Datum", "supplier": "Lieferant",
        "delivery_method": "Lieferart", "delivery_date": "Liefertermin",
        "shipping_date": "Versanddatum", "payment_terms": "Zahlungsfrist",
        "pos": "Pos", "article": "Artikel / Beschreibung", "quantity": "Menge",
        "price_1000": "EK/1000", "total": "Gesamt",
        "net": "Nettobetrag", "vat": "MwSt. (19%)", "gross": "Gesamtbetrag",
        "notes": "Bemerkungen", "director": "Geschäftsführer",
        "default_delivery": "Nach Vereinbarung", "default_payment": "30 Tage netto", "default_method": "Standard",
    },
    "en": {
        "order_nr": "Order No.", "date": "Date", "supplier": "Supplier",
        "delivery_method": "Delivery Method", "delivery_date": "Delivery Date",
        "shipping_date": "Shipping Date", "payment_terms": "Payment Terms",
        "pos": "Pos", "article": "Article / Description", "quantity": "Qty",
        "price_1000": "Price/1000", "total": "Total",
        "net": "Net amount", "vat": "VAT (19%)", "gross": "Total amount",
        "notes": "Notes", "director": "Managing Director",
        "default_delivery": "To be agreed", "default_payment": "30 days net", "default_method": "Standard",
    },
    "tr": {
        "order_nr": "Sipariş No", "date": "Tarih", "supplier": "Tedarikçi",
        "delivery_method": "Teslimat Şekli", "delivery_date": "Teslimat Tarihi",
        "shipping_date": "Sevk Tarihi", "payment_terms": "Ödeme Koşulları",
        "pos": "Pos", "article": "Ürün / Açıklama", "quantity": "Miktar",
        "price_1000": "Fiyat/1000", "total": "Toplam",
        "net": "Net tutar", "vat": "KDV (%19)", "gross": "Genel toplam",
        "notes": "Notlar", "director": "Genel Müdür",
        "default_delivery": "Anlaşmaya bağlı", "default_payment": "30 gün net", "default_method": "Standart",
    },
}


from services.pdf_security import esc, esc_deep, esc_multiline
from utils.format import betrag

def render(*, company_info, order, supplier_name, supplier_address, supplier_contact,
           items_html, net_total, tax_total, gross_total, order_date,
           delivery_date, shipping_date, payment_terms, delivery_method, language="de",
           laufzettel_hinweise=(), primary="#86154B"):
    order = esc_deep(order)
    t = LANG.get(language, LANG["de"])

    # Hinweise aus dem Laufzettel (CLAUDE.md 5.13). Sie stehen **vor** den
    # Bemerkungen der Bestellung, im selben Kasten: fuer den Lieferanten ist
    # beides dasselbe — was er beim Fertigen beachten muss. Abgeleitet und
    # nicht gespeichert, deshalb kommen sie als Parameter und nicht aus `order`.
    hinweis_zeilen = [esc(h) for h in (laufzettel_hinweise or []) if h]
    notiz_text = "<br>".join(hinweis_zeilen)
    eigene_notiz = order.get("notes", "")
    if eigene_notiz:
        notiz_text = f"{notiz_text}<br>{eigene_notiz}" if notiz_text else eigene_notiz
    ci = company_info

    company_name = ci.get('company_name') or ci.get('name', '')
    company_street = ci.get('street') or ci.get('address', '')
    company_plz_city = f"{ci.get('postal_code', '')} {ci.get('city', '')}".strip()
    company_email = ci.get('email', '')
    company_phone = ci.get('phone', '')

    # Logo
    logo = ci.get('logo_data') or ci.get('logo_url') or ''
    logo_html = f'<img src="{logo}" style="max-height: 50px; max-width: 150px; object-fit: contain;" />' if logo else f'<div style="font-size: 18px; font-weight: bold; color: {primary};">{company_name}</div>'

    # Footer
    footer_parts = [f"<strong>{ci.get('name', company_name)}</strong>"]
    addr = f"{company_street}, {company_plz_city}".strip().strip(',')
    if addr: footer_parts.append(addr)
    if company_phone: footer_parts.append(f"Tel: {company_phone}")
    if company_email: footer_parts.append(company_email)
    row1 = " | ".join(footer_parts)
    legal_parts = []
    if ci.get('managing_director'): legal_parts.append(f"{t['director']}: {ci['managing_director']}")
    if ci.get('commercial_register'):
        reg = ci['commercial_register']
        if ci.get('commercial_register_number'): reg += f" {ci['commercial_register_number']}"
        legal_parts.append(reg)
    if ci.get('tax_number'): legal_parts.append(f"USt-IdNr.: {ci['tax_number']}")
    row2 = " | ".join(legal_parts) if legal_parts else ""
    bank_parts = []
    if ci.get('bank_name'): bank_parts.append(ci['bank_name'])
    if ci.get('iban'): bank_parts.append(f"IBAN: {ci['iban']}")
    if ci.get('bic'): bank_parts.append(f"BIC: {ci['bic']}")
    row3 = " | ".join(bank_parts) if bank_parts else ""

    return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>{order.get('order_number', '')}</title>
            <style>
                @page {{ size: A4; margin: 18mm 20mm 22mm 20mm; }}
                body {{ font-family: 'Segoe UI', Arial, sans-serif; font-size: 10px; line-height: 1.5; color: #374151; margin: 0; padding: 0; }}
            </style>
        </head>
        <body>
            <!-- Logo -->
            <table style="width: 100%; margin-bottom: 10px;">
                <tr>
                    <td style="width: 60%;"></td>
                    <td style="width: 40%; text-align: right; vertical-align: top;">{logo_html}</td>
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
                        <div style="font-size: 8px; color: #9ca3af; margin-bottom: 4px;">{t['supplier']}</div>
                        <div style="font-weight: 600; font-size: 12px; color: #1f2937;">{supplier_name}</div>
                        <div style="color: #6b7280; font-size: 10px; margin-top: 4px; line-height: 1.6;">{supplier_address}</div>
                        {f'<div style="color: #6b7280; font-size: 10px;">{supplier_contact}</div>' if supplier_contact else ''}
                    </td>
                    <td style="width: 45%; vertical-align: top; padding-top: 8px;">
                        <table style="margin-left: auto; font-size: 9px; border-collapse: collapse;">
                            <tr><td style="color: #6b7280; padding: 3px 12px 3px 0;">{t['order_nr']}:</td><td style="font-weight: 600; padding: 3px 0;">{order.get('order_number', '')}</td></tr>
                            <tr><td style="color: #6b7280; padding: 3px 12px 3px 0;">{t['date']}:</td><td style="font-weight: 600; padding: 3px 0;">{order_date.strftime('%d.%m.%Y')}</td></tr>
                            <tr><td style="color: #6b7280; padding: 3px 12px 3px 0;">{t['delivery_method']}:</td><td style="padding: 3px 0;">{delivery_method or t['default_method']}</td></tr>
                            <tr><td style="color: #6b7280; padding: 3px 12px 3px 0;">{t['delivery_date']}:</td><td style="padding: 3px 0;">{delivery_date or t['default_delivery']}</td></tr>
                            <tr><td style="color: #6b7280; padding: 3px 12px 3px 0;">{t['shipping_date']}:</td><td style="padding: 3px 0;">{shipping_date or '-'}</td></tr>
                            <tr><td style="color: #6b7280; padding: 3px 12px 3px 0;">{t['payment_terms']}:</td><td style="padding: 3px 0;">{payment_terms or t['default_payment']}</td></tr>
                        </table>
                    </td>
                </tr>
            </table>

            <!-- Items -->
            <table style="width: 100%; border-collapse: collapse; margin-bottom: 25px;">
                <thead>
                    <tr style="background: {primary}; color: white;">
                        <th style="padding: 10px 8px; text-align: left; font-size: 9px; font-weight: 600; width: 5%;">{t['pos']}</th>
                        <th style="padding: 10px 8px; text-align: left; font-size: 9px; font-weight: 600; width: 50%;">{t['article']}</th>
                        <th style="padding: 10px 8px; text-align: right; font-size: 9px; font-weight: 600; width: 15%;">{t['quantity']}</th>
                        <th style="padding: 10px 8px; text-align: right; font-size: 9px; font-weight: 600; width: 15%;">{t['price_1000']}</th>
                        <th style="padding: 10px 8px; text-align: right; font-size: 9px; font-weight: 600; width: 15%;">{t['total']}</th>
                    </tr>
                </thead>
                <tbody>{items_html}</tbody>
            </table>

            <!-- Totals -->
            <table style="margin-left: auto; font-size: 10px;">
                <tr><td style="padding: 5px 20px; color: #6b7280;">{t['net']}:</td><td style="padding: 5px 0; text-align: right;">{betrag(net_total, language)}</td></tr>
                <tr><td style="padding: 5px 20px; color: #6b7280;">{t['vat']}:</td><td style="padding: 5px 0; text-align: right;">{betrag(tax_total, language)}</td></tr>
                <tr style="border-top: 2px solid {primary};">
                    <td style="padding: 10px 20px; font-weight: 700; font-size: 12px;">{t['gross']}:</td>
                    <td style="padding: 10px 0; text-align: right; font-weight: 700; font-size: 12px; color: {primary};">{betrag(gross_total, language)}</td>
                </tr>
            </table>

            {f'<div style="margin-top: 25px; padding: 12px; background: #f9fafb; border-left: 3px solid {primary}; font-size: 9px; line-height: 1.6;"><strong>{t["notes"]}:</strong><br>{notiz_text}</div>' if notiz_text else ''}

            <!-- Footer -->
            <div style="position: fixed; bottom: 0; left: 0; right: 0; font-size: 6.5px; color: #6b7280; border-top: 1px solid #d1d5db; padding: 6px 20mm 0 20mm; line-height: 1.6;">
                <div style="text-align: center;">{row1}</div>
                {f'<div style="text-align: center;">{row2}</div>' if row2 else ''}
                {f'<div style="text-align: center;">{row3}</div>' if row3 else ''}
            </div>
        </body>
        </html>
        """
