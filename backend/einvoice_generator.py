"""ZUGFeRD 2.0 BASIC (Factur-X 1.0) — E-Rechnung für den B2B-Verkehr.

Erzeugt ein **PDF/A-3b** mit eingebetteter ``factur-x.xml`` (UN/CEFACT CII,
EN 16931). Das PDF ist die Rechnung, die der Kunde liest; die XML ist die,
die seine Buchhaltung einliest — beide müssen auf den Cent übereinstimmen.

XRechnung (das B2G-Format) wurde am 2026-08-12 entfernt: der Betrieb stellt
ausschließlich B2B-Rechnungen.

Umgesetzt ohne Zusatzbibliothek: WeasyPrint 66 kann PDF/A-3b samt
``/AFRelationship`` und ``/AF``-Katalogeintrag selbst, und der XMP-Generator
ist über ``DocumentMetadata.generate_rdf_metadata`` austauschbar — dort hängen
wir das von Factur-X geforderte Extension-Schema an.
"""
from __future__ import annotations

import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

import weasyprint

from services.pdf_security import restricted_url_fetcher
from lxml import etree

from utils.pricing import PRICE_BASIS_QUANTITY, document_lines
from utils.tax import country_code, document_totals, resolve_tax_case

NS = {
    "rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "qdt": "urn:un:unece:uncefact:data:standard:QualifiedDataType:100",
    "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
    "udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100",
}

#: ZUGFeRD 2.x BASIC == Factur-X 1.0 BASIC
PROFILE_URN = "urn:factur-x.eu:1p0:basic"
CONFORMANCE_LEVEL = "BASIC"
FACTURX_FILENAME = "factur-x.xml"
FACTURX_NS = "urn:factur-x:pdfa:CrossIndustryDocument:invoice:1p0#"

# UNTDID 1001
TYPE_CODE_INVOICE = "380"
TYPE_CODE_CREDIT_NOTE = "381"
TYPE_CODE_CORRECTION = "384"

#: Stückzahl (UN/ECE Recommendation 20)
UNIT_PIECE = "H87"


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
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:len(fmt.replace("%f", "ffffff"))] if ".%f" in fmt else s[:len(fmt)], fmt).strftime("%Y%m%d")
        except (ValueError, TypeError):
            continue
    return datetime.now().strftime("%Y%m%d")


def _party_name(party: dict | None, fallback: str) -> str:
    """Firmenname vor Personenname.

    Das Kundenmodell führt die Firma unter ``company`` — die frühere Abfrage auf
    ``company_name`` traf nie zu und schrieb den Namen der Kontaktperson in die
    Rechnung.
    """
    party = party or {}
    billing = party.get("billing_address") or {}
    name = (
        party.get("company")
        or party.get("company_name")
        or billing.get("company")
        or party.get("name")
        or f"{party.get('first_name', '')} {party.get('last_name', '')}".strip()
    )
    return name or fallback


def _address_of(party: dict | None) -> dict:
    """Rechnungsanschrift eines Kunden/einer Firma, flach."""
    party = party or {}
    billing = party.get("billing_address") or {}
    return {
        "postal_code": party.get("postal_code") or billing.get("postal_code") or "",
        "street": party.get("street") or party.get("address") or billing.get("street") or "",
        "city": party.get("city") or billing.get("city") or "",
        "country": country_code(party.get("country_code") or party.get("country") or billing.get("country")),
    }


