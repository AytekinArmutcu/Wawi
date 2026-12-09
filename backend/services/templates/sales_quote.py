"""Angebots-PDF (CLAUDE.md 5.5i) - Aufbau nach dem Muster der Betreiberin.

Kopf wie AB und Lieferschein: Logo rechts oben (auf jeder Seite), die
unterstrichene Absenderzeile, links die Rechnungsanschrift, rechts daneben
mit senkrechter Linie Bearbeiter, Angebots-Nr., Angebotsdatum, Telefon, Fax
und E-Mail. Dann der Brief ("vielen Dank fuer Ihre Anfrage ..."), die
Referenzzeile und je Position ein Block ("Angebot fuer ...") mit
Druck-, Beutel- und Materialeigenschaften, Format, Stueckzahlen, Preisen je
1.000 und Versandkosten je Stueckzahl. **Keine Summen.** Darunter der
Mehrwertsteuer-Satz und die Bemerkungen, auf Seite 2 die Liefer- und
Zahlungsbedingungen, Mengentoleranzen und die Unterschrift. Fusszeile der
Rechnung.

**Die festen Texte stehen einmal, hier in `LANG`**, je Sprache (de/en/tr);
die deutschen wortgleich wie mit dem Betreiber abgestimmt, Englisch und
Tuerkisch vom Entwickler uebersetzt. Nicht ohne Ruecksprache umformulieren.
Die Mengentoleranzen kommen aus `utils/mengentoleranz` - dieselben Zahlen wie
auf der AB und im Wareneingang.

Alle Werte kommen escaped bzw. als fertiges HTML aus
`PDFService.generate_sales_quote_html`; hier wird nur zusammengesetzt.
"""
from utils.mengentoleranz import AB_GRENZE, GRENZE, UNTER_GRENZE

from .artikelnummer import ARTIKELNUMMER_CSS
from .invoice import fusszeile
from .kopfblock import anschriften, kopfblock_css
from .brief import FALZMARKEN_HTML, brief_css
from .order_confirmation import stueck

#: Stil der Ueberschrift „Druck: …“ eines Druck-Blocks (inline, siehe
#: `positionsblock`): grau wie die Beschriftungsspalte, fett.
DRUCKKOPF_STIL = "background: #eceef1; font-weight: 700; font-size: 9.5px;"

#: Stueckzahlen je Spaltenblock: mehr Staffeln stehen in einem weiteren Block
#: (Stueckzahl, Preise und Versand wiederholt).
SPALTEN_JE_BLOCK = 4

