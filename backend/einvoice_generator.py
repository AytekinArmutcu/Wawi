"""
E-Invoice Generator for German / European Standards.

Produces:
- XRechnung 3.0 (EN 16931 pure XML, CIUS-DE) for B2G
- ZUGFeRD 2.0 BASIC (PDF/A-3 with embedded UN/CEFACT CII XML) for B2B

The generated XML is Cross Industry Invoice (UN/CEFACT D16B) which is the
shared syntax for both XRechnung (CIUS) and ZUGFeRD. Only the
`GuidelineSpecifiedDocumentContextParameter/ID` differs between the two.
"""
from __future__ import annotations

import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from lxml import etree
from PyPDF2 import PdfReader, PdfWriter
import weasyprint

NS = {
    "rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "qdt": "urn:un:unece:uncefact:data:standard:QualifiedDataType:100",
    "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
    "udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100",
}

# Profile URIs — switch via `profile` parameter
PROFILE_URN = {
    # ZUGFeRD 2.0 BASIC (Factur-X 1.0 BASIC) — B2B
    "zugferd": "urn:factur-x.eu:1p0:basic",
    # XRechnung 3.0 CIUS — B2G
    "xrechnung": "urn:cen.eu:en16931:2017#compliant#urn:xoev-de:kosit:standard:xrechnung_3.0",
}


def _q(prefix: str, tag: str) -> str:
    """Qualified XML tag, e.g. `_q('ram', 'ID')` → `{...}ID`."""
    return f"{{{NS[prefix]}}}{tag}"


def _sub(parent, prefix: str, tag: str, text: str | None = None, **attrib):
    el = etree.SubElement(parent, _q(prefix, tag), attrib=attrib)
    if text is not None:
        el.text = str(text)
    return el


def _money(value: Any) -> str:
    """Format a monetary amount with 2 decimals, treating None/missing as 0."""
    try:
        return f"{float(value or 0):.2f}"
    except (TypeError, ValueError):
        return "0.00"


def _qty(value: Any) -> str:
    try:
        return f"{float(value or 0):.4f}"
    except (TypeError, ValueError):
        return "0.0000"


def _date_yyyymmdd(value: Any) -> str:
    """Parse an ISO date / datetime or return today's yyyymmdd."""
    if not value:
        return datetime.now().strftime("%Y%m%d")
    if isinstance(value, datetime):
        return value.strftime("%Y%m%d")
    s = str(value)
    # ISO-8601 variants
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:len(fmt.replace("%f", "ffffff"))] if ".%f" in fmt else s[:len(fmt)], fmt).strftime("%Y%m%d")
        except (ValueError, TypeError):
            continue
    return datetime.now().strftime("%Y%m%d")


def _line_net(item: dict) -> float:
    """Preferred: `total_price`. Else derived from quantity × price_per_1000 / 1000."""
    if item.get("total_price") is not None:
        try:
            return float(item["total_price"])
        except (TypeError, ValueError):
            pass
    qty = float(item.get("quantity") or 0)
    ppk = float(item.get("price_per_1000") or item.get("unit_price") or 0)
    # If the caller passed a flat `unit_price` (1 unit pricing) respect it
    if item.get("unit_price") is not None and item.get("price_per_1000") is None:
        return qty * float(item["unit_price"])
    return qty * ppk / 1000.0


def _line_unit_price(item: dict) -> float:
    """Unit price per single piece (not per 1000)."""
    if item.get("unit_price") is not None:
        try:
            return float(item["unit_price"])
        except (TypeError, ValueError):
            pass
    ppk = float(item.get("price_per_1000") or 0)
    return ppk / 1000.0


