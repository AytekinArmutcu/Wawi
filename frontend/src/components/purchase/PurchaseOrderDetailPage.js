import React, { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Button } from '../ui/button';
import { useToast } from '../../hooks/use-toast';
import { createPropertyResolver } from '../../utils/propertyResolver';
import ProjectModal from '../ProjectModal';
import PurchaseOrderHeader from './purchase-order-detail/PurchaseOrderHeader';
import OrderDetailsCard from './purchase-order-detail/OrderDetailsCard';
import OrderItemCard from './purchase-order-detail/OrderItemCard';
import NotesSection from './purchase-order-detail/NotesSection';
import CustomerInfoCard from './purchase-order-detail/CustomerInfoCard';
import SupplierInfoCard from './purchase-order-detail/SupplierInfoCard';
import DeliveryDetailsCard from './purchase-order-detail/DeliveryDetailsCard';
import EmailModal from './purchase-order-detail/EmailModal';
import TemplateManagerModal from './purchase-order-detail/TemplateManagerModal';
import DecorateArticleModal from './purchase-order-detail/DecorateArticleModal';
import AuditLogCard from '../shared/AuditLogCard';
import Versandprotokoll from '../shared/Versandprotokoll';
import LaufzettelKarte from '../shared/LaufzettelKarte';
import { useVorgaenge } from '../shared/useVorgaenge';
import { loadTemplateSchema } from '../shared/templateSchema';
import { usePrintFiles } from '../shared/usePrintFiles';
import { buildDecoratableFields } from '../shared/decorationFields';
import { sumCliche } from '../../utils/clicheCosts';
import { klischeeEkRueckfrage, klischeeGeprueft } from '../../utils/klischeeEk';
import { artikelWechselBestellung } from '../shared/artikelWechsel';

