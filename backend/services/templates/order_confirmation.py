"""AB-PDF (CLAUDE.md 5.5h) - Aufbau nach dem Muster der Betreiberin
("AB 269226 KD 7186"), im Kopf wie Lieferschein, Gutschrift und Storno.

Logo rechts oben (auf jeder Seite), links die unterstrichene Absenderzeile
und die Rechnungsanschrift des Kunden, rechts daneben die Lieferanschrift,
dann "AUFTRAGSBESTÄTIGUNG" mit drei umrandeten Kaesten (AB, Bestellung,
Kunde), die Positionstabelle, und als zweite Haelfte (umbruchfest) die drei
Hinweise, Lieferung, Liefertermin, Zahlungsart, Mengentoleranzen,
Lagerung/Verarbeitung, AGB-Satz und Summen. Fusszeile der Rechnung.

**Die festen Texte stehen einmal, hier in `LANG`**, je Sprache (de/en/tr);
die deutschen wortgleich aus dem Muster. Nicht ohne Ruecksprache
umformulieren. Die Mengentoleranzen kommen aus `utils/mengentoleranz` -
dieselben Zahlen, gegen die der Wareneingang prueft.

Alle Werte kommen escaped bzw. als fertiges HTML aus
`PDFService.generate_order_confirmation_html`; hier wird nur zusammengesetzt.
"""
from utils.format import betrag
from utils.mengentoleranz import AB_GRENZE, GRENZE, UNTER_GRENZE
from utils.pricing import ist_frei_haus

from .artikelnummer import ARTIKELNUMMER_CSS
from .invoice import fusszeile
from .kaesten import KAESTEN_CSS, kasten
from .brief import FALZMARKEN_HTML, brief_css

