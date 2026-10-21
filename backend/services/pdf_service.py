"""
PDF Service - Centralized PDF generation for all document types
Supports: Invoices, Credit Notes, Sales Quotes, Purchase Orders, Order Confirmations,
          Packing Lists, Running Sheets, Delivery Notes
"""
import re
from datetime import datetime, timedelta
import weasyprint
from typing import Optional

from services.pdf_security import (
    esc, esc_multiline, restricted_url_fetcher,
)
from utils.format import betrag, masszahl, money_de
from utils.pricing import (approved_price_per_1000, compute_position_total,
                           effective_quantity, invoice_line_amounts, transport_lines)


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

EXTRA_DIM_FIELDS = [
    ('bottom_width', 'Breite unten'),
    ('bottom_fold', 'Bodenfalte'),
    ('header_size', 'Header'),
    ('side_pocket', 'Seitentasche'),
    ('folds', 'Falten'),
    ('flap', 'Klappe'),
]

#: Frachtzeile und Transporttabelle des Angebots je Belegsprache. Bis
#: 2026-09-28 stand beides auch im englischen und tuerkischen PDF deutsch.
FRACHT_TEXTE = {
    "de": {"fracht": "Frachtkosten", "kombination": "Kombination", "warenwert": "Warenwert",
           "transport": "Transportkosten", "frei": "Frei Haus", "palette": "Europalette",
           "ab": "ab", "spedition": "Frachtkosten per Spedition", "auf_palette": "auf Palette",
           "paketdienst": "Frachtkosten per Paketdienst"},
    "en": {"fracht": "Freight costs", "kombination": "Combination", "warenwert": "Goods value",
           "transport": "Transport costs", "frei": "free delivery", "palette": "Euro pallet",
           "ab": "from", "spedition": "Freight costs by forwarding agent",
           "auf_palette": "on pallet", "paketdienst": "Freight costs by parcel service"},
    "tr": {"fracht": "Nakliye bedeli", "kombination": "Kombinasyon", "warenwert": "Mal bedeli",
           "transport": "Nakliye maliyeti", "frei": "ücretsiz teslimat", "palette": "Euro palet",
           "ab": "min.", "spedition": "Nakliye bedeli (nakliye firması ile)",
           "auf_palette": "palet üzerinde", "paketdienst": "Nakliye bedeli (kargo ile)"},
}


def fracht_texte(sprache: str) -> dict:
    return FRACHT_TEXTE.get(sprache) or FRACHT_TEXTE["de"]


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

#: Die Art.-Nr. der Frachtposition auf dem Lieferschein (Muster der Betreiberin).
FRACHT_ARTNR = "FKD"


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