import { useConfirm } from '../../hooks/useConfirm';
import { openPdfInNewTab } from '../../utils/downloadFile';
const PurchaseOrderDetailPage = ({ apiClient }) => {
  const { orderId } = useParams();
  const confirm = useConfirm();
  const navigate = useNavigate();
  const { toast } = useToast();
  
  const [order, setOrder] = useState(null);
  const vorgaenge = useVorgaenge([order?.project_number], order?.status);
  const [showProjectModal, setShowProjectModal] = useState(false);
  const [customer, setCustomer] = useState(null);
  const [suppliers, setSuppliers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [resolveProperty, setResolveProperty] = useState(() => (v) => v);
  const [productSettings, setProductSettings] = useState(null);

  const [markingOrdered, setMarkingOrdered] = useState(false);
  const [editing, setEditing] = useState(false);
  const [editForm, setEditForm] = useState(null);
  
  // Note Templates State
  const [noteTemplates, setNoteTemplates] = useState([]);
  const [showTemplateDropdown, setShowTemplateDropdown] = useState(false);
  const [showTemplateManager, setShowTemplateManager] = useState(false);
  const [newTemplate, setNewTemplate] = useState({ name: '', text: '', category: 'general' });
  const [editingTemplate, setEditingTemplate] = useState(null);
  
  // Email Modal State
  const [showEmailModal, setShowEmailModal] = useState(false);
  const [sendingEmail, setSendingEmail] = useState(false);
  const [selectedSuppliers, setSelectedSuppliers] = useState([]);
  const [recipientEmails, setRecipientEmails] = useState([]);
  const [customEmail, setCustomEmail] = useState('');
  const [emailAttachments, setEmailAttachments] = useState([]);
  const [selectedAttachments, setSelectedAttachments] = useState([]);
  // Druckdaten der Positionen — die Bestellung hat sie bisher nie mitgeschickt,
  // deshalb ohne Vorauswahl (siehe usePrintFiles).
  const printFiles = usePrintFiles(apiClient, 'purchase_order', orderId, {
    enabled: showEmailModal,
    defaultSelected: false,
  });
  const [emailLanguage, setEmailLanguage] = useState('de');
  const [customFileAttachment, setCustomFileAttachment] = useState(null);
  const [emailForm, setEmailForm] = useState({ subject: '', message: '' });

  // Decorated Articles State
  const [showDecorateModal, setShowDecorateModal] = useState(false);
  const [decorateItemIndex, setDecorateItemIndex] = useState(null);
  const [decorateForm, setDecorateForm] = useState({});
  const [decorationName, setDecorationName] = useState('');
  const [customerDecorations, setCustomerDecorations] = useState([]);
  const [savingDecoration, setSavingDecoration] = useState(false);
  // Schmückbare Felder der geöffneten Position (Kernfelder + Template-Felder)
  const [decorateFields, setDecorateFields] = useState([]);

  useEffect(() => {
    loadOrderData();
    loadNoteTemplates();
    loadSuppliers();
  }, [orderId]);

  const loadSuppliers = async () => {
    try {
      const response = await apiClient.get('/suppliers');
      setSuppliers(response.data);
    } catch (error) {
      console.error('Error loading suppliers:', error);
    }
  };

  const loadNoteTemplates = async () => {
    try {
      const response = await apiClient.get('/note-templates/all');
      setNoteTemplates(response.data);
    } catch (error) {
      console.error('Error loading note templates:', error);
    }
  };

  const insertTemplate = (templateText) => {
    const currentNotes = editForm.notes || '';
    const newNotes = currentNotes ? `${currentNotes}\n\n${templateText}` : templateText;
    setEditForm({ ...editForm, notes: newNotes });
    setShowTemplateDropdown(false);
  };

  const saveTemplate = async () => {
    if (!newTemplate.name || !newTemplate.text) {
      toast({ title: "Fehler", description: "Name und Text sind erforderlich", variant: "destructive" });
      return;
    }
    try {
      await apiClient.post('/note-templates', newTemplate);
      toast({ title: "Erfolg", description: "Vorlage erstellt" });
      setNewTemplate({ name: '', text: '', category: 'general' });
      loadNoteTemplates();
    } catch (error) {
      toast({ title: "Fehler", description: "Vorlage konnte nicht erstellt werden", variant: "destructive" });
    }
  };

  const updateTemplate = async (templateId) => {
    if (!editingTemplate) return;
    try {
      await apiClient.put(`/note-templates/${templateId}`, {
        name: editingTemplate.name,
        text: editingTemplate.text,
        category: editingTemplate.category
      });
      toast({ title: "Erfolg", description: "Vorlage aktualisiert" });
      setEditingTemplate(null);
      loadNoteTemplates();
    } catch (error) {
      toast({ title: "Fehler", description: "Vorlage konnte nicht aktualisiert werden", variant: "destructive" });
    }
  };

  const deleteTemplate = async (templateId) => {
    if (!(await confirm('Vorlage wirklich löschen?'))) return;
    try {
      await apiClient.delete(`/note-templates/${templateId}`);
      toast({ title: "Erfolg", description: "Vorlage gelöscht" });
      loadNoteTemplates();
    } catch (error) {
      toast({ title: "Fehler", description: "Vorlage konnte nicht gelöscht werden", variant: "destructive" });
    }
  };

  const loadOrderData = async () => {
    try {
      const [orderResponse, suppliersResponse, psRes] = await Promise.all([
        apiClient.get(`/purchase-orders/${orderId}`),
        apiClient.get('/suppliers'),
        apiClient.get('/product-settings').catch(() => ({ data: null }))
      ]);
      
      setOrder(orderResponse.data);
      setEditForm(orderResponse.data);
      setSuppliers(suppliersResponse.data);
      if (psRes.data) {
        setResolveProperty(() => createPropertyResolver(psRes.data));
        setProductSettings(psRes.data);
      }
      
      if (orderResponse.data.customer_id) {
        const customerResponse = await apiClient.get(`/customers/${orderResponse.data.customer_id}`);
        setCustomer(customerResponse.data);
      }
    } catch (error) {
      console.error('Error loading order:', error);
      toast({ title: "Fehler", description: "Bestellung konnte nicht geladen werden", variant: "destructive" });
    } finally {
      setLoading(false);
    }
  };

  const saveOrder = async () => {
    try {
      const items = editForm.items || [];
      const total_amount = items.reduce((sum, it) => sum + (parseFloat(it.total_price) || 0), 0) + sumCliche(items, productSettings?.color_count_options);

      const response = await apiClient.put(`/purchase-orders/${orderId}`, {
        status: editForm.status,
        notes: editForm.notes,
        // Fehlte bis 2026-11-25: das Feld „Interne Notizen“ speicherte nie.
        internal_notes: editForm.internal_notes,
        items: items,
        total_amount: total_amount,
        delivery_method: editForm.delivery_method,
        delivery_date: editForm.delivery_date || null,
        shipping_date: editForm.shipping_date || null,
        payment_terms: editForm.payment_terms
      });
      
      // Der Artikel folgt einer geänderten Spezifikation (CLAUDE.md §5.5d);
      // die Seite übernimmt den Stand des Servers samt neuer `variant_id`,
      // sonst schickte ein zweites Speichern den alten Artikel.
      const meldungen = artikelWechselBestellung(order?.items, response.data?.items, response.data?.status);
      setOrder(response.data);
      setEditForm(response.data);
      setEditing(false);
      toast({
        title: "Erfolg",
        description: meldungen.length
          ? ["Bestellung erfolgreich aktualisiert.", ...meldungen].join(' ')
          : "Bestellung erfolgreich aktualisiert",
      });
    } catch (error) {
      console.error('Error saving order:', error);
      // Die Absage des Servers sagt, warum (etwa: Spezifikation gesperrt,
      // weil schon Ware erfasst ist, §5.5d).
      const detail = error.response?.data?.detail;
      toast({
        title: "Fehler",
        description: typeof detail === 'string' && detail ? detail : "Bestellung konnte nicht gespeichert werden",
        variant: "destructive",
      });
    }
  };

  const updateItem = (index, field, value) => {
    const items = [...(editForm.items || [])];
    items[index] = { ...items[index], [field]: value };
    // Wer das Klischee einträgt (auch 0), hat den Einkauf geprüft: der
    // Hinweis „Klischee EK prüfen“ geht mit dem Speichern weg (§5.4).
    if (field === 'cliche_costs') items[index] = klischeeGeprueft(items[index]);

    if (field === 'quantity' || field === 'price_per_1000' || field === 'purchase_price_per_1000') {
      const qty = field === 'quantity' ? (parseInt(value) || 0) : (parseInt(items[index].quantity) || 0);
      // Bei Bestellungen: EK als Basis für Gesamtpreis verwenden
      let ekPer1000;
      if (field === 'purchase_price_per_1000') {
        ekPer1000 = parseFloat(value) || 0;
        items[index].purchase_price_per_1000 = ekPer1000;
        // Auch price_per_1000 synchronisieren für Backend-Kompatibilität
        items[index].price_per_1000 = ekPer1000;
      } else if (field === 'price_per_1000') {
        ekPer1000 = parseFloat(value) || 0;
        items[index].price_per_1000 = ekPer1000;
        items[index].purchase_price_per_1000 = ekPer1000;
      } else {
        ekPer1000 = parseFloat(items[index].purchase_price_per_1000 || items[index].price_per_1000) || 0;
      }
      const unitPrice = ekPer1000 / 1000;
      items[index].unit_price = unitPrice;
      items[index].total_price = Math.round(qty * unitPrice * 100) / 100;
    }

    if (field === 'unit_price') {
      const qty = parseInt(items[index].quantity) || 0;
      const up = parseFloat(value) || 0;
      items[index].total_price = Math.round(qty * up * 100) / 100;
      items[index].price_per_1000 = up * 1000;
    }

    if (field === 'supplier_id') {
      const supplier = suppliers.find(s => s.id === value);
      items[index].supplier_name = supplier?.name || null;
      items[index].supplier_delivery_time_min = supplier?.delivery_time_min || null;
      items[index].supplier_delivery_time_max = supplier?.delivery_time_max || null;
    }

    const total_amount = items.reduce((sum, it) => sum + (parseFloat(it.total_price) || 0), 0) + sumCliche(items, productSettings?.color_count_options);
    setEditForm({ ...editForm, items, total_amount });
  };

  /**
   * Bestellung auf „bestellt" setzen.
   *
   * Das ist der Schritt, mit dem die Bestellung beim Lieferanten als raus gilt;
   * erst danach gibt es das Bestell-PDF. Der Server legt bei diesem Statuswechsel
   * zusätzlich die Auftragsbestätigung an oder hängt die Bestellung an die
   * vorhandene AB des Angebots (eine AB je Angebot, seit 2026-11-26) — das
   * steht deshalb auch in der Rückfrage, sonst käme die AB unangekündigt.
   */
  const markAsOrdered = async () => {
    // Nicht gesperrt, aber angesagt: Positionen ohne geprüften Klischee-Einkauf.
    const klischeeHinweis = klischeeEkRueckfrage(order.items);
    if (!(await confirm(
      `Bestellung ${order.order_number} als bestellt markieren? `
      + 'Gibt es zum Angebot schon eine Auftragsbestätigung, wird die Bestellung dort angehängt; '
      + 'sonst wird sie für den Kunden über alle freigegebenen Positionen des Angebots erzeugt.'
      + (klischeeHinweis ? `\n\n${klischeeHinweis}` : '')
    ))) return;
    setMarkingOrdered(true);
    try {
      const response = await apiClient.put(`/purchase-orders/${orderId}`, { status: 'ordered' });
      setOrder(response.data);
      setEditForm(response.data);
      toast({ title: "Erfolg", description: `Bestellung ${order.order_number} steht auf bestellt` });
    } catch (error) {
      // Häufigster Fall: das verknüpfte Angebot ist noch nicht freigegeben —
      // der Server sagt das im Detail, deshalb wird es unverändert gezeigt.
      toast({
        title: "Fehler",
        description: error.response?.data?.detail || "Status konnte nicht gesetzt werden",
        variant: "destructive",
      });
    } finally {
      setMarkingOrdered(false);
    }
  };

  // Beleg-PDFs werden im neuen Tab **angezeigt** statt heruntergeladen
  // (`utils/downloadFile.openPdfInNewTab`). Speichern geht aus dem PDF-Viewer.
  const downloadPurchaseOrderPDF = async () => {
    if (!(await openPdfInNewTab(`/purchase-orders/${orderId}/pdf`))) {
      toast({ title: "Fehler", description: "PDF konnte nicht geöffnet werden — bitte Popup-Blocker prüfen", variant: "destructive" });
    }
  };

  const [savingSupplier, setSavingSupplier] = useState(false);

  const changeOrderSupplier = async (supplier) => {
    if (!supplier || !order) return false;
    setSavingSupplier(true);
    try {
      const response = await apiClient.put(`/purchase-orders/${orderId}`, {
        supplier_id: supplier.id,
        supplier_name: supplier.name,
      });
      setOrder(response.data);
      setEditForm(response.data);
      toast({
        title: "Lieferant geändert",
        description: `${supplier.name} wurde als neuer Lieferant übernommen (auch für alle Positionen).`,
      });
      return true;
    } catch (error) {
      const msg = error?.response?.data?.detail || "Lieferant konnte nicht geändert werden";
      toast({ title: "Fehler", description: msg, variant: "destructive" });
      return false;
    } finally {
      setSavingSupplier(false);
    }
  };

  const deleteOrder = async () => {
    // Eine Sammelbestellung gibt beim Löschen ihre Quellen frei (CLAUDE.md §5.5d).
    const quellen = order.merged_from?.length
      ? ` Die Bestellungen ${order.merged_from.join(', ')} werden wieder freigegeben.`
      : '';
    if (!(await confirm(`Bestellung ${order.order_number} wirklich löschen? Diese Aktion kann nicht rückgängig gemacht werden.${quellen}`))) return;
    try {
      const { data } = await apiClient.delete(`/purchase-orders/${orderId}`);
      const freigegeben = data?.freigegeben?.length
        ? ` Wieder freigegeben: ${data.freigegeben.join(', ')}.`
        : '';
      toast({ title: "Gelöscht", description: `Bestellung ${order.order_number} wurde gelöscht.${freigegeben}` });
      navigate('/purchase/orders');
    } catch (error) {
      // Bestellt, zusammengeführt oder mit Folgebelegen: der Server sagt, woran es hängt.
      const grund = error?.response?.data?.detail;
      toast({
        title: "Fehler",
        description: typeof grund === 'string' ? grund : "Bestellung konnte nicht gelöscht werden.",
        variant: "destructive",
      });
    }
  };

  // Email functions
  const openEmailModal = async () => {
    setSelectedSuppliers([]);
    setRecipientEmails([]);
    setCustomEmail('');
    setSelectedAttachments([]);
    setCustomFileAttachment(null);
    setEmailLanguage('de');
    try {
      const attachmentsRes = await apiClient.get('/email-attachments/list');
      setEmailAttachments(attachmentsRes.data);
    } catch (error) {
      setEmailAttachments([]);
    }
    setEmailForm({ subject: `Bestellung ${order.order_number}`, message: '' });
    setShowEmailModal(true);
  };

  const onSupplierSelect = (supplierId) => {
    const supplier = suppliers.find(s => s.id === supplierId);
    if (!supplier) return;
    const email = supplier.email_orders || supplier.email_inquiries || supplier.email;
    if (email && !recipientEmails.includes(email)) {
      setRecipientEmails(prev => [...prev, email]);
      setSelectedSuppliers(prev => [...prev, supplier.id]);
    }
    const langMap = { 'Türkisch': 'tr', 'Englisch': 'en', 'Deutsch': 'de', 'Turkish': 'tr', 'English': 'en', 'German': 'de' };
    if (supplier.language && langMap[supplier.language]) {
      setEmailLanguage(langMap[supplier.language]);
    }
  };

  const handleFileAttachment = (e) => {
    const file = e.target.files?.[0];
    if (!file) { setCustomFileAttachment(null); return; }
    const reader = new FileReader();
    reader.onload = () => {
      setCustomFileAttachment({ filename: file.name, content: reader.result.split(',')[1] });
    };
    reader.readAsDataURL(file);
  };

  const addCustomEmailToRecipients = () => {
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!customEmail.trim() || !emailRegex.test(customEmail)) {
      toast({ title: "Fehler", description: "Bitte geben Sie eine gültige E-Mail-Adresse ein", variant: "destructive" });
      return;
    }
    if (!recipientEmails.includes(customEmail.trim())) {
      setRecipientEmails([...recipientEmails, customEmail.trim()]);
    }
    setCustomEmail('');
  };

  const removeRecipientEmail = (email) => {
    setRecipientEmails(recipientEmails.filter(e => e !== email));
    const supplier = suppliers.find(s => (s.email_orders || s.email_inquiries || s.email) === email);
    if (supplier) {
      setSelectedSuppliers(prev => prev.filter(id => id !== supplier.id));
    }
  };

  const toggleAttachmentSelection = (attachmentId) => {
    setSelectedAttachments(prev => prev.includes(attachmentId) ? prev.filter(id => id !== attachmentId) : [...prev, attachmentId]);
  };

  const sendOrderEmail = async () => {
    if (recipientEmails.length === 0) {
      toast({ title: "Fehler", description: "Bitte wählen Sie mindestens einen Empfänger aus", variant: "destructive" });
      return;
    }
    setSendingEmail(true);
    try {
      // **Eine** Mail an alle Empfänger, die sich damit gegenseitig sehen.
      // Gefahrlos, weil eine Bestellung an genau **einen** Lieferanten geht;
      // die Einkaufsanfrage gruppiert dagegen je Lieferant (CLAUDE.md §5.9b).
      await apiClient.post(`/purchase-orders/${orderId}/send-email`, {
        recipient_emails: recipientEmails,
        subject: emailForm.subject,
        message: emailForm.message,
        language: emailLanguage,
        attachment_ids: selectedAttachments,
        selected_file_ids: printFiles.selectedIds,
        custom_attachment: customFileAttachment
      });
      const extras = [];
      if (printFiles.selectedIds.length > 0) extras.push(`${printFiles.selectedIds.length} Druckdatei(en)`);
      if (selectedAttachments.length > 0) extras.push(`${selectedAttachments.length} zusätzliche Anlage(n)`);
      const attachmentText = extras.length > 0 ? ` mit ${extras.join(' und ')}` : '';
      toast({ title: "E-Mail gesendet",
              description: `Bestellung ging in einer E-Mail an ${recipientEmails.length} Empfänger${attachmentText}` });
      setShowEmailModal(false);
      loadOrderData();
    } catch (error) {
      console.error('Email error:', error);
      toast({ title: "Fehler", description: error.response?.data?.detail || "E-Mail konnte nicht gesendet werden", variant: "destructive" });
    } finally {
      setSendingEmail(false);
    }
  };

  // Decorated Articles functions
  const openDecorateModal = async (item, index) => {
    setDecorateItemIndex(index);
    const customerId = order?.customer_id;
    try {
      const res = await apiClient.get(`/decorated-articles?customer_id=${customerId}&version=bestellung`);
      setCustomerDecorations(res.data || []);
    } catch { setCustomerDecorations([]); }
    // Template-Schema laden, damit auch die dynamischen Produktfelder
    // schmückbar sind. Die Feldliste braucht auch saveDecoration (source_specs).
    const schema = await loadTemplateSchema(apiClient, item.template_id, item.template_version);
    setDecorateFields(buildDecoratableFields(item, schema, resolveProperty));
    setDecorateForm(item.decorations || {});
    setDecorationName(item.decoration_name || '');
    setShowDecorateModal(true);
  };

  const saveDecoration = async () => {
    setSavingDecoration(true);
    try {
      const item = order.items[decorateItemIndex];
      const customerId = order?.customer_id;
      const customerName = order?.customer_name || '';
      const res = await apiClient.post('/decorated-articles', {
        customer_id: customerId,
        customer_name: customerName,
        article_id: item.article_id,
        article_name: item.article_name,
        variant_id: item.variant_id,
        variant_number: item.variant_number,
        version: 'bestellung',
        decoration_name: decorationName,
        decorations: decorateForm,
        // Originalwerte für den Kundenreiter ("Original → Ergänzung") – fehlten
        // im Bestell-Zweig bisher komplett.
        source_specs: decorateFields.reduce((acc, f) => {
          if (decorateForm[f.key]) acc[f.key] = f.displayValue;
          return acc;
        }, {})
      });
      const updatedItems = [...order.items];
      updatedItems[decorateItemIndex] = {
        ...updatedItems[decorateItemIndex],
        decorated_article_id: res.data.id,
        decorated_number: res.data.decorated_number,
        decoration_name: res.data.decoration_name || decorationName,
        decorations: decorateForm
      };
      await apiClient.put(`/purchase-orders/${orderId}`, { ...order, items: updatedItems });
      await loadOrderData();
      setShowDecorateModal(false);
      toast({ title: "Gespeichert", description: `Schmückung "${decorationName}" erstellt` });
    } catch (error) {
      toast({ title: "Fehler", description: "Konnte nicht gespeichert werden", variant: "destructive" });
    } finally {
      setSavingDecoration(false);
    }
  };

  const resetDecoration = async () => {
    if (!(await confirm('Schmückung wirklich zurücksetzen?'))) return;
    setSavingDecoration(true);
    try {
      const updatedItems = [...order.items];
      updatedItems[decorateItemIndex] = {
        ...updatedItems[decorateItemIndex],
        decorated_article_id: null,
        decorated_number: null,
        decoration_name: null,
        decorations: {}
      };
      await apiClient.put(`/purchase-orders/${orderId}`, { ...order, items: updatedItems });
      await loadOrderData();
      setShowDecorateModal(false);
      toast({ title: "Zurückgesetzt", description: "Schmückung wurde entfernt" });
    } catch (error) {
      toast({ title: "Fehler", description: "Konnte nicht zurückgesetzt werden", variant: "destructive" });
    } finally {
      setSavingDecoration(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div>
      </div>
    );
  }

  if (!order) {
    return (
      <div className="text-center py-12">
        <p className="text-gray-500">Bestellung nicht gefunden</p>
        <Button onClick={() => navigate('/purchase/orders')} className="mt-4">
          Zurück zur Übersicht
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PurchaseOrderHeader
        order={order}
        editing={editing}
        markingOrdered={markingOrdered}
        onNavigateBack={() => navigate('/purchase/orders')}
        onEdit={() => setEditing(true)}
        onCancelEdit={() => { setEditing(false); setEditForm(order); }}
        onSave={saveOrder}
        onOpenEmailModal={openEmailModal}
        onDownloadPDF={downloadPurchaseOrderPDF}
        onMarkOrdered={markAsOrdered}
        onDelete={deleteOrder}
        onShowProjectModal={() => setShowProjectModal(true)}
      />

      {/* Schmal (unter 768 px) eine Spalte, sonst wie bisher zwei Drittel und
          ein Drittel. */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {/* Left Column */}
        <div className="md:col-span-2 space-y-6">
          <OrderDetailsCard
            order={order}
            editing={editing}
            editForm={editForm}
            setEditForm={setEditForm}
            vorgang={vorgaenge[order.project_number]}
          />

          {/* Items */}
          <div className="space-y-4">
            <h3 className="text-lg font-semibold text-gray-900">Positionen</h3>
            {(editing ? editForm.items : order.items)?.map((item, index) => (
              <OrderItemCard
                key={index}
                item={item}
                index={index}
                editing={editing}
                editItem={editing ? editForm.items?.[index] : null}
                suppliers={suppliers}
                productSettings={productSettings}
                resolveProperty={resolveProperty}
                updateItem={updateItem}
                openDecorateModal={openDecorateModal}
                apiClient={apiClient}
                order={order}
                toast={toast}
              />
            ))}
          </div>

          <NotesSection
            order={order}
            editing={editing}
            editForm={editForm}
            setEditForm={setEditForm}
            noteTemplates={noteTemplates}
            showTemplateDropdown={showTemplateDropdown}
            setShowTemplateDropdown={setShowTemplateDropdown}
            insertTemplate={insertTemplate}
            onShowTemplateManager={() => setShowTemplateManager(true)}
          />

          {/* Was beim Angebot vereinbart wurde (CLAUDE.md §5.13) */}
          <LaufzettelKarte apiClient={apiClient} pfad="/purchase-orders" id={order.id} />

          {/* Wohin ist der Beleg gegangen (AUDIT.md #7) */}
          <Versandprotokoll
            apiClient={apiClient}
            pfad="/purchase-orders"
            id={order.id}
            reloadKey={order.updated_at}
          />

          {/* Änderungs-Historie */}
          <AuditLogCard
            log={order.audit_log}
            templateId={order.items?.[0]?.template_id}
            templateVersion={order.items?.[0]?.template_version}
            apiClient={apiClient}
          />

          {/* Interne Notizen */}
          <div className="card border-l-4 border-l-amber-400">
            <div className="card-header">
              <h3 className="card-title text-sm font-semibold text-amber-700">Interne Notizen</h3>
              <span className="text-xs text-amber-600 bg-amber-50 px-2 py-0.5 rounded-full">Nur intern — nicht im PDF</span>
            </div>
            <div className="card-body">
              {editing ? (
                <textarea className="form-input w-full" rows="3" value={editForm?.internal_notes || ''} onChange={(e) => setEditForm({ ...editForm, internal_notes: e.target.value })} data-testid="internal-notes-textarea" placeholder="Interne Anmerkungen zur Bestellung..." />
              ) : (
                <p className="whitespace-pre-wrap text-sm text-gray-600">{order.internal_notes || 'Keine internen Notizen'}</p>
              )}
            </div>
          </div>
        </div>

        {/* Right Column */}
        <div className="space-y-6">
          <CustomerInfoCard order={order} customer={customer} />
          <SupplierInfoCard
            order={order}
            suppliers={suppliers}
            onSupplierChange={changeOrderSupplier}
            saving={savingSupplier}
          />
          <DeliveryDetailsCard
            order={order}
            editing={editing}
            editForm={editForm}
            setEditForm={setEditForm}
          />
        </div>
      </div>

      {/* Modals */}
      {showEmailModal && (
        <EmailModal
          apiClient={apiClient}
          orderId={orderId}
          recipientEmails={recipientEmails}
          suppliers={suppliers}
          customEmail={customEmail}
          setCustomEmail={setCustomEmail}
          emailForm={emailForm}
          setEmailForm={setEmailForm}
          emailLanguage={emailLanguage}
          setEmailLanguage={setEmailLanguage}
          emailAttachments={emailAttachments}
          selectedAttachments={selectedAttachments}
          printFiles={printFiles}
          customFileAttachment={customFileAttachment}
          sendingEmail={sendingEmail}
          onSupplierSelect={onSupplierSelect}
          onAddCustomEmail={addCustomEmailToRecipients}
          onRemoveRecipientEmail={removeRecipientEmail}
          onToggleAttachment={toggleAttachmentSelection}
          onHandleFileAttachment={handleFileAttachment}
          onSetCustomFileAttachment={setCustomFileAttachment}
          onSendEmail={sendOrderEmail}
          onClose={() => setShowEmailModal(false)}
        />
      )}

      {showTemplateManager && (
        <TemplateManagerModal
          noteTemplates={noteTemplates}
          newTemplate={newTemplate}
          setNewTemplate={setNewTemplate}
          editingTemplate={editingTemplate}
          setEditingTemplate={setEditingTemplate}
          onSaveTemplate={saveTemplate}
          onUpdateTemplate={updateTemplate}
          onDeleteTemplate={deleteTemplate}
          onClose={() => setShowTemplateManager(false)}
        />
      )}

      {showDecorateModal && decorateItemIndex !== null && order?.items?.[decorateItemIndex] && (
        <DecorateArticleModal
          order={order}
          decorateItemIndex={decorateItemIndex}
          decorateForm={decorateForm}
          setDecorateForm={setDecorateForm}
          decorationName={decorationName}
          setDecorationName={setDecorationName}
          customerDecorations={customerDecorations}
          savingDecoration={savingDecoration}
          decorateFields={decorateFields}
          onSaveDecoration={saveDecoration}
          onResetDecoration={resetDecoration}
          onClose={() => setShowDecorateModal(false)}
        />
      )}

      {showProjectModal && order.project_number && (
        <ProjectModal projectNumber={order.project_number} onClose={() => setShowProjectModal(false)} />
      )}
    </div>
  );
};

export default PurchaseOrderDetailPage;