LANG = {
    "de": {
        "dokument": "Angebot",
        "bearbeiter": "Bearbeiter:", "nummer": "Angebots-Nr.:", "datum": "Angebotsdatum:",
        "tel": "Tel.:", "fax": "Fax:", "email": "E-Mail:",
        "einleitung": "vielen Dank für Ihre Anfrage. Wir unterbreiten Ihnen gemäß unserer "
                      "AGB’s{agb} folgendes freibleibendes Angebot:",
        "agb": " (siehe {adresse})",
        "kd_nr": "Ihre KD-Nr:", "anfrage": "Ihre Anfrage:",
        "titel": "Angebot für {name}", "pos": "Pos. {nr}",
        "druck": "Druckeigenschaften:", "beutel": "Beuteleigenschaften:",
        "material": "Materialeigenschaften:", "format": "Format:",
        "format_hinweis": "Breite x Länge",
        "stueckzahl": "Stückzahl:", "preis": "Preis / 1.000:",
        "preis_material": "Preis / 1.000 {material}:",
        "versand": "Versandkosten:", "kunden_artnr": "Ihre Art.-Nr.: {nr}",
        "unbedruckt": "unbedruckt", "alternativ": "alternativ", "motiv": "Motiv",
        "farben": "Farben",
        "klischee": "Klischeekosten pro Farbe: {preis} × {n} {klischees} = <b>{gesamt}</b> (einmalig)",
        "klischee_1": "Klischee", "klischee_n": "Klischees",
        # Block je Druck (Preis je Kombination, seit 2026-11-27).
        "druck_block": "Druck: {druck}", "klischee_zeile": "Klischeekosten:",
        "klischee_block": "{preis} pro Farbe × {n} {klischees} = <b>{gesamt}</b> (einmalig)",
        "frei": "frei Haus", "palette_1": "1 Palette", "palette_n": "{n} Paletten",
        "paket_1": "1 Paket", "paket_n": "{n} Pakete",
        "ab": "ab {betrag}", "auf_anfrage": "auf Anfrage",
        "mwst": "Alle aufgeführten Preise verstehen sich zzgl. der gesetzlichen Mehrwertsteuer!",
        "steuerfrei": "Alle aufgeführten Preise sind Nettopreise. {grund}.",
        "steuerfrei_neutral": "Alle aufgeführten Preise sind Nettopreise.",
        "bemerkungen": "Bemerkungen:",
        "bedingungen": "Liefer- und Zahlungsbedingungen",
        "lieferung": "Lieferung:",
        # Zwei Saetze (seit 2026-11-26, CLAUDE.md 5.5i): frei, wenn jede
        # angebotene Menge die Frei-Haus-Grenze erreicht, sonst unfrei
        # (`pdf_service.angebot_frei_haus`). Fett je das Wort, das den Fall
        # sagt („Frei“/„Unfrei“).
        "lieferung_frei": "<b>Frei</b> Haus {land} ab {grenze} netto Warenwert.",
        "lieferung_unfrei": "<b>Unfrei</b> – Frei Haus {land} ab {grenze} netto Warenwert.",
        "lieferzeit": "Lieferzeit:",
        "lieferzeit_spanne": "ca. {von}–{bis} Wochen nach Auftragserhalt",
        "lieferzeit_wochen": "ca. {n} Wochen nach Auftragserhalt",
        "lieferzeit_offen": "nach Vereinbarung",
        "gueltigkeit": "Preisgültigkeit:",
        "gueltigkeit_text": "aktuell {tage} {einheit} (bis {datum})",
        "tag_1": "Tag", "tag_n": "Tage",
        "zahlung": "Zahlungsbedingung:",
        "toleranz_titel": "Wir liefern gemäß folgender Mengentoleranzregelungen:",
        "toleranz_unter": "bei einer Menge unterhalb {grenze} Stück pro Abmessung: max. {min} / {max} %",
        "toleranz_ab": "ab einer Menge von {grenze} Stück pro Abmessung: max. {min} / {max} %",
        "toleranz_unterlieferung": "Falls nicht unterliefert werden darf, bitten wir um eine "
                                   "entsprechende Ankündigung",
        "fragen": "Bei Fragen und Wünschen stehe ich Ihnen selbstverständlich gerne zur Verfügung.",
        "gruss": "mit freundlichen Grüßen",
        "deutschland": "Deutschland",
    },
    "en": {
        "dokument": "Quotation",
        "bearbeiter": "Handled by:", "nummer": "Quotation No.:", "datum": "Quotation date:",
        "tel": "Phone:", "fax": "Fax:", "email": "Email:",
        "einleitung": "thank you for your enquiry. In accordance with our general terms and "
                      "conditions{agb} we are pleased to submit the following non-binding offer:",
        "agb": " (see {adresse})",
        "kd_nr": "Your customer no.:", "anfrage": "Your enquiry:",
        "titel": "Quotation for {name}", "pos": "Pos. {nr}",
        "druck": "Print properties:", "beutel": "Bag properties:",
        "material": "Material properties:", "format": "Format:",
        "format_hinweis": "Width x Length",
        "stueckzahl": "Quantity:", "preis": "Price / 1,000:",
        "preis_material": "Price / 1,000 {material}:",
        "versand": "Shipping costs:", "kunden_artnr": "Your item no.: {nr}",
        "unbedruckt": "unprinted", "alternativ": "alternatively", "motiv": "Motif",
        "farben": "colors",
        "klischee": "Cliché costs per color: {preis} × {n} {klischees} = <b>{gesamt}</b> (one-off)",
        "klischee_1": "cliché", "klischee_n": "clichés",
        "druck_block": "Print: {druck}", "klischee_zeile": "Cliché costs:",
        "klischee_block": "{preis} per color × {n} {klischees} = <b>{gesamt}</b> (one-off)",
        "frei": "free delivery", "palette_1": "1 pallet", "palette_n": "{n} pallets",
        "paket_1": "1 parcel", "paket_n": "{n} parcels",
        "ab": "from {betrag}", "auf_anfrage": "on request",
        "mwst": "All prices listed are exclusive of statutory VAT!",
        "steuerfrei": "All prices listed are net prices, exempt from VAT.",
        "steuerfrei_neutral": "All prices listed are net prices, exempt from VAT.",
        "bemerkungen": "Notes:",
        "bedingungen": "Terms of delivery and payment",
        "lieferung": "Delivery:",
        "lieferung_frei": "<b>Free</b> delivery to {land} from {grenze} net goods value.",
        "lieferung_unfrei": "<b>Carriage forward</b> – free delivery to {land} from {grenze} net goods value.",
        "lieferzeit": "Delivery time:",
        "lieferzeit_spanne": "approx. {von}–{bis} weeks after receipt of order",
        "lieferzeit_wochen": "approx. {n} weeks after receipt of order",
        "lieferzeit_offen": "by arrangement",
        "gueltigkeit": "Price validity:",
        "gueltigkeit_text": "currently {tage} {einheit} (until {datum})",
        "tag_1": "day", "tag_n": "days",
        "zahlung": "Payment terms:",
        "toleranz_titel": "We deliver according to the following quantity tolerances:",
        "toleranz_unter": "for quantities below {grenze} pcs per size: max. {min} / {max} %",
        "toleranz_ab": "for quantities from {grenze} pcs per size: max. {min} / {max} %",
        "toleranz_unterlieferung": "If under-delivery is not acceptable, please let us know in advance",
        "fragen": "If you have any questions or requests, I will be happy to help.",
        "gruss": "Kind regards",
        "deutschland": "Germany",
    },
    "tr": {
        "dokument": "Teklif",
        "bearbeiter": "İlgili:", "nummer": "Teklif No:", "datum": "Teklif tarihi:",
        "tel": "Tel.:", "fax": "Faks:", "email": "E-posta:",
        "einleitung": "talebiniz için teşekkür ederiz. Genel satış koşullarımız{agb} uyarınca "
                      "aşağıdaki bağlayıcı olmayan teklifimizi sunarız:",
        "agb": " (bkz. {adresse})",
        "kd_nr": "Müşteri No:", "anfrage": "Talebiniz:",
        "titel": "{name} için teklif", "pos": "Poz. {nr}",
        "druck": "Baskı özellikleri:", "beutel": "Torba özellikleri:",
        "material": "Malzeme özellikleri:", "format": "Format:",
        "format_hinweis": "En x Boy",
        "stueckzahl": "Adet:", "preis": "Fiyat / 1.000:",
        "preis_material": "Fiyat / 1.000 {material}:",
        "versand": "Nakliye bedeli:", "kunden_artnr": "Ürün kodunuz: {nr}",
        "unbedruckt": "baskısız", "alternativ": "alternatif olarak", "motiv": "Motif",
        "farben": "renk",
        "klischee": "Renk başına klişe bedeli: {preis} × {n} {klischees} = <b>{gesamt}</b> (tek seferlik)",
        "klischee_1": "klişe", "klischee_n": "klişe",
        "druck_block": "Baskı: {druck}", "klischee_zeile": "Klişe bedeli:",
        "klischee_block": "Renk başına {preis} × {n} {klischees} = <b>{gesamt}</b> (tek seferlik)",
        "frei": "ücretsiz teslimat", "palette_1": "1 palet", "palette_n": "{n} palet",
        "paket_1": "1 koli", "paket_n": "{n} koli",
        "ab": "min. {betrag}", "auf_anfrage": "talep üzerine",
        "mwst": "Belirtilen tüm fiyatlara yasal KDV dahil değildir!",
        "steuerfrei": "Belirtilen tüm fiyatlar KDV'den muaf net fiyatlardır.",
        "steuerfrei_neutral": "Belirtilen tüm fiyatlar KDV'den muaf net fiyatlardır.",
        "bemerkungen": "Notlar:",
        "bedingungen": "Teslimat ve ödeme koşulları",
        "lieferung": "Teslimat:",
        "lieferung_frei": "{grenze} net mal bedelinden itibaren {land} adresine <b>ücretsiz teslimat</b>.",
        "lieferung_unfrei": "<b>Navlun alıcıya ait</b> – {grenze} net mal bedelinden itibaren "
                            "{land} adresine ücretsiz teslimat.",
        "lieferzeit": "Teslim süresi:",
        "lieferzeit_spanne": "sipariş alındıktan sonra yakl. {von}–{bis} hafta",
        "lieferzeit_wochen": "sipariş alındıktan sonra yakl. {n} hafta",
        "lieferzeit_offen": "anlaşmaya göre",
        "gueltigkeit": "Fiyat geçerliliği:",
        "gueltigkeit_text": "şu an {tage} {einheit} ({datum} tarihine kadar)",
        "tag_1": "gün", "tag_n": "gün",
        "zahlung": "Ödeme koşulu:",
        "toleranz_titel": "Aşağıdaki miktar toleransı kurallarına göre teslim ediyoruz:",
        "toleranz_unter": "ebat başına {grenze} adedin altındaki miktarlarda: maks. {min} / {max} %",
        "toleranz_ab": "ebat başına {grenze} adet ve üzeri miktarlarda: maks. {min} / {max} %",
        "toleranz_unterlieferung": "Eksik teslimat kabul edilmiyorsa, lütfen bunu önceden bildiriniz",
        "fragen": "Soru ve istekleriniz için memnuniyetle yardımcı olurum.",
        "gruss": "Saygılarımızla",
        "deutschland": "Almanya",
    },
}


