"""Pickliste-PDF (CLAUDE.md 7 „Pickliste-PDF“) - im Aufbau wie die anderen Belege.

Kopf mit Titel „Pickliste – <Datum>“ links und Logo rechts, Tabellenkopf und
Fusszeile der Rechnung (`invoice.fusszeile`) auf jeder Seite. Je Position:
Kunde (Kd-Nr. darueber), Bestellung, Artikel (Artikelnummer, Produktname,
Masse, Material mit Staerke, Druck), KW, Boxen (je Box-Zeile „10 × 1.000“,
darunter „11 Boxen“), Menge, Verpackt, Packart, Status. Am Ende eine
Summenzeile mit Gesamtmenge und Boxen gesamt.

Bis 2026-10-21 stand hier die Vorlage einer alten „Packing List“
(`packing_lists`), die kein Endpunkt mehr aufrief; die Route baute ihr HTML
selbst. Alle Werte kommen escaped bzw. als fertiges HTML aus
`PDFService.generate_picklist_html`; hier wird nur zusammengesetzt.
"""
from .invoice import fusszeile

T = {
    "title": "Pickliste",
    "nr": "Nr.", "kunde": "Kd-Nr. / Kunde", "bestellung": "Bestellung", "artikel": "Artikel",
    "kw": "KW", "boxen": "Boxen", "menge": "Menge", "verpackt": "Verpackt",
    "packart": "Packart", "status": "Status",
    "summe": "Summe", "gesamtmenge": "Gesamtmenge", "boxen_gesamt": "Boxen gesamt",
    "leer": "Keine Positionen in der Pickliste.",
}

#: Wort und Farbe je Status - wie im alten Pickliste-PDF.
STATUS = {
    "offen": ("#d97706", "Offen"),
    "in_verpackung": ("#2563eb", "In Kommissionierung"),
    "fertig": ("#16a34a", "Fertig"),
    "versendet": ("#6b7280", "Versendet"),
}

#: Neun Spalten mit Beschreibungszeilen passen hochkant nur gedraengt;
#: quer bekommt der Artikel Platz und die Mengen bleiben einzeilig.
SEITE = "A4 landscape"

#: "Nr." ist die laufende Nummer der gedruckten Zeile (Wunsch des Betreibers:
#: bei 100 Positionen soll die 18. auf Anhieb zu finden sein), keine Kennung.
SPALTEN = (
    ("nr", 3, "r"), ("kunde", 16, ""), ("bestellung", 11, ""), ("artikel", 25, ""), ("kw", 5, ""),
    ("boxen", 10, ""), ("menge", 8, "r"), ("verpackt", 7, "r"), ("packart", 6, ""),
    ("status", 9, ""),
)


def status_zelle(status) -> str:
    farbe, wort = STATUS.get(status or "offen", STATUS["offen"])
    return f'<span class="status" style="color:{farbe};">{wort}</span>'


def render(*, datum, zeilen_html, gesamtmenge, boxen_gesamt, logo_html,
           company, company_info, primary):
    """HTML der Pickliste.

    ``zeilen_html``: die fertigen ``<tr>`` der Positionen. ``gesamtmenge``
    und ``boxen_gesamt`` sind fertige Texte (Tausenderpunkt).
    ``company``: die escaped Firmenangaben aus `_extract_company_display`
    fuer die Fusszeile der Rechnung.
    """
    fuss = fusszeile(
        company_name=company.get("company_name", ""),
        company_street=company.get("company_street", ""),
        company_plz_city=company.get("company_plz_city", ""),
        company_phone=company.get("company_phone", ""),
        company_fax=company.get("company_fax", ""),
        company_email=company.get("company_email", ""),
        company_info=company_info, primary=primary,
    )
    kopf_zellen = "".join(
        f'<th class="{klasse}" style="width: {breite}%;">{T[schluessel]}</th>'
        for schluessel, breite, klasse in SPALTEN
    )
    if not zeilen_html:
        zeilen_html = f'<tr><td colspan="{len(SPALTEN)}" class="leer">{T["leer"]}</td></tr>'

    return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>{T['title']} {datum}</title>
            <style>
                @page {{
                    size: {SEITE};
                    margin: 30mm 12mm 34mm 12mm;
                    @top-left {{ content: element(kopf); vertical-align: bottom; width: 100%; }}
                    @bottom-left {{ content: element(fuss); vertical-align: top; width: 100%; }}
                }}
                body {{ font-family: Arial, Helvetica, sans-serif; font-size: 9.5px; line-height: 1.35; color: #111827; margin: 0; padding: 0; }}
                .kopf {{ position: running(kopf); width: 100%; padding-bottom: 4mm; }}
                .kopf table {{ width: 100%; border-collapse: collapse; }}
                .kopf td {{ vertical-align: bottom; padding: 0; }}
                .kopf h1 {{ font-size: 20px; font-weight: 700; margin: 0; letter-spacing: 0.3px; }}
                .kopf .logo {{ text-align: right; }}
                .fuss {{ position: running(fuss); width: 100%; padding-top: 8px; border-top: 2px solid {primary}; font-size: 7.5px; color: #555; }}
                .positionen {{ width: 100%; border-collapse: collapse; }}
                .positionen th {{ text-align: left; font-size: 9.5px; font-weight: 700; padding: 0 4px 3px 4px; border-bottom: 1.5px solid #111827; }}
                .positionen td {{ padding: 5px 4px 4px 4px; vertical-align: top; border-bottom: 1px solid #e5e7eb; }}
                .positionen tr {{ page-break-inside: avoid; }}
                .positionen .r {{ text-align: right; white-space: nowrap; }}
                .kdnr {{ font-weight: 700; }}
                .artnr {{ font-size: 8.5px; color: #374151; }}
                .name {{ font-weight: 700; }}
                .spec {{ font-size: 8.5px; }}
                .box {{ white-space: nowrap; }}
                .boxsumme {{ font-weight: 700; margin-top: 2px; white-space: nowrap; }}
                .status {{ font-weight: 700; }}
                .positionen tr.summe td {{ border-top: 1.5px solid #111827; border-bottom: none; padding-top: 6px; font-weight: 700; }}
                .klein {{ font-size: 7.5px; font-weight: 400; color: #374151; white-space: nowrap; }}
                .leer {{ color: #6b7280; padding: 12px 4px; }}
            </style>
        </head>
        <body>
            <div class="kopf">
                <table><tr>
                    <td><h1>{T['title']} – {datum}</h1></td>
                    <td class="logo">{logo_html}</td>
                </tr></table>
            </div>
            <div class="fuss">{fuss}</div>

            <table class="positionen">
                <thead><tr>{kopf_zellen}</tr></thead>
                <tbody>
                    {zeilen_html}
                    <tr class="summe">
                        <td colspan="5" class="r">{T['summe']}</td>
                        <td><div class="klein">{T['boxen_gesamt']}</div><div>{boxen_gesamt}</div></td>
                        <td class="r"><div class="klein">{T['gesamtmenge']}</div><div>{gesamtmenge}</div></td>
                        <td colspan="3"></td>
                    </tr>
                </tbody>
            </table>
        </body>
        </html>
        """
