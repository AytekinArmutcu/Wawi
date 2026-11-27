import React, { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate, useSearchParams } from 'react-router-dom';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { useToast } from '../../hooks/use-toast';
import { ArrowLeft, Save, Trash2, CheckCircle, Edit, Package, XCircle, FileDown, Mail, Send, Plus, X, FileText as Template, Settings, Truck, ChevronDown, GitBranch, Copy, Combine } from 'lucide-react';
import { createPropertyResolver } from '../../utils/propertyResolver';
import { checkConversionWarning } from '../../utils/conversionCheck';
import ProjectModal from '../ProjectModal';
import TransportCalculatorModal from './quote/TransportCalculatorModal';
import ApprovalModal from './quote/ApprovalModal';
import RunningSheetModal from './quote/RunningSheetModal';
import EmailModal from './quote/EmailModal';
import DecorateArticleModal from './quote/DecorateArticleModal';
import NoteTemplateManager from './quote/NoteTemplateManager';
import AddPositionModal from './quote/AddPositionModal';
import Versandprotokoll from '../shared/Versandprotokoll';
import { BelegStatus } from '../shared/BelegStatusFeld';
import { useVorgaenge } from '../shared/useVorgaenge';
import QuoteItemCard from './quote/QuoteItemCard';
import { artikelWechsel } from '../shared/artikelWechsel';
import { mitGewicht } from './salesinquiry/InquiryFormHelpers';
import DeliveryAddressBlock from '../shared/DeliveryAddressBlock';
import KundenreferenzFeld from '../shared/KundenreferenzFeld';
import VerkaeuferFeld, { useMitarbeiter } from '../shared/VerkaeuferFeld';
import { recalcTotals as recalcQuoteTotals, frachtbetrag, calcItemTotalFromVariants } from './quote/quoteTotals';
import { positionenAbgleichen } from './quote/zeilenAbgleich';
import { taxFactorFromDocument, taxLabelFromDocument } from '../../utils/taxRate';

