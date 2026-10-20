"""Lieferschein-PDF (CLAUDE.md 5.15) - Aufbau nach dem Muster der Betreiberin.

Logo rechts oben, links die unterstrichene Absenderzeile und darunter der
Empfaenger, dann "LIEFERSCHEIN" mit drei umrandeten Kaesten (Beleg,
Bestellung, Kunde), die Positionstabelle mit einem leeren "OK"-Kaestchen je
Zeile, der Eigentumsvorbehalt, Foliengewicht und Versandeinheiten.
**Keine Preise** - der Lieferschein geht mit der Ware.

Alle Werte kommen escaped bzw. als fertiges HTML aus
`PDFService.generate_delivery_note_html`; hier wird nur zusammengesetzt.
"""

T = {
    "title": "LIEFERSCHEIN",
    "nummer": "Lieferschein-Nr.", "datum": "Lieferschein-Datum",
    "bestellt_von": "Bestellt von", "bestellt_am": "Bestellt am", "referenz": "Referenz",
    "kunden_nr": "Kunden-Nr", "ust_nr": "Ust-Nr",
    "pos": "Pos.", "menge": "Menge", "artnr": "Art.-Nr.", "bezeichnung": "Artikelbezeichnung",
    "eigentum": "Sämtliche Ware bleibt bis zur vollständigen Bezahlung unser Eigentum.",
    "foliengewicht": "Foliengewicht:", "versandeinheiten": "Versandeinheiten:",
    "bemerkung": "Bemerkung:",
    "tel": "Tel", "fax": "Fax", "director": "Geschäftsführer",
}


def _kasten(zeilen) -> str:
    """Ein umrandeter Kasten: je Zeile Beschriftung, Doppelpunkt, Wert.
    Leere Werte bleiben leer, die Zeile bleibt stehen."""
    rows = "".join(
        f'<tr><td class="kl">{label}</td><td class="kd">:</td><td class="kw">{wert}</td></tr>'
        for label, wert in zeilen
    )
    return f'<table class="kasten-innen">{rows}</table>'


def _fusszeile(ci: dict) -> tuple:
    """Die drei Fusszeilen wie auf AB und Angebot (`order_confirmation.py`)."""
    footer_parts = [f"<strong>{ci.get('name', '')}</strong>"] if ci.get("name") else []
    addr = f"{ci.get('street', '')}, {ci.get('postal_code', '')} {ci.get('city', '')}".strip().strip(",").strip()
    if addr:
        footer_parts.append(addr)
    if ci.get("phone"):
        footer_parts.append(f"{T['tel']}: {ci['phone']}")
    if ci.get("fax"):
        footer_parts.append(f"{T['fax']}: {ci['fax']}")
    if ci.get("email"):
        footer_parts.append(ci["email"])
    row1 = " | ".join(footer_parts)

    legal_parts = []
    if ci.get("managing_director"):
        legal_parts.append(f"{T['director']}: {ci['managing_director']}")
    if ci.get("commercial_register"):
        reg = ci["commercial_register"]
        if ci.get("commercial_register_number"):
            reg += f" {ci['commercial_register_number']}"
        legal_parts.append(reg)
    if ci.get("tax_number"):
        legal_parts.append(f"USt-IdNr.: {ci['tax_number']}")
    row2 = " | ".join(legal_parts)

    bank_parts = []
    if ci.get("bank_name"):
        bank_parts.append(ci["bank_name"])
    if ci.get("iban"):
        bank_parts.append(f"IBAN: {ci['iban']}")
    if ci.get("bic"):
        bank_parts.append(f"BIC: {ci['bic']}")
    row3 = " | ".join(bank_parts)
    return row1, row2, row3


