"""
Email Service - Centralized email sending via Resend
Supports: Anschreiben zu Angebot, Auftragsbestaetigung und Rechnung,
Einkaufsanfrage und Bestellung an den Lieferanten (CLAUDE.md 5.9c),
plain text mails
"""
from utils.format import MASS_WOERTER, mass_fehlt, masse_text
from utils.mail_guard import clean_text_block, nur_domain
import logging
import os
import asyncio
import html as _html
import string
import resend
from typing import Optional, List
from datetime import datetime

from services import template_renderer
from services.pdf_service import EXTRA_DIM_FIELDS, extra_dim_label
from utils.attachments import attachment_label, filter_attachments_by_file_ids
from utils.rpt import TRENNER as RPT_TRENNER, rpt_teile

logger = logging.getLogger(__name__)


def _e(wert) -> str:
    """Ein gespeicherter Wert, sicher fuer das Mail-HTML (AUDIT.md #72).

    Fix #7 hat den Freitext des Versanddialogs escaped; die Werte aus der
    Datenbank - Produktname, Artikelnummer, Konditionen, Optionslabels,
    Schmueckungen, Firmenname - liefen weiter roh in die f-Strings. Wer
    Stammdaten pflegen darf, konnte so Markup in jede Mail setzen, die ein
    Kollege spaeter verschickt, und in die Vorschau im Dialog.
    """
    if wert is None:
        return ""
    return _html.escape(str(wert))


def _rpt_preis_mail(preis) -> str:
    """Der Preis einer RPT-Angabe in der Einkaufsanfrage-Mail, wie bisher
    ("30.00 €/1000"). Das Bestell-PDF schreibt ihn in der Belegsprache."""
    return f"{float(preis):.2f} €/1000"


def _rpt_zeile_mail(rpt: dict) -> str:
    """Eine RPT-Angabe als Mailzeile - Teile und Reihenfolge aus `utils.rpt`,
    gemeinsam mit dem Bestell-PDF (CLAUDE.md 5.5g)."""
    return RPT_TRENNER.join(_e(teil) for teil in rpt_teile(rpt, _rpt_preis_mail))


#: Die Einzelfelder einer RPT-Angabe aus der Zeit vor ``rpt_infos`` (Altbestand,
#: im heutigen Code schreibt sie niemand) -> Schluessel einer ``RptInfo``.
RPT_ALTFELDER = {"rpt_order_number": "order_number", "rpt_date": "date",
                 "rpt_quantity": "quantity", "rpt_price_per_1000": "price_per_1000"}


def _rpt_altfelder(pos: dict) -> str:
    """RPT-Zeile einer Position **ohne** ``rpt_infos`` - nur aus den
    ``rpt_``-Einzelfeldern.

    Bis 2026-11-25 las dieser Rueckfall ``order_number``, ``date``,
    ``quantity`` und ``sales_price_per_1000`` der Position. Das sind keine
    Angaben zur letzten Bestellung: Tagesdatum (Vorgabe beider Formulare),
    Anfragemenge und **Verkaufspreis**. Jede Anfrage ohne RPT-Angabe - aus dem
    Formular der Einkaufsanfrage („Nachbestellen“ mit dem Festpreis der
    Lagerware) wie aus einer Verkaufsanfrage - zeigte dem Lieferanten so
    „25.11.2026 – 10.000 – 100.00 €/1000“. ``order_number`` an der Position
    ist nur ein Spiegel der ersten RPT-Angabe (`useSalesInquiries`), den es
    ohne ``rpt_infos`` nicht geben sollte - nach dem Loeschen der Angabe
    bliebe er veraltet stehen; er zaehlt deshalb ebenfalls nicht.
    """
    alt = {ziel: pos.get(quelle) for quelle, ziel in RPT_ALTFELDER.items()}
    if not any(alt.values()):
        return ""
    return _rpt_zeile_mail(alt)


# ============================================================================
# KUNDENMAIL: ANREDE, TEXTE, SIGNATUR (CLAUDE.md 5.9c)
# ============================================================================

#: Anrede je Sprache. ``{name}`` ist der (escapte) Nachname.
ANREDEN = {
    "de": {"frau": "Sehr geehrte Frau {name}", "herr": "Sehr geehrter Herr {name}",
           "neutral": "Sehr geehrte Damen und Herren"},
    "en": {"frau": "Dear Ms {name}", "herr": "Dear Mr {name}",
           "neutral": "Dear Sir or Madam"},
    "tr": {"frau": "Sayın {name} Hanım", "herr": "Sayın {name} Bey",
           "neutral": "Sayın Yetkili"},
}

#: Die Textbausteine der Angebots- und AB-Mail, je Belegart und Sprache.
#: Mit dem Betreiber abgestimmt (2026-10-13) - nicht ohne Ruecksprache aendern.
KUNDENMAIL = {
    "quote": {
        "de": {"einleitung": "vielen Dank für Ihre Anfrage. Anbei erhalten Sie unser freibleibendes Angebot.",
               "schluss": "Bei Rückfragen stehen wir Ihnen jederzeit gerne zur Verfügung.",
               "gruss": "Mit freundlichen Grüßen"},
        "en": {"einleitung": "thank you for your enquiry. Please find attached our non-binding quotation.",
               "schluss": "Should you have any questions, please do not hesitate to contact us.",
               "gruss": "Kind regards"},
        "tr": {"einleitung": "talebiniz için teşekkür ederiz. Bağlayıcı olmayan teklifimizi ekte bulabilirsiniz.",
               "schluss": "Sorularınız için her zaman hizmetinizdeyiz.",
               "gruss": "Saygılarımızla"},
    },
    "confirmation": {
        "de": {"einleitung": "vielen Dank für Ihre Bestellung, anbei die gewünschte Auftragsbestätigung.",
               "schluss": "Wir bitten um genaue Prüfung. Spätere Beanstandungen können leider nicht akzeptiert werden.",
               "gruss": "Mit freundlichen Grüßen"},
        "en": {"einleitung": "thank you for your order. Please find attached your order confirmation.",
               "schluss": "We kindly ask you to check it carefully. Later complaints cannot be accepted.",
               "gruss": "Kind regards"},
        "tr": {"einleitung": "siparişiniz için teşekkür ederiz, talep ettiğiniz sipariş onayı ektedir.",
               "schluss": "Lütfen dikkatle kontrol edin. Sonraki itirazlar kabul edilemez.",
               "gruss": "Saygılarımızla"},
    },
    # Platzhalter: {marke} {nummer} {datum} {mail} {telefon}, alle escaped
    # (`rechnungsfelder`). Der Rueckfrage-Satz hat drei Formen: beide Wege,
    # nur die Mail, nur das Telefon - ohne beide entfaellt er.
    "invoice": {
        "de": {"einleitung": "herzlichen Dank für Ihre Bestellung bei {marke}!",
               "beleg": "Anbei erhalten Sie Ihre Rechnung {nummer} vom {datum}.",
               "schluss": {
                   "beide": "Bei Rückfragen stehen wir Ihnen gerne unter {mail} oder unter {telefon} zur Verfügung.",
                   "mail": "Bei Rückfragen stehen wir Ihnen gerne unter {mail} zur Verfügung.",
                   "telefon": "Bei Rückfragen stehen wir Ihnen gerne unter {telefon} zur Verfügung.",
               },
               "gruss": "Mit freundlichen Grüßen"},
        "en": {"einleitung": "thank you very much for your order with {marke}!",
               "beleg": "Please find attached your invoice {nummer} dated {datum}.",
               "schluss": {
                   "beide": "Should you have any questions, please contact us at {mail} or on {telefon}.",
                   "mail": "Should you have any questions, please contact us at {mail}.",
                   "telefon": "Should you have any questions, please contact us on {telefon}.",
               },
               "gruss": "Kind regards"},
        "tr": {"einleitung": "{marke}'e verdiğiniz sipariş için çok teşekkür ederiz!",
               "beleg": "{datum} tarihli {nummer} numaralı faturanız ektedir.",
               "schluss": {
                   "beide": "Sorularınız için {mail} adresinden veya {telefon} numarasından bize ulaşabilirsiniz.",
                   "mail": "Sorularınız için {mail} adresinden bize ulaşabilirsiniz.",
                   "telefon": "Sorularınız için {telefon} numarasından bize ulaşabilirsiniz.",
               },
               "gruss": "Saygılarımızla"},
    },
}

#: Stammadressen des Kunden, ueber die der Kunde selbst angesprochen wird.
#: `email` fuehrt das Modell nicht; Altbestand kann es tragen, und der
#: Versand-Dialog bietet es an erster Stelle an.
KUNDEN_STAMMADRESSEN = ("email", "email_order_confirmation", "email_invoices")

#: Anreden, die einen Namen tragen. "keine" und leer heissen: neutral.
PERSOENLICHE_ANREDEN = ("frau", "herr")


# ============================================================================
# LIEFERANTENMAIL: EINKAUFSANFRAGE UND BESTELLUNG (CLAUDE.md 5.9c)
# ============================================================================

