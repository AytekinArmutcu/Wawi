import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useToast } from '../../hooks/use-toast';
import { useProduktAuswahl } from '../shared/useProduktAuswahl';
import { createPropertyResolver } from '../../utils/propertyResolver';
import { checkConversionWarning } from '../../utils/conversionCheck';
import ProjectModal from '../ProjectModal';
import PurchaseInquiryHeader from './inquiry/PurchaseInquiryHeader';
import PurchaseInquiryStatusCard from './inquiry/PurchaseInquiryStatusCard';
import PurchaseInquiryItemCard from './inquiry/PurchaseInquiryItemCard';
import PurchaseInquiryEmailModal from './inquiry/PurchaseInquiryEmailModal';
import PriceCalculationModal from './inquiry/PriceCalculationModal';
import AllCalcModal from './inquiry/AllCalcModal';
import { loadCalcMappings, buildItemCalcDefaults, positionsKalkulation } from './inquiry/calcUtils';
import { preiszeilenDerPosition } from '../shared/preiszeilenErzeugen';
import { fehlendeAngaben, keineAngeboten, mehrereDrucke, zeilenText } from '../shared/preiszeilenGruppen';
import { bearbeitungsPositionen } from './inquiry/bearbeitungsPositionen';
import { meldungOhneVerkaufspreis, zielNachUmwandlung } from './inquiry/ohneVerkaufspreis';
import { angemeldeterNutzer } from '../../utils/sessionUser';
import { variantenZuStaffeln } from './inquiry/variantenZuStaffeln';
import Versandprotokoll from '../shared/Versandprotokoll';