def render(*, nummer, datum, kopf, absenderzeile, empfaenger_html, items_html,
           foliengewicht, versandeinheiten, bemerkung_html, logo_html,
           company_info, anonym, primary):
    """HTML des Lieferscheins.

    ``kopf``: escaped Werte ``kunden_nr``, ``ust_nr``, ``bestellt_von``,
    ``bestellt_am``, ``referenz``. ``anonym``: ohne Logo und ohne
    Firmen-Fusszeile - der Lieferschein geht dann im Namen eines anderen an
    den Endkunden, unser Haus darf darauf nicht stehen.
    """
    fuss = ""
    if not anonym:
        row1, row2, row3 = _fusszeile(company_info or {})
        zeilen = "".join(f'<div>{r}</div>' for r in (row1, row2, row3) if r)
        if zeilen:
            fuss = f'<div class="fuss">{zeilen}</div>'

    logo = logo_html if not anonym else ""

    kasten1 = _kasten([(T["nummer"], nummer), (T["datum"], datum)])
    kasten2 = _kasten([(T["bestellt_von"], kopf.get("bestellt_von", "")),
                       (T["bestellt_am"], kopf.get("bestellt_am", "")),
                       (T["referenz"], kopf.get("referenz", ""))])
    kasten3 = _kasten([(T["kunden_nr"], kopf.get("kunden_nr", "")),
                       (T["ust_nr"], kopf.get("ust_nr", ""))])

    bemerkung = (
        f'<tr><td class="sl">{T["bemerkung"]}</td><td class="sw">{bemerkung_html}</td></tr>'
        if bemerkung_html else ""
    )

    return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>{T['title']} {nummer}</title>
            <style>
                @page {{ size: A4; margin: 18mm 20mm 22mm 20mm; }}
                body {{ font-family: Arial, 'Segoe UI', sans-serif; font-size: 11px; line-height: 1.35; color: #111827; margin: 0; padding: 0; }}
                .logo {{ text-align: right; height: 60px; }}
                .absender {{ font-size: 7px; text-decoration: underline; margin-top: 18px; margin-bottom: 4px; }}
                .absender .firma {{ color: {primary}; font-weight: 700; }}
                .empfaenger {{ font-size: 12px; line-height: 1.5; min-height: 80px; }}
                h1 {{ font-size: 20px; font-weight: 700; margin: 40px 0 6px 0; letter-spacing: 0.3px; }}
                .kaesten {{ width: 100%; border-collapse: separate; border-spacing: 6px 0; margin-left: -6px; }}
                .kasten {{ border: 1px solid #111827; padding: 6px 8px; vertical-align: top; height: 52px; width: 33.3%; }}
                .kasten-innen {{ border-collapse: collapse; }}
                .kasten-innen td {{ padding: 0 2px; vertical-align: top; }}
                .kl {{ font-size: 8.5px; font-weight: 700; white-space: nowrap; padding-right: 6px !important; }}
                .kd {{ font-size: 10px; }}
                .kw {{ font-size: 11px; }}
                .positionen {{ width: 100%; border-collapse: collapse; margin-top: 34px; }}
                .positionen th {{ text-align: left; font-size: 11.5px; font-weight: 700; padding: 0 4px 2px 4px; border-bottom: 1.5px solid #111827; }}
                .positionen td {{ padding: 8px 4px 2px 4px; vertical-align: top; }}
                .positionen tr {{ page-break-inside: avoid; }}
                .positionen tfoot td {{ border-top: 1.5px solid #111827; padding: 0; }}
                .artnr {{ font-size: 8.5px; word-break: break-all; }}
                .abstand {{ margin-top: 11px; }}
                .ok {{ text-align: right; white-space: nowrap; font-size: 8.5px; }}
                .kaestchen {{ display: inline-block; width: 13px; height: 13px; border: 1px solid #111827; vertical-align: middle; margin-left: 3px; }}
                .eigentum {{ font-size: 8.5px; margin-top: 6px; }}
                .summen {{ margin-top: 32px; border-collapse: collapse; }}
                .summen td {{ padding: 2px 0; vertical-align: top; }}
                .sl {{ font-size: 8.5px; font-weight: 700; width: 120px; }}
                .sw {{ font-size: 11px; }}
                .fuss {{ position: fixed; bottom: 0; left: 0; right: 0; font-size: 6.5px; color: #6b7280; border-top: 1px solid #d1d5db; padding-top: 6px; line-height: 1.6; text-align: center; }}
            </style>
        </head>
        <body>
            <div class="logo">{logo}</div>

            <div class="absender">{absenderzeile}</div>
            <div class="empfaenger">{empfaenger_html}</div>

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
                        <th style="width: 7%;">{T['pos']}</th>
                        <th style="width: 11%;">{T['menge']}</th>
                        <th style="width: 15%;">{T['artnr']}</th>
                        <th style="width: 57%;">{T['bezeichnung']}</th>
                        <th style="width: 10%;"></th>
                    </tr>
                </thead>
                <tbody>{items_html}</tbody>
                <tfoot><tr><td colspan="5"></td></tr></tfoot>
            </table>
            <div class="eigentum">{T['eigentum']}</div>

            <table class="summen">
                <tr><td class="sl">{T['foliengewicht']}</td><td class="sw">{foliengewicht}</td></tr>
                <tr><td class="sl">{T['versandeinheiten']}</td><td class="sw">{versandeinheiten}</td></tr>
                {bemerkung}
            </table>

            {fuss}
        </body>
        </html>
        """
