import React, { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate, useSearchParams, Link } from 'react-router-dom';
import { Button } from '../ui/button';
import { useToast } from '../../hooks/use-toast';
import { useProduktAuswahl } from '../shared/useProduktAuswahl';
import { ArrowLeft, Save, Trash2, Edit, FileDown, Mail, Send, ChevronDown, Truck, GitBranch, Settings, FileText as Template, Warehouse } from 'lucide-react';
import { createPropertyResolver } from '../../utils/propertyResolver';
import ProjectModal from '../ProjectModal';
import TransportCalculatorModal from './quote/TransportCalculatorModal';
import EmailModal from './quote/EmailModal';
import NoteTemplateManager from './quote/NoteTemplateManager';
import DecorateArticleModal from './quote/DecorateArticleModal';
import QuoteItemCard from './quote/QuoteItemCard';
import { mitGewicht } from './salesinquiry/InquiryFormHelpers';
import { taxFactorFromDocument, taxLabelFromDocument } from '../../utils/taxRate';
import { frachtbetrag } from './quote/quoteTotals';
import { bestellnummern, bestellnummernText } from './confirmation/bestellnummern';
import { validierungstext } from '../../utils/apiClient';

/**
 * Summen einer Auftragsbestätigung: Waren + Fracht.
 *
 * Steht hier einmal, weil die Seite an drei Stellen neu rechnet — beim Laden,
 * beim Ändern einer Position und beim Entfernen. Die Fracht ist seit
 * 2026-09-18 Teil des Nettobetrags (CLAUDE.md §5.6b); ohne diese Bündelung
 * hätte eine der drei sie verloren, und der **gespeicherte** Betrag wäre
 * falsch: anders als das Angebot rechnet die AB beim Lesen nicht nach.
 *
 * `frachtbetrag` beachtet die Frei-Haus-Freigrenze — dort bleibt
 * `transport_costs` gesetzt, berechnet wird aber nichts.
 */
const summenDerAb = (items, beleg, freiHausSchwelle) => {
  const waren = (items || []).reduce((s, it) => s + (parseFloat(it.total_price) || 0), 0);
  // Frei Haus nach dem Warenwert der (geaenderten) Positionen mit der
  // bestaetigten Menge - dieselbe Regel wie der Server (CLAUDE.md §5.6b).
  const fracht = frachtbetrag({ ...beleg, items }, freiHausSchwelle, { bestaetigt: true });
  const subtotal = Math.round((waren + fracht) * 100) / 100;
  const tax_amount = Math.round(subtotal * taxFactorFromDocument(beleg) * 100) / 100;
  return { subtotal, tax_amount, total_amount: Math.round((subtotal + tax_amount) * 100) / 100 };
};
import DeliveryAddressBlock from '../shared/DeliveryAddressBlock';
import AuditLogCard from '../shared/AuditLogCard';
import Versandprotokoll from '../shared/Versandprotokoll';
import { BelegStatus } from '../shared/BelegStatusFeld';
import { useVorgaenge } from '../shared/useVorgaenge';
import LaufzettelKarte from '../shared/LaufzettelKarte';
import StockPickModal from './confirmation/StockPickModal';

