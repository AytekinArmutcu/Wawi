"""Storno-Rechnung (CLAUDE.md 5.6e) - Aufbau nach dem Muster der Betreiberin
("STORNO RG 475875 KD 5555").

Der Kopf wie die Gutschrift (5.6d): Logo rechts oben (auf jeder Seite), links
die unterstrichene Absenderzeile und die Rechnungsanschrift des Kunden, dann
"STORNO-RECHNUNG" mit drei umrandeten Kaesten (Storno, Bezug auf die
Rechnung, Kunde). Die Positionstabelle wie auf der Rechnung, das Seitenende
mit Leistungsdatum, Lieferung, Zahlungsart, AGB-Satz und den Summen, und die
Fusszeile der Rechnung (`invoice.fusszeile`, keine zweite).

**Angezeigt: Menge und Gesamtpreis mit Minus, der Preis je 1.000 positiv**
- wie im Muster und wie die ZUGFeRD-XML (TypeCode 384, EN 16931 BR-27).
`create_storno` legt seit 2026-10-21 die Menge negativ und den Preis positiv
ab, davor (Altbestand) die Menge positiv und den Preis negativ; Gesamtpreis,
Klischee und Fracht sind in beiden Formen negativ. Die Vorlage zeigt beide
gleich (`menge` = ``-abs``, `preis` = ``abs``). Klischee- und Frachtzeile
ebenso ("-1", Preis positiv, Betrag negativ). Nettobetrag, Steuer und
Endbetrag kommen negativ aus `utils/tax` und stehen so da; hier wird nichts
gerechnet.

Die normale Rechnung bleibt in `invoice.py` unveraendert. Alle Werte kommen
escaped bzw. als fertiges HTML aus `PDFService.generate_storno_invoice_html`;
hier wird nur zusammengesetzt.
"""
from utils.format import money_de

from .artikelnummer import ARTIKELNUMMER_CSS
from .credit_note import LEER, minus_menge
from .invoice import fusszeile
from .kaesten import KAESTEN_CSS, kasten
from .brief import FALZMARKEN_HTML, brief_css

T = {
    "title": "STORNO-RECHNUNG",
    "nummer": "Storno-Nr.", "datum": "Datum",
    "bezug": "zu unserer Rechnung",
    "kunden_nr": "Kunden-Nr.", "ust_nr": "USt-Nr.",
    "pos": "Pos.", "menge": "Menge", "bezeichnung": "Artikelbezeichnung",
    "preis": "Preis/1.000", "gesamt": "Gesamtpreis",
    "leistung": "Das Leistungsdatum entspricht dem Rechnungsdatum.",
    "lieferung": "Lieferung:", "zahlungsart": "Zahlungsart:",
    "agb": "Es gelten unsere allgemeinen Verkaufs-, Lieferungs- und Zahlungsbedingungen.",
    "eigentum": "Sämtliche Ware bleibt bis zur vollständigen Bezahlung unser Eigentum.",
    "netto": "Nettobetrag", "endbetrag": "Endbetrag",
}


def betrag(wert) -> str:
    """``-2.243,70 EUR``: ein Betrag der Storno-Rechnung, wie gespeichert.

    Deutsch mit "EUR" wie auf der Rechnung (`money_de`). Null ohne
    Vorzeichen - "-0,00 EUR" (etwa die Steuer einer steuerfreien Gruppe)
    waere ein Betrag, den es nicht gibt.
    """
    try:
        zahl = round(float(wert or 0), 2)
    except (TypeError, ValueError):
        zahl = 0.0
    return money_de(zahl or 0.0)


def preis(wert) -> str:
    """``74,79 EUR``: der Preis je 1.000 - im PDF immer positiv (am Storno
    von davor ist er negativ gespeichert)."""
    try:
        zahl = abs(round(float(wert or 0), 2))
    except (TypeError, ValueError):
        zahl = 0.0
    return money_de(zahl)


def menge(wert) -> str:
    """``-30.000``: die stornierte Menge in Stueck, mit Minus und deutschem
    Tausenderpunkt - ``-abs``, ob negativ (seit 2026-10-21) oder positiv
    (Altbestand) gespeichert; null ohne Vorzeichen."""
    try:
        zahl = abs(float(wert or 0))
    except (TypeError, ValueError):
        zahl = 0.0
    return minus_menge(zahl)


def zusatzmenge(wert) -> str:
    """Die Menge einer Klischee- oder Frachtzeile: ``-1`` neben einem
    negativen Betrag (der Storno hebt die Zeile der Rechnung auf), sonst
    ``1``."""
    try:
        negativ = float(wert or 0) < 0
    except (TypeError, ValueError):
        negativ = False
    return "-1" if negativ else "1"