class EInvoiceGenerator:
    """ZUGFeRD 2.0 BASIC: CII-XML bauen und als PDF/A-3 ausliefern."""

    # ------------------------------------------------------------------ XML

    def build_xml(
        self,
        invoice: dict,
        company: dict | None = None,
        customer: dict | None = None,
        cliche_multipliers: dict | None = None,
        type_code: str | None = None,
    ) -> bytes:
        """Return pretty-printed EN 16931 CII XML as UTF-8 bytes."""
        company = company or {}
        customer = customer or invoice.get("customer_data") or {}

        items = invoice.get("items") or []
        lines = document_lines(items, cliche_multipliers)
        net_total, tax_total, gross_total, groups = document_totals(
            items, customer, cliche_multipliers
        )

        if type_code is None:
            if invoice.get("is_credit_note"):
                type_code = TYPE_CODE_CREDIT_NOTE
            elif invoice.get("is_storno"):
                type_code = TYPE_CODE_CORRECTION
            else:
                type_code = TYPE_CODE_INVOICE

        root = etree.Element(_q("rsm", "CrossIndustryInvoice"), nsmap=dict(NS))

        # 1. ExchangedDocumentContext
        ctx = _sub(root, "rsm", "ExchangedDocumentContext")
        gdl = _sub(ctx, "ram", "GuidelineSpecifiedDocumentContextParameter")
        _sub(gdl, "ram", "ID", PROFILE_URN)

        # 2. ExchangedDocument
        doc = _sub(root, "rsm", "ExchangedDocument")
        _sub(doc, "ram", "ID", invoice.get("invoice_number") or invoice.get("credit_note_number") or "")
        _sub(doc, "ram", "TypeCode", type_code)
        issue = _sub(doc, "ram", "IssueDateTime")
        _sub(issue, "udt", "DateTimeString",
             _date_yyyymmdd(invoice.get("invoice_date") or invoice.get("credit_date")), format="102")

        for note_text in self._document_notes(invoice, groups):
            note = _sub(doc, "ram", "IncludedNote")
            _sub(note, "ram", "Content", note_text[:500])

        # 3. SupplyChainTradeTransaction
        tx = _sub(root, "rsm", "SupplyChainTradeTransaction")

        # 3.a Positionen
        for idx, line in enumerate(lines, start=1):
            case = resolve_tax_case(line["tax_rate"], customer)
            li = _sub(tx, "ram", "IncludedSupplyChainTradeLineItem")

            adld = _sub(li, "ram", "AssociatedDocumentLineDocument")
            _sub(adld, "ram", "LineID", str(idx))

            prod = _sub(li, "ram", "SpecifiedTradeProduct")
            _sub(prod, "ram", "Name", line["name"])
            if line["description"]:
                _sub(prod, "ram", "Description", str(line["description"])[:500])

            # Preis je Preisbasis statt Stückpreis: 88,00 € je 1.000 Stück würde
            # als Stückpreis auf 0,09 € gerundet und die EN-16931-Rechenregel
            # „Positionsbetrag = Menge × Einzelpreis" reißen.
            lta = _sub(li, "ram", "SpecifiedLineTradeAgreement")
            npp = _sub(lta, "ram", "NetPriceProductTradePrice")
            _sub(npp, "ram", "ChargeAmount", _money(line["price"]))
            _sub(npp, "ram", "BasisQuantity", _qty(line["price_basis"]), unitCode=UNIT_PIECE)

            ltd = _sub(li, "ram", "SpecifiedLineTradeDelivery")
            _sub(ltd, "ram", "BilledQuantity", _qty(line["quantity"]), unitCode=UNIT_PIECE)

            lts = _sub(li, "ram", "SpecifiedLineTradeSettlement")
            tax = _sub(lts, "ram", "ApplicableTradeTax")
            _sub(tax, "ram", "TypeCode", "VAT")
            _sub(tax, "ram", "CategoryCode", case.category_code)
            _sub(tax, "ram", "RateApplicablePercent", _money(case.rate))
            summ = _sub(lts, "ram", "SpecifiedTradeSettlementLineMonetarySummation")
            _sub(summ, "ram", "LineTotalAmount", _money(line["net"]))

        # 3.b Verkäufer / Käufer
        ahta = _sub(tx, "ram", "ApplicableHeaderTradeAgreement")

        seller = _sub(ahta, "ram", "SellerTradeParty")
        _sub(seller, "ram", "Name", _party_name(company, "Lieferant"))
        s_addr_data = _address_of(company)
        s_addr = _sub(seller, "ram", "PostalTradeAddress")
        _sub(s_addr, "ram", "PostcodeCode", s_addr_data["postal_code"])
        _sub(s_addr, "ram", "LineOne", s_addr_data["street"])
        _sub(s_addr, "ram", "CityName", s_addr_data["city"])
        _sub(s_addr, "ram", "CountryID", s_addr_data["country"] or "DE")
        if company.get("vat_id"):
            reg_vat = _sub(seller, "ram", "SpecifiedTaxRegistration")
            _sub(reg_vat, "ram", "ID", str(company["vat_id"]), schemeID="VA")
        if company.get("tax_number"):
            reg_fc = _sub(seller, "ram", "SpecifiedTaxRegistration")
            _sub(reg_fc, "ram", "ID", str(company["tax_number"]), schemeID="FC")

        buyer = _sub(ahta, "ram", "BuyerTradeParty")
        _sub(buyer, "ram", "Name", _party_name(customer, "Kunde"))
        b_addr_data = _address_of(customer)
        b_addr = _sub(buyer, "ram", "PostalTradeAddress")
        _sub(b_addr, "ram", "PostcodeCode", b_addr_data["postal_code"])
        _sub(b_addr, "ram", "LineOne", b_addr_data["street"])
        _sub(b_addr, "ram", "CityName", b_addr_data["city"])
        _sub(b_addr, "ram", "CountryID", b_addr_data["country"] or "DE")
        buyer_vat = customer.get("vat_id") or invoice.get("customer_vat_id")
        if buyer_vat:
            reg = _sub(buyer, "ram", "SpecifiedTaxRegistration")
            _sub(reg, "ram", "ID", str(buyer_vat), schemeID="VA")

        order_ref = (
            invoice.get("buyer_reference")
            or invoice.get("order_reference")
            or invoice.get("order_number")
            or invoice.get("order_confirmation_number")
        )
        if order_ref:
            bor = _sub(ahta, "ram", "BuyerOrderReferencedDocument")
            _sub(bor, "ram", "IssuerAssignedID", str(order_ref))

        # 3.c Lieferung
        ahtd = _sub(tx, "ram", "ApplicableHeaderTradeDelivery")
        ev = _sub(ahtd, "ram", "ActualDeliverySupplyChainEvent")
        occ = _sub(ev, "ram", "OccurrenceDateTime")
        _sub(occ, "udt", "DateTimeString",
             _date_yyyymmdd(invoice.get("delivery_date") or invoice.get("invoice_date")), format="102")
        if invoice.get("delivery_note_number"):
            dn = _sub(ahtd, "ram", "DeliveryNoteReferencedDocument")
            _sub(dn, "ram", "IssuerAssignedID", str(invoice["delivery_note_number"]))

        # 3.d Abrechnung
        ahts = _sub(tx, "ram", "ApplicableHeaderTradeSettlement")
        _sub(ahts, "ram", "InvoiceCurrencyCode", invoice.get("currency") or "EUR")

        pm = _sub(ahts, "ram", "SpecifiedTradeSettlementPaymentMeans")
        _sub(pm, "ram", "TypeCode", "58")  # SEPA-Überweisung
        if company.get("iban"):
            payee = _sub(pm, "ram", "PayeePartyCreditorFinancialAccount")
            _sub(payee, "ram", "IBANID", str(company["iban"]))
            if company.get("bank_name"):
                _sub(payee, "ram", "AccountName", str(company["bank_name"]))
        if company.get("bic"):
            inst = _sub(pm, "ram", "PayeeSpecifiedCreditorFinancialInstitution")
            _sub(inst, "ram", "BICID", str(company["bic"]))

        # Eine Steuergruppe je Satz — Reihenfolge der Kindelemente ist vom
        # CII-Schema vorgegeben (ExemptionReason vor BasisAmount).
        for group in groups:
            block = _sub(ahts, "ram", "ApplicableTradeTax")
            _sub(block, "ram", "CalculatedAmount", _money(group.tax_amount))
            _sub(block, "ram", "TypeCode", "VAT")
            if group.case.exemption_reason:
                _sub(block, "ram", "ExemptionReason", group.case.exemption_reason)
            _sub(block, "ram", "BasisAmount", _money(group.basis))
            _sub(block, "ram", "CategoryCode", group.case.category_code)
            if group.case.exemption_reason_code:
                _sub(block, "ram", "ExemptionReasonCode", group.case.exemption_reason_code)
            _sub(block, "ram", "RateApplicablePercent", _money(group.case.rate))

        if invoice.get("due_date") or invoice.get("payment_terms"):
            spt = _sub(ahts, "ram", "SpecifiedTradePaymentTerms")
            _sub(spt, "ram", "Description", str(invoice.get("payment_terms") or "Zahlbar bis")[:500])
            if invoice.get("due_date"):
                due = _sub(spt, "ram", "DueDateDateTime")
                _sub(due, "udt", "DateTimeString", _date_yyyymmdd(invoice["due_date"]), format="102")

        ms = _sub(ahts, "ram", "SpecifiedTradeSettlementHeaderMonetarySummation")
        _sub(ms, "ram", "LineTotalAmount", _money(net_total))
        _sub(ms, "ram", "TaxBasisTotalAmount", _money(net_total))
        _sub(ms, "ram", "TaxTotalAmount", _money(tax_total), currencyID="EUR")
        _sub(ms, "ram", "GrandTotalAmount", _money(gross_total))
        _sub(ms, "ram", "DuePayableAmount", _money(gross_total))

        if invoice.get("storno_of_invoice_number"):
            ird = _sub(ahts, "ram", "InvoiceReferencedDocument")
            _sub(ird, "ram", "IssuerAssignedID", str(invoice["storno_of_invoice_number"]))
        elif invoice.get("original_invoice_number"):
            ird = _sub(ahts, "ram", "InvoiceReferencedDocument")
            _sub(ird, "ram", "IssuerAssignedID", str(invoice["original_invoice_number"]))

        return etree.tostring(root, xml_declaration=True, encoding="UTF-8", pretty_print=True)

    @staticmethod
    def _document_notes(invoice: dict, groups: list) -> list:
        """Freitexte des Belegs: eigene Notiz plus Begründung der Steuerbefreiung."""
        notes = []
        if invoice.get("notes"):
            notes.append(str(invoice["notes"]))
        for group in groups:
            if group.case.exemption_reason and group.case.exemption_reason not in notes:
                notes.append(group.case.exemption_reason)
        return notes

    # ----------------------------------------------------------------- PDF

    def build_zugferd_pdf_bytes(
        self,
        invoice: dict,
        html_content: str,
        company: dict | None = None,
        customer: dict | None = None,
        cliche_multipliers: dict | None = None,
        type_code: str | None = None,
    ) -> bytes:
        """PDF/A-3b mit eingebetteter ``factur-x.xml`` als Bytes."""
        xml_bytes = self.build_xml(
            invoice, company=company, customer=customer,
            cliche_multipliers=cliche_multipliers, type_code=type_code,
        )

        document = weasyprint.HTML(string=html_content, url_fetcher=restricted_url_fetcher).render()
        document.metadata.title = (
            f"Rechnung {invoice.get('invoice_number') or invoice.get('credit_note_number') or ''}".strip()
        )
        document.metadata.generator = "Business Central ERP"
        # XMP um das Factur-X-Extension-Schema erweitern (siehe _facturx_rdf).
        document.metadata.generate_rdf_metadata = _wrap_rdf_generator(
            document.metadata.generate_rdf_metadata
        )

        attachment = weasyprint.Attachment(
            string=xml_bytes,
            name=FACTURX_FILENAME,
            description="Factur-X/ZUGFeRD Rechnung",
            relationship="Data",
        )
        return document.write_pdf(
            pdf_variant="pdf/a-3b", attachments=[attachment], finisher=_dedupe_af_array,
        )

    def build_zugferd_pdf(
        self,
        invoice: dict,
        html_content: str,
        company: dict | None = None,
        customer: dict | None = None,
        cliche_multipliers: dict | None = None,
        type_code: str | None = None,
    ) -> str:
        """Wie ``build_zugferd_pdf_bytes``, legt die Datei aber ab und gibt den Pfad zurück."""
        out_dir = Path(tempfile.gettempdir()) / "einvoices"
        out_dir.mkdir(parents=True, exist_ok=True)
        number = str(
            invoice.get("invoice_number") or invoice.get("credit_note_number") or "rechnung"
        ).replace("/", "_")
        target = out_dir / f"ZUGFeRD_{number}.pdf"
        target.write_bytes(self.build_zugferd_pdf_bytes(
            invoice, html_content, company=company, customer=customer,
            cliche_multipliers=cliche_multipliers, type_code=type_code,
        ))
        return str(target)

    # ------------------------------------------------------------- Validate

    def validate(self, invoice: dict, company: dict | None = None, customer: dict | None = None) -> list:
        """Fehler, an denen der Empfänger die Rechnung zurückweisen würde."""
        errs: list[str] = []
        company = company or {}
        customer = customer or invoice.get("customer_data") or {}

        if not (invoice.get("invoice_number") or invoice.get("credit_note_number")):
            errs.append("Pflichtfeld fehlt: Rechnungsnummer")
        if not (invoice.get("invoice_date") or invoice.get("credit_date")):
            errs.append("Pflichtfeld fehlt: Rechnungsdatum")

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
            if it.get("total_price") is None and it.get("price_per_1000") is None:
                errs.append(f"Position {i}: Preis fehlt")

        # Ohne diese Angaben scheitert der Import beim Empfänger, nicht erst die Prüfung.
        if not (company.get("vat_id") or company.get("tax_number")):
            errs.append("Eigene USt-IdNr. oder Steuernummer fehlt (Einstellungen → Unternehmen)")
        if not company.get("iban"):
            errs.append("Eigene IBAN fehlt (Einstellungen → Unternehmen)")

        buyer = _address_of(customer)
        if not _party_name(customer, ""):
            errs.append("Name des Kunden fehlt")
        if not buyer["postal_code"] or not buyer["city"]:
            errs.append("Rechnungsanschrift des Kunden unvollständig (PLZ/Ort)")
        if not buyer["country"]:
            errs.append(
                "Land der Rechnungsanschrift fehlt oder ist unbekannt — "
                "ohne Ländercode lässt sich der Steuerfall nicht bestimmen"
            )
        return errs