import { useConfirm } from '../../hooks/useConfirm';
import { openPdfInNewTab } from '../../utils/downloadFile';
import { angemeldeterNutzer } from '../../utils/sessionUser';
const OrderConfirmationDetailPage = ({ apiClient }) => {
  const { confirmationId } = useParams();
  // Löschen darf nur ein Admin, und nur ohne Folgebelege (CLAUDE.md §5.5e) –
  // der Server prüft beides, der Knopf steht nur für Admins da.
  const istAdmin = angemeldeterNutzer()?.role === 'admin';
  const confirm = useConfirm();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const { toast } = useToast();

  const [confirmation, setConfirmation] = useState(null);
  const vorgaenge = useVorgaenge([confirmation?.project_number], confirmation?.status);
  // Schlanke Produktauswahl (seit 2026-11-24, CLAUDE.md §5.10): die
  // Positionen brauchen nur die Kennzeichen des Produkts (Material, Druck,
  // Zusatzmaße), nicht seine Artikel.
  const { produkte: articles } = useProduktAuswahl(apiClient, toast);
  const [loading, setLoading] = useState(true);
  const [resolveProperty, setResolveProperty] = useState(() => (v) => v);
  const [productSettings, setProductSettings] = useState(null);
  // Die Freigrenze steht in den Geschäftsregeln, nicht in den Produkteinstellungen.
  const [freiHausSchwelle, setFreiHausSchwelle] = useState(undefined);
  const [weightRules, setWeightRules] = useState(null);
  const [editing, setEditing] = useState(false);
  const [editForm, setEditForm] = useState({ items: [] });
  const [suppliers, setSuppliers] = useState([]);

  // Modal states
  const [showTransportModal, setShowTransportModal] = useState(false);
  const [showEmailModal, setShowEmailModal] = useState(false);
  const [showProjectModal, setShowProjectModal] = useState(false);
  const [showTemplateManager, setShowTemplateManager] = useState(false);
  const [showDecorateModal, setShowDecorateModal] = useState(false);
  const [decorateItemIndex, setDecorateItemIndex] = useState(null);
  // Lagerware: wird nicht bestellt, sondern hier aus dem eigenen Lager entnommen
  const [showStockPickModal, setShowStockPickModal] = useState(false);
  const [stockPickSubmitting, setStockPickSubmitting] = useState(false);

  // Notes
  const [noteTemplates, setNoteTemplates] = useState([]);
  const [showTemplateDropdown, setShowTemplateDropdown] = useState(false);

  // Send menu
  const [showSendMenu, setShowSendMenu] = useState(false);
  const sendMenuRef = useRef(null);

  useEffect(() => {
    loadData();
    loadNoteTemplates();
  }, [confirmationId]);

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (sendMenuRef.current && !sendMenuRef.current.contains(e.target)) setShowSendMenu(false);
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const loadData = async () => {
    setLoading(true);
    try {
      const [confRes, psRes, brRes] = await Promise.all([
        apiClient.get(`/order-confirmations/${confirmationId}`),
        apiClient.get('/product-settings').catch(() => ({ data: null })),
        apiClient.get('/business-rules/forms').catch(() => ({ data: null })),
      ]);
      const suppRes = await apiClient.get('/suppliers').catch(() => ({ data: [] }));
      setSuppliers(suppRes.data || []);
      const schwelle = brRes.data?.parcel_shipping?.free_shipping_threshold;
      if (schwelle !== undefined && schwelle !== null) setFreiHausSchwelle(schwelle);
      setWeightRules(brRes.data?.weight_calculation || null);
      const data = confRes.data;
      if (!data.subtotal) {
        Object.assign(data, summenDerAb(data.items || [], data, schwelle));
      }
      setConfirmation(data);
      setEditForm(data);
      if (psRes.data) {
        setResolveProperty(() => createPropertyResolver(psRes.data));
        setProductSettings(psRes.data);
      }
    } catch (error) {
      console.error('Error loading data:', error);
      navigate('/sales/order-confirmations');
    } finally {
      setLoading(false);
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

  const saveConfirmation = async () => {
    try {
      await apiClient.put(`/order-confirmations/${confirmationId}`, editForm);
      toast({ title: "Erfolg", description: "Auftragsbestätigung gespeichert" });
      setEditing(false);
      loadData();
    } catch (error) {
      // Der Server lehnt z. B. ab, wenn waehrend des Bearbeitens ausgelagert
      // wurde, und sagt, was zu tun ist (AUDIT.md #62).
      const detail = error?.response?.data?.detail;
      toast({ title: "Fehler", description: typeof detail === "string" ? detail : "Speichern fehlgeschlagen", variant: "destructive" });
    }
  };

  // Beleg-PDFs werden im neuen Tab **angezeigt** statt heruntergeladen
  // (`utils/downloadFile.openPdfInNewTab`). Speichern geht aus dem PDF-Viewer.
  const downloadPDF = async () => {
    if (!(await openPdfInNewTab(`/order-confirmations/${confirmationId}/pdf`))) {
      toast({ title: "Fehler", description: "PDF konnte nicht geöffnet werden — bitte Popup-Blocker prüfen", variant: "destructive" });
    }
  };

  const deleteConfirmation = async () => {
    if (!(await confirm(`Auftragsbestätigung ${confirmation.confirmation_number} wirklich löschen? Diese Aktion kann nicht rückgängig gemacht werden.`))) return;
    try {
      await apiClient.delete(`/order-confirmations/${confirmationId}`);
      toast({ title: "Gelöscht", description: `Auftragsbestätigung ${confirmation.confirmation_number} wurde gelöscht.` });
      navigate('/sales/order-confirmations');
    } catch (error) {
      // Mit Folgebelegen, Entnahmen oder bestellter Bestellung: der Server sagt, woran es hängt.
      const grund = error?.response?.data?.detail;
      toast({
        title: "Fehler",
        description: typeof grund === 'string' ? grund : "Auftragsbestätigung konnte nicht gelöscht werden.",
        variant: "destructive",
      });
    }
  };

  // Lagerware wird nicht bestellt: nach der Freigabe wird sie hier aus dem
  // eigenen Lager entnommen und landet direkt in der Pickliste beim Kunden.
  // Teilmengen sind erlaubt, der Aufruf ist deshalb wiederholbar.
  const stockItems = (confirmation?.items || []).filter((i) => i.is_stock_item);
  const hasStockItems = stockItems.length > 0;
  // Was von der Lagerware noch aussteht. Ist nichts mehr offen, gibt es im
  // Dialog nichts zu tun — der Knopf wird gesperrt und sagt das selbst, statt
  // den Nutzer erst hineinklicken zu lassen.
  const stockOpen = stockItems.reduce(
    (n, i) => n + Math.max(0, (i.quantity || 0) - (i.picked_quantity || 0)), 0);
  const stockPicked = stockItems.reduce((n, i) => n + (i.picked_quantity || 0), 0);
  const stockDone = hasStockItems && stockOpen === 0;

  // Direkt nach der Umwandlung (`?auslagern=1`) den Auslager-Dialog von selbst
  // öffnen — die Mengen sind dort bereits vorbelegt. Vorher musste man daran
  // denken, den Knopf zu suchen; die Lagerware blieb sonst still liegen.
  //
  // Bewusst kein automatisches Buchen: die Entnahme ist eine Bestandsbewegung
  // und nur über „Menge korrigieren" wieder geradezuziehen.
  const autoPickDone = useRef(false);
  useEffect(() => {
    if (autoPickDone.current || !confirmation) return;
    if (searchParams.get('auslagern') !== '1') return;
    autoPickDone.current = true;
    // Flag sofort aus der URL nehmen, sonst käme der Dialog bei jedem Reload
    // und nach jedem Zurück-Navigieren erneut.
    setSearchParams({}, { replace: true });
    if (hasStockItems && stockOpen > 0) setShowStockPickModal(true);
  }, [confirmation, searchParams, hasStockItems, stockOpen, setSearchParams]);

  const confirmStockPick = async (payload) => {
    setStockPickSubmitting(true);
    try {
      const res = await apiClient.post(`/order-confirmations/${confirmationId}/pick-stock`, payload);
      const results = res.data.results || [];
      const failed = results.filter((r) => !r.ok);
      // Ein Teilerfolg darf nicht wie ein voller klingen: reichte der Bestand
      // nicht, bleibt ein Rest offen und muss nachbestellt werden.
      const rest = results.reduce((n, r) => n + (r.shortfall || 0), 0);
      const teilweise = res.data.success && (rest > 0 || failed.length > 0);
      toast({
        title: !res.data.success ? 'Nicht ausgelagert'
          : teilweise ? 'Teilweise ausgelagert' : 'Ausgelagert',
        description: res.data.message,
        variant: res.data.success ? undefined : 'destructive',
        duration: (failed.length || rest) ? 8000 : undefined,
      });
      setShowStockPickModal(false);
      loadData();
    } catch (error) {
      // „Auslagern fehlgeschlagen" allein sagt nichts. Die drei Fälle sind
      // grundverschieden und brauchen verschiedene Reaktionen: eine fachliche
      // Ablehnung (detail), ein Serverfehler (Status) oder gar keine Antwort
      // (Backend nicht erreichbar / neu gestartet).
      // Eine Validierungsliste mit Feldnamen aus `detail_liste` (`apiClient`).
      const { detail, detail_liste: liste } = error.response?.data || {};
      const message = liste ? validierungstext(liste, { mitFeld: true })
        : typeof detail === 'string' ? detail
        : error.response
          ? `Server antwortete mit ${error.response.status} ${error.response.statusText || ''}`.trim()
          : `Keine Antwort vom Server – ${error.message}`;
      toast({ title: 'Auslagern fehlgeschlagen', description: message, variant: 'destructive', duration: 10000 });
      // Für die Fehlersuche im Browser
      console.error('pick-stock fehlgeschlagen', error.response?.status, error.response?.data || error.message);
    } finally {
      setStockPickSubmitting(false);
    }
  };

  const updateItem = (index, field, value) => {
    const items = [...editForm.items];
    // Maß oder Material geändert: Gewicht/1000 aus den Geschäftsregeln.
    items[index] = mitGewicht({ ...items[index], [field]: value }, field, weightRules);
    if (field === 'quantity' || field === 'unit_price') {
      const qty = field === 'quantity' ? value : items[index].quantity;
      const price = field === 'unit_price' ? value : items[index].unit_price;
      items[index].total_price = qty * price;
      if (field === 'unit_price') items[index].price_per_1000 = value * 1000;
    }
    setEditForm({ ...editForm, items, ...summenDerAb(items, confirmation, freiHausSchwelle) });
  };

  const removePosition = async (index) => {
    const item = (editing ? editForm.items : confirmation.items)[index];
    if (!(await confirm(`Position ${item.position_number} (${item.article_name}) wirklich entfernen?`))) return;
    const currentItems = editing ? [...editForm.items] : [...confirmation.items];
    currentItems.splice(index, 1);
    currentItems.forEach((it, i) => { it.position_number = i + 1; });
    const { subtotal, tax_amount, total_amount } =
      summenDerAb(currentItems, confirmation, freiHausSchwelle);
    if (editing) {
      setEditForm({ ...editForm, items: currentItems, subtotal, tax_amount, total_amount });
      toast({ title: "Entfernt", description: `Position ${item.article_name} entfernt. Bitte speichern.` });
    } else {
      try {
        await apiClient.put(`/order-confirmations/${confirmationId}`, { ...confirmation, items: currentItems, subtotal, tax_amount, total_amount });
        toast({ title: "Entfernt", description: `Position ${item.article_name} entfernt.` });
        loadData();
      } catch (error) {
        // Eine bereits ausgelagerte Position laesst sich nicht entfernen; der
        // Server nennt Position und Menge (AUDIT.md #62).
        const detail = error?.response?.data?.detail;
        toast({ title: "Fehler", description: typeof detail === "string" ? detail : "Position konnte nicht entfernt werden.", variant: "destructive" });
      }
    }
  };

  const insertTemplate = (templateText) => {
    const currentNotes = editForm.notes || '';
    const newNotes = currentNotes ? `${currentNotes}\n\n${templateText}` : templateText;
    setEditForm({ ...editForm, notes: newNotes });
    setShowTemplateDropdown(false);
  };

  const openDecorateModal = (item, index) => {
    setDecorateItemIndex(index);
    setShowDecorateModal(true);
  };

  if (loading || !confirmation) {
    return <div className="flex items-center justify-center h-64"><div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div></div>;
  }

  const displayData = editing ? editForm : confirmation;
  const saveEndpoint = `/order-confirmations/${confirmationId}`;

  return (
    <div className="space-y-6 pb-10">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center space-x-4">
          <Button variant="ghost" size="sm" onClick={() => navigate('/sales/order-confirmations')}>
            <ArrowLeft className="h-4 w-4 mr-2" />Zurück
          </Button>
          <div>
            <h1 className="text-2xl font-bold text-gray-900">Auftragsbestätigung {confirmation.confirmation_number}</h1>
            <div className="flex items-center gap-2">
              <p className="text-sm text-gray-500">
                Kunde: {confirmation.customer_name}
                {confirmation.quote_number && (
                  <> | Angebot: <Link to={`/sales/quotes/${confirmation.sales_quote_id}`} className="text-primary hover:underline">{confirmation.quote_number}</Link></>
                )}
                {/* Alle Bestellungen der AB (eine AB je Angebot, CLAUDE.md §5.5e). */}
                {bestellnummern(confirmation).length > 0 && (
                  <span data-testid="ab-bestellungen">
                    {' | '}{bestellnummern(confirmation).length > 1 ? 'Bestellungen' : 'Bestellung'}: {bestellnummernText(confirmation)}
                  </span>
                )}
              </p>
              {confirmation.project_number && (
                <button onClick={() => setShowProjectModal(true)} className="inline-flex items-center gap-1 text-xs font-medium text-[#86154B] bg-[#86154B]/10 px-2 py-0.5 rounded-full hover:bg-[#86154B]/20 transition-colors" data-testid="project-number-badge">
                  <GitBranch className="h-3 w-3" />{confirmation.project_number}
                </button>
              )}
            </div>
          </div>
        </div>
        <div className="flex space-x-2">
          {editing ? (
            <>
              <Button variant="ghost" onClick={() => { setEditing(false); setEditForm(confirmation); }}>Abbrechen</Button>
              <Button variant="outline" onClick={() => setShowTransportModal(true)} data-testid="transport-calc-btn" className="relative group" title="Transportrechner">
                <Truck className="h-4 w-4" />
                <span className="absolute -bottom-9 left-1/2 -translate-x-1/2 px-2 py-1 bg-gray-800 text-white text-xs rounded whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-50">Transportrechner</span>
              </Button>
              <Button onClick={saveConfirmation}><Save className="h-4 w-4 mr-2" />Speichern</Button>
            </>
          ) : (
            <>
              <Button variant="outline" onClick={downloadPDF} data-testid="download-pdf-btn" className="relative group" title="PDF herunterladen">
                <FileDown className="h-4 w-4" />
                <span className="absolute -bottom-9 left-1/2 -translate-x-1/2 px-2 py-1 bg-gray-800 text-white text-xs rounded whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-50">PDF</span>
              </Button>
              <Button variant="outline" onClick={() => setShowTransportModal(true)} data-testid="transport-calc-btn" className="relative group" title="Transportrechner">
                <Truck className="h-4 w-4" />
                <span className="absolute -bottom-9 left-1/2 -translate-x-1/2 px-2 py-1 bg-gray-800 text-white text-xs rounded whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-50">Transportrechner</span>
              </Button>
              {hasStockItems && (
                // Tooltip am **umschließenden** Element: ein `disabled`-Button
                // feuert in den meisten Browsern keine Hover-Events, `title`
                // und `group-hover` blieben daran unsichtbar.
                <span
                  className="relative group inline-block"
                  title={stockDone
                    ? `Bereits vollständig ausgelagert (${stockPicked.toLocaleString('de-DE')} Stk.)`
                    : `Noch ${stockOpen.toLocaleString('de-DE')} Stk. auszulagern`}
                >
                  <Button
                    variant="outline"
                    onClick={() => setShowStockPickModal(true)}
                    disabled={stockDone}
                    data-testid="confirmation-stock-pick-btn"
                  >
                    <Warehouse className="h-4 w-4 mr-2" />
                    {/* Der Zustand steht im Knopf selbst — sonst wäre nach dem
                        Sperren nirgends mehr ablesbar, was ausgelagert wurde. */}
                    {stockDone ? 'Lagerware ausgelagert' : 'Lagerware auslagern'}
                  </Button>
                  <span className="absolute -bottom-9 left-1/2 -translate-x-1/2 px-2 py-1 bg-gray-800 text-white text-xs rounded whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-50">
                    {stockDone
                      ? `Bereits vollständig ausgelagert (${stockPicked.toLocaleString('de-DE')} Stk.)`
                      : `Noch ${stockOpen.toLocaleString('de-DE')} Stk. auszulagern`}
                  </span>
                </span>
              )}
              {/* Senden Dropdown */}
              <div className="relative" ref={sendMenuRef}>
                <Button variant="default" onClick={() => setShowSendMenu(!showSendMenu)} data-testid="send-btn">
                  <Send className="h-4 w-4 mr-2" />
                  Senden
                  <ChevronDown className={`h-4 w-4 ml-2 transition-transform ${showSendMenu ? 'rotate-180' : ''}`} />
                </Button>
                {showSendMenu && (
                  <div className="absolute right-0 mt-2 w-56 bg-white rounded-lg shadow-lg border border-gray-200 z-50">
                    <div className="py-1">
                      <button onClick={() => { setShowSendMenu(false); setShowEmailModal(true); }} className="w-full px-4 py-2.5 text-left text-sm hover:bg-gray-100 flex items-center gap-3" data-testid="send-email-btn">
                        <Mail className="h-4 w-4 text-green-600" />
                        <div><div className="font-medium">Per E-Mail senden</div><div className="text-xs text-gray-500">AB per Mail verschicken</div></div>
                      </button>
                    </div>
                  </div>
                )}
              </div>
              <Button onClick={() => setEditing(true)} className="relative group" title="Bearbeiten">
                <Edit className="h-4 w-4" />
                <span className="absolute -bottom-9 left-1/2 -translate-x-1/2 px-2 py-1 bg-gray-800 text-white text-xs rounded whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-50">Bearbeiten</span>
              </Button>
              {istAdmin && (
                <Button variant="outline" onClick={deleteConfirmation} data-testid="delete-confirmation-btn" className="text-red-600 border-red-200 hover:bg-red-50 relative group" title="Löschen">
                  <Trash2 className="h-4 w-4" />
                  <span className="absolute -bottom-9 left-1/2 -translate-x-1/2 px-2 py-1 bg-gray-800 text-white text-xs rounded whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-50">Löschen</span>
                </Button>
              )}
            </>
          )}
        </div>
      </div>

      {/* Status Card */}
      <div className="card">
        <div className="card-body">
          <div className="grid grid-cols-5 gap-4">
            <div>
              <p className="text-sm text-gray-600">Status</p>
              {editing ? (
                <select className="form-input mt-1" value={editForm.status} onChange={(e) => setEditForm({ ...editForm, status: e.target.value })}>
                  <option value="draft">Entwurf</option>
                  <option value="confirmed">Bestätigt</option>
                  <option value="sent">Versendet</option>
                  <option value="cancelled">Storniert</option>
                </select>
              ) : (
                <>
                  <BelegStatus status={confirmation.status} stufe={vorgaenge[confirmation.project_number]} projekt={confirmation.project_number} belegart="AB" form="detail" />
                </>
              )}
            </div>
            <div>
              <p className="text-sm text-gray-600">Erstellt am</p>
              <p className="font-medium mt-1">{confirmation.created_at ? new Date(confirmation.created_at).toLocaleDateString('de-DE') : '-'}</p>
            </div>
            <div>
              <p className="text-sm text-gray-600">Gesamtbetrag</p>
              <p className="font-bold text-xl text-primary mt-1">{displayData.total_amount?.toFixed(2)} €</p>
            </div>
            <div>
              <p className="text-sm text-gray-600">{taxLabelFromDocument(confirmation)}</p>
              <p className="font-medium mt-1">{displayData.tax_amount?.toFixed(2)} €</p>
            </div>
            <div>
              <p className="text-sm text-gray-600">Transportkosten</p>
              {confirmation.transport_costs ? (
                <div>
                  <p className="font-bold text-lg text-green-600 mt-1">{confirmation.transport_costs.toFixed(2)} €</p>
                  {confirmation.transport_provider && <p className="text-xs text-gray-500">{confirmation.transport_provider}</p>}
                </div>
              ) : (
                <p className="text-gray-400 mt-1">–</p>
              )}
            </div>
          </div>
          {/* Verkäufer: folgt dem Angebot, hier nur Anzeige (CLAUDE.md §5.11). */}
          <div className="mt-4">
            <p className="text-sm text-gray-600">Verkäufer</p>
            <p className="font-medium mt-1" data-testid="confirmation-seller">{confirmation.seller_name || '–'}</p>
          </div>
        </div>
      </div>

      {/* Kundeninfos */}
      <DeliveryAddressBlock
        customerId={confirmation.customer_id}
        customerName={confirmation.customer_name}
        selectedAddress={displayData.delivery_address}
        onAddressChange={(addr) => setEditForm(prev => ({ ...prev, delivery_address: addr }))}
        paymentTerms={displayData.payment_terms}
        deliveryTerms={displayData.delivery_terms}
        onPaymentTermsChange={(val) => setEditForm(prev => ({ ...prev, payment_terms: val }))}
        onDeliveryTermsChange={(val) => setEditForm(prev => ({ ...prev, delivery_terms: val }))}
        apiClient={apiClient}
        toast={toast}
        editing={editing}
      />

      {/* Items */}
      {displayData.items?.map((item, index) => (
        <QuoteItemCard
          key={item.id || index}
          freiHausSchwelle={freiHausSchwelle}
          articles={articles}
          item={item}
          index={index}
          editing={editing}
          editItem={editForm.items?.[index]}
          editForm={editForm}
          setEditForm={setEditForm}
          resolveProperty={resolveProperty}
          productSettings={productSettings}
          quote={confirmation}
          quoteId={confirmationId}
          apiClient={apiClient}
          toast={toast}
          onUpdateItem={updateItem}
          onRemovePosition={removePosition}
          onOpenDecorate={openDecorateModal}
          onLoadData={loadData}
          suppliers={suppliers}
          saveEndpoint={saveEndpoint}
          hidePriceCategories
        />
      ))}

      {/* Was beim Angebot vereinbart wurde (CLAUDE.md §5.13) */}
      <LaufzettelKarte apiClient={apiClient} pfad="/order-confirmations" id={confirmation.id} />

      {/* Wohin ist der Beleg gegangen (AUDIT.md #7) */}
      <Versandprotokoll
        apiClient={apiClient}
        pfad="/order-confirmations"
        id={confirmation.id}
        reloadKey={confirmation.updated_at}
      />

      {/* Änderungs-Historie */}
      <AuditLogCard
        log={confirmation.audit_log}
        templateId={confirmation.items?.[0]?.template_id}
        templateVersion={confirmation.items?.[0]?.template_version}
        apiClient={apiClient}
      />

      {/* Notizen */}
      <div className="card">
        <div className="card-header flex justify-between items-center">
          <h3 className="card-title">Notizen</h3>
          {editing && (
            <div className="flex gap-2">
              <div className="relative">
                <Button variant="outline" size="sm" onClick={() => setShowTemplateDropdown(!showTemplateDropdown)} data-testid="template-dropdown-btn">
                  <Template className="h-4 w-4 mr-1" />
                  Vorlage einfügen
                </Button>
                {showTemplateDropdown && (
                  <div className="absolute right-0 top-full mt-1 bg-white border rounded-lg shadow-lg z-50 min-w-[300px] max-h-[300px] overflow-y-auto">
                    {noteTemplates.filter(t => t.is_active).length === 0 ? (
                      <div className="p-3 text-gray-500 text-sm">Keine Vorlagen vorhanden</div>
                    ) : (
                      noteTemplates.filter(t => t.is_active).map(template => (
                        <button key={template.id} className="w-full text-left px-3 py-2 hover:bg-gray-100 border-b last:border-b-0" onClick={() => insertTemplate(template.text)} data-testid={`template-option-${template.id}`}>
                          <div className="font-medium text-sm">{template.name}</div>
                          <div className="text-xs text-gray-500 truncate">{template.text.substring(0, 60)}...</div>
                        </button>
                      ))
                    )}
                  </div>
                )}
              </div>
              <Button variant="ghost" size="sm" onClick={() => setShowTemplateManager(true)} data-testid="manage-templates-btn">
                <Settings className="h-4 w-4" />
              </Button>
            </div>
          )}
        </div>
        <div className="card-body">
          {editing ? (
            <textarea className="form-input w-full" rows="4" value={editForm.notes || ''} onChange={(e) => setEditForm({ ...editForm, notes: e.target.value })} data-testid="notes-textarea" />
          ) : (
            <p className="whitespace-pre-wrap">{confirmation.notes || 'Keine Notizen'}</p>
          )}
        </div>
      </div>

      {/* Interne Notizen */}
      <div className="card mt-4 border-l-4 border-l-amber-400">
        <div className="card-header">
          <h3 className="card-title text-sm font-semibold text-amber-700">Interne Notizen</h3>
          <span className="text-xs text-amber-600 bg-amber-50 px-2 py-0.5 rounded-full">Nur intern — nicht im PDF</span>
        </div>
        <div className="card-body">
          {editing ? (
            <textarea className="form-input w-full" rows="3" value={editForm.internal_notes || ''} onChange={(e) => setEditForm({ ...editForm, internal_notes: e.target.value })} data-testid="internal-notes-textarea" placeholder="Interne Anmerkungen zur Auftragsbestätigung..." />
          ) : (
            <p className="whitespace-pre-wrap text-sm text-gray-600">{confirmation.internal_notes || 'Keine internen Notizen'}</p>
          )}
        </div>
      </div>

      {/* Modals */}
      <NoteTemplateManager show={showTemplateManager} onClose={() => setShowTemplateManager(false)} apiClient={apiClient} toast={toast} onTemplatesChanged={loadNoteTemplates} />
      <EmailModal show={showEmailModal} onClose={() => setShowEmailModal(false)} quote={confirmation} quoteId={confirmationId} apiClient={apiClient} toast={toast} onDataRefresh={loadData} documentType="confirmation" documentNumber={confirmation.confirmation_number} />
      <TransportCalculatorModal show={showTransportModal} onClose={() => setShowTransportModal(false)} quote={confirmation} quoteId={confirmationId} apiClient={apiClient} toast={toast} editing={editing} editForm={editForm} onDataRefresh={loadData} saveEndpoint={saveEndpoint} bestaetigt />
      <DecorateArticleModal show={showDecorateModal} onClose={() => { setShowDecorateModal(false); setDecorateItemIndex(null); }} quote={confirmation} quoteId={confirmationId} apiClient={apiClient} toast={toast} resolveProperty={resolveProperty} itemIndex={decorateItemIndex} onDataRefresh={loadData} saveEndpoint={saveEndpoint} />
      <StockPickModal
        open={showStockPickModal}
        onClose={() => setShowStockPickModal(false)}
        onConfirm={confirmStockPick}
        apiClient={apiClient}
        confirmationId={confirmationId}
        submitting={stockPickSubmitting}
      />
      {showProjectModal && confirmation.project_number && (
        <ProjectModal projectNumber={confirmation.project_number} onClose={() => setShowProjectModal(false)} />
      )}
    </div>
  );
};

export default OrderConfirmationDetailPage;
