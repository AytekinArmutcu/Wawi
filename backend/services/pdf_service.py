"""
PDF Service - Centralized PDF generation for all document types
Supports: Invoices, Credit Notes, Sales Quotes, Purchase Orders, Order Confirmations,
          Packing Lists, Running Sheets, Delivery Notes
"""
import math
import re
from datetime import datetime, timedelta
import weasyprint
from typing import Optional

from services.pdf_security import (
    esc, esc_multiline, restricted_url_fetcher,
)
from utils.transport_kombinationen import PAKETVERSAND_VORGABE
from services.templates.artikelnummer import name_mit_nummer
from services.templates.kopfblock import bearbeiter_name, kopfwerte
from utils.format import betrag, masse_text, masszahl, money_de
from utils.pricing import (angebotsmengen, approved_price_per_1000, auftrag_frei_haus,
                           compute_position_total, effective_quantity, frei_haus,
                           invoice_line_amounts, invoice_position_price, rechnerbetrag,
                           stueckzahl, transport_lines)
# Material + Staerke + Verbund - der Schluessel, unter dem Varianten desselben
# Materials zusammengehoeren. Die Regel steht seit 2026-11-27 in
# `utils.preiszeilen` (dort waehlt sie auch die freigegebene Zeile).
from utils.angebotstabelle import angebotstabelle
from utils.preiszeilen import angebotene_spezifikation, angebotene_zeilen, material_schluessel
from utils.tax import country_code


# =========================================================================
# CONSTANTS
# =========================================================================

PRIMARY_COLOR = "#86154B"

# Property keys used for translation lookups
TRANSLATION_PROP_KEYS = [
    'material_types', 'print_sides_options', 'color_count_options',
    'material_look_options', 'print_motif_options',
]

FINISH_MAPS = {
    "de": {"matte": "MATT", "glossy": "GLÄNZEND", "semi_gloss": "HALBGLÄNZEND"},
    "en": {"matte": "MATTE", "glossy": "GLOSSY", "semi_gloss": "SEMI-GLOSS"},
    "tr": {"matte": "MAT", "glossy": "PARLAK", "semi_gloss": "YARI PARLAK"},
}

SIDES_MAPS = {
    "de": {"one_sided": "1-seitig", "two_sided": "2-seitig"},
    "en": {"one_sided": "1-sided", "two_sided": "2-sided"},
    "tr": {"one_sided": "1 taraflı", "two_sided": "2 taraflı"},
}

#: Die weiteren Masse einer Position und ihre Bezeichnung je Belegsprache.
#: Bis 2026-10-22 standen sie auch im englischen und tuerkischen PDF deutsch
#: („Bodenfalte: 80 mm“ auf einer Bestellung nach Ostasien). Die Mail der
#: Einkaufsanfrage nutzt dieselben Woerter und dieselbe Reihenfolge fuer die
#: Legende ihrer Masszeile (`email_service._masse_legende`, seit 2026-12-04).
EXTRA_DIM_FIELDS = [
    ('bottom_width', {'de': 'Breite unten', 'en': 'Bottom width', 'tr': 'Taban genişliği'}),
    ('bottom_fold', {'de': 'Bodenfalte', 'en': 'Bottom gusset', 'tr': 'Taban körüğü'}),
    ('header_size', {'de': 'Header', 'en': 'Header', 'tr': 'Başlık'}),
    ('side_pocket', {'de': 'Seitentasche', 'en': 'Side gusset', 'tr': 'Yan körük'}),
    ('folds', {'de': 'Falten', 'en': 'Folds', 'tr': 'Katlar'}),
    ('flap', {'de': 'Klappe', 'en': 'Flap', 'tr': 'Kapak'}),
]


def extra_dim_label(feld: str, sprache: str = "de") -> str:
    """Die Bezeichnung eines weiteren Masses in der Belegsprache; unbekannte
    Sprache heisst Deutsch."""
    for name, labels in EXTRA_DIM_FIELDS:
        if name == feld:
            return labels.get(sprache) or labels["de"]
    return feld

#: Fracht-Woerter je Belegsprache: die Frachtzeile auf AB und Lieferschein
#: (`frachtbezeichnung`) und der Frei-Haus-Hinweis bei den Summen der AB. Bis
#: 2026-09-28 stand das auch im englischen und tuerkischen PDF deutsch. Die
#: Woerter der Transporttabelle des Angebots sind mit ihr entfallen (seit
#: 2026-10-21 Versandkosten je Stueckzahl, CLAUDE.md 5.5i).
FRACHT_TEXTE = {
    "de": {"transport": "Transportkosten", "frei": "Frei Haus",
           "spedition": "Frachtkosten per Spedition", "auf_palette": "auf Palette",
           "paketdienst": "Frachtkosten per Paketdienst"},
    "en": {"transport": "Transport costs", "frei": "free delivery",
           "spedition": "Freight costs by forwarding agent",
           "auf_palette": "on pallet", "paketdienst": "Freight costs by parcel service"},
    "tr": {"transport": "Nakliye maliyeti", "frei": "ücretsiz teslimat",
           "spedition": "Nakliye bedeli (nakliye firması ile)",
           "auf_palette": "palet üzerinde", "paketdienst": "Nakliye bedeli (kargo ile)"},
}


def fracht_texte(sprache: str) -> dict:
    return FRACHT_TEXTE.get(sprache) or FRACHT_TEXTE["de"]


# =========================================================================
# ANGEBOT (CLAUDE.md 5.5i)
# =========================================================================

#: Laendername der Rechnungsanschrift -> Laenderschluessel der Spediteurspreise
#: im Transportrechner (`transportConstants.COUNTRY_MAP` im Browser).
TRANSPORT_LAENDER_NAMEN = {
    'deutschland': 'de', 'germany': 'de',
    'österreich': 'au', 'austria': 'au',
    'schweiz': 'ch', 'switzerland': 'ch',
    'niederlande': 'nl', 'netherlands': 'nl',
    'belgien': 'be', 'belgium': 'be',
    'frankreich': 'fr', 'france': 'fr',
    'dänemark': 'dk', 'denmark': 'dk',
    'schweden': 'swe', 'sweden': 'swe',
    'tschechien': 'cze', 'czech': 'cze',
    'türkei': 'tr', 'turkey': 'tr',
}

#: ISO-Code der Rechnungsanschrift -> Laenderschluessel (Oesterreich heisst
#: im Transportrechner ``au``).
ISO_ZU_TRANSPORT = {"DE": "de", "AT": "au", "CH": "ch", "NL": "nl", "BE": "be",
                    "FR": "fr", "DK": "dk", "SE": "swe", "CZ": "cze", "TR": "tr"}

#: Laenderschluessel -> Spalten der Spediteurspreise (`transportConstants.CA`).
TRANSPORT_LAENDER_ALIASE = {
    'de': ['de'], 'au': ['au'], 'ch': ['ch'], 'nl': ['nl'],
    'be': ['be', 'bel'], 'fr': ['fr'], 'dk': ['dk', 'dk_1palette'],
    'swe': ['swe', 'swe_1palette'], 'cze': ['cze'],
}

#: Betraege aus dem Transportrechner wie ``pp`` im Browser - die Regel steht in
#: `utils.pricing.rechnerbetrag` (dort auch fuer die Frei-Haus-Regel).
_preis = rechnerbetrag


def _geld(wert, sprache: str) -> str:
    """`betrag` als Einheit, die nicht umbricht: in den schmalen Spalten des
    Angebots stand "83,89" sonst in der einen und "€" in der naechsten Zeile
    (CSS ``.geld`` in `templates/sales_quote`)."""
    return f'<span class="geld">{betrag(wert, sprache)}</span>'


#: Stueckzahl als ganze Zahl - dieselbe Lesart wie die Frei-Haus-Regel
#: (`utils.pricing.stueckzahl`), damit Spalten und Regel dieselben Mengen sehen.
_ganzzahl = stueckzahl


def angebot_frei_haus(items: list, tcd: dict, schwelle) -> bool:
    """Geht das Angebot frei Haus? Liefertext und Zellen „Versandkosten“ des
    Angebots-PDFs fragen **dieselbe** Regel wie die berechnete Fracht
    (`utils.pricing.auftrag_frei_haus`, CLAUDE.md 5.5i/5.6b) - hier steht
    keine eigene Fassung mehr."""
    return auftrag_frei_haus(items, tcd, schwelle)


#: Die Stueckzahlen einer Position (Spalten des Angebots) - `utils.pricing`.
_angebotsmengen = angebotsmengen


def _staffelpreis(pos: dict, menge: int) -> float:
    """VK je 1.000 einer Stueckzahl ohne bepreiste Variante: der Preis der
    Staffel, fuer die Basismenge sonst der Preis der Position
    (`approved_price_per_1000` ohne Varianten: Verkaufspreis vor dem flachen
    Feld, CLAUDE.md 5.6b). 0 heisst: kein Preis."""
    for staffel in pos.get("staffed_prices") or []:
        if isinstance(staffel, dict) and _ganzzahl(staffel.get("quantity")) == menge:
            preis = _zahl(staffel.get("price_per_1000")) or 0.0
            if preis > 0:
                return preis
    if menge and menge == _ganzzahl(pos.get("quantity")):
        return approved_price_per_1000({**pos, "variants": []})
    return 0.0


def _variantenpreis(varianten: list, schluessel: tuple, menge: int) -> float:
    """``selected_vk_per_1000`` der ersten Variante mit diesem Material und
    dieser Menge, die einen VK traegt (mehrere Lieferanten je Material und
    Menge sind moeglich); 0 ohne."""
    for variante in varianten:
        if (material_schluessel(variante) == schluessel
                and _ganzzahl(variante.get("quantity")) == menge):
            preis = _zahl(variante.get("selected_vk_per_1000")) or 0.0
            if preis > 0:
                return preis
    return 0.0


def _transport_daten(ergebnisse: list, label: str) -> dict:
    """``daten[0]`` des Rechner-Ergebnisses mit ``titel == label`` (Preise je
    Anbieter), sonst leer."""
    eintrag = next((r for r in ergebnisse or []
                    if isinstance(r, dict) and r.get("titel") == label), None)
    daten = (eintrag or {}).get("daten")
    if isinstance(daten, list) and daten and isinstance(daten[0], dict):
        return daten[0]
    return {}


def _paletten_anzahl(auswahl: dict) -> int:
    """Wie viele Europaletten der Aufschlag meint: aus ``paletteKey``
    ("paul_weidlich-3xeuropalette"), sonst 1."""
    treffer = re.search(r"(\d+)\s*x\s*europalette", str(auswahl.get("paletteKey") or ""), re.I)
    anzahl = int(treffer.group(1)) if treffer else 1
    return anzahl if 1 <= anzahl <= 99 else 1


# =========================================================================
# LIEFERSCHEIN (CLAUDE.md 5.15)
# =========================================================================

#: Versandeinheiten auf dem Lieferschein: Bezeichnung je Einheit, Mehrzahl,
#: in dieser Reihenfolge. `palette_type` "euro"/"einweg" der Verpackungsposition.
VERSANDEINHEITEN = (
    ("euro", "Europalette", "Europaletten"),
    ("einweg", "Einwegpalette", "Einwegpaletten"),
    ("palette", "Palette", "Paletten"),
    ("paket", "Paket", "Pakete"),
)

def _einheit_art(pi: dict) -> str:
    """Art der Versandeinheit einer Verpackungsposition.

    Ohne `pack_type` gilt Palette - dieselbe Vorgabe wie in Pickliste und
    Fracht-Formular (`pack_type || 'palette'`).
    """
    if (pi.get("pack_type") or "palette") == "paket":
        return "paket"
    typ = pi.get("palette_type")
    return typ if typ in ("euro", "einweg") else "palette"


def versandeinheiten(verpackung: list) -> str:
    """Versandeinheiten aus den Verpackungspositionen: "1 Europalette",
    "2 Europaletten, 3 Pakete".

    Eine Einheit ist eine Paletten-Gruppe (`pallet_group_id`: was auf eine
    physische Palette kommt); eine Position ohne Gruppe ist ihre eigene
    Einheit. Die Art kommt von der ersten Position der Gruppe.
    """
    einheiten: dict = {}
    for pi in verpackung or []:
        if not isinstance(pi, dict):
            continue
        schluessel = pi.get("pallet_group_id") or f"position:{pi.get('id')}"
        einheiten.setdefault(schluessel, _einheit_art(pi))
    teile = []
    for art, einzahl, mehrzahl in VERSANDEINHEITEN:
        anzahl = sum(1 for a in einheiten.values() if a == art)
        if anzahl:
            teile.append(f"{anzahl} {einzahl if anzahl == 1 else mehrzahl}")
    return ", ".join(teile)


def frachtbezeichnung(verpackung: list, sprache: str = "de") -> list:
    """Bezeichnung der Frachtposition nach Versandart, als Zeilen.

    Nur Pakete: "per Paketdienst"; sonst (auch ohne Angabe) "per Spedition"
    mit "auf Palette" darunter, wie im Muster. Lieferschein (deutsch) und AB
    (de/en/tr, ohne Verpackungspositionen also immer Spedition) teilen sie.
    """
    texte = fracht_texte(sprache)
    arten = {_einheit_art(pi) for pi in verpackung or [] if isinstance(pi, dict)}
    if arten and arten <= {"paket"}:
        return [texte["paketdienst"]]
    return [texte["spedition"], texte["auf_palette"]]


def _datum_text(value, sprache: str = "de") -> str:
    """TT.MM.JJJJ oder leer - ohne Rueckfall auf "heute" wie `_safe_date`.

    Englisch ``DD/MM/YYYY`` wie die Mails (`email_service.belegdatum`)."""
    if not value:
        return ""
    muster = "%d/%m/%Y" if sprache == "en" else "%d.%m.%Y"
    if isinstance(value, datetime):
        return value.strftime(muster)
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).strftime(muster)
    except (TypeError, ValueError):
        return ""


def _menge_text(value) -> str:
    """8100 -> "8.100" (deutscher Tausenderpunkt)."""
    try:
        return f"{int(value or 0):,}".replace(",", ".")
    except (TypeError, ValueError):
        return ""