# ---------------------------------------------------------------------------
# XMP: Factur-X-Extension-Schema
# ---------------------------------------------------------------------------

_FACTURX_RDF_FRAGMENT = f"""<rdf:RDF
    xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
    xmlns:fx="{FACTURX_NS}"
    xmlns:pdfaExtension="http://www.aiim.org/pdfa/ns/extension/"
    xmlns:pdfaSchema="http://www.aiim.org/pdfa/ns/schema#"
    xmlns:pdfaProperty="http://www.aiim.org/pdfa/ns/property#">
  <rdf:Description rdf:about="">
    <fx:DocumentType>INVOICE</fx:DocumentType>
    <fx:DocumentFileName>{FACTURX_FILENAME}</fx:DocumentFileName>
    <fx:Version>1.0</fx:Version>
    <fx:ConformanceLevel>{CONFORMANCE_LEVEL}</fx:ConformanceLevel>
  </rdf:Description>
  <rdf:Description rdf:about="">
    <pdfaExtension:schemas>
      <rdf:Bag>
        <rdf:li rdf:parseType="Resource">
          <pdfaSchema:schema>Factur-X PDFA Extension Schema</pdfaSchema:schema>
          <pdfaSchema:namespaceURI>{FACTURX_NS}</pdfaSchema:namespaceURI>
          <pdfaSchema:prefix>fx</pdfaSchema:prefix>
          <pdfaSchema:property>
            <rdf:Seq>
              <rdf:li rdf:parseType="Resource">
                <pdfaProperty:name>DocumentFileName</pdfaProperty:name>
                <pdfaProperty:valueType>Text</pdfaProperty:valueType>
                <pdfaProperty:category>external</pdfaProperty:category>
                <pdfaProperty:description>Name des eingebetteten XML-Dokuments</pdfaProperty:description>
              </rdf:li>
              <rdf:li rdf:parseType="Resource">
                <pdfaProperty:name>DocumentType</pdfaProperty:name>
                <pdfaProperty:valueType>Text</pdfaProperty:valueType>
                <pdfaProperty:category>external</pdfaProperty:category>
                <pdfaProperty:description>INVOICE</pdfaProperty:description>
              </rdf:li>
              <rdf:li rdf:parseType="Resource">
                <pdfaProperty:name>Version</pdfaProperty:name>
                <pdfaProperty:valueType>Text</pdfaProperty:valueType>
                <pdfaProperty:category>external</pdfaProperty:category>
                <pdfaProperty:description>Version des Factur-X-Standards</pdfaProperty:description>
              </rdf:li>
              <rdf:li rdf:parseType="Resource">
                <pdfaProperty:name>ConformanceLevel</pdfaProperty:name>
                <pdfaProperty:valueType>Text</pdfaProperty:valueType>
                <pdfaProperty:category>external</pdfaProperty:category>
                <pdfaProperty:description>Profil des eingebetteten XML-Dokuments</pdfaProperty:description>
              </rdf:li>
            </rdf:Seq>
          </pdfaSchema:property>
        </rdf:li>
      </rdf:Bag>
    </pdfaExtension:schemas>
  </rdf:Description>
</rdf:RDF>"""