def texte(sprache: str) -> dict:
    """Die Texte einer Sprache, unbekannt heisst Deutsch."""
    return LANG.get(sprache) or LANG["de"]


def mit_alternativen(haupt: str, alternativen: list, sprache: str) -> str:
    """Hauptwert und Alternativen als Text: eine Alternative inline
    ("… alternativ …"), mehrere je in einer eigenen Zeile. Alles schon
    escaped."""
    wort = texte(sprache)["alternativ"]
    alternativen = [a for a in alternativen or [] if a]
    if not alternativen:
        return haupt
    if len(alternativen) == 1:
        return f'{haupt} <span class="alt">{wort} {alternativen[0]}</span>'
    return haupt + "".join(f'<br><span class="alt">{wort} {a}</span>' for a in alternativen)


def toleranz_zeilen(sprache: str) -> list:
    """Die drei Punkte der Mengentoleranzen, Grenze und Prozente aus
    `utils/mengentoleranz` (dieselbe Regel wie AB und Wareneingang)."""
    t = texte(sprache)
    grenze = stueck(GRENZE, sprache)
    return [
        t["toleranz_unter"].format(grenze=grenze, min=f"{UNTER_GRENZE[0]:+d}",
                                   max=f"{UNTER_GRENZE[1]:+d}"),
        t["toleranz_ab"].format(grenze=grenze, min=f"{AB_GRENZE[0]:+d}",
                                max=f"{AB_GRENZE[1]:+d}"),
        t["toleranz_unterlieferung"],
    ]


