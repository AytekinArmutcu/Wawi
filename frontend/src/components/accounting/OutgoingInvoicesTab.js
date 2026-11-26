import React, { useState, useEffect, useCallback } from 'react';
import { Plus, Edit, Trash2, FileText, Download, Send, CheckCircle, ClipboardList, Ban, CreditCard, Wallet, MoreVertical, History, AlertTriangle } from 'lucide-react';
import { DropdownMenu, DropdownMenuTrigger, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuLabel } from '../ui/dropdown-menu';
import InvoiceFormModal, { calculateItemTotal, calculateInvoiceTotal } from './modals/InvoiceFormModal';
import PaymentModal from './modals/PaymentModal';
import PaymentHistoryModal from './modals/PaymentHistoryModal';
import VorkasseModal from './modals/VorkasseModal';
import CreditNoteModal from './modals/CreditNoteModal';
import { gutschriftNutzlast, gutschriftPosition } from './modals/gutschriftPositionen';
import EmailModal from './modals/EmailModal';
import FinalInvoiceModal from './modals/FinalInvoiceModal';
import { DeliveryNoteSelectionModal, OrderConfirmationSelectionModal } from './modals/SourceSelectionModals';

import { useConfirm } from '../../hooks/useConfirm';
import { openPdfInNewTab } from '../../utils/downloadFile';
import { useTableSort, SortableTh } from '../shared/useTableSort';
import JahrFilter from '../shared/JahrFilter';
import { statusKlasse, statusLabel } from '../shared/belegStatus';
import { ladeKunde } from '../../utils/kundenAuswahl';
import { ladefehler } from '../../utils/ladefehler';
// Der Server liefert `gross_total` inklusive Klischeekosten und mit dem
// tatsächlichen Steuerfall (steuerfreie Ausfuhr/EU). Die Clientformel in
// InvoiceFormModal kennt beides nicht und dient nur noch dem Formular.
const grossOf = (invoice) =>
  Number.isFinite(invoice?.gross_total)
    ? invoice.gross_total
    : calculateInvoiceTotal(invoice?.items || []).grossTotal;

const EMPTY_ITEM = {
  article_id: '', article_name: '', article_number: '', description: '',
  quantity: 0, price_per_1000: 0, total_price: 0, tax_rate: 19.0,
  cliche_costs: 0,
};

/**
 * Was eine Rechnungsposition aus dem Vorgang mitbringt.
 *
 * Als **eine** Liste, weil hier bis 2026-09-18 drei handgeschriebene
 * Feldlisten nebeneinander standen und alle drei `cliche_costs` vergaßen. Die
 * Klischeekosten sind Teil des Nettobetrags (CLAUDE.md §5.4) und stehen auf dem
 * PDF als eigene Zeile — die Rechnung war damit still um genau diesen Betrag
 * niedriger als die Auftragsbestätigung, aus der sie entstand. `color_count`
 * muss mit: ohne die Farbanzahl lässt sich der Klischee-Faktor nicht auflösen.
 *
 * Dieselbe Liste baut die Positionen der Gutschrift aus der Rechnung
 * (`gutschriftPosition`). `customer_article_number` steht nicht auf dem
 * Rechnungs-PDF, die Gutschrift liest sie von hier (CLAUDE.md §5.6d).
 * `quote_position_number` ist die Angebots-Positionsnummer der AB-Position:
 * darüber findet das Storno-PDF die Bestellmenge (CLAUDE.md §5.6e).
 */
const POSITIONSFELDER = [
  'article_id', 'article_name', 'article_number', 'description',
  'quantity', 'price_per_1000', 'total_price', 'tax_rate',
  'cliche_costs', 'color_count',
  'width', 'length', 'weight_per_1000', 'material', 'material_thickness',
  'material_look', 'compound_materials', 'print_sides', 'print_motif',
  'bottom_width', 'bottom_fold', 'header_size', 'side_pocket', 'folds', 'flap',
  'template_id', 'template_version', 'template_values',
  'customer_article_number', 'quote_position_number',
];

/** Eine Position aus dem Vorgang in das Rechnungsformular übernehmen. */
const positionAusVorgang = (quelle) => {
  const ziel = { ...EMPTY_ITEM };
  POSITIONSFELDER.forEach((feld) => {
    const wert = quelle?.[feld];
    if (wert !== undefined && wert !== null && wert !== '') ziel[feld] = wert;
  });
  // Der Server sagt, zu welcher Position er keinen Preis gefunden hat. Das
  // Feld geht beim Speichern mit und wird serverseitig ignoriert.
  ziel.price_missing = !!quelle?.price_missing;
  return ziel;
};

/**
 * Woran eine Rechnung im Vorgang haengt.
 *
 * Ohne diese Felder ist sie ein Beleg ohne Vorgeschichte: der Laufzettel wird
 * ueber `sales_quote_id` gefunden (CLAUDE.md §5.13) und erscheint sonst nicht,
 * und die Suche der Uebersicht greift auf `customer_name` zu. Der Server nahm
 * sie bis 2026-09-18 im Schema an und warf sie weg; das Formular schickte sie
 * ohnehin nie mit.
 */
const VORGANGSBEZUG = [
  'order_confirmation_id', 'order_confirmation_number',
  'sales_quote_id', 'quote_number', 'order_number',
  'customer_name', 'freight_id',
];

const LEERER_VORGANGSBEZUG = Object.fromEntries(VORGANGSBEZUG.map((f) => [f, '']));

/** Den Vorgangsbezug aus einer Quelle uebernehmen (Vorbelegung oder Beleg). */
const vorgangsbezug = (quelle) => Object.fromEntries(
  VORGANGSBEZUG.map((f) => [f, quelle?.[f] || '']),
);

