"""Mahnbrief-PDF (CLAUDE.md 5.6c) - ein Brief je Mahnlauf.

Aufbau nach den Mustern der Betreiberin ("Zahlungserinnerung KD 6507",
"Mahnung KD 7106"): Logo rechts oben, links die unterstrichene Absenderzeile
und darunter die Rechnungsanschrift des Kunden, rechts Ort und Datum, der
Titel, der Brieftext, "Kontoauszug" mit der Kundennummer und die Tabelle der
gemahnten Rechnungen, Zahlungsaufforderung mit Frist, Gruss, Unterschrift und
eine dreispaltige Fusszeile.

**Keine Mahngebuehr, keine Verzugszinsen** - beides hat die Betreiberin
gestrichen. Betraege im deutschen Format ohne Waehrungszeichen
("10.361,37"), wie in den Mustern.

Eine Vorlage fuer alles: der Mahnlauf, und - fuer Altbestand ohne Lauf - der
Brief zu genau einer Mahnung (`routes/invoices.py::get_dunning_pdf`).

Escaping: Kunde, Zeilen, Unterzeichner und Daten kommen **roh** und werden
hier escaped. ``firma`` sind die Firmendaten aus
`PDFService.set_company_info`/`_extract_company_display` - die sind dort
schon escaped, ``logo_html`` ist fertiges Markup.
"""
from datetime import date, datetime

from services.pdf_security import esc
from services.templates.brief import FALZMARKEN_HTML, brief_css, px
from utils.format import kunden_anzeige, number_de
from utils.tax import country_code

#: Die Texte je Mahnstufe (CLAUDE.md 5.6c), Stufe 1 und 2 woertlich aus den
#: Mustern der Betreiberin. Stufe 3 ist Stufe 2. Stufe 4 und 5 haben den
#: Aufbau von Stufe 2 und je einen zusaetzlichen Satz nach der
#: Zahlungsaufforderung (zur Pruefung durch die Betreiberin vorgelegt).
#: Nicht ohne Ruecksprache umformulieren.
#:
#: * ``einleitung``: Zeilen nach der Anrede; ``absatz``: Leerzeile zwischen
#:   Anrede und Einleitung (Stufe 2 im Muster).
#: * ``tabelle``: ``"voll"`` mit Netto und MwSt, ``"kurz"`` nur Brutto.
#: * ``aufforderung``: fett, ``{frist}`` ist das Datum.
_STUFE_2 = {
    "titel": "MAHNUNG",
    "einleitung": (
        "leider konnten wir noch keinen Geldeingang verzeichnen.",
        "Folgende Rechnungen sind zur Zahlung fällig:",
    ),
    "absatz": True,
    "tabelle": "kurz",
    "aufforderung": "Bitte zahlen Sie den offenen Betrag bis spätestens {frist}",
    "zusatz": None,
    "erledigt": ("Sollten Sie den Betrag bereits zur Zahlung angewiesen haben, "
                 "sehen Sie dieses Schreiben als erledigt an."),
}

TEXTE = {
    1: {
        "titel": "ZAHLUNGSERINNERUNG",
        "einleitung": (
            "sicher ist es Ihrer Aufmerksamkeit entgangen, dass folgende Rechnungen "
            "zur Zahlung fällig sind:",
        ),
        "absatz": False,
        "tabelle": "voll",
        "aufforderung": "Bitte zahlen Sie den offenen Betrag umgehend, bis spätestens {frist}",
        "zusatz": None,
        "erledigt": ("Sollten Sie den Betrag in der Zwischenzeit zur Zahlung angewiesen "
                     "haben, sehen Sie dieses Schreiben bitte als erledigt an."),
    },
    2: _STUFE_2,
    3: _STUFE_2,
    4: {
        **_STUFE_2,
        "titel": "LETZTE MAHNUNG",
        "zusatz": ("Dies ist unsere letzte Mahnung: Geht der Betrag bis zu diesem Datum "
                   "nicht bei uns ein, leiten wir ohne weitere Ankündigung rechtliche "
                   "Schritte ein."),
    },
    5: {
        **_STUFE_2,
        "titel": "MAHNUNG – RECHTLICHE SCHRITTE",
        "zusatz": ("Geht der Betrag bis zu diesem Datum nicht bei uns ein, übergeben wir "
                   "die Forderung ohne weitere Ankündigung an ein Inkassounternehmen bzw. "
                   "an unseren Rechtsanwalt."),
    },
}

