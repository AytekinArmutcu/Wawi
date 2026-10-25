"""Bestell-PDF (CLAUDE.md 5.5g) - im Aufbau wie Lieferschein, Gutschrift und
Storno.

Logo rechts oben (Running Element, auf jeder Seite), links die
unterstrichene Absenderzeile und darunter die Anschrift des Lieferanten mit
Land und Ansprechpartner, rechts daneben der Kopfblock wie im Angebot
(`kopfblock.py`: Bearbeiter, Bestell-Nr., Bestelldatum, Telefon, Fax,
E-Mail). Dann "BESTELLUNG" mit drei umrandeten Kaesten (`kaesten.py`):
Kundennummer beim Lieferanten und Projekt, Liefertermin und Versanddatum,
Lieferart und Zahlungsfrist - Nummer und Datum stehen nur im Kopfblock. Danach die Positionstabelle (Kopf je
Seite), die Summen, die Bemerkungen und die Fusszeile (je Seite).

**Immer in der Sprache des Lieferanten** (`supplier.language`) - beim
Abruf und im Mailanhang gleich. Alle Beschriftungen stehen hier in ``LANG``.

Alle Werte kommen escaped bzw. als fertiges HTML aus
`PDFService.generate_purchase_order_html`; hier wird nur zusammengesetzt.
"""
from .artikelnummer import ARTIKELNUMMER_CSS
from .kaesten import KAESTEN_CSS, kasten
from .kopfblock import anschriften, kopfblock_css

LANG = {
    "de": {
        "title": "BESTELLUNG",
        "kopf": {"bearbeiter": "Bearbeiter:", "nummer": "Bestell-Nr.:", "datum": "Bestelldatum:",
                 "tel": "Tel.:", "fax": "Fax:", "email": "E-Mail:"},
        "customer_nr": "Unsere Kundennummer", "project_nr": "Projekt-Nr.",
        "delivery_date": "Liefertermin", "shipping_date": "Versanddatum",
        "delivery_method": "Lieferart", "payment_terms": "Zahlungsfrist",
        "contact": "Ansprechpartner",
        "pos": "Pos.", "quantity": "Menge",
        "article": "Artikelbezeichnung", "price_1000": "Preis/1.000", "total": "Gesamtpreis",
        "net": "Nettobetrag", "vat": "MwSt. ({satz}%)", "tax_free": "steuerfrei",
        "gross": "Gesamtbetrag",
        "notes": "Bemerkungen",
        "director": "Geschäftsführer", "tel": "Tel", "vat_id": "USt-IdNr.",
        "default_delivery": "Nach Vereinbarung", "default_payment": "30 Tage netto",
        "default_method": "Standard", "days_net": "{tage} Tage netto",
    },
    "en": {
        "title": "PURCHASE ORDER",
        "kopf": {"bearbeiter": "Handled by:", "nummer": "Order No.:", "datum": "Order date:",
                 "tel": "Phone:", "fax": "Fax:", "email": "Email:"},
        "customer_nr": "Our customer no.", "project_nr": "Project No.",
        "delivery_date": "Delivery Date", "shipping_date": "Shipping Date",
        "delivery_method": "Delivery Method", "payment_terms": "Payment Terms",
        "contact": "Contact",
        "pos": "Pos.", "quantity": "Qty",
        "article": "Article / Description", "price_1000": "Price/1,000", "total": "Total",
        "net": "Net amount", "vat": "VAT ({satz}%)", "tax_free": "VAT exempt",
        "gross": "Total amount",
        "notes": "Notes",
        "director": "Managing Director", "tel": "Phone", "vat_id": "VAT ID",
        "default_delivery": "To be agreed", "default_payment": "30 days net",
        "default_method": "Standard", "days_net": "{tage} days net",
    },
    "tr": {
        "title": "SİPARİŞ",
        "kopf": {"bearbeiter": "İlgili:", "nummer": "Sipariş No:", "datum": "Sipariş tarihi:",
                 "tel": "Tel.:", "fax": "Faks:", "email": "E-posta:"},
        "customer_nr": "Müşteri No", "project_nr": "Proje No",
        "delivery_date": "Teslimat Tarihi", "shipping_date": "Sevk Tarihi",
        "delivery_method": "Teslimat Şekli", "payment_terms": "Ödeme Koşulları",
        "contact": "İlgili kişi",
        "pos": "Pos.", "quantity": "Miktar",
        "article": "Ürün / Açıklama", "price_1000": "Fiyat/1.000", "total": "Toplam",
        "net": "Net tutar", "vat": "KDV (%{satz})", "tax_free": "KDV'den muaf",
        "gross": "Genel toplam",
        "notes": "Notlar",
        "director": "Genel Müdür", "tel": "Tel", "vat_id": "KDV No",
        "default_delivery": "Anlaşmaya bağlı", "default_payment": "30 gün net",
        "default_method": "Standart", "days_net": "{tage} gün net",
    },
}