const EMPTY_FORM = {
  invoice_type: 'outgoing',
  customer_id: '', supplier_id: '',
  payment_terms: 'net_30',
  items: [{ ...EMPTY_ITEM }],
  notes: '', internal_reference: '',
  delivery_note_number: '', ordered_by: '', ordered_date: '',
  customer_vat_id: '', delivery_terms: '', payment_method_text: '',
  delivery_address_name: '', delivery_address_street: '',
  delivery_address_city: '', delivery_address_country: '',
  foil_weight: '',
  // Die Fracht wird berechnet (CLAUDE.md §5.6b) — sie ist ein Belegfeld, keine
  // Position, und läuft über `transport_lines` in Summe, PDF und ZUGFeRD-XML.
  transport_costs: '', transport_provider: '',
  // Der Vorgangsbezug. Er steht hier, damit er auch beim Bearbeiten erhalten
  // bleibt — ein Feld, das nur die Vorbelegung setzt, geht beim ersten
  // Speichern wieder verloren.
  ...LEERER_VORGANGSBEZUG,
};

// Wort und Farbe aus `shared/belegStatus.js` - vorher war hier ein Entwurf
// blau und „Versendet" gelb, überall sonst grau und blau.
const statusOptions = ['draft', 'sent', 'paid', 'overdue', 'cancelled', 'storniert']
  .map((value) => ({ value, label: statusLabel(value), color: statusKlasse(value) }));

/** Kundensprache -> Sprache der Rechnungs-Mail, wie im Angebotsdialog. */
const MAILSPRACHE = {
  'Türkisch': 'tr', 'Englisch': 'en', 'Deutsch': 'de', 'Turkish': 'tr', 'English': 'en',
  'German': 'de', de: 'de', en: 'en', tr: 'tr',
};