ANREDE = "Sehr geehrte Damen und Herren,"
GRUSS = "Mit freundlichen Grüßen"

#: Anrede in der Unterschrift ("Frau N. Okuslu"); "keine" und leer: ohne.
ANREDE_WORT = {"frau": "Frau", "herr": "Herr"}


def stufe_des_briefs(stufen) -> int:
    """Die hoechste Stufe im Lauf, auf 1..5 begrenzt - nach ihr richten sich
    Titel, Text und Tabellenform. Die Spalte "Mahnstufe" zeigt je Zeile ihre
    eigene."""
    zahlen = []
    for s in stufen or ():
        try:
            zahlen.append(int(s))
        except (TypeError, ValueError):
            continue
    if not zahlen:
        return 1
    return max(min(TEXTE), min(max(zahlen), max(TEXTE)))


def unterzeichner_text(nutzer: dict | None) -> str:
    """"Frau N. Okuslu" - Anrede, Initial des Vornamens, Nachname.

    Ohne Anrede (oder ohne Nachnamen) "Vorname Nachname". Roh, escaped wird
    beim Einsetzen.
    """
    if not nutzer:
        return ""
    vor = str(nutzer.get("first_name") or "").strip()
    nach = str(nutzer.get("last_name") or "").strip()
    anrede = ANREDE_WORT.get(str(nutzer.get("salutation") or "").strip().lower())
    if anrede and nach:
        initial = f"{vor[0]}. " if vor else ""
        return f"{anrede} {initial}{nach}"
    return " ".join(filter(None, [vor, nach]))


def datum_text(wert) -> str:
    """TT.MM.JJJJ - ohne Rueckfall auf "heute": ein leeres Datum bleibt leer."""
    if not wert:
        return ""
    if isinstance(wert, (datetime, date)):
        return wert.strftime("%d.%m.%Y")
    try:
        return datetime.fromisoformat(str(wert).replace("Z", "+00:00")).strftime("%d.%m.%Y")
    except (TypeError, ValueError):
        return ""


def _zahl(wert) -> float:
    try:
        return float(wert or 0)
    except (TypeError, ValueError):
        return 0.0


def _ganzzahl(wert) -> str:
    try:
        return str(int(wert))
    except (TypeError, ValueError):
        return ""


def anschrift_zeilen(kunde: dict | None) -> list:
    """Rechnungsanschrift des Kunden, roh: Firma bzw. Name, Strasse, PLZ Ort
    und das Land - dieses nur ausserhalb Deutschlands (kein "D"-Praefix wie im
    Muster)."""
    kunde = kunde or {}
    adresse = kunde.get("billing_address") or {}
    strasse = adresse.get("street") or kunde.get("street") or kunde.get("address") or ""
    plz = adresse.get("postal_code") or kunde.get("postal_code") or ""
    ort = adresse.get("city") or kunde.get("city") or ""
    land = adresse.get("country") or kunde.get("country") or ""
    zeilen = [kunden_anzeige(kunde), strasse, " ".join(filter(None, [str(plz), str(ort)])).strip()]
    if land and country_code(land) != "DE":
        zeilen.append(land)
    return [str(z) for z in zeilen if z]


def fusszeile(ci: dict | None) -> str:
    """Drei Spalten, nur gesetzte Zeilen. ``ci`` ist schon escaped
    (`set_company_info`); ``tax_number`` ist dort die USt-IdNr., sonst die
    Steuernummer."""
    ci = ci or {}
    register = " ".join(filter(None, [ci.get("commercial_register"),
                                      ci.get("commercial_register_number")]))
    spalten = [
        [f"Geschäftsführer: {ci['managing_director']}" if ci.get("managing_director") else "",
         f"E Mail: {ci['email']}" if ci.get("email") else "",
         f"Handelsregister {register}" if register else ""],
        [f"Tel. {ci['phone']}" if ci.get("phone") else "",
         f"Fax {ci['fax']}" if ci.get("fax") else "",
         f"IBAN: {ci['iban']}" if ci.get("iban") else "",
         f"BIC/Swift: {ci['bic']}" if ci.get("bic") else ""],
        [f"Bankverbindung: {ci['bank_name']}" if ci.get("bank_name") else "",
         f"USt-Id-Nr.: {ci['tax_number']}" if ci.get("tax_number") else ""],
    ]
    if not any(z for spalte in spalten for z in spalte):
        return ""
    zellen = "".join(
        f'<td>{"<br>".join(z for z in spalte if z)}</td>' for spalte in spalten)
    return f'<table class="fuss"><tr>{zellen}</tr></table>'