def steuerhinweis(sprache: str, tax_exempt: bool, grund=None) -> str:
    """Der Satz unter den Positionen: zzgl. Mehrwertsteuer, beim steuerfreien
    Kunden die Nettopreise mit dem Befreiungsgrund aus `utils.tax`. Der Grund
    ist deutsch und steht nur auf dem deutschen Angebot; auf Englisch und
    Tuerkisch der neutrale Satz (wie auf der AB)."""
    t = texte(sprache)
    if not tax_exempt:
        return t["mwst"]
    if grund and "{grund}" in t["steuerfrei"]:
        return t["steuerfrei"].format(grund=grund)
    return t["steuerfrei_neutral"]


def positionsblock(*, titel, posnr, kopfzeile, eigenschaften, mengen, preiszeilen,
                   versand, hinweis="", sprache="de", druckbloecke=None) -> str:
    """Ein Block "Angebot fuer ..." mit grauer Beschriftungsspalte links.

    ``eigenschaften``: ``[(beschriftung, html)]`` ueber die ganze Breite.
    ``mengen``: die Stueckzahlen als Text (eine Spalte je Staffel),
    ``preiszeilen``: ``[(beschriftung, [zelle je Menge])]``, ``versand``: eine
    Zelle je Menge. Mehr als `SPALTEN_JE_BLOCK` Stueckzahlen stehen in einem
    weiteren Spaltenblock darunter, Stueckzahl, Preise und Versand wiederholt.
    Titel und Block bleiben zusammen auf einer Seite (``.block``).

    ``druckbloecke`` (Preis je Kombination, seit 2026-11-27): bei mehr als
    einem angebotenen Druck statt ``preiszeilen`` eine Liste
    ``[(kopf, preiszeilen, klischee)]`` - je Druck eine Zeile ``kopf`` ueber
    die ganze Breite (grau, fett, Stil inline, damit das Stylesheet aller
    uebrigen Angebote gleich bleibt), seine Preiszeilen und, wenn
    ``klischee`` nicht leer ist, die Zeile „Klischeekosten:“ - die nur im
    ersten Spaltenblock, sie gilt einmalig je Druck. Stueckzahl steht einmal
    darueber, Versandkosten einmal darunter.
    """
    t = texte(sprache)
    breite = max(1, min(len(mengen), SPALTEN_JE_BLOCK))
    spalten = "".join(f'<col style="width: {75 / breite:.3f}%">' for _ in range(breite))
    zeilen = [f'<tr><td class="l">{posnr}</td><td colspan="{breite}" class="t">{kopfzeile}</td></tr>']
    zeilen += [f'<tr><td class="l">{beschriftung}</td><td colspan="{breite}">{html}</td></tr>'
               for beschriftung, html in eigenschaften]

    def auffuellen(zellen):
        return list(zellen) + [""] * (breite - len(zellen))

    for start in range(0, max(len(mengen), 1), SPALTEN_JE_BLOCK):
        ende = start + SPALTEN_JE_BLOCK
        weiter = ' class="weiter"' if start else ""
        zeilen.append(f'<tr{weiter}><td class="l">{t["stueckzahl"]}</td>'
                      + "".join(f'<td class="m">{m}</td>' for m in auffuellen(mengen[start:ende]))
                      + "</tr>")
        def preis_tr(beschriftung, zellen):
            return (f'<tr><td class="l">{beschriftung}</td>'
                    + "".join(f'<td class="p">{z}</td>' for z in auffuellen(zellen[start:ende]))
                    + "</tr>")

        if druckbloecke:
            for kopf, druck_preise, klischee in druckbloecke:
                zeilen.append(f'<tr class="druck"><td colspan="{breite + 1}" style="'
                              f'{DRUCKKOPF_STIL}">{kopf}</td></tr>')
                zeilen += [preis_tr(beschriftung, zellen) for beschriftung, zellen in druck_preise]
                if klischee and not start:
                    zeilen.append(f'<tr><td class="l">{t["klischee_zeile"]}</td>'
                                  f'<td colspan="{breite}">{klischee}</td></tr>')
        else:
            for beschriftung, zellen in preiszeilen:
                zeilen.append(preis_tr(beschriftung, zellen))
        zeilen.append(f'<tr><td class="l">{t["versand"]}</td>'
                      + "".join(f'<td class="v">{z}</td>' for z in auffuellen(versand[start:ende]))
                      + "</tr>")
    if hinweis:
        zeilen.append(f'<tr><td class="l"></td><td colspan="{breite}" class="h">{hinweis}</td></tr>')
    return (f'<div class="block"><div class="titel">{titel}</div>'
            f'<table class="pos"><colgroup><col style="width: 25%">{spalten}</colgroup>'
            f'{"".join(zeilen)}</table></div>')