LANG = {
    "de": {
        "title": "AUFTRAGSBESTÄTIGUNG", "lieferanschrift": "Lieferanschrift:",
        "nummer": "AB-Nr.", "datum": "AB-Datum",
        "bestellt_von": "Bestellt von", "bestellt_am": "Bestellt am", "referenz": "Referenz",
        "kunden_nr": "Kunden-Nr.", "ust_nr": "USt-Nr.",
        "pos": "Pos.", "menge": "Menge", "bezeichnung": "Artikelbezeichnung",
        "preis": "Preis/1.000", "gesamt": "Gesamtpreis",
        "bestellmenge": "Bestellmenge: {menge} Stück",
        "lagerware": "Lagerware",
        "gewicht": "Nettogewicht/1.000 Stück: {gewicht} kg",
        "warennummer": "Warennummer: {nummer}",
        "hinweise": (
            "! Bitte prüfen Sie unsere Auftragsbestätigung sorgfältig! Hier übersehene "
            "Fehler können später nicht als Reklamationsgrund anerkannt werden!",
            "! Bitte nennen Sie uns stets Ihre aktuellen Anlieferbedingungen (WA-Zeiten, "
            "Lieferadresse, Hebebühne, etc.). Entstehende Mehrkosten durch fehlende "
            "Informationen oder durch Nicht-Tauschen der Europaletten werden wir an Sie "
            "weiterbelasten müssen!",
            "! Rechte des Käufers wegen Mängeln: Bei der Fertigung ist ein geringer Teil "
            "fehlerhafter Ware nicht zu vermeiden. Daher sind bis zu 3 % der gelieferten "
            "Menge generell nicht zu beanstanden!",
        ),
        "lieferung": "Lieferung:", "liefertermin": "Liefertermin:",
        "termin": "Versandstart in ca. KW {kw}",
        "zahlungsart": "Zahlungsart:", "toleranzen": "Mengentoleranzen:",
        "toleranz_unter": "- Produktionsware unterhalb {grenze} Stück pro Abmessung: max. {min} / {max} %",
        "toleranz_ab": "- Produktionsware ab {grenze} Stück pro Abmessung: max. {min} / {max} %",
        "toleranz_sonder": "- Sonderregelungen werden in der Artikelbeschreibung ausdrücklich von uns bestätigt",
        "lagerung": "Lagerung/Verarbeitung:",
        "lagerung_zeilen": (
            "- Unsere Artikel sollten innerhalb von zwölf Monaten verarbeitet werden.",
            "- Die Lagerung/Verarbeitung sollte bei einer Raumtemperatur von 18-20°C "
            "und einer Luftfeuchtigkeit von 40-60 % erfolgen.",
        ),
        "agb": "Es gelten unsere allgemeinen Verkaufs-, Lieferungs- und Zahlungsbedingungen.",
        "eigentum": "Sämtliche Ware bleibt bis zur vollständigen Bezahlung unser Eigentum.",
        "netto": "Nettobetrag", "vat": "zzgl. MwSt ({satz}%)", "vat_exempt": "MwSt.",
        "endbetrag": "Endbetrag", "notes": "Bemerkungen",
    },
    "en": {
        "title": "ORDER CONFIRMATION", "lieferanschrift": "Delivery address:",
        "nummer": "Confirmation No.", "datum": "Confirmation date",
        "bestellt_von": "Ordered by", "bestellt_am": "Ordered on", "referenz": "Reference",
        "kunden_nr": "Customer No.", "ust_nr": "VAT No.",
        "pos": "Pos.", "menge": "Qty", "bezeichnung": "Description",
        "preis": "Price/1,000", "gesamt": "Total price",
        "bestellmenge": "Order quantity: {menge} pcs",
        "lagerware": "Stock item",
        "gewicht": "Net weight/1,000 pcs: {gewicht} kg",
        "warennummer": "Commodity code: {nummer}",
        "hinweise": (
            "! Please check our order confirmation carefully! Errors overlooked here "
            "cannot be accepted as grounds for complaint later!",
            "! Please always let us know your current delivery conditions (goods receiving "
            "hours, delivery address, tail lift, etc.). We will have to charge you for any "
            "additional costs arising from missing information or from Euro pallets not "
            "being exchanged!",
            "! Buyer's rights in the event of defects: A small proportion of defective goods "
            "cannot be avoided in production. Therefore, up to 3 % of the delivered quantity "
            "is generally not subject to complaint!",
        ),
        "lieferung": "Delivery:", "liefertermin": "Delivery date:",
        "termin": "Shipping starts in approx. CW {kw}",
        "zahlungsart": "Payment terms:", "toleranzen": "Quantity tolerances:",
        "toleranz_unter": "- Production goods below {grenze} pcs per size: max. {min} / {max} %",
        "toleranz_ab": "- Production goods from {grenze} pcs per size: max. {min} / {max} %",
        "toleranz_sonder": "- Special arrangements are expressly confirmed by us in the item description",
        "lagerung": "Storage/processing:",
        "lagerung_zeilen": (
            "- Our articles should be processed within twelve months.",
            "- Storage and processing should take place at a room temperature of 18-20°C "
            "and a relative humidity of 40-60 %.",
        ),
        "agb": "Our general terms and conditions of sale, delivery and payment apply.",
        "eigentum": "All goods remain our property until paid in full.",
        "netto": "Net amount", "vat": "plus VAT ({satz}%)", "vat_exempt": "VAT",
        "endbetrag": "Total amount", "notes": "Notes",
    },
    "tr": {
        "title": "SİPARİŞ ONAYI", "lieferanschrift": "Teslimat adresi:",
        "nummer": "Onay No", "datum": "Onay tarihi",
        "bestellt_von": "Sipariş veren", "bestellt_am": "Sipariş tarihi", "referenz": "Referans",
        "kunden_nr": "Müşteri No", "ust_nr": "KDV No",
        "pos": "Poz.", "menge": "Miktar", "bezeichnung": "Ürün tanımı",
        "preis": "Fiyat/1.000", "gesamt": "Toplam fiyat",
        "bestellmenge": "Sipariş miktarı: {menge} adet",
        "lagerware": "Stok ürünü",
        "gewicht": "Net ağırlık/1.000 adet: {gewicht} kg",
        "warennummer": "GTİP: {nummer}",
        "hinweise": (
            "! Lütfen sipariş onayımızı dikkatlice kontrol ediniz! Burada gözden kaçan "
            "hatalar daha sonra şikâyet gerekçesi olarak kabul edilemez!",
            "! Lütfen güncel teslimat koşullarınızı (mal kabul saatleri, teslimat adresi, "
            "hidrolik lift vb.) bize her zaman bildiriniz. Eksik bilgiden veya Euro "
            "paletlerin değiştirilmemesinden doğan ek maliyetleri size yansıtmak zorunda "
            "kalacağız!",
            "! Ayıplı mallarda alıcının hakları: Üretimde az miktarda hatalı ürün "
            "kaçınılmazdır. Bu nedenle teslim edilen miktarın %3'üne kadarı genel olarak "
            "şikâyet konusu yapılamaz!",
        ),
        "lieferung": "Teslimat:", "liefertermin": "Teslim tarihi:",
        "termin": "Tahmini sevkiyat başlangıcı: {kw}. hafta",
        "zahlungsart": "Ödeme şekli:", "toleranzen": "Miktar toleransları:",
        "toleranz_unter": "- Ebat başına {grenze} adedin altındaki üretim malları: maks. {min} / {max} %",
        "toleranz_ab": "- Ebat başına {grenze} adet ve üzeri üretim malları: maks. {min} / {max} %",
        "toleranz_sonder": "- Özel düzenlemeler tarafımızca ürün tanımında açıkça onaylanır",
        "lagerung": "Depolama/İşleme:",
        "lagerung_zeilen": (
            "- Ürünlerimiz on iki ay içinde işlenmelidir.",
            "- Depolama ve işleme 18-20°C oda sıcaklığında ve %40-60 bağıl nemde yapılmalıdır.",
        ),
        "agb": "Genel satış, teslimat ve ödeme koşullarımız geçerlidir.",
        "eigentum": "Tüm mallar bedeli tamamen ödenene kadar mülkiyetimizde kalır.",
        "netto": "Net tutar", "vat": "KDV (%{satz})", "vat_exempt": "KDV",
        "endbetrag": "Genel toplam", "notes": "Notlar",
    },
}