def _tabelle(zeilen: list, form: str) -> str:
    """Die Rechnungen des Briefs mit Summenzeile; bei Teilzahlungen dazu
    "abzueglich bereits gezahlt" und "Offener Betrag"."""
    voll = form == "voll"
    kopf = ['<th class="l">Datum</th>', '<th class="l">Beleg-Nr.</th>']
    if voll:
        kopf += ['<th class="r">Netto</th>', '<th class="r">MwSt</th>']
    kopf += ['<th class="r">Brutto</th>', '<th></th>',
             '<th class="r">Tage offen</th>', '<th class="r">Mahnstufe</th>']

    netto = steuer = brutto = bezahlt = 0.0
    zeilen_html = ""
    for z in zeilen:
        n, s, b, p = (_zahl(z.get("netto")), _zahl(z.get("steuer")),
                      _zahl(z.get("brutto")), _zahl(z.get("bezahlt")))
        netto, steuer, brutto, bezahlt = netto + n, steuer + s, brutto + b, bezahlt + p
        zellen = [f'<td class="l">{esc(datum_text(z.get("datum")))}</td>',
                  f'<td class="l">{esc(z.get("beleg_nr"))}</td>']
        if voll:
            zellen += [f'<td class="r">{number_de(n)}</td>', f'<td class="r">{number_de(s)}</td>']
        zellen += [f'<td class="r">{number_de(b)}</td>', "<td></td>",
                   f'<td class="r">{esc(_ganzzahl(z.get("tage_offen")))}</td>',
                   f'<td class="r">{esc(_ganzzahl(z.get("stufe")))}</td>']
        zeilen_html += f"<tr>{''.join(zellen)}</tr>"

    vor_brutto = 4 if voll else 2
    rest = 3  # Luecke, Tage offen, Mahnstufe
    summe = ['<td class="l" colspan="2">Summen:</td>']
    if voll:
        summe += [f'<td class="r">{number_de(netto)}</td>', f'<td class="r">{number_de(steuer)}</td>']
    summe += [f'<td class="r">{number_de(brutto)}</td>', f'<td colspan="{rest}"></td>']
    fuss = f'<tr class="summe">{"".join(summe)}</tr>'
    if round(bezahlt, 2) > 0:
        fuss += (f'<tr class="zahlung"><td class="l" colspan="{vor_brutto}">abzüglich bereits gezahlt</td>'
                 f'<td class="r">{number_de(bezahlt)}</td><td colspan="{rest}"></td></tr>'
                 f'<tr class="summe"><td class="l" colspan="{vor_brutto}">Offener Betrag</td>'
                 f'<td class="r">{number_de(brutto - bezahlt)}</td><td colspan="{rest}"></td></tr>')

    # Feste Spaltenbreiten wie im Muster: Betraege dicht an der Belegnummer,
    # "Tage offen" und "Mahnstufe" am rechten Rand, dazwischen die Luecke.
    breiten = (11, 16, 12, 11, 12, 20, 9, 9) if voll else (12, 18, 14, 38, 9, 9)
    spalten = "".join(f'<col style="width: {b}%;">' for b in breiten)
    return (f'<table class="posten"><colgroup>{spalten}</colgroup>'
            f'<thead><tr>{"".join(kopf)}</tr></thead>'
            f'<tbody>{zeilen_html}</tbody><tfoot>{fuss}</tfoot></table>')