import { useConfirm } from '../../hooks/useConfirm';
import { verbundBereinigt } from './purchase-inquiries/positionenZumSpeichern';
const PurchaseInquiryDetailPage = ({ apiClient }) => {
  const { inquiryId } = useParams();
  const confirm = useConfirm();
  const navigate = useNavigate();
  const { toast } = useToast();

  // Core state
  const [purchaseInquiry, setPurchaseInquiry] = useState(null);
  const [salesInquiry, setSalesInquiry] = useState(null);
  // Läuft die Anfrage auf das eigene Lager? Dann gibt es keinen Kunden, dem man
  // etwas anbietet — und damit den direkten Weg zur Bestellung.
  const [warehouseId, setWarehouseId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(false);
  const [editForm, setEditForm] = useState({ salesItems: [], notes: '', internal_notes: '', status: '' });
  // Schlanke Produktauswahl (seit 2026-11-24, CLAUDE.md §5.10): die
  // Positionen brauchen nur die Kennzeichen des Produkts (Material, Druck,
  // Zusatzmaße), nicht seine Artikel.
  const { produkte: articles } = useProduktAuswahl(apiClient, toast);
  const [suppliers, setSuppliers] = useState([]);
  const [resolveProperty, setResolveProperty] = useState(() => (v) => v);

  // UI state
  const [showForwardMenu, setShowForwardMenu] = useState(false);
  const [showProjectModal, setShowProjectModal] = useState(false);
  const forwardMenuRef = useRef(null);

  // Modal state
  const [showEmailModal, setShowEmailModal] = useState(false);
  const [showPriceCalcModal, setShowPriceCalcModal] = useState(false);
  const [showAllCalcModal, setShowAllCalcModal] = useState(false);
  const [selectedItemForCalc, setSelectedItemForCalc] = useState(null);
  const [colorCountOptions, setColorCountOptions] = useState([]);
  const [productSettings, setProductSettings] = useState(null);
  const [priceCalcForm, setPriceCalcForm] = useState({});
  const [priceCalcResult, setPriceCalcResult] = useState(null);
  const [printCostDefaults, setPrintCostDefaults] = useState([]);
  const [extraBeutelThresholds, setExtraBeutelThresholds] = useState([]);
  const [calcMappings, setCalcMappings] = useState({ materialMappings: [], dieCutMappings: [], druckMappings: [], klebverschlussMappings: [], folientypMappings: [] });
  const [allCalcForms, setAllCalcForms] = useState([]);
  const [allCalcPositionen, setAllCalcPositionen] = useState([]);
  const [selectedItemVariants, setSelectedItemVariants] = useState([]);

  // Close forward menu on outside click
  useEffect(() => {
    const handleClickOutside = (e) => {
      if (forwardMenuRef.current && !forwardMenuRef.current.contains(e.target)) setShowForwardMenu(false);
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  // Load initial data
  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [piRes, suppRes, whRes] = await Promise.all([
        apiClient.get(`/purchase-inquiries/${inquiryId}`),
        apiClient.get('/suppliers'),
        apiClient.get('/customers/internal-warehouse').catch(() => ({ data: null })),
      ]);
      setPurchaseInquiry(piRes.data);
      setWarehouseId(whRes.data?.id || null);
      const suppData = suppRes.data;
      setSuppliers(Array.isArray(suppData) ? suppData : suppData?.suppliers || []);

      // Load linked sales inquiry
      if (piRes.data.sales_inquiry_id) {
        try {
          const siRes = await apiClient.get(`/sales-inquiries/${piRes.data.sales_inquiry_id}`);
          setSalesInquiry(siRes.data);
        } catch { setSalesInquiry(null); }
      }

      // Produkteinstellungen. Verarbeitung und Verpackung (`processing-options`,
      // `packaging-options`) gibt es seit der Ausmistung im Februar 2026 nicht
      // mehr als eigene Listen - sie stehen in den Produkt-Templates. Die Seite
      // fragte beide Endpunkte bis 2026-10-12 trotzdem ab (zwei 404 je Aufruf)
      // und reichte das leere Ergebnis an ein Formular, das es nie las.
      try {
        const psRes = await apiClient.get('/product-settings');
        if (psRes.data) {
          setResolveProperty(() => createPropertyResolver(psRes.data));
          setColorCountOptions(psRes.data.color_count_options || []);
          setProductSettings(psRes.data);
        }
      } catch (e) { console.error('Produkteinstellungen nicht geladen:', e); }
    } catch (error) {
      toast({ title: "Fehler", description: "Daten konnten nicht geladen werden", variant: "destructive" });
    } finally {
      setLoading(false);
    }
  }, [apiClient, inquiryId, toast]);

  useEffect(() => { loadData(); }, [loadData]);

  // Initialize edit form when entering edit mode
  const initializeEditForm = useCallback(() => {
    if (!purchaseInquiry) return;
    // Grundlage sind die Positionen der Einkaufsanfrage, die Verkaufsanfrage
    // ergänzt nur (`bearbeitungsPositionen`). Vorher entstand die Liste aus der
    // Verkaufsanfrage und war ohne sie leer.
    const salesItems = bearbeitungsPositionen(purchaseInquiry, salesInquiry);
    setEditForm({
      salesItems, notes: purchaseInquiry.notes || '',
      internal_notes: purchaseInquiry.internal_notes || '', status: purchaseInquiry.status || 'pending',
    });
  }, [purchaseInquiry, salesInquiry]);

  useEffect(() => { if (editing) initializeEditForm(); }, [editing, initializeEditForm]);

  // Helpers
  const getArticleForItem = (item) => articles.find(a => a.id === item.article_id) || null;

  const calculateMargin = (salesPrice, purchasePrice) => {
    if (!salesPrice || !purchasePrice || salesPrice === 0) return null;
    return ((salesPrice - purchasePrice) / salesPrice * 100).toFixed(1);
  };

  const updateItem = (index, field, value) => {
    setEditForm(prev => {
      const items = [...prev.salesItems];
      items[index] = { ...items[index], [field]: value };
      return { ...prev, salesItems: items };
    });
  };

  const updateItemMultiple = (index, updates) => {
    setEditForm(prev => {
      const items = [...prev.salesItems];
      items[index] = { ...items[index], ...updates };
      return { ...prev, salesItems: items };
    });
  };

  // Upload und Anzeigename liegen in `shared/AttachmentUploader`; hier wird nur
  // noch das fertige Referenz-Array in die Position übernommen.
  const setAttachments = (index, next) => {
    setEditForm(prev => {
      const items = [...prev.salesItems];
      items[index] = { ...items[index], attachments: next };
      return { ...prev, salesItems: items };
    });
  };

  // Save / Delete / Create Quote
  const saveInquiry = async () => {
    try {
      const purchaseItems = editForm.salesItems.map((item, idx) => ({
        id: item.id || purchaseInquiry.items?.[idx]?.id || `item_${Date.now()}_${idx}`,
        position_number: item.position_number, order_number: item.order_number, date: item.date,
        // `price_per_1000` ist hier der VK (`bearbeitungsPositionen`): der der
        // Verkaufsanfrage, ohne sie der der Einkaufsanfrage. Vorher las das nur
        // die Verkaufsanfrage, ohne sie ging 0 an den Server. Kein Rückfall
        // auf `sales_price_per_1000`: `bearbeitungsPositionen` hat es schon
        // geprüft, roh kann es der RPT-Preis sein (seit 2026-11-25).
        quantity: item.quantity || 0, sales_price_per_1000: item.price_per_1000 || 0,
        purchase_price_per_1000: item.purchase_price_per_1000 ? parseFloat(item.purchase_price_per_1000) : null,
        article_id: item.article_id || "unknown", article_name: item.article_name || "Unbekannt",
        variant_id: item.variant_id, variant_number: item.variant_number,
        supplier_id: item.supplier_id, supplier_name: item.supplier_name,
        cliche_costs: item.cliche_costs ? parseFloat(item.cliche_costs) : null,
        delivery_time_min: item.delivery_time_min ? parseInt(item.delivery_time_min) : null,
        delivery_time_max: item.delivery_time_max ? parseInt(item.delivery_time_max) : null,
        // Kern-Spezifikation (bleibt fest) — die Liste muss vollstaendig sein:
        // `PUT /purchase-inquiries` ersetzt `items` komplett, jedes hier fehlende
        // Feld wird aus der Einkaufsanfrage geloescht.
        material: item.material, material_thickness: item.material_thickness,
        material_look: item.material_look,
        print_sides: item.print_sides, color_count: item.color_count,
        print_motif: item.print_motif,
        width: item.width, length: item.length, weight_per_1000: item.weight_per_1000,
        bottom_width: item.bottom_width, bottom_fold: item.bottom_fold,
        header_size: item.header_size, side_pocket: item.side_pocket,
        folds: item.folds, flap: item.flap,
        // Stärke als Zahl, nur vollständige Einträge (`verbundBereinigt`).
        compound_materials: verbundBereinigt(item.compound_materials), material_alternatives: item.material_alternatives || [],
        print_alternatives: item.print_alternatives || [],
        staffed_prices: item.staffed_prices || [],
        group_id: item.group_id ?? null,
        dimension_variants: item.dimension_variants || [],
        // Produkt-Template (dynamische Felder)
        template_id: item.template_id || null,
        template_version: item.template_version || null,
        template_values: item.template_values || {},
        attachments: item.attachments || [], notes: item.notes,
        // Die eigene Kopie der RPT-Angaben samt geändertem Preis (§5.5g).
        rpt_infos: item.rpt_infos || [],
        variants: item.variants || [],
        // Die gespeicherte Preiskalkulation (Häkchen am Knopf „Kalkulation")
        // fehlte in der Liste und ging mit jedem Speichern verloren.
        price_calculation: item.price_calculation ?? null,
      }))
        // Die Varianten folgen den Staffeln: gestrichene Mengen fallen weg,
        // neue bekommen Varianten ohne Preise (`variantenZuStaffeln`).
        .map((p) => variantenZuStaffeln(p, resolveProperty));
      await apiClient.put(`/purchase-inquiries/${inquiryId}`, {
        items: purchaseItems, notes: editForm.notes,
        // Nur intern, nie in der Mail an den Lieferanten (CLAUDE.md §5.1d).
        internal_notes: editForm.internal_notes || null, status: editForm.status,
      });
      toast({ title: "Erfolg", description: "Änderungen gespeichert" });
      setEditing(false);
      loadData();
    } catch (error) {
      toast({ title: "Fehler", description: error.response?.data?.detail || "Speichern fehlgeschlagen", variant: "destructive" });
    }
  };

  const deleteInquiry = async () => {
    if (!(await confirm('Einkaufsanfrage wirklich löschen?'))) return;
    try {
      await apiClient.delete(`/purchase-inquiries/${inquiryId}`);
      toast({ title: "Erfolg", description: "Einkaufsanfrage gelöscht" });
      navigate('/purchase/inquiries');
    } catch (error) {
      toast({ title: "Fehler", description: error.response?.data?.detail || "Löschen fehlgeschlagen", variant: "destructive" });
    }
  };

  const isWarehouseInquiry = Boolean(
    warehouseId && purchaseInquiry?.customer_id === warehouseId);

  /**
   * Direkt bestellen — nur bei Anfragen auf das eigene Lager.
   *
   * Dort gibt es keinen Kunden, dem man etwas anbietet; der Weg übers Angebot
   * wäre eine Zusage an sich selbst. Der Server prüft das noch einmal und lehnt
   * fremde Kunden ab.
   */
  const createOrder = async () => {
    const ohneLieferant = (purchaseInquiry?.items || [])
      .filter((i) => !i.supplier_id)
      .map((i) => i.position_number);
    if (ohneLieferant.length > 0) {
      toast({
        title: 'Lieferant fehlt',
        description: `Ohne Lieferant lässt sich nicht bestellen — Position ${ohneLieferant.join(', ')} ergänzen.`,
        variant: 'destructive', duration: 8000,
      });
      return;
    }
    try {
      const res = await apiClient.post(`/purchase-inquiries/${inquiryId}/convert-to-order`);
      toast({ title: 'Bestellung erstellt', description: res.data.message, duration: 8000 });
      if (res.data.order_id) navigate(`/purchase/orders/${res.data.order_id}`);
      else navigate('/purchase/orders');
    } catch (error) {
      toast({
        title: 'Fehler',
        description: error.response?.data?.detail || 'Bestellung konnte nicht erstellt werden',
        variant: 'destructive', duration: 8000,
      });
    }
  };

  /** Die Preiszeilen einer Einkaufsposition, wie die Karte sie zeigt: die
   *  gespeicherten samt fehlender Kombinationen (Material × Druck × Menge). */
  const abgeglicheneZeilen = (position) => preiszeilenDerPosition(
    position, position?.variants || [], resolveProperty);

  const createQuote = async () => {
    const items = purchaseInquiry?.items || [];
    // Geprüft wird der abgeglichene Satz (CLAUDE.md §5.4): eine neue
    // Alternative ohne gespeicherte Zeile rutscht so nicht ungeprüft durch.
    // Nicht angebotene Zeilen brauchen nichts; eine Position mit Zeilen
    // braucht mindestens eine angebotene. Gespiegelt im Server
    // (`utils/preiszeilen_pflicht`).
    const positionen = bearbeitungsPositionen(purchaseInquiry, salesInquiry);
    const missing = [];
    items.forEach((item, i) => {
      const pos = item.position_number || (i + 1);
      const position = positionen[i] || item;
      const itemVariants = abgeglicheneZeilen(position);
      const fields = [];
      if (itemVariants.length > 0) {
        const mitZeilen = { ...position, variants: itemVariants };
        if (keineAngeboten(mitZeilen)) fields.push('keine Zeile angeboten');
        const mitDruck = mehrereDrucke(position);
        fehlendeAngaben(mitZeilen).forEach(({ zeile, felder }) => {
          const vf = felder.map((f) => (f === 'EK' ? 'EK/1.000' : f));
          fields.push(`${zeilenText(zeile, { mitDruck }, resolveProperty)}: ${vf.join(', ')}`);
        });
      } else {
        // Keine Artikel: Item-Level-Felder prüfen
        if (!item.delivery_time_min && !item.delivery_time_max) fields.push('Lieferzeit');
        if (!item.purchase_price_per_1000) fields.push('Einkaufspreis');
      }
      if (fields.length > 0) missing.push(`Position ${pos}: ${fields.join(' | ')}`);
    });
    if (missing.length > 0) {
      toast({ title: "Pflichtfelder fehlen", description: missing.join(' | '), variant: "destructive", duration: 8000 });
      return;
    }
    const proceed = await checkConversionWarning(apiClient, 'purchase_inquiry', inquiryId, 'ein weiteres Angebot', confirm);
    if (!proceed) return;
    try {
      const response = await apiClient.post(`/purchase-inquiries/${inquiryId}/convert-to-quote`);
      toast({ title: "Erfolg", description: `Angebot ${response.data.quote_number} erstellt` });
      // Ohne Verkaufspreis steht die Position im Angebot auf 0 (nie der EK);
      // freigeben und versenden geht erst, wenn er eingetragen ist.
      const ohneVk = meldungOhneVerkaufspreis(response.data);
      if (ohneVk) toast(ohneVk);
      // Ins neue Angebot (seit 2026-11-26) - dort wird der Verkaufspreis
      // eingetragen; der Toast bleibt beim Seitenwechsel stehen. Ohne
      // Leserecht auf den Verkauf bleibt man hier.
      const ziel = zielNachUmwandlung(response.data, angemeldeterNutzer());
      if (ziel) navigate(ziel);
      else loadData();
    } catch (error) {
      toast({ title: "Fehler", description: error.response?.data?.detail || "Angebot konnte nicht erstellt werden", variant: "destructive" });
    }
  };

  // Price calculation
  const openPriceCalcModal = async (item, index) => {
    // Mit Preiszeilen stehen die Werte der Position in den Zeilen
    // (`positionsKalkulation`, seit 2026-12-04) - sonst zeigte die Ansicht nach
    // jedem Lauf wieder die Vorgaben statt dessen, was geschickt wurde.
    const zeilen = abgeglicheneZeilen(item);
    const existingCalc = positionsKalkulation(item, zeilen) || item.price_calculation || null;
    setPriceCalcResult(item.price_calculation?.result || null);
    const { printCosts, extraBeutelThresholds: ebt, mappings, templatesMap } = await loadCalcMappings(apiClient);
    setPrintCostDefaults(printCosts);
    setExtraBeutelThresholds(ebt);
    setCalcMappings(mappings);
    const salesItem = salesInquiry?.items?.find(si => si.position_number === item.position_number);
    const supplier = suppliers.find(s => s.id === (item.supplier_id || salesItem?.supplier_id));
    const supplierFobToDap = supplier?.fob_to_dap ?? false;
    const defaults = buildItemCalcDefaults(item, salesItem, existingCalc, mappings, printCosts, supplierFobToDap, templatesMap);
    setPriceCalcForm(defaults);
    setSelectedItemForCalc({ ...item, index });

    // Die Preiszeilen der Position, wie die Karte sie zeigt (`item` ist die
    // Position der Karte: Einkaufsanfrage, ergänzt um die Verkaufsanfrage).
    setSelectedItemVariants(zeilen);

    setShowPriceCalcModal(true);
  };

  const openAllCalcReview = async () => {
    const { printCosts, extraBeutelThresholds: ebt, mappings, templatesMap } = await loadCalcMappings(apiClient);
    setPrintCostDefaults(printCosts);
    setExtraBeutelThresholds(ebt);
    setCalcMappings(mappings);
    const items = purchaseInquiry.items || [];
    const salesItems = salesInquiry?.items || [];
    const positionen = bearbeitungsPositionen(purchaseInquiry, salesInquiry);
    const forms = items.map((item, i) => {
      const salesItem = salesItems.find(si => si.position_number === item.position_number);
      // Die Preiszeilen wie auf der Karte (abgeglichen). Der Dialog speichert
      // den ganzen Satz zurück, auch die nicht angebotenen Zeilen.
      const zeilen = abgeglicheneZeilen(positionen[i] || item);
      // Die Werte der Position aus dem letzten Lauf: mit Preiszeilen stehen
      // sie in den Zeilen, sonst an der Position (seit 2026-12-04).
      const existingCalc = positionsKalkulation(positionen[i] || item, zeilen) || item.price_calculation || null;
      const supplier = suppliers.find(s => s.id === (item.supplier_id || salesItem?.supplier_id));
      const defaults = buildItemCalcDefaults(item, salesItem, existingCalc, mappings, printCosts, supplier?.fob_to_dap ?? false, templatesMap);
      defaults._variants = zeilen;
      defaults._itemIndex = i;
      return defaults;
    });
    setAllCalcPositionen(positionen);
    setAllCalcForms(forms);
    setShowAllCalcModal(true);
  };

  // Loading
  if (loading || !purchaseInquiry) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div>
      </div>
    );
  }

  // Anzeige und Bearbeiten bauen auf denselben Positionen auf: denen der
  // Einkaufsanfrage, ergänzt um die der Verkaufsanfrage.
  const displayItems = editing ? editForm.salesItems : bearbeitungsPositionen(purchaseInquiry, salesInquiry);

  return (
    <div className="space-y-6 pb-10">
      <PurchaseInquiryHeader
        purchaseInquiry={purchaseInquiry}
        editing={editing}
        showForwardMenu={showForwardMenu}
        setShowForwardMenu={setShowForwardMenu}
        forwardMenuRef={forwardMenuRef}
        onNavigateBack={() => navigate('/purchase/inquiries')}
        onEdit={() => setEditing(true)}
        onCancelEdit={() => { setEditing(false); loadData(); }}
        onSave={saveInquiry}
        onDelete={deleteInquiry}
        onCreateQuote={createQuote}
        onCreateOrder={createOrder}
        isWarehouseInquiry={isWarehouseInquiry}
        onOpenEmailModal={() => setShowEmailModal(true)}
        onOpenAllCalcReview={openAllCalcReview}
        onOpenProjectModal={() => setShowProjectModal(true)}
      />

      <PurchaseInquiryStatusCard
        purchaseInquiry={purchaseInquiry}
        editing={editing}
        editForm={editForm}
        setEditForm={setEditForm}
        displayItemsCount={displayItems.length}
      />

      {/* Positionen */}
      {displayItems.map((item, index) => (
        <PurchaseInquiryItemCard
          key={item.id || index}
          item={item}
          index={index}
          editing={editing}
          editForm={editForm}
          purchaseInquiry={purchaseInquiry}
          article={getArticleForItem(item)}
          suppliers={suppliers}
          resolveProperty={resolveProperty}
          calculateMargin={calculateMargin}
          updateItem={updateItem}
          updateItemMultiple={updateItemMultiple}
          setAttachments={setAttachments}
          customerId={purchaseInquiry.customer_id}
          toast={toast}
          openPriceCalcModal={openPriceCalcModal}
          apiClient={apiClient}
          colorCountOptions={colorCountOptions}
          productSettings={productSettings}
        />
      ))}

      {/* Wohin ist der Beleg gegangen (AUDIT.md #7) */}
      <Versandprotokoll
        apiClient={apiClient}
        pfad="/purchase-inquiries"
        id={purchaseInquiry.id}
        reloadKey={purchaseInquiry.updated_at}
      />

      {/* Notizen */}
      <div className="card">
        <div className="card-header"><h3 className="card-title">Notizen (gehen an Lieferant und Angebot)</h3></div>
        <div className="card-body">
          {editing ? (
            <textarea className="form-input w-full" rows="4" value={editForm.notes || ''} onChange={(e) => setEditForm({ ...editForm, notes: e.target.value })} placeholder="Notizen zur Einkaufsanfrage..." data-testid="notes-textarea" />
          ) : (
            <p className="text-gray-900 whitespace-pre-wrap">{purchaseInquiry.notes || 'Keine Notizen'}</p>
          )}
        </div>
      </div>

      {/* Interne Notizen – laufen intern weiter, nie nach außen (CLAUDE.md §5.1d) */}
      <div className="card border-l-4 border-l-amber-400">
        <div className="card-header">
          <h3 className="card-title text-sm font-semibold text-amber-700">Interne Notizen</h3>
          <span className="text-xs text-amber-600 bg-amber-50 px-2 py-0.5 rounded-full">Nur intern – steht in keiner Mail und auf keinem Beleg.</span>
        </div>
        <div className="card-body">
          {editing ? (
            <textarea className="form-input w-full" rows="3" value={editForm.internal_notes || ''} onChange={(e) => setEditForm({ ...editForm, internal_notes: e.target.value })} placeholder="Interne Anmerkungen zur Einkaufsanfrage..." data-testid="internal-notes-textarea" />
          ) : (
            <p className="whitespace-pre-wrap text-sm text-gray-600">{purchaseInquiry.internal_notes || 'Keine internen Notizen'}</p>
          )}
        </div>
      </div>

      {/* Modals */}
      {showEmailModal && (
        <PurchaseInquiryEmailModal
          apiClient={apiClient}
          inquiryId={inquiryId}
          suppliers={suppliers}
          purchaseInquiry={purchaseInquiry}
          salesInquiry={salesInquiry}
          onClose={() => setShowEmailModal(false)}
        />
      )}

      {showPriceCalcModal && (
        <PriceCalculationModal
          selectedItem={selectedItemForCalc}
          initialForm={priceCalcForm}
          initialResult={priceCalcResult}
          variants={selectedItemVariants}
          resolveProperty={resolveProperty}
          onClose={() => setShowPriceCalcModal(false)}
        />
      )}

      {showAllCalcModal && (
        <AllCalcModal
          apiClient={apiClient}
          inquiryId={inquiryId}
          initialForms={allCalcForms}
          materialMappings={calcMappings.materialMappings}
          druckMappings={calcMappings.druckMappings}
          printCosts={printCostDefaults}
          positionen={allCalcPositionen}
          onClose={() => setShowAllCalcModal(false)}
          onSaved={loadData}
        />
      )}

      {showProjectModal && purchaseInquiry.project_number && (
        <ProjectModal projectNumber={purchaseInquiry.project_number} onClose={() => setShowProjectModal(false)} />
      )}
    </div>
  );
};

export default PurchaseInquiryDetailPage;