const OutgoingInvoicesTab = ({ apiClient, toast, customers, suppliers, productSettings, deliveryNotes, orderConfirmations }) => {
  const [invoices, setInvoices] = useState([]);
  const confirm = useConfirm();
  const [formData, setFormData] = useState({ ...EMPTY_FORM });
  const [editingInvoice, setEditingInvoice] = useState(null);
  const [showModal, setShowModal] = useState(false);
  const [showFromDeliveryNote, setShowFromDeliveryNote] = useState(false);
  const [showFromOrderConfirmation, setShowFromOrderConfirmation] = useState(false);
  const [showEmailModal, setShowEmailModal] = useState(false);
  const [emailInvoice, setEmailInvoice] = useState(null);
  const [emailForm, setEmailForm] = useState({ recipient_email: '', subject: '', message: '', language: 'de' });
  const [showCreditNoteModal, setShowCreditNoteModal] = useState(false);
  const [selectedInvoiceForCredit, setSelectedInvoiceForCredit] = useState(null);
  const [creditNoteData, setCreditNoteData] = useState({
    original_invoice_id: '', reason: 'cancellation',
    items: [{ article_name: '', description: '', quantity: 1, price_per_1000: 0, total_price: 0, tax_rate: 19.0 }],
    reason_description: '', notes: '',
  });
  const [showPaymentModal, setShowPaymentModal] = useState(false);
  const [paymentInvoice, setPaymentInvoice] = useState(null);
  const [paymentInfo, setPaymentInfo] = useState(null);
  const [paymentForm, setPaymentForm] = useState({
    amount: '', skonto_applied: false, date: '', notes: '', credit_note_ids: [], is_full_payment: true,
  });
  const [showVorkasseModal, setShowVorkasseModal] = useState(false);
  const [vorkasseInvoice, setVorkasseInvoice] = useState(null);
  const [vorkasseForm, setVorkasseForm] = useState({ amount: '', date: '' });
  const [showPaymentHistory, setShowPaymentHistory] = useState(false);
  const [paymentHistoryInvoice, setPaymentHistoryInvoice] = useState(null);
  const [showFinalInvoiceModal, setShowFinalInvoiceModal] = useState(false);
  const [finalInvoiceSource, setFinalInvoiceSource] = useState(null);

  // Der Jahresfilter geht an den **Server** (AUDIT.md #41). Ohne ihn kämen
  // nur die 2.000 neuesten Rechnungen an, und die Suche in dieser Tabelle
  // fände einen älteren Beleg nie — er ist gar nicht geladen.
  const [jahr, setJahr] = useState(0);

  const fetchInvoices = useCallback(async () => {
    try {
      const res = await apiClient.get('/invoices', { params: jahr ? { jahr } : {} });
      setInvoices((res.data || []).filter(i => i.invoice_type === 'outgoing'));
      // Belege, die der Server nicht lesen konnte, fehlen in dieser Liste —
      // sie sind aber **da**. Genau so verschwanden am 2026-09-18 zwei
      // automatisch erzeugte Rechnungen, und es sah aus, als wäre beim
      // Warenausgang gar keine entstanden. Eine Lücke, die niemand sieht, ist
      // schlimmer als eine, die gemeldet wird.
      const unlesbar = res.headers?.['x-unreadable-count'];
      if (unlesbar && Number(unlesbar) > 0) {
        toast({
          title: `${unlesbar} Rechnung(en) nicht darstellbar`,
          description: `${res.headers['x-unreadable'] || ''} — angelegt, aber nicht lesbar. Bitte melden.`,
          variant: 'destructive',
        });
      }
    } catch (e) { console.error('Fehler beim Laden der Rechnungen:', e); }
  }, [apiClient, jahr, toast]);

  useEffect(() => {
    fetchInvoices();
  }, [fetchInvoices, apiClient]);

  // Der Name kommt vom Server: gespeichert am Beleg, sonst aus dem Stamm
  // (`helpers/kunden.mit_kundennamen`, seit 2026-11-24). Vorher aus der
  // Kundenliste, mit `company_name`, das es am Kunden nicht gibt.
  const getCustomerName = (i) => i.customer_name || 'Unbekannt';

  const getStatusBadge = (status) => statusOptions.find(s => s.value === status) || { label: statusLabel(status), color: statusKlasse(status) };

  // Sortiert wird der **angezeigte** Wert — beim Kunden also sein Name, nicht
  // die ID. Datumsfelder als ISO-String, das sortiert korrekt.
  const sort = useTableSort(invoices, {
    invoice_number: (i) => i.invoice_number,
    customer: (i) => getCustomerName(i),
    invoice_date: (i) => i.invoice_date,
    due_date: (i) => i.due_date,
    amount: (i) => grossOf(i),
    status: (i) => getStatusBadge(i.status).label,
  }, 'invoice_date', 'desc');

  // ---- Form Handlers ----
  const resetForm = () => { setFormData({ ...EMPTY_FORM }); setEditingInvoice(null); setShowModal(false); };

  // Der Server lehnt gebuchte Belege jetzt mit 409 ab (AUDIT.md #13). Ohne
  // diese Meldung passierte auf einen Klick sichtbar gar nichts.
  const zeigeFehler = (e, fallback) => {
    console.error(fallback, e);
    toast({ title: 'Nicht möglich', description: e?.response?.data?.detail || fallback,
            variant: 'destructive' });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    try {
      // Ein leeres Zahlenfeld ist `''` — der Server erwartet dort eine Zahl
      // oder nichts, und `''` liesse die Anlage mit 422 scheitern.
      // Der Hinweis zur Fracht ist nur Anzeige, kein Rechnungsfeld.
      const { fracht_bereits_berechnet: _hinweis, ...formularfelder } = formData;
      const nutzlast = {
        ...formularfelder,
        transport_costs: formData.transport_costs === '' || formData.transport_costs === null
          ? null : Number(formData.transport_costs),
        transport_provider: formData.transport_provider || null,
        // Ein leeres „Bestellt am“ ist kein Datum.
        ordered_date: formData.ordered_date || null,
      };
      if (editingInvoice) await apiClient.put(`/invoices/${editingInvoice.id}`, nutzlast);
      else await apiClient.post('/invoices', nutzlast);
      fetchInvoices(); resetForm();
    } catch (e) { zeigeFehler(e, 'Fehler beim Speichern'); }
  };

  const handleEdit = (invoice) => {
    setFormData({
      invoice_type: invoice.invoice_type,
      customer_id: invoice.customer_id || '', supplier_id: invoice.supplier_id || '',
      payment_terms: invoice.payment_terms,
      items: invoice.items.map(item => ({
        article_id: item.article_id || '', article_name: item.article_name || '', article_number: item.article_number || '',
        description: item.description || '', quantity: item.quantity || 0, price_per_1000: item.price_per_1000 || 0,
        total_price: item.total_price || 0, tax_rate: item.tax_rate || 19.0,
        // Ohne diese beiden verlor jedes Speichern einer bearbeiteten Rechnung
        // die Klischeekosten — derselbe Verlust wie bei der Vorbelegung.
        cliche_costs: item.cliche_costs || 0,
        width: item.width || '', length: item.length || '', weight_per_1000: item.weight_per_1000 || '',
        material: item.material || '', material_thickness: item.material_thickness || '',
        print_sides: item.print_sides || '', color_count: item.color_count || '',
        // Sonst verlöre das Speichern sie, und die Gutschrift fände sie nicht.
        customer_article_number: item.customer_article_number || null,
        // Ebenso die Angebots-Positionsnummer: ohne sie fände das Storno-PDF
        // die Bestellmenge nicht mehr (CLAUDE.md §5.6e).
        quote_position_number: item.quote_position_number ?? null,
      })),
      notes: invoice.notes || '', internal_reference: invoice.internal_reference || '',
      delivery_note_number: invoice.delivery_note_number || '',
      ordered_by: invoice.ordered_by || '',
      ordered_date: invoice.ordered_date ? invoice.ordered_date.split('T')[0] : '',
      customer_vat_id: invoice.customer_vat_id || '', delivery_terms: invoice.delivery_terms || '',
      payment_method_text: invoice.payment_method_text || '',
      delivery_address_name: invoice.delivery_address_name || '', delivery_address_street: invoice.delivery_address_street || '',
      delivery_address_city: invoice.delivery_address_city || '', delivery_address_country: invoice.delivery_address_country || '',
      foil_weight: invoice.foil_weight || '',
      transport_costs: invoice.transport_costs ?? '',
      transport_provider: invoice.transport_provider || '',
      // Sonst verlöre jedes Speichern den Vorgangsbezug wieder — dieselbe
      // Falle wie bei den Klischeekosten.
      ...vorgangsbezug(invoice),
    });
    setEditingInvoice(invoice); setShowModal(true);
  };

  const handleDelete = async (id) => {
    if ((await confirm('Rechnung wirklich löschen? Diese Aktion kann nicht rückgängig gemacht werden.'))) {
      try {
        const res = await apiClient.delete(`/invoices/${id}`);
        // Der Server räumt die Verweise auf die gelöschte Rechnung mit ab.
        // Das gehört gesagt: eine Fracht, die eben noch eine Rechnungsnummer
        // trug, trägt hinterher keine mehr — wer das im Warenausgang sieht,
        // soll wissen, warum.
        const frachten = res.data?.frachten_ohne_rechnung || 0;
        if (frachten > 0) {
          toast({
            title: 'Rechnung gelöscht',
            description: `${frachten} Fracht${frachten > 1 ? 'en zeigen' : ' zeigt'} jetzt auf keine Rechnung mehr.`,
          });
        }
        fetchInvoices();
      } catch (e) { zeigeFehler(e, 'Fehler beim Löschen'); }
    }
  };

  const handleStatusChange = async (invoiceId, newStatus) => {
    if (newStatus === 'paid') {
      const inv = invoices.find(i => i.id === invoiceId);
      if (inv) { openPaymentModal(inv); return; }
    }
    try { await apiClient.put(`/invoices/${invoiceId}/status`, { status: newStatus }); fetchInvoices(); }
    catch (e) { zeigeFehler(e, 'Fehler beim Status-Update'); fetchInvoices(); }
  };

  // Beleg-PDFs werden im neuen Tab **angezeigt** statt heruntergeladen
  // (`utils/downloadFile.openPdfInNewTab`). Speichern geht aus dem PDF-Viewer.
  const handleDownloadPdf = async (invoiceId) => {
    if (!(await openPdfInNewTab(`/invoices/${invoiceId}/pdf`))) {
      toast({ title: 'Fehler', description: 'PDF konnte nicht geöffnet werden — bitte Popup-Blocker prüfen', variant: 'destructive' });
    }
  };

  // ---- Delivery Note / OC Prefill ----
  /**
   * Positionen, zu denen der Vorgang keinen Preis hergab.
   *
   * Die Vorbelegung bricht bewusst nicht ab — der Preis lässt sich hier
   * nachtragen. Sie darf nur nicht unbemerkt über 0 € lauten: gebucht ist eine
   * Rechnung nicht mehr änderbar (CLAUDE.md §5.6a), und beim Kunden fällt es
   * erst auf, wenn sie draußen ist.
   */
  const meldeFehlendePreise = (positionen) => {
    if (!positionen?.length) return;
    toast({
      title: 'Ohne Preis übernommen',
      description: `${positionen.join(', ')} — Preis bitte vor dem Buchen eintragen.`,
      variant: 'destructive',
    });
  };

  const handleCreateFromDeliveryNote = async (noteId) => {
    try {
      const res = await apiClient.get(`/invoices/prefill-from-delivery-note/${noteId}`);
      const d = res.data;
      setFormData({
        ...EMPTY_FORM, invoice_type: 'outgoing',
        customer_id: d.customer_id || '', delivery_note_number: d.delivery_note_number || '',
        ordered_by: d.ordered_by || '', ordered_date: d.ordered_date ? d.ordered_date.split('T')[0] : '',
        customer_vat_id: d.customer_vat_id || '', delivery_terms: d.delivery_terms || '',
        payment_method_text: d.payment_method_text || '',
        delivery_address_name: d.delivery_address_name || '', delivery_address_street: d.delivery_address_street || '',
        delivery_address_city: d.delivery_address_city || '', delivery_address_country: d.delivery_address_country || '',
        internal_reference: d.internal_reference || '',
        // Zahlungsziel aus dem Kundenstamm statt der Vorgabe net_30 — daraus
        // rechnen sich Faelligkeit **und** Skontofrist.
        payment_terms: d.payment_terms || EMPTY_FORM.payment_terms,
        transport_costs: d.transport_costs ?? '',
        transport_provider: d.transport_provider || '',
        // Fracht nur auf der ersten Rechnung des Auftrags (CLAUDE.md §5.6b):
        // trägt eine andere sie schon, nennt das Formular sie.
        fracht_bereits_berechnet: d.fracht_bereits_berechnet || null,
        ...vorgangsbezug(d),
        items: (d.items || []).map(positionAusVorgang),
      });
      meldeFehlendePreise(d.positions_without_price);
      setShowFromDeliveryNote(false); setShowModal(true);
    } catch (e) { console.error('Fehler beim Laden der Lieferschein-Daten:', e); }
  };

  const handleCreateFromOrderConfirmation = async (confirmationId) => {
    try {
      const res = await apiClient.get(`/invoices/prefill-from-order-confirmation/${confirmationId}`);
      const d = res.data;
      setFormData({
        ...EMPTY_FORM, invoice_type: 'outgoing',
        customer_id: d.customer_id || '', delivery_note_number: d.delivery_note_number || '',
        ordered_by: d.ordered_by || '', ordered_date: d.ordered_date ? d.ordered_date.split('T')[0] : '',
        customer_vat_id: d.customer_vat_id || '', delivery_terms: d.delivery_terms || '',
        payment_method_text: d.payment_method_text || '',
        delivery_address_name: d.delivery_address_name || '', delivery_address_street: d.delivery_address_street || '',
        delivery_address_city: d.delivery_address_city || '', delivery_address_country: d.delivery_address_country || '',
        internal_reference: d.internal_reference || '', foil_weight: d.foil_weight || '',
        payment_terms: d.payment_terms || EMPTY_FORM.payment_terms,
        transport_costs: d.transport_costs ?? '',
        transport_provider: d.transport_provider || '',
        // Fracht nur auf der ersten Rechnung des Auftrags (CLAUDE.md §5.6b):
        // trägt eine andere sie schon, nennt das Formular sie.
        fracht_bereits_berechnet: d.fracht_bereits_berechnet || null,
        ...vorgangsbezug(d),
        items: (d.items || []).map(positionAusVorgang),
      });
      meldeFehlendePreise(d.positions_without_price);
      setShowFromOrderConfirmation(false); setShowModal(true);
    } catch (e) { console.error('Fehler beim Laden der AB-Daten:', e); }
  };

  // ---- Email ----
  const handleOpenEmailModal = async (invoice) => {
    // Der Kunde der Rechnung gezielt (seit 2026-11-24); vorher aus der
    // Kundenliste, und ab dem 2.001. Kunden fehlte die Vorbelegung.
    const cust = await ladeKunde(apiClient, invoice.customer_id)
      .catch(ladefehler(toast, 'Kunde der Rechnung', null));
    setEmailInvoice(invoice);
    const email = cust?.email_invoices || cust?.email_order_confirmation
      || (cust?.contacts || []).find((k) => k?.email)?.email || '';
    // Mailsprache wie im Angebotsdialog aus der Kundensprache vorbelegt;
    // `language` geht mit `emailForm` an den Versand (CLAUDE.md §5.9c).
    setEmailForm({
      recipient_email: email, subject: `Rechnung ${invoice.invoice_number}`, message: '',
      language: MAILSPRACHE[cust?.language] || 'de',
    });
    setShowEmailModal(true);
  };

  const handleSendEmail = async (e) => {
    e.preventDefault();
    if (!emailInvoice) return;
    try {
      await apiClient.post(`/invoices/${emailInvoice.id}/send-email`, emailForm);
      toast({ title: 'Versendet', description: 'Die Rechnung wurde als ZUGFeRD-PDF verschickt.' });
      setShowEmailModal(false); setEmailInvoice(null); fetchInvoices();
    } catch (e) {
      console.error('Fehler beim Senden:', e);
      // Der Versand bricht ab, wenn die E-Rechnung nicht erzeugt werden kann —
      // die fehlenden Angaben stehen im Fehlerobjekt und gehören dem Nutzer gesagt.
      const detail = e?.response?.data?.detail;
      const errors = detail?.errors;
      toast({
        title: errors ? 'E-Rechnung unvollständig' : 'Fehler beim Versenden',
        description: errors ? errors.join(' · ') : (detail?.message || detail || 'Die Rechnung wurde nicht verschickt.'),
        variant: 'destructive',
      });
    }
  };


  // ---- Credit Note ----
  const handleShowCreditNoteModal = (invoice) => {
    setSelectedInvoiceForCredit(invoice);
    setCreditNoteData({
      original_invoice_id: invoice.id, reason: 'cancellation',
      // Ohne die Fracht schriebe eine Vollgutschrift weniger gut, als die
      // Rechnung gefordert hat — die Differenz bliebe als Restforderung.
      transport_costs: invoice.transport_costs ?? null,
      transport_provider: invoice.transport_provider || null,
      // Die Positionen kommen aus der Rechnung, mit allem, was das
      // Gutschrift-PDF zeigt, dem Verweis auf die Rechnungsposition und den
      // beiden Liefermengen (CLAUDE.md §5.6d). Klischee und Farbanzahl gehen
      // mit — sonst bliebe die Differenz als Restforderung.
      items: invoice.items.map((item) => gutschriftPosition(item, POSITIONSFELDER)),
      reason_description: '', notes: '', settlement_type: 'verrechnung',
    });
    setShowCreditNoteModal(true);
  };

  const handleCreditNoteSubmit = async (e) => {
    e.preventDefault();
    try {
      // Leere Liefermengen gehen als `null`, nicht als `''` (sonst 422).
      await apiClient.post('/credit-notes', gutschriftNutzlast(creditNoteData));
      setShowCreditNoteModal(false); setSelectedInvoiceForCredit(null);
    } catch (e) { zeigeFehler(e, 'Fehler beim Erstellen der Gutschrift'); }
  };

  // ---- Storno ----
  const handleStorno = async (invoice) => {
    if (!(await confirm(`Rechnung ${invoice.invoice_number} wirklich stornieren?\n\nEs wird eine Stornorechnung erstellt und die Originalrechnung auf "Storniert" gesetzt.`))) return;
    try {
      const res = await apiClient.post(`/invoices/${invoice.id}/storno`);
      toast({ title: 'Storniert',
              description: `Stornorechnung ${res.data.invoice_number} wurde erstellt.` });
      fetchInvoices();
    } catch (e) {
      zeigeFehler(e, 'Fehler beim Stornieren');
    }
  };

  // ---- Payment ----
  const openPaymentModal = async (invoice) => {
    setPaymentInvoice(invoice);
    try {
      const res = await apiClient.get(`/invoices/${invoice.id}/payment-info`);
      const info = res.data;
      setPaymentInfo(info);
      const today = new Date().toISOString().split('T')[0];
      // Kunden-Zahlungsart als Vorauswahl
      const customerPaymentMethod = info.customer_payment_method || 'bank_transfer';
      setPaymentForm({
        amount: info.within_skonto ? info.expected_with_skonto : info.remaining_amount,
        skonto_applied: info.within_skonto, date: today, notes: '', credit_note_ids: [], is_full_payment: true,
        payment_method: customerPaymentMethod,
      });
    } catch (e) { setPaymentInfo(null); }
    setShowPaymentModal(true);
  };

  const handlePaymentConfirm = async () => {
    if (!paymentInvoice) return;
    try {
      await apiClient.post(`/invoices/${paymentInvoice.id}/confirm-payment`, {
        amount: parseFloat(paymentForm.amount) || 0,
        skonto_applied: paymentForm.skonto_applied, date: paymentForm.date,
        notes: paymentForm.notes, credit_note_ids: paymentForm.credit_note_ids,
        is_full_payment: paymentForm.is_full_payment,
        payment_method: paymentForm.payment_method,
      });
      setShowPaymentModal(false); setPaymentInvoice(null); setPaymentInfo(null); fetchInvoices();
    } catch (e) { zeigeFehler(e, 'Fehler beim Bestätigen der Zahlung'); }
  };

  const toggleCreditNote = (id) => {
    setPaymentForm(prev => {
      const isSelected = prev.credit_note_ids.includes(id);
      const newIds = isSelected
        ? prev.credit_note_ids.filter(x => x !== id)
        : [...prev.credit_note_ids, id];
      
      // Gutschrifts-Summe berechnen und Betrag anpassen
      const selectedCreditTotal = (paymentInfo?.open_credits || [])
        .filter(cn => newIds.includes(cn.id))
        .reduce((sum, cn) => sum + cn.amount, 0);
      
      const baseAmount = prev.skonto_applied
        ? (paymentInfo?.expected_with_skonto || paymentInfo?.remaining_amount || 0)
        : (paymentInfo?.remaining_amount || 0);
      
      const adjustedAmount = Math.max(0, baseAmount - selectedCreditTotal);
      
      return {
        ...prev,
        credit_note_ids: newIds,
        amount: parseFloat(adjustedAmount.toFixed(2)),
      };
    });
  };

  // ---- Vorkasse ----
  const openVorkasseModal = (invoice) => {
    setVorkasseInvoice(invoice);
    setVorkasseForm({ amount: grossOf(invoice).toFixed(2), date: new Date().toISOString().split('T')[0] });
    setShowVorkasseModal(true);
  };

  const handleVorkasseConfirm = async () => {
    if (!vorkasseInvoice) return;
    try {
      await apiClient.post(`/invoices/${vorkasseInvoice.id}/mark-vorkasse`, {
        vorkasse_amount: parseFloat(vorkasseForm.amount) || 0, vorkasse_paid_date: vorkasseForm.date,
      });
      setShowVorkasseModal(false); setVorkasseInvoice(null); fetchInvoices();
    } catch (e) { zeigeFehler(e, 'Fehler beim Vermerken der Vorkasse'); }
  };

  const handleCreateFinalInvoice = (invoice) => {
    setFinalInvoiceSource(invoice);
    setShowFinalInvoiceModal(true);
  };

  const handleFinalInvoiceConfirm = async (finalItems, notes) => {
    if (!finalInvoiceSource) return;
    try {
      const res = await apiClient.post(`/invoices/${finalInvoiceSource.id}/create-final-invoice`, {
        final_items: finalItems, notes,
      });
      const r = res.data;
      const diffText = r.difference > 0 ? `Nachzahlung: ${r.difference.toFixed(2)} EUR`
        : r.difference < 0 ? `Gutschrift: ${Math.abs(r.difference).toFixed(2)} EUR` : 'Ausgeglichen';
      toast({ title: `Schlussrechnung ${r.invoice_number} erstellt`,
              description: `Vorkasse ${r.vorkasse_amount.toFixed(2)} EUR, `
                         + `Rechnungsbetrag ${r.final_amount.toFixed(2)} EUR. ${diffText}` });
      setShowFinalInvoiceModal(false); setFinalInvoiceSource(null); fetchInvoices();
    } catch (e) { zeigeFehler(e, 'Fehler beim Erstellen der Schlussrechnung'); }
  };

  return (
    <>
      {/* Action Buttons */}
      <div className="flex justify-between items-center mb-4">
        <JahrFilter jahr={jahr} onChange={setJahr} />
        <div className="flex space-x-2">
        <button onClick={() => setShowFromOrderConfirmation(true)} className="btn btn-secondary" data-testid="create-from-order-confirmation-btn">
          <ClipboardList className="h-4 w-4" /> Aus Auftragsbestätigung
        </button>
        <button onClick={() => setShowFromDeliveryNote(true)} className="btn btn-secondary" data-testid="create-from-delivery-note-btn">
          <FileText className="h-4 w-4" /> Aus Lieferschein
        </button>
        <button onClick={() => { setFormData({ ...EMPTY_FORM }); setShowModal(true); }} className="btn btn-primary" data-testid="new-invoice-btn">
          <Plus className="h-4 w-4" /> Neue Rechnung
        </button>
        </div>
      </div>

      {/* Invoices Table */}
      <div className="card">
        <div className="card-body p-0">
          <table className="table" data-testid="outgoing-invoices-table">
            <thead>
              <tr>
                <SortableTh sort={sort} columnKey="invoice_number">Rechnungsnummer</SortableTh>
                <SortableTh sort={sort} columnKey="customer">Kunde</SortableTh>
                <SortableTh sort={sort} columnKey="invoice_date">Datum</SortableTh>
                <SortableTh sort={sort} columnKey="due_date">Fälligkeitsdatum</SortableTh>
                <SortableTh sort={sort} columnKey="amount">Betrag</SortableTh>
                <SortableTh sort={sort} columnKey="status">Status</SortableTh>
                <th>Aktionen</th>
              </tr>
            </thead>
            <tbody>
              {sort.sorted.map((invoice) => {
                const statusBadge = getStatusBadge(invoice.status);
                const isStorniert = invoice.status === 'storniert';
                const isStorno = invoice.is_storno;
                const canStorno = !isStorniert && !isStorno && invoice.status !== 'cancelled';
                return (
                  <tr key={invoice.id} data-testid={`invoice-row-${invoice.id}`} className={isStorno ? 'bg-red-50' : isStorniert ? 'opacity-60' : ''}>
                    <td className="font-mono text-sm font-semibold">
                      <div className="flex items-center gap-2">
                        {isStorno && <span className="text-xs bg-red-100 text-red-800 px-1.5 py-0.5 rounded font-medium">SR</span>}
                        {invoice.is_vorkasse && <span className="text-xs bg-purple-100 text-purple-800 px-1.5 py-0.5 rounded font-medium" data-testid="vorkasse-badge">VK</span>}
                        {invoice.is_final_invoice && <span className="text-xs bg-indigo-100 text-indigo-800 px-1.5 py-0.5 rounded font-medium" data-testid="final-invoice-badge">SR</span>}
                        {invoice.invoice_number}
                        {invoice.einvoice_ready === false && (
                          <span
                            className="inline-flex items-center gap-1 text-xs bg-amber-100 text-amber-800 px-1.5 py-0.5 rounded font-medium cursor-help"
                            title={`Keine E-Rechnung möglich:\n• ${(invoice.einvoice_errors || []).join('\n• ')}`}
                            data-testid="einvoice-warning"
                          >
                            <AlertTriangle className="h-3 w-3" /> E-Rechnung
                          </span>
                        )}
                      </div>
                      {isStorno && invoice.storno_of_invoice_number && (
                        <div className="text-xs text-gray-500 mt-0.5">Storno zu: {invoice.storno_of_invoice_number}</div>
                      )}
                      {isStorniert && invoice.storno_invoice_number && (
                        <div className="text-xs text-red-500 mt-0.5">SR: {invoice.storno_invoice_number}</div>
                      )}
                      {invoice.is_final_invoice && invoice.vorkasse_invoice_number && (
                        <div className="text-xs text-indigo-600 mt-0.5">Schlussrechnung zu VK: {invoice.vorkasse_invoice_number}</div>
                      )}
                      {invoice.is_vorkasse && invoice.vorkasse_invoice_number && !invoice.is_final_invoice && (
                        <div className="text-xs text-purple-600 mt-0.5">Schlussrg.: {invoice.vorkasse_invoice_number}</div>
                      )}
                    </td>
                    <td>{getCustomerName(invoice)}</td>
                    <td>{new Date(invoice.invoice_date).toLocaleDateString('de-DE')}</td>
                    <td>{new Date(invoice.due_date).toLocaleDateString('de-DE')}</td>
                    <td className={`font-semibold ${isStorno ? 'text-red-600' : ''}`}>
                      {grossOf(invoice).toFixed(2)}
                      {invoice.paid_amount > 0 && invoice.status !== 'paid' && (
                        <div className="text-xs text-green-600">Bezahlt: {invoice.paid_amount.toFixed(2)}</div>
                      )}
                      {invoice.skonto_applied && (
                        <div className="text-xs text-blue-600">Skonto: -{(invoice.skonto_amount || 0).toFixed(2)}</div>
                      )}
                      {invoice.is_final_invoice && invoice.vorkasse_difference != null && (
                        <div className={`text-xs font-medium ${invoice.vorkasse_difference > 0 ? 'text-orange-600' : invoice.vorkasse_difference < 0 ? 'text-green-600' : 'text-gray-500'}`}>
                          {invoice.vorkasse_difference > 0 ? `Nachzahlung: ${invoice.vorkasse_difference.toFixed(2)}` :
                           invoice.vorkasse_difference < 0 ? `Guthaben: ${Math.abs(invoice.vorkasse_difference).toFixed(2)}` : 'Ausgeglichen'}
                        </div>
                      )}
                      {(invoice.payments || []).length > 1 && (
                        <div className="text-xs text-gray-500">{invoice.payments.length} Zahlungen</div>
                      )}
                    </td>
                    <td>
                      {isStorniert ? (
                        <span className={`badge ${statusKlasse('storniert')} text-xs`}>Storniert</span>
                      ) : isStorno ? (
                        <span className="badge badge-error text-xs">Stornorechnung</span>
                      ) : (
                        <select value={invoice.status} onChange={(e) => handleStatusChange(invoice.id, e.target.value)}
                          disabled={invoice.status === 'paid'}
                          title={invoice.status === 'paid'
                            ? 'Bezahlte Rechnungen sind gebucht — Korrekturen laufen über Storno oder Gutschrift'
                            : undefined}
                          className={`badge ${statusBadge.color} border-none text-xs`} style={{ appearance: 'none' }}>
                          {statusOptions.filter(o => o.value !== 'storniert').map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
                        </select>
                      )}
                    </td>
                    <td>
                      <div className="flex items-center space-x-1">
                        {/* Primary actions - always visible */}
                        <button onClick={() => handleDownloadPdf(invoice.id, invoice.invoice_number)} className="btn btn-sm btn-secondary" title="PDF herunterladen" data-testid="download-pdf-btn"><Download className="h-3 w-3" /></button>
                        {!isStorno && !isStorniert && invoice.status !== 'paid' && (
                          <button onClick={() => openPaymentModal(invoice)} className="btn btn-sm btn-primary" title="Zahlung bestätigen" data-testid="confirm-payment-btn"><CreditCard className="h-3 w-3" /></button>
                        )}
                        {!isStorno && !isStorniert && invoice.status !== 'paid' && (
                          <button onClick={() => handleEdit(invoice)} className="btn btn-sm btn-secondary" title="Bearbeiten" data-testid="edit-invoice-btn"><Edit className="h-3 w-3" /></button>
                        )}

                        {/* Three-dot dropdown for secondary actions */}
                        {(!isStorno && !isStorniert || canStorno) && (
                          <DropdownMenu>
                            <DropdownMenuTrigger asChild>
                              <button className="btn btn-sm btn-secondary" data-testid="invoice-actions-menu"><MoreVertical className="h-3 w-3" /></button>
                            </DropdownMenuTrigger>
                            <DropdownMenuContent align="end" className="w-52">
                              {!isStorno && !isStorniert && (
                                <>
                                  <DropdownMenuLabel className="text-xs text-gray-500">Versand</DropdownMenuLabel>
                                  <DropdownMenuItem onClick={() => handleOpenEmailModal(invoice)} data-testid="send-email-btn">
                                    <Send className="h-4 w-4 mr-2" /> Per E-Mail versenden
                                  </DropdownMenuItem>
                                  <DropdownMenuSeparator />
                                  <DropdownMenuLabel className="text-xs text-gray-500">Finanzen</DropdownMenuLabel>
                                  <DropdownMenuItem onClick={() => handleShowCreditNoteModal(invoice)}>
                                    <CheckCircle className="h-4 w-4 mr-2" /> Gutschrift erstellen
                                  </DropdownMenuItem>
                                  <DropdownMenuItem onClick={() => { setPaymentHistoryInvoice(invoice); setShowPaymentHistory(true); }} data-testid="payment-history-btn">
                                    <History className="h-4 w-4 mr-2" /> Zahlungsverlauf
                                  </DropdownMenuItem>
                                  {invoice.status !== 'paid' && !invoice.is_vorkasse && (
                                    <DropdownMenuItem onClick={() => openVorkasseModal(invoice)} data-testid="vorkasse-btn">
                                      <Wallet className="h-4 w-4 mr-2" /> Als Vorkasse markieren
                                    </DropdownMenuItem>
                                  )}
                                  {invoice.is_vorkasse && invoice.status === 'paid' && !invoice.vorkasse_invoice_number && (
                                    <DropdownMenuItem onClick={() => handleCreateFinalInvoice(invoice)} data-testid="final-invoice-btn">
                                      <ClipboardList className="h-4 w-4 mr-2" /> Schlussrechnung erstellen
                                    </DropdownMenuItem>
                                  )}
                                  <DropdownMenuSeparator />
                                  <DropdownMenuLabel className="text-xs text-gray-500">Verwaltung</DropdownMenuLabel>
                                </>
                              )}
                              {canStorno && (
                                <DropdownMenuItem onClick={() => handleStorno(invoice)} className="text-red-600 focus:text-red-600" data-testid="storno-btn">
                                  <Ban className="h-4 w-4 mr-2" /> Stornieren
                                </DropdownMenuItem>
                              )}
                              {!isStorno && !isStorniert && (
                                <DropdownMenuItem onClick={() => handleDelete(invoice.id)} className="text-red-600 focus:text-red-600" data-testid="delete-invoice-btn">
                                  <Trash2 className="h-4 w-4 mr-2" /> Löschen
                                </DropdownMenuItem>
                              )}
                            </DropdownMenuContent>
                          </DropdownMenu>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {invoices.length === 0 && (
            <div className="text-center py-8 text-gray-500">
              <FileText className="h-12 w-12 mx-auto mb-4 text-gray-300" />
              <p>Keine Ausgangsrechnungen gefunden</p>
            </div>
          )}
        </div>
      </div>

      {/* Modals */}
      {showModal && (
        <InvoiceFormModal formData={formData} setFormData={setFormData} editingInvoice={editingInvoice}
          onSubmit={handleSubmit} onClose={resetForm} customers={customers}
          apiClient={apiClient} toast={toast} />
      )}
      {showFromDeliveryNote && (
        <DeliveryNoteSelectionModal deliveryNotes={deliveryNotes}
          onSelect={handleCreateFromDeliveryNote} onClose={() => setShowFromDeliveryNote(false)} />
      )}
      {showFromOrderConfirmation && (
        <OrderConfirmationSelectionModal orderConfirmations={orderConfirmations}
          onSelect={handleCreateFromOrderConfirmation} onClose={() => setShowFromOrderConfirmation(false)} />
      )}
      {showCreditNoteModal && selectedInvoiceForCredit && (
        <CreditNoteModal selectedInvoice={selectedInvoiceForCredit} creditNoteData={creditNoteData}
          setCreditNoteData={setCreditNoteData} onSubmit={handleCreditNoteSubmit}
          onClose={() => setShowCreditNoteModal(false)} />
      )}
      {showEmailModal && emailInvoice && (
        <EmailModal emailInvoice={emailInvoice} emailForm={emailForm} setEmailForm={setEmailForm}
          apiClient={apiClient}
          onSubmit={handleSendEmail} onClose={() => setShowEmailModal(false)} />
      )}
      {showPaymentModal && paymentInvoice && (
        <PaymentModal paymentInvoice={paymentInvoice} paymentInfo={paymentInfo}
          paymentForm={paymentForm} setPaymentForm={setPaymentForm}
          onConfirm={handlePaymentConfirm} toggleCreditNote={toggleCreditNote}
          onClose={() => { setShowPaymentModal(false); setPaymentInvoice(null); }} />
      )}
      {showVorkasseModal && vorkasseInvoice && (
        <VorkasseModal vorkasseInvoice={vorkasseInvoice} vorkasseForm={vorkasseForm}
          setVorkasseForm={setVorkasseForm} onConfirm={handleVorkasseConfirm}
          onClose={() => { setShowVorkasseModal(false); setVorkasseInvoice(null); }} />
      )}
      <PaymentHistoryModal invoice={paymentHistoryInvoice} open={showPaymentHistory}
        onClose={() => { setShowPaymentHistory(false); setPaymentHistoryInvoice(null); }} />
      {showFinalInvoiceModal && finalInvoiceSource && (
        <FinalInvoiceModal invoice={finalInvoiceSource}
          onConfirm={handleFinalInvoiceConfirm}
          onClose={() => { setShowFinalInvoiceModal(false); setFinalInvoiceSource(null); }} />
      )}
    </>
  );
};

export default OutgoingInvoicesTab;
