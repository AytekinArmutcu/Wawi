import React, { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useToast } from '../../hooks/use-toast';
import { createPropertyResolver } from '../../utils/propertyResolver';
import { checkConversionWarning } from '../../utils/conversionCheck';
import ProjectModal from '../ProjectModal';
import SalesInquiryHeader from './salesinquiry/SalesInquiryHeader';
import SalesInquiryStatusCard from './salesinquiry/SalesInquiryStatusCard';
import SalesInquiryItemCard from './salesinquiry/SalesInquiryItemCard';
import QuotePreCheckModal from './salesinquiry/QuotePreCheckModal';
import { letzterEinkaufText } from './salesinquiry/letzterEinkauf';

import { useConfirm } from '../../hooks/useConfirm';
import { ladefehler } from '../../utils/ladefehler';
const SalesInquiryDetailPage = ({ apiClient }) => {
  const { inquiryId } = useParams();
  const confirm = useConfirm();
  const navigate = useNavigate();
  const { toast } = useToast();

  const [inquiry, setInquiry] = useState(null);
  const [loading, setLoading] = useState(true);
  const [productSettings, setProductSettings] = useState(null);
  const [resolveProperty, setResolveProperty] = useState(() => (v) => v);
  const [suppliers, setSuppliers] = useState([]);
  const [linkedPurchaseInquiry, setLinkedPurchaseInquiry] = useState(null);

  // UI state
  const [showForwardMenu, setShowForwardMenu] = useState(false);
  const [showProjectModal, setShowProjectModal] = useState(false);
  const [showQuotePreModal, setShowQuotePreModal] = useState(false);
  const [quotePreItems, setQuotePreItems] = useState([]);
  const forwardMenuRef = useRef(null);

  // Close forward menu on outside click
  useEffect(() => {
    const handleClickOutside = (e) => {
      if (forwardMenuRef.current && !forwardMenuRef.current.contains(e.target)) setShowForwardMenu(false);
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const loadInquiry = async () => {
    setLoading(true);
    try {
      const [inquiryRes, settingsRes, suppliersRes] = await Promise.all([
        apiClient.get(`/sales-inquiries/${inquiryId}`),
        apiClient.get('/product-settings').catch(ladefehler(toast, 'Produkteinstellungen', { data: null })),
        apiClient.get('/suppliers')
      ]);
      setInquiry(inquiryRes.data);
      setProductSettings(settingsRes.data);
      setResolveProperty(() => createPropertyResolver(settingsRes.data));
      setSuppliers(suppliersRes.data);

      try {
        const purchaseRes = await apiClient.get('/purchase-inquiries');
        const linked = purchaseRes.data.find(pi => pi.sales_inquiry_id === inquiryId);
        setLinkedPurchaseInquiry(linked || null);
      } catch (e) { console.error('verknuepfte Einkaufsanfrage nicht geladen:', e); }
    } catch (error) {
      toast({ title: "Fehler", description: "Anfrage konnte nicht geladen werden", variant: "destructive" });
      navigate('/sales/inquiries');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadInquiry(); }, [inquiryId]);

  // Actions
  const deleteInquiry = async () => {
    if (!(await confirm('Möchten Sie diese Anfrage wirklich löschen?'))) return;
    try {
      await apiClient.delete(`/sales-inquiries/${inquiryId}`);
      toast({ title: "Erfolg", description: "Anfrage erfolgreich gelöscht" });
      navigate('/sales/inquiries');
    } catch (error) {
      toast({ title: "Fehler", description: error.response?.data?.detail || "Anfrage konnte nicht gelöscht werden", variant: "destructive" });
    }
  };

  const convertToPurchase = async () => {
    const proceed = await checkConversionWarning(apiClient, 'sales_inquiry', inquiryId, 'eine weitere Einkaufsanfrage', confirm);
    if (!proceed) return;
    try {
      await apiClient.post(`/sales-inquiries/${inquiryId}/convert-to-purchase`);
      toast({ title: "Erfolg", description: "Anfrage wurde in Einkauf verschoben" });
      loadInquiry();
    } catch (error) {
      toast({ title: "Fehler", description: error.response?.data?.detail || "Konvertierung fehlgeschlagen", variant: "destructive" });
    }
  };

  const convertToQuote = async () => {
    const proceed = await checkConversionWarning(apiClient, 'sales_inquiry', inquiryId, 'ein weiteres Angebot', confirm);
    if (!proceed) return;
    const items = (inquiry?.items || []).map((item, idx) => ({
      index: idx, position_number: item.position_number || idx + 1,
      article_name: item.article_name || item.variant_number || 'Unbekannt',
      // Der VK wird hier bewusst eingegeben, nie vorbelegt: der gespeicherte
      // Positionspreis war bis 2026-11-25 der Preis der letzten Bestellung,
      // also ein Einkaufspreis. Der steht daneben nur als Hinweis.
      quantity: item.quantity || 0, price_per_1000: '',
      letzter_ek: letzterEinkaufText(item),
      cliche_costs: item.cliche_costs || '', delivery_time_min: item.delivery_time_min || '',
      delivery_time_max: item.delivery_time_max || '', missing: []
    }));
    items.forEach(it => {
      if (!it.quantity) it.missing.push('Menge');
      if (!it.price_per_1000) it.missing.push('Preis/1000');
    });
    setQuotePreItems(items);
    setShowQuotePreModal(true);
  };

  const updateQuotePreItem = (idx, field, value) => {
    setQuotePreItems(prev => {
      const next = [...prev];
      next[idx] = { ...next[idx], [field]: value };
      const missing = [];
      if (!next[idx].quantity) missing.push('Menge');
      if (!next[idx].price_per_1000) missing.push('Preis/1000');
      next[idx].missing = missing;
      return next;
    });
  };

  const confirmConvertToQuote = async () => {
    const hasMissing = quotePreItems.some(it => !it.quantity || !it.price_per_1000);
    if (hasMissing) { toast({ title: "Hinweis", description: "Bitte alle Pflichtfelder ausfüllen", variant: "destructive" }); return; }
    try {
      const updatedItems = inquiry.items.map((item, idx) => {
        const pre = quotePreItems[idx];
        return {
          ...item, quantity: pre.quantity, price_per_1000: pre.price_per_1000,
          cliche_costs: pre.cliche_costs ? parseFloat(pre.cliche_costs) : item.cliche_costs,
          delivery_time_min: pre.delivery_time_min ? parseInt(pre.delivery_time_min) : item.delivery_time_min,
          delivery_time_max: pre.delivery_time_max ? parseInt(pre.delivery_time_max) : item.delivery_time_max
        };
      });
      await apiClient.put(`/sales-inquiries/${inquiryId}`, { ...inquiry, items: updatedItems });
      // Die Preise gehen ausdrücklich mit: ohne sie nimmt der Server keinen
      // gespeicherten Preis, der einem RPT-Preis gleicht (CLAUDE.md §5.1b).
      const response = await apiClient.post(`/sales-inquiries/${inquiryId}/convert-to-quote`, {
        items: inquiry.items.map((item, idx) => ({
          position_number: item.position_number,
          price_per_1000: parseFloat(quotePreItems[idx].price_per_1000) || 0,
        })),
      });
      setShowQuotePreModal(false);
      toast({ title: "Erfolg", description: `Angebot ${response.data.quote_number} erstellt` });
      navigate(`/sales/quotes/${response.data.quote_id}`);
    } catch (error) {
      toast({ title: "Fehler", description: error.response?.data?.detail || "Konvertierung fehlgeschlagen", variant: "destructive" });
    }
  };

  if (loading || !inquiry) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div>
      </div>
    );
  }

  return (
    <div className="space-y-6 pb-10">
      <SalesInquiryHeader
        inquiry={inquiry}
        linkedPurchaseInquiry={linkedPurchaseInquiry}
        showForwardMenu={showForwardMenu}
        setShowForwardMenu={setShowForwardMenu}
        forwardMenuRef={forwardMenuRef}
        onNavigateBack={() => navigate('/sales/inquiries')}
        onEdit={() => navigate(`/sales/inquiries?edit=${inquiryId}`)}
        onDelete={deleteInquiry}
        onConvertToPurchase={convertToPurchase}
        onConvertToQuote={convertToQuote}
        onOpenProjectModal={() => setShowProjectModal(true)}
      />

      <SalesInquiryStatusCard inquiry={inquiry} />

      {inquiry.items?.map((item, index) => (
        <SalesInquiryItemCard
          key={item.id || index}
          item={item}
          index={index}
          resolveProperty={resolveProperty}
          apiClient={apiClient}
          colorCountOptions={productSettings?.color_count_options}
        />
      ))}

      {inquiry.notes && (
        <div className="card">
          <div className="card-header"><h3 className="card-title">Notizen (gehen an Lieferant und Angebot)</h3></div>
          <div className="card-body"><p className="text-gray-900 whitespace-pre-wrap" data-testid="inquiry-notes-text">{inquiry.notes}</p></div>
        </div>
      )}

      {/* Interne Notizen – laufen intern weiter, nie nach außen (CLAUDE.md §5.1d) */}
      {inquiry.internal_notes && (
        <div className="card border-l-4 border-l-amber-400" data-testid="inquiry-internal-notes-card">
          <div className="card-header">
            <h3 className="card-title text-sm font-semibold text-amber-700">Interne Notizen</h3>
            <span className="text-xs text-amber-600 bg-amber-50 px-2 py-0.5 rounded-full">Nur intern – steht in keiner Mail und auf keinem Beleg.</span>
          </div>
          <div className="card-body"><p className="whitespace-pre-wrap text-sm text-gray-600">{inquiry.internal_notes}</p></div>
        </div>
      )}

      {showQuotePreModal && (
        <QuotePreCheckModal
          quotePreItems={quotePreItems}
          updateQuotePreItem={updateQuotePreItem}
          onConfirm={confirmConvertToQuote}
          onClose={() => setShowQuotePreModal(false)}
        />
      )}

      {showProjectModal && inquiry.project_number && (
        <ProjectModal projectNumber={inquiry.project_number} onClose={() => setShowProjectModal(false)} />
      )}
    </div>
  );
};

export default SalesInquiryDetailPage;