#: Beschriftung der RPT-Zeile - in allen Sprachen gleich (CLAUDE.md 5.5g).
RPT = "RPT"


def texte(sprache: str) -> dict:
    """Die Beschriftungen einer Sprache, Rueckfall Deutsch."""
    return LANG.get(sprache) or LANG["de"]


def fusszeile(ci: dict, t: dict) -> str:
    """Die drei Fusszeilen wie bisher (Firma und Kontakt; Geschaeftsfuehrer,
    Register, USt-IdNr.; Bank), Beschriftungen in der Belegsprache. Die Werte
    sind schon escaped (`PDFService.set_company_info`)."""
    ci = ci or {}
    teile = [f"<strong>{ci.get('name') or ci.get('company_name', '')}</strong>"]
    strasse = ci.get("street") or ci.get("address") or ""
    ort = f"{ci.get('postal_code', '')} {ci.get('city', '')}".strip()
    adresse = f"{strasse}, {ort}".strip().strip(",").strip()
    if adresse:
        teile.append(adresse)
    if ci.get("phone"):
        teile.append(f"{t['tel']}: {ci['phone']}")
    if ci.get("email"):
        teile.append(ci["email"])
    zeile1 = " | ".join(teile)

    recht = []
    if ci.get("managing_director"):
        recht.append(f"{t['director']}: {ci['managing_director']}")
    if ci.get("commercial_register"):
        register = ci["commercial_register"]
        if ci.get("commercial_register_number"):
            register += f" {ci['commercial_register_number']}"
        recht.append(register)
    if ci.get("tax_number"):
        recht.append(f"{t['vat_id']}: {ci['tax_number']}")
    zeile2 = " | ".join(recht)

    bank = []
    if ci.get("bank_name"):
        bank.append(ci["bank_name"])
    if ci.get("iban"):
        bank.append(f"IBAN: {ci['iban']}")
    if ci.get("bic"):
        bank.append(f"BIC: {ci['bic']}")
    zeile3 = " | ".join(bank)
    return "".join(f"<div>{z}</div>" for z in (zeile1, zeile2, zeile3) if z)