#: Anrede an den Lieferanten, je Sprache, **mit** Komma - es gehoert zur Form
#: („Ahmet Bey, merhaba,“). Tuerkisch spricht mit dem Vornamen an, Deutsch und
#: Englisch mit dem Nachnamen. Mit dem Betreiber abgestimmt (2026-10-13).
LIEFERANTEN_ANREDEN = {
    "de": {"frau": "Guten Tag Frau {nachname},", "herr": "Guten Tag Herr {nachname},",
           "neutral": "Guten Tag,"},
    "en": {"frau": "Dear Ms {nachname},", "herr": "Dear Mr {nachname},",
           "neutral": "Hello,"},
    "tr": {"frau": "{vorname} Hanım, merhaba,", "herr": "{vorname} Bey, merhaba,",
           "neutral": "Merhaba,"},
}

#: Die Textbausteine der Einkaufsanfrage und der Bestellung, je Sprache.
#: Mit dem Betreiber abgestimmt (2026-10-13) - nicht ohne Ruecksprache aendern.
#: Platzhalter der Bestellung: {nummer} (Bestellnummer), {datum}
#: (Versanddatum, `belegdatum`). Ohne Versanddatum entfaellt ``termin``.
LIEFERANTENMAIL = {
    "inquiry": {
        "de": {"einleitung": "für die folgenden Beutel bitte ich um Ihr Preisangebot und den Versandtermin:",
               "schluss": "Vielen Dank im Voraus.",
               "gruss": "Mit freundlichen Grüßen"},
        "en": {"einleitung": "please quote your price and shipping date for the following bags:",
               "schluss": "Thank you in advance.",
               "gruss": "Kind regards"},
        "tr": {"einleitung": "aşağıdaki torbalar için fiyat teklifinizi ve sevk tarihini belirtmenizi rica ediyorum.",
               "schluss": "Şimdiden teşekkür ederiz.",
               "gruss": "İyi çalışmalar"},
    },
    "order": {
        "de": {"einleitung": "anbei unsere Bestellung {nummer}.",
               "termin": "Bitte nehmen Sie sie so in die Produktion, dass sie am {datum} bei Ihnen versandt wird.",
               "schluss": "Vielen Dank im Voraus.",
               "gruss": "Mit freundlichen Grüßen"},
        "en": {"einleitung": "please find attached our order {nummer}.",
               "termin": "Please schedule production so that it ships from your site on {datum}.",
               "schluss": "Thank you in advance.",
               "gruss": "Kind regards"},
        "tr": {"einleitung": "{nummer} numaralı siparişimiz ektedir.",
               "termin": "{datum} tarihinde sizden sevk edilecek şekilde üretime alınmasını rica ediyorum.",
               "schluss": "Şimdiden teşekkür ederiz.",
               "gruss": "İyi çalışmalar"},
    },
}

#: Ueberschrift des Hinweisblocks der Bestellung (Laufzettel-Hinweise und
#: Bemerkungen, CLAUDE.md 5.13) - wie vor 2026-10-13.
HINWEIS_TITEL = {"de": "Anmerkungen", "en": "Notes", "tr": "Notlar"}

class _LeerWennFehlt(dict):
    def __missing__(self, schluessel):
        return ""


def _klein(adresse) -> str:
    return str(adresse or "").strip().lower()


def _angesprochene_person(stamm, empfaenger_emails, *, interne=(), stammfelder=()):
    """Die Person hinter **genau einem** externen Empfaenger, sonst ``None``.

    Adressen aus ``interne`` zaehlen nicht mit, Gross/Klein egal. Gehoert die
    Adresse genau einem Ansprechpartner des Stammsatzes, ist er es; gehoert sie
    mehreren (Sammeladresse), niemand. Gehoert sie keinem, aber einem der
    ``stammfelder``, ist es der Stammsatz selbst - beim Kunden die
    Stammadressen, beim Lieferanten gibt es den Fall nicht (``stammfelder=()``).
    """
    if not stamm:
        return None
    intern = {_klein(a) for a in (interne or ())}
    extern = []
    for adresse in empfaenger_emails or ():
        klein = _klein(adresse)
        if klein and klein not in intern and klein not in extern:
            extern.append(klein)
    if len(extern) != 1:
        return None
    adresse = extern[0]

    treffer = [k for k in (stamm.get("contacts") or [])
               if isinstance(k, dict) and _klein(k.get("email")) == adresse]
    if treffer:
        return treffer[0] if len(treffer) == 1 else None
    if any(_klein(stamm.get(feld)) == adresse for feld in stammfelder):
        return stamm
    return None


def _anrede_aus(formen: dict, person) -> str:
    """Die Anrede aus ``formen`` (``frau``/``herr``/``neutral``) fuer ``person``.

    Persoenlich nur mit Anrede Frau/Herr und jedem Namen, den die Form braucht
    (``{name}``/``{nachname}``: Nachname, ``{vorname}``: Vorname); fehlt einer,
    die neutrale Form. Namen escaped.
    """
    neutral = formen["neutral"]
    if not person:
        return neutral
    form = person.get("salutation")
    if form not in PERSOENLICHE_ANREDEN:
        return neutral
    werte = {"vorname": str(person.get("first_name") or "").strip(),
             "nachname": str(person.get("last_name") or "").strip()}
    werte["name"] = werte["nachname"]
    vorlage = formen[form]
    noetig = {feld for _, feld, _, _ in string.Formatter().parse(vorlage) if feld}
    if not all(werte.get(feld) for feld in noetig):
        return neutral
    return vorlage.format(**{k: _e(v) for k, v in werte.items()})


def anrede(kunde, empfaenger_emails, language: str = "de", *, interne=()) -> str:
    """Die Anrede der Kundenmail, HTML-sicher, ohne Komma.

    Persoenlich nur, wenn **genau ein** externer Empfaenger angegeben ist
    (Adressen aus ``interne`` zaehlen nicht mit, Gross/Klein egal) und

    1. seine Adresse genau einem Ansprechpartner des Kunden gehoert, der eine
       Anrede (Frau/Herr) und einen Nachnamen hat, oder
    2. sie keinem Ansprechpartner gehoert, aber eine Stammadresse des Kunden
       ist und der Kunde selbst Anrede und Nachnamen hat.

    Sonst - mehrere Empfaenger, keine oder "keine" Anrede, unbekannte Adresse,
    eine Adresse mehrerer Ansprechpartner - die neutrale Form. Eine falsche
    persoenliche Anrede waere schlimmer als eine allgemeine.
    """
    formen = ANREDEN.get(language) or ANREDEN["de"]
    return _anrede_aus(formen, _angesprochene_person(
        kunde, empfaenger_emails, interne=interne, stammfelder=KUNDEN_STAMMADRESSEN))


def anrede_fuer(person, language: str = "de") -> str:
    """Die Anrede an eine bekannte Person (Kunde oder Ansprechpartner),
    HTML-sicher, ohne Komma - dieselben Formen und dieselbe Regel wie
    :func:`anrede`, nur ohne den Umweg ueber die Empfaengeradressen. Das
    Angebots-PDF (CLAUDE.md 5.5i) kennt keinen Empfaenger. Ohne Anrede
    Frau/Herr oder ohne Nachnamen die neutrale Form."""
    formen = ANREDEN.get(language) or ANREDEN["de"]
    return _anrede_aus(formen, person if isinstance(person, dict) else None)


def anrede_lieferant(lieferant, empfaenger_emails, language: str = "de", *, interne=()) -> str:
    """Die Anrede der Einkaufsanfrage und der Bestellung, HTML-sicher, **mit**
    Komma (CLAUDE.md 5.9c, „Einkaufsanfrage und Bestellung“).

    Dieselbe Regel wie :func:`anrede`, mit einem Unterschied: eine
    Stammadresse des Lieferanten (`email_inquiries`, `email_orders`,
    `email_print_data`, `email`) ist ein Sammelpostfach und fuehrt zur
    neutralen Form - der Lieferant hat keine Anrede. Persoenlich nur ueber
    genau einen Ansprechpartner (``contacts[]``) mit Anrede Frau/Herr; auf
    Tuerkisch mit dem **Vornamen** („Ahmet Bey, merhaba,“), sonst mit dem
    Nachnamen. Steht eine Stammadresse zugleich an genau einem
    Ansprechpartner, gilt er - wie beim Kunden.
    """
    formen = LIEFERANTEN_ANREDEN.get(language) or LIEFERANTEN_ANREDEN["de"]
    return _anrede_aus(formen, _angesprochene_person(
        lieferant, empfaenger_emails, interne=interne))


def _feld(quelle, name):
    if quelle is None:
        return None
    if isinstance(quelle, dict):
        return quelle.get(name)
    return getattr(quelle, name, None)


def signatur(user, company_settings=None) -> str:
    """Die Signatur des Absenders als HTML, escaped, Umbrueche als ``<br>``.

    Steht am Nutzer ``email_signature``, gilt sie unveraendert (nicht
    uebersetzt). Sonst der Rueckfall: Vor- und Nachname des Nutzers,
    Firmenname, Telefon, E-Mail und Website aus den Firmendaten - nur, was
    gesetzt ist. Leer, wenn es gar nichts gibt.
    """
    eigene = str(_feld(user, "email_signature") or "").strip()
    if eigene:
        return clean_text_block(eigene)

    firma = company_settings or {}
    name = " ".join(filter(None, (str(_feld(user, f) or "").strip()
                                  for f in ("first_name", "last_name"))))
    zeilen = [name] + [str(firma.get(f) or "").strip()
                       for f in ("company_name", "phone", "email", "website")]
    return "<br>".join(_e(z) for z in zeilen if z)