def texte(sprache: str) -> dict:
    """Die Texte einer Sprache, unbekannt heisst Deutsch."""
    return LANG.get(sprache) or LANG["de"]


def stueck(zahl, sprache: str = "de") -> str:
    """20000 -> "20.000" (de/tr) bzw. "20,000" (en); leer oder 0 -> ""."""
    try:
        wert = int(round(float(zahl or 0)))
    except (TypeError, ValueError):
        return ""
    if not wert:
        return ""
    text = f"{wert:,}"
    return text if sprache == "en" else text.replace(",", ".")


def toleranz_zeilen(sprache: str) -> list:
    """Die drei Zeilen "Mengentoleranzen" aus `utils/mengentoleranz`."""
    t = texte(sprache)
    grenze = stueck(GRENZE, sprache)
    return [
        t["toleranz_unter"].format(grenze=grenze, min=f"{UNTER_GRENZE[0]:+d}",
                                   max=f"{UNTER_GRENZE[1]:+d}"),
        t["toleranz_ab"].format(grenze=grenze, min=f"{AB_GRENZE[0]:+d}",
                                max=f"{AB_GRENZE[1]:+d}"),
        t["toleranz_sonder"],
    ]


def render(*, confirmation, nummer, datum, kopf, absenderzeile, customer_name,
           customer_address, lieferanschrift_html, items_html, net_total, tax_total,
           gross_total, lieferung, liefer_kw, zahlungsart, notes_html, logo_html,
           company, company_info, primary, fracht_woerter,
           free_threshold=900, tax_rate=19.0, tax_exempt=False,
           tax_exemption_reason=None, language="de"):
    """HTML der Auftragsbestaetigung.

    ``kopf``: escaped ``bestellt_von``, ``bestellt_am``, ``referenz``,
    ``kunden_nr``, ``ust_nr``. ``company``: Anzeige der Firmendaten aus
    `_extract_company_display` (schon escaped), fuer die Fusszeile der
    Rechnung. ``liefer_kw``: Zahl oder ``None`` (dann bleibt die Zeile leer).
    ``fracht_woerter``: `pdf_service.fracht_texte` der Belegsprache.
    """
    t = texte(language)

    # Steuerzeile aus dem tatsaechlichen Steuerfall (AUDIT.md #17) - die AB ist
    # die Zusage an den Kunden und muss denselben Endbetrag nennen wie die
    # Rechnung danach. Der Befreiungsgrund aus `utils.tax` ist deutsch; auf
    # einer englischen oder tuerkischen AB steht das neutrale Wort (wie im
    # Angebot).
    if tax_exempt:
        vat_label = t["vat_exempt"]
        if tax_exemption_reason and language == "de":
            vat_label = tax_exemption_reason
    else:
        vat_label = t["vat"].format(satz=f"{float(tax_rate):g}")

    # Die Fracht steckt seit 2026-09-18 im Nettobetrag und steht als Position
    # in der Tabelle (CLAUDE.md 5.6b). Bei Frei Haus (`utils.pricing.ist_frei_haus`)
    # berechnet die AB nichts - der Hinweis darauf bleibt bei den Summen.
    frei_haus_html = ""
    if confirmation.get("transport_costs") and ist_frei_haus(confirmation, free_threshold, bestaetigt=True):
        frei_haus_html = (
            f'<tr><td>{fracht_woerter["transport"]}</td>'
            f'<td class="r">{betrag(0, language)} ({fracht_woerter["frei"]})</td></tr>'
        )

    kasten1 = kasten([(t["nummer"], nummer), (t["datum"], datum)])
    kasten2 = kasten([(t["bestellt_von"], kopf.get("bestellt_von", "")),
                      (t["bestellt_am"], kopf.get("bestellt_am", "")),
                      (t["referenz"], kopf.get("referenz", ""))])
    kasten3 = kasten([(t["kunden_nr"], kopf.get("kunden_nr", "")),
                      (t["ust_nr"], kopf.get("ust_nr", ""))])

    fuss = fusszeile(
        company_name=company.get("company_name", ""),
        company_street=company.get("company_street", ""),
        company_plz_city=company.get("company_plz_city", ""),
        company_phone=company.get("company_phone", ""),
        company_fax=company.get("company_fax", ""),
        company_email=company.get("company_email", ""),
        company_info=company_info, primary=primary,
    )

    hinweise = "".join(f"<p>{h}</p>" for h in t["hinweise"])
    termin = t["termin"].format(kw=liefer_kw) if liefer_kw else ""
    toleranzen = "".join(f"<div>{z}</div>" for z in toleranz_zeilen(language))
    lagerung = "".join(f"<div>{z}</div>" for z in t["lagerung_zeilen"])
    bemerkungen = (
        f'<div class="bemerkungen"><strong>{t["notes"]}:</strong><br>{notes_html}</div>'
        if notes_html else ""
    )

    return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>{t['title']} {nummer}</title>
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
                .anschriften {{ width: 100%; border-collapse: collapse; }}
                .anschriften td {{ vertical-align: top; padding: 0; }}
                .empfaenger {{ font-size: 11px; line-height: 1.5; height: 80px; width: 60%; }}
                .lieferanschrift {{ font-size: 11px; line-height: 1.5; width: 40%; }}
                .lieferanschrift .ll {{ font-size: 8.5px; font-weight: 700; margin-bottom: 2px; }}
                {brief_css(rand_oben=36)}
                h1 {{ font-size: 20px; font-weight: 700; margin: 16px 0 6px 0; letter-spacing: 0.3px; }}
                {KAESTEN_CSS}
                .positionen {{ width: 100%; border-collapse: collapse; margin-top: 30px; }}
                .positionen th {{ text-align: left; font-size: 11px; font-weight: 700; padding: 0 4px 2px 4px; border-bottom: 1.5px solid #111827; }}
                .positionen td {{ padding: 6px 4px 2px 4px; vertical-align: top; font-size: 10px; }}
                .positionen tr {{ page-break-inside: avoid; }}
                .positionen .r {{ text-align: right; white-space: nowrap; }}
                {ARTIKELNUMMER_CSS}
                .abstand {{ margin-top: 11px; }}
                .ende {{ margin-top: 16px; page-break-inside: avoid; }}
                .hinweise-ab {{ border-top: 1.5px solid #111827; padding-top: 4px; font-size: 10px; font-style: italic; }}
                .hinweise-ab p {{ margin: 0 0 2px 0; padding-left: 8px; text-indent: -8px; }}
                .angaben {{ width: 100%; border-collapse: collapse; margin-top: 4px; border-top: 1.5px solid #111827; }}
                .angaben td {{ padding: 2px 0; vertical-align: top; font-size: 10.5px; }}
                .angaben td div {{ padding-left: 8px; text-indent: -8px; }}
                .angaben .al {{ font-size: 8.5px; font-weight: 700; width: 140px; padding-left: 4px; }}
                .abschluss {{ width: 100%; border-collapse: collapse; margin-top: 6px; border-top: 1.5px solid #111827; }}
                .abschluss td {{ vertical-align: top; padding-top: 6px; }}
                .agb {{ font-size: 8px; line-height: 1.6; width: 62%; }}
                .summen {{ width: 100%; border-collapse: collapse; font-size: 11px; }}
                .summen td {{ padding: 1px 0; }}
                .summen .r {{ text-align: right; white-space: nowrap; }}
                .summen .endbetrag td {{ font-weight: 700; padding-top: 6px; padding-bottom: 3px; border-top: 1px solid #111827; border-bottom: 3px double #111827; }}
                .bemerkungen {{ margin-top: 18px; padding: 10px 12px; background: #f9fafb; border-left: 3px solid {primary}; font-size: 9px; line-height: 1.6; page-break-inside: avoid; }}
            </style>
        </head>
        <body>
            {FALZMARKEN_HTML}
            <div class="kopf">{logo_html}</div>
            <div class="fuss">{fuss}</div>

            <div class="absender">{absenderzeile}</div>
            <table class="anschriften">
                <tr>
                    <td class="empfaenger"><div class="fenster">{customer_name}<br>{customer_address}</div></td>
                    <td class="lieferanschrift"><div class="ll">{t['lieferanschrift']}</div>{lieferanschrift_html}</td>
                </tr>
            </table>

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
                        <th class="r" style="width: 10%;">{t['menge']}</th>
                        <th style="width: 56%;">{t['bezeichnung']}</th>
                        <th class="r" style="width: 14%;">{t['preis']}</th>
                        <th class="r" style="width: 14%;">{t['gesamt']}</th>
                    </tr>
                </thead>
                <tbody>{items_html}</tbody>
            </table>

            <div class="ende">
                <div class="hinweise-ab">{hinweise}</div>
                <table class="angaben">
                    <tr><td class="al">{t['lieferung']}</td><td>{lieferung}</td></tr>
                    <tr><td class="al">{t['liefertermin']}</td><td>{termin}</td></tr>
                    <tr><td class="al">{t['zahlungsart']}</td><td>{zahlungsart}</td></tr>
                    <tr><td class="al">{t['toleranzen']}</td><td>{toleranzen}</td></tr>
                    <tr><td class="al">{t['lagerung']}</td><td>{lagerung}</td></tr>
                </table>
                <table class="abschluss">
                    <tr>
                        <td class="agb">{t['agb']}<br>{t['eigentum']}</td>
                        <td>
                            <table class="summen">
                                <tr><td>{t['netto']}</td><td class="r">{betrag(net_total, language)}</td></tr>
                                <tr><td>{vat_label}</td><td class="r">{betrag(tax_total, language)}</td></tr>
                                {frei_haus_html}
                                <tr class="endbetrag"><td>{t['endbetrag']}</td><td class="r">{betrag(gross_total, language)}</td></tr>
                            </table>
                        </td>
                    </tr>
                </table>
            </div>
            {bemerkungen}
        </body>
        </html>
        """
