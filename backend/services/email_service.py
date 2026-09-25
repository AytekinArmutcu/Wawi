"""
Email Service - Centralized email sending via Resend
Supports: Sales Inquiries, Sales Quotes, Purchase Orders, Invoices
"""
from utils.mail_guard import clean_text_block, nur_domain
import logging
import os
import asyncio
import html as _html
import resend
from typing import Optional, List
from datetime import datetime

from services import template_renderer
from utils.attachments import attachment_label, filter_attachments_by_file_ids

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
        """Set company name for email sender"""
        self.company_name = name
    
    def _format_sender(self) -> str:
        """Format sender email with company name"""
        return f"{self.company_name} <{self.sender_email}>"
    
    async def send_email(
        self,
        to,                      # str | List[str]
        subject: str,
        html_content: str,
        attachments: List[dict] = None,
        cc=None,                 # str | List[str]
        bcc=None                 # str | List[str]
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
        
        Returns:
            dict with success status and message/error
        """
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
                "from": self._format_sender(),
                "to": empfaenger,
                "subject": subject,
                "html": html_content
            }

            if cc:
                params["cc"] = [cc] if isinstance(cc, str) else list(cc)
            if bcc:
                params["bcc"] = [bcc] if isinstance(bcc, str) else list(bcc)
            
            if attachments:
                params["attachments"] = attachments
            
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
    # SALES INQUIRY EMAIL
    # =========================================================================
    
    def generate_inquiry_email_html(
        self,
        inquiry: dict,
        language: str = "de",
        article_translations: dict = None
    ) -> str:
        """Generate HTML email content for sales inquiry"""
        
        templates = {
            "de": {
                "greeting": "Sehr geehrte Damen und Herren,",
                "intro": "wir bitten um ein Angebot für folgende Artikel:",
                "position": "Position",
                "article": "Produkt",
                "variant": "Artikel",
                "quantity": "Menge",
                "material": "Material",
                "dimensions": "Maße (BxLxH)",
                "print": "Druck",
                "notes": "Anmerkungen",
                "closing": "Mit freundlichen Grüßen",
                "request_response": "Bitte senden Sie uns Ihr Angebot bis zum"
            },
            "en": {
                "greeting": "Dear Sir or Madam,",
                "intro": "We kindly request a quote for the following items:",
                "position": "Position",
                "article": "Article",
                "variant": "Variant",
                "quantity": "Quantity",
                "material": "Material",
                "dimensions": "Dimensions (WxLxH)",
                "print": "Print",
                "notes": "Notes",
                "closing": "Best regards",
                "request_response": "Please send us your quote by"
            }
        }
        
        t = templates.get(language, templates["de"])
        positions = inquiry.get('positions', [])
        
        items_html = ""
        for pos in positions:
            # Use translations if available
            article_name = pos.get('article_name', '')
            variant_number = pos.get('variant_number', '')
            
            if article_translations and language != "de":
                art_trans = article_translations.get(pos.get('article_id'), {})
                article_name = art_trans.get('name', article_name)
                variant_number = art_trans.get('variant_number', variant_number)
            
            dimensions = f"{_e(pos.get('width', '-'))} x {_e(pos.get('length', '-'))} x {_e(pos.get('height', '-'))} mm"
            print_info = f"{_e(pos.get('print_sides', '-'))}, {_e(pos.get('color_count', '-'))} Farben"
            qty_formatted = self._format_number(int(pos.get('quantity', 0)))
            
            items_html += f"""
                <tr>
                    <td style="padding: 8px; border: 1px solid #ddd;">{_e(pos.get('position_number', ''))}</td>
                    <td style="padding: 8px; border: 1px solid #ddd;">{_e(article_name)}</td>
                    <td style="padding: 8px; border: 1px solid #ddd;">{_e(variant_number)}</td>
                    <td style="padding: 8px; border: 1px solid #ddd; text-align: right;">{qty_formatted}</td>
                    <td style="padding: 8px; border: 1px solid #ddd;">{_e(pos.get('material', '-'))}</td>
                    <td style="padding: 8px; border: 1px solid #ddd;">{dimensions}</td>
                    <td style="padding: 8px; border: 1px solid #ddd;">{print_info}</td>
                </tr>
            """
        
        return f"""
        <!DOCTYPE html>
        <html>
        <head><meta charset="UTF-8"></head>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <p>{t['greeting']}</p>
            <p>{t['intro']}</p>
            
            <table style="width: 100%; border-collapse: collapse; margin: 20px 0;">
                <thead>
                    <tr style="background-color: #f8f9fa;">
                        <th style="padding: 10px; border: 1px solid #ddd; text-align: left;">{t['position']}</th>
                        <th style="padding: 10px; border: 1px solid #ddd; text-align: left;">{t['article']}</th>
                        <th style="padding: 10px; border: 1px solid #ddd; text-align: left;">{t['variant']}</th>
                        <th style="padding: 10px; border: 1px solid #ddd; text-align: right;">{t['quantity']}</th>
                        <th style="padding: 10px; border: 1px solid #ddd; text-align: left;">{t['material']}</th>
                        <th style="padding: 10px; border: 1px solid #ddd; text-align: left;">{t['dimensions']}</th>
                        <th style="padding: 10px; border: 1px solid #ddd; text-align: left;">{t['print']}</th>
                    </tr>
                </thead>
                <tbody>
                    {items_html}
                </tbody>
            </table>
            
            {f'<p><strong>{t["notes"]}:</strong> {clean_text_block(inquiry.get("notes", ""))}</p>' if inquiry.get('notes') else ''}
            
            <p>{t['closing']},<br>
            <strong>{_e(self.company_name)}</strong></p>
        </body>
        </html>
        """
    
    # =========================================================================
    # SALES QUOTE EMAIL
    # =========================================================================
    
    def generate_quote_email_html(self, quote: dict, customer_data: dict = None, language: str = "de", custom_message: str = "") -> str:
        """Generate HTML email content for sales quote with language support"""
        # Language strings
        LANG = {
            "de": {
                "greeting": "Sehr geehrte Damen und Herren",
                "intro": "vielen Dank für Ihre Anfrage. Gerne unterbreiten wir Ihnen folgendes Angebot:",
                "quote_number": "Angebotsnummer",
                "quote_date": "Angebotsdatum",
                "valid_until": "Gültig bis",
                "delivery_terms": "Lieferbedingungen",
                "payment_terms": "Zahlungsbedingungen",
                "quantity": "Menge",
                "price_per_1000": "Preis/1000",
                "total": "Gesamt",
                "pieces": "Stück",
                "net_total": "Nettobetrag",
                "vat_note": "zzgl. gesetzl. MwSt.",
                "notes": "Anmerkungen",
                "closing": "Bei Fragen stehen wir Ihnen gerne zur Verfügung.",
                "regards": "Mit freundlichen Grüßen",
                "auto_msg": "Dies ist eine automatisch generierte Nachricht."
            },
            "en": {
                "greeting": "Dear Sir or Madam",
                "intro": "Thank you for your inquiry. We are pleased to submit the following quotation:",
                "quote_number": "Quotation No.",
                "quote_date": "Date",
                "valid_until": "Valid until",
                "delivery_terms": "Delivery terms",
                "payment_terms": "Payment terms",
                "quantity": "Quantity",
                "price_per_1000": "Price/1000",
                "total": "Total",
                "pieces": "pcs",
                "net_total": "Net total",
                "vat_note": "excl. VAT",
                "notes": "Notes",
                "closing": "Please do not hesitate to contact us if you have any questions.",
                "regards": "Best regards",
                "auto_msg": "This is an automatically generated message."
            },
            "tr": {
                "greeting": "Sayın Yetkili",
                "intro": "Talebiniz için teşekkür ederiz. Aşağıdaki teklifi sunmaktan memnuniyet duyarız:",
                "quote_number": "Teklif No",
                "quote_date": "Tarih",
                "valid_until": "Geçerlilik",
                "delivery_terms": "Teslimat koşulları",
                "payment_terms": "Ödeme koşulları",
                "quantity": "Miktar",
                "price_per_1000": "Fiyat/1000",
                "total": "Toplam",
                "pieces": "adet",
                "net_total": "Net toplam",
                "vat_note": "KDV hariç",
                "notes": "Notlar",
                "closing": "Sorularınız için bizimle iletişime geçmekten çekinmeyin.",
                "regards": "Saygılarımızla",
                "auto_msg": "Bu otomatik olarak oluşturulmuş bir mesajdır."
            }
        }
        t = LANG.get(language, LANG["de"])
        
        customer_name = "Kunde"
        if customer_data:
            if customer_data.get('company'):
                customer_name = customer_data['company']
            elif customer_data.get('company_name'):
                customer_name = customer_data['company_name']
            elif customer_data.get('first_name'):
                customer_name = f"{customer_data.get('first_name', '')} {customer_data.get('last_name', '')}"
        
        items = quote.get('items', []) or quote.get('positions', [])
        net_total = sum(float(item.get('total_price') or 0) for item in items)
        
        # Date handling
        quote_date = quote.get('quote_date') or quote.get('created_at', '')
        if isinstance(quote_date, datetime):
            quote_date = quote_date.strftime('%d.%m.%Y')
        elif isinstance(quote_date, str) and quote_date:
            try:
                quote_date = datetime.fromisoformat(quote_date.replace('Z', '+00:00')).strftime('%d.%m.%Y')
            except (ValueError, TypeError):
                pass
        
        valid_until = quote.get('valid_until', '')
        if isinstance(valid_until, datetime):
            valid_until = valid_until.strftime('%d.%m.%Y')
        elif isinstance(valid_until, str) and valid_until:
            try:
                valid_until = datetime.fromisoformat(valid_until.replace('Z', '+00:00')).strftime('%d.%m.%Y')
            except (ValueError, TypeError):
                pass
        
        # Defaults
        delivery_terms = quote.get('delivery_terms', '') or 'Nach Vereinbarung'
        payment_terms = quote.get('payment_terms', '') or '30 Tage netto'
        valid_until_display = valid_until or '30 Tage'
        
        # Build items list – uses dynamic Product-Template values only
        items_text = ""
        for item in items:
            qty_formatted = self._format_number(int(item.get('quantity') or 0))

            specs_lines: List[str] = []

            # Dimensions (immer zeigen falls vorhanden)
            width = item.get('width', '')
            length = item.get('length', '')
            height = item.get('height', '')
            if width or length:
                dim_str = f"{_e(width)} x {_e(length)}"
                if height:
                    dim_str += f" + {_e(height)}"
                dim_str += " mm"
                specs_lines.append(dim_str)

            # Dynamic Product-Template specs (Bündelung, Inlay, Material, etc.)
            specs_lines.extend(self._build_template_specs_html(item, language, show_alternatives=False))

            specs_html = ""
            if specs_lines:
                specs_html = '<br><span style="color: #555;">' + " | ".join(specs_lines) + '</span>'

            # Price per 1000
            price_per_1000 = float(item.get('unit_price') or item.get('price_per_1000') or 0) * 1000
            
            items_text += f"""
<div style="margin-bottom: 12px; padding-bottom: 10px; border-bottom: 1px solid #ccc;">
<strong>Pos. {_e(item.get('position_number', ''))}: {_e(item.get('article_name', ''))}</strong> ({_e(item.get('variant_number', ''))})<br>
{t['quantity']}: {qty_formatted} {t['pieces']} | {t['price_per_1000']}: {price_per_1000:.2f} € | <strong>{t['total']}: {float(item.get('total_price') or 0):.2f} €</strong>
{specs_html}
</div>"""
        
        # Build quote details section
        details_html = f"""<strong>{t['quote_number']}:</strong> {_e(quote.get('quote_number', ''))}<br>
<strong>{t['quote_date']}:</strong> {_e(quote_date or '-')}<br>
<strong>{t['valid_until']}:</strong> {_e(valid_until_display)}<br>
<strong>{t['delivery_terms']}:</strong> {_e(delivery_terms)}<br>
<strong>{t['payment_terms']}:</strong> {_e(payment_terms)}"""
        
        # Custom message block
        custom_msg_html = ""
        if custom_message and custom_message.strip():
            # Escaped (AUDIT.md #7): der Text kommt aus einem Eingabefeld und
            # landete unverändert im Mail-HTML. Damit ließen sich fremde Links
            # und fremdes Layout in eine Mail setzen, die mit Absender und
            # Briefkopf der Firma beim Kunden ankommt.
            custom_msg_html = f'<div style="margin: 12px 0; padding: 10px; background: #fff3cd; border: 1px solid #ffc107; border-radius: 4px;">{clean_text_block(custom_message)}</div>'
        
        return f"""<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"></head>
<body style="font-family: Arial, sans-serif; font-size: 10pt; line-height: 1.5; color: #333; max-width: 600px;">
<p>{t['greeting']},</p>

<p>{t['intro']}</p>

{custom_msg_html}

<div style="margin: 12px 0; padding: 10px; background: #f5f5f5;">
{details_html}
</div>

{items_text}

<div style="margin: 12px 0; padding: 10px; background: #f5f5f5;">
<strong>{t['net_total']}: {net_total:.2f} €</strong><br>
<span style="font-size: 9pt; color: #666;">{t['vat_note']}</span>
</div>

{f'<p><strong>{t["notes"]}:</strong><br>{clean_text_block(quote.get("notes", ""))}</p>' if quote.get('notes') else ''}

<p>{t['closing']}</p>

<p>{t['regards']}<br>
<strong>{_e(self.company_name)}</strong></p>

<hr style="border: none; border-top: 1px solid #ccc; margin: 20px 0;">
<p style="font-size: 9pt; color: #888;">{t['auto_msg']}</p>
</body>
</html>"""
    
    # =========================================================================
    # PURCHASE ORDER EMAIL
    # =========================================================================
    
    def generate_purchase_order_email_html(self, order: dict, supplier_data: dict = None, language: str = "de", custom_message: str = "", laufzettel_hinweise=()) -> str:
        """Generate HTML email content for purchase order with language support.

        ``laufzettel_hinweise``: die aus dem Laufzettel abgeleiteten Saetze fuer
        den Lieferanten (CLAUDE.md 5.13). Sie stehen im selben Block wie die
        Bemerkungen der Bestellung — fuer den Lieferanten ist beides dasselbe.
        """
        LANG = {
            "de": {"greeting": "Sehr geehrte Damen und Herren", "intro": "hiermit bestellen wir folgende Artikel:", "order_number": "Bestellnummer", "order_date": "Bestelldatum", "delivery_method": "Lieferart", "delivery_date": "Liefertermin", "shipping_date": "Versanddatum", "payment_terms": "Zahlungsfrist", "quantity": "Menge", "pieces": "Stück", "total": "Gesamt", "net_total": "Nettobetrag", "notes": "Anmerkungen", "closing": "Bitte bestätigen Sie den Eingang dieser Bestellung.", "regards": "Mit freundlichen Grüßen", "auto_msg": "Dies ist eine automatisch generierte Nachricht."},
            "en": {"greeting": "Dear Sir or Madam", "intro": "We hereby order the following items:", "order_number": "Order No.", "order_date": "Order Date", "delivery_method": "Delivery Method", "delivery_date": "Delivery Date", "shipping_date": "Shipping Date", "payment_terms": "Payment Terms", "quantity": "Quantity", "pieces": "pcs", "total": "Total", "net_total": "Net total", "notes": "Notes", "closing": "Please confirm receipt of this order.", "regards": "Best regards", "auto_msg": "This is an automatically generated message."},
            "tr": {"greeting": "Sayın Yetkili", "intro": "Aşağıdaki ürünleri sipariş ediyoruz:", "order_number": "Sipariş No", "order_date": "Sipariş Tarihi", "delivery_method": "Teslimat Şekli", "delivery_date": "Teslimat Tarihi", "shipping_date": "Sevk Tarihi", "payment_terms": "Ödeme Koşulları", "quantity": "Miktar", "pieces": "adet", "total": "Toplam", "net_total": "Net toplam", "notes": "Notlar", "closing": "Lütfen bu siparişin alındığını onaylayın.", "regards": "Saygılarımızla", "auto_msg": "Bu otomatik olarak oluşturulmuş bir mesajdır."}
        }
        t = LANG.get(language, LANG["de"])
        supplier_name = "Lieferant"
        if supplier_data:
            supplier_name = supplier_data.get('company_name', '') or f"{supplier_data.get('first_name', '')} {supplier_data.get('last_name', '')}"
        
        items = order.get('items', [])
        net_total = sum(float(item.get('total_price') or 0) for item in items)
        
        # Date handling
        order_date = order.get('order_date') or order.get('created_at', '')
        if isinstance(order_date, datetime):
            order_date = order_date.strftime('%d.%m.%Y')
        elif isinstance(order_date, str) and order_date:
            try:
                order_date = datetime.fromisoformat(order_date.replace('Z', '+00:00')).strftime('%d.%m.%Y')
            except (ValueError, TypeError):
                pass
        
        delivery_date = order.get('delivery_date', '')
        if isinstance(delivery_date, datetime):
            delivery_date = delivery_date.strftime('%d.%m.%Y')
        elif isinstance(delivery_date, str) and delivery_date:
            try:
                delivery_date = datetime.fromisoformat(delivery_date.replace('Z', '+00:00')).strftime('%d.%m.%Y')
            except (ValueError, TypeError):
                pass
        
        shipping_date = order.get('shipping_date', '')
        if isinstance(shipping_date, datetime):
            shipping_date = shipping_date.strftime('%d.%m.%Y')
        elif isinstance(shipping_date, str) and shipping_date:
            try:
                shipping_date = datetime.fromisoformat(shipping_date.replace('Z', '+00:00')).strftime('%d.%m.%Y')
            except (ValueError, TypeError):
                pass
        
        # Defaults for empty fields
        delivery_method = order.get('delivery_method', '') or 'Standard'
        payment_terms = order.get('payment_terms', '') or '30 Tage netto'
        delivery_date_display = delivery_date or 'Nach Vereinbarung'
        shipping_date_display = shipping_date or '-'

        # Hinweise aus dem Laufzettel vor den Bemerkungen der Bestellung, im
        # selben Block (CLAUDE.md 5.13). Escaped, obwohl die Saetze aus einer
        # festen Tabelle kommen — sonst waere hier die eine ungeschuetzte
        # Stelle, sobald dort einmal etwas Freies landet.
        import html as _html_mod
        hinweis_zeilen = [_html_mod.escape(str(h)) for h in (laufzettel_hinweise or []) if h]
        notiz_text = "<br>".join(hinweis_zeilen)
        eigene_notiz = clean_text_block(order.get("notes", ""))
        if eigene_notiz:
            notiz_text = f"{notiz_text}<br>{eigene_notiz}" if notiz_text else eigene_notiz

        # Build items list – uses dynamic Product-Template values only
        items_text = ""
        for item in items:
            qty_formatted = self._format_number(int(item.get('quantity', 0)))

            specs_lines: List[str] = []

            # Dimensions
            width = item.get('width', '')
            length = item.get('length', '')
            height = item.get('height', '')
            if width or length:
                dim_str = f"{_e(width)} x {_e(length)}"
                if height:
                    dim_str += f" + {_e(height)}"
                dim_str += " mm"
                specs_lines.append(dim_str)

            # Dynamic Product-Template specs (Bündelung, Inlay, Material, etc.)
            specs_lines.extend(self._build_template_specs_html(item, language, show_alternatives=False))

            specs_html = ""
            if specs_lines:
                specs_html = '<br><span style="color: #555;">' + " | ".join(specs_lines) + '</span>'
            
            items_text += f"""
<div style="margin-bottom: 12px; padding-bottom: 10px; border-bottom: 1px solid #ccc;">
<strong>Pos. {_e(item.get('position_number', ''))}: {_e(item.get('article_name', ''))}</strong> ({_e(item.get('variant_number', ''))})<br>
Menge: {qty_formatted} Stück | EK/1000: {float(item.get('purchase_price_per_1000') or 0):.2f} € | <strong>Gesamt: {float(item.get('total_price') or 0):.2f} €</strong>
{specs_html}
</div>"""
        
        # Build order details section
        details_html = f"""<strong>{t['order_number']}:</strong> {_e(order.get('order_number', ''))}<br>
<strong>{t['order_date']}:</strong> {_e(order_date or '-')}<br>
<strong>{t['delivery_method']}:</strong> {_e(delivery_method)}<br>
<strong>{t['delivery_date']}:</strong> {_e(delivery_date_display)}<br>
<strong>{t['shipping_date']}:</strong> {_e(shipping_date_display)}<br>
<strong>{t['payment_terms']}:</strong> {_e(payment_terms)}"""
        
        custom_msg_html = ""
        if custom_message and custom_message.strip():
            # Escaped (AUDIT.md #7): der Text kommt aus einem Eingabefeld und
            # landete unverändert im Mail-HTML. Damit ließen sich fremde Links
            # und fremdes Layout in eine Mail setzen, die mit Absender und
            # Briefkopf der Firma beim Kunden ankommt.
            custom_msg_html = f'<div style="margin: 12px 0; padding: 10px; background: #fff3cd; border: 1px solid #ffc107; border-radius: 4px;">{clean_text_block(custom_message)}</div>'
        
        return f"""<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"></head>
<body style="font-family: Arial, sans-serif; font-size: 10pt; line-height: 1.5; color: #333; max-width: 600px;">
<p>{t['greeting']},</p>

<p>{t['intro']}</p>

{custom_msg_html}

<div style="margin: 12px 0; padding: 10px; background: #f5f5f5;">
{details_html}
</div>

{items_text}

<div style="margin: 12px 0; padding: 10px; background: #f5f5f5;">
<strong>{t['net_total']}: {net_total:.2f} €</strong>
</div>

{f'<p><strong>{t["notes"]}:</strong><br>{notiz_text}</p>' if notiz_text else ''}

<p>{t['closing']}</p>

<p>{t['regards']}<br>
<strong>{_e(self.company_name)}</strong></p>

<hr style="border: none; border-top: 1px solid #ccc; margin: 20px 0;">
<p style="font-size: 9pt; color: #888;">{t['auto_msg']}</p>
</body>
</html>"""
    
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
        
        lines = []
        for rpt in filtered:
            parts = []
            if rpt.get('order_number'): parts.append(rpt['order_number'])
            rpt_date = rpt.get('date', '')
            if rpt_date:
                if isinstance(rpt_date, datetime):
                    parts.append(rpt_date.strftime('%d.%m.%Y'))
                elif isinstance(rpt_date, str):
                    try:
                        parts.append(datetime.fromisoformat(rpt_date.replace('Z', '+00:00')).strftime('%d.%m.%Y'))
                    except (ValueError, TypeError):
                        parts.append(rpt_date)
            if rpt.get('quantity'): parts.append(self._format_number(int(rpt['quantity'])))
            if rpt.get('price_per_1000') or rpt.get('sales_price_per_1000'):
                price = rpt.get('price_per_1000') or rpt.get('sales_price_per_1000')
                parts.append(f"{float(price):.2f} €/1000")
            if parts:
                lines.append(" – ".join(_e(p) for p in parts))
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
        # Zusatzmaß-Codes (branchenüblich kurz)
        "bottom_fold": {"de": "BF", "en": "BF", "tr": "AK"},
        "bottom_width": {"de": "BU", "en": "BG", "tr": "TG"},
        "header_size": {"de": "H", "en": "H", "tr": "B"},
        "side_pocket": {"de": "ST", "en": "SG", "tr": "YK"},
        "folds": {"de": "F", "en": "F", "tr": "K"},
        "flap": {"de": "K", "en": "FL", "tr": "KP"},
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

    def _format_extra_dims(self, item: dict, language: str = "de") -> str:
        """Build `BF 30 + BU 50 + H 20` (translated codes)."""
        parts = []
        for key in ("bottom_fold", "bottom_width", "header_size", "side_pocket", "folds", "flap"):
            v = item.get(key)
            if v not in (None, "", 0):
                parts.append(f"{self._tr_word(key, language)} {self._fmt_dim(v)}")
        return " + ".join(parts)

    def _format_dimensions_full(self, item: dict, language: str = "de") -> str:
        """`100 x 200 mm + BF 30 + BU 50 mm`."""
        w, l = item.get('width', ''), item.get('length', '')
        if not (w or l):
            return ""
        dims = f"{self._fmt_dim(w) or '-'} x {self._fmt_dim(l) or '-'}"
        extras = self._format_extra_dims(item, language)
        if extras:
            dims += " + " + extras
        dims += " mm"
        return dims

    def _format_material_chunk(self, src: dict, language: str, product_settings: dict) -> str:
        """`LDPE 50 µ, glossy` – uses material / material_thickness / material_look."""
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
        return ", ".join(p for p in parts if p)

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

    def _format_print_line(self, item: dict, language: str, product_settings: dict) -> str:
        primary = self._format_print_chunk(item, language, product_settings)
        alts = [self._format_print_chunk(a, language, product_settings) for a in (item.get("print_alternatives") or [])]
        return self._with_alternatives_html(primary, alts, language)

    def _format_template_values_compact(self, item: dict, language: str) -> str:
        """Joins template values WITHOUT labels:
        `Luftloch 5 mm / Stern 3 mm`  (Multi-Instanzen mit ' / ' getrennt;
        bedingte Sub-Felder mit Leerzeichen an Hauptwert angehängt).
        Primary + Alternativen mit <b>alternativ</b> verbunden.
        """
        try:
            return template_renderer.build_template_values_compact(
                item, self._templates_map, language,
                alternative_word=self._tr_word("alternativ", language),
                decorations=item.get("decorations"),
            )
        except AttributeError:
            # Fallback wenn renderer-Funktion (noch) nicht existiert
            return ""
    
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
        custom_intro: str = None,
        custom_closing: str = None,
        product_settings: dict = None,
        article_translations: dict = None,
        selected_item_ids: list = None,
        rpt_selections: dict = None,
        visible_file_ids: list = None
    ) -> str:
        """Generate HTML email content for purchase inquiry (RFQ) - Detailed format
        
        Args:
            inquiry: The purchase inquiry data
            supplier_data: Optional supplier data
            language: Email language (de, en, tr)
            filter_supplier_id: If provided, only show RPT infos from this supplier
            custom_intro: Custom introduction text (replaces greeting + intro)
            custom_closing: Custom closing text (replaces request + closing)
            selected_item_ids: list of item IDs to include (None = all)
            rpt_selections: dict mapping item_id to list of RPT indices to include (None = all)
        """
        
        templates = {
            "de": {
                "greeting": "Sehr geehrte Damen und Herren,",
                "intro": "anbei erhalten Sie unsere Anfrage",
                "closing": "Mit freundlichen Grüßen",
                "request": "Bitte senden Sie uns Ihr Angebot.",
                "notes": "Anmerkungen",
                "attachments": "Anhänge"
            },
            "en": {
                "greeting": "Dear Sir or Madam,",
                "intro": "please find our inquiry",
                "closing": "Best regards",
                "request": "Please send us your quote.",
                "notes": "Notes",
                "attachments": "Attachments"
            },
            "tr": {
                "greeting": "Sayın Yetkili,",
                "intro": "talebimizi ekte bulabilirsiniz",
                "closing": "Saygılarımızla",
                "request": "Lütfen teklifinizi gönderin.",
                "notes": "Notlar",
                "attachments": "Ekler"
            }
        }
        
        t = templates.get(language, templates["de"])
        inquiry_number = inquiry.get('inquiry_number', '')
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
                
                # Shared article/variant from first position
                first_article = first_pos.get('article_name', '')
                if article_translations and language != "de":
                    first_art_trans = article_translations.get(first_pos.get('article_id'), {})
                    if first_art_trans.get('name'):
                        first_article = first_art_trans['name']
                first_variant = first_pos.get('variant_number', '')
                product_line = f"<strong>{_e(first_article)}</strong>"
                if first_variant:
                    product_line += f" ({_e(first_variant)})"
                
                # Compute dynamic template-specs for each position, then split
                # into common specs (shown once on top) vs. differing per-pos.
                items_only = [g_pos for _, g_pos in group_items]
                common, per_pos_diff = template_renderer.split_group_specs(
                    items_only, self._templates_map, language, show_alternatives=False,
                )

                # Common Material / Print / Template lines (first_pos as reference – grouped
                # items share the same product so these typically match).
                shared_material = self._format_material_line(first_pos, language, product_settings or {})
                shared_print = self._format_print_line(first_pos, language, product_settings or {})
                shared_template = self._format_template_values_compact(first_pos, language)

                common_html = "".join(f'<div><b>{lbl}:</b> {val}</div>' for lbl, val in common.items())

                # Build grouped position HTML - common specs on top
                position_html = f"""
            <div style="margin-bottom: 15px; padding: 8px; border-left: 3px solid #f59e0b;">
                <div style="color: #666; margin-bottom: 3px;">Position {position_counter}</div>
                <div style="margin: 3px 0;">{product_line}</div>
                {f'<div>{shared_material}</div>' if shared_material else ''}
                {f'<div>{shared_print}</div>' if shared_print else ''}
                {f'<div>{shared_template}</div>' if shared_template else ''}
                {common_html}
                <div style="margin-top: 8px;">"""

                for di, (g_idx, g_pos) in enumerate(group_items):
                    # Dimensions
                    g_dims = self._format_dimensions_full(g_pos, language)
                    if not g_dims:
                        g_dims = f"{_e(g_pos.get('width','-'))} x {_e(g_pos.get('length','-'))} mm"

                    diff_parts = [val for lbl, val in per_pos_diff[di].items()]
                    
                    # Staffed prices
                    g_staffed = self._format_staffed_prices(g_pos, language)
                    
                    # RPT info
                    g_rpt = self._build_rpt_line(g_pos, rpt_selections, item_id=g_pos.get('id', str(g_idx)), filter_supplier_id=filter_supplier_id)
                    
                    dim_line = f"<div style='margin: 2px 0;'><strong>{di + 1}.</strong> {g_dims}"
                    if diff_parts:
                        dim_line += f" - {' | '.join(diff_parts)}"
                    if g_staffed:
                        dim_line += f" - {g_staffed}"
                    if g_rpt:
                        dim_line += f" <span style='color: #888;'>({g_rpt})</span>"
                    dim_line += "</div>"
                    position_html += dim_line
                
                item_notes = first_pos.get('notes', '') or first_pos.get('description', '')
                notes_line = f"<em>{clean_text_block(item_notes)}</em>" if item_notes else ""
                attachments = filter_attachments_by_file_ids(
                    first_pos.get('attachments', []), visible_file_ids)
                attachments_line = ""
                if attachments:
                    att_names = [attachment_label(att) for att in attachments if attachment_label(att)]
                    if att_names:
                        attachments_line = f"<em>{t['attachments']}: {', '.join(_e(n) for n in att_names)}</em>"
                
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
                rpt_lines = []
                for rpt in filtered_rpt_infos:
                    rpt_parts = []
                    rpt_order = rpt.get('order_number', '')
                    rpt_date_raw = rpt.get('date', '')
                    rpt_qty = rpt.get('quantity', '')
                    rpt_price = rpt.get('price_per_1000', '') or rpt.get('sales_price_per_1000', '')
                    
                    if rpt_order:
                        rpt_parts.append(rpt_order)
                    if rpt_date_raw:
                        if isinstance(rpt_date_raw, datetime):
                            rpt_parts.append(rpt_date_raw.strftime('%d.%m.%Y'))
                        elif isinstance(rpt_date_raw, str):
                            try:
                                rpt_parts.append(datetime.fromisoformat(rpt_date_raw.replace('Z', '+00:00')).strftime('%d.%m.%Y'))
                            except (ValueError, TypeError):
                                rpt_parts.append(rpt_date_raw)
                    if rpt_qty:
                        rpt_parts.append(self._format_number(int(rpt_qty)))
                    if rpt_price:
                        rpt_parts.append(f"{float(rpt_price):.2f} €/1000")
                    
                    if rpt_parts:
                        rpt_lines.append(" – ".join(_e(p) for p in rpt_parts))
                
                if rpt_lines:
                    rpt_line = "<br>".join(rpt_lines)
            elif not has_any_rpt_info:
                # Fallback: Legacy single RPT info fields (only if no rpt_infos array exists)
                rpt_order = pos.get('order_number', '') or pos.get('rpt_order_number', '')
                rpt_date_raw = pos.get('date', '') or pos.get('rpt_date', '')
                rpt_date = ''
                if rpt_date_raw:
                    if isinstance(rpt_date_raw, datetime):
                        rpt_date = rpt_date_raw.strftime('%d.%m.%Y')
                    elif isinstance(rpt_date_raw, str):
                        try:
                            rpt_date = datetime.fromisoformat(rpt_date_raw.replace('Z', '+00:00')).strftime('%d.%m.%Y')
                        except (ValueError, TypeError):
                            rpt_date = rpt_date_raw
                rpt_qty = pos.get('quantity', '') or pos.get('rpt_quantity', '')
                rpt_price = pos.get('sales_price_per_1000', '') or pos.get('rpt_price_per_1000', '')
                
                if rpt_order or rpt_date or rpt_qty or rpt_price:
                    rpt_parts = []
                    if rpt_order:
                        rpt_parts.append(rpt_order)
                    if rpt_date:
                        rpt_parts.append(rpt_date)
                    if rpt_qty:
                        rpt_parts.append(self._format_number(int(rpt_qty)))
                    if rpt_price:
                        rpt_parts.append(f"{float(rpt_price):.2f} €/1000")
                    rpt_line = " – ".join(_e(p) for p in rpt_parts)
            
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
            template_compact = self._format_template_values_compact(pos, language)

            # Notes (italic)
            item_notes = pos.get('notes', '') or pos.get('description', '')
            notes_line = f"<em>{clean_text_block(item_notes)}</em>" if item_notes else ""
            
            # Attachments (italic) — nur die tatsächlich mitgesendeten Dateien,
            # sonst nennt die Mail eine Datei, die der Absender abgewählt hat.
            attachments = filter_attachments_by_file_ids(
                pos.get('attachments', []), visible_file_ids)
            attachments_line = ""
            if attachments:
                att_names = [attachment_label(att) for att in attachments if attachment_label(att)]
                if att_names:
                    attachments_line = f"<em>{t['attachments']}: {', '.join(_e(n) for n in att_names)}</em>"
            
            pos_number = pos.get('position_number', idx + 1)

            staffed_line = self._format_staffed_prices(pos, language)
            quantity = pos.get('quantity', 0)
            qty_formatted = self._format_number(int(quantity)) if quantity else ""
            
            position_html = f"""
            <div style="margin-bottom: 15px; padding: 8px; border-left: 3px solid #f59e0b;">
                <div style="color: #666; margin-bottom: 3px;">Position {_e(pos_number)}</div>
                {f'<div style="color: #888; font-size: 0.9em;">{rpt_line}</div>' if rpt_line else ''}
                <div style="margin: 3px 0;">{product_line}</div>
                {f'<div>{dimensions_line}</div>' if dimensions_line else ''}
                {f'<div>{material_line}</div>' if material_line else ''}
                {f'<div>{print_line}</div>' if print_line else ''}
                {f'<div>{template_compact}</div>' if template_compact else ''}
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
        
        # Helper function to convert **text** to <strong>text</strong>
        def convert_bold_markers(text):
            import re
            return re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', text)
        
        # Build intro section - use custom or default
        if custom_intro:
            # Convert plain text intro to HTML
            import html as html_module
            intro_html = html_module.escape(custom_intro).replace('\n', '<br>\n')
            intro_html = convert_bold_markers(intro_html)  # Convert **bold** to <strong>
            intro_section = f'<div style="margin-bottom: 10px;">{intro_html}</div>'
        else:
            intro_section = f'''<p style="margin-bottom: 5px;">{t['greeting']}</p>
<p style="margin-bottom: 10px;">{t['intro']} <strong>{_e(inquiry_number)}</strong>:</p>'''
        
        # Build closing section - use custom or default
        if custom_closing:
            # Convert plain text closing to HTML
            import html as html_module
            closing_html = html_module.escape(custom_closing).replace('\n', '<br>\n')
            closing_html = convert_bold_markers(closing_html)  # Convert **bold** to <strong>
            closing_section = f'<div style="margin-top: 10px;">{closing_html}</div>'
        else:
            closing_section = f'''<p style="margin-top: 10px;">{t['request']}</p>
<p>{t['closing']},<br>
<strong>{_e(self.company_name)}</strong></p>'''
        
        return f"""<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"></head>
<body style="font-family: Arial, sans-serif; line-height: 1.5; color: #333; max-width: 600px;">
{intro_section}
{positions_html}
{notes_section}
{closing_section}
</body>
</html>"""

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
                
                # Shared article/variant from first position
                first_article = first_pos.get('article_name', '')
                if article_translations and language != "de":
                    first_art_trans = article_translations.get(first_pos.get('article_id'), {})
                    if first_art_trans.get('name'):
                        first_article = first_art_trans['name']
                first_variant = first_pos.get('variant_number', '')
                product_line = f"<strong>{_e(first_article)}</strong>"
                if first_variant:
                    product_line += f" ({_e(first_variant)})"
                
                # Compute dynamic template-specs for each position in the group,
                # then split into common specs (shown once) vs. differing per-position.
                items_only = [g_pos for _, g_pos in group_items]
                common, per_pos_diff = template_renderer.split_group_specs(
                    items_only, self._templates_map, language, show_alternatives=False,
                )

                # Shared Material / Print / Template lines (use first_pos as source).
                shared_material = self._format_material_line(first_pos, language, product_settings or {})
                shared_print = self._format_print_line(first_pos, language, product_settings or {})
                shared_template = self._format_template_values_compact(first_pos, language)

                # Build dimension lines with per-position differing specs
                dim_lines = ""
                for di, (g_idx, g_pos) in enumerate(group_items):
                    g_dims = self._format_dimensions_full(g_pos, language)
                    if not g_dims:
                        g_dims = f"{_e(g_pos.get('width','-'))} x {_e(g_pos.get('length','-'))} mm"
                    diff_parts = [val for _lbl, val in per_pos_diff[di].items()]
                    g_stf = self._format_staffed_prices(g_pos, language)
                    g_rpt = self._build_rpt_line(g_pos, rpt_selections, item_id=g_pos.get('id', str(g_idx)), filter_supplier_id=filter_supplier_id)
                    dim_line = f"<div style='margin:2px 0;'><strong>{di + 1}.</strong> {g_dims}"
                    if diff_parts:
                        dim_line += f" - {' / '.join(diff_parts)}"
                    if g_stf:
                        dim_line += f" - {g_stf}"
                    if g_rpt:
                        dim_line += f" <span style='color:#888;'>({g_rpt})</span>"
                    dim_line += "</div>"
                    dim_lines += dim_line

                common_html = "".join(f'<div>{val}</div>' for _lbl, val in common.items())
                positions_html += f"""<div style="margin-bottom:12px;padding:6px 8px;border-left:3px solid #f59e0b;">
<div style="color:#666;margin-bottom:2px;">Position {position_counter}</div>
<div style="margin:2px 0;">{product_line}</div>
{f'<div>{shared_material}</div>' if shared_material else ''}
{f'<div>{shared_print}</div>' if shared_print else ''}
{f'<div>{shared_template}</div>' if shared_template else ''}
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
                rpt_lines = []
                for rpt in filtered_rpt_infos:
                    rpt_parts = []
                    if rpt.get('order_number'): rpt_parts.append(rpt['order_number'])
                    rd = rpt.get('date', '')
                    if rd:
                        try: rpt_parts.append(datetime.fromisoformat(str(rd).replace('Z','+00:00')).strftime('%d.%m.%Y'))
                        except (ValueError, TypeError): rpt_parts.append(str(rd))
                    if rpt.get('quantity'): rpt_parts.append(self._format_number(int(rpt['quantity'])))
                    rp = rpt.get('price_per_1000') or rpt.get('sales_price_per_1000')
                    if rp: rpt_parts.append(f"{float(rp):.2f} €/1000")
                    if rpt_parts: rpt_lines.append(" – ".join(_e(p) for p in rpt_parts))
                if rpt_lines: rpt_line = "<br>".join(rpt_lines)
            article_name = pos.get('article_name', '')
            if article_translations and language != "de":
                art_trans = article_translations.get(pos.get('article_id'), {})
                if art_trans.get('name'):
                    article_name = art_trans['name']
            variant_number = pos.get('variant_number', '')
            product_line = f"<strong>{_e(article_name)}</strong>"
            if variant_number: product_line += f" ({_e(variant_number)})"
            w, l = pos.get('width',''), pos.get('length','')
            dims = self._format_dimensions_full(pos, language)
            if not dims and (w or l):
                dims = f"{_e(w or '-')} x {_e(l or '-')} mm"
            material_line = self._format_material_line(pos, language, product_settings or {})
            print_line = self._format_print_line(pos, language, product_settings or {})
            template_compact = self._format_template_values_compact(pos, language)
            stf = self._format_staffed_prices(pos, language)
            positions_html += f"""<div style="margin-bottom:12px;padding:6px 8px;border-left:3px solid #f59e0b;">
<div style="color:#666;margin-bottom:2px;">Position {position_counter}</div>
{f'<div style="color:#888;font-size:0.9em;">{rpt_line}</div>' if rpt_line else ''}
<div style="margin:2px 0;">{product_line}</div>
{f'<div>{dims}</div>' if dims else ''}
{f'<div>{material_line}</div>' if material_line else ''}
{f'<div>{print_line}</div>' if print_line else ''}
{f'<div>{template_compact}</div>' if template_compact else ''}
{f'<div style="margin-top:4px;font-weight:500;">{stf}</div>' if stf else ''}
</div>"""
        return positions_html


# Singleton instance
email_service = EmailService()