def render(*, firma: dict, kunde: dict | None, zeilen: list, datum, frist,
           unterzeichner: dict | None, primary: str) -> str:
    """HTML des Mahnbriefs.

    * ``firma``: ``company_name``, ``street``, ``plz_city``, ``city``,
      ``logo_html`` (aus `_extract_company_display`) und ``info`` - die ganzen
      Firmendaten (`company_info`, mit ``name`` = Firmenname und Rechtsform).
      Alles schon escaped.
    * ``zeilen``: je gemahnter Rechnung ``datum``, ``beleg_nr``, ``netto``,
      ``steuer``, ``brutto``, ``bezahlt`` (beim Anlegen des Laufs), ``tage_offen``
      und ``stufe`` (1..5).
    * ``datum``/``frist``: Datum des Laufs und Zahlungsfrist.
    * ``unterzeichner``: der Zugang, der den Lauf angelegt hat (``salutation``,
      ``first_name``, ``last_name``).
    """
    stufe = stufe_des_briefs(z.get("stufe") for z in zeilen)
    text = TEXTE[stufe]
    info = firma.get("info") or {}

    trenner = " /" if firma.get("street") or firma.get("plz_city") else ""
    adresse = " • ".join(filter(None, [firma.get("street"), firma.get("plz_city")]))
    absender = (f'<span class="firma">{firma.get("company_name") or ""}{trenner}</span> {adresse}'
                .strip())
    empfaenger = "<br>".join(esc(z) for z in anschrift_zeilen(kunde))
    ort_datum = ", ".join(filter(None, [firma.get("city"), esc(datum_text(datum))]))

    kundennummer = esc((kunde or {}).get("customer_number"))
    konto = f'<span class="konto-nr">Konto : {kundennummer}</span>' if kundennummer else ""

    einleitung = "<br>".join(text["einleitung"])
    if text["absatz"]:
        brieftext = f"<p>{ANREDE}</p><p>{einleitung}</p>"
    else:
        brieftext = f"<p>{ANREDE}<br>{einleitung}</p>"

    aufforderung = text["aufforderung"].format(frist=esc(datum_text(frist)))
    zusatz = f'<p>{text["zusatz"]}</p>' if text.get("zusatz") else ""
    unterschrift = esc(unterzeichner_text(unterzeichner))

    return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>{text['titel']}</title>
            <style>
                @page {{
                    size: A4;
                    margin: 15mm 15mm 32mm 25mm;
                    @bottom-left {{ content: element(fuss); vertical-align: top; width: 100%; }}
                }}
                body {{ font-family: Arial, Helvetica, sans-serif; font-size: 10.5px; line-height: 1.5; color: #111827; margin: 0; padding: 0; }}
                .fuss {{ position: running(fuss); width: 100%; border-collapse: collapse; font-size: 7.5px; line-height: 1.35; color: #111827; }}
                .fuss td {{ vertical-align: top; width: 33.3%; padding: 0 6px 0 0; }}
                .logo {{ text-align: right; height: 62px; }}
                .absender {{ font-size: 7.5px; text-decoration: underline; margin-top: 28px; margin-bottom: 4px; }}
                .absender .firma {{ color: {primary}; font-weight: 700; }}
                .empfaenger {{ font-size: 11.5px; line-height: 1.45; min-height: 95px; }}
                {brief_css(rand_oben=15, davor=px(62))}
                .ort-datum {{ text-align: right; font-size: 11px; margin-top: 18px; }}
                h1 {{ font-size: 21px; font-weight: 700; margin: 34px 0 14px 0; letter-spacing: 0.2px; }}
                .brief p {{ margin: 0 0 10px 0; }}
                .konto {{ margin-top: 22px; font-size: 11px; }}
                .konto strong {{ font-size: 12px; margin-right: 8px; }}
                .posten {{ width: 100%; border-collapse: collapse; table-layout: fixed; margin-top: 6px; font-size: 9.5px; }}
                .posten th {{ font-weight: 400; padding: 2px 4px; border-bottom: 1px solid #111827; white-space: nowrap; }}
                .posten td {{ padding: 2px 4px; white-space: nowrap; }}
                .posten tbody tr:last-child td {{ border-bottom: 1.5px solid #111827; }}
                .posten tbody tr {{ page-break-inside: avoid; }}
                .posten .l {{ text-align: left; }}
                .posten .r {{ text-align: right; }}
                .posten .summe td {{ font-weight: 700; padding-top: 3px; }}
                .brief p.aufforderung {{ font-weight: 700; margin: 26px 0 10px 0; }}
                .gruss {{ margin-top: 26px; }}
                .unterschrift {{ margin-top: 18px; }}
                .unterschrift strong {{ display: block; }}
            </style>
        </head>
        <body>
            {FALZMARKEN_HTML}
            {fusszeile(info)}
            <div class="logo">{firma.get('logo_html') or ''}</div>

            <div class="absender">{absender}</div>
            <div class="empfaenger fenster">{empfaenger}</div>

            <div class="ort-datum">{ort_datum}</div>

            <h1>{text['titel']}</h1>
            <div class="brief">{brieftext}</div>

            <div class="konto"><strong>Kontoauszug</strong>{konto}</div>
            {_tabelle(zeilen, text['tabelle'])}

            <div class="brief">
                <p class="aufforderung">{aufforderung}</p>
                {zusatz}
                <p>{text['erledigt']}</p>
            </div>

            <div class="gruss">{GRUSS}</div>
            <div class="unterschrift"><strong>{info.get('name') or ''}</strong>{unterschrift}</div>
        </body>
        </html>
        """