def render(*, nummer, kopf, absenderzeile, customer_name, customer_address, anrede,
           agb_adresse, kd_nr, referenz, bloecke_html, notes_html, lieferung_html,
           lieferzeit, gueltigkeit, zahlung, firma, unterzeichner, logo_html, company,
           company_info, primary, tax_exempt=False, tax_exemption_reason=None,
           language="de"):
    """HTML des Angebots.

    ``kopf``: escaped ``bearbeiter``, ``datum``, ``tel``, ``fax``, ``email``
    (`kopfblock.kopfwerte` und das Datum), gesetzt ueber den gemeinsamen
    Kopfblock von Angebot, Bestellung und Rechnung (`kopfblock.anschriften`).
    ``company``: Anzeige der Firmendaten aus `_extract_company_display`
    (schon escaped), fuer die Fusszeile der Rechnung. ``tax_exempt`` und
    ``tax_exemption_reason``: Steuerfall des Kunden (`utils.tax`), daraus
    `steuerhinweis`. ``agb_adresse`` leer: der Klammerzusatz entfaellt.
    """
    t = texte(language)
    kopfblock = anschriften(
        f"<b>{customer_name}</b><br>{customer_address}",
        beschriftungen={k: t[k] for k in ("bearbeiter", "nummer", "datum", "tel", "fax", "email")},
        nummer=nummer, datum=kopf.get("datum", ""), kopf=kopf)

    agb = t["agb"].format(adresse=f"<b><u>{agb_adresse}</u></b>") if agb_adresse else ""
    einleitung = t["einleitung"].format(agb=agb)

    fuss = fusszeile(
        company_name=company.get("company_name", ""),
        company_street=company.get("company_street", ""),
        company_plz_city=company.get("company_plz_city", ""),
        company_phone=company.get("company_phone", ""),
        company_fax=company.get("company_fax", ""),
        company_email=company.get("company_email", ""),
        company_info=company_info, primary=primary,
    )

    toleranzen = "".join(f"<li>{z}</li>" for z in toleranz_zeilen(language))
    bemerkungen = (f'<div class="bemerkungen"><b>{t["bemerkungen"]}</b><br>{notes_html}</div>'
                   if notes_html else "")
    unterschrift = f"<b>{firma}</b>" + (f"<br>{unterzeichner}" if unterzeichner else "")

    return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>{t['dokument']} {nummer}</title>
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
                .absender {{ font-size: 7px; text-decoration: underline; margin-bottom: 6px; }}
                .absender .firma {{ color: {primary}; font-weight: 700; }}
                {kopfblock_css(primary)}
                {brief_css(rand_oben=36)}
                .brief {{ margin: 18px 0 14px 0; font-size: 10.5px; }}
                .ref {{ width: 100%; border-collapse: collapse; font-size: 9.5px; margin-bottom: 6px; }}
                .ref td {{ text-align: center; padding: 2px; vertical-align: top; }}
                .titel {{ background: #eceef1; text-align: center; font-size: 13px; font-weight: 600; padding: 3px; border-bottom: 1px solid #111827; margin-top: 8px; }}
                .block {{ page-break-inside: avoid; }}
                .pos {{ width: 100%; border-collapse: collapse; margin-bottom: 12px; table-layout: fixed; }}
                .pos td {{ padding: 4px 8px; vertical-align: top; font-size: 10px; text-align: left; word-wrap: break-word; }}
                .pos td.l {{ background: #eceef1; font-size: 9px; }}
                .pos td.t {{ font-weight: 700; font-size: 11px; }}
                {ARTIKELNUMMER_CSS}
                .pos td.m, .pos td.p {{ font-weight: 700; }}
                .pos td.v {{ font-size: 9px; }}
                .pos td.h {{ font-size: 9px; color: #444; }}
                .pos tr.weiter td {{ padding-top: 10px; }}
                .geld {{ white-space: nowrap; }}
                .k {{ font-size: 7.5px; color: #555; }}
                .alt {{ color: #444; }}
                .frei {{ color: #166534; font-weight: 700; }}
                .mwst {{ text-align: center; font-weight: 700; margin: 16px 0; page-break-inside: avoid; }}
                .bemerkungen {{ margin-top: 10px; font-size: 9.5px; line-height: 1.5; page-break-inside: avoid; }}
                .bed {{ page-break-before: always; }}
                .bed table {{ border-collapse: collapse; font-size: 10px; margin-top: 10px; }}
                .bed td {{ padding: 2px 10px 2px 0; vertical-align: top; }}
                .bed td.al {{ font-weight: 700; width: 120px; }}
                .bed ul {{ margin: 4px 0 0 0; padding-left: 18px; }}
                .bed .tol {{ margin-top: 14px; font-weight: 700; text-decoration: underline; }}
                hr {{ border: 0; border-top: 1px solid #999; margin: 14px 0; }}
            </style>
        </head>
        <body>
            {FALZMARKEN_HTML}
            <div class="kopf">{logo_html}</div>
            <div class="fuss">{fuss}</div>

            <div class="absender">{absenderzeile}</div>
            {kopfblock}

            <div class="brief">{anrede},<br><br>{einleitung}</div>
            <table class="ref"><tr>
                <td style="width: 30%;"><b>{t['kd_nr']}</b><br>{kd_nr}</td>
                <td><b>{t['anfrage']}</b><br>{referenz}</td>
            </tr></table>

            {bloecke_html}

            <div class="mwst">{steuerhinweis(language, tax_exempt, tax_exemption_reason)}</div>
            {bemerkungen}

            <div class="bed">
                <div class="titel">{t['bedingungen']}</div>
                <table>
                    <tr><td class="al">{t['lieferung']}</td><td>{lieferung_html}</td></tr>
                    <tr><td class="al">{t['lieferzeit']}</td><td>{lieferzeit}</td></tr>
                    <tr><td class="al">{t['gueltigkeit']}</td><td>{gueltigkeit}</td></tr>
                    <tr><td class="al">{t['zahlung']}</td><td>{zahlung}</td></tr>
                </table>
                <div class="tol">{t['toleranz_titel']}</div>
                <ul>{toleranzen}</ul>
                <hr>
                <p>{t['fragen']}</p>
                <p>{t['gruss']}</p>
                <p>{unterschrift}</p>
            </div>
        </body>
        </html>
        """