class EInvoiceGenerator:
    """Generate EN 16931 compliant XML (XRechnung / ZUGFeRD Basic) and
    optionally embed it into a PDF/A-3 file for ZUGFeRD delivery."""

    # ------------------------------------------------------------------ XML

    def build_xml(
        self,
        invoice: dict,
        company: dict | None = None,
        customer: dict | None = None,
        profile: str = "zugferd",
    ) -> bytes:
        """Return pretty-printed EN 16931 CII XML as UTF-8 bytes."""
        company = company or {}
        customer = customer or invoice.get("customer_data") or {}

        # Header totals (fall back to summing the line items)
        items = invoice.get("items") or []
        net_total = float(invoice.get("net_total") or invoice.get("subtotal") or 0.0)
        if not net_total:
            net_total = sum(_line_net(i) for i in items)
        tax_total = float(invoice.get("tax_total") or invoice.get("tax_amount") or 0.0)
        if not tax_total:
            tax_total = sum(_line_net(i) * float(i.get("tax_rate") or 19) / 100 for i in items)
        gross_total = float(invoice.get("gross_total") or invoice.get("total") or (net_total + tax_total))

        # Use a single tax rate for the header summary (first item's rate or 19)
        header_tax_rate = float((items[0].get("tax_rate") if items else None) or 19)

        # Root
        nsmap = {k: v for k, v in NS.items()}
        root = etree.Element(_q("rsm", "CrossIndustryInvoice"), nsmap=nsmap)

        # 1. ExchangedDocumentContext
        ctx = _sub(root, "rsm", "ExchangedDocumentContext")
        bp = _sub(ctx, "ram", "BusinessProcessSpecifiedDocumentContextParameter")
        _sub(bp, "ram", "ID", "urn:fdc:peppol.eu:2017:poacc:billing:01:1.0")
        gdl = _sub(ctx, "ram", "GuidelineSpecifiedDocumentContextParameter")
        _sub(gdl, "ram", "ID", PROFILE_URN.get(profile, PROFILE_URN["zugferd"]))

        # 2. ExchangedDocument
        doc = _sub(root, "rsm", "ExchangedDocument")
        _sub(doc, "ram", "ID", invoice.get("invoice_number", ""))
        type_code = "381" if invoice.get("is_storno") or invoice.get("is_credit_note") else "380"
        _sub(doc, "ram", "TypeCode", type_code)
        issue = _sub(doc, "ram", "IssueDateTime")
        _sub(issue, "udt", "DateTimeString", _date_yyyymmdd(invoice.get("invoice_date")), format="102")

        if invoice.get("notes"):
            note = _sub(doc, "ram", "IncludedNote")
            _sub(note, "ram", "Content", str(invoice["notes"])[:500])

        # 3. SupplyChainTradeTransaction
        tx = _sub(root, "rsm", "SupplyChainTradeTransaction")

        # 3.a Line items
        for idx, item in enumerate(items, start=1):
            li = _sub(tx, "ram", "IncludedSupplyChainTradeLineItem")

            adld = _sub(li, "ram", "AssociatedDocumentLineDocument")
            _sub(adld, "ram", "LineID", str(idx))

            prod = _sub(li, "ram", "SpecifiedTradeProduct")
            name = item.get("article_name") or item.get("description") or item.get("name") or f"Position {idx}"
            _sub(prod, "ram", "Name", str(name)[:250])
            if item.get("description") and item.get("article_name") and item["description"] != item["article_name"]:
                _sub(prod, "ram", "Description", str(item["description"])[:500])

            # Line Trade Agreement – unit price
            lta = _sub(li, "ram", "SpecifiedLineTradeAgreement")
            npp = _sub(lta, "ram", "NetPriceProductTradePrice")
            _sub(npp, "ram", "ChargeAmount", _money(_line_unit_price(item)))

            # Line Trade Delivery – billed quantity (unitCode H87 = piece)
            ltd = _sub(li, "ram", "SpecifiedLineTradeDelivery")
            _sub(ltd, "ram", "BilledQuantity", _qty(item.get("quantity") or 1), unitCode="H87")

            # Line Trade Settlement – tax + line total
            lts = _sub(li, "ram", "SpecifiedLineTradeSettlement")
            tax = _sub(lts, "ram", "ApplicableTradeTax")
            _sub(tax, "ram", "TypeCode", "VAT")
            _sub(tax, "ram", "CategoryCode", "S")
            _sub(tax, "ram", "RateApplicablePercent", _money(item.get("tax_rate") or header_tax_rate))
            summ = _sub(lts, "ram", "SpecifiedTradeSettlementLineMonetarySummation")
            _sub(summ, "ram", "LineTotalAmount", _money(_line_net(item)))

        # 3.b Applicable Header Trade Agreement (seller/buyer)
        ahta = _sub(tx, "ram", "ApplicableHeaderTradeAgreement")

        seller = _sub(ahta, "ram", "SellerTradeParty")
        _sub(seller, "ram", "Name", company.get("company_name") or company.get("name") or "Lieferant")
        s_addr = _sub(seller, "ram", "PostalTradeAddress")
        _sub(s_addr, "ram", "PostcodeCode", str(company.get("postal_code") or ""))
        _sub(s_addr, "ram", "LineOne", str(company.get("street") or company.get("address") or ""))
        _sub(s_addr, "ram", "CityName", str(company.get("city") or ""))
        _sub(s_addr, "ram", "CountryID", (company.get("country_code") or _country_to_iso(company.get("country"))) or "DE")
        if company.get("vat_id"):
            reg_vat = _sub(seller, "ram", "SpecifiedTaxRegistration")
            _sub(reg_vat, "ram", "ID", str(company["vat_id"]), schemeID="VA")
        if company.get("tax_number"):
            reg_fc = _sub(seller, "ram", "SpecifiedTaxRegistration")
            _sub(reg_fc, "ram", "ID", str(company["tax_number"]), schemeID="FC")

        buyer = _sub(ahta, "ram", "BuyerTradeParty")
        buyer_name = (
            customer.get("company_name")
            or f"{customer.get('first_name', '')} {customer.get('last_name', '')}".strip()
            or "Kunde"
        )
        _sub(buyer, "ram", "Name", buyer_name)
        billing = customer.get("billing_address") or {}
        b_addr = _sub(buyer, "ram", "PostalTradeAddress")
        _sub(b_addr, "ram", "PostcodeCode", str(customer.get("postal_code") or billing.get("postal_code") or ""))
        _sub(b_addr, "ram", "LineOne", str(customer.get("address") or customer.get("street") or billing.get("street") or ""))
        _sub(b_addr, "ram", "CityName", str(customer.get("city") or billing.get("city") or ""))
        _sub(b_addr, "ram", "CountryID", (customer.get("country_code") or _country_to_iso(customer.get("country") or billing.get("country"))) or "DE")
        if customer.get("vat_id"):
            reg = _sub(buyer, "ram", "SpecifiedTaxRegistration")
            _sub(reg, "ram", "ID", str(customer["vat_id"]), schemeID="VA")

        # Link to purchase order / buyer reference if known
        if invoice.get("buyer_reference") or invoice.get("order_reference"):
            ref = invoice.get("buyer_reference") or invoice.get("order_reference")
            bor = _sub(ahta, "ram", "BuyerOrderReferencedDocument")
            _sub(bor, "ram", "IssuerAssignedID", str(ref))

        # 3.c Applicable Header Trade Delivery
        ahtd = _sub(tx, "ram", "ApplicableHeaderTradeDelivery")
        ev = _sub(ahtd, "ram", "ActualDeliverySupplyChainEvent")
        occ = _sub(ev, "ram", "OccurrenceDateTime")
        _sub(occ, "udt", "DateTimeString", _date_yyyymmdd(invoice.get("delivery_date") or invoice.get("invoice_date")), format="102")

        # 3.d Applicable Header Trade Settlement
        ahts = _sub(tx, "ram", "ApplicableHeaderTradeSettlement")
        _sub(ahts, "ram", "InvoiceCurrencyCode", invoice.get("currency") or "EUR")

        # Payment means (58 = SEPA Credit Transfer)
        pm = _sub(ahts, "ram", "SpecifiedTradeSettlementPaymentMeans")
        _sub(pm, "ram", "TypeCode", "58")
        if company.get("iban"):
            payee = _sub(pm, "ram", "PayeePartyCreditorFinancialAccount")
            _sub(payee, "ram", "IBANID", str(company["iban"]))
            if company.get("bank_name"):
                _sub(payee, "ram", "AccountName", str(company["bank_name"]))
        if company.get("bic"):
            inst = _sub(pm, "ram", "PayeeSpecifiedCreditorFinancialInstitution")
            _sub(inst, "ram", "BICID", str(company["bic"]))

        # Tax summary (one summary per rate; simplified to single standard rate for now)
        tax_summary = _sub(ahts, "ram", "ApplicableTradeTax")
        _sub(tax_summary, "ram", "CalculatedAmount", _money(tax_total))
        _sub(tax_summary, "ram", "TypeCode", "VAT")
        _sub(tax_summary, "ram", "BasisAmount", _money(net_total))
        _sub(tax_summary, "ram", "CategoryCode", "S")
        _sub(tax_summary, "ram", "RateApplicablePercent", _money(header_tax_rate))

        # Payment terms
        if invoice.get("due_date") or invoice.get("payment_terms"):
            spt = _sub(ahts, "ram", "SpecifiedTradePaymentTerms")
            desc = invoice.get("payment_terms") or "Zahlbar bis"
            _sub(spt, "ram", "Description", str(desc)[:500])
            if invoice.get("due_date"):
                due = _sub(spt, "ram", "DueDateDateTime")
                _sub(due, "udt", "DateTimeString", _date_yyyymmdd(invoice["due_date"]), format="102")

        # Monetary summation (order matters!)
        ms = _sub(ahts, "ram", "SpecifiedTradeSettlementHeaderMonetarySummation")
        _sub(ms, "ram", "LineTotalAmount", _money(net_total))
        _sub(ms, "ram", "TaxBasisTotalAmount", _money(net_total))
        _sub(ms, "ram", "TaxTotalAmount", _money(tax_total), currencyID="EUR")
        _sub(ms, "ram", "GrandTotalAmount", _money(gross_total))
        _sub(ms, "ram", "DuePayableAmount", _money(gross_total))

        return etree.tostring(root, xml_declaration=True, encoding="UTF-8", pretty_print=True)

    # ----------------------------------------------------------------- PDF

    def build_zugferd_pdf(
        self,
        invoice: dict,
        html_content: str,
        company: dict | None = None,
        customer: dict | None = None,
    ) -> str:
        """Produce a ZUGFeRD 2.0 Basic PDF with embedded factur-x.xml.

        Returns the on-disk path of the generated PDF.
        """
        out_dir = Path("/tmp/einvoices")
        out_dir.mkdir(exist_ok=True)
        inv_no = str(invoice.get("invoice_number") or "invoice").replace("/", "_")
        base_pdf_path = out_dir / f"base_{inv_no}.pdf"
        final_pdf_path = out_dir / f"zugferd_{inv_no}.pdf"

        # Render base PDF from HTML (weasyprint handles UTF-8 correctly)
        weasyprint.HTML(string=html_content).write_pdf(str(base_pdf_path))

        # Build the factur-x XML payload
        xml_bytes = self.build_xml(invoice, company=company, customer=customer, profile="zugferd")

        # Embed the XML as PDF attachment named `factur-x.xml` (mandatory name for ZUGFeRD 2.0)
        with open(base_pdf_path, "rb") as base_file:
            reader = PdfReader(base_file)
            writer = PdfWriter()
            for page in reader.pages:
                writer.add_page(page)
            writer.add_attachment("factur-x.xml", xml_bytes)
            writer.add_metadata({
                "/Title": f"ZUGFeRD Rechnung {invoice.get('invoice_number', '')}",
                "/Creator": "Business Central ERP",
                "/Producer": "Business Central ERP – ZUGFeRD 2.0 Basic",
                "/Subject": "ZUGFeRD 2.0 Basic electronic invoice (Factur-X)",
            })
            with open(final_pdf_path, "wb") as f:
                writer.write(f)

        try:
            if base_pdf_path.exists():
                os.unlink(base_pdf_path)
        except OSError:
            pass

        return str(final_pdf_path)

    # ------------------------------------------------------------- Validate

    def validate(self, invoice: dict) -> list[str]:
        """Return a list of human-readable validation errors for EN 16931 compliance."""
        errs: list[str] = []
        for fld in ("invoice_number", "invoice_date"):
            if not invoice.get(fld):
                errs.append(f"Pflichtfeld fehlt: {fld}")
        items = invoice.get("items") or []
        if not items:
            errs.append("Rechnung muss mindestens eine Position enthalten")
        for i, it in enumerate(items, 1):
            if not (it.get("article_name") or it.get("description") or it.get("name")):
                errs.append(f"Position {i}: Bezeichnung fehlt")
            qty = it.get("quantity")
            try:
                if qty is None or float(qty) <= 0:
                    errs.append(f"Position {i}: Ungültige Menge")
            except (TypeError, ValueError):
                errs.append(f"Position {i}: Ungültige Menge")
            if it.get("total_price") is None and it.get("unit_price") is None and it.get("price_per_1000") is None:
                errs.append(f"Position {i}: Preis fehlt (total_price / unit_price / price_per_1000)")
        return errs


def _country_to_iso(name: str | None) -> str | None:
    if not name:
        return None
    m = {
        "deutschland": "DE", "germany": "DE", "de": "DE",
        "österreich": "AT", "austria": "AT", "at": "AT",
        "schweiz": "CH", "switzerland": "CH", "ch": "CH",
        "niederlande": "NL", "netherlands": "NL", "nl": "NL",
        "belgien": "BE", "belgium": "BE", "be": "BE",
        "frankreich": "FR", "france": "FR", "fr": "FR",
        "dänemark": "DK", "denmark": "DK", "dk": "DK",
    }
    return m.get(name.strip().lower())


def create_einvoice_generator() -> EInvoiceGenerator:
    return EInvoiceGenerator()