def belegdatum(wert, language: str = "de") -> str:
    """Ein Belegdatum als Text: de/tr ``TT.MM.JJJJ``, en ``DD/MM/YYYY``.

    Wie das Rechnungs-PDF (`pdf_service._safe_date`): das gespeicherte Datum,
    ohne Umrechnung der Zeitzone - Mail und PDF nennen denselben Tag. Ein
    Text, der kein ISO-Datum ist, bleibt stehen, wie er ist.
    """
    if isinstance(wert, str):
        text = wert.strip()
        if not text:
            return ""
        try:
            wert = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return text
    if hasattr(wert, "strftime"):
        return wert.strftime("%d/%m/%Y" if language == "en" else "%d.%m.%Y")
    return ""


def rechnungsfelder(invoice: dict, company_settings=None, language: str = "de") -> dict:
    """Die Platzhalter der Rechnungs-Mail (CLAUDE.md 5.9c), noch unescaped.

    - ``marke``: ``brand_name`` der Firmendaten, sonst ``company_name``
    - ``nummer``: die Rechnungsnummer
    - ``datum``: ``invoice_date``, sonst ``created_at`` (:func:`belegdatum`)
    - ``mail``: ``invoice_email``, sonst ``email`` der Firmendaten
    - ``telefon``: ``phone`` der Firmendaten
    """
    firma = company_settings or {}
    invoice = invoice or {}

    def text(wert):
        return str(wert or "").strip()

    return {
        "marke": text(firma.get("brand_name")) or text(firma.get("company_name")),
        "nummer": text(invoice.get("invoice_number")),
        "datum": belegdatum(invoice.get("invoice_date") or invoice.get("created_at"), language),
        "mail": text(firma.get("invoice_email")) or text(firma.get("email")),
        "telefon": text(firma.get("phone")),
    }


def vorschau_mit_logo(html: str, inline_anhaenge=()) -> str:
    """Fuer eine Vorschau: jedes ``cid:`` der mitgegebenen Inline-Anhaenge als
    ``data:``-URI (CLAUDE.md 5.9c, „Mail-Signaturen“).

    Ein ``cid:`` kann der Browser nicht aufloesen, der Dialog zeigte sonst ein
    leeres Bild. Nur fuer die Vorschau-Antwort - die Mail selbst behaelt den
    ``cid:``-Verweis und das Bild als Inline-Anhang.
    """
    html = html or ""
    for anhang in inline_anhaenge or ():
        cid, inhalt = anhang.get("content_id"), anhang.get("content")
        if cid and inhalt:
            typ = anhang.get("content_type") or "image/png"
            html = html.replace(f"cid:{cid}", f"data:{typ};base64,{inhalt}")
    return html


def _mail_dokument(rumpf: str) -> str:
    """Der Rahmen aller Anschreiben: schlichtes HTML, Arial 10pt, max. 600 px."""
    return f"""<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"></head>
<body style="font-family: Arial, sans-serif; font-size: 10pt; line-height: 1.5; color: #333; max-width: 600px;">
{rumpf}
</body>
</html>"""