def render(*, sprache, nummer, kopf, absenderzeile, empfaenger_html, logo_html,
           items_html, net_total, vat_label, tax_total, gross_total, steuerfrei,
           bemerkungen_html, company_info, primary):
    """HTML der Bestellung.

    ``kopf``: escaped Werte - fuer den Kopfblock ``bearbeiter``, ``datum``,
    ``tel``, ``fax``, ``email`` (`kopfblock.kopfwerte`), fuer die Kaesten
    ``kundennummer``, ``projekt``, ``liefertermin``, ``versanddatum``,
    ``lieferart``, ``zahlungsfrist``.
    Betraege (``net_total`` ...) kommen fertig formatiert. ``steuerfrei``
    fuegt unter der MwSt die Zeile "steuerfrei" an.
    """
    t = texte(sprache)
    kopfblock = anschriften(empfaenger_html, beschriftungen=t["kopf"], nummer=nummer,
                            datum=kopf.get("datum", ""), kopf=kopf)
    # Nummer und Datum stehen nur im Kopfblock (Entscheidung des Betreibers,
    # keine Dopplung); die drei Kaesten: Kunde/Projekt, Termine, Konditionen.
    kasten1 = kasten([(t["customer_nr"], kopf.get("kundennummer", "")),
                      (t["project_nr"], kopf.get("projekt", ""))])
    kasten2 = kasten([(t["delivery_date"], kopf.get("liefertermin", "")),
                      (t["shipping_date"], kopf.get("versanddatum", ""))])
    kasten3 = kasten([(t["delivery_method"], kopf.get("lieferart", "")),
                      (t["payment_terms"], kopf.get("zahlungsfrist", ""))])
    steuerfrei_zeile = (f'<tr><td class="steuerfrei" colspan="2">{t["tax_free"]}</td></tr>'
                        if steuerfrei else "")
    bemerkungen = (f'<div class="bemerkungen"><div class="bl">{t["notes"]}:</div>'
                   f'<div>{bemerkungen_html}</div></div>' if bemerkungen_html else "")
    fuss = fusszeile(company_info, t)

    return f"""
        <!DOCTYPE html>
        <html lang="{sprache}">
        <head>
            <meta charset="UTF-8">
            <title>{t['title']} {nummer}</title>
            <style>
                @page {{
                    size: A4;
                    margin: 36mm 15mm 30mm 15mm;
                    @top-right {{ content: element(kopf); vertical-align: middle; }}
                    @bottom-left {{ content: element(fuss); vertical-align: top; width: 100%; }}
                }}
                body {{ font-family: Arial, Helvetica, sans-serif; font-size: 10px; line-height: 1.4; color: #111827; margin: 0; padding: 0; }}
                .kopf {{ position: running(kopf); text-align: right; }}
                .fuss {{ position: running(fuss); width: 100%; padding-top: 6px; border-top: 2px solid {primary}; font-size: 6.5px; color: #555; line-height: 1.6; text-align: center; }}
                .absender {{ font-size: 7px; text-decoration: underline; margin-bottom: 4px; }}
                .absender .firma {{ color: {primary}; font-weight: 700; }}
                {kopfblock_css(primary)}
                h1 {{ font-size: 20px; font-weight: 700; margin: 36px 0 6px 0; letter-spacing: 0.3px; }}
                {KAESTEN_CSS}
                .positionen {{ width: 100%; border-collapse: collapse; margin-top: 30px; }}
                .positionen th {{ text-align: left; font-size: 11px; font-weight: 700; padding: 0 4px 2px 4px; border-bottom: 1.5px solid #111827; }}
                .positionen td {{ padding: 6px 4px 2px 4px; vertical-align: top; font-size: 10px; }}
                .positionen tr {{ page-break-inside: avoid; }}
                .positionen tfoot td {{ border-top: 1.5px solid #111827; padding: 0; }}
                .positionen .r {{ text-align: right; white-space: nowrap; }}
                {ARTIKELNUMMER_CSS}
                .abstand {{ margin-top: 8px; }}
                .ende {{ margin-top: 12px; page-break-inside: avoid; }}
                .summen-rahmen {{ width: 100%; border-collapse: collapse; }}
                .summen {{ width: 100%; border-collapse: collapse; font-size: 11px; }}
                .summen td {{ padding: 1px 0; }}
                .summen .r {{ text-align: right; white-space: nowrap; }}
                .summen .steuerfrei {{ font-size: 8.5px; color: #444; }}
                .summen .endbetrag td {{ font-weight: 700; padding-top: 6px; padding-bottom: 3px; border-top: 1px solid #111827; border-bottom: 3px double #111827; }}
                .bemerkungen {{ margin-top: 18px; font-size: 10px; page-break-inside: avoid; }}
                .bemerkungen .bl {{ font-size: 8.5px; font-weight: 700; margin-bottom: 2px; }}
            </style>
        </head>
        <body>
            <div class="kopf">{logo_html}</div>
            <div class="fuss">{fuss}</div>

            <div class="absender">{absenderzeile}</div>
            {kopfblock}

            <h1>{t['title']}</h1>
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
                        <th style="width: 6%;">{t['pos']}</th>
                        <th class="r" style="width: 11%;">{t['quantity']}</th>
                        <th style="width: 55%;">{t['article']}</th>
                        <th class="r" style="width: 14%;">{t['price_1000']}</th>
                        <th class="r" style="width: 14%;">{t['total']}</th>
                    </tr>
                </thead>
                <tbody>{items_html}</tbody>
                <tfoot><tr><td colspan="5"></td></tr></tfoot>
            </table>

            <div class="ende">
                <table class="summen-rahmen">
                    <tr>
                        <td style="width: 55%;"></td>
                        <td>
                            <table class="summen">
                                <tr><td>{t['net']}</td><td class="r">{net_total}</td></tr>
                                <tr><td>{vat_label}</td><td class="r">{tax_total}</td></tr>
                                {steuerfrei_zeile}
                                <tr class="endbetrag"><td>{t['gross']}</td><td class="r">{gross_total}</td></tr>
                            </table>
                        </td>
                    </tr>
                </table>
            </div>
            {bemerkungen}
        </body>
        </html>
        """