def render(*, nummer, datum, bezug, kunden_nr, ust_nr, absenderzeile,
           customer_name, customer_address, logo_html, items_html,
           lieferung, zahlungsart, net_total, tax_rows_html, gross_total,
           tax_notes_html, company, company_info, primary):
    """HTML der Storno-Rechnung.

    ``company``: ``company_name``, ``company_street``, ``company_plz_city``,
    ``company_phone``, ``company_fax``, ``company_email`` aus
    `_extract_company_display` (schon escaped) - fuer die Fusszeile der
    Rechnung. ``net_total``/``gross_total`` sind die Summen aus `utils/tax`,
    beim Storno negativ.
    """
    kasten1 = kasten([(T["nummer"], nummer), (T["datum"], datum)])
    kasten3 = kasten([(T["kunden_nr"], kunden_nr), (T["ust_nr"], ust_nr)])
    fuss = fusszeile(
        company_name=company.get("company_name", ""),
        company_street=company.get("company_street", ""),
        company_plz_city=company.get("company_plz_city", ""),
        company_phone=company.get("company_phone", ""),
        company_fax=company.get("company_fax", ""),
        company_email=company.get("company_email", ""),
        company_info=company_info, primary=primary,
    )

    return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>Storno-Rechnung {nummer}</title>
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
                .empfaenger {{ font-size: 11px; line-height: 1.5; min-height: 80px; }}
                {brief_css(rand_oben=36)}
                h1 {{ font-size: 20px; font-weight: 700; margin: 16px 0 6px 0; letter-spacing: 0.3px; }}
                {KAESTEN_CSS}
                .kasten-mitte {{ text-align: center; }}
                .kasten-mitte .kl {{ padding-right: 0 !important; margin-bottom: 4px; }}
                .positionen {{ width: 100%; border-collapse: collapse; margin-top: 30px; }}
                .positionen th {{ text-align: left; font-size: 11px; font-weight: 700; padding: 0 4px 2px 4px; border-bottom: 1.5px solid #111827; }}
                .positionen td {{ padding: 6px 4px 2px 4px; vertical-align: top; font-size: 10px; }}
                .positionen tr {{ page-break-inside: avoid; }}
                .positionen .r {{ text-align: right; white-space: nowrap; }}
                {ARTIKELNUMMER_CSS}
                .abstand {{ margin-top: 11px; }}
                .ende {{ margin-top: 16px; page-break-inside: avoid; }}
                .leistung {{ border-top: 1.5px solid #111827; padding-top: 4px; font-size: 11px; }}
                .angaben {{ border-collapse: collapse; margin-top: 4px; }}
                .angaben td {{ padding: 1px 0; vertical-align: top; font-size: 11px; }}
                .angaben .al {{ font-size: 8.5px; font-weight: 700; width: 140px; }}
                .abschluss {{ width: 100%; border-collapse: collapse; margin-top: 6px; border-top: 1.5px solid #111827; }}
                .abschluss td {{ vertical-align: top; padding-top: 6px; }}
                .agb {{ font-size: 8px; line-height: 1.6; width: 62%; }}
                .summen {{ width: 100%; border-collapse: collapse; font-size: 11px; }}
                .summen td {{ padding: 1px 0; }}
                .summen .r {{ text-align: right; white-space: nowrap; }}
                .summen .endbetrag td {{ font-weight: 700; padding-top: 6px; padding-bottom: 3px; border-top: 1px solid #111827; border-bottom: 3px double #111827; }}
                .hinweise {{ font-size: 8.5px; color: #444; margin-top: 8px; }}
            </style>
        </head>
        <body>
            {FALZMARKEN_HTML}
            <div class="kopf">{logo_html}</div>
            <div class="fuss">{fuss}</div>

            <div class="absender">{absenderzeile}</div>
            <div class="empfaenger fenster">{customer_name}<br>{customer_address}</div>

            <h1>{T['title']}</h1>
            <table class="kaesten">
                <tr>
                    <td class="kasten">{kasten1}</td>
                    <td class="kasten kasten-mitte"><div class="kl">{T['bezug']}</div><div class="kw">{bezug}</div></td>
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
                <table class="angaben">
                    <tr><td class="al">{T['lieferung']}</td><td>{lieferung or LEER}</td></tr>
                    <tr><td class="al">{T['zahlungsart']}</td><td>{zahlungsart or LEER}</td></tr>
                </table>
                <table class="abschluss">
                    <tr>
                        <td class="agb">{T['agb']}<br>{T['eigentum']}</td>
                        <td>
                            <table class="summen">
                                <tr><td>{T['netto']}</td><td class="r">{betrag(net_total)}</td></tr>
                                {tax_rows_html}
                                <tr class="endbetrag"><td>{T['endbetrag']}</td><td class="r">{betrag(gross_total)}</td></tr>
                            </table>
                        </td>
                    </tr>
                </table>
                {tax_notes_html}
            </div>
        </body>
        </html>
        """