def _zahl(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _datum_oder_text(value) -> str:
    """TT.MM.JJJJ aus einem datetime oder ISO-Text ("Bestellt am" der
    Rechnung, CLAUDE.md 5.6f). Bis 2026-10-22 stand dort der rohe Zeitstempel
    "2026-10-13 00:00:00": die Vorlage escapte den Wert, bevor sie ihn als
    Datum erkennen konnte. Ein Text, der kein Datum ist (Altbestand), bleibt
    stehen; leer bleibt leer."""
    if value is None or value == "":
        return ""
    return _datum_text(value) or str(value)


def foliengewicht(zeilen) -> str:
    """Das Foliengewicht als Text, "403,62 kg netto" - ohne bekanntes Gewicht leer.

    ``zeilen``: je Position ``(weight_per_1000, Menge)``; das Gewicht ist kg
    je 1.000 Stueck, also Summe Gewicht x Menge / 1.000. Eine Stelle fuer
    Lieferschein (CLAUDE.md 5.15) und Rechnungs-PDF (5.6f); an der Rechnung
    selbst steht es nicht vorbelegt, nur von Hand. Positionen ohne Gewicht
    zaehlen nicht mit; hat keine eines, gibt es keine Zeile statt "0 kg".
    """
    kg = 0.0
    bekannt = False
    for gewicht, menge in zeilen or ():
        g = _zahl(gewicht)
        if not g:
            continue
        bekannt = True
        kg += g * (_zahl(menge) or 0) / 1000
    return f"{masszahl(round(kg, 2))} kg netto" if bekannt else ""


# =========================================================================
# GUTSCHRIFT (CLAUDE.md 5.6d)
# =========================================================================

def _rechnungsposition(item: dict, positionen: list):
    """Die Rechnungsposition, aus der eine Gutschriftsposition entstand.

    Ueber den Verweis `invoice_item_id`, den der Gutschrift-Dialog setzt;
    zeigt er ins Leere, gibt es keine. Altbestand ohne Verweis: nur bei
    genau einer Position mit gleichem Produktnamen und gleicher
    Artikelnummer - geraten wird nicht.
    """
    ref = item.get("invoice_item_id")
    if ref:
        return next((p for p in positionen if p.get("id") == ref), None)
    name = item.get("article_name") or ""
    if not name:
        return None
    treffer = [p for p in positionen
               if (p.get("article_name") or "") == name
               and (p.get("article_number") or "") == (item.get("article_number") or "")]
    return treffer[0] if len(treffer) == 1 else None


def _gutschrift_zeile(pos: int, menge: str, bezeichnung: str,
                      preis: str, gesamt: str) -> str:
    """Eine Zeile von Rechnung, Gutschrift, Storno-Rechnung, AB und
    Bestellung (CLAUDE.md 5.6f/5.6d/5.6e/5.5h/5.5g):
    Pos., Menge, Bezeichnung, Preis/1.000, Gesamtpreis - alles schon escaped
    bzw. formatiert. Eine Spalte "Art.-Nr." gibt es seit 2026-10-22 nicht
    mehr, die Nummer steht in der Bezeichnung unter dem fetten Produktnamen
    (`templates/artikelnummer.name_mit_nummer`)."""
    return (f'<tr><td>{pos}</td><td class="r">{menge}</td>'
            f'<td>{bezeichnung}</td><td class="r">{preis}</td><td class="r">{gesamt}</td></tr>')


class PDFService:
    """Centralized PDF generation service"""

    def __init__(self, company_info: dict = None):
        self.company_info = company_info or self._default_company_info()
        self._product_settings_cache = None
        self._articles_cache = []
        # Key: f"{template_id}:{template_version}" (version can be None -> "latest")
        self._templates_cache = {}

    # =====================================================================
    # CORE UTILITIES
    # =====================================================================

    def _format_number(self, value: int) -> str:
        """Format number with German thousands separator"""
        return f"{value:,}".replace(",", ".")

    def _safe_date(self, value, default_days_offset: int = 0) -> datetime:
        """Safely parse a date value, returning a default if None or invalid"""
        if value is None:
            return datetime.now() + timedelta(days=default_days_offset)

        if isinstance(value, datetime):
            return value

        if isinstance(value, str):
            try:
                return datetime.fromisoformat(value.replace('Z', '+00:00'))
            except (ValueError, TypeError):
                return datetime.now() + timedelta(days=default_days_offset)

        return datetime.now() + timedelta(days=default_days_offset)

    def _default_company_info(self) -> dict:
        return {
            "name": "Business Central GmbH",
            "address": "Musterstraße 123",
            "city": "12345 Berlin",
            "phone": "+49 30 123456789",
            "email": "info@business-central.de",
            "tax_number": "DE123456789",
            "website": "www.business-central.de",
            "bank_name": "",
            "iban": "",
            "bic": ""
        }

    def set_company_info(self, company_settings: dict):
        """Update company info from database settings"""
        if company_settings:
            # Einmal an der Quelle escapen (AUDIT.md #5). Diese Werte wandern in
            # Kopf, Fuss und Zahlungsblock **jedes** Belegs und werden dort in
            # rund zwei Dutzend f-Strings eingesetzt - hier ist die einzige
            # Stelle, an der man sie vollstaendig erwischt.
            g = lambda *keys: esc(next((company_settings.get(k) for k in keys
                                        if company_settings.get(k)), ''))
            self.company_info = {
                # `or`, nicht der Vorgabewert von `get`: ein gespeichertes `None`
                # stand sonst als "Firma None" in der Fusszeile (bis 2026-10-20).
                "name": esc(f"{company_settings.get('company_name') or 'Business Central'} "
                            f"{company_settings.get('legal_form') or ''}".strip()),
                "company_name": g('company_name') or esc('Business Central'),
                "street": g('street'),
                "address": g('street'),
                "postal_code": g('postal_code'),
                "city": g('city'),
                "phone": g('phone'),
                "fax": g('fax'),
                "email": g('email'),
                "tax_number": g('vat_id', 'tax_number'),
                "website": g('website'),
                "managing_director": g('managing_director'),
                "commercial_register": g('commercial_register'),
                "commercial_register_number": g('commercial_register_number'),
                "bank_name": g('bank_name'),
                "iban": g('iban'),
                "bic": g('bic'),
                # AGB-Adresse fuer den Brieftext des Angebots (CLAUDE.md 5.5i).
                "terms_url": g('terms_url'),
                # Base64-Daten bzw. URL: das Escaping veraendert sie nicht
                # (der Zeichenvorrat enthaelt nichts Escapebares), schuetzt
                # aber davor, mit `"` aus dem src-Attribut auszubrechen.
                "logo_data": esc(company_settings.get('logo_data', '')),
                "logo_url": esc(company_settings.get('logo_url', '')),
            }

    def set_translation_data(self, product_settings: dict = None, articles: list = None):
        """Set product settings and articles for translation lookups"""
        self._product_settings_cache = product_settings
        self._articles_cache = articles or []

    def set_cliche_multipliers(self, multipliers: dict = None):
        """Klischee-Faktoren je Farbanzahl (aus den Produkteinstellungen).

        Ohne Aufruf gilt überall Faktor 1 – Bestandsverhalten.
        """
        self._cliche_multipliers = multipliers or {}

    def _cliche_for(self, pos: dict):
        """Effektive Klischeekosten einer Position: ``(betrag, faktor)``.

        Klischees fallen je Farbe an; der erfasste Betrag ist der Grundpreis
        je Platte. Rechenlogik geteilt mit ``utils/pricing.py``.
        """
        from utils.pricing import resolve_cliche_multiplier
        raw = pos.get('cliche_costs')
        base = float(raw) if raw and float(raw) > 0 else 0.0
        if base <= 0:
            return 0.0, 1
        factor = resolve_cliche_multiplier(
            pos.get('color_count'), getattr(self, '_cliche_multipliers', None)
        )
        return round(base * factor, 2), factor

    def set_templates_data(self, templates_map: dict = None):
        """Provide pre-loaded Product-Templates keyed by f"{template_id}:{version}".

        templates_map:
          {
            "<tpl_id>:<version>": {"id":..., "name":..., "fields":[...], "version":...},
            "<tpl_id>:latest":    {...},   # Fallback-Schema
          }
        """
        self._templates_cache = templates_map or {}

    def _resolve_template_schema(self, template_id, template_version):
        """Resolve the template schema for an item – uses the shared renderer."""
        from services.template_renderer import resolve_template_schema
        return resolve_template_schema(self._templates_cache, template_id, template_version)

    @staticmethod
    def _escape(text) -> str:
        """HTML-escape – delegates to shared renderer."""
        from services import template_renderer
        return template_renderer._escape(text)

    # =====================================================================
    # SHARED FORMATTING HELPERS
    # =====================================================================

    def _format_customer(self, customer_data: dict) -> tuple:
        """Format customer name and address"""
        if not customer_data:
            return "Unbekannter Kunde", ""

        # Alle Werte escapen (AUDIT.md #5): der Firmenname landet ungefiltert
        # im Beleg-HTML. Ein Kunde namens
        # `Musterfirma<a rel="attachment" href="file:///proc/self/environ">.</a>`
        # haette sonst die Server-Umgebung ins PDF gehaengt. Die `<br>` unten
        # setzt diese Funktion selbst - sie bleiben Markup.
        company = esc(customer_data.get("company") or customer_data.get("company_name"))
        first_name = esc(customer_data.get("first_name", ""))
        last_name = esc(customer_data.get("last_name", ""))

        if company:
            name = company
            if first_name and last_name:
                name += f"<br>z.Hd. {first_name} {last_name}"
            elif first_name or last_name:
                name += f"<br>z.Hd. {first_name} {last_name}".strip()
        else:
            name = f"{first_name} {last_name}".strip()

        billing = customer_data.get("billing_address") or {}
        street = esc(billing.get("street") or customer_data.get("street") or customer_data.get("address") or "")
        postal_code = esc(billing.get("postal_code") or customer_data.get("postal_code") or "")
        city = esc(billing.get("city") or customer_data.get("city") or "")
        country = esc(billing.get("country") or customer_data.get("country") or "")

        address = ""
        if street:
            address = street
        if postal_code or city:
            address += f"<br>{postal_code} {city}".strip()
        if country and country.lower() != "deutschland":
            address += f"<br>{country}"

        return name, address

    def _generate_items_table(self, items: list, columns: list) -> str:
        """Generate HTML table for line items"""
        header_map = {
            "description": ("Beschreibung", "40%", "left"),
            "article_name": ("Produkt", "25%", "left"),
            "variant_number": ("Artikel", "15%", "left"),
            "quantity": ("Menge", "10%", "center"),
            "unit": ("Einheit", "8%", "center"),
            "unit_price": ("Einzelpreis", "15%", "right"),
            "price_per_1000": ("Preis/1000", "15%", "right"),
            "tax_rate": ("MwSt.", "10%", "right"),
            "net_amount": ("Netto", "15%", "right"),
            "total": ("Gesamt", "15%", "right"),
        }

        html = "<table class='items-table'><thead><tr>"
        for col in columns:
            label, width, align = header_map.get(col, (col, "auto", "left"))
            html += f"<th style='width: {width}; text-align: {align};'>{label}</th>"
        html += "</tr></thead><tbody>"

        for item in items:
            html += "<tr>"
            for col in columns:
                _, _, align = header_map.get(col, (col, "auto", "left"))
                value = item.get(col, "")
                if col in ["unit_price", "price_per_1000", "net_amount", "total"]:
                    value = betrag(value)
                elif col == "tax_rate":
                    value = f"{float(value or 0):.0f}%"
                elif col == "quantity":
                    value = self._format_number(int(value or 0))
                html += f"<td style='text-align: {align};'>{esc(value)}</td>"
            html += "</tr>"

        html += "</tbody></table>"
        return html

    # =====================================================================
    # SHARED TRANSLATION & SPEC HELPERS
    # =====================================================================

    @staticmethod
    def _is_valid(val) -> bool:
        """Check if a value is meaningful (not None/empty/'-'/'0')"""
        if not val:
            return False
        if isinstance(val, str) and val.lower() in ('none', '', '-', '0'):
            return False
        return True

    @staticmethod
    def _decorate(decorations: dict, key: str, value: str) -> str:
        """Append decoration text for a property if it exists"""
        d = decorations.get(key)
        # `value` ist beim Aufruf bereits escaped, der Schmuecktext noch nicht.
        return f"{value} {esc(d)}" if d else value

    @staticmethod
    def _tr_prop(translations: dict, prop_key: str, value):
        """Translate a property value using label from product settings"""
        if not value:
            return value
        return translations.get(prop_key, {}).get(value, value)

    @staticmethod
    def _tr_article(article_translations: dict, language: str, article_id: str, fallback: str) -> str:
        """Translate article name if translation exists"""
        if language == "de":
            return fallback
        return article_translations.get(article_id, fallback)

    @staticmethod
    def _get_finish_map(language: str) -> dict:
        """Get material finish label map for given language"""
        return FINISH_MAPS.get(language, FINISH_MAPS["de"])

    @staticmethod
    def _get_sides_map(language: str) -> dict:
        """Get print sides label map for given language"""
        return SIDES_MAPS.get(language, SIDES_MAPS["de"])

    @staticmethod
    def _get_cliche_label(language: str) -> str:
        """Get cliche costs label for given language"""
        return {
            "de": "Klischeekosten pro Farbe zu",
            "en": "Cliché costs for",
            "tr": "Klişe maliyeti",
        }.get(language, "Klischeekosten pro Farbe zu")

    @staticmethod
    def _get_colors_label(language: str) -> str:
        """Get 'colors' label for given language"""
        return {"de": "Farben", "en": "colors", "tr": "renk"}.get(language, "Farben")

    def _build_translations(self, language: str) -> dict:
        """Build translation lookup dict from product settings cache"""
        translations = {}
        ps = getattr(self, '_product_settings_cache', None)
        if not ps:
            return translations
        for prop_key in TRANSLATION_PROP_KEYS:
            lookup = {}
            for item in ps.get(prop_key, []):
                val = item.get('value', '')
                tr = (
                    item.get('translations', {}).get(language)
                    or item.get('label')
                    or item.get('translations', {}).get('de')
                )
                if tr:
                    lookup[val] = tr
                    lookup[val.lower()] = tr
                    lookup[val.upper()] = tr
            if lookup:
                translations[prop_key] = lookup
        return translations

    def _build_article_translations(self, language: str) -> dict:
        """Build article name translations for non-German languages"""
        article_translations = {}
        if language != "de" and hasattr(self, '_articles_cache'):
            for art in self._articles_cache:
                art_tr = art.get('translations', {}).get(language, {})
                if art_tr.get('name'):
                    article_translations[art.get('id', '')] = art_tr['name']
        return article_translations

    def _extract_company_display(self, primary: str) -> dict:
        """Extract company display info for PDF header"""
        company_name = (
            self.company_info.get('company_name')
            or self.company_info.get('name')
            or 'Business Central'
        )
        company_street = self.company_info.get('street') or self.company_info.get('address') or ''
        company_plz = self.company_info.get('postal_code') or ''
        company_city = self.company_info.get('city') or ''
        company_plz_city = f"{company_plz} {company_city}".strip()
        company_phone = self.company_info.get('phone') or ''
        company_fax = self.company_info.get('fax') or ''
        company_email = self.company_info.get('email') or ''
        company_logo = self.company_info.get('logo_data') or self.company_info.get('logo_url') or ''

        if company_logo:
            logo_html = f'<img src="{company_logo}" style="max-height: 50px; max-width: 150px; object-fit: contain;" />'
        else:
            logo_html = (
                f'<div style="font-size: 18px; font-weight: bold; color: {primary};">'
                f'{company_name}</div>'
            )

        return {
            'company_name': company_name,
            'company_street': company_street,
            'company_plz_city': company_plz_city,
            'company_phone': company_phone,
            'company_fax': company_fax,
            'company_email': company_email,
            'logo_html': logo_html,
        }

    @staticmethod
    def _build_extra_dims(item: dict, sprache: str = "de") -> list:
        """„Bodenfalte: 80 mm“ je gesetztem weiteren Mass, Bezeichnung in der
        Belegsprache (`EXTRA_DIM_FIELDS`)."""
        extra_dims = []
        for field, labels in EXTRA_DIM_FIELDS:
            val = item.get(field)
            if val:
                label = labels.get(sprache) or labels["de"]
                extra_dims.append(f"{label}: {esc(masszahl(val))} mm")
        return extra_dims

    def _build_item_specs(
        self, item: dict, translations: dict, language: str,
        finish_map: dict, sides_map: dict,
        show_alternatives: bool = True,
        include_weight: bool = True,
    ) -> list:
        """Build product specification lines for a position/item.

        Returns a list of spec strings to be joined with <br>.
        ``include_weight=False`` laesst die Zeile "X kg/1000" weg - der
        Lieferschein nennt das Gewicht in einer eigenen Zeile am Ende.
        """
        specs = []
        decorations = item.get('decorations') or {}

        # 1. Format (dimensions)
        width = item.get('width')
        length_val = item.get('length')
        # masse_text: "89 x 67 mm", ohne Laenge (Meterware) "Breite 400 mm" -
        # kein Strich als Ersatz (seit 2026-11-26).
        format_text = masse_text(width, length_val, language)
        if format_text:
            specs.append(esc(format_text))

        # Extra dimensions
        extra_dims = self._build_extra_dims(item, language)
        if extra_dims:
            specs.append(" | ".join(extra_dims))

        # 2. Weight per 1000
        weight = item.get('weight_per_1000')
        if weight and include_weight:
            specs.append(f"{esc(masszahl(weight))} kg/1000")

        # 3. Material + thickness
        material_raw = (item.get('material') or '').lower()
        if material_raw:
            material_display = esc(
                self._tr_prop(translations, 'material_types', material_raw)
                or material_raw.upper()
            )
            mat_str = material_display
            thickness = item.get('material_thickness')
            if thickness:
                mat_str += f" {esc(masszahl(thickness))} µ"
            # Material-Optik anhängen
            mat_look = item.get('material_look')
            if mat_look:
                ml_display = esc(self._tr_prop(translations, 'material_look_options', mat_look) or mat_look)
                mat_str += f", {ml_display}"
            specs.append(self._decorate(decorations, 'material', mat_str))
        elif item.get('material_look'):
            ml = item.get('material_look')
            ml_display = esc(self._tr_prop(translations, 'material_look_options', ml) or ml)
            specs.append(ml_display)

        # 3b. Compound materials
        for cm in (item.get('compound_materials') or []):
            cm_mat = (cm.get('material') or '').lower()
            cm_display = esc(
                self._tr_prop(translations, 'material_types', cm_mat)
                or cm_mat.upper()
            )
            cm_thick = esc(masszahl(cm.get('thickness')))
            if cm_mat and cm_thick:
                specs.append(f"+ {cm_display} {cm_thick} µ")

        # 4. Print: sides / color count
        colors_label = self._get_colors_label(language)
        print_sides = item.get('print_sides')
        color_count = item.get('color_count')
        print_parts = []
        if self._is_valid(print_sides):
            # Die Optionen aus Einstellungen → Produkt tragen aus dem Label
            # erzeugte Slugs (z. B. `ds1`), nicht `one_sided`/`two_sided`. Erst
            # dort nachschlagen – sonst stand im PDF der rohe Slug, während die
            # E-Mail (email_service._tr_setting) längst das Label zeigte.
            # `sides_map` bleibt als Fallback für Altdaten mit den Enum-Werten.
            ps_display = esc(
                translations.get('print_sides_options', {}).get(print_sides)
                or sides_map.get(print_sides, print_sides)
            )
            print_parts.append(
                self._decorate(decorations, 'print_sides', ps_display)
            )
        if color_count and str(color_count) != '0':
            # Ist die Farbanzahl eine konfigurierte Option, steht ihr Label für
            # sich – genau wie im Frontend (shared/ProductSpecDisplay.js). Ein
            # angehängtes „Farben" ergäbe sonst „fz2 Farben". Nur Altdaten mit
            # reiner Zahl behalten das Suffix („4 Farben").
            cc_label = translations.get('color_count_options', {}).get(color_count)
            print_parts.append(esc(cc_label) if cc_label else f"{esc(color_count)} {colors_label}")
        # Druckmotiv anhängen
        print_motif = item.get('print_motif')
        if print_motif:
            pm_display = esc(self._tr_prop(translations, 'print_motif_options', print_motif) or print_motif)
            motif_label = {"de": "Motiv", "en": "Motif", "tr": "Motif"}.get(language, "Motiv")
            print_parts.append(f"{motif_label}: {pm_display}")
        if print_parts:
            specs.append(' / '.join(print_parts))

        # 5. Dynamic Product-Template values (dyn. Formular-Builder)
        template_specs = self._build_template_specs(item, language, show_alternatives=show_alternatives)
        specs.extend(template_specs)

        return specs

    def _build_template_specs(self, item: dict, language: str, show_alternatives: bool = True,
                              alternativen: Optional[str] = None) -> list:
        """Render dynamic Product-Template values as spec-lines.

        Delegates to the shared renderer; expects pre-loaded templates via
        set_templates_data().
        Returns list like ["<b>Bündelung:</b> 5er",
                          "<b>Druck-Motiv:</b> 242 <i>(Alt: 342)</i>"].
        ``alternativen``: Schreibweise der Alternativen (das Angebot:
        "242 alternativ 342"), ohne Angabe wie bisher.
        """
        from services import template_renderer
        return template_renderer.build_template_specs_html(
            item, self._templates_cache, language, show_alternatives=show_alternatives,
            decorations=item.get('decorations'), alternativen=alternativen,
        )

    # =====================================================================
    # INVOICE PDF
    # =====================================================================

    def generate_invoice_html(self, invoice: dict, customer_data: dict = None,
                              kontext: dict = None) -> str:
        """HTML des Rechnungs-PDFs nach dem Muster der Betreiberin
        ("RG 474846 KD 5844", CLAUDE.md 5.6f) - im Aufbau wie Gutschrift
        (5.6d) und Storno (5.6e).

        Eine Storno-Rechnung (``is_storno``) hat ihre eigene Vorlage
        (`generate_storno_invoice_html`); fuer sie gilt ihr eigener Kontext.

        ``kontext`` baut der Router (`routes/invoices.py::_rechnungs_kontext`):

        * ``produkte``: die Produkte der Positionen nach ID (Warennummer);
        * ``bestellmengen``: ``{Positions-ID: Menge}`` aus der AB bzw. dem
          Angebot (`helpers.bestellmengen_der_rechnung`);
        * ``neutrale_etiketten``: das Kennzeichen des Laufzettels zur Rechnung;
        * ``zahlungsart``: `helpers.zahlungsart_text` aus dem Zahlungsziel -
          der Rueckfall, wenn ``payment_method_text`` leer ist;
        * ``notiz_ist_intern``: die Notiz ist der interne Hinweis der
          automatischen Rechnung und steht nicht als Bemerkung da;
        * ``bearbeiter``: der Zugang, der die Rechnung angelegt hat
          (`routes/helpers/bearbeiter.bearbeiter_des_belegs`) - bei der
          automatischen Rechnung, wer "Abgeholt" gesetzt hat. Kopfblock wie im
          Angebot (`templates/kopfblock`), ohne ihn die Firmendaten.

        Ohne Kontext entsteht die Rechnung trotzdem, nur ohne diese Angaben.
        Alle Werte sind roh, escaped wird hier.

        **Nichts selbst gerechnet.** Zeilen ueber `invoice_line_amounts`/
        `transport_lines`, Summen ueber `utils/tax` - dieselben Stellen wie die
        ZUGFeRD-XML (CLAUDE.md 5.6). Der Skontobetrag ueber
        `utils/pricing.skontobetrag` aus genau diesem Bruttobetrag, wie
        `payment-info`; das Foliengewicht ueber `foliengewicht`, wie der
        Lieferschein.
        """
        if invoice.get('is_storno'):
            return self.generate_storno_invoice_html(invoice, customer_data, kontext)
        from .templates import invoice as invoice_tpl
        from utils.laufzettel import NEUTRALE_ETIKETTEN
        from utils.pricing import skonto_gilt, skontobetrag
        from utils.tax import build_tax_groups, totals_from_groups

        kontext = kontext or {}
        produkte = kontext.get("produkte") or {}
        bestellmengen = kontext.get("bestellmengen") or {}
        neutral = bool(kontext.get("neutrale_etiketten"))
        primary = PRIMARY_COLOR
        cd = self._extract_company_display(primary)
        customer_name, customer_address = self._format_customer(customer_data)
        kunde = customer_data or {}

        # Beschriftungen aus den Produkteinstellungen (`set_translation_data`,
        # vom Router ueber `_prepare_pdf_service` geladen).
        translations = self._build_translations("de")
        finish_map = self._get_finish_map("de")
        sides_map = self._get_sides_map("de")

        items_html = ""
        tax_lines = []
        gewichte = []
        pos_counter = 0
        for item in invoice.get("items") or []:
            if not isinstance(item, dict):
                continue
            # Betraege ueber `utils/pricing.invoice_line_amounts` - dieselbe
            # Stelle, aus der die ZUGFeRD-XML ihre Zeilen zieht.
            net, cliche, _faktor = invoice_line_amounts(
                item, getattr(self, '_cliche_multipliers', None)
            )
            tax_lines.append({'net': net, 'tax_rate': item.get('tax_rate')})
            if cliche > 0:
                tax_lines.append({'net': cliche, 'tax_rate': item.get('tax_rate')})

            name = esc(item.get("article_name") or "")
            menge = _zahl(item.get("quantity")) or 0
            gewicht = _zahl(item.get("weight_per_1000"))
            gewichte.append((gewicht, menge))
            pos_counter += 1

            # Die Bezeichnung aus den Feldern der Position, wie Storno und
            # Gutschrift. Die beim Anlegen gespeicherte `description` nur noch
            # fuer Altbestand ohne Spezifikationsfelder: dort standen
            # Rohschluessel ("two_sided / 2"), weil ihr Baustein den
            # Optionsschluessel statt des Rueckfalls zurueckgab. Die
            # Artikelnummer steht direkt unter dem Namen (CLAUDE.md 7).
            beschreibung = name_mit_nummer(name, item.get("article_number"))
            specs = self._build_item_specs(
                item, translations, "de", finish_map, sides_map,
                show_alternatives=False,
                include_weight=False,
            )
            if specs:
                beschreibung += [f"<div>{spec}</div>" for spec in specs]
            elif item.get("description"):
                beschreibung.append(f"<div>{esc_multiline(item.get('description'))}</div>")
            if neutral:
                beschreibung.append(f"<div>{esc(NEUTRALE_ETIKETTEN)}</div>")
            # Bestellt ist, was in der AB steht; ohne Zuordnung keine Zeile.
            bestellmenge = bestellmengen.get(item.get("id"))
            if bestellmenge:
                beschreibung.append(f"<div>Bestellmenge: {_menge_text(bestellmenge)} Stück</div>")
            # Geliefert und berechnet ist die Menge der Rechnungsposition.
            if menge:
                beschreibung.append(f"<div>Liefermenge: {_menge_text(round(menge))} Stück</div>")
            bloecke = [f'<div>{"".join(beschreibung)}</div>'] if beschreibung else []

            warennr = (produkte.get(item.get("article_id")) or {}).get("customs_tariff_number")
            block = []
            if gewicht:
                block.append(f"<div>Nettogewicht/1.000 Stk.: {esc(masszahl(gewicht))} kg</div>")
            if warennr:
                block.append(f"<div>Warennummer: {esc(warennr)}</div>")
            if block:
                bloecke.append(f'<div class="abstand">{"".join(block)}</div>')

            items_html += _gutschrift_zeile(
                pos_counter, _menge_text(round(menge)),
                "".join(bloecke), money_de(_zahl(item.get("price_per_1000")) or 0), money_de(net))

            # Klischee als eigene Zeile wie bisher: Menge 1, Betrag mit Faktor.
            if cliche > 0:
                pos_counter += 1
                items_html += _gutschrift_zeile(
                    pos_counter, "1", f"<div>Klischeekosten pro Farbe zu {name}</div>",
                    money_de(cliche), money_de(cliche))

        # Die Fracht als eigene Zeile, aufgeteilt wie in der ZUGFeRD-XML
        # (`pricing.transport_lines`). Beide muessen auf den Cent dieselben
        # Zahlen zeigen: die XML ist das fuehrende Dokument, das PDF das, was
        # der Kunde liest (CLAUDE.md 5.6).
        anbieter = invoice.get("transport_provider")
        for fracht in transport_lines(invoice.get('transport_costs'), tax_lines):
            tax_lines.append({'net': fracht['net'], 'tax_rate': fracht['tax_rate']})
            pos_counter += 1
            items_html += _gutschrift_zeile(
                pos_counter, "1",
                f"<div>{esc(fracht['name'])}</div>"
                + (f"<div>{esc(anbieter)}</div>" if anbieter else ""),
                money_de(fracht['net']), money_de(fracht['net']))

        tax_groups = build_tax_groups(tax_lines, customer_data)
        net_total, _tax_total, gross_total = totals_from_groups(tax_groups)

        # Steuerzeilen je Gruppe: Beschriftung und Steuerbetrag (steuerfrei
        # also 0,00 EUR); die Begruendung steht als Hinweis unter der Summe.
        tax_rows_html = ""
        tax_notes = []
        for group in tax_groups:
            tax_rows_html += (f"<tr><td>{esc(group.case.label)}</td>"
                              f'<td class="r">{money_de(group.tax_amount)}</td></tr>')
            if group.case.is_exempt and group.case.exemption_reason:
                tax_notes.append(group.case.exemption_reason)
        tax_notes_html = ""
        if tax_notes:
            tax_notes_html = ('<div class="hinweise">'
                              + "<br>".join(esc(n) for n in tax_notes) + "</div>")

        # Zahlungsart und darunter die Fristen. Skonto nur, wenn die Rechnung
        # Tage, Prozentsatz und Frist traegt (`skonto_gilt`, wie payment-info).
        faellig = _datum_text(invoice.get("due_date"))
        frist = _datum_text(invoice.get("skonto_deadline"))
        fristen = []
        if skonto_gilt(invoice) and frist:
            skonto = skontobetrag(gross_total, invoice.get("skonto_percentage"))
            fristen.append(f"<div>mit Skonto zahlbar bis zum {esc(frist)} // "
                           f"<strong>Skontobetrag: {money_de(skonto)}</strong></div>")
            if faellig:
                fristen.append(f"<div>netto zahlbar bis zum {esc(faellig)}</div>")
        elif faellig:
            fristen.append(f"<div>zahlbar bis zum {esc(faellig)}</div>")

        # Foliengewicht: von Hand gesetzt (`foil_weight`), sonst gerechnet wie
        # auf dem Lieferschein; ohne bekanntes Gewicht keine Zeile.
        gewicht_text = esc(invoice.get("foil_weight") or foliengewicht(gewichte))

        # Lieferung an: die Lieferadresse der Rechnung, sonst die erste
        # Lieferadresse des Kunden (die Reihenfolge der E-Rechnung,
        # `einvoice_generator._lieferanschrift`). Die Rechnungsanschrift steht
        # schon oben; ein zweites Mal waere sie keine Angabe.
        lieferadresse = {
            "company": invoice.get("delivery_address_name"),
            "street": invoice.get("delivery_address_street"),
            # PLZ und Ort stehen dort in einem Feld.
            "city": invoice.get("delivery_address_city"),
            "country": invoice.get("delivery_address_country"),
        }
        if not any(str(lieferadresse[k] or "").strip() for k in ("company", "street", "city")):
            lieferadresse = next((a for a in kunde.get("delivery_addresses") or []
                                  if isinstance(a, dict)), None)

        # Absenderzeile wie Gutschrift und Storno: Firmenname in der
        # Markenfarbe, dahinter Strasse und Ort (schon escaped).
        adresse = " • ".join(filter(None, [cd["company_street"], cd["company_plz_city"]]))
        trenner = " /" if adresse else ""
        absenderzeile = f'<span class="firma">{cd["company_name"]}{trenner}</span> {adresse}'.strip()

        kopf = {
            # Kopfblock: Bearbeiter, Durchwahl (sonst Firmentelefon), Fax,
            # E-Mail (sonst die der Firma); Nummer und Datum kommen dazu.
            **kopfwerte(kontext.get("bearbeiter"), cd),
            "lieferschein_nr": esc(invoice.get("delivery_note_number")),
            "bestellt_von": esc(invoice.get("ordered_by")),
            "bestellt_am": esc(_datum_oder_text(invoice.get("ordered_date"))),
            "referenz": esc(invoice.get("internal_reference")),
            # Die Kundennummer aus dem Stammsatz - bis 2026-10-22 standen hier
            # die ersten acht Zeichen der Kunden-ID.
            "kunden_nr": esc(kunde.get("customer_number")),
            "ust_nr": esc(invoice.get("customer_vat_id") or kunde.get("vat_id")
                          or kunde.get("tax_number")),
        }

        # Bemerkungen - ausser dem internen Hinweis der automatischen Rechnung
        # ("Automatisch erstellt bei Warenausgang …"), den der Router erkennt
        # (`notiz_ist_intern`, wie `AUTO_NOTIZ` am Lieferschein).
        notes = "" if kontext.get("notiz_ist_intern") else invoice.get("notes")
        return invoice_tpl.render(
            nummer=esc(invoice.get("invoice_number")),
            datum=esc(_datum_text(invoice.get("invoice_date") or invoice.get("created_at"))),
            kopf=kopf,
            absenderzeile=absenderzeile,
            customer_name=customer_name, customer_address=customer_address,
            logo_html=cd["logo_html"],
            items_html=items_html,
            lieferung=esc(invoice.get("delivery_terms")),
            zahlungsart=esc(invoice.get("payment_method_text") or kontext.get("zahlungsart")),
            fristen_html="".join(fristen),
            foliengewicht=gewicht_text,
            lieferung_an_html=self._lieferanschrift_html(lieferadresse),
            net_total=net_total, tax_rows_html=tax_rows_html, gross_total=gross_total,
            tax_notes_html=tax_notes_html,
            notes_html=esc_multiline(notes) if notes else "",
            company=cd, company_info=self.company_info, primary=primary,
        )

    # =====================================================================
    # STORNO INVOICE PDF (CLAUDE.md 5.6e)
    # =====================================================================

    def generate_storno_invoice_html(self, invoice: dict, customer_data: dict = None,
                                     kontext: dict = None) -> str:
        """HTML der Storno-Rechnung nach dem Muster der Betreiberin.

        ``kontext`` baut der Router (`routes/invoices.py::_storno_kontext`):
        ``original`` (die stornierte Rechnung: Nummer, Datum, Positionen),
        ``produkte`` (nach ID, fuer die Warennummer) und ``bestellmengen``
        (``{Storno-Positions-ID: Menge}`` aus der AB bzw. dem Angebot,
        `helpers.bestellmengen_der_rechnung`). Ohne Kontext entsteht der Beleg
        trotzdem, nur ohne diese Angaben. Alle Werte sind roh, escaped wird
        hier.

        **Betraege wie gespeichert.** Zeilen ueber `invoice_line_amounts`/
        `transport_lines`, Summen ueber `utils/tax` - dieselben Stellen wie
        die ZUGFeRD-XML (TypeCode 384). Die Vorlage zeigt Menge und
        Gesamtpreis negativ, den Preis je 1.000 positiv.
        """
        from .templates import storno_invoice as st_tpl
        from utils.tax import build_tax_groups, totals_from_groups

        kontext = kontext or {}
        original = kontext.get("original") or {}
        produkte = kontext.get("produkte") or {}
        bestellmengen = kontext.get("bestellmengen") or {}
        primary = PRIMARY_COLOR
        cd = self._extract_company_display(primary)
        customer_name, customer_address = self._format_customer(customer_data)
        kunde = customer_data or {}

        translations = self._build_translations("de")
        finish_map = self._get_finish_map("de")
        sides_map = self._get_sides_map("de")

        original_nummer = (original.get("invoice_number")
                           or invoice.get("storno_of_invoice_number") or "")
        original_datum = _datum_text(original.get("invoice_date") or original.get("created_at"))
        bezug = esc(f"{original_nummer} v. {original_datum}" if original_datum else original_nummer)
        original_positionen = [p for p in original.get("items") or [] if isinstance(p, dict)]

        items_html = ""
        tax_lines = []
        pos_counter = 0
        for item in invoice.get("items") or []:
            if not isinstance(item, dict):
                continue
            # Betraege allein aus der Storno-Position - wie die XML. Klischee
            # (und unten die Fracht) sind am Storno negativ (CLAUDE.md 5.6e).
            net, cliche, _faktor = invoice_line_amounts(
                item, getattr(self, '_cliche_multipliers', None)
            )
            tax_lines.append({'net': net, 'tax_rate': item.get('tax_rate')})
            if cliche:
                tax_lines.append({'net': cliche, 'tax_rate': item.get('tax_rate')})

            # Altbestand: `create_storno` kopierte bis 2026-10-20 nur einen Teil
            # der Spezifikation (keine Template-Werte, Optik, Motiv). Die
            # Beschreibung darf dann auf die eindeutig passende Position der
            # Originalrechnung zurueckgreifen (gleicher Name und gleiche
            # Artikelnummer, wie bei der Gutschrift), die Betraege nie.
            rpos = _rechnungsposition(item, original_positionen)
            daten = {**(rpos or {}),
                     **{k: v for k, v in item.items() if v not in (None, "", [], {})}}
            name = esc(daten.get("article_name") or "")
            pos_counter += 1

            beschreibung = name_mit_nummer(name, daten.get("article_number"))
            specs = self._build_item_specs(
                daten, translations, "de", finish_map, sides_map,
                show_alternatives=False,
                include_weight=False,
            )
            if specs:
                beschreibung += [f"<div>{spec}</div>" for spec in specs]
            elif daten.get("description"):
                beschreibung.append(f"<div>{esc_multiline(daten.get('description'))}</div>")
            # Bestellt ist, was in der AB steht; ohne Zuordnung keine Zeile.
            bestellmenge = bestellmengen.get(item.get("id"))
            if bestellmenge:
                beschreibung.append(f"<div>Bestellmenge: {_menge_text(bestellmenge)} Stück</div>")
            # Geliefert (und berechnet) war die Menge der Rechnungsposition -
            # hier als Betrag, ohne das Minus der Mengenspalte.
            liefermenge = abs(_zahl(item.get("quantity")) or 0)
            if liefermenge:
                beschreibung.append(f"<div>Liefermenge: {_menge_text(liefermenge)} Stück</div>")
            bloecke = [f'<div>{"".join(beschreibung)}</div>'] if beschreibung else []

            gewicht = _zahl(daten.get("weight_per_1000"))
            warennr = (produkte.get(daten.get("article_id")) or {}).get("customs_tariff_number")
            block = []
            if gewicht:
                block.append(f"<div>Nettogewicht/1.000 Stk.: {esc(masszahl(gewicht))} kg</div>")
            if warennr:
                block.append(f"<div>Warennummer: {esc(warennr)}</div>")
            if block:
                bloecke.append(f'<div class="abstand">{"".join(block)}</div>')

            items_html += _gutschrift_zeile(
                pos_counter, st_tpl.menge(item.get("quantity")), "".join(bloecke),
                st_tpl.preis(item.get("price_per_1000")), st_tpl.betrag(net))

            # Wie die Ware: Menge mit Minus, Preis positiv, Betrag wie gespeichert.
            if cliche:
                pos_counter += 1
                items_html += _gutschrift_zeile(
                    pos_counter, st_tpl.zusatzmenge(cliche),
                    f"<div>Klischeekosten pro Farbe zu {name}</div>",
                    st_tpl.preis(cliche), st_tpl.betrag(cliche))

        # Fracht wie auf der Rechnung (`transport_lines`): `create_storno`
        # uebernimmt sie mit Minus, aufgeteilt wie dort.
        anbieter = invoice.get("transport_provider")
        for fracht in transport_lines(invoice.get('transport_costs'), tax_lines):
            tax_lines.append({'net': fracht['net'], 'tax_rate': fracht['tax_rate']})
            pos_counter += 1
            items_html += _gutschrift_zeile(
                pos_counter, st_tpl.zusatzmenge(fracht['net']),
                f"<div>{esc(fracht['name'])}</div>"
                + (f"<div>{esc(anbieter)}</div>" if anbieter else ""),
                st_tpl.preis(fracht['net']), st_tpl.betrag(fracht['net']))

        tax_groups = build_tax_groups(tax_lines, customer_data)
        net_total, _tax_total, gross_total = totals_from_groups(tax_groups)

        # Steuerzeilen wie auf der Rechnung: je Gruppe Beschriftung und
        # Steuerbetrag, Befreiungen als Hinweis darunter.
        tax_rows_html = ""
        tax_notes = []
        for group in tax_groups:
            tax_rows_html += (f"<tr><td>{esc(group.case.label)}</td>"
                              f'<td class="r">{st_tpl.betrag(group.tax_amount)}</td></tr>')
            if group.case.is_exempt and group.case.exemption_reason:
                tax_notes.append(group.case.exemption_reason)
        tax_notes_html = ""
        if tax_notes:
            tax_notes_html = ('<div class="hinweise">'
                              + "<br>".join(esc(n) for n in tax_notes) + "</div>")

        # Absenderzeile wie Gutschrift und Lieferschein: Firmenname in der
        # Markenfarbe, dahinter Strasse und Ort (schon escaped).
        adresse = " • ".join(filter(None, [cd["company_street"], cd["company_plz_city"]]))
        trenner = " /" if adresse else ""
        absenderzeile = f'<span class="firma">{cd["company_name"]}{trenner}</span> {adresse}'.strip()

        return st_tpl.render(
            nummer=esc(invoice.get("invoice_number")),
            datum=esc(_datum_text(invoice.get("invoice_date") or invoice.get("created_at"))),
            bezug=bezug,
            kunden_nr=esc(kunde.get("customer_number")),
            ust_nr=esc(kunde.get("vat_id") or kunde.get("tax_number")),
            absenderzeile=absenderzeile,
            customer_name=customer_name, customer_address=customer_address,
            logo_html=cd["logo_html"],
            items_html=items_html,
            lieferung=esc(invoice.get("delivery_terms")),
            zahlungsart=esc(invoice.get("payment_method_text")),
            net_total=net_total, tax_rows_html=tax_rows_html, gross_total=gross_total,
            tax_notes_html=tax_notes_html,
            company=cd, company_info=self.company_info, primary=primary,
        )

    # =====================================================================
    # CREDIT NOTE PDF
    # =====================================================================

    def generate_credit_note_html(self, credit_note: dict, customer_data: dict = None,
                                  kontext: dict = None) -> str:
        """HTML der Gutschrift "Rechnungskorrektur" (CLAUDE.md 5.6d).

        ``kontext`` baut der Router (`routes/invoices.py::_gutschrift_kontext`):
        ``rechnung`` (die Rechnung der Gutschrift: Nummer, Datum,
        Lieferbedingung, Positionen), ``produkte`` (nach ID, fuer die
        Warennummer) und ``bestellmengen`` (``{invoice_item_id: Menge}`` aus
        der AB, `helpers.bestellmengen_der_rechnung`). Ohne Kontext entsteht
        der Beleg trotzdem, nur ohne diese Angaben. Alle Werte sind roh,
        escaped wird hier.

        **Betraege wie auf der Rechnung, Vorzeichen nur in der Anzeige.**
        Zeilen ueber `invoice_line_amounts`/`transport_lines`, Summen ueber
        `utils/tax` - dieselben Stellen wie die ZUGFeRD-XML der Gutschrift,
        die positiv bleibt. Das Minus setzt die Vorlage.
        """
        from .templates import credit_note as cn_tpl
        from utils.tax import build_tax_groups, totals_from_groups

        kontext = kontext or {}
        rechnung = kontext.get("rechnung") or {}
        produkte = kontext.get("produkte") or {}
        bestellmengen = kontext.get("bestellmengen") or {}
        primary = PRIMARY_COLOR
        cd = self._extract_company_display(primary)
        customer_name, customer_address = self._format_customer(customer_data)
        kunde = customer_data or {}

        translations = self._build_translations("de")
        finish_map = self._get_finish_map("de")
        sides_map = self._get_sides_map("de")

        rechnungsnummer = (rechnung.get("invoice_number")
                           or credit_note.get("original_invoice_number") or "")
        rechnungsdatum = _datum_text(rechnung.get("invoice_date") or rechnung.get("created_at"))
        bezug = esc(f"{rechnungsnummer} v. {rechnungsdatum}" if rechnungsdatum else rechnungsnummer)
        rechnungspositionen = [p for p in rechnung.get("items") or [] if isinstance(p, dict)]

        items_html = ""
        tax_lines = []
        pos_counter = 0
        for item in credit_note.get("items") or []:
            if not isinstance(item, dict):
                continue
            # Betraege allein aus der Gutschriftsposition - wie die XML.
            net, cliche, _faktor = invoice_line_amounts(
                item, getattr(self, '_cliche_multipliers', None)
            )
            tax_lines.append({'net': net, 'tax_rate': item.get('tax_rate')})
            if cliche > 0:
                tax_lines.append({'net': cliche, 'tax_rate': item.get('tax_rate')})

            rpos = _rechnungsposition(item, rechnungspositionen)
            # Die Beschreibung darf auf die Rechnungsposition zurueckgreifen
            # (Altbestand trug keine Spezifikation), die Betraege nie.
            daten = {**(rpos or {}),
                     **{k: v for k, v in item.items() if v not in (None, "", [], {})}}
            name = esc(daten.get("article_name") or "")
            pos_counter += 1

            bloecke = [f"<div>Gutschrift zu unserer Rechnung {bezug}</div>"]
            beschreibung = name_mit_nummer(name, daten.get("article_number"))
            specs = self._build_item_specs(
                daten, translations, "de", finish_map, sides_map,
                show_alternatives=False,
                include_weight=False,
            )
            if specs:
                beschreibung += [f"<div>{spec}</div>" for spec in specs]
            elif daten.get("description"):
                beschreibung.append(f"<div>{esc_multiline(daten.get('description'))}</div>")
            # Bestellt ist, was in der AB steht, nicht die (oft gelieferte)
            # Menge der Rechnungsposition. Ohne Zuordnung keine Zeile.
            bestellmenge = bestellmengen.get((rpos or {}).get("id"))
            if bestellmenge:
                beschreibung.append(f"<div>Bestellmenge: {_menge_text(bestellmenge)} Stück</div>")
            if beschreibung:
                bloecke.append(f'<div class="abstand">{"".join(beschreibung)}</div>')

            laut_rechnung = item.get("invoiced_quantity")
            tatsaechlich = item.get("actual_quantity")
            if laut_rechnung is not None and tatsaechlich is not None:
                bloecke.append(
                    '<div class="abstand">'
                    f"<div>Liefermenge laut Rechnung: {_menge_text(laut_rechnung)} Stück</div>"
                    f"<div>tatsächliche Liefermenge: {_menge_text(tatsaechlich)} Stück</div>"
                    "</div>")

            kunden_nr = daten.get("customer_article_number")
            if kunden_nr:
                bloecke.append(f'<div class="abstand">Ihre Art.-Nr.: {esc(kunden_nr)}</div>')

            gewicht = _zahl(daten.get("weight_per_1000"))
            warennr = (produkte.get(daten.get("article_id")) or {}).get("customs_tariff_number")
            block = []
            if gewicht:
                block.append(f"<div>Nettogewicht/1.000 Stück: {esc(masszahl(gewicht))} kg</div>")
            if warennr:
                block.append(f"<div>Warennummer: {esc(warennr)}</div>")
            if block:
                bloecke.append(f'<div class="abstand">{"".join(block)}</div>')

            items_html += _gutschrift_zeile(
                pos_counter, cn_tpl.minus_menge(item.get("quantity")), "".join(bloecke),
                money_de(abs(_zahl(item.get("price_per_1000")) or 0)), cn_tpl.minus_betrag(net))

            if cliche > 0:
                pos_counter += 1
                items_html += _gutschrift_zeile(
                    pos_counter, cn_tpl.minus_menge(1),
                    f"<div>Klischeekosten pro Farbe zu {name}</div>",
                    money_de(cliche), cn_tpl.minus_betrag(cliche))

        # Die Fracht wird mit gutgeschrieben, aufgeteilt wie auf der Rechnung.
        anbieter = credit_note.get("transport_provider")
        for fracht in transport_lines(credit_note.get('transport_costs'), tax_lines):
            tax_lines.append({'net': fracht['net'], 'tax_rate': fracht['tax_rate']})
            pos_counter += 1
            items_html += _gutschrift_zeile(
                pos_counter, cn_tpl.minus_menge(1),
                f"<div>{esc(fracht['name'])}</div>"
                + (f"<div>{esc(anbieter)}</div>" if anbieter else ""),
                money_de(fracht['net']), cn_tpl.minus_betrag(fracht['net']))

        tax_groups = build_tax_groups(tax_lines, customer_data)
        net_total, _tax_total, gross_total = totals_from_groups(tax_groups)

        # Steuerzeilen wie auf der Rechnung: je Gruppe Beschriftung und
        # Steuerbetrag, Befreiungen als Hinweis darunter.
        tax_rows_html = ""
        tax_notes = []
        for group in tax_groups:
            tax_rows_html += (f"<tr><td>{esc(group.case.label)}</td>"
                              f'<td class="r">{cn_tpl.minus_betrag(group.tax_amount)}</td></tr>')
            if group.case.is_exempt and group.case.exemption_reason:
                tax_notes.append(group.case.exemption_reason)
        tax_notes_html = ""
        if tax_notes:
            tax_notes_html = ('<div class="hinweise">'
                              + "<br>".join(esc(n) for n in tax_notes) + "</div>")

        # Absenderzeile wie Lieferschein und Mahnbrief: Firmenname in der
        # Markenfarbe, dahinter Strasse und Ort (schon escaped).
        adresse = " • ".join(filter(None, [cd["company_street"], cd["company_plz_city"]]))
        trenner = " /" if adresse else ""
        absenderzeile = f'<span class="firma">{cd["company_name"]}{trenner}</span> {adresse}'.strip()

        begruendung = credit_note.get("reason_description")

        return cn_tpl.render(
            nummer=esc(credit_note.get("credit_note_number")),
            datum=esc(_datum_text(credit_note.get("credit_note_date") or credit_note.get("credit_date")
                                  or credit_note.get("created_at"))),
            bezug=bezug,
            kunden_nr=esc(kunde.get("customer_number")),
            ust_nr=esc(kunde.get("vat_id") or kunde.get("tax_number")),
            absenderzeile=absenderzeile,
            customer_name=customer_name, customer_address=customer_address,
            logo_html=cd["logo_html"],
            items_html=items_html,
            begruendung_html=esc_multiline(begruendung) if begruendung else "",
            lieferung=esc(rechnung.get("delivery_terms")),
            zahlungsart=esc(cn_tpl.ZAHLUNGSART.get(credit_note.get("settlement_type") or "", "")),
            net_total=net_total, tax_rows_html=tax_rows_html, gross_total=gross_total,
            tax_notes_html=tax_notes_html,
            company=cd, company_info=self.company_info, primary=primary,
        )

    # =====================================================================
    # DUNNING LETTER PDF
    # =====================================================================

    def generate_dunning_html(self, kontext: dict) -> str:
        """HTML des Mahnbriefs (CLAUDE.md 5.6c) - ein Brief je Mahnlauf.

        ``kontext`` baut der Router (`routes/invoices.py::_mahnbrief_kontext`):
        ``kunde`` (roh), ``zeilen`` (je Rechnung Datum, Beleg-Nr., Netto, MwSt,
        Brutto, bereits gezahlt, Tage offen, Stufe), ``datum``, ``frist`` und
        ``unterzeichner`` (der anlegende Zugang). Escaped wird in der Vorlage;
        die Firmendaten sind es seit `set_company_info` schon.
        """
        from .templates import dunning as dunning_tpl
        primary = PRIMARY_COLOR
        cd = self._extract_company_display(primary)
        firma = {
            "company_name": cd["company_name"],
            "street": cd["company_street"],
            "plz_city": cd["company_plz_city"],
            "city": self.company_info.get("city") or "",
            "logo_html": cd["logo_html"],
            "info": self.company_info,
        }
        return dunning_tpl.render(
            firma=firma,
            kunde=kontext.get("kunde"),
            zeilen=kontext.get("zeilen") or [],
            datum=kontext.get("datum"),
            frist=kontext.get("frist"),
            unterzeichner=kontext.get("unterzeichner"),
            primary=primary,
        )

    # =====================================================================
    # SALES QUOTE PDF (CLAUDE.md 5.5i)
    # =====================================================================

    def generate_sales_quote_html(
        self, quote: dict, customer_data: dict = None,
        language: str = "de", business_rules: dict = None, kontext: dict = None,
    ) -> str:
        """HTML des Angebots nach dem Muster der Betreiberin (CLAUDE.md 5.5i),
        in der Belegsprache (de/en/tr, sonst Deutsch).

        ``kontext`` baut der Router (`routes/helpers/angebot_pdf.angebot_pdf_kontext`),
        alle Werte roh, escaped wird hier: ``bearbeiter`` (Zugang des Anlegers:
        Vor- und Nachname, ``phone``, ``email``, ``job_title``), ``angesprochen``
        (die Person fuer die Anrede), ``referenz`` ("Ihre Anfrage") und
        ``zahlungsart`` (fertiger Text). Ohne Kontext entsteht das Angebot
        trotzdem: Anrede aus dem Kunden, Kopf mit den Firmendaten.

        **Keine Summen.** Preise je 1.000 aus Varianten, Staffeln und dem
        Basispreis (`_angebot_materialien`, `_staffelpreis`), Klischee ueber
        `_cliche_for`, Versand je Stueckzahl aus dem Transportrechner
        (`_angebot_versand`) - nichts wird zu einem Betrag aufsummiert.
        """
        from services.email_service import anrede_fuer
        from utils.liefertermine import lieferzeit_spanne
        from utils.preisgueltigkeit import gueltig_bis, gueltigkeit_tage
        from utils.pricing import frei_haus_schwelle
        from utils.tax import resolve_tax_case
        from .templates import sales_quote as tpl

        sprache = language if language in tpl.LANG else "de"
        t = tpl.texte(sprache)
        kontext = kontext or {}
        kunde = customer_data or {}
        regeln = business_rules or {}
        primary = PRIMARY_COLOR
        cd = self._extract_company_display(primary)
        customer_name, customer_address = self._format_customer(customer_data)

        # Paketversand-Regeln wie im Transport-Dialog: ohne gepflegte Regeln
        # die Vorgabe (`DEFAULT_PARCEL_RULES` im Browser).
        paket = regeln.get("parcel_shipping")
        if not isinstance(paket, dict) or not paket:
            paket = PAKETVERSAND_VORGABE
        schwelle = frei_haus_schwelle(regeln)
        tcd = quote.get("transport_calculation_data")
        tcd = tcd if isinstance(tcd, dict) else {}
        umgebung = {
            "t": t, "sprache": sprache,
            "translations": self._build_translations(sprache),
            "article_translations": self._build_article_translations(sprache),
            "sides_map": self._get_sides_map(sprache),
            "tcd": tcd, "paket": paket, "schwelle": schwelle,
            "laender": self._transport_laender(tcd, kunde),
        }
        positionen = quote.get("items") or []
        # Eine Regel fuer Liefertext, Zellen und berechnete Fracht (CLAUDE.md
        # 5.5i/5.6b): geht das Angebot frei, steht in jeder Zelle „frei Haus“.
        umgebung["angebot_frei"] = angebot_frei_haus(positionen, tcd, schwelle)
        bloecke = "".join(self._angebotsblock(pos, index, umgebung)
                          for index, pos in enumerate(positionen) if isinstance(pos, dict))

        # Kopf: der Zugang, der das Angebot angelegt hat (CLAUDE.md 5.11), im
        # gemeinsamen Kopfblock von Angebot, Bestellung und Rechnung - ohne
        # Durchwahl das Firmentelefon, ohne Adresse die der Firma.
        bearbeiter = kontext.get("bearbeiter") or {}
        name = bearbeiter_name(bearbeiter)
        funktion = str(bearbeiter.get("job_title") or "").strip()
        angebotsdatum = self._safe_date(quote.get("quote_date") or quote.get("created_at"))
        bis = gueltig_bis(quote.get("valid_until"), angebotsdatum)
        tage = gueltigkeit_tage(bis, angebotsdatum)
        kopf = {**kopfwerte(bearbeiter, cd),
                "datum": esc(_datum_text(angebotsdatum, sprache))}

        # Absenderzeile wie AB und Lieferschein (schon escaped).
        adresse = " • ".join(filter(None, [cd["company_street"], cd["company_plz_city"]]))
        trenner = " /" if adresse else ""
        absenderzeile = f'<span class="firma">{cd["company_name"]}{trenner}</span> {adresse}'.strip()

        von, bis_wochen = lieferzeit_spanne(positionen)
        if von and bis_wochen and von != bis_wochen:
            lieferzeit = t["lieferzeit_spanne"].format(von=masszahl(von), bis=masszahl(bis_wochen))
        elif von or bis_wochen:
            lieferzeit = t["lieferzeit_wochen"].format(n=masszahl(bis_wochen or von))
        else:
            lieferzeit = t["lieferzeit_offen"]

        gueltigkeit = t["gueltigkeit_text"].format(
            tage=tage, einheit=t["tag_1"] if tage == 1 else t["tag_n"],
            datum=esc(_datum_text(bis, sprache)))

        fall = resolve_tax_case(19.0, customer_data)
        notes = quote.get("notes")
        unterzeichner = esc(name)
        if name and funktion:
            unterzeichner = f"{unterzeichner} – {esc(funktion)}"

        return tpl.render(
            nummer=esc(quote.get("quote_number")),
            kopf=kopf,
            absenderzeile=absenderzeile,
            customer_name=customer_name, customer_address=customer_address,
            anrede=anrede_fuer(kontext.get("angesprochen", kunde), sprache),
            agb_adresse=self.company_info.get("terms_url") or "",
            kd_nr=esc(kunde.get("customer_number")) or "–",
            referenz=esc(kontext.get("referenz") or quote.get("customer_reference")) or "–",
            bloecke_html=bloecke,
            notes_html=esc_multiline(notes) if notes else "",
            lieferung_html=t["lieferung_frei" if umgebung["angebot_frei"]
                             else "lieferung_unfrei"].format(
                land=esc(self._angebot_land(kunde, t)), grenze=_geld(schwelle, sprache)),
            lieferzeit=lieferzeit,
            gueltigkeit=gueltigkeit,
            zahlung=esc(kontext.get("zahlungsart")) or "–",
            firma=self.company_info.get("name") or cd["company_name"],
            unterzeichner=unterzeichner,
            logo_html=cd["logo_html"],
            company=cd, company_info=self.company_info, primary=primary,
            tax_exempt=fall.is_exempt, tax_exemption_reason=esc(fall.exemption_reason),
            language=sprache,
        )

    def _angebotsblock(self, pos: dict, index: int, u: dict) -> str:
        """Der Block einer Position (CLAUDE.md 5.5i): Kopfzeile (Produktname,
        darunter die Artikelnummer wie auf allen Belegen, CLAUDE.md 7), Druck-,
        Beutel- und Materialeigenschaften, Format, Stueckzahlen, Preise je
        1.000, Versandkosten, Kunden-Artikelnummer. ``index`` ist die Stelle in
        ``items`` - darueber findet `_angebot_versand` die Kombination des
        Transportrechners. ``u``: Sprache, Uebersetzungen und Transportdaten
        aus `generate_sales_quote_html`."""
        from utils.transport_kombinationen import einzel_label_der_menge
        from .templates import sales_quote as tpl
        from .templates.order_confirmation import stueck

        t, sprache, tr = u["t"], u["sprache"], u["translations"]
        deko = pos.get("decorations") if isinstance(pos.get("decorations"), dict) else {}
        name = esc(self._tr_article(u["article_translations"], sprache,
                                    pos.get("article_id", ""), pos.get("article_name") or ""))
        # Die Nummer als eigene Zeile unter dem Namen, nicht mehr "{Name} ·
        # Artikel {Nummer}" in einer Zeile (Entscheidung vom 2026-10-22).
        kopfzeile = "".join(name_mit_nummer(name, pos.get("variant_number"), sprache))

        # Preis je Kombination (seit 2026-11-27): mit Preiszeilen voller
        # Identitaet die Tabelle aus `utils.angebotstabelle` - nur angebotene
        # Zeilen, Block je Druck bei mehr als einem. Altbestand (`None`) und
        # Positionen ohne angebotene Zeile bleiben beim bisherigen Weg.
        tabelle = angebotstabelle(pos)
        if tabelle is not None and not tabelle["materialien"]:
            tabelle = None
        if tabelle is not None:
            return self._angebotsblock_tabelle(pos, index, u, tabelle)

        # Nach der Freigabe stehen in den Hauptfeldern die gewaehlten Werte;
        # das Angebot zeigt weiter das Angebotene (`offered_spec`, seit
        # 2026-11-27) - sonst stuende die gewaehlte Alternative als
        # Hauptauswahl **und** unter „alternativ“. Ohne `offered_spec`
        # (Altbestand) bleibt es, wie es war.
        if isinstance(pos.get("offered_spec"), dict):
            pos = {**pos, **angebotene_spezifikation(pos)}

        # Druck: Hauptwert samt Schmueckung, Alternativen immer als Text.
        haupt = self._druck_text(pos, tr, sprache, u["sides_map"]) or t["unbedruckt"]
        druck = tpl.mit_alternativen(
            self._decorate(deko, "print_sides", haupt),
            [self._druck_text(a, tr, sprache, u["sides_map"])
             for a in pos.get("print_alternatives") or [] if isinstance(a, dict)],
            sprache)
        druck += self._klischee_text(pos, t, sprache)

        beutel = self._angebot_beutel(pos, t, sprache)

        material, bepreist = self._angebot_materialien(pos, tr, sprache)

        format_html = self._angebot_format(pos, t, sprache)

        # Nur angebotene Zeilen (`is_offered` nicht False) - Altbestand traegt
        # das Feld nicht, dort sind es alle.
        mengen = _angebotsmengen({**pos, "variants": angebotene_zeilen(pos)})

        def zelle(preis):
            return _geld(preis, sprache) if preis and preis > 0 else "–"

        if bepreist:
            varianten = angebotene_zeilen(pos)
            preiszeilen = []
            for beschriftung, schluessel, mit_vk in bepreist:
                if mit_vk:
                    zellen = [zelle(_variantenpreis(varianten, schluessel, m)) for m in mengen]
                else:
                    zellen = [zelle(_staffelpreis(pos, m)) for m in mengen]
                preiszeilen.append((t["preis_material"].format(material=beschriftung)
                                    if beschriftung else t["preis"], zellen or ["–"]))
        else:
            preiszeilen = [(t["preis"], [zelle(_staffelpreis(pos, m)) for m in mengen] or ["–"])]

        versand = [self._angebot_versand(einzel_label_der_menge(pos, index, m), u)
                   for m in mengen] or ["–"]
        kunden_artnr = str(pos.get("customer_article_number") or "").strip()

        return tpl.positionsblock(
            titel=t["titel"].format(name=name),
            posnr=t["pos"].format(nr=esc(pos.get("position_number") or index + 1)),
            kopfzeile=kopfzeile,
            eigenschaften=[(t["druck"], druck), (t["beutel"], beutel),
                           (t["material"], material), (t["format"], format_html)],
            mengen=[stueck(m, sprache) for m in mengen] or ["–"],
            preiszeilen=preiszeilen,
            versand=versand,
            hinweis=t["kunden_artnr"].format(nr=esc(kunden_artnr)) if kunden_artnr else "",
            sprache=sprache,
        )

    def _angebot_beutel(self, pos: dict, t: dict, sprache: str) -> str:
        """Template-Werte; Alternativen als "Wert alternativ a, b"."""
        return " · ".join(self._build_template_specs(
            pos, sprache, show_alternatives=True, alternativen=t["alternativ"])) or "–"

    def _angebot_format(self, pos: dict, t: dict, sprache: str) -> str:
        """Zeile „Format“: Breite x Laenge fett, weitere Masse dahinter."""
        masse = []
        format_text = masse_text(pos.get("width"), pos.get("length"), sprache)
        if format_text:
            masse.append(f"<b>{esc(format_text)}</b>")
        masse += self._build_extra_dims(pos, sprache)
        format_html = " · ".join(masse) or "–"
        # "Breite x Länge" nur unter zwei Zahlen; ein einzelnes Mass nennt
        # seinen Namen selbst ("Breite 400 mm", seit 2026-11-26).
        if format_text and " x " in format_text:
            format_html += f'<br><span class="k">{t["format_hinweis"]}</span>'
        return format_html

    def _klischee_text(self, druck_quelle: dict, t: dict, sprache: str, *,
                       zeile: bool = False) -> str:
        """Die Klischeekosten einer Position fuer einen Druck: Grundbetrag
        (``cliche_costs``) x Faktor der Farbanzahl dieses Drucks
        (`_cliche_for`). ``zeile=False``: als Anhang der Zeile
        „Druckeigenschaften“ ("<br>Klischeekosten pro Farbe: …", wie bisher);
        ``zeile=True``: der Inhalt der Zeile „Klischeekosten:“ eines
        Druck-Blocks. Leer ohne Grundbetrag."""
        klischee, faktor = self._cliche_for(druck_quelle)
        if klischee <= 0:
            return ""
        anzahl = max(int(faktor or 1), 1)
        text = t["klischee_block" if zeile else "klischee"].format(
            preis=_geld(klischee / anzahl, sprache), n=anzahl,
            klischees=t["klischee_1"] if anzahl == 1 else t["klischee_n"],
            gesamt=_geld(klischee, sprache))
        return text if zeile else "<br>" + text

    def _angebotsblock_tabelle(self, pos: dict, index: int, u: dict, tabelle: dict) -> str:
        """Der Block einer Position mit Preiszeilen voller Identitaet
        (`utils.angebotstabelle`, Preis je Kombination, CLAUDE.md 5.4/5.5i).

        Grundlage sind nur die angebotenen Zeilen und die angebotene
        Spezifikation: Druck- und Materialeigenschaften nennen nur Drucke und
        Materialien mit angebotener Zeile.

        * **Ein Druck**: Aufbau wie `_angebotsblock` - Klischee an den
          Druckeigenschaften (Faktor dieses Drucks), Materialien mit VK je
          eine Preiszeile (Hauptmaterial zuerst, ohne eigenen VK aus Staffeln
          und Basispreis), ohne VK „alternativ …“; ganz ohne VK eine Zeile
          „Preis / 1.000“ aus Staffeln und Basispreis.
        * **Mehrere Drucke**: alle Materialien je eine Zeile unter
          Materialeigenschaften; die Preistabelle als Block je Druck
          („Druck: …“, je Material eine Preiszeile, „Klischeekosten:“ dieses
          Drucks - unbedruckt keine), die Klischeezeile an den
          Druckeigenschaften entfaellt.
        """
        from utils.preiszeilen import druck_schluessel
        from utils.transport_kombinationen import einzel_label_der_menge
        from .templates import sales_quote as tpl
        from .templates.order_confirmation import stueck

        t, sprache, tr = u["t"], u["sprache"], u["translations"]
        deko = pos.get("decorations") if isinstance(pos.get("decorations"), dict) else {}
        name = esc(self._tr_article(u["article_translations"], sprache,
                                    pos.get("article_id", ""), pos.get("article_name") or ""))
        kopfzeile = "".join(name_mit_nummer(name, pos.get("variant_number"), sprache))

        drucke, materialien = tabelle["drucke"], tabelle["materialien"]
        mehrere = len(drucke) > 1
        mengen = tabelle["mengen"]

        def druck_text(d):
            return self._druck_text(d, tr, sprache, u["sides_map"]) or t["unbedruckt"]

        haupt_druck = next((d for d in drucke if d["haupt"]), drucke[0])
        haupt_text = druck_text(haupt_druck)
        if haupt_druck["haupt"]:
            haupt_text = self._decorate(deko, "print_sides", haupt_text)
        druck = tpl.mit_alternativen(
            haupt_text, [druck_text(d) for d in drucke if d is not haupt_druck], sprache)
        if not mehrere:
            druck += self._klischee_text({**pos, "color_count": haupt_druck["color_count"]},
                                         t, sprache)

        def material_zeile(mat):
            text = self._material_text(mat, tr)
            if mat["haupt"] and (text or deko.get("material")):
                text = self._decorate(deko, "material", text).strip()
            return text or "–"

        def beschriftung(mat):
            text = self._material_text(mat, tr, mit_optik=tabelle["mit_optik"])
            return t["preis_material"].format(material=text) if text else t["preis"]

        def zelle(preis):
            return _geld(preis, sprache) if preis and preis > 0 else "–"

        def vk_zellen(m, d=None):
            """VK je Menge des Materials ``m`` (im Druck ``d``, sonst im einen)."""
            for mm, dd, preise in tabelle["zellen"]:
                if mm == m and (d is None or dd == d):
                    return [zelle(p) for p in preise]
            return ["–" for _ in mengen]

        staffel = [zelle(_staffelpreis(pos, m)) for m in mengen]
        druckbloecke = None
        preiszeilen = []
        if mehrere:
            material = "<br>".join(material_zeile(mat) for mat in materialien)
            druckbloecke = []
            for d, quelle in enumerate(drucke):
                unbedruckt = druck_schluessel(quelle) == ("", "", "")
                klischee = "" if unbedruckt else self._klischee_text(
                    {**pos, "color_count": quelle["color_count"]}, t, sprache, zeile=True)
                druckbloecke.append((
                    t["druck_block"].format(druck=druck_text(quelle)),
                    [(beschriftung(materialien[m]), [zelle(p) for p in preise] or ["–"])
                     for m, dd, preise in tabelle["zellen"] if dd == d],
                    klischee))
        elif not any(mat["mit_vk"] for mat in materialien):
            material = tpl.mit_alternativen(
                material_zeile(materialien[0]),
                [self._material_text(mat, tr) for mat in materialien[1:]], sprache)
            preiszeilen = [(t["preis"], staffel or ["–"])]
        else:
            zeilen_html, als_text = [], []
            for m, mat in enumerate(materialien):
                if mat["haupt"] or mat["mit_vk"]:
                    zeilen_html.append(material_zeile(mat))
                    preiszeilen.append((beschriftung(mat),
                                        (vk_zellen(m) if mat["mit_vk"] else staffel) or ["–"]))
                else:
                    text = self._material_text(mat, tr)
                    if text and text not in zeilen_html and text not in als_text:
                        als_text.append(text)
            material = tpl.mit_alternativen("<br>".join(zeilen_html), als_text, sprache)

        versand = [self._angebot_versand(einzel_label_der_menge(pos, index, m), u)
                   for m in mengen] or ["–"]
        kunden_artnr = str(pos.get("customer_article_number") or "").strip()

        return tpl.positionsblock(
            titel=t["titel"].format(name=name),
            posnr=t["pos"].format(nr=esc(pos.get("position_number") or index + 1)),
            kopfzeile=kopfzeile,
            eigenschaften=[(t["druck"], druck), (t["beutel"], self._angebot_beutel(pos, t, sprache)),
                           (t["material"], material),
                           (t["format"], self._angebot_format(pos, t, sprache))],
            mengen=[stueck(m, sprache) for m in mengen] or ["–"],
            preiszeilen=preiszeilen,
            versand=versand,
            hinweis=t["kunden_artnr"].format(nr=esc(kunden_artnr)) if kunden_artnr else "",
            sprache=sprache,
            druckbloecke=druckbloecke,
        )

    def _druck_text(self, quelle: dict, translations: dict, sprache: str,
                    sides_map: dict) -> str:
        """"1-seitig / 2 Farben / Motiv: dm" - Seiten, Farbanzahl, Motiv wie in
        `_build_item_specs`, ohne Schmueckung. Escaped; leer ohne Druck."""
        from .templates import sales_quote as tpl

        t = tpl.texte(sprache)
        teile = []
        seiten = quelle.get("print_sides")
        if isinstance(seiten, str) and self._is_valid(seiten):
            teile.append(esc(translations.get("print_sides_options", {}).get(seiten)
                             or sides_map.get(seiten, seiten)))
        farben = quelle.get("color_count")
        if isinstance(farben, (str, int)) and farben and str(farben) != "0":
            label = translations.get("color_count_options", {}).get(str(farben))
            teile.append(esc(label) if label else f"{esc(farben)} {t['farben']}")
        motiv = quelle.get("print_motif")
        if isinstance(motiv, str) and motiv:
            teile.append(f"{t['motiv']}: "
                         f"{esc(self._tr_prop(translations, 'print_motif_options', motiv) or motiv)}")
        return " / ".join(teile)

    def _material_text(self, quelle: dict, translations: dict, mit_optik: bool = True) -> str:
        """"HDPE 78 µ, transparent + PET 12 µ": Material mit Staerke, Optik
        (``mit_optik``) und Verbund in einer Zeile. Escaped; leer ohne Material."""
        roh = str(quelle.get("material") or "").strip()
        text = ""
        if roh:
            text = esc(self._tr_prop(translations, "material_types", roh.lower()) or roh.upper())
            if quelle.get("material_thickness"):
                text += f" {esc(masszahl(quelle.get('material_thickness')))} µ"
        optik = quelle.get("material_look")
        if mit_optik and isinstance(optik, str) and optik:
            optik = esc(self._tr_prop(translations, "material_look_options", optik) or optik)
            text = f"{text}, {optik}" if text else optik
        for verbund in quelle.get("compound_materials") or []:
            if not isinstance(verbund, dict):
                continue
            stoff = str(verbund.get("material") or "").strip()
            if stoff and verbund.get("thickness"):
                stoff = esc(self._tr_prop(translations, "material_types", stoff.lower()) or stoff.upper())
                text += f" + {stoff} {esc(masszahl(verbund.get('thickness')))} µ"
        return text.strip()

    def _angebot_materialien(self, pos: dict, translations: dict, sprache: str):
        """Die Zeile "Materialeigenschaften" und die Materialien mit eigener
        Preiszeile (CLAUDE.md 5.5i).

        **Regel:** Ein Material (Schluessel Material + Staerke + Verbund, wie
        ``variantenLabel`` in `purchase/inquiry/VariantsTable.js`) bekommt eine
        eigene Preiszeile, sobald in ``variants`` mindestens eine Variante dieses
        Materials einen ``selected_vk_per_1000`` traegt; solche Materialien stehen
        in der Materialzeile je in einer eigenen Zeile. Eine
        ``material_alternatives``-Alternative ohne jeden VK steht als Text
        "alternativ ..." (eine inline, mehrere je Zeile). Optik-Alternativen
        (gleiches Material, andere Optik) sind immer Text.

        Gibt es bepreiste Materialien, steht das Hauptmaterial immer zuerst und
        mit Preiszeile - ohne eigenen VK aus Staffeln und Basispreis. Liefert
        ``(html, [(beschriftung, schluessel, mit_vk)])``; die Liste ist leer,
        wenn keine Variante einen VK traegt (dann eine Zeile "Preis / 1.000").
        """
        from .templates import sales_quote as tpl

        deko = pos.get("decorations") if isinstance(pos.get("decorations"), dict) else {}
        varianten = angebotene_zeilen(pos)
        mit_vk = {material_schluessel(v) for v in varianten
                  if (_zahl(v.get("selected_vk_per_1000")) or 0) > 0}
        haupt = self._material_text(pos, translations)
        if haupt or deko.get("material"):
            haupt = self._decorate(deko, "material", haupt).strip()
        alternativen = [a for a in pos.get("material_alternatives") or [] if isinstance(a, dict)]

        if not mit_vk:
            return tpl.mit_alternativen(
                haupt or "–", [self._material_text(a, translations) for a in alternativen],
                sprache), []

        schluessel = material_schluessel(pos)
        zeilen = [haupt or "–"]
        bepreist = [(self._material_text(pos, translations, mit_optik=False), schluessel,
                     schluessel in mit_vk)]
        gezeigt = {schluessel}
        als_text = []
        for alternative in alternativen:
            k = material_schluessel(alternative)
            text = self._material_text(alternative, translations)
            if k in mit_vk and k not in gezeigt:
                zeilen.append(text or "–")
                bepreist.append((self._material_text(alternative, translations, mit_optik=False),
                                 k, True))
                gezeigt.add(k)
            elif text and text not in zeilen and text not in als_text:
                als_text.append(text)
        # Bepreiste Materialien, die nur noch in den Varianten stehen.
        for variante in varianten:
            k = material_schluessel(variante)
            if k in mit_vk and k not in gezeigt:
                text = self._material_text(variante, translations)
                zeilen.append(text or "–")
                bepreist.append((text, k, True))
                gezeigt.add(k)
        return tpl.mit_alternativen("<br>".join(zeilen), als_text, sprache), bepreist

    def _angebot_versand(self, label: str, u: dict) -> str:
        """Die Versandkosten einer Stueckzahl aus dem Transportrechner
        (CLAUDE.md 5.5i). ``label`` ist die Einzelkombination der Position und
        Menge (`transport_kombinationen.einzel_label_der_menge`).

        * geht das ganze Angebot frei Haus (``u["angebot_frei"]``, dieselbe
          Regel wie Liefertext und berechnete Fracht): "frei Haus" - in jeder
          Zelle, auch ohne Kombination;
        * Kombination fehlt oder ist nicht fuers Angebot gewaehlt
          (``selected_for_quote``): "–";
        * Warenwert dieser einen Kombination ab der Frei-Haus-Grenze: "frei Haus";
        * gewaehlter Anbieter (``combo_selections[label].finalPrice``):
          "Name: Betrag", mit "n Paletten" davor bei einem Paletten-Aufschlag;
        * sonst Paketdienste wie im Dialog (`TransportResultCard`): bis zum
          Hoechstgewicht je Anbieter n = Gewicht / Gewicht je Paket
          (aufgerundet), "n Pakete", "Name: n × Einzelpreis";
        * sonst der guenstigste Spediteur fuers Land ("ab Betrag"), sonst
          "auf Anfrage".

        Die Daten sind ungeprueft (AUDIT.md #74): Texte escaped, Zahlen
        tolerant gelesen.
        """
        t, sprache, tcd, paket = u["t"], u["sprache"], u["tcd"], u["paket"]
        if u.get("angebot_frei"):
            # Sagt der Liefertext „Frei“, sagt es jede Zelle (seit 2026-11-26).
            return f'<span class="frei">{t["frei"]}</span>'
        kombis = tcd.get("combinations") if isinstance(tcd.get("combinations"), list) else []
        stelle = next((i for i, k in enumerate(kombis)
                       if isinstance(k, dict) and k.get("label") == label), None)
        if stelle is None:
            return "–"
        gewaehlt = tcd.get("selected_for_quote")
        if isinstance(gewaehlt, (list, tuple)) and stelle not in {
                g for g in gewaehlt if isinstance(g, int) and not isinstance(g, bool)}:
            return "–"
        kombi = kombis[stelle]
        if frei_haus(kombi.get("wert_eur"), u["schwelle"]):
            return f'<span class="frei">{t["frei"]}</span>'

        auswahl = (tcd.get("combo_selections") or {}).get(label) \
            if isinstance(tcd.get("combo_selections"), dict) else None
        if isinstance(auswahl, dict) and _preis(auswahl.get("finalPrice")) > 0:
            zeilen = []
            if _preis(auswahl.get("palette")) > 0:
                n = _paletten_anzahl(auswahl)
                zeilen.append(t["palette_1"] if n == 1 else t["palette_n"].format(n=n))
            anbieter = esc(str(auswahl.get("baseName") or "").strip())
            preis = _geld(_preis(auswahl.get("finalPrice")), sprache)
            zeilen.append(f"{anbieter}: {preis}" if anbieter else preis)
            return "<br>".join(zeilen)

        ergebnisse = tcd.get("results") if isinstance(tcd.get("results"), list) else []
        daten = _transport_daten(ergebnisse, label)
        gewicht = _preis(kombi.get("gewicht_kg"))
        hoechstens = _preis(paket.get("max_total_weight")) or 100
        if paket.get("enabled") is not False and 0 < gewicht <= hoechstens:
            angebote = []
            for anbieter in paket.get("providers") or []:
                if not isinstance(anbieter, dict):
                    continue
                einzeln = _preis(daten.get(anbieter.get("key")))
                if einzeln <= 0:
                    continue
                anzahl = math.ceil(gewicht / (_preis(anbieter.get("max_per_parcel")) or 25))
                angebote.append((esc(anbieter.get("name") or anbieter.get("key")), anzahl,
                                 anzahl * einzeln))
            if angebote:
                def pakete(n):
                    return t["paket_1"] if n == 1 else t["paket_n"].format(n=n)
                if len({n for _, n, _ in angebote}) == 1:
                    return "<br>".join([pakete(angebote[0][1])]
                                       + [f"{name}: {_geld(summe, sprache)}"
                                          for name, _, summe in angebote])
                return "<br>".join(f"{name}: {_geld(summe, sprache)} ({pakete(n)})"
                                   for name, n, summe in angebote)

        guenstigster = self._find_cheapest_transport(
            ergebnisse, label, u["laender"], _preis(paket.get("transport_min_threshold")))
        if guenstigster:
            return t["ab"].format(betrag=_geld(guenstigster, sprache))
        return t["auf_anfrage"]

    @staticmethod
    def _transport_laender(tcd: dict, kunde: dict) -> list:
        """Die Laenderschluessel der Spediteurspreise: das Land des
        Transportrechners, sonst das der Rechnungsanschrift (Name oder
        ISO-Code), sonst Deutschland - samt Aliassen (``be``/``bel`` ...)."""
        land = tcd.get("country") if isinstance(tcd.get("country"), str) else ""
        land = land.strip().lower()
        if not land:
            roh = str(((kunde or {}).get("billing_address") or {}).get("country") or "").strip()
            land = (TRANSPORT_LAENDER_NAMEN.get(roh.lower())
                    or ISO_ZU_TRANSPORT.get(country_code(roh) or "")
                    or (roh[:2].lower() if roh else "de"))
        return TRANSPORT_LAENDER_ALIASE.get(land, [land])

    @staticmethod
    def _angebot_land(kunde: dict, t: dict) -> str:
        """Das Land fuer "Frei Haus {Land}": das der Rechnungsanschrift wie
        eingetragen; Deutschland (auch als "DE" oder ohne Angabe) im Wortlaut
        der Belegsprache. Roh, der Aufrufer escaped."""
        roh = str(((kunde or {}).get("billing_address") or {}).get("country")
                  or (kunde or {}).get("country") or "").strip()
        if not roh or country_code(roh) == "DE":
            return t["deutschland"]
        return roh

    @staticmethod
    def _find_cheapest_transport(
        results: list, label: str, target_keys: list, min_threshold: float,
    ) -> Optional[float]:
        """Der guenstigste gueltige Spediteurspreis einer Kombination fuers Land
        (``target_keys``); Preise unter ``min_threshold`` zaehlen nicht."""
        prov_data = _transport_daten(results, label)
        cheapest = None
        for prov_val in prov_data.values():
            if not isinstance(prov_val, dict):
                continue
            for tk in target_keys:
                price = _preis(prov_val.get(tk))
                if price <= 0:
                    continue
                if min_threshold > 0 and price < min_threshold:
                    continue
                if cheapest is None or price < cheapest:
                    cheapest = price
        return cheapest

    # =====================================================================
    # PURCHASE ORDER PDF
    # =====================================================================

    def generate_purchase_order_html(
        self, order: dict, supplier_data: dict = None, language: str = "de",
        laufzettel_hinweise=(), kontext: dict = None,
    ) -> str:
        """HTML des Bestell-PDFs (CLAUDE.md 5.5g).

        ``language`` ist die Sprache des **Lieferanten** - Abruf und
        Mailanhang uebergeben `sprache_des_lieferanten`. Beschriftungen aus
        `purchase_order.LANG`, Spezifikation ueber `_build_item_specs`,
        Betraege ueber `betrag`.

        ``laufzettel_hinweise`` sind die aus dem Laufzettel **abgeleiteten**
        Saetze fuer den Lieferanten (CLAUDE.md 5.13), schon in seiner
        Sprache. Sie kommen als Parameter und nicht aus ``order``: an der
        Bestellung sind sie nicht gespeichert.

        ``kontext["rpt"]`` (``{Index der Position: [RPT-Angaben]}``) liefert
        der Router fuer Altbestand ohne ``rpt_infos`` an der Position, aus der
        Verkaufsanfrage (`routes/purchase._rpt_aus_der_anfrage`). Gedruckt
        werden die Angaben des bestellten Lieferanten und die ohne Lieferant.

        ``kontext["bearbeiter"]`` ist der Zugang, der die Bestellung angelegt
        hat (`routes/helpers/bearbeiter.bearbeiter_des_belegs`, roh). Er steht
        im Kopfblock wie im Angebot (`templates/kopfblock`): Name, die
        Durchwahl des Einkaeufers (sonst das Firmentelefon), das Fax der Firma
        und seine E-Mail-Adresse (sonst die der Firma). Ohne ihn die
        Firmendaten.

        Summen ueber `utils.pricing.bestellsummen`: der Nettobetrag wie
        ``total_amount`` der Bestellung, 0 % MwSt bei einem steuerfreien
        Lieferanten, sonst 19 %.
        """
        from .templates import purchase_order as po_tpl
        from utils.pricing import bestellsummen
        from utils.rpt import TRENNER, rpt_fuer_lieferant, rpt_teile

        kontext = kontext or {}
        rpt_aus_anfrage = kontext.get("rpt") or {}
        sprache = language if language in po_tpl.LANG else "de"
        t = po_tpl.texte(sprache)
        lieferant = supplier_data or {}
        lieferant_id = order.get("supplier_id") or lieferant.get("id")
        primary = PRIMARY_COLOR
        cd = self._extract_company_display(primary)

        translations = self._build_translations(sprache)
        article_translations = self._build_article_translations(sprache)
        finish_map = self._get_finish_map(sprache)
        sides_map = self._get_sides_map(sprache)
        cliche_label = esc(self._get_cliche_label(sprache))

        def rpt_preis(preis) -> str:
            return f"{betrag(preis, sprache)}/1000"

        items_html = ""
        pos_counter = 0
        positionen = order.get("items") or []
        for index, item in enumerate(positionen):
            if not isinstance(item, dict):
                continue
            pos_counter += 1
            name = esc(self._tr_article(
                article_translations, sprache,
                item.get("article_id", ""), item.get("article_name", "")))

            beschreibung = name_mit_nummer(name, item.get("variant_number"), sprache)
            specs = self._build_item_specs(
                item, translations, sprache, finish_map, sides_map,
                show_alternatives=False,
            )
            beschreibung += [f"<div>{spec}</div>" for spec in specs]
            bloecke = ["".join(beschreibung)]

            # RPT: die Angaben an der Position, fuer Altbestand die aus der
            # Anfrage; nur die des bestellten Lieferanten und die ohne.
            quelle = item.get("rpt_infos") or rpt_aus_anfrage.get(index) or []
            rpt_zeilen = []
            for rpt in rpt_fuer_lieferant(quelle, lieferant_id):
                teile = rpt_teile(rpt, rpt_preis)
                if teile:
                    rpt_zeilen.append(f"<div>{po_tpl.RPT}: {esc(TRENNER.join(teile))}</div>")
            if rpt_zeilen:
                bloecke.append(f'<div class="abstand">{"".join(rpt_zeilen)}</div>')

            # Die Notiz fuer den Lieferanten unter der Spezifikation.
            notiz = item.get("notes")
            if isinstance(notiz, str) and notiz.strip():
                bloecke.append(f'<div class="abstand">{esc_multiline(notiz.strip())}</div>')

            items_html += _gutschrift_zeile(
                pos_counter, _menge_text(item.get("quantity")), "".join(bloecke),
                betrag(item.get("purchase_price_per_1000") or 0, sprache),
                betrag(item.get("total_price") or 0, sprache))

            cliche_val, faktor = self._cliche_for(item)
            if cliche_val > 0:
                pos_counter += 1
                platten = max(int(faktor or 1), 1)
                items_html += _gutschrift_zeile(
                    pos_counter, str(platten),
                    f"<div>{cliche_label} {name}</div>",
                    betrag(cliche_val / platten, sprache), betrag(cliche_val, sprache))

        netto, satz, steuer, brutto = bestellsummen(
            positionen, getattr(self, "_cliche_multipliers", None),
            steuerfrei=bool(lieferant.get("is_vat_free")))

        # Hinweise aus dem Laufzettel vor den Bemerkungen der Bestellung, im
        # selben Block: fuer den Lieferanten ist beides dasselbe (5.13).
        bemerkungen = [esc(h) for h in (laufzettel_hinweise or []) if h]
        if order.get("notes"):
            bemerkungen.append(esc_multiline(order.get("notes")))

        zahlungsfrist = order.get("payment_terms") or order.get("zahlungsfrist")
        if isinstance(zahlungsfrist, (int, float)) and not isinstance(zahlungsfrist, bool):
            zahlungsfrist = t["days_net"].format(tage=int(zahlungsfrist))
        kopf = {
            # Kopfblock: Bearbeiter, Durchwahl, Fax, E-Mail und das
            # Bestelldatum (TT.MM.JJJJ wie alle Daten der Bestellung).
            **kopfwerte(kontext.get("bearbeiter"), cd),
            "datum": esc(_datum_text(order.get("order_date") or order.get("created_at"))),
            "kundennummer": esc(lieferant.get("customer_number_at_supplier")),
            "projekt": esc(order.get("project_number")),
            "liefertermin": esc(_datum_text(order.get("delivery_date") or order.get("liefertermin"))
                                or t["default_delivery"]),
            "versanddatum": esc(_datum_text(order.get("shipping_date") or order.get("versanddatum"))),
            "lieferart": esc(order.get("delivery_method") or order.get("lieferart")
                             or t["default_method"]),
            "zahlungsfrist": esc(zahlungsfrist or t["default_payment"]),
        }

        # Absenderzeile wie Lieferschein und Gutschrift (schon escaped).
        adresse = " • ".join(filter(None, [cd["company_street"], cd["company_plz_city"]]))
        trenner = " /" if adresse else ""
        absenderzeile = f'<span class="firma">{cd["company_name"]}{trenner}</span> {adresse}'.strip()

        return po_tpl.render(
            sprache=sprache,
            nummer=esc(order.get("order_number")),
            kopf=kopf,
            absenderzeile=absenderzeile,
            empfaenger_html=self._format_supplier(lieferant, order, t["contact"]),
            logo_html=cd["logo_html"],
            items_html=items_html,
            net_total=betrag(netto, sprache),
            vat_label=t["vat"].format(satz=f"{satz:g}"),
            tax_total=betrag(steuer, sprache),
            gross_total=betrag(brutto, sprache),
            steuerfrei=bool(lieferant.get("is_vat_free")),
            bemerkungen_html="<br>".join(bemerkungen),
            company=cd, company_info=self.company_info, primary=primary,
        )

    @staticmethod
    def _ansprechpartner(lieferant: dict) -> dict | None:
        """Der Ansprechpartner des Lieferanten fuer die Bestellung: der als
        Hauptkontakt markierte, sonst der mit der Bestelladresse, sonst der
        einzige. Bei mehreren ohne solche Angabe keiner - geraten wird nicht."""
        kontakte = [k for k in (lieferant.get("contacts") or []) if isinstance(k, dict)]
        haupt = [k for k in kontakte if k.get("is_primary")]
        if haupt:
            return haupt[0]
        bestelladresse = (lieferant.get("email_orders") or "").strip().lower()
        if bestelladresse:
            passend = [k for k in kontakte
                       if (k.get("email") or "").strip().lower() == bestelladresse]
            if len(passend) == 1:
                return passend[0]
        return kontakte[0] if len(kontakte) == 1 else None

    @classmethod
    def _format_supplier(cls, lieferant: dict, order: dict = None,
                         label_ansprechpartner: str = "Ansprechpartner") -> str:
        """Anschrift des Lieferanten fuer das Bestell-PDF, escaped: Name,
        Strasse, PLZ Ort, Land, darunter der Ansprechpartner."""
        lieferant = lieferant or {}
        name = (lieferant.get("name") or lieferant.get("company_name")
                or (order or {}).get("supplier_name") or "")
        addr = lieferant.get("supplier_address") or {}
        zeilen = [esc(name)] if name else []
        if addr.get("street"):
            zeilen.append(esc(addr["street"]))
        ort = f"{addr.get('postal_code', '') or ''} {addr.get('city', '') or ''}".strip()
        if ort:
            zeilen.append(esc(ort))
        if addr.get("country"):
            zeilen.append(esc(addr["country"]))
        kontakt = cls._ansprechpartner(lieferant)
        if kontakt:
            kontakt_name = " ".join(
                str(kontakt.get(f) or "").strip() for f in ("first_name", "last_name")).strip()
            if kontakt_name:
                zeilen.append(f"{esc(label_ansprechpartner)}: {esc(kontakt_name)}")
        return "<br>".join(zeilen)

    # =====================================================================
    # ORDER CONFIRMATION PDF
    # =====================================================================

    def generate_order_confirmation_html(
        self, confirmation: dict, customer_data: dict = None, language: str = "de",
        business_rules: dict = None, kontext: dict = None,
    ) -> str:
        """HTML der Auftragsbestaetigung nach dem Muster der Betreiberin
        (CLAUDE.md 5.5h), in der Belegsprache (de/en/tr, sonst Deutsch).

        ``kontext`` baut der Router (`routes/helpers/ab_pdf.ab_pdf_kontext`),
        alle Werte roh, escaped wird hier: ``bestellt_von``, ``referenz``
        (Laufzettel), ``lieferanschrift`` (dict oder Text), ``lieferung``
        (Laufzettel/Kundenstamm, die der AB geht vor), ``liefer_kw``,
        ``zahlungsart`` (fertiger Text) und ``produkte`` (nach ID, fuer die
        Warennummer). Ohne Kontext entsteht der Beleg trotzdem, nur ohne
        diese Angaben.

        **Betraege wie bisher**: Zeilen aus `total_price`, Klischee ueber
        `_cliche_for`, Fracht ueber `frachtbetrag` (Frei-Haus-Grenze), Steuer
        aus dem Steuerfall des Kunden (`utils.tax.resolve_tax_case`) - nichts
        neu gerechnet (CLAUDE.md 7).
        """
        from .templates import order_confirmation as oc_tpl
        from utils.pricing import frachtbetrag
        from utils.tax import resolve_tax_case

        sprache = language if language in oc_tpl.LANG else "de"
        t = oc_tpl.texte(sprache)
        kontext = kontext or {}
        produkte = kontext.get("produkte") or {}
        kunde = customer_data or {}
        primary = PRIMARY_COLOR
        cd = self._extract_company_display(primary)
        customer_name, customer_address = self._format_customer(customer_data)

        translations = self._build_translations(sprache)
        article_translations = self._build_article_translations(sprache)
        finish_map = self._get_finish_map(sprache)
        sides_map = self._get_sides_map(sprache)
        cliche_label = self._get_cliche_label(sprache)

        net_total = 0.0
        pos_counter = 0
        items_html = ""

        for pos in confirmation.get('items') or []:
            if not isinstance(pos, dict):
                continue
            menge = effective_quantity(pos)
            # Preis je 1.000 wie Angebot und Rechnung (seit 2026-09-28): die
            # freigegebene Variante vor dem VK, nie EK oder `unit_price` (5.6b).
            # Der Betrag kommt seit 2026-11-25 aus **derselben** Quelle
            # (`invoice_position_price`), nicht aus dem gespeicherten
            # `total_price`: ein Angebot aus der Einkaufsanfrage trug dort
            # Menge x EK, und das PDF nannte bei 120 €/1000 einen Betrag zum
            # Einkaufspreis und einen zu kleinen Gesamtbetrag. Eine abgewaehlte
            # Position zaehlt wie in `calculate_item_total` nicht.
            preis_je_1000, total_price = invoice_position_price(pos)
            if pos.get("approved") is False:
                total_price = 0.0
            net_total += total_price
            cliche_val, cliche_factor = self._cliche_for(pos)

            pos_counter += 1
            name = esc(self._tr_article(
                article_translations, sprache,
                pos.get('article_id', ''), pos.get('article_name', '') or '',
            ))
            beschreibung = name_mit_nummer(
                name, pos.get('variant_number') or pos.get('article_number'), sprache)
            specs = self._build_item_specs(
                pos, translations, sprache, finish_map, sides_map,
                show_alternatives=False,
                include_weight=False,
            )
            beschreibung += [f"<div>{spec}</div>" for spec in specs]
            # Bestellt ist die freigegebene Menge (`effective_quantity`); eine
            # Liefermenge gibt es auf der AB noch nicht.
            if menge:
                beschreibung.append(
                    f"<div>{t['bestellmenge'].format(menge=oc_tpl.stueck(menge, sprache))}</div>")
            bloecke = [f'<div>{"".join(beschreibung)}</div>'] if beschreibung else []
            if pos.get("is_stock_item"):
                bloecke.append(f'<div class="abstand">{t["lagerware"]}</div>')

            gewicht = _zahl(pos.get("weight_per_1000"))
            warennr = (produkte.get(pos.get("article_id")) or {}).get("customs_tariff_number")
            block = []
            if gewicht:
                block.append(f"<div>{t['gewicht'].format(gewicht=esc(masszahl(gewicht)))}</div>")
            if warennr:
                block.append(f"<div>{t['warennummer'].format(nummer=esc(warennr))}</div>")
            if block:
                bloecke.append(f'<div class="abstand">{"".join(block)}</div>')

            items_html += _gutschrift_zeile(
                pos_counter, oc_tpl.stueck(menge, sprache) or "0",
                "".join(bloecke), betrag(preis_je_1000, sprache), betrag(total_price, sprache))

            # Klischee wie bisher: Menge = Klischee-Faktor, Preis je Klischee.
            if cliche_val > 0:
                net_total += cliche_val
                pos_counter += 1
                anzahl = max(int(cliche_factor or 1), 1)
                items_html += _gutschrift_zeile(
                    pos_counter, str(anzahl), f"<div>{esc(cliche_label)} {name}</div>",
                    betrag(cliche_val / anzahl, sprache), betrag(cliche_val, sprache))

        # Die Fracht als Position, und damit im Nettobetrag (CLAUDE.md 5.6b).
        # `frachtbetrag` beruecksichtigt die Frei-Haus-Freigrenze: dort bleibt
        # `transport_costs` gesetzt, berechnet wird aber nichts. Bezeichnung
        # wie auf dem Lieferschein, ohne Artikelnummer; der Spediteur darunter.
        parcel_shipping = (business_rules or {}).get("parcel_shipping") or {}
        free_threshold = parcel_shipping.get("free_shipping_threshold", 900)
        fracht = frachtbetrag(confirmation, free_threshold, bestaetigt=True)
        if fracht > 0:
            net_total += fracht
            pos_counter += 1
            anbieter = confirmation.get('transport_provider')
            bezeichnung = "".join(f"<div>{esc(z)}</div>" for z in frachtbezeichnung([], sprache))
            if anbieter:
                bezeichnung += f"<div>{esc(anbieter)}</div>"
            items_html += _gutschrift_zeile(
                pos_counter, "1", bezeichnung,
                betrag(fracht, sprache), betrag(fracht, sprache))

        # Wie beim Angebot: der Kunde entscheidet den Steuerfall (AUDIT.md #17).
        fall = resolve_tax_case(19.0, customer_data)
        tax_total = round(net_total * fall.rate / 100, 2)
        gross_total = net_total + tax_total

        datum = _datum_text(confirmation.get('confirmation_date') or confirmation.get('created_at'),
                            sprache)
        kopf = {
            "bestellt_von": esc(kontext.get("bestellt_von")),
            # Bestellt am = Datum der AB, wie auf dem Lieferschein (5.15).
            "bestellt_am": esc(datum),
            "referenz": esc(kontext.get("referenz")),
            "kunden_nr": esc(kunde.get("customer_number")),
            # USt-ID, sonst Steuernummer - die Regel von `rechnungsangaben`.
            "ust_nr": esc(kunde.get("vat_id") or kunde.get("tax_number")),
        }

        # Absenderzeile wie Lieferschein, Gutschrift und Storno: Firmenname in
        # der Markenfarbe, dahinter Strasse und Ort (schon escaped).
        adresse = " • ".join(filter(None, [cd["company_street"], cd["company_plz_city"]]))
        trenner = " /" if adresse else ""
        absenderzeile = f'<span class="firma">{cd["company_name"]}{trenner}</span> {adresse}'.strip()

        notes = confirmation.get("notes")
        return oc_tpl.render(
            confirmation=confirmation,
            nummer=esc(confirmation.get('confirmation_number')),
            datum=esc(datum),
            kopf=kopf,
            absenderzeile=absenderzeile,
            customer_name=customer_name, customer_address=customer_address,
            lieferanschrift_html=self._lieferanschrift_html(kontext.get("lieferanschrift")),
            items_html=items_html,
            net_total=net_total, tax_total=tax_total, gross_total=gross_total,
            lieferung=esc(confirmation.get("delivery_terms") or kontext.get("lieferung")),
            liefer_kw=esc(kontext.get("liefer_kw")),
            zahlungsart=esc(kontext.get("zahlungsart")),
            notes_html=esc_multiline(notes) if notes else "",
            logo_html=cd['logo_html'],
            company=cd, company_info=self.company_info, primary=primary,
            fracht_woerter=fracht_texte(sprache),
            free_threshold=free_threshold,
            tax_rate=fall.rate, tax_exempt=fall.is_exempt,
            tax_exemption_reason=esc(fall.exemption_reason),
            language=sprache,
        )

    @staticmethod
    def _lieferanschrift_html(adresse) -> str:
        """Die Lieferanschrift der AB als Zeilen: Firma, Name, Strasse, PLZ
        Ort, Land (ausser Deutschland, wie die Rechnungsanschrift).

        Die PLZ heisst im Adressmodell `postal_code` (`models/common.Address`);
        `zip` nur als Rueckfall fuer Altbestand. Ein Altbeleg mit der Anschrift
        als Text zeigt den Text.
        """
        if not adresse:
            return ""
        if isinstance(adresse, str):
            return esc_multiline(adresse)
        if not isinstance(adresse, dict):
            return ""
        from utils.tax import country_code
        firma = adresse.get("company") or ""
        name = adresse.get("name") or ""
        plz = adresse.get("postal_code") or adresse.get("zip") or ""
        plz_ort = " ".join(filter(None, [str(plz).strip(), str(adresse.get("city") or "").strip()]))
        land = adresse.get("country") or ""
        if country_code(land) == "DE":
            land = ""
        zeilen = [firma, name if name != firma else "", adresse.get("street") or "", plz_ort, land]
        return "<br>".join(esc(z) for z in zeilen if z)

    # =====================================================================
    # RUNNING SHEET PDF
    # =====================================================================

    def generate_running_sheet_html(self, sheet: dict, kontext: Optional[dict] = None) -> str:
        """Laufzettel-PDF nach der Word-Vorlage des Betreibers (CLAUDE.md 5.13).

        ``kontext`` aus `routes/helpers/laufzettel_pdf.laufzettel_pdf_kontext`
        (Betreuer, NK, Bestellungen, Angebotspositionen, Lieferzeit, Klischee,
        Fracht ...); ohne ihn bleiben diese Felder leer. Hier wird nur
        formatiert und escaped, gerechnet hat der Kontext.
        """
        from .templates import running_sheet as rs_tpl
        from utils.format import number_de
        from utils.laufzettel import etiketten_text
        from utils.liefertermine import deutsche_zeit

        k = kontext or {}
        positionen = k.get("positionen") or []
        artikel = [a for a in (sheet.get("articles") or []) if isinstance(a, dict)]
        zeilen = [self._laufzettel_zeile(a, positionen[i] if i < len(positionen) else None)
                  for i, a in enumerate(artikel)]

        datum = deutsche_zeit(self._safe_date(sheet.get("date") or sheet.get("created_at")))

        sip_zeilen = [
            f"( ) {esc(b.get('lieferant'))} {esc(', '.join(b.get('nummern') or []))}".rstrip()
            for b in k.get("bestellungen") or []
        ]

        versand = []
        if (sheet.get("shipping_conditions") or "").strip():
            versand.append(esc_multiline(sheet["shipping_conditions"].strip()))
        versand.append(f"WA: {esc(k.get('anlieferzeiten'))}".rstrip())
        versand.append(f"Muster ENOL: {esc(sheet.get('sample_enol'))}".rstrip())
        if sheet.get("max_pallet_height"):
            versand.append(f"Max. Pal.-Höhe: {esc(masszahl(sheet['max_pallet_height']))} cm")

        fracht = k.get("fracht")
        frei_haus = bool(k.get("frei_haus"))

        sonstiges = (sheet.get("miscellaneous") or sheet.get("notes") or "").strip()
        sonstiges = sonstiges.replace("\r\n", "\n").replace("\r", "\n").split("\n") if sonstiges else []
        sonstiges = [esc(sonstiges[0]), esc_multiline("\n".join(sonstiges[1:]))] if sonstiges else []

        kw = sheet.get("calendar_week_request")
        anzahl = k.get("klischee_anzahl")
        kosten = k.get("klischee_kosten")

        return rs_tpl.render(
            titel_nr=esc(k.get("angebots_nr") or sheet.get("quote_number") or ""),
            betreuer=esc(k.get("betreuer")),
            kunde=esc(sheet.get("customer_name")),
            land=esc(sheet.get("country")),
            ansprechpartner=esc(sheet.get("contact_person")),
            datum=datum.strftime("%d.%m.%y"),
            # Umbruch nach dem Bindestrich: "K-2026-" / "07213" statt abgeschnitten.
            kunden_nr=esc(k.get("kunden_nr") or sheet.get("customer_number")).replace("-", "-<wbr>"),
            neukunde=bool(k.get("neukunde")),
            referenz=esc(sheet.get("customer_reference")),
            angebots_nr=esc(k.get("angebots_nr") or sheet.get("quote_number")),
            sip_zeilen=sip_zeilen,
            zeilen=zeilen,
            lieferzeit=esc(self._laufzettel_lieferzeit(k.get("lieferzeit"))),
            kw=f"KW {esc(kw)}" if kw else "",
            druckfreigabe=esc(sheet.get("print_approval")),
            klischee_anzahl=esc(anzahl) if anzahl else "",
            klischee_kosten=number_de(kosten) if kosten else "",
            lieferadresse=esc_multiline((sheet.get("delivery_address") or "").strip()),
            lieferland=esc(sheet.get("delivery_country")),
            etiketten=esc_multiline(etiketten_text(sheet.get("neutral_labels"), sheet.get("labels")) or ""),
            versand_zeilen=versand,
            lieferbedingung=esc(sheet.get("delivery_terms")),
            frei_haus=frei_haus,
            fracht=number_de(fracht) if (fracht and not frei_haus) else "",
            ab_mail=esc(sheet.get("order_confirmation_email")),
            rg_mail=esc(sheet.get("invoice_email")),
            zahlungsbedingungen=esc(k.get("zahlungsbedingungen") or sheet.get("payment_terms")),
            sonstiges=sonstiges,
        )

    def _laufzettel_zeile(self, artikel: dict, position: Optional[dict]) -> dict:
        """Eine Zeile der Artikeltabelle des Laufzettels, fertig escaped.

        Name, Info, Material, Menge und Preis aus dem Laufzettel; Masse und
        Artikelnummer aus der zugeordneten Angebotsposition (ohne Zuordnung
        leer). Die Masse in der Schreibweise der Belege (`_build_item_specs`):
        "350 x 600 mm", dahinter die Zusatzmasse. Die Menge in Tausend Stueck.
        """
        from utils.format import number_de
        from utils.laufzettel import name_ohne_masse

        name = (artikel.get("article_name") or "").strip()
        masse = ""
        artnr = ""
        if position:
            teile = []
            format_text = masse_text(position.get("width"), position.get("length"))
            if format_text:
                teile.append(esc(format_text))
            teile.extend(self._build_extra_dims(position))
            masse = " | ".join(teile)
            if masse:
                # Die Vorbelegung hing die Masse an den Namen; sie stehen jetzt darunter.
                name = name_ohne_masse(name) or name
            artnr = esc(position.get("variant_number"))
        try:
            menge = float(artikel.get("quantity") or 0)
        except (TypeError, ValueError):
            menge = 0
        try:
            preis = float(artikel.get("price") or 0)
        except (TypeError, ValueError):
            preis = 0
        return {
            "artikel": esc(name),
            "masse": masse,
            "artnr": artnr,
            "info": esc_multiline((artikel.get("info") or "").strip()),
            "material": esc(artikel.get("material")),
            "menge": masszahl(menge / 1000) if menge else "",
            "preis": number_de(preis) if preis else "",
        }

    @staticmethod
    def _laufzettel_lieferzeit(spanne) -> str:
        """"5-6 Wochen" aus ``(von, bis)``, wie die Lieferzeit im Angebots-PDF."""
        von, bis = (list(spanne or ()) + [None, None])[:2]
        if von and bis and von != bis:
            return f"{masszahl(von)}-{masszahl(bis)} Wochen"
        if bis:
            return f"{masszahl(bis)} Wochen" if von else f"bis {masszahl(bis)} Wochen"
        if von:
            return f"ab {masszahl(von)} Wochen"
        return ""

    # =====================================================================
    # PICKLISTE PDF (CLAUDE.md 7 „Pickliste-PDF“)
    # =====================================================================

    #: Die Felder der Bestellposition, aus denen die drei Beschreibungszeilen
    #: der Pickliste entstehen: Masse, Material mit Staerke, Druck mit Farben
    #: und Motiv. Mehr nicht - keine Optik, kein Verbund, keine weiteren Masse,
    #: keine Template-Werte, kein Gewicht.
    PICKLISTE_SPEC_FELDER = ("width", "length", "material", "material_thickness",
                             "print_sides", "color_count", "print_motif")

    def _pickliste_specs(self, position: dict, translations: dict) -> list:
        """Masse, Material mit Staerke und Druck - in derselben Schreibweise wie
        auf AB und Lieferschein, weil sie aus `_build_item_specs` kommen. Der
        bekommt nur die Felder der drei Zeilen und liefert deshalb genau diese
        (escaped), jede nur, wenn sie einen Wert hat."""
        reduziert = {feld: position.get(feld) for feld in self.PICKLISTE_SPEC_FELDER}
        return self._build_item_specs(
            reduziert, translations, "de", self._get_finish_map("de"), self._get_sides_map("de"),
            show_alternatives=False, include_weight=False,
        )

    def generate_picklist_html(self, items: list, kontext: dict = None) -> str:
        """HTML der Pickliste.

        ``items`` sind die Picklisten-Positionen (`packing_items`) in der
        Reihenfolge des Drucks. ``kontext`` baut der Router
        (`routes/logistics._pickliste_kontext`), alle Werte roh:

        * ``bestellpositionen``: ``{packing_item_id: bestellposition}`` - daraus
          die Beschreibungszeilen; ohne Bestellposition (Lagerware) die Masse
          der Picklisten-Position;
        * ``boxen``: ``{packing_item_id: {"boxes", "box_count"}}`` aus
          `logistics_service.boxen_der_positionen` - nur die urspruengliche
          Position traegt sie;
        * ``datum``: Datum des Drucks.

        Menge ist `quantity_production`, Verpackt `quantity_packed`, beide in
        Stueck mit Tausenderpunkt. Die Summenzeile zaehlt Menge und Boxen
        ueber alle Positionen.
        """
        from .templates import packing_list as pl_tpl
        from utils.boxen import box_zeile_text, boxen_anzahl_text, stueck_text

        kontext = kontext or {}
        bestellpositionen = kontext.get("bestellpositionen") or {}
        boxen = kontext.get("boxen") or {}
        translations = self._build_translations("de")

        zeilen_html = ""
        gesamtmenge = 0
        boxen_gesamt = 0
        nr = 0
        for pi in items or []:
            if not isinstance(pi, dict):
                continue
            nr += 1
            position = bestellpositionen.get(pi.get("id")) or {}
            menge = int(_zahl(pi.get("quantity_production")) or 0)
            verpackt = int(_zahl(pi.get("quantity_packed")) or 0)
            gesamtmenge += menge

            kunde = (f'<div class="kdnr">{esc(pi.get("customer_number"))}</div>'
                     f'<div>{esc(pi.get("customer_name"))}</div>')

            artnr = pi.get("variant_number") or position.get("variant_number") or ""
            name = pi.get("article_name") or position.get("article_name") or ""
            artikel = [f'<div class="artnr">{esc(artnr)}</div>' if artnr else "",
                       f'<div class="name">{esc(name)}</div>']
            artikel += [f'<div class="spec">{spec}</div>'
                        for spec in self._pickliste_specs(position or pi, translations)]

            eintrag = boxen.get(pi.get("id")) or {}
            box_zeilen = [f'<div class="box">{esc(box_zeile_text(z))}</div>'
                          for z in eintrag.get("boxes") or []]
            anzahl = int(_zahl(eintrag.get("box_count")) or 0)
            if box_zeilen and anzahl:
                boxen_gesamt += anzahl
                box_zeilen.append(f'<div class="boxsumme">{esc(boxen_anzahl_text(anzahl))}</div>')

            kw = pi.get("delivery_week_customer") or pi.get("delivery_week_ab")
            packart = (pi.get("pack_type") or "").capitalize()

            zeilen_html += (
                f'<tr><td class="r">{nr}</td><td>{kunde}</td>'
                f"<td>{esc(pi.get('order_number'))}</td>"
                f"<td>{''.join(artikel)}</td>"
                f"<td>{'KW ' + esc(kw) if kw else ''}</td>"
                f"<td>{''.join(box_zeilen)}</td>"
                f'<td class="r">{stueck_text(menge)}</td>'
                f'<td class="r">{stueck_text(verpackt)}</td>'
                f"<td>{esc(packart)}</td>"
                f"<td>{pl_tpl.status_zelle(pi.get('status'))}</td></tr>"
            )

        primary = PRIMARY_COLOR
        cd = self._extract_company_display(primary)
        return pl_tpl.render(
            datum=esc(_datum_text(kontext.get("datum") or datetime.now())),
            zeilen_html=zeilen_html,
            gesamtmenge=f"{stueck_text(gesamtmenge)} Stück",
            boxen_gesamt=stueck_text(boxen_gesamt),
            logo_html=cd["logo_html"],
            primary=primary,
        )

    # =====================================================================
    # DELIVERY NOTE PDF (CLAUDE.md 5.15)
    # =====================================================================

    def generate_delivery_note_html(self, note: dict, kontext: dict = None) -> str:
        """HTML des Lieferscheins - keine Preise, Aufbau nach dem Muster.

        ``note`` ist der Lieferschein, ``kontext`` baut der Router
        (`routes/logistics.py::_lieferschein_kontext`) aus Kunde, AB,
        Laufzettel und Verpackungspositionen. Alle Werte sind roh, escaped wird
        hier:

        * ``absender``/``empfaenger``: ``name``, ``strasse``, ``plz``, ``ort``,
          ``land``;
        * ``kopf``: ``kunden_nr``, ``ust_nr``, ``bestellt_von``,
          ``bestellt_am`` (Datum), ``referenz``;
        * ``positionen``: je Lieferscheinzeile ``{"zeile", "verpackung",
          "ab_position", "produkt"}`` - die drei letzten duerfen fehlen;
        * ``verpackung``: alle Verpackungspositionen (Versandeinheiten,
          Versandart der Fracht);
        * ``fracht``: was der Kunde an Fracht bezahlt (`belegfracht`); ueber 0
          steht eine Frachtposition ohne Betrag am Ende.

        Die Spezifikation einer Position steht wie auf der AB
        (`_build_item_specs`, deutsch, mit Schmueckungen und Template-Werten
        aus `set_templates_data`), nur ohne die Gewichtszeile: die steht als
        "Nettogewicht/1.000 Stück" weiter unten.
        """
        from .templates import delivery_note as dn_tpl
        from services.logistics_service import AUTO_NOTIZ

        kontext = kontext or {}
        anonym = bool(note.get("is_anonymous"))
        primary = PRIMARY_COLOR

        translations = self._build_translations("de")
        finish_map = self._get_finish_map("de")
        sides_map = self._get_sides_map("de")

        items_html = ""
        pos_counter = 0
        # (Gewicht je 1.000, Liefermenge) je Position fuer `foliengewicht`.
        gewichte = []
        ok_zelle = '<td class="ok">OK<span class="kaestchen"></span></td>'

        for eintrag in kontext.get("positionen") or []:
            zeile = eintrag.get("zeile") or {}
            pi = eintrag.get("verpackung") or {}
            ab_pos = eintrag.get("ab_position") or {}
            produkt = eintrag.get("produkt") or {}
            pos_counter += 1

            menge = zeile.get("quantity")
            if not menge and pi:
                menge = pi.get("quantity_packed") or pi.get("quantity_production")
            menge = int(_zahl(menge) or 0)

            name = zeile.get("article_name") or ab_pos.get("article_name") or pi.get("article_name") or ""
            artnr = (zeile.get("variant_number") or pi.get("variant_number")
                     or ab_pos.get("variant_number") or "")
            if not artnr:
                variant_id = pi.get("variant_id") or ab_pos.get("variant_id")
                artnr = next((v.get("article_number_7") or "" for v in produkt.get("variants") or []
                              if variant_id and v.get("id") == variant_id), "")

            # Die Artikelnummer direkt unter dem Namen (CLAUDE.md 7).
            zeilen = name_mit_nummer(esc(name), artnr)
            quelle = ab_pos or pi
            if quelle:
                specs = self._build_item_specs(
                    quelle, translations, "de", finish_map, sides_map,
                    show_alternatives=False,
                    include_weight=False,
                )
                zeilen += [f"<div>{spec}</div>" for spec in specs]
                if ab_pos:
                    zeilen.append(f"<div>Bestellmenge: {_menge_text(effective_quantity(ab_pos))} Stück</div>")
                zeilen.append(f"<div>Liefermenge: {_menge_text(menge)} Stück</div>")

                kunden_nr = ab_pos.get("customer_article_number")
                if kunden_nr:
                    zeilen.append(f'<div class="abstand">art. {esc(kunden_nr)}</div>')

                gewicht = _zahl(ab_pos.get("weight_per_1000") or pi.get("weight_per_1000"))
                warennr = produkt.get("customs_tariff_number")
                block = []
                gewichte.append((gewicht, menge))
                if gewicht:
                    block.append(f"<div>Nettogewicht/1.000 Stück: {esc(masszahl(gewicht))} kg</div>")
                if warennr:
                    block.append(f"<div>Warennummer: {esc(warennr)}</div>")
                if block:
                    zeilen.append(f'<div class="abstand">{"".join(block)}</div>')

            if zeile.get("notes"):
                zeilen.append(f'<div class="abstand">{esc_multiline(zeile.get("notes"))}</div>')

            items_html += (
                f"<tr><td>{pos_counter}</td><td>{_menge_text(menge)}</td>"
                f'<td>{"".join(zeilen)}</td>{ok_zelle}</tr>'
            )

        # Frachtposition: nur der Hinweis, dass Fracht berechnet wird - die
        # Betraege stehen auf der Rechnung, nicht auf dem Lieferschein.
        fracht = _zahl(kontext.get("fracht")) or 0.0
        if fracht > 0:
            pos_counter += 1
            bezeichnung = "".join(f"<div>{esc(z)}</div>"
                                  for z in frachtbezeichnung(kontext.get("verpackung")))
            items_html += (
                f"<tr><td>{pos_counter}</td><td>1</td>"
                f"<td>{bezeichnung}</td>{ok_zelle}</tr>"
            )

        # Absenderzeile: unser Haus aus den Firmendaten, anonym der Absender
        # des Lieferscheins. Welcher es ist, entscheidet der Router.
        absender = kontext.get("absender") or {}
        ort = " ".join(filter(None, [esc(absender.get("plz")), esc(absender.get("ort"))]))
        adresse = " • ".join(filter(None, [esc(absender.get("strasse")), ort]))
        absender_name = esc(absender.get("name"))
        if absender_name:
            klasse = "" if anonym else ' class="firma"'
            trenner = " /" if adresse else ""
            absenderzeile = f"<span{klasse}>{absender_name}{trenner}</span> {adresse}".strip()
        else:
            absenderzeile = adresse

        empfaenger = kontext.get("empfaenger") or {}
        plz_ort = " ".join(filter(None, [esc(empfaenger.get("plz")), esc(empfaenger.get("ort"))]))
        empfaenger_html = "<br>".join(filter(None, [
            esc(empfaenger.get("name")), esc(empfaenger.get("strasse")), plz_ort,
            esc(empfaenger.get("land")),
        ]))

        kopf_roh = kontext.get("kopf") or {}
        kopf = {
            "kunden_nr": esc(kopf_roh.get("kunden_nr")),
            "ust_nr": esc(kopf_roh.get("ust_nr")),
            "bestellt_von": esc(kopf_roh.get("bestellt_von")),
            "bestellt_am": esc(_datum_text(kopf_roh.get("bestellt_am"))),
            "referenz": esc(kopf_roh.get("referenz")),
        }

        # Die Notiz des Lieferscheins steht unten - ausser dem internen Hinweis
        # eines aus der Fracht erzeugten Lieferscheins (`AUTO_NOTIZ`).
        notiz = note.get("notes") or ""
        bemerkung_html = "" if (not notiz or notiz.startswith(AUTO_NOTIZ)) else esc_multiline(notiz)

        # Derselbe Rechenweg wie das Rechnungs-PDF (CLAUDE.md 5.6f).
        gewicht_text = esc(foliengewicht(gewichte))

        return dn_tpl.render(
            nummer=esc(note.get("delivery_note_number")),
            datum=esc(_datum_text(note.get("delivery_date") or note.get("created_at"))),
            kopf=kopf,
            absenderzeile=absenderzeile,
            empfaenger_html=empfaenger_html,
            items_html=items_html,
            foliengewicht=gewicht_text,
            versandeinheiten=esc(versandeinheiten(kontext.get("verpackung"))),
            bemerkung_html=bemerkung_html,
            logo_html="" if anonym else self._extract_company_display(primary)["logo_html"],
            company_info=self.company_info,
            anonym=anonym,
            primary=primary,
        )

    # =====================================================================
    # PDF GENERATION
    # =====================================================================

    def generate_pdf_bytes(self, html_content: str) -> bytes:
        """PDF aus HTML, im Speicher.

        Es gibt bewusst keine Variante mehr, die in eine Datei schreibt
        (AUDIT.md #103): Beleg-PDFs gingen nach `/tmp/<art>/<belegnummer>.pdf`,
        und zwei gleichzeitige Abrufe desselben Belegs überschrieben sich.
        """
        return weasyprint.HTML(string=html_content, url_fetcher=restricted_url_fetcher).write_pdf()


# Singleton instance
pdf_service = PDFService()