def _dedupe_af_array(document, pdf):
    """Doppelte Einträge aus ``/AF`` entfernen.

    WeasyPrints PDF/A-Variante sammelt die Anhänge zweimal ein — einmal über den
    ``EmbeddedFiles``-Namensbaum und einmal über die ``/Filespec``-Objekte —, so
    dass jede Datei zweimal im ``/AF``-Array des Katalogs steht. Redundant, aber
    an einem Dokument mit Rechnungscharakter will man keine Merkwürdigkeiten,
    über die ein Prüfprogramm stolpern kann. Der Finisher läuft nach der
    Variante (``weasyprint/document.py``), greift also am fertigen Array.
    """
    entries = pdf.catalog.get("AF")
    if not entries:
        return
    seen = []
    for entry in entries:
        if entry not in seen:
            seen.append(entry)
    if len(seen) != len(entries):
        del entries[:]
        entries.extend(seen)


def _wrap_rdf_generator(default_generator):
    """WeasyPrints XMP-Generator um die Factur-X-Angaben erweitern.

    ``DocumentMetadata`` nimmt den Generator als austauschbares Attribut
    entgegen (``weasyprint/document.py``); er wird mit
    ``(metadata, variant, version, conformance)`` aufgerufen und liefert die
    Bytes des ``rdf:RDF``-Elements. Ohne ``fx:``-Block und das dazugehörige
    Extension-Schema erkennen strenge Empfänger die Datei nicht als
    E-Rechnung — und PDF/A verlangt für fremde Namensräume ohnehin die
    Schema-Deklaration.
    """
    def generate(metadata, variant, version, conformance):
        base = etree.fromstring(default_generator(metadata, variant, version, conformance))
        fragment = etree.fromstring(_FACTURX_RDF_FRAGMENT.encode("utf-8"))
        for child in fragment:
            base.append(child)
        return etree.tostring(base, xml_declaration=True, encoding="utf-8")

    return generate


def create_einvoice_generator() -> EInvoiceGenerator:
    return EInvoiceGenerator()