def _gutschrift_zeile(pos: int, menge: str, artnr: str, bezeichnung: str,
                      preis: str, gesamt: str) -> str:
    """Eine Zeile der Gutschrift, Storno-Rechnung bzw. Bestellung (CLAUDE.md
    5.6d/5.6e/5.5g):
    Pos., Menge, Art.-Nr., Bezeichnung, Preis/1.000, Gesamtpreis - alles
    schon escaped bzw. formatiert."""
    return (f'<tr><td>{pos}</td><td class="r">{menge}</td><td class="artnr">{artnr}</td>'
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
    def _build_extra_dims(item: dict) -> list:
        """Build extra dimension strings for an item"""
        extra_dims = []
        for field, label in EXTRA_DIM_FIELDS:
            val = item.get(field)
            if val:
                extra_dims.append(f"{label}: {esc(masszahl(val))} mm")
        return extra_dims

    def _build_item_specs(
        self, item: dict, translations: dict, language: str,
        finish_map: dict, sides_map: dict,
        include_delivery_time: bool = False,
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
        if width or length_val:
            # masszahl: das Modell fuehrt Masse als Kommazahl ("89.0").
            specs.append(f"{esc(masszahl(width)) or '-'} x {esc(masszahl(length_val)) or '-'} mm")

        # Extra dimensions
        extra_dims = self._build_extra_dims(item)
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

        # Delivery time (only for sales quotes)
        if include_delivery_time:
            self._append_delivery_time_spec(item, specs, language)

        return specs

    def _build_template_specs(self, item: dict, language: str, show_alternatives: bool = True) -> list:
        """Render dynamic Product-Template values as spec-lines.

        Delegates to the shared renderer; expects pre-loaded templates via
        set_templates_data().
        Returns list like ["<b>Bündelung:</b> 5er",
                          "<b>Druck-Motiv:</b> 242 <i>(Alt: 342)</i>"].
        """
        from services import template_renderer
        return template_renderer.build_template_specs_html(
            item, self._templates_cache, language, show_alternatives=show_alternatives,
            decorations=item.get('decorations'),
        )

    @staticmethod
    def _append_delivery_time_spec(item: dict, specs: list, language: str):
        """Append delivery time spec line if delivery times are present"""
        dt_min = item.get('delivery_time_min')
        dt_max = item.get('delivery_time_max')
        sdt_min = item.get('supplier_delivery_time_min')
        sdt_max = item.get('supplier_delivery_time_max')
        if not (dt_min or dt_max):
            return
        combined_min = (int(dt_min) if dt_min else 0) + (int(sdt_min) if sdt_min else 0)
        combined_max = (int(dt_max) if dt_max else 0) + (int(sdt_max) if sdt_max else 0)
        weeks_label = {"de": "Wochen", "en": "weeks", "tr": "hafta"}.get(language, "Wochen")
        if combined_min and combined_max:
            specs.append(f"{combined_min}-{combined_max} {weeks_label}")
        elif combined_min:
            specs.append(f"ab {combined_min} {weeks_label}")
        elif combined_max:
            specs.append(f"bis {combined_max} {weeks_label}")

    @staticmethod
    def _render_position_row(
        pos_counter: int, article_name: str, specs: list,
        qty_cell: str, unit_price_str: str, total_price_str: str,
        primary: str, variant_number: str = None,
    ) -> str:
        """Render a standard item position row"""
        # `specs` ist bereits escaped (Rohwerte in `_build_item_specs`,
        # Template-Werte im `template_renderer`) - hier nicht erneut escapen.
        specs_html = "<br>".join(specs) if specs else ""
        article_name = esc(article_name)
        variant_number = esc(variant_number) if variant_number else variant_number
        specs_div = (
            f'<div style="font-size:9px; color:#6b7280; margin-top:4px;">{specs_html}</div>'
            if specs_html else ''
        )
        # Die Artikelnummer identifiziert die konkrete Variante — ohne sie ist
        # auf dem Beleg nicht erkennbar, welcher Artikel gemeint ist, wenn ein
        # Produkt mehrere hat. Sie stand bis 2026-08-18 in keinem Beleg.
        artikel_div = (
            f'<div style="font-size:9px; color:#6b7280;">Artikel {variant_number}</div>'
            if variant_number else ''
        )
        return f"""
                <tr>
                    <td style="padding: 10px 8px; vertical-align: top; border-bottom: 1px solid #e5e7eb; font-weight: 600; color: {primary};">{pos_counter}</td>
                    <td style="padding: 10px 8px; vertical-align: top; border-bottom: 1px solid #e5e7eb;">
                        <div style="font-weight: 600; color: #1f2937;">{article_name}</div>
                        {artikel_div}
                        {specs_div}
                    </td>
                    <td style="padding: 10px 8px; text-align: right; vertical-align: top; border-bottom: 1px solid #e5e7eb;">
                        {qty_cell}
                    </td>
                    <td style="padding: 10px 8px; text-align: right; vertical-align: top; border-bottom: 1px solid #e5e7eb;">
                        <div>{unit_price_str}</div>
                    </td>
                    <td style="padding: 10px 8px; text-align: right; vertical-align: top; border-bottom: 1px solid #e5e7eb; font-weight: 600;">{total_price_str}</td>
                </tr>
            """

    @staticmethod
    def _render_cliche_row(
        pos_counter: int, cliche_label: str, article_name: str,
        cliche_val: float, primary: str, factor: int = 1, sprache: str = "de",
    ) -> str:
        """Render a cliche cost position row.

        ``factor`` ist der Klischee-Faktor der Farbanzahl (ein Klischee je
        Farbe). Bei 1 bleibt die Zeile wie bisher; darüber wird die Menge als
        Faktor ausgewiesen und der Einzelpreis ist der Grundbetrag je Platte.
        """
        qty = max(int(factor or 1), 1)
        unit_val = cliche_val / qty if qty else cliche_val
        return f"""
                <tr>
                    <td style="padding: 10px 8px; vertical-align: top; border-bottom: 1px solid #e5e7eb; font-weight: 600; color: {primary};">{pos_counter}</td>
                    <td style="padding: 10px 8px; vertical-align: top; border-bottom: 1px solid #e5e7eb;">
                        <div style="font-weight: 600; color: #1f2937;">{cliche_label} {article_name}</div>
                    </td>
                    <td style="padding: 10px 8px; text-align: right; vertical-align: top; border-bottom: 1px solid #e5e7eb;">{qty}</td>
                    <td style="padding: 10px 8px; text-align: right; vertical-align: top; border-bottom: 1px solid #e5e7eb;">{betrag(unit_val, sprache)}</td>
                    <td style="padding: 10px 8px; text-align: right; vertical-align: top; border-bottom: 1px solid #e5e7eb; font-weight: 600;">{betrag(cliche_val, sprache)}</td>
                </tr>
                """

    @staticmethod
    def _render_transport_row(pos_counter: int, fracht: float, anbieter: str,
                              primary: str, sprache: str = "de") -> str:
        """Die Frachtzeile in der Artikeltabelle von Angebot und AB.

        Dieselbe Darstellung wie die Klischeezeile: die Fracht ist Teil des
        Nettobetrags und gehoert deshalb in die Tabelle, nicht neben die Summe.
        """
        anbieter_div = (
            f'<div style="font-size:9px; color:#6b7280;">{esc(anbieter)}</div>'
            if anbieter else ''
        )
        return f"""
                <tr>
                    <td style="padding: 10px 8px; vertical-align: top; border-bottom: 1px solid #e5e7eb; font-weight: 600; color: {primary};">{pos_counter}</td>
                    <td style="padding: 10px 8px; vertical-align: top; border-bottom: 1px solid #e5e7eb;">
                        <div style="font-weight: 600; color: #1f2937;">{fracht_texte(sprache)['fracht']}</div>
                        {anbieter_div}
                    </td>
                    <td style="padding: 10px 8px; text-align: right; vertical-align: top; border-bottom: 1px solid #e5e7eb;">1</td>
                    <td style="padding: 10px 8px; text-align: right; vertical-align: top; border-bottom: 1px solid #e5e7eb;">{betrag(fracht, sprache)}</td>
                    <td style="padding: 10px 8px; text-align: right; vertical-align: top; border-bottom: 1px solid #e5e7eb; font-weight: 600;">{betrag(fracht, sprache)}</td>
                </tr>
                """

    def _build_staffed_qty_html(self, staffed_prices: list) -> str:
        """Build stacked quantity HTML for tiered pricing"""
        html = ""
        for tier in (staffed_prices or []):
            tier_qty = tier.get('quantity', 0)
            if tier_qty:
                html += (
                    f"<div style='color:#666; font-size:8px;'>"
                    f"{self._format_number(tier_qty)} Stk.</div>"
                )
        return html

    # =====================================================================
    # INVOICE PDF
    # =====================================================================

    def generate_invoice_html(self, invoice: dict, customer_data: dict = None,
                              kontext: dict = None) -> str:
        """Generate HTML for invoice PDF - matches ENOL design

        Eine Storno-Rechnung (``is_storno``) hat seit 2026-10-20 eine eigene
        Vorlage (`generate_storno_invoice_html`, CLAUDE.md 5.6e); nur fuer sie
        gilt ``kontext``. Die normale Rechnung bleibt, wie sie war.
        """
        if invoice.get('is_storno'):
            return self.generate_storno_invoice_html(invoice, customer_data, kontext)
        from .templates import invoice as invoice_tpl
        customer_name, customer_address = self._format_customer(customer_data)

        primary = PRIMARY_COLOR
        cd = self._extract_company_display(primary)

        positions = invoice.get('items', [])
        translations = self._build_translations("de")
        finish_map = self._get_finish_map("de")
        sides_map = self._get_sides_map("de")

        items_html = ""
        # Steuerzeilen: Warenwert und Klischee je Position mit deren Steuersatz.
        # Ausgewiesen wird, was `utils/tax.py` daraus macht — nicht mehr pauschal 19 %.
        tax_lines = []
        pos_counter = 0

        for pos in positions:
            qty = float(pos.get('quantity', 0) or 0)
            price_per_1000 = float(pos.get('price_per_1000', 0) or 0)
            # Beträge über `utils/pricing.invoice_line_amounts` – dieselbe Stelle,
            # aus der die ZUGFeRD-XML ihre Zeilen zieht.
            total_price, cliche_val, cliche_factor = invoice_line_amounts(
                pos, getattr(self, '_cliche_multipliers', None)
            )
            tax_lines.append({'net': total_price, 'tax_rate': pos.get('tax_rate')})
            if cliche_val > 0:
                tax_lines.append({'net': cliche_val, 'tax_rate': pos.get('tax_rate')})

            pos_counter += 1
            article_name = esc(pos.get('article_name', ''))
            article_number = esc(pos.get('article_number', ''))
            qty_formatted = self._format_number(int(qty)) if qty == int(qty) else f"{qty:,.0f}".replace(',', '.')

            # Build specs: prefer stored description, fallback to computed specs
            desc = pos.get('description', '')
            if desc:
                # Use pre-generated description text (from AB-like format)
                desc_lines = esc_multiline(desc)
                specs_html = f'<div style="font-size: 8px; color: #666; margin-top: 3px;">{desc_lines}</div>'
            else:
                # Fallback: compute specs from individual fields (legacy invoices)
                specs = self._build_item_specs(
                    pos, translations, "de", finish_map, sides_map,
                    include_delivery_time=False,
                    show_alternatives=False,
                )
                specs_html = ""
                if specs:
                    specs_html = f'<div style="font-size: 8px; color: #666; margin-top: 3px;">{"<br>".join(specs)}</div>'

                # Weight info (only for legacy, new description already includes it)
                w1000 = pos.get('weight_per_1000')
                if w1000:
                    specs_html += f'<div style="font-size: 8px; color: #888; margin-top: 2px;">Nettogewicht/1.000 Stk.: {w1000} kg</div>'

            items_html += f"""
                <tr>
                    <td style="padding: 6px 4px; vertical-align: top; border-bottom: 1px solid #f0f0f0;">{pos_counter}</td>
                    <td style="padding: 6px 4px; text-align: right; vertical-align: top; border-bottom: 1px solid #f0f0f0;">{qty_formatted}</td>
                    <td style="padding: 6px 4px; vertical-align: top; border-bottom: 1px solid #f0f0f0;">{article_number}</td>
                    <td style="padding: 6px 4px; vertical-align: top; border-bottom: 1px solid #f0f0f0;">
                        <div style="font-weight: 600;">{article_name}</div>
                        {specs_html}
                    </td>
                    <td style="padding: 6px 4px; text-align: right; vertical-align: top; border-bottom: 1px solid #f0f0f0;">{money_de(price_per_1000)}</td>
                    <td style="padding: 6px 4px; text-align: right; vertical-align: top; border-bottom: 1px solid #f0f0f0; font-weight: 600;">{money_de(total_price)}</td>
                </tr>
            """

            # Cliche costs as separate position
            if cliche_val > 0:
                pos_counter += 1
                items_html += f"""
                <tr>
                    <td style="padding: 6px 4px; vertical-align: top; border-bottom: 1px solid #f0f0f0;">{pos_counter}</td>
                    <td style="padding: 6px 4px; text-align: right; vertical-align: top; border-bottom: 1px solid #f0f0f0;">1</td>
                    <td style="padding: 6px 4px; vertical-align: top; border-bottom: 1px solid #f0f0f0;"></td>
                    <td style="padding: 6px 4px; vertical-align: top; border-bottom: 1px solid #f0f0f0;">
                        <div style="font-weight: 600;">Klischeekosten pro Farbe zu {article_name}</div>
                    </td>
                    <td style="padding: 6px 4px; text-align: right; vertical-align: top; border-bottom: 1px solid #f0f0f0;">{money_de(cliche_val)}</td>
                    <td style="padding: 6px 4px; text-align: right; vertical-align: top; border-bottom: 1px solid #f0f0f0; font-weight: 600;">{money_de(cliche_val)}</td>
                </tr>
                """

        # Die Fracht als eigene Zeile, aufgeteilt wie in der ZUGFeRD-XML
        # (`pricing.transport_lines`). Beide müssen auf den Cent dieselben
        # Zahlen zeigen: die XML ist das führende Dokument, das PDF das, was der
        # Kunde liest (CLAUDE.md §5.6).
        for fracht in transport_lines(invoice.get('transport_costs'), tax_lines):
            tax_lines.append({'net': fracht['net'], 'tax_rate': fracht['tax_rate']})
            pos_counter += 1
            items_html += f"""
                <tr>
                    <td style="padding: 6px 4px; vertical-align: top; border-bottom: 1px solid #f0f0f0;">{pos_counter}</td>
                    <td style="padding: 6px 4px; text-align: right; vertical-align: top; border-bottom: 1px solid #f0f0f0;">1</td>
                    <td style="padding: 6px 4px; vertical-align: top; border-bottom: 1px solid #f0f0f0;"></td>
                    <td style="padding: 6px 4px; vertical-align: top; border-bottom: 1px solid #f0f0f0;">
                        <div style="font-weight: 600;">{esc(fracht['name'])}</div>
                        {f'<div style="color: #666; font-size: 8px;">{esc(invoice.get("transport_provider"))}</div>' if invoice.get('transport_provider') else ''}
                    </td>
                    <td style="padding: 6px 4px; text-align: right; vertical-align: top; border-bottom: 1px solid #f0f0f0;">{money_de(fracht['net'])}</td>
                    <td style="padding: 6px 4px; text-align: right; vertical-align: top; border-bottom: 1px solid #f0f0f0; font-weight: 600;">{money_de(fracht['net'])}</td>
                </tr>
                """

        from utils.tax import build_tax_groups, totals_from_groups

        tax_groups = build_tax_groups(tax_lines, customer_data)
        net_total, tax_total, gross_total = totals_from_groups(tax_groups)

        tax_rows_html = ""
        tax_notes = []
        for group in tax_groups:
            # Die Spalte zeigt immer den Steuerbetrag – bei steuerfreien Gruppen
            # also 0,00 EUR; die Begründung steht als Hinweis unter der Summe.
            tax_rows_html += f"""
                        <tr>
                            <td style="padding: 3px 0; color: #666;">{group.case.label}</td>
                            <td style="padding: 3px 0; text-align: right;">{money_de(group.tax_amount)}</td>
                        </tr>"""
            if group.case.is_exempt and group.case.exemption_reason:
                tax_notes.append(group.case.exemption_reason)

        invoice_date = self._safe_date(invoice.get('invoice_date') or invoice.get('created_at'))
        due_date = self._safe_date(invoice.get('due_date'), default_days_offset=30)

        return invoice_tpl.render(
            invoice=invoice, customer_name=customer_name, customer_address=customer_address,
            items_html=items_html, net_total=net_total, tax_total=tax_total,
            gross_total=gross_total, invoice_date=invoice_date, due_date=due_date,
            primary=primary, company_name=cd['company_name'],
            company_street=cd['company_street'], company_plz_city=cd['company_plz_city'],
            company_phone=cd['company_phone'], company_fax=cd['company_fax'],
            company_email=cd['company_email'], logo_html=cd['logo_html'],
            company_info=self.company_info,
            tax_rows_html=tax_rows_html, tax_notes=tax_notes,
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

            beschreibung = [f"<div>{name}</div>"] if name else []
            specs = self._build_item_specs(
                daten, translations, "de", finish_map, sides_map,
                include_delivery_time=False, show_alternatives=False,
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
                pos_counter, st_tpl.menge(item.get("quantity")),
                esc(daten.get("article_number") or ""), "".join(bloecke),
                st_tpl.preis(item.get("price_per_1000")), st_tpl.betrag(net))

            # Wie die Ware: Menge mit Minus, Preis positiv, Betrag wie gespeichert.
            if cliche:
                pos_counter += 1
                items_html += _gutschrift_zeile(
                    pos_counter, st_tpl.zusatzmenge(cliche), "",
                    f"<div>Klischeekosten pro Farbe zu {name}</div>",
                    st_tpl.preis(cliche), st_tpl.betrag(cliche))

        # Fracht wie auf der Rechnung (`transport_lines`): `create_storno`
        # uebernimmt sie mit Minus, aufgeteilt wie dort.
        anbieter = invoice.get("transport_provider")
        for fracht in transport_lines(invoice.get('transport_costs'), tax_lines):
            tax_lines.append({'net': fracht['net'], 'tax_rate': fracht['tax_rate']})
            pos_counter += 1
            items_html += _gutschrift_zeile(
                pos_counter, st_tpl.zusatzmenge(fracht['net']), "",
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
            beschreibung = [f"<div>{name}</div>"] if name else []
            specs = self._build_item_specs(
                daten, translations, "de", finish_map, sides_map,
                include_delivery_time=False, show_alternatives=False,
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
                bloecke.append(f'<div class="abstand">Art.Nr.: {esc(kunden_nr)}</div>')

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
                pos_counter, cn_tpl.minus_menge(item.get("quantity")),
                esc(daten.get("article_number") or ""), "".join(bloecke),
                money_de(abs(_zahl(item.get("price_per_1000")) or 0)), cn_tpl.minus_betrag(net))

            if cliche > 0:
                pos_counter += 1
                items_html += _gutschrift_zeile(
                    pos_counter, cn_tpl.minus_menge(1), "",
                    f"<div>Klischeekosten pro Farbe zu {name}</div>",
                    money_de(cliche), cn_tpl.minus_betrag(cliche))

        # Die Fracht wird mit gutgeschrieben, aufgeteilt wie auf der Rechnung.
        anbieter = credit_note.get("transport_provider")
        for fracht in transport_lines(credit_note.get('transport_costs'), tax_lines):
            tax_lines.append({'net': fracht['net'], 'tax_rate': fracht['tax_rate']})
            pos_counter += 1
            items_html += _gutschrift_zeile(
                pos_counter, cn_tpl.minus_menge(1), "",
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
    # SALES QUOTE PDF
    # =====================================================================

    def generate_sales_quote_html(
        self, quote: dict, customer_data: dict = None,
        language: str = "de", business_rules: dict = None,
    ) -> str:
        """Generate HTML for sales quote PDF"""
        from .templates import sales_quote as sales_quote_tpl
        customer_name, customer_address = self._format_customer(customer_data)

        positions = quote.get('items', []) or quote.get('positions', [])
        net_total = sum(float(p.get('total_price', 0) or 0) for p in positions)

        quote_date = self._safe_date(quote.get('quote_date') or quote.get('created_at'))
        valid_until = self._safe_date(quote.get('valid_until'), default_days_offset=30)

        primary = PRIMARY_COLOR
        cd = self._extract_company_display(primary)
        cliche_label = self._get_cliche_label(language)
        translations = self._build_translations(language)
        article_translations = self._build_article_translations(language)
        finish_map = self._get_finish_map(language)
        sides_map = self._get_sides_map(language)

        items_html = ""
        cliche_total = 0.0
        pos_counter = 0

        for pos in positions:
            qty = int(pos.get('quantity', 0) or 0)
            qty_formatted = self._format_number(qty)
            price_per_1000 = float(pos.get('price_per_1000', 0) or 0)
            total_price = float(pos.get('total_price', 0) or 0)

            cliche_val, cliche_factor = self._cliche_for(pos)
            if cliche_val > 0:
                cliche_total += cliche_val

            # Build specs
            specs = self._build_item_specs(
                pos, translations, language, finish_map, sides_map,
                include_delivery_time=True,
            )

            # Staffed quantities
            staffed_qty_html = self._build_staffed_qty_html(pos.get('staffed_prices', []))

            pos_counter += 1
            article_name = self._tr_article(
                article_translations, language,
                pos.get('article_id', ''), pos.get('article_name', ''),
            )
            qty_cell = (
                staffed_qty_html if staffed_qty_html
                else f'<div style="font-weight: 600;">{qty_formatted}</div>'
            )

            items_html += self._render_position_row(
                pos_counter, article_name, specs, qty_cell,
                betrag(price_per_1000, language), betrag(total_price, language), primary,
                pos.get('variant_number'),
            )

            # Variants table
            variants = pos.get('variants', [])
            if variants:
                items_html += self._render_variants_table(
                    variants, translations, language, finish_map, primary,
                )

            # Cliche costs
            if cliche_val > 0:
                pos_counter += 1
                items_html += self._render_cliche_row(
                    pos_counter, cliche_label, article_name, cliche_val, primary, cliche_factor,
                    sprache=language,
                )

        # Add cliche total to net_total
        if cliche_total > 0:
            net_total += cliche_total

        # Die Fracht als Position, und damit im Nettobetrag (CLAUDE.md §5.6b).
        # Die Auswahltabelle darunter (`_build_transport_table_html`) zeigt
        # weiterhin, **wie** der Betrag zustande kam — sie ist die Herleitung,
        # diese Zeile die Forderung.
        from utils.pricing import frachtbetrag
        angebots_fracht = frachtbetrag(
            quote,
            ((business_rules or {}).get("parcel_shipping") or {}).get(
                "free_shipping_threshold", 900),
        )
        if angebots_fracht > 0:
            pos_counter += 1
            items_html += self._render_transport_row(
                pos_counter, angebots_fracht, quote.get('transport_provider'), primary,
                sprache=language)
            net_total += angebots_fracht

        # Steuerfall aus dem Kunden statt pauschal 19 % (AUDIT.md #17): sonst
        # weist das Angebot Mehrwertsteuer aus, die auf der Rechnung zu
        # demselben Auftrag nicht mehr auftaucht.
        from utils.tax import resolve_tax_case
        fall = resolve_tax_case(19.0, customer_data)
        tax_total = round(net_total * fall.rate / 100, 2)
        gross_total = net_total + tax_total

        transport_table_html = self._build_transport_table_html(
            quote, business_rules, primary, customer_data, language=language,
        )

        return sales_quote_tpl.render(
            quote=quote, customer_name=customer_name, customer_address=customer_address,
            tax_rate=fall.rate, tax_exempt=fall.is_exempt,
            tax_exemption_reason=fall.exemption_reason,
            items_html=items_html, net_total=net_total, tax_total=tax_total,
            gross_total=gross_total, quote_date=quote_date, valid_until=valid_until,
            primary=primary, company_name=cd['company_name'],
            company_street=cd['company_street'], company_plz_city=cd['company_plz_city'],
            company_phone=cd['company_phone'], company_fax=cd['company_fax'],
            company_email=cd['company_email'], logo_html=cd['logo_html'],
            company_info=self.company_info, language=language,
            transport_table_html=transport_table_html,
        )

    def _render_variants_table(
        self, variants: list, translations: dict, language: str,
        finish_map: dict, primary: str,
    ) -> str:
        """Render variants sub-table HTML for a sales quote position"""
        variants_label = {"de": "Artikel", "en": "Variants", "tr": "Varyantlar"}.get(language, "Artikel")
        qty_label = {"de": "Menge", "en": "Quantity", "tr": "Miktar"}.get(language, "Menge")
        vk_label = {"de": "VK/1.000", "en": "SP/1,000", "tr": "SF/1.000"}.get(language, "VK/1.000")
        dt_label = {"de": "Lieferzeit", "en": "Delivery", "tr": "Teslimat"}.get(language, "Lieferzeit")
        mat_label = {"de": "Material", "en": "Material", "tr": "Malzeme"}.get(language, "Material")
        weeks_label_short = {"de": "Wo.", "en": "wk.", "tr": "hf."}.get(language, "Wo.")

        variants_rows = ""
        for v in variants:
            v_desc = self._build_variant_material_desc(v, translations, finish_map)

            v_qty = self._format_number(int(v.get('quantity', 0) or 0))
            v_vk = (
                betrag(v['selected_vk_per_1000'], language)
                if v.get('selected_vk_per_1000') else "\u2013"
            )

            v_dt_min = (v.get('delivery_time_min') or 0) + (v.get('supplier_delivery_time_min') or 0)
            v_dt_max = (v.get('delivery_time_max') or 0) + (v.get('supplier_delivery_time_max') or 0)
            if v_dt_min and v_dt_max:
                v_delivery = f"{v_dt_min}\u2013{v_dt_max} {weeks_label_short}"
            elif v_dt_min:
                v_delivery = f"ab {v_dt_min} {weeks_label_short}"
            elif v_dt_max:
                v_delivery = f"bis {v_dt_max} {weeks_label_short}"
            else:
                v_delivery = "\u2013"

            is_base = v.get('is_base', False)
            row_bg = "background-color: rgba(134, 21, 75, 0.04);" if is_base else ""
            base_badge = (
                f'<span style="font-size:7px; background:#f3e8ee; color:{primary}; '
                f'padding:1px 4px; border-radius:3px; margin-right:4px; font-weight:600;">'
                f'Basis</span>'
            ) if is_base else ''

            variants_rows += f"""
                        <tr style="{row_bg}">
                            <td style="padding: 4px 6px; border-bottom: 1px solid #f3f4f6;">{base_badge}{v_desc}</td>
                            <td style="padding: 4px 6px; text-align: right; border-bottom: 1px solid #f3f4f6;">{v_qty}</td>
                            <td style="padding: 4px 6px; text-align: right; border-bottom: 1px solid #f3f4f6; font-weight: 600; color: {primary};">{v_vk}</td>
                            <td style="padding: 4px 6px; text-align: right; border-bottom: 1px solid #f3f4f6;">{v_delivery}</td>
                        </tr>"""

        return f"""
                <tr>
                    <td style="border-bottom: 1px solid #e5e7eb;"></td>
                    <td colspan="4" style="padding: 0 8px 10px 0; border-bottom: 1px solid #e5e7eb;">
                        <div style="font-size: 9px; font-weight: 600; color: {primary}; margin-bottom: 4px;">{variants_label} ({len(variants)})</div>
                        <table style="width: 100%; font-size: 9px; border-collapse: collapse;">
                            <thead>
                                <tr style="background-color: #f9fafb;">
                                    <th style="text-align: left; padding: 4px 6px; border-bottom: 1px solid #e5e7eb; color: #6b7280; font-size: 8px; font-weight: 600;">{mat_label}</th>
                                    <th style="text-align: right; padding: 4px 6px; border-bottom: 1px solid #e5e7eb; color: #6b7280; font-size: 8px; font-weight: 600;">{qty_label}</th>
                                    <th style="text-align: right; padding: 4px 6px; border-bottom: 1px solid #e5e7eb; color: #6b7280; font-size: 8px; font-weight: 600;">{vk_label}</th>
                                    <th style="text-align: right; padding: 4px 6px; border-bottom: 1px solid #e5e7eb; color: #6b7280; font-size: 8px; font-weight: 600;">{dt_label}</th>
                                </tr>
                            </thead>
                            <tbody>{variants_rows}</tbody>
                        </table>
                    </td>
                </tr>
                """

    def _build_variant_material_desc(
        self, variant: dict, translations: dict, finish_map: dict,
    ) -> str:
        """Build material description string for a variant"""
        v_mat_raw = (variant.get('material') or '').lower()
        v_mat = self._tr_prop(translations, 'material_types', v_mat_raw) or v_mat_raw.upper()
        v_thick = variant.get('material_thickness')
        v_desc = v_mat
        if v_thick:
            v_desc += f" {v_thick} \u00b5"
        # Compound materials
        for cm in (variant.get('compound_materials') or []):
            cm_mat_raw = (cm.get('material') or '').lower()
            cm_mat = self._tr_prop(translations, 'material_types', cm_mat_raw) or cm_mat_raw.upper()
            cm_thick = cm.get('thickness')
            if cm_mat and cm_thick:
                v_desc += f" + {cm_mat} {cm_thick} \u00b5"
        return v_desc

    # =====================================================================
    # TRANSPORT TABLE (for Sales Quote PDF)
    # =====================================================================

    def _build_transport_table_html(
        self, quote: dict, business_rules: dict = None,
        primary: str = PRIMARY_COLOR, customer_data: dict = None,
        language: str = "de",
    ) -> str:
        """Build transport calculation table for the PDF"""
        t = fracht_texte(language)
        tcd = quote.get("transport_calculation_data")
        if not tcd:
            return ""

        combinations = tcd.get("combinations", [])
        results = tcd.get("results", [])
        saved_country = tcd.get("country")

        # Fallback: resolve country from customer data
        if not saved_country and customer_data:
            ba = customer_data.get("billing_address") or {}
            country_raw = (ba.get("country", "") or "").lower()
            country_map = {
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
            saved_country = country_map.get(country_raw, country_raw[:2] if country_raw else 'de')
        saved_country = saved_country or 'de'

        if not combinations:
            return ""

        # Business rules
        parcel_shipping = (business_rules or {}).get("parcel_shipping", {})
        free_threshold = parcel_shipping.get("free_shipping_threshold", 900)
        min_threshold = parcel_shipping.get("transport_min_threshold", 0)

        # Country key mappings
        country_aliases = {
            'de': ['de'], 'au': ['au'], 'ch': ['ch'], 'nl': ['nl'],
            'be': ['be', 'bel'], 'fr': ['fr'], 'dk': ['dk', 'dk_1palette'],
            'swe': ['swe', 'swe_1palette'], 'cze': ['cze'],
        }
        target_keys = country_aliases.get(saved_country, [saved_country])

        combo_selections = tcd.get("combo_selections", {})

        def fmt_eur(wert):
            return betrag(wert, language)

        # `transport_calculation_data` ist am Angebot ein freies dict und über
        # `PUT /sales-quotes/{id}` ungeprüft beschreibbar (AUDIT.md #74). Texte
        # gehen deshalb durch `esc`, Beträge durch `zahl` - ein Text an einer
        # Zahlenstelle machte sonst aus dem PDF einen 500.
        def zahl(v):
            try:
                return float(v or 0)
            except (TypeError, ValueError):
                return 0.0

        # Build rows - only include combinations selected for quote
        selected_indices = set(tcd.get("selected_for_quote", range(len(combinations))))
        rows_html = ""
        for ci, combo in enumerate(combinations):
            if ci not in selected_indices or not isinstance(combo, dict):
                continue
            # Roh für die Zuordnung (Auswahl, Ergebnisliste), escaped für die Anzeige.
            label = combo.get("label", "")
            value = zahl(combo.get("wert_eur", 0))
            is_free = value >= zahl(free_threshold)
            sel = combo_selections.get(label, {}) if isinstance(label, str) else {}
            if not isinstance(sel, dict):
                sel = {}

            # Determine transport cost display
            if is_free:
                cost_display = f'<span style="color: #16a34a; font-weight: 600;">{fmt_eur(0)} ({t["frei"]})</span>'
            elif sel and zahl(sel.get("finalPrice", 0)) > 0:
                fp = zahl(sel["finalPrice"])
                base_name = esc(sel.get("baseName", ""))
                express = zahl(sel.get("express", 0))
                nd_slot = esc(sel.get("ndSlot", ""))

                cost_display = f'<span style="font-weight: 700;">{fmt_eur(fp)}</span>'

                parts = []
                palette = zahl(sel.get("palette", 0))
                if palette > 0:
                    if base_name:
                        parts.append(f'{base_name} → {t["palette"]}: {fmt_eur(palette)}')
                    else:
                        parts.append(f'{t["palette"]}: {fmt_eur(palette)}')
                elif base_name:
                    parts.append(f'{base_name}: {fmt_eur(zahl(sel.get("basePrice", 0)))}')
                if express > 0:
                    slot_label = f' ({nd_slot})' if nd_slot else ''
                    parts.append(f'+Day Express{slot_label}: {fmt_eur(express)}')
            else:
                cheapest = self._find_cheapest_transport(
                    results, label, target_keys, min_threshold,
                )
                if cheapest is not None:
                    cost_display = f'<span style="color: #374151;">{t["ab"]} {fmt_eur(cheapest)}</span>'
                else:
                    cost_display = '<span style="color: #9ca3af;">–</span>'

            value_str = fmt_eur(value)
            bg = "background: #f0fdf4;" if is_free else ""
            bold = "font-weight: 600;" if combo.get("isAll") else ""

            rows_html += f"""
                <tr style="{bg}">
                    <td style="padding: 4px 6px; border-bottom: 1px solid #e5e7eb; {bold}">{esc(label)}</td>
                    <td style="padding: 4px 6px; border-bottom: 1px solid #e5e7eb; text-align: right; font-family: monospace;">{value_str}</td>
                    <td style="padding: 4px 6px; border-bottom: 1px solid #e5e7eb; text-align: right;">{cost_display}</td>
                </tr>"""

        return f"""
                <table style="width: 100%; border-collapse: collapse; font-size: 8px;">
                    <thead>
                        <tr style="background: #f3f4f6;">
                            <th style="padding: 4px 6px; text-align: left; font-weight: 600; border-bottom: 2px solid {primary}; font-size: 8px;">{t['kombination']}</th>
                            <th style="padding: 4px 6px; text-align: right; font-weight: 600; border-bottom: 2px solid {primary}; font-size: 8px;">{t['warenwert']}</th>
                            <th style="padding: 4px 6px; text-align: right; font-weight: 600; border-bottom: 2px solid {primary}; font-size: 8px;">{t['transport']}</th>
                        </tr>
                    </thead>
                    <tbody>{rows_html}</tbody>
                </table>"""

    @staticmethod
    def _find_cheapest_transport(
        results: list, label: str, target_keys: list, min_threshold: float,
    ) -> Optional[float]:
        """Find cheapest valid transport price for a combination"""
        result_entry = None
        for r in results:
            if r.get("titel") == label:
                result_entry = r
                break

        if not result_entry:
            return None

        cheapest = None
        prov_data = result_entry.get("daten", [{}])[0] if result_entry.get("daten") else {}
        for prov_val in prov_data.values():
            if not isinstance(prov_val, dict):
                continue
            for tk in target_keys:
                raw = prov_val.get(tk)
                if not raw:
                    continue
                cleaned = re.sub(r'[^\d.,]', '', str(raw)).replace(',', '.')
                try:
                    price = float(cleaned)
                except ValueError:
                    continue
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

            beschreibung = [f"<div>{name}</div>"] if name else []
            specs = self._build_item_specs(
                item, translations, sprache, finish_map, sides_map,
                include_delivery_time=False, show_alternatives=False,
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
                pos_counter, _menge_text(item.get("quantity")),
                esc(item.get("variant_number") or ""), "".join(bloecke),
                betrag(item.get("purchase_price_per_1000") or 0, sprache),
                betrag(item.get("total_price") or 0, sprache))

            cliche_val, faktor = self._cliche_for(item)
            if cliche_val > 0:
                pos_counter += 1
                platten = max(int(faktor or 1), 1)
                items_html += _gutschrift_zeile(
                    pos_counter, str(platten), "",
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
            company_info=self.company_info, primary=primary,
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
            preis_je_1000 = approved_price_per_1000(pos)
            total_price = _zahl(pos.get('total_price')) or 0.0
            net_total += total_price
            cliche_val, cliche_factor = self._cliche_for(pos)

            pos_counter += 1
            name = esc(self._tr_article(
                article_translations, sprache,
                pos.get('article_id', ''), pos.get('article_name', '') or '',
            ))
            beschreibung = [f"<div>{name}</div>"] if name else []
            specs = self._build_item_specs(
                pos, translations, sprache, finish_map, sides_map,
                include_delivery_time=False, show_alternatives=False,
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
                esc(pos.get('variant_number') or pos.get('article_number') or ''),
                "".join(bloecke), betrag(preis_je_1000, sprache), betrag(total_price, sprache))

            # Klischee wie bisher: Menge = Klischee-Faktor, Preis je Klischee.
            if cliche_val > 0:
                net_total += cliche_val
                pos_counter += 1
                anzahl = max(int(cliche_factor or 1), 1)
                items_html += _gutschrift_zeile(
                    pos_counter, str(anzahl), "", f"<div>{esc(cliche_label)} {name}</div>",
                    betrag(cliche_val / anzahl, sprache), betrag(cliche_val, sprache))

        # Die Fracht als Position, und damit im Nettobetrag (CLAUDE.md 5.6b).
        # `frachtbetrag` beruecksichtigt die Frei-Haus-Freigrenze: dort bleibt
        # `transport_costs` gesetzt, berechnet wird aber nichts. Bezeichnung
        # wie auf dem Lieferschein, Art.-Nr. "FKD"; der Spediteur darunter.
        parcel_shipping = (business_rules or {}).get("parcel_shipping") or {}
        free_threshold = parcel_shipping.get("free_shipping_threshold", 900)
        fracht = frachtbetrag(confirmation, free_threshold)
        if fracht > 0:
            net_total += fracht
            pos_counter += 1
            anbieter = confirmation.get('transport_provider')
            bezeichnung = "".join(f"<div>{esc(z)}</div>" for z in frachtbezeichnung([], sprache))
            if anbieter:
                bezeichnung += f"<div>{esc(anbieter)}</div>"
            items_html += _gutschrift_zeile(
                pos_counter, "1", FRACHT_ARTNR, bezeichnung,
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
            breite, laenge = position.get("width"), position.get("length")
            if breite or laenge:
                teile.append(f"{esc(masszahl(breite)) or '-'} x {esc(masszahl(laenge)) or '-'} mm")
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
            include_delivery_time=False, show_alternatives=False, include_weight=False,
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
        gewicht_kg = 0.0
        gewicht_bekannt = False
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

            zeilen = [f"<div>{esc(name)}</div>"]
            quelle = ab_pos or pi
            if quelle:
                specs = self._build_item_specs(
                    quelle, translations, "de", finish_map, sides_map,
                    include_delivery_time=False, show_alternatives=False,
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
                if gewicht:
                    gewicht_bekannt = True
                    gewicht_kg += gewicht * menge / 1000
                    block.append(f"<div>Nettogewicht/1.000 Stück: {esc(masszahl(gewicht))} kg</div>")
                if warennr:
                    block.append(f"<div>Warennummer: {esc(warennr)}</div>")
                if block:
                    zeilen.append(f'<div class="abstand">{"".join(block)}</div>')

            if zeile.get("notes"):
                zeilen.append(f'<div class="abstand">{esc_multiline(zeile.get("notes"))}</div>')

            items_html += (
                f"<tr><td>{pos_counter}</td><td>{_menge_text(menge)}</td>"
                f'<td class="artnr">{esc(artnr)}</td><td>{"".join(zeilen)}</td>{ok_zelle}</tr>'
            )

        # Frachtposition: nur der Hinweis, dass Fracht berechnet wird - die
        # Betraege stehen auf der Rechnung, nicht auf dem Lieferschein.
        fracht = _zahl(kontext.get("fracht")) or 0.0
        if fracht > 0:
            pos_counter += 1
            bezeichnung = "".join(f"<div>{esc(z)}</div>"
                                  for z in frachtbezeichnung(kontext.get("verpackung")))
            items_html += (
                f'<tr><td>{pos_counter}</td><td>1</td><td class="artnr">{FRACHT_ARTNR}</td>'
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

        foliengewicht = (f"{esc(masszahl(round(gewicht_kg, 2)))} kg netto"
                         if gewicht_bekannt else "")

        return dn_tpl.render(
            nummer=esc(note.get("delivery_note_number")),
            datum=esc(_datum_text(note.get("delivery_date") or note.get("created_at"))),
            kopf=kopf,
            absenderzeile=absenderzeile,
            empfaenger_html=empfaenger_html,
            items_html=items_html,
            foliengewicht=foliengewicht,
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