import { useConfirm } from '../../hooks/useConfirm';
import { openPdfInNewTab } from '../../utils/downloadFile';
import { ladefehler } from '../../utils/ladefehler';
import { useProduktAuswahl } from '../shared/useProduktAuswahl';
import { klischeeEkMeldung } from '../../utils/klischeeEk';
const SalesQuoteDetailPage = ({ apiClient }) => {
  const { quoteId } = useParams();
  const confirm = useConfirm();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const { toast } = useToast();

  // Summen über `quote/quoteTotals` — dieselbe Stelle wie `QuoteItemCard` und
  // das Neuanlage-Formular. Hier stand bis 2026-09-18 eine zweite, wortgleiche
  // Fassung; die Fracht hätte man dann an beiden nachziehen müssen.
  //
  // `productSettings` und `quote` werden weiter unten deklariert – der Closure
  // greift erst beim Aufruf, also nach dem Rendern.
  const recalcTotals = (items, quoteStatus) => recalcQuoteTotals(
    items, quoteStatus,
    productSettings?.color_count_options,
    taxFactorFromDocument(quote),
    // Frei Haus haengt am Warenwert der neuen Positionen (CLAUDE.md §5.6b).
    frachtbetrag({ ...quote, items }, freiHausSchwelle),
  );

  const [quote, setQuote] = useState(null);
  const vorgaenge = useVorgaenge([quote?.project_number], quote?.status);
  // Auswahl für den Verkäufer (CLAUDE.md §5.11); leer ohne Admin-Recht.
  const mitarbeiter = useMitarbeiter(apiClient, toast);
  // Schlanke Produktauswahl (seit 2026-11-24, CLAUDE.md §5.10): die
  // Positionen brauchen nur die Kennzeichen des Produkts; „Position
  // hinzufügen“ lädt die Artikel des gewählten Produkts über `mitArtikeln`.
  const { produkte: articles, mitArtikeln, laedtArtikel, neuLaden: produkteNeuLaden } = useProduktAuswahl(apiClient, toast);
  const [loading, setLoading] = useState(true);
  const [resolveProperty, setResolveProperty] = useState(() => (v) => v);
  const [editing, setEditing] = useState(false);
  const [editForm, setEditForm] = useState({ items: [] });
  const [productSettings, setProductSettings] = useState(null);
  // Die Frei-Haus-Freigrenze steht in den Geschäftsregeln, nicht in den
  // Produkteinstellungen. Ohne sie rechnete die Vorschau mit der Vorgabe und
  // wiche vom Server ab, sobald jemand die Grenze anpasst.
  const [freiHausSchwelle, setFreiHausSchwelle] = useState(undefined);
  const [weightRules, setWeightRules] = useState(null);

  // Modal visibility states
  const [showTransportModal, setShowTransportModal] = useState(false);
  const [showApprovalModal, setShowApprovalModal] = useState(false);
  const [showRunningSheetModal, setShowRunningSheetModal] = useState(false);
  const [showEmailModal, setShowEmailModal] = useState(false);
  const [showDecorateModal, setShowDecorateModal] = useState(false);
  const [decorateItemIndex, setDecorateItemIndex] = useState(null);
  const [showTemplateManager, setShowTemplateManager] = useState(false);
  const [showAddPositionModal, setShowAddPositionModal] = useState(false);
  const [showProjectModal, setShowProjectModal] = useState(false);

  // Suppliers for variant editing
  const [suppliers, setSuppliers] = useState([]);

  // Notes
  const [noteTemplates, setNoteTemplates] = useState([]);
  const [showTemplateDropdown, setShowTemplateDropdown] = useState(false);

  // Forward menu
  const [showForwardMenu, setShowForwardMenu] = useState(false);
  const forwardMenuRef = useRef(null);

  useEffect(() => {
    loadData();
    loadNoteTemplates();
  }, [quoteId]);

  // Kopien dieses Angebots (Duplizieren oder „Kopie für neue Bestellung"),
  // beim Lesen ermittelt.
  const [kopien, setKopien] = useState([]);
  useEffect(() => {
    setKopien([]);
    apiClient.get(`/sales-quotes/${quoteId}/copies`)
      .then((res) => setKopien(res.data || []))
      .catch(ladefehler(toast, 'Die Kopien des Angebots'));
  }, [quoteId, apiClient, toast]);

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (forwardMenuRef.current && !forwardMenuRef.current.contains(e.target)) setShowForwardMenu(false);
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const loadData = async () => {
    setLoading(true);
    try {
      const [quoteRes, psRes, brRes] = await Promise.all([
        apiClient.get(`/sales-quotes/${quoteId}`),
        apiClient.get('/product-settings').catch(() => ({ data: null })),
        apiClient.get('/business-rules/forms').catch(() => ({ data: null })),
      ]);
      const schwelle = brRes.data?.parcel_shipping?.free_shipping_threshold;
      if (schwelle !== undefined && schwelle !== null) setFreiHausSchwelle(schwelle);
      setWeightRules(brRes.data?.weight_calculation || null);
      const suppRes = await apiClient.get('/suppliers').catch(() => ({ data: [] }));
      setSuppliers(suppRes.data || []);
      setQuote(quoteRes.data);
      setEditForm(quoteRes.data);
      if (psRes.data) {
        setResolveProperty(() => createPropertyResolver(psRes.data));
        setProductSettings(psRes.data);
      }
      const quoteData = quoteRes.data;
      if (quoteData.purchase_inquiry_id && quoteData.items?.some(i => !i.price_calculation)) {
        try {
          const piRes = await apiClient.get(`/purchase-inquiries/${quoteData.purchase_inquiry_id}`);
          const piItems = piRes.data?.items || [];
          const updatedItems = quoteData.items.map((item, idx) => {
            if (!item.price_calculation && piItems[idx]?.price_calculation) {
              return { ...item, price_calculation: piItems[idx].price_calculation };
            }
            return item;
          });
          if (updatedItems.some((item, idx) => item !== quoteData.items[idx])) {
            const updated = { ...quoteData, items: updatedItems };
            setQuote(updated);
            setEditForm(updated);
          }
        } catch (e) { console.error('Varianten-Nachtrag nicht geladen:', e); }
      }
    } catch (error) {
      console.error('Error loading data:', error);
      navigate('/sales/quotes');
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

  const deleteQuote = async () => {
    // Ein Sammelangebot gibt beim Löschen seine Quellen frei (CLAUDE.md §5.1c).
    const quellen = quote.merged_from?.length
      ? ` Die Angebote ${quote.merged_from.join(', ')} werden wieder freigegeben.`
      : '';
    if (!(await confirm(`Angebot ${quote.quote_number} wirklich löschen? Diese Aktion kann nicht rückgängig gemacht werden.${quellen}`))) return;
    try {
      const { data } = await apiClient.delete(`/sales-quotes/${quoteId}`);
      const freigegeben = data?.freigegeben?.length
        ? ` Wieder freigegeben: ${data.freigegeben.join(', ')}.`
        : '';
      toast({ title: "Gelöscht", description: `Angebot ${quote.quote_number} wurde gelöscht.${freigegeben}` });
      navigate('/sales/quotes');
    } catch (error) {
      // Bestellt, zusammengeführt oder mit Folgebelegen: der Server sagt, woran es hängt.
      const grund = error?.response?.data?.detail;
      toast({
        title: "Fehler",
        description: typeof grund === 'string' ? grund : "Angebot konnte nicht gelöscht werden.",
        variant: "destructive",
      });
    }
  };

  const saveQuote = async () => {
    try {
      // Preiszeilen folgen der Position (Preis je Kombination, CLAUDE.md
      // §5.1b): bekommt eine Position ihre ersten Mengen, wird die Zeile
      // ohne Menge zur Zeile der Basismenge (`quote/zeilenAbgleich`).
      const abgleich = positionenAbgleichen(editForm.items, resolveProperty);
      let zuSpeichern = editForm;
      if (abgleich.geaendert) {
        const items = abgleich.items.map((it) => (it.variants?.length
          ? { ...it, total_price: calcItemTotalFromVariants(it, quote?.status) } : it));
        zuSpeichern = { ...editForm, items, ...recalcTotals(items, quote?.status) };
      }
      const { data } = await apiClient.put(`/sales-quotes/${quoteId}`, zuSpeichern);
      // Der Artikel folgt einer geänderten Spezifikation (CLAUDE.md §5.1b);
      // `loadData` übernimmt danach den Stand des Servers samt neuer
      // `variant_id`, sonst schickte ein zweites Speichern den alten Artikel.
      const meldungen = artikelWechsel(quote?.items, data?.items);
      toast({
        title: "Erfolg",
        description: meldungen.length
          ? ["Angebot gespeichert.", ...meldungen].join(' ')
          : "Angebot gespeichert",
      });
      setEditing(false);
      loadData();
    } catch (error) {
      toast({ title: "Fehler", description: "Speichern fehlgeschlagen", variant: "destructive" });
    }
  };

  const rejectQuote = async () => {
    if (!(await confirm('Möchten Sie dieses Angebot wirklich ablehnen?'))) return;
    try {
      await apiClient.put(`/sales-quotes/${quoteId}`, { status: 'rejected' });
      const response = await apiClient.get(`/sales-quotes/${quoteId}`);
      setQuote(response.data);
      setEditForm(response.data);
      toast({ title: "Angebot abgelehnt", description: "Das Angebot wurde als abgelehnt markiert" });
    } catch (error) {
      // Ein zusammengeführtes Angebot wechselt seinen Status nicht (409, §5.1c).
      const grund = error?.response?.data?.detail;
      toast({
        title: "Fehler",
        description: typeof grund === 'string' ? grund : "Ablehnung fehlgeschlagen",
        variant: "destructive",
      });
    }
  };

  // Beleg-PDFs werden im neuen Tab **angezeigt** statt heruntergeladen
  // (`utils/downloadFile.openPdfInNewTab`). Speichern geht aus dem PDF-Viewer.
  const downloadPDF = async () => {
    if (!(await openPdfInNewTab(`/sales-quotes/${quoteId}/pdf`))) {
      toast({ title: "Fehler", description: "PDF konnte nicht geöffnet werden — bitte Popup-Blocker prüfen", variant: "destructive" });
    }
  };

  // Zu einem Angebot gibt es nur einen Bestellsatz (der Server lehnt einen
  // zweiten mit 409 ab, AUDIT.md #12). Ist schon bestellt, wird stattdessen
  // eine Kopie als eigener Vorgang angelegt, neu freigegeben und bestellt
  // (`copy-for-new-order`, seit 2026-10-12).
  const bestehendeBestellungen = async () => {
    try {
      const res = await apiClient.get(`/check-conversions/sales_quote/${quoteId}`);
      return (res.data.existing || []).filter((e) => e.type === 'purchase_order' && e.status !== 'cancelled');
    } catch {
      return []; /* ohne Auskunft der alte Weg - der Server lehnt einen zweiten Bestellsatz ohnehin ab */
    }
  };

  const kopieFuerNeueBestellung = async (bestellungen) => {
    const nummern = bestellungen.map((b) => b.number).join(', ');
    const ok = await confirm({
      title: 'Schon bestellt',
      description: `Zu ${quote.quote_number} gibt es schon die Bestellung ${nummern}.\n\n`
        + 'Als Kopie neu anlegen und bestellen? Die Kopie bekommt eine eigene Angebots- und Projektnummer, '
        + 'wird neu freigegeben, und danach entsteht ihre Bestellung. Am Original ändert sich nichts.',
      confirmText: 'Kopie anlegen',
      cancelText: 'Abbrechen',
    });
    if (!ok) return;
    try {
      const res = await apiClient.post(`/sales-quotes/${quoteId}/copy-for-new-order`);
      toast({ title: 'Kopie angelegt', description: `${res.data.quote_number} (Kopie von ${quote.quote_number}) - bitte freigeben, danach wird bestellt.` });
      navigate(`/sales/quotes/${res.data.id}?freigeben=bestellen`);
    } catch (error) {
      toast({ title: 'Fehler', description: error.response?.data?.detail || 'Kopie konnte nicht angelegt werden', variant: 'destructive' });
    }
  };

  // Nach der Kopie (`?freigeben=bestellen`) den Freigabe-Dialog von selbst
  // öffnen; ist freigegeben, wird gleich bestellt. Das Flag geht sofort aus
  // der URL, sonst käme der Dialog bei jedem Reload wieder.
  const bestellenNachFreigabe = useRef(false);
  useEffect(() => {
    if (!quote || searchParams.get('freigeben') !== 'bestellen') return;
    setSearchParams({}, { replace: true });
    bestellenNachFreigabe.current = true;
    setShowApprovalModal(true);
  }, [quote, searchParams, setSearchParams]);

  const nachFreigabe = async () => {
    if (!bestellenNachFreigabe.current) return;
    bestellenNachFreigabe.current = false;
    await bestellungErzeugen({ zurListe: false });
  };

  const convertToPurchaseOrder = async () => {
    const bestellungen = await bestehendeBestellungen();
    if (bestellungen.length > 0) {
      await kopieFuerNeueBestellung(bestellungen);
      return;
    }
    if (!quote.approved) {
      toast({ title: "Nicht freigegeben", description: "Das Angebot muss zuerst freigegeben werden, bevor es an den Einkauf weitergeleitet werden kann.", variant: "destructive", duration: 5000 });
      return;
    }
    const proceed = await checkConversionWarning(apiClient, 'sales_quote', quoteId, 'eine weitere Bestellung', confirm);
    if (!proceed) return;
    await bestellungErzeugen({ zurListe: true });
  };

  const bestellungErzeugen = async ({ zurListe }) => {
    try {
      const response = await apiClient.post(`/sales-quotes/${quoteId}/convert-to-purchase-order`);
      const data = response.data;
      // Lagerware wird nicht bestellt — der Server überspringt sie und nennt
      // sie hier, damit niemand sie später vergeblich in der Bestellung sucht.
      const skipped = data.skipped_stock_items || [];
      const skippedNote = skipped.length > 0
        ? ` Nicht bestellt (Lagerware): ${skipped.map(s => s.article_name).join(', ')} — über die Auftragsbestätigung auslagern.`
        : '';
      // Klischee-Einkauf unbekannt (§5.4). In derselben Meldung, denn es
      // steht immer nur ein Toast da - ein zweiter verdrängte den ersten.
      const klischee = klischeeEkMeldung(data);
      const klischeeNote = klischee ? ` ${klischee}` : '';
      const duration = (skipped.length || klischee) ? 8000 : undefined;
      if (data.orders && data.orders.length > 1) {
        const details = data.orders.map(o => `${o.order_number} (${o.supplier_name})`).join(', ');
        toast({ title: "Erfolg", description: `${data.orders.length} Bestellungen erstellt: ${details}${skippedNote}${klischeeNote}`, duration });
      } else {
        toast({ title: "Erfolg", description: `Einkaufsbestellung ${data.order_number} erstellt${skippedNote}${klischeeNote}`, duration });
      }
      // Nach der Freigabe einer Kopie bleibt man auf dem neuen Angebot.
      if (zurListe) navigate(`/sales/quotes`);
      else loadData();
    } catch (error) {
      // Der „nur Lagerware"-Fall erklärt sich selbst — die Server-Meldung
      // sagt, wo die Ware stattdessen herkommt.
      toast({
        title: "Fehler",
        description: error.response?.data?.detail || "Konvertierung fehlgeschlagen",
        variant: "destructive",
        duration: 8000,
      });
    }
  };

  // Ohne Rückfrage „trotzdem erstellen": eine zweite AB zum selben Angebot
  // bestätigt dem Kunden denselben Auftrag ein zweites Mal — das lehnt der
  // Server ab und nennt die vorhandene Nummer. Die Meldung wird durchgereicht.
  const convertToConfirmation = async () => {
    try {
      const response = await apiClient.post(`/sales-quotes/${quoteId}/convert-to-confirmation`);
      toast({ title: "Erfolg", description: `Auftragsbestätigung ${response.data.confirmation_number} erstellt` });
      // Enthält das Angebot Lagerware, öffnet die AB den Auslager-Dialog von
      // selbst — mit vorbelegten Mengen. Gebucht wird trotzdem erst auf Klick:
      // eine Bestandsentnahme ohne Bestätigung wäre nicht rückholbar.
      const hatLagerware = (quote?.items || []).some((i) => i.is_stock_item);
      navigate(`/sales/order-confirmations/${response.data.confirmation_id}`
        + (hatLagerware ? '?auslagern=1' : ''));
    } catch (error) {
      toast({
        title: "Fehler",
        description: error.response?.data?.detail || "Konvertierung fehlgeschlagen",
        variant: "destructive",
        duration: 8000,
      });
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
      if (field === 'unit_price') {
        items[index].price_per_1000 = value * 1000;
      }
    }
    const totals = recalcTotals(items, quote?.status);
    setEditForm({ ...editForm, items, ...totals });
  };

  const removePosition = async (index) => {
    const item = (editing ? editForm.items : quote.items)[index];
    if (!(await confirm(`Position ${item.position_number} (${item.article_name}) wirklich entfernen?`))) return;
    const currentItems = editing ? [...editForm.items] : [...quote.items];
    currentItems.splice(index, 1);
    currentItems.forEach((it, i) => { it.position_number = i + 1; });
    const totals = recalcTotals(currentItems, quote?.status);
    if (editing) {
      setEditForm({ ...editForm, items: currentItems, ...totals });
      toast({ title: "Entfernt", description: `Position ${item.article_name} entfernt. Bitte speichern.` });
    } else {
      try {
        await apiClient.put(`/sales-quotes/${quoteId}`, { ...quote, items: currentItems, ...totals });
        toast({ title: "Entfernt", description: `Position ${item.article_name} entfernt.` });
        loadData();
      } catch (error) {
        toast({ title: "Fehler", description: "Position konnte nicht entfernt werden.", variant: "destructive" });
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

  if (loading || !quote) {
    return <div className="flex items-center justify-center h-64"><div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div></div>;
  }

  const displayData = editing ? editForm : quote;

  // Recalculate totals for display (correct variant-based calculation)
  const computedTotals = displayData?.items
    ? recalcTotals(displayData.items, quote?.status)
    : { subtotal: 0, tax_amount: 0, total_amount: 0 };
  const displayTotalAmount = computedTotals.total_amount;
  const displaySubtotal = computedTotals.subtotal;
  const displayTaxAmount = computedTotals.tax_amount;

  return (
    <div className="space-y-6 pb-10">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center space-x-4">
          <Button variant="ghost" size="sm" onClick={() => navigate('/sales/quotes')}>
            <ArrowLeft className="h-4 w-4 mr-2" />Zurück
          </Button>
          <div>
            <h1 className="text-2xl font-bold text-gray-900">Angebot {quote.quote_number}</h1>
            <div className="flex items-center gap-2">
              <p className="text-sm text-gray-500">Kunde: {quote.customer_name}</p>
              {quote.project_number && (
                <button onClick={() => setShowProjectModal(true)} className="inline-flex items-center gap-1 text-xs font-medium text-[#86154B] bg-[#86154B]/10 px-2 py-0.5 rounded-full hover:bg-[#86154B]/20 transition-colors" data-testid="project-number-badge">
                  <GitBranch className="h-3 w-3" />{quote.project_number}
                </button>
              )}
              {quote.copied_from_quote_number && (
                <button
                  onClick={() => quote.copied_from_quote_id && navigate(`/sales/quotes/${quote.copied_from_quote_id}`)}
                  className="inline-flex items-center gap-1 text-xs font-medium text-amber-800 bg-amber-100 px-2 py-0.5 rounded-full hover:bg-amber-200 transition-colors"
                  title="Zum Original springen"
                  data-testid="copied-from-badge"
                >
                  <Copy className="h-3 w-3" />Kopie von {quote.copied_from_quote_number}
                </button>
              )}
              {quote.vorherige_bestellungen?.length > 0 && (
                <span className="inline-flex items-center gap-1 text-xs font-medium text-amber-800 bg-amber-50 border border-amber-200 px-2 py-0.5 rounded-full"
                  title="Interner Hinweis: zum Original gab es schon diese Bestellung" data-testid="vorherige-bestellungen-badge">
                  Vorherige Bestellung: {quote.vorherige_bestellungen.join(', ')}
                </span>
              )}
              {kopien.length > 0 && (
                <span className="inline-flex items-center gap-1 text-xs font-medium text-amber-800 bg-amber-50 px-2 py-0.5 rounded-full" data-testid="kopien-badge">
                  <Copy className="h-3 w-3" />Kopien:
                  {kopien.map((k) => (
                    <button key={k.id} type="button" onClick={() => navigate(`/sales/quotes/${k.id}`)} className="underline hover:text-amber-900">
                      {k.quote_number}
                    </button>
                  ))}
                </span>
              )}
              {/* Sammelangebot: `merged_from` steht am Sammelbeleg,
                  `merged_into` an den Quellen (§5.1c). */}
              {quote.merged_from?.length > 0 && (
                <span
                  className="inline-flex items-center gap-1 text-xs font-medium text-green-800 bg-green-100 px-2 py-0.5 rounded-full"
                  title="Aus diesen Angeboten zusammengeführt"
                  data-testid="merged-from-badge"
                >
                  <Combine className="h-3 w-3" />Sammelangebot aus {quote.merged_from.join(', ')}
                </span>
              )}
              {quote.merged_into && (
                <span
                  className="inline-flex items-center gap-1 text-xs font-medium text-orange-800 bg-orange-100 px-2 py-0.5 rounded-full"
                  data-testid="merged-into-badge"
                >
                  <Combine className="h-3 w-3" />Zusammengeführt in {quote.merged_into}
                </span>
              )}
            </div>
            {quote.merged_into && (
              <p className="text-xs text-orange-700 mt-1">
                Dieses Angebot ist aus dem Ablauf raus — freigegeben und weitergeführt
                wird das Sammelangebot {quote.merged_into}.
              </p>
            )}
          </div>
        </div>
        <div className="flex space-x-2">
          {editing ? (
            <>
              <Button variant="ghost" onClick={() => { setEditing(false); setEditForm(quote); }}>Abbrechen</Button>
              <Button variant="outline" onClick={() => setShowTransportModal(true)} data-testid="transport-calc-btn" className="relative group" title="Transportrechner">
                <Truck className="h-4 w-4" />
                <span className="absolute -bottom-9 left-1/2 -translate-x-1/2 px-2 py-1 bg-gray-800 text-white text-xs rounded whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-50">Transportrechner</span>
              </Button>
              <Button onClick={saveQuote}><Save className="h-4 w-4 mr-2" />Speichern</Button>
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
              {/* Duplizieren: öffnet das Angebotsformular vorbefüllt; die neue
                  Nummer wird erst beim Speichern gezogen. */}
              <Button variant="outline" onClick={() => navigate(`/sales/quotes?duplicate=${quoteId}`)} data-testid="duplicate-quote-btn" className="relative group" title="Duplizieren">
                <Copy className="h-4 w-4" />
                <span className="absolute -bottom-9 left-1/2 -translate-x-1/2 px-2 py-1 bg-gray-800 text-white text-xs rounded whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-50">Duplizieren</span>
              </Button>
              {quote.status !== 'rejected' && (
                <>
                  <Button variant="outline" onClick={() => setShowApprovalModal(true)} data-testid="approve-quote-btn" className={`relative group ${quote.approved ? 'text-green-800 border-green-400 bg-green-100 hover:bg-green-200' : 'text-green-700 border-green-300 bg-green-50 hover:bg-green-100'}`} title={quote.approved ? 'Freigabe anzeigen' : 'Freigeben'}>
                    <CheckCircle className="h-4 w-4" />
                    <span className="absolute -bottom-9 left-1/2 -translate-x-1/2 px-2 py-1 bg-gray-800 text-white text-xs rounded whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-50">{quote.approved ? 'Freigabe anzeigen' : 'Freigeben'}</span>
                  </Button>
                  {quote.approved && (
                    <Button variant="outline" onClick={() => setShowRunningSheetModal(true)} data-testid="running-sheet-btn" className="text-blue-700 border-blue-300 bg-blue-50 hover:bg-blue-100 relative group" title="Laufzettel">
                      <FileDown className="h-4 w-4" />
                      <span className="absolute -bottom-9 left-1/2 -translate-x-1/2 px-2 py-1 bg-gray-800 text-white text-xs rounded whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-50">Laufzettel</span>
                    </Button>
                  )}
                  <Button variant="outline" onClick={rejectQuote} data-testid="reject-quote-btn" className="text-red-700 border-red-300 bg-red-50 hover:bg-red-100 relative group" title="Ablehnen">
                    <XCircle className="h-4 w-4" />
                    <span className="absolute -bottom-9 left-1/2 -translate-x-1/2 px-2 py-1 bg-gray-800 text-white text-xs rounded whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-50">Ablehnen</span>
                  </Button>
                </>
              )}
              {/* Weiterschicken Dropdown */}
              <div className="relative" ref={forwardMenuRef}>
                <Button variant="default" onClick={() => setShowForwardMenu(!showForwardMenu)} data-testid="forward-btn">
                  <Send className="h-4 w-4 mr-2" />
                  Weiterschicken
                  <ChevronDown className={`h-4 w-4 ml-2 transition-transform ${showForwardMenu ? 'rotate-180' : ''}`} />
                </Button>
                {showForwardMenu && (
                  <div className="absolute right-0 mt-2 w-56 bg-white rounded-lg shadow-lg border border-gray-200 z-50">
                    <div className="py-1">
                      {quote.status !== 'rejected' && (
                        <button onClick={() => { setShowForwardMenu(false); convertToPurchaseOrder(); }} className="w-full px-4 py-2.5 text-left text-sm hover:bg-gray-100 flex items-center gap-3" data-testid="forward-to-order-btn">
                          <Package className="h-4 w-4 text-[#86154B]" />
                          <div><div className="font-medium">Einkaufsbestellung</div><div className="text-xs text-gray-500">An Einkauf weiterleiten</div></div>
                        </button>
                      )}
                      <button onClick={() => { setShowForwardMenu(false); convertToConfirmation(); }} className="w-full px-4 py-2.5 text-left text-sm hover:bg-gray-100 flex items-center gap-3" data-testid="forward-to-confirmation-btn">
                        <CheckCircle className="h-4 w-4 text-purple-600" />
                        <div><div className="font-medium">Auftragsbestätigung</div><div className="text-xs text-gray-500">AB erstellen</div></div>
                      </button>
                      <button onClick={() => { setShowForwardMenu(false); setShowEmailModal(true); }} className="w-full px-4 py-2.5 text-left text-sm hover:bg-gray-100 flex items-center gap-3" data-testid="forward-email-btn">
                        <Mail className="h-4 w-4 text-green-600" />
                        <div><div className="font-medium">Per E-Mail senden</div><div className="text-xs text-gray-500">Angebot per Mail verschicken</div></div>
                      </button>
                    </div>
                  </div>
                )}
              </div>
              <Button onClick={() => setEditing(true)} className="relative group" title="Bearbeiten">
                <Edit className="h-4 w-4" />
                <span className="absolute -bottom-9 left-1/2 -translate-x-1/2 px-2 py-1 bg-gray-800 text-white text-xs rounded whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-50">Bearbeiten</span>
              </Button>
              <Button variant="outline" onClick={deleteQuote} data-testid="delete-quote-btn" className="text-red-600 border-red-200 hover:bg-red-50 relative group" title="Löschen">
                <Trash2 className="h-4 w-4" />
                <span className="absolute -bottom-9 left-1/2 -translate-x-1/2 px-2 py-1 bg-gray-800 text-white text-xs rounded whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-50">Löschen</span>
              </Button>
            </>
          )}
        </div>
      </div>

      {/* Status */}
      <div className="card">
        <div className="card-body">
          {/* Eine Reihe mit sieben Spalten: Verkäufer und Kundenreferenz stehen mit
              in der Reihe (seit 2026-11-27, vorher je in einer eigenen Zeile
              darunter). Auf schmalen Bildschirmen bricht die Reihe um. */}
          <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-7 gap-4">
            <div>
              <p className="text-sm text-gray-600">Status</p>
              {editing ? (
                <select className="form-input mt-1" value={editForm.status} onChange={(e) => setEditForm({ ...editForm, status: e.target.value })}>
                  <option value="draft">Entwurf</option>
                  <option value="sent">Versendet</option>
                  <option value="accepted">Angenommen</option>
                  <option value="rejected">Abgelehnt</option>
                </select>
              ) : (
                <>
                  <BelegStatus status={quote.status} stufe={vorgaenge[quote.project_number]} projekt={quote.project_number} belegart="Angebot" form="detail" />
                </>
              )}
            </div>
            <div>
              <p className="text-sm text-gray-600">Freigabe</p>
              <p className={`font-medium mt-1 ${quote.approved ? 'text-green-600' : 'text-gray-400'}`}>
                {quote.approved ? `✓ Freigegeben am ${new Date(quote.approved_at).toLocaleDateString('de-DE')}` : 'Nicht freigegeben'}
              </p>
            </div>
            <div>
              <p className="text-sm text-gray-600">Gesamtbetrag</p>
              <p className="font-bold text-xl text-primary mt-1">{displayTotalAmount?.toFixed(2)} €</p>
            </div>
            <div>
              <p className="text-sm text-gray-600">{taxLabelFromDocument(quote)}</p>
              <p className="font-medium mt-1">{displayTaxAmount?.toFixed(2)} €</p>
            </div>
            <div>
              <p className="text-sm text-gray-600">Transportkosten</p>
              {quote.transport_costs ? (
                <div>
                  <p className="font-bold text-lg text-green-600 mt-1">{quote.transport_costs.toFixed(2)} €</p>
                  {quote.transport_provider && <p className="text-xs text-gray-500">{quote.transport_provider}</p>}
                </div>
              ) : (
                <p className="text-gray-400 mt-1">–</p>
              )}
            </div>
            {/* Verkäufer ≠ Anleger (CLAUDE.md §5.11): steht als Bearbeiter im PDF. */}
            <div className="min-w-0">
              <VerkaeuferFeld value={editing ? editForm.seller_id : quote.seller_id}
                name={quote.seller_name} users={mitarbeiter} editing={editing}
                onChange={(v) => setEditForm(prev => ({ ...prev, seller_id: v }))}
                testId="quote-seller" />
            </div>
            {/* Steht im PDF bei „Ihre Anfrage“ (CLAUDE.md §5.13). */}
            <div className="min-w-0">
              {editing ? (
                <KundenreferenzFeld value={editForm.customer_reference}
                  onChange={(v) => setEditForm(prev => ({ ...prev, customer_reference: v }))}
                  testId="quote-customer-reference" />
              ) : (
                <>
                  <p className="text-sm text-gray-600">Kundenreferenz</p>
                  <p className="font-medium mt-1 break-words" data-testid="quote-customer-reference-anzeige">{quote.customer_reference || '–'}</p>
                </>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Kundeninfos */}
      <DeliveryAddressBlock
        customerId={quote.customer_id}
        customerName={quote.customer_name}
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
          quote={quote}
          quoteId={quoteId}
          apiClient={apiClient}
          toast={toast}
          onUpdateItem={updateItem}
          onRemovePosition={removePosition}
          onOpenDecorate={openDecorateModal}
          onLoadData={loadData}
          suppliers={suppliers}
          lieferantenNotiz
          pdfHinweis
        />
      ))}

      {/* Add Position Button */}
      <div className="flex flex-col items-center gap-1">
        {/* Nicht im Bearbeiten-Modus: die Position geht direkt an den Server
            (POST …/items), das Neuladen danach verwürfe ungespeicherte
            Änderungen, und ein späteres Speichern des Formulars ohne die neue
            Position löschte sie wieder. */}
        <Button
          variant="outline"
          onClick={() => setShowAddPositionModal(true)}
          disabled={editing}
          title={editing ? 'Erst speichern oder abbrechen, dann Position hinzufügen' : undefined}
          data-testid="add-position-btn"
          className="border-dashed border-2 text-gray-500 hover:text-primary hover:border-primary"
        >
          <Plus className="h-4 w-4 mr-2" />
          Position hinzufügen
        </Button>
        {editing && (
          <p className="text-xs text-gray-500" data-testid="add-position-hint">
            Erst speichern oder abbrechen, dann eine Position hinzufügen.
          </p>
        )}
      </div>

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
            <p className="whitespace-pre-wrap">{quote.notes || 'Keine Notizen'}</p>
          )}
        </div>
      </div>

      {/* Wohin ist der Beleg gegangen (AUDIT.md #7) */}
      <Versandprotokoll
        apiClient={apiClient}
        pfad="/sales-quotes"
        id={quote.id}
        reloadKey={quote.updated_at}
      />

      {/* Interne Notizen */}
      <div className="card mt-4 border-l-4 border-l-amber-400">
        <div className="card-header">
          <h3 className="card-title text-sm font-semibold text-amber-700">Interne Notizen</h3>
          <span className="text-xs text-amber-600 bg-amber-50 px-2 py-0.5 rounded-full">Nur intern — nicht im PDF</span>
        </div>
        <div className="card-body">
          {editing ? (
            <textarea className="form-input w-full" rows="3" value={editForm.internal_notes || ''} onChange={(e) => setEditForm({ ...editForm, internal_notes: e.target.value })} data-testid="internal-notes-textarea" placeholder="Interne Anmerkungen zum Angebot..." />
          ) : (
            <p className="whitespace-pre-wrap text-sm text-gray-600">{quote.internal_notes || 'Keine internen Notizen'}</p>
          )}
        </div>
      </div>

      {/* Modals */}
      <NoteTemplateManager show={showTemplateManager} onClose={() => setShowTemplateManager(false)} apiClient={apiClient} toast={toast} onTemplatesChanged={loadNoteTemplates} />
      <ApprovalModal show={showApprovalModal} onClose={() => { setShowApprovalModal(false); bestellenNachFreigabe.current = false; }} quote={quote} quoteId={quoteId} apiClient={apiClient} toast={toast} resolveProperty={resolveProperty} onDataRefresh={loadData}
        productSettings={productSettings} freiHausSchwelle={freiHausSchwelle} onApproved={nachFreigabe} />
      <RunningSheetModal show={showRunningSheetModal} onClose={() => setShowRunningSheetModal(false)} quote={quote} quoteId={quoteId} apiClient={apiClient} toast={toast} resolveProperty={resolveProperty} onDataRefresh={loadData} />
      <EmailModal show={showEmailModal} onClose={() => setShowEmailModal(false)} quote={quote} quoteId={quoteId} apiClient={apiClient} toast={toast} onDataRefresh={loadData} />
      <TransportCalculatorModal show={showTransportModal} onClose={() => setShowTransportModal(false)} quote={quote} quoteId={quoteId} apiClient={apiClient} toast={toast} editing={editing} editForm={editForm} onDataRefresh={loadData} />
      <DecorateArticleModal show={showDecorateModal} onClose={() => { setShowDecorateModal(false); setDecorateItemIndex(null); }} quote={quote} quoteId={quoteId} apiClient={apiClient} toast={toast} resolveProperty={resolveProperty} itemIndex={decorateItemIndex} onDataRefresh={loadData} />
      <AddPositionModal show={showAddPositionModal} onClose={() => setShowAddPositionModal(false)} quote={quote} quoteId={quoteId} apiClient={apiClient} toast={toast} articles={articles} mitArtikeln={mitArtikeln} laedtArtikel={laedtArtikel} productSettings={productSettings} weightRules={weightRules} editForm={editForm}
        onDataRefresh={() => { loadData(); produkteNeuLaden(); }} />
      {showProjectModal && quote.project_number && (
        <ProjectModal projectNumber={quote.project_number} onClose={() => setShowProjectModal(false)} />
      )}
    </div>
  );
};

export default SalesQuoteDetailPage;