class EmailService:
    """Centralized email sending service using Resend"""
    
    def __init__(self):
        self.api_key = os.environ.get('RESEND_API_KEY')
        # `or` statt Vorgabewert: beide Compose-Dateien setzen die Variable
        # leer, wenn sie fehlt (AUDIT.md #71) - `get(..., vorgabe)` lieferte
        # dann "" als Absender.
        self.sender_email = os.environ.get('SENDER_EMAIL') or 'onboarding@resend.dev'
        self.company_name = "Business Central"
        # Template-Map (pre-loaded by caller via set_templates_data)
        # Schema: {"<tpl_id>:<version>": {...}, "<tpl_id>:latest": {...}}
        self._templates_map: dict = {}

        if self.api_key:
            resend.api_key = self.api_key

    def set_templates_data(self, templates_map: dict = None):
        """Provide pre-loaded Product-Templates for dynamic spec rendering."""
        self._templates_map = templates_map or {}

    def _build_template_specs_html(self, item: dict, language: str, show_alternatives: bool = False) -> List[str]:
        """Return a list of ``<b>Label:</b> value`` lines for an item's template values."""
        return template_renderer.build_template_specs_html(
            item, self._templates_map, language, show_alternatives=show_alternatives,
            decorations=item.get("decorations"),
        )

    @staticmethod
    def _decorate(src: dict, key: str, value: str) -> str:
        """Schmückung ("Schmücken") an einen Kernfeld-Wert anhängen.

        Gleiche Semantik wie ``pdf_service._decorate``: Original bleibt stehen,
        der kundenspezifische Zusatz kommt dahinter.
        """
        if not value:
            return value
        extra = (src.get("decorations") or {}).get(key)
        return f"{value} {_e(extra)}" if extra else value
    
    def _format_number(self, value: int) -> str:
        """Format number with German thousands separator"""
        return f"{value:,}".replace(",", ".")
    
    def set_company_name(self, name: str):
        """Firmenname fuer `text_to_html_email` und den Rueckfall-Absender.

        Die Versender setzen ihn seit 2026-11-26 nicht mehr: der Absender kommt
        je Aufruf ueber ``absender`` (`services/absender.py`), ein Zustand am
        Singleton ist bei gleichzeitigen Anfragen nicht sicher."""
        self.company_name = name
    
    def _format_sender(self) -> str:
        """Rueckfall ohne ``absender``: Firmenname und Versandadresse."""
        return f"{self.company_name} <{self.sender_email}>"
    
    async def send_email(
        self,
        to,                      # str | List[str]
        subject: str,
        html_content: str,
        attachments: List[dict] = None,
        cc=None,                 # str | List[str]
        bcc=None,                # str | List[str]
        inline_attachments: List[dict] = None,
        absender=None,           # services.absender.Absender
    ) -> dict:
        """
        Send email via Resend API

        Args:
            to: Empfaengeradresse oder **Liste** von Adressen. Mehrere landen
                gemeinsam im To-Feld und sehen einander.
            subject: Email subject
            html_content: HTML body content
            attachments: List of attachments [{"filename": "...", "content": bytes}]
            cc: CC recipient
            bcc: BCC recipient
            inline_attachments: Bilder, auf die das HTML per ``cid:`` zeigt
                (``{filename, content (Base64), content_type, content_id}``),
                etwa das Logo der Mail-Signatur. Getrennt von
                ``attachments``, damit der Aufrufer sie nicht ins
                Versandprotokoll schreibt - sie sind Teil der Mail, kein
                gewaehlter Anhang. Resend bekommt beide in einer Liste.
            absender: `services.absender.Absender` (seit 2026-11-26) - From-Kopf
                und Antwortadresse des versendenden Mitarbeiters. Jeder
                Versender unter ``routes/`` gibt ihn mit
                (`helpers/versand.absender_des_nutzers`); ohne ihn gilt der
                alte Kopf aus Firmenname und Versandadresse. Traegt er einen
                SMTP-Zugang (``absender.smtp``), geht die Mail ueber
                `services.smtp_versand` statt ueber Resend.

        Returns:
            dict with success status and message/error
        """
        # Eigenes Postfach (Weg SMTP, seit 2026-12-01, CLAUDE.md 5.9a): traegt
        # der Absender einen Zugang, geht die Mail **nur** dort hinaus. Kein
        # stiller Rueckfall auf Resend - auch nicht, wenn SMTP scheitert.
        if absender is not None and getattr(absender, "smtp", None) is not None:
            from services import smtp_versand
            return await smtp_versand.senden(
                absender=absender, to=to, subject=subject, html_content=html_content,
                attachments=attachments, cc=cc, bcc=bcc,
                inline_attachments=inline_attachments)

        if not self.api_key:
            # `reason` ist die maschinenlesbare Unterscheidung fuer den
            # Aufrufer (AUDIT.md #16): fehlende Einrichtung ist etwas anderes
            # als ein gescheiterter Versand und verdient einen eigenen Status.
            logger.error("E-Mail-Versand nicht moeglich: RESEND_API_KEY fehlt")
            return {"success": False, "reason": "not_configured",
                    "error": "RESEND_API_KEY not configured"}
        
        # `to` darf eine einzelne Adresse oder eine Liste sein. Mehrere
        # Adressen landen **gemeinsam im To-Feld**: sie gehoeren zum selben
        # Haus und sollen einander sehen (CLAUDE.md 5.9b). Verschiedene Firmen
        # buendelt der Aufrufer nicht - das entscheidet er, nicht dieser Dienst.
        empfaenger = [to] if isinstance(to, str) else [a for a in (to or []) if a]
        if not empfaenger:
            return {"success": False, "reason": "send_failed",
                    "error": "Kein Empfaenger angegeben"}
        anzeige = ", ".join(empfaenger)

        try:
            params = {
                "from": absender.from_kopf if absender else self._format_sender(),
                "to": empfaenger,
                "subject": subject,
                "html": html_content
            }
            # Antworten an den Mitarbeiter (CLAUDE.md 5.9a).
            if absender and absender.reply_to:
                params["reply_to"] = absender.reply_to

            if cc:
                params["cc"] = [cc] if isinstance(cc, str) else list(cc)
            if bcc:
                params["bcc"] = [bcc] if isinstance(bcc, str) else list(bcc)
            
            alle_anhaenge = list(attachments or []) + [dict(a) for a in (inline_attachments or [])]
            if alle_anhaenge:
                params["attachments"] = alle_anhaenge

            result = await asyncio.to_thread(resend.Emails.send, params)
            
            return {
                "success": True,
                "message": f"E-Mail an {anzeige} gesendet",
                "recipients": empfaenger,
                "email_id": result.get('id')
            }

        except Exception as e:
            # Ins Log nur die Domains (AUDIT.md #113): Adressen - auch die in
            # der Fehlermeldung des Dienstes - sind personenbezogen, und das
            # Container-Log hat keine Loeschfrist. Kein Traceback: er traegt
            # dieselbe Meldung noch einmal. Der Aufrufer bekommt die Meldung
            # ungekuerzt; sie landet als Fehlertext in der Oberflaeche.
            logger.error("E-Mail an %s fehlgeschlagen: %s: %s",
                         nur_domain(anzeige), type(e).__name__, nur_domain(e)[:500])
            return {"success": False, "reason": "send_failed", "error": str(e)[:300]}
    
    # =========================================================================
    # ANGEBOT UND AUFTRAGSBESTAETIGUNG AN DEN KUNDEN (CLAUDE.md 5.9c)
    # =========================================================================

    def generate_customer_email_html(
        self,
        belegart: str,
        customer_data: dict = None,
        language: str = "de",
        custom_message: str = "",
        *,
        empfaenger=(),
        signatur_html: str = "",
        interne=(),
        felder: dict = None,
    ) -> str:
        """Anschreiben zu Angebot (``belegart="quote"``), AB (``"confirmation"``)
        oder Rechnung (``"invoice"``).

        Seit 2026-10-13 ein reines Anschreiben: Anrede, Einleitung, Freitext
        aus dem Versand-Dialog, Schlusssatz, Grussformel, Signatur. Belegdaten,
        Positionen, Nettosumme und Beleg-Anmerkungen stehen im angehaengten
        PDF und nicht mehr zusaetzlich in der Mail.

        ``empfaenger`` entscheidet ueber die Anrede (:func:`anrede`),
        ``interne`` sind Adressen, die dabei nicht mitzaehlen.
        ``signatur_html`` ist ein fertiger, escapter Block (``<p>`` bzw.
        Tabelle, `services/mail_signatur.signatur_html`) und steht ungeklammert
        am Ende. ``felder`` sind die Platzhalter der Rechnung
        (:func:`rechnungsfelder`); escaped wird hier.
        """
        if belegart not in KUNDENMAIL:
            raise ValueError(f"Unbekannte Belegart fuer die Kundenmail: {belegart}")
        texte = KUNDENMAIL[belegart]
        t = texte.get(language) or texte["de"]
        werte = {k: _e(str(v or "").strip()) for k, v in (felder or {}).items()}

        def einsetzen(vorlage):
            # Ein fehlender Platzhalter bleibt leer, statt den Versand mit
            # einem KeyError abzubrechen.
            return vorlage.format_map(_LeerWennFehlt(werte)) if vorlage else ""

        schluss = t["schluss"]
        if isinstance(schluss, dict):
            # Rechnung: nur die Wege nennen, die es gibt (ohne "oder").
            form = ("beide" if werte.get("mail") and werte.get("telefon")
                    else "mail" if werte.get("mail")
                    else "telefon" if werte.get("telefon") else None)
            schluss = schluss[form] if form else ""

        anrede_text = anrede(customer_data, empfaenger, language, interne=interne)
        # Escaped (AUDIT.md #7): der Text kommt aus einem Eingabefeld. Seit
        # 2026-10-13 ein schlichter Absatz, nicht mehr gelb hinterlegt.
        freitext = clean_text_block(str(custom_message or "").strip())

        absaetze = [f"{anrede_text},", einsetzen(t["einleitung"]), einsetzen(t.get("beleg")),
                    freitext, einsetzen(schluss), t["gruss"]]
        teile = [f"<p>{absatz}</p>" for absatz in absaetze if absatz]
        # Die Signatur ist ein Block (Absatz und Tabelle) - kein <p> darum.
        if signatur_html and signatur_html.strip():
            teile.append(signatur_html.strip())
        rumpf = "\n\n".join(teile)

        return _mail_dokument(rumpf)

    # =========================================================================
    # EINKAUFSANFRAGE UND BESTELLUNG AN DEN LIEFERANTEN (CLAUDE.md 5.9c)
    # =========================================================================

    def generate_supplier_email_html(
        self,
        belegart: str,
        supplier_data: dict = None,
        language: str = "de",
        custom_message: str = "",
        *,
        empfaenger=(),
        interne=(),
        felder: dict = None,
        mitte_html: str = "",
        signatur_html: str = "",
    ) -> str:
        """Mail an den Lieferanten: Einkaufsanfrage (``belegart="inquiry"``)
        oder Bestellung (``"order"``).

        Aufbau: Anrede, Einleitung, ``mitte_html`` (Positionsliste der Anfrage
        bzw. Hinweisblock der Bestellung, fertiges HTML), Freitext aus dem
        Versand-Dialog, Schlusssatz, Grussformel, ``signatur_html`` (ein
        fertiger Block aus `services/mail_signatur.signatur_html`, das Logo
        als ``cid:``).

        ``empfaenger`` entscheidet ueber die Anrede (:func:`anrede_lieferant`),
        ``interne`` zaehlen dabei nicht mit. ``felder`` sind die Platzhalter
        der Bestellung (``nummer``, ``datum``); escaped wird hier. Ohne
        ``datum`` entfaellt der Satz zum Versandtermin.
        """
        if belegart not in LIEFERANTENMAIL:
            raise ValueError(f"Unbekannte Belegart fuer die Lieferantenmail: {belegart}")
        texte = LIEFERANTENMAIL[belegart]
        t = texte.get(language) or texte["de"]
        werte = {k: _e(str(v or "").strip()) for k, v in (felder or {}).items()}

        def einsetzen(vorlage):
            return vorlage.format_map(_LeerWennFehlt(werte)) if vorlage else ""

        einleitung = einsetzen(t["einleitung"])
        if t.get("termin") and werte.get("datum"):
            einleitung = f"{einleitung} {einsetzen(t['termin'])}"

        # Escaped (AUDIT.md #7): der Freitext kommt aus einem Eingabefeld.
        freitext = clean_text_block(str(custom_message or "").strip())

        # Positionsliste und Signatur sind Bloecke (div, table) - kein <p>.
        teile = [f"<p>{anrede_lieferant(supplier_data, empfaenger, language, interne=interne)}</p>",
                 f"<p>{einleitung}</p>",
                 mitte_html.strip() if mitte_html else "",
                 f"<p>{freitext}</p>" if freitext else "",
                 f"<p>{t['schluss']}</p>",
                 f"<p>{t['gruss']}</p>",
                 (signatur_html or "").strip()]
        return _mail_dokument("\n\n".join(teil for teil in teile if teil))

    # =========================================================================
    # PURCHASE ORDER EMAIL
    # =========================================================================

    def generate_purchase_order_email_html(self, order: dict, supplier_data: dict = None, language: str = "de", custom_message: str = "", laufzettel_hinweise=(), *, empfaenger=(), interne=(), signatur_html: str = "") -> str:
        """Anschreiben zur Bestellung (CLAUDE.md 5.9c).

        Seit 2026-10-13 ohne grauen Kasten (Nummer, Datum, Lieferart, Termine,
        Zahlungsfrist), Positionsliste, Nettobetrag und „automatisch generierte
        Nachricht“ - alles Fachliche steht im angehaengten PDF. Die Einleitung
        nennt Bestellnummer und, falls gesetzt, das Versanddatum.

        ``laufzettel_hinweise``: die aus dem Laufzettel abgeleiteten Saetze fuer
        den Lieferanten (CLAUDE.md 5.13). Sie stehen im selben Block wie die
        Bemerkungen der Bestellung — fuer den Lieferanten ist beides dasselbe.
        """
        # Hinweise aus dem Laufzettel vor den Bemerkungen der Bestellung, im
        # selben Block (CLAUDE.md 5.13). Escaped, obwohl die Saetze aus einer
        # festen Tabelle kommen — sonst waere hier die eine ungeschuetzte
        # Stelle, sobald dort einmal etwas Freies landet.
        hinweis_zeilen = [_e(h) for h in (laufzettel_hinweise or []) if h]
        notiz_text = "<br>".join(hinweis_zeilen)
        eigene_notiz = clean_text_block(order.get("notes", ""))
        if eigene_notiz:
            notiz_text = f"{notiz_text}<br>{eigene_notiz}" if notiz_text else eigene_notiz
        titel = HINWEIS_TITEL.get(language) or HINWEIS_TITEL["de"]
        hinweise_html = f"<p><strong>{titel}:</strong><br>{notiz_text}</p>" if notiz_text else ""

        return self.generate_supplier_email_html(
            "order", supplier_data, language, custom_message,
            empfaenger=empfaenger, interne=interne, mitte_html=hinweise_html,
            signatur_html=signatur_html,
            felder={"nummer": order.get("order_number"),
                    "datum": belegdatum(order.get("shipping_date"), language)},
        )

    # =========================================================================
    # PURCHASE INQUIRY EMAIL (Request for Quote)
    # =========================================================================

    def _build_rpt_line(self, pos: dict, rpt_selections: dict = None, item_id: str = None, filter_supplier_id: str = None) -> str:
        """Build RPT info line for a position"""
        rpt_infos = pos.get('rpt_infos', [])
        if not rpt_infos:
            return ""
        
        if rpt_selections is not None and item_id and item_id in rpt_selections:
            selected_indices = rpt_selections[item_id]
            filtered = [rpt_infos[i] for i in selected_indices if i < len(rpt_infos)]
        elif filter_supplier_id:
            filtered = [r for r in rpt_infos if r.get('supplier_id') == filter_supplier_id]
        else:
            filtered = rpt_infos
        
        lines = [zeile for zeile in (_rpt_zeile_mail(rpt) for rpt in filtered) if zeile]
        return "<br>".join(lines)
    def _format_staffed_prices(self, pos: dict, language: str = "de") -> str:
        """Format staffed prices as quantities only"""
        staffed = pos.get('staffed_prices', [])
        if not staffed:
            return ""
        
        unit_label = {"de": "Stk", "en": "pcs", "tr": "adet"}.get(language, "Stk")
        lines = []
        for sp in staffed:
            qty = self._format_number(int(sp.get('quantity', 0)))
            lines.append(f"{qty} {unit_label}")
        
        return " | ".join(lines)

    # ------------------------------------------------------------------
    # Helper-Methoden für kompakte Positions-Darstellung in PI-Mails
    # ------------------------------------------------------------------
    _STATIC_WORDS = {
        # Trenner / Schlagwörter
        "alternativ": {"de": "alternativ", "en": "alternatively", "tr": "alternatif"},
        "motiv": {"de": "Motiv", "en": "Motif", "tr": "Motif"},
        "farben": {"de": "Farben", "en": "colors", "tr": "renk"},
    }

    def _tr_word(self, key: str, language: str = "de") -> str:
        bag = self._STATIC_WORDS.get(key, {})
        return bag.get(language) or bag.get("de") or key

    def _tr_setting(self, value, prop_key: str, language: str, product_settings: dict) -> str:
        """Resolve a product-settings option value (e.g. 'glossy') to its
        translated label using product_settings[prop_key][i].translations[lang]
        with fallback to .label or the raw value."""
        if not value or not product_settings:
            return _e(value) if value else ""
        options = product_settings.get(prop_key) or []
        for opt in options:
            if str(opt.get("value")) == str(value):
                trs = opt.get("translations") or {}
                if language != "de" and trs.get(language):
                    return _e(trs[language])
                return _e(opt.get("label") or value)
        return _e(value)

    def _fmt_dim(self, v) -> str:
        """Format dimension: int values without '.0' suffix."""
        if v is None or v == "":
            return ""
        try:
            f = float(v)
            return str(int(f)) if f.is_integer() else f"{f:g}"
        except (ValueError, TypeError):
            return _e(v)

    def _weitere_masse(self, item: dict) -> list:
        """``[(feld, zahl)]`` der gesetzten weiteren Masse einer Position, in
        der Reihenfolge des Formulars und der PDFs (`EXTRA_DIM_FIELDS`):
        Breite unten, Bodenfalte, Header, Seitentasche, Falten, Klappe."""
        return [(feld, self._fmt_dim(item.get(feld))) for feld, _labels in EXTRA_DIM_FIELDS
                if item.get(feld) not in (None, "", 0)]

    def _format_dimensions_full(self, item: dict, language: str = "de") -> str:
        """Die Masszeile der Einkaufsanfrage-Mail: nur Zahlen, jedes Mass mit
        eigenem „mm“ (seit 2026-12-04, vom Nutzer so festgelegt).

        * ohne weiteres Mass wie bisher: ``200 x 300 mm``, ``Breite 400 mm``
        * mit weiteren Massen: ``200 x 300 mm + 35 mm + 42 mm``
        * ohne Laenge (Rollenware) mit weiteren Massen: ``400 mm + 30 mm``

        Was die Zahlen bedeuten, sagt `_masse_legende` in der Zeile darunter.
        Bis dahin stand ``200 x 300 + BF 30 + K 42 mm`` da - mit Kuerzeln, die
        nirgends erklaert waren und je Sprache anders hiessen („K“ war deutsch
        die Klappe, tuerkisch die Falten).

        Breite und Laenge ueber `utils/format.masse_text` (dieselbe Regel wie
        PDF und Oberflaeche, kein Strich als Ersatz, seit 2026-11-26), die
        Zahlen aber ueber `_fmt_dim` - auch EN/TR, dort ohne Dezimalkomma.
        `_fmt_dim` escaped Text, der keine Zahl ist, selbst."""
        breite, laenge = item.get('width'), item.get('length')
        weitere = self._weitere_masse(item)
        if not weitere:
            return masse_text(breite, laenge, language, zahl=self._fmt_dim)
        hat_breite, hat_laenge = not mass_fehlt(breite), not mass_fehlt(laenge)
        if hat_breite and hat_laenge:
            haupt = masse_text(breite, laenge, language, zahl=self._fmt_dim)
        elif hat_breite or hat_laenge:
            # Das Wort „Breite“ wandert in die Legende.
            haupt = f"{self._fmt_dim(breite if hat_breite else laenge)} mm"
        else:
            return ""
        return haupt + "".join(f" + {zahl} mm" for _feld, zahl in weitere)

    def _masse_legende(self, item: dict, language: str = "de") -> str:
        """Was die Zahlen der Masszeile der Reihe nach bedeuten, in der
        Sprache der Mail: ``Breite x Länge + Falten + Klappe``.

        * **Genau ein** weiteres Mass neben Breite und Laenge: keine Legende
          (``200 x 300 mm + 42 mm`` - beim Produkt meist eindeutig, so vom
          Nutzer entschieden).
        * Ab zwei weiteren Massen: immer.
        * Ohne Laenge oder ohne Breite (Rollenware) schon ab einem weiteren
          Mass: ``Breite + Bodenfalte`` - die Masszeile nennt das Wort dann
          nicht mehr selbst.
        """
        weitere = self._weitere_masse(item)
        hat_breite = not mass_fehlt(item.get('width'))
        hat_laenge = not mass_fehlt(item.get('length'))
        if not weitere or not (hat_breite or hat_laenge):
            return ""
        wort_breite, wort_laenge = MASS_WOERTER.get(language) or MASS_WOERTER["de"]
        if hat_breite and hat_laenge:
            if len(weitere) < 2:
                return ""
            haupt = f"{wort_breite} x {wort_laenge}"
        else:
            haupt = wort_breite if hat_breite else wort_laenge
        return " + ".join([haupt] + [_e(extra_dim_label(feld, language)) for feld, _zahl in weitere])

    @staticmethod
    def _legende_html(legende: str) -> str:
        """Die Legende der Masszeile, klein und grau, oder nichts."""
        return f'<div style="color:#888;font-size:0.85em;">{legende}</div>' if legende else ""

    def _format_material_chunk(self, src: dict, language: str, product_settings: dict) -> str:
        """`LDPE 50 µ, glossy + PET 12 µ` – Material, Staerke, Optik und Verbund.

        Dieselbe Reihenfolge wie die PDFs (`pdf_service._material_text`): die
        Optik gehoert zum Grundmaterial, der Verbund (``compound_materials``)
        kommt dahinter, je Eintrag nur mit Material **und** Staerke. Bis
        2026-11-25 fehlte der Verbund hier ganz - der Lieferant bekam fuer
        „LDPE 50 µ + PET 12 µ“ nur „LDPE 50 µ“ und kalkulierte das falsche
        Material. Eine Schmueckung (`_decorate`) bleibt am Grundmaterial,
        dort, wo sie vorher stand: „LDPE 50 µ <Zusatz>, glossy + PET 12 µ“.
        """
        parts = []
        mat = src.get("material")
        if mat:
            mat_label = self._tr_setting(mat, "material_types", language, product_settings) or _e(str(mat).upper())
            thick = src.get("material_thickness")
            if thick not in (None, "", 0):
                mat_label = f"{mat_label} {self._fmt_dim(thick)} µ"
            parts.append(self._decorate(src, "material", mat_label))
        look = src.get("material_look")
        if look:
            parts.append(self._tr_setting(look, "material_look_options", language, product_settings))
        text = ", ".join(p for p in parts if p)
        for verbund in src.get("compound_materials") or []:
            if not isinstance(verbund, dict):
                continue
            stoff = verbund.get("material")
            if not stoff or not verbund.get("thickness"):
                continue
            label = (self._tr_setting(stoff, "material_types", language, product_settings)
                     or _e(str(stoff).upper()))
            text += f" + {label} {self._fmt_dim(verbund.get('thickness'))} µ"
        return text.strip()

    def _format_print_chunk(self, src: dict, language: str, product_settings: dict) -> str:
        """`Two-sided / 4 colors / Motif: Abstract`."""
        parts = []
        ps = src.get("print_sides")
        if ps and ps not in ("none", "0", 0):
            parts.append(self._decorate(
                src, "print_sides",
                self._tr_setting(ps, "print_sides_options", language, product_settings),
            ))
        cc = src.get("color_count")
        if cc and str(cc) not in ("", "0"):
            cc_label = self._tr_setting(cc, "color_count_options", language, product_settings) or _e(cc)
            # Avoid duplicating the 'Farben/colors/renk' word if already in the option label
            farben_word = self._tr_word('farben', language)
            already_has = any(w.lower() in str(cc_label).lower() for w in ('farb', 'color', 'renk'))
            parts.append(cc_label if already_has else f"{cc_label} {farben_word}")
        motif = src.get("print_motif")
        if motif:
            motif_label = self._tr_setting(motif, "print_motif_options", language, product_settings)
            parts.append(f"{self._tr_word('motiv', language)}: {motif_label}")
        return " / ".join(p for p in parts if p)

    def _with_alternatives_html(self, primary: str, alternatives: List[str], language: str) -> str:
        """`primary <b>alternativ</b> alt1 <b>alternativ</b> alt2`."""
        primary = (primary or "").strip()
        clean_alts = [a.strip() for a in (alternatives or []) if a and a.strip()]
        if not primary and not clean_alts:
            return ""
        if not primary:
            primary, clean_alts = clean_alts[0], clean_alts[1:]
        sep = f' <b>{self._tr_word("alternativ", language)}</b> '
        return primary + (sep + sep.join(clean_alts) if clean_alts else "")

    def _format_material_line(self, item: dict, language: str, product_settings: dict) -> str:
        primary = self._format_material_chunk(item, language, product_settings)
        alts = [self._format_material_chunk(a, language, product_settings) for a in (item.get("material_alternatives") or [])]
        return self._with_alternatives_html(primary, alts, language)

    @staticmethod
    def _gruppen_zeile(positionen: list, bilden) -> tuple:
        """Eine Zeile einer Gruppe „Weitere Maße“ (`group_id`):
        ``(gemeinsam, je_position)``.

        ``bilden(position)`` liefert die fertige Zeile einer Position. Gilt sie
        fuer alle gleich, steht sie einmal oben (``gemeinsam``, ``je_position``
        leer) - so sah die Mail schon immer aus. Sonst ist ``gemeinsam`` leer und
        jede Position traegt ihre eigene Zeile.

        Die Positionen einer Gruppe sind einzeln bearbeitbar. Bis 2026-11-25
        standen Material, Druck, Template-Werte, Positionsnotiz und Anhaenge
        der **ersten** Position fuer alle - eine anders bedruckte zweite
        Position, ein anderer Verbund, ihre Notiz und ihre Druckdaten kamen
        beim Lieferanten nicht an.
        """
        zeilen = [bilden(p) or "" for p in positionen]
        if len(set(zeilen)) <= 1:
            return (zeilen[0] if zeilen else ""), [""] * len(zeilen)
        return "", zeilen

    @staticmethod
    def _notiz_html(pos: dict) -> str:
        """Die Positionsnotiz (sonst ``description``) als Text, kein Markup."""
        notiz = pos.get('notes', '') or pos.get('description', '')
        return f"<em>{clean_text_block(notiz)}</em>" if notiz else ""

    @staticmethod
    def _anhaenge_html(pos: dict, visible_file_ids, t: dict) -> str:
        """„Anhänge: a.pdf, b.pdf“ - nur die mitgeschickten (CLAUDE.md 5.9)."""
        anhaenge = filter_attachments_by_file_ids(pos.get('attachments', []), visible_file_ids)
        namen = [attachment_label(a) for a in anhaenge if attachment_label(a)]
        return f"<em>{t['attachments']}: {', '.join(_e(n) for n in namen)}</em>" if namen else ""

    @staticmethod
    def _produktname(pos: dict, language: str, article_translations) -> str:
        name = pos.get('article_name', '')
        if article_translations and language != "de":
            uebersetzt = (article_translations.get(pos.get('article_id')) or {}).get('name')
            if uebersetzt:
                name = uebersetzt
        return name or ""

    def _gruppen_produkt(self, positionen: list, language: str, article_translations) -> tuple:
        """Kopfzeile „<b>Produkt</b> (Artikelnummer)“ einer Gruppe und je
        Position, was dort zusaetzlich stehen muss: die Artikelnummer, wenn sie
        sich unterscheidet, Produkt samt Nummer, wenn schon das Produkt
        verschieden ist. Bis 2026-11-25 stand nur die Nummer der ersten."""
        namen, name_je = self._gruppen_zeile(
            positionen, lambda p: _e(self._produktname(p, language, article_translations)))
        nummer, nummer_je = self._gruppen_zeile(
            positionen, lambda p: _e(p.get('variant_number') or ''))
        if namen:
            kopf = f"<strong>{namen}</strong>" + (f" ({nummer})" if nummer else "")
            je = [f"({n})" if n else "" for n in nummer_je]
            return kopf, je
        je = []
        for name, n, p in zip(name_je, nummer_je, positionen):
            eigen_nummer = n or _e(p.get('variant_number') or '')
            je.append(f"<strong>{name}</strong>" + (f" ({eigen_nummer})" if eigen_nummer else ""))
        return "", je

    def _gruppen_spezifikation(self, positionen: list, language: str, product_settings: dict):
        """Material und Druck einer Gruppe, je ``(gemeinsam, je_position)``,
        dazu die Template-Felder: ``gemeinsam`` sind die fertigen Zeilen
        („Karton: 500 Stück“), die fuer alle Positionen gelten und einmal oben
        stehen, ``je_position`` die abweichenden je Position.

        Aufgeteilt wird **je Feld** (`template_renderer.split_group_specs`
        ueber `_template_zeilen`): weicht nur die Stanzung ab, steht nur sie bei
        der Position. Bis 2026-12-04 stand bei der kleinsten Abweichung die
        ganze Wertezeile ohne Feldnamen je Position, bei Gleichheit dieselben
        Werte zweimal - einmal ohne und einmal mit Namen.
        """
        ps = product_settings or {}
        material = self._gruppen_zeile(
            positionen, lambda p: self._format_material_line(p, language, ps))
        druck = self._gruppen_zeile(
            positionen, lambda p: self._format_print_line(p, language, ps))
        # Je Feld-Schluessel die fertige Zeile: ein Feld ohne Namen in der Mail
        # liesse sich ueber den (leeren) Namen nicht zuordnen.
        common, per_pos_diff = template_renderer.split_group_specs(
            positionen, self._templates_map, language,
            zeilen=lambda p: self._template_zeilen(p, language))
        return material, druck, list(common.values()), [list(e.values()) for e in per_pos_diff]

    def _format_print_line(self, item: dict, language: str, product_settings: dict) -> str:
        primary = self._format_print_chunk(item, language, product_settings)
        alts = [self._format_print_chunk(a, language, product_settings) for a in (item.get("print_alternatives") or [])]
        return self._with_alternatives_html(primary, alts, language)

    def _template_zeilen(self, item: dict, language: str) -> list:
        """``(Feld-Schluessel, fertige Zeile)`` je Template-Feld einer
        Position, in der Sprache der Mail
        (`template_renderer.build_template_lines_keyed`). Die Zeile ist
        „Feldname: Wert“ oder, wenn das Feld seinen Namen in der Mail nicht
        zeigt (je Feld im Template-Editor), nur der Wert."""
        return [
            (key, self._feldzeile(name, wert))
            for key, name, wert in template_renderer.build_template_lines_keyed(
                item, self._templates_map, language,
                alternative_word=self._tr_word("alternativ", language),
                decorations=item.get("decorations"),
            )
        ]

    @staticmethod
    def _feldzeile(name: str, wert: str) -> str:
        """„Feldname: Wert“ - beide Teile sind schon HTML-sicher."""
        return f"{name}: {wert}" if name else wert

    def _template_zeilen_html(self, item: dict, language: str) -> str:
        """Die Template-Felder einer Position fuer die Einkaufsanfrage-Mail:
        je Feld eine eigene Zeile **mit Feldnamen** („Karton: 500 Stück“).

        Bis 2026-12-04 standen alle Werte ohne Namen in einer Zeile
        („Luftloch 5 / 500 / Ja“) - eine Zahl, ein Schalter oder ein Datum
        sagte dem Lieferanten so nichts.
        """
        return "".join(f"<div>{zeile}</div>" for _key, zeile in self._template_zeilen(item, language))
    
    def text_to_html_email(self, text: str, language: str = "de") -> str:
        """Convert plain text to HTML email format, preserving line breaks and basic formatting"""
        import html
        
        # Escape HTML special characters
        escaped_text = html.escape(text)
        
        # Convert line breaks to <br>
        html_text = escaped_text.replace('\n', '<br>\n')
        
        # Convert **bold** to <strong>
        import re
        html_text = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', html_text)
        
        # Build the HTML email
        html_content = f"""<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"></head>
<body style="font-family: Arial, sans-serif; font-size: 14px; line-height: 1.6; color: #333;">
{html_text}
<br><br>
<p style="color: #666; font-size: 12px;">Mit freundlichen Grüßen,<br>
<strong>{_e(self.company_name)}</strong></p>
</body>
</html>"""
        
        return html_content
    
    def generate_purchase_inquiry_email_html(
        self,
        inquiry: dict,
        supplier_data: dict = None,
        language: str = "de",
        filter_supplier_id: str = None,
        custom_message: str = "",
        product_settings: dict = None,
        article_translations: dict = None,
        selected_item_ids: list = None,
        rpt_selections: dict = None,
        visible_file_ids: list = None,
        *,
        empfaenger=(),
        interne=(),
        signatur_html: str = "",
    ) -> str:
        """Mail zur Einkaufsanfrage (CLAUDE.md 5.9c).

        Anrede, Einleitung, die Positionsliste wie bisher (RPT-Zeilen,
        Staffeln, Druckdaten-Namen, Anmerkungen der Positionen und der
        Anfrage), Freitext aus dem Dialog, Schluss, Gruss und die Signatur der
        Einkaufsabteilung (:meth:`generate_supplier_email_html`).

        Args:
            inquiry: The purchase inquiry data
            supplier_data: der Lieferant der Mail - seine Ansprechpartner
                bestimmen die Anrede (:func:`anrede_lieferant`)
            language: Email language (de, en, tr)
            filter_supplier_id: If provided, only show RPT infos from this supplier
            custom_message: Freitext aus dem Versand-Dialog, als Absatz nach
                der Positionsliste (escaped)
            selected_item_ids: list of item IDs to include (None = all)
            rpt_selections: dict mapping item_id to list of RPT indices to include (None = all)
            empfaenger, interne, signatur_html: wie bei
                :meth:`generate_supplier_email_html`
        """

        # Seit 2026-10-13 nur noch das Wort fuer die Druckdaten-Zeile der
        # Positionen; Anrede, Einleitung, Schluss und Gruss stehen in
        # `LIEFERANTENMAIL`.
        templates = {
            "de": {"attachments": "Anhänge"},
            "en": {"attachments": "Attachments"},
            "tr": {"attachments": "Ekler"},
        }

        t = templates.get(language, templates["de"])
        # Support both 'items' (purchase inquiries) and 'positions'/'salesItems' (sales inquiries)
        positions = inquiry.get('items', []) or inquiry.get('positions', []) or inquiry.get('salesItems', [])
        
        # Build positions HTML - line by line format without labels
        # First pass: collect filtered positions and group by group_id
        filtered_positions = []
        for idx, pos in enumerate(positions):
            item_id = pos.get('id', str(idx))
            if selected_item_ids is not None and item_id not in selected_item_ids:
                continue
            if selected_item_ids is None and filter_supplier_id and pos.get('supplier_id') and pos.get('supplier_id') != filter_supplier_id:
                continue
            filtered_positions.append((idx, pos))
        
        # Group positions by group_id
        grouped = {}
        ungrouped = []
        rendered_group_ids = set()
        for idx, pos in filtered_positions:
            gid = pos.get('group_id')
            if gid:
                grouped.setdefault(gid, []).append((idx, pos))
            else:
                ungrouped.append((idx, pos))
        
        positions_html = ""
        position_counter = 0
        
        for idx, pos in filtered_positions:
            item_id = pos.get('id', str(idx))
            gid = pos.get('group_id')
            
            # If this position belongs to a group, render the entire group at first encounter
            if gid and gid in grouped and gid not in rendered_group_ids:
                rendered_group_ids.add(gid)
                group_items = grouped[gid]
                first_pos = group_items[0][1]
                position_counter += 1
                
                # Produkt und Artikelnummer oben nur, wenn sie fuer alle gelten;
                # sonst je Position (jede Groesse hat meist ihren eigenen Artikel).
                product_line, eigenes_produkt = self._gruppen_produkt(
                    [g_pos for _, g_pos in group_items], language, article_translations)
                
                # Material, Druck und Template-Werte oben nur, wenn sie fuer alle
                # Positionen gelten; sonst je Position (`_gruppen_spezifikation`).
                items_only = [g_pos for _, g_pos in group_items]
                ((shared_material, eigenes_material), (shared_print, eigener_druck),
                 gemeinsame_felder, eigene_felder) = \
                    self._gruppen_spezifikation(items_only, language, product_settings)
                # Positionsnotiz und Druckdaten-Namen genauso.
                shared_notes, eigene_notizen = self._gruppen_zeile(
                    items_only, lambda p: self._notiz_html(p))
                shared_attachments, eigene_anhaenge = self._gruppen_zeile(
                    items_only, lambda p: self._anhaenge_html(p, visible_file_ids, t))

                common_html = "".join(f'<div>{zeile}</div>' for zeile in gemeinsame_felder)
                # Die Legende der Masse einmal ueber der Liste, wenn sie fuer
                # alle Groessen gilt, sonst klein unter jeder Groesse.
                gemeinsame_legende, eigene_legenden = self._gruppen_zeile(
                    items_only, lambda p: self._masse_legende(p, language))

                # Build grouped position HTML - common specs on top
                position_html = f"""
            <div style="margin-bottom: 15px; padding: 8px; border-left: 3px solid #86154B;">
                <div style="color: #666; margin-bottom: 3px;">Position {position_counter}</div>
                {f'<div style="margin: 3px 0;">{product_line}</div>' if product_line else ''}
                {f'<div>{shared_material}</div>' if shared_material else ''}
                {f'<div>{shared_print}</div>' if shared_print else ''}
                {common_html}
                <div style="margin-top: 8px;">{self._legende_html(gemeinsame_legende)}"""

                for di, (g_idx, g_pos) in enumerate(group_items):
                    # Dimensions
                    # Ohne jedes Mass ein Strich als Platzhalter der Zeile.
                    g_dims = self._format_dimensions_full(g_pos, language) or "-"

                    diff_parts = [z for z in (eigenes_material[di], eigener_druck[di]) if z]
                    diff_parts += eigene_felder[di]
                    
                    # Staffed prices
                    g_staffed = self._format_staffed_prices(g_pos, language)
                    
                    # RPT info
                    g_rpt = self._build_rpt_line(g_pos, rpt_selections, item_id=g_pos.get('id', str(g_idx)), filter_supplier_id=filter_supplier_id)
                    
                    dim_line = f"<div style='margin: 2px 0;'><strong>{di + 1}.</strong> "
                    dim_line += f"{eigenes_produkt[di]} {g_dims}" if eigenes_produkt[di] else g_dims
                    if diff_parts:
                        dim_line += f" - {' | '.join(diff_parts)}"
                    if g_staffed:
                        dim_line += f" - {g_staffed}"
                    if g_rpt:
                        dim_line += f" <span style='color: #888;'>({g_rpt})</span>"
                    dim_line += "</div>"
                    dim_line += self._legende_html(eigene_legenden[di])
                    if eigene_notizen[di]:
                        dim_line += f"<div style='margin: 0 0 2px 0; color: #666;'>{eigene_notizen[di]}</div>"
                    if eigene_anhaenge[di]:
                        dim_line += f"<div style='margin: 0 0 2px 0; color: #666;'>{eigene_anhaenge[di]}</div>"
                    position_html += dim_line
                
                notes_line = shared_notes
                attachments_line = shared_attachments
                
                position_html += f"""
                </div>
                {f'<div style="margin-top: 3px; color: #666;">{notes_line}</div>' if notes_line else ''}
                {f'<div style="color: #666;">{attachments_line}</div>' if attachments_line else ''}
            </div>"""
                positions_html += position_html
                continue
            
            # Skip positions that already rendered as part of a group
            if gid and gid in rendered_group_ids:
                continue
            
            # RPT Info: Now supports multiple rpt_infos array with supplier filtering
            rpt_line = ""
            rpt_infos = pos.get('rpt_infos', [])
            has_any_rpt_info = rpt_infos and len(rpt_infos) > 0
            
            # Determine which RPT infos to show
            if rpt_selections is not None and item_id in rpt_selections:
                selected_indices = rpt_selections[item_id]
                filtered_rpt_infos = [rpt_infos[i] for i in selected_indices if i < len(rpt_infos)]
            elif filter_supplier_id and has_any_rpt_info:
                supplier_rpt_infos = [r for r in rpt_infos if r.get('supplier_id') == filter_supplier_id]
                if len(supplier_rpt_infos) == 0:
                    continue
                filtered_rpt_infos = supplier_rpt_infos
            else:
                filtered_rpt_infos = rpt_infos if has_any_rpt_info else []
            
            position_counter += 1
            
            if filtered_rpt_infos and len(filtered_rpt_infos) > 0:
                # Build RPT lines from filtered infos
                rpt_lines = [zeile for zeile in (_rpt_zeile_mail(rpt) for rpt in filtered_rpt_infos)
                             if zeile]
                if rpt_lines:
                    rpt_line = "<br>".join(rpt_lines)
            elif not has_any_rpt_info:
                rpt_line = _rpt_altfelder(pos)
            
            # Product name (bold) with variant in parentheses
            article_name = pos.get('article_name', '')
            if article_translations and language != "de":
                art_trans = article_translations.get(pos.get('article_id'), {})
                if art_trans.get('name'):
                    article_name = art_trans['name']
            variant_number = pos.get('variant_number', '')
            product_line = f"<strong>{_e(article_name)}</strong>"
            if variant_number:
                product_line += f" ({_e(variant_number)})"
            
            # Dimensions + extra dims
            dimensions_line = self._format_dimensions_full(pos, language)

            # Material- / Druck-Zeile (inkl. Alternativen) und kompakte Template-Werte
            material_line = self._format_material_line(pos, language, product_settings or {})
            print_line = self._format_print_line(pos, language, product_settings or {})
            template_zeilen = self._template_zeilen_html(pos, language)

            # Notes (italic)
            notes_line = self._notiz_html(pos)
            
            # Attachments (italic) — nur die tatsächlich mitgesendeten Dateien,
            # sonst nennt die Mail eine Datei, die der Absender abgewählt hat.
            attachments_line = self._anhaenge_html(pos, visible_file_ids, t)
            
            pos_number = pos.get('position_number', idx + 1)

            staffed_line = self._format_staffed_prices(pos, language)
            quantity = pos.get('quantity', 0)
            qty_formatted = self._format_number(int(quantity)) if quantity else ""
            
            position_html = f"""
            <div style="margin-bottom: 15px; padding: 8px; border-left: 3px solid #86154B;">
                <div style="color: #666; margin-bottom: 3px;">Position {_e(pos_number)}</div>
                {f'<div style="color: #888; font-size: 0.9em;">{rpt_line}</div>' if rpt_line else ''}
                <div style="margin: 3px 0;">{product_line}</div>
                {f'<div>{dimensions_line}</div>' if dimensions_line else ''}
                {self._legende_html(self._masse_legende(pos, language))}
                {f'<div>{material_line}</div>' if material_line else ''}
                {f'<div>{print_line}</div>' if print_line else ''}
                {template_zeilen}
                {f'<div style="margin-top: 5px; font-weight: 500;">{staffed_line}</div>' if staffed_line else ''}
                {f'<div style="margin-top: 3px; color: #666;">{notes_line}</div>' if notes_line else ''}
                {f'<div style="color: #666;">{attachments_line}</div>' if attachments_line else ''}
            </div>
            """
            positions_html += position_html
        
        # General notes
        general_notes = inquiry.get('notes', '')
        notes_section = ""
        if general_notes:
            notes_section = f'<div style="margin: 10px 0; padding: 8px; background: #f9f9f9; border-radius: 5px;"><em>{clean_text_block(general_notes)}</em></div>'
        
        return self.generate_supplier_email_html(
            "inquiry", supplier_data, language, custom_message,
            empfaenger=empfaenger, interne=interne, signatur_html=signatur_html,
            mitte_html=f"{positions_html}\n{notes_section}",
        )

    def generate_purchase_inquiry_positions_html(self, inquiry, language="de", filter_supplier_id=None, product_settings=None, article_translations=None, selected_item_ids=None, rpt_selections=None):
        """Generate only the positions HTML (without intro/closing) for preview
        
        Args:
            selected_item_ids: list of item IDs to include (None = all)
            rpt_selections: dict mapping item_id to list of RPT indices to include (None = all)
        """
        positions = inquiry.get('items', []) or []
        
        # First pass: filter positions
        filtered_positions = []
        for idx, pos in enumerate(positions):
            item_id = pos.get('id', str(idx))
            if selected_item_ids is not None and item_id not in selected_item_ids:
                continue
            if selected_item_ids is None and filter_supplier_id and pos.get('supplier_id') and pos.get('supplier_id') != filter_supplier_id:
                continue
            filtered_positions.append((idx, pos))
        
        # Group positions by group_id
        grouped = {}
        rendered_group_ids = set()
        for idx, pos in filtered_positions:
            gid = pos.get('group_id')
            if gid:
                grouped.setdefault(gid, []).append((idx, pos))
        
        positions_html = ""
        position_counter = 0
        
        for idx, pos in filtered_positions:
            gid = pos.get('group_id')
            
            # If this position belongs to a group, render the entire group at first encounter
            if gid and gid in grouped and gid not in rendered_group_ids:
                rendered_group_ids.add(gid)
                group_items = grouped[gid]
                first_pos = group_items[0][1]
                position_counter += 1
                
                # Produkt und Artikelnummer oben nur, wenn sie fuer alle gelten;
                # sonst je Position (jede Groesse hat meist ihren eigenen Artikel).
                product_line, eigenes_produkt = self._gruppen_produkt(
                    [g_pos for _, g_pos in group_items], language, article_translations)
                
                # Material, Druck und Template-Werte oben nur, wenn sie fuer alle
                # Positionen gelten; sonst je Position (`_gruppen_spezifikation`).
                items_only = [g_pos for _, g_pos in group_items]
                ((shared_material, eigenes_material), (shared_print, eigener_druck),
                 gemeinsame_felder, eigene_felder) = \
                    self._gruppen_spezifikation(items_only, language, product_settings)

                gemeinsame_legende, eigene_legenden = self._gruppen_zeile(
                    items_only, lambda p: self._masse_legende(p, language))

                # Build dimension lines with per-position differing specs
                dim_lines = self._legende_html(gemeinsame_legende)
                for di, (g_idx, g_pos) in enumerate(group_items):
                    # Ohne jedes Mass ein Strich als Platzhalter der Zeile.
                    g_dims = self._format_dimensions_full(g_pos, language) or "-"
                    diff_parts = [z for z in (eigenes_material[di], eigener_druck[di]) if z]
                    diff_parts += eigene_felder[di]
                    g_stf = self._format_staffed_prices(g_pos, language)
                    g_rpt = self._build_rpt_line(g_pos, rpt_selections, item_id=g_pos.get('id', str(g_idx)), filter_supplier_id=filter_supplier_id)
                    dim_line = f"<div style='margin:2px 0;'><strong>{di + 1}.</strong> "
                    dim_line += f"{eigenes_produkt[di]} {g_dims}" if eigenes_produkt[di] else g_dims
                    if diff_parts:
                        # Wie in der Mail selbst mit „|“ - in den Werten steht
                        # „/“ schon zwischen mehreren Eintraegen eines Felds.
                        dim_line += f" - {' | '.join(diff_parts)}"
                    if g_stf:
                        dim_line += f" - {g_stf}"
                    if g_rpt:
                        dim_line += f" <span style='color:#888;'>({g_rpt})</span>"
                    dim_line += "</div>"
                    dim_line += self._legende_html(eigene_legenden[di])
                    dim_lines += dim_line

                common_html = "".join(f'<div>{zeile}</div>' for zeile in gemeinsame_felder)
                positions_html += f"""<div style="margin-bottom:12px;padding:6px 8px;border-left: 3px solid #86154B;">
<div style="color:#666;margin-bottom:2px;">Position {position_counter}</div>
{f'<div style="margin:2px 0;">{product_line}</div>' if product_line else ''}
{f'<div>{shared_material}</div>' if shared_material else ''}
{f'<div>{shared_print}</div>' if shared_print else ''}
{common_html}
<div style="margin-top:4px;">{dim_lines}</div>
</div>"""
                continue
            
            # Skip positions already rendered as part of a group
            if gid and gid in rendered_group_ids:
                continue
            
            position_counter += 1
            item_id = pos.get('id', str(idx))
            rpt_infos = pos.get('rpt_infos', [])
            has_any_rpt_info = rpt_infos and len(rpt_infos) > 0
            if rpt_selections is not None and item_id in rpt_selections:
                selected_indices = rpt_selections[item_id]
                filtered_rpt_infos = [rpt_infos[i] for i in selected_indices if i < len(rpt_infos)]
            elif filter_supplier_id and has_any_rpt_info:
                supplier_rpt_infos = [r for r in rpt_infos if r.get('supplier_id') == filter_supplier_id]
                if len(supplier_rpt_infos) == 0:
                    continue
                filtered_rpt_infos = supplier_rpt_infos
            else:
                filtered_rpt_infos = rpt_infos if has_any_rpt_info else []
            rpt_line = ""
            if filtered_rpt_infos:
                rpt_lines = [zeile for zeile in (_rpt_zeile_mail(rpt) for rpt in filtered_rpt_infos)
                             if zeile]
                if rpt_lines: rpt_line = "<br>".join(rpt_lines)
            article_name = pos.get('article_name', '')
            if article_translations and language != "de":
                art_trans = article_translations.get(pos.get('article_id'), {})
                if art_trans.get('name'):
                    article_name = art_trans['name']
            variant_number = pos.get('variant_number', '')
            product_line = f"<strong>{_e(article_name)}</strong>"
            if variant_number: product_line += f" ({_e(variant_number)})"
            dims = self._format_dimensions_full(pos, language)
            material_line = self._format_material_line(pos, language, product_settings or {})
            print_line = self._format_print_line(pos, language, product_settings or {})
            template_zeilen = self._template_zeilen_html(pos, language)
            stf = self._format_staffed_prices(pos, language)
            positions_html += f"""<div style="margin-bottom:12px;padding:6px 8px;border-left: 3px solid #86154B;">
<div style="color:#666;margin-bottom:2px;">Position {position_counter}</div>
{f'<div style="color:#888;font-size:0.9em;">{rpt_line}</div>' if rpt_line else ''}
<div style="margin:2px 0;">{product_line}</div>
{f'<div>{dims}</div>' if dims else ''}
{self._legende_html(self._masse_legende(pos, language))}
{f'<div>{material_line}</div>' if material_line else ''}
{f'<div>{print_line}</div>' if print_line else ''}
{template_zeilen}
{f'<div style="margin-top:4px;font-weight:500;">{stf}</div>' if stf else ''}
</div>"""
        return positions_html


# Singleton instance
email_service = EmailService()
