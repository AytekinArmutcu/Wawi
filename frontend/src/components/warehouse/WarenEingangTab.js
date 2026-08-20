import React, { useState, useEffect, useCallback, useMemo } from 'react';
import DOMPurify from 'dompurify';
import { Package, ArrowDownToLine, PackageCheck, Truck, AlertTriangle, Check, X, Plus, ChevronDown, ChevronRight, Search, Send, Layers, StickyNote, FlaskConical } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Input } from '../../components/ui/input';
import { useToast } from '../../hooks/use-toast';
import { createPropertyResolver } from '../../utils/propertyResolver';
import AttachmentList from '../shared/AttachmentList';
import { useTableSort, SortableTh } from '../shared/useTableSort';
import TemplateValuesDisplay from '../shared/TemplateValuesDisplay';
import SampleBookingModal from './SampleBookingModal';

const getWeekNumber = (date) => {
  const d = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
  const dayNum = d.getUTCDay() || 7;
  d.setUTCDate(d.getUTCDate() + 4 - dayNum);
  const yearStart = new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
  return Math.ceil((((d - yearStart) / 86400000) + 1) / 7);
};

const TOLERANCE_COLORS = {
  ok: 'bg-green-50 border-green-200 text-green-700',
  under: 'bg-red-50 border-red-200 text-red-700',
  over: 'bg-amber-50 border-amber-200 text-amber-700',
};

const formatDimensions = (item) => {
  const parts = [];
  if (item.width) parts.push(item.width);
  if (item.length) parts.push(item.length);
  let result = parts.length > 0 ? parts.join(' × ') + ' mm' : '-';
  const extras = [];
  if (item.bottom_width) extras.push(`Breite unten: ${item.bottom_width}`);
  if (item.bottom_fold) extras.push(`Bodenfalte: ${item.bottom_fold}`);
  if (item.header_size) extras.push(`Header: ${item.header_size}`);
  if (item.side_pocket) extras.push(`Seitentasche: ${item.side_pocket}`);
  if (item.folds) extras.push(`Falten: ${item.folds}`);
  if (item.flap) extras.push(`Klappe: ${item.flap}`);
  if (extras.length > 0) result += ' | ' + extras.join(' | ');
  return result;
};

/**
 * Notizen, die im Produktionsplan an den einzelnen Lieferungen hinterlegt wurden.
 * Bewusst direkt in der Zeile statt im aufklappbaren Detailbereich: eine Anweisung
 * ans Lager nützt nichts, wenn man sie erst aufklappen muss.
 */
const DeliveryNotes = ({ notes, testId }) => {
  if (!notes || notes.length === 0) return null;
  return (
    <div className="mt-1.5 space-y-1" data-testid={`delivery-notes-${testId}`}>
      {notes.map((n, i) => (
        <div
          key={n.delivery_id || i}
          className="flex items-start gap-1.5 rounded border border-amber-200 bg-amber-50 px-2 py-1"
        >
          <StickyNote className="h-3 w-3 flex-shrink-0 text-amber-600 mt-0.5" />
          <div className="min-w-0">
            {n.week && (
              <span className="text-[10px] font-medium text-amber-700 mr-1">
                KW {n.week}
                {n.quantity ? ` · ${n.quantity.toLocaleString('de-DE')} Stk` : ''}:
              </span>
            )}
            <span className="text-xs text-amber-900 whitespace-pre-wrap break-words">{n.note}</span>
          </div>
        </div>
      ))}
    </div>
  );
};

const PropertyField = ({ label, value }) => (
  <div style={{ breakInside: 'avoid' }} className="mb-2">
    <span className="text-gray-500">{label}:</span>
    <div className="font-medium">{value}</div>
  </div>
);

const ItemDetailPanel = ({ item, resolveProperty, apiClient }) => {
  const materialText = item.material ? [
    `${resolveProperty(item.material, 'material')} ${item.material_thickness || ''} µ`.trim(),
    ...(item.compound_materials || []).filter(cm => cm.material && cm.thickness).map(cm =>
      `${resolveProperty(cm.material, 'material')} ${cm.thickness} µ`
    )
  ].filter(Boolean).join(' / ') : null;

  // Options-Slugs statt `one_sided`/Zahlen – siehe ProductionPlanItemDetails.js
  // und shared/ProductSpecDisplay.js.
  const hasPrintSides = item.print_sides && item.print_sides !== 'none';
  const hasColorCount = item.color_count && String(item.color_count) !== '0';
  const printText = (hasPrintSides || hasColorCount) ? [
    hasPrintSides ? resolveProperty(item.print_sides, 'print_sides') : null,
    hasColorCount ? resolveProperty(item.color_count, 'color_count') : null,
  ].filter(Boolean).join(' / ') : null;

  const hasTemplateValues = item.template_id && item.template_values && Object.keys(item.template_values).length > 0;
  const hasAnyDetail = materialText || printText || item.weight_per_1000 || hasTemplateValues;

  if (!hasAnyDetail) {
    return (
      <div className="px-4 py-3 text-sm text-gray-400 italic">
        Keine weiteren Produktdetails vorhanden.
      </div>
    );
  }

  return (
    <div className="px-4 py-3" data-testid={`item-detail-panel-${item.order_id}-${item.item_index}`}>
      <div className="border rounded-lg p-3 bg-gray-50">
        <div className="flex items-start justify-between mb-2">
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold bg-blue-100 text-blue-800 px-2 py-0.5 rounded">
              Pos. {item.position_number || item.item_index + 1}
            </span>
            <span className="font-medium">{item.article_name}</span>
            {item.variant_number && (
              <span className="text-sm text-gray-500">({item.variant_number})</span>
            )}
          </div>
          <span className="font-semibold text-[#86154B]">
            {new Intl.NumberFormat('de-DE').format(item.expected_quantity)} Stk
          </span>
        </div>

        <div className="text-sm" style={{ columns: '4', columnGap: '0.75rem' }}>
          <PropertyField label="Format" value={formatDimensions(item)} />
          {materialText && <PropertyField label="Material" value={materialText} />}
          {printText && <PropertyField label="Druck" value={printText} />}
          {item.weight_per_1000 && <PropertyField label="Gewicht/1000" value={`${item.weight_per_1000} kg`} />}
        </div>

        {/* Produkt-Template Werte (Alternativen nach Angebotsfreigabe nicht mehr sichtbar) */}
        <TemplateValuesDisplay
          templateId={item.template_id}
          templateVersion={item.template_version}
          templateValues={item.template_values}
          apiClient={apiClient}
          compact
          showAlternatives={false}
        />

        {item.supplier_name && (
          <div className="mt-2 pt-2 border-t flex justify-between items-center text-sm">
            <div>
              <span className="text-gray-500">Lieferant:</span>
              <span className="ml-2 font-medium">{item.supplier_name}</span>
            </div>
          </div>
        )}

        {/* Anhänge */}
        <AttachmentList attachments={item.attachments} />
      </div>
    </div>
  );
};

const WarenEingangTab = ({ apiClient }) => {
  const { toast } = useToast();
  const [suppliers, setSuppliers] = useState([]);
  const [weeks, setWeeks] = useState([]);
  const [items, setItems] = useState([]);
  const [selectedSupplier, setSelectedSupplier] = useState('');
  const [selectedWeek, setSelectedWeek] = useState('all');
  const [selectedYear, setSelectedYear] = useState(null);
  const [loading, setLoading] = useState(false);
  const [editedQuantities, setEditedQuantities] = useState({});
  const [saving, setSaving] = useState(false);
  const [showEmailModal, setShowEmailModal] = useState(null);
  const [emailTo, setEmailTo] = useState('');
  const [emailSubject, setEmailSubject] = useState('');
  const [emailIntro, setEmailIntro] = useState('');
  const [emailTableRows, setEmailTableRows] = useState([]);
  const [emailClosing, setEmailClosing] = useState('');
  const [emailSignOff, setEmailSignOff] = useState('');
  const [emailCompany, setEmailCompany] = useState('');
  const [emailLang, setEmailLang] = useState('de');
  const [emailLoading, setEmailLoading] = useState(false);
  const [emailTab, setEmailTab] = useState('edit');
  const [showReorderModal, setShowReorderModal] = useState(null);
  const [reorderQty, setReorderQty] = useState('');
  const [reorderWeek, setReorderWeek] = useState('');
  const [reorderYear, setReorderYear] = useState('');
  const [searchTerm, setSearchTerm] = useState('');
  const [filterLogistics, setFilterLogistics] = useState('offen');
  const [expandedIds, setExpandedIds] = useState(new Set());
  const [resolveProperty, setResolveProperty] = useState(() => (v) => v);
  const [sampleModal, setSampleModal] = useState({ open: false, item: null, submitting: false });

  // Load product settings for property resolution
  useEffect(() => {
    apiClient.get('/product-settings').then(res => {
      if (res.data) setResolveProperty(() => createPropertyResolver(res.data));
    }).catch(() => {});
  }, [apiClient]);

  // Load suppliers
  useEffect(() => {
    apiClient.get('/warehouse/incoming/suppliers').then(res => setSuppliers(res.data)).catch(() => {});
  }, [apiClient]);

  // Load weeks when supplier changes
  useEffect(() => {
    let url = '/warehouse/incoming/weeks';
    if (selectedSupplier) url += `?supplier_id=${selectedSupplier}`;
    apiClient.get(url)
      .then(res => {
        setWeeks(res.data);
        if (selectedWeek !== 'all') {
          const now = new Date();
          const cw = getWeekNumber(now);
          const cy = now.getFullYear();
          const match = res.data.find(w => w.week === cw && w.year === cy);
          if (match) { setSelectedWeek(cw); setSelectedYear(cy); }
          else if (res.data.length > 0) { setSelectedWeek(res.data[0].week); setSelectedYear(res.data[0].year); }
          else { setSelectedWeek('all'); setSelectedYear(null); }
        }
      })
      .catch(() => setWeeks([]));
  }, [selectedSupplier, apiClient]);

  // Load items
  const loadItems = useCallback(() => {
    setLoading(true);
    let url = '/warehouse/incoming/items';
    const params = [];
    if (selectedSupplier) params.push(`supplier_id=${selectedSupplier}`);
    if (selectedWeek === 'all') {
      params.push('show_all=true');
    } else if (selectedWeek != null && selectedYear != null) {
      params.push(`week=${selectedWeek}&year=${selectedYear}`);
    }
    if (params.length > 0) url += '?' + params.join('&');
    apiClient.get(url)
      .then(res => { setItems(res.data); setEditedQuantities({}); })
      .catch(() => setItems([]))
      .finally(() => setLoading(false));
  }, [selectedSupplier, selectedWeek, selectedYear, apiClient]);

  useEffect(() => { loadItems(); }, [loadItems]);

  const toggleExpand = (itemKey) => {
    setExpandedIds(prev => {
      const next = new Set(prev);
      next.has(itemKey) ? next.delete(itemKey) : next.add(itemKey);
      return next;
    });
  };

  const getQuantityValue = (item) => {
    const key = `${item.order_id}_${item.item_index}`;
    if (key in editedQuantities) return editedQuantities[key];
    return item.delivered_quantity || '';
  };

  const setQuantity = (item, value) => {
    const key = `${item.order_id}_${item.item_index}`;
    setEditedQuantities(prev => ({ ...prev, [key]: value }));
  };

  const getToleranceForEdited = (item) => {
    const key = `${item.order_id}_${item.item_index}`;
    const qty = parseInt(editedQuantities[key]);
    if (isNaN(qty) || qty <= 0) return null;
    const expected = item.expected_quantity;
    if (expected <= 0) return null;
    const pct = ((qty - expected) / expected) * 100;
    const minPct = expected < 20000 ? -10 : -10;
    const maxPct = expected < 20000 ? 20 : 10;
    const status = pct < minPct ? 'under' : pct > maxPct ? 'over' : 'ok';
    return { status, deviation_pct: Math.round(pct * 10) / 10, min_pct: minPct, max_pct: maxPct };
  };

  const saveAll = async () => {
    const entries = Object.entries(editedQuantities)
      .filter(([, v]) => v !== '' && !isNaN(parseInt(v)))
      .map(([key, val]) => {
        const [order_id, item_index] = key.split('_');
        return { order_id, item_index: parseInt(item_index), delivered_quantity: parseInt(val) };
      });
    if (entries.length === 0) { toast({ title: "Keine Änderungen" }); return; }
    setSaving(true);
    try {
      await apiClient.put('/warehouse/incoming/receive', { items: entries });
      toast({ title: "Gespeichert", description: `${entries.length} Position(en) aktualisiert` });
      loadItems();
    } catch {
      toast({ title: "Fehler", variant: "destructive" });
    } finally { setSaving(false); }
  };

  const emailItemRef = React.useRef(null);

  const loadEmailPreview = async (item, lang) => {
    const key = `${item.order_id}_${item.item_index}`;
    const delivered = parseInt(editedQuantities[key]) || item.delivered_quantity;
    const tolerance = item.tolerance || getToleranceForEdited(item);
    setEmailLoading(true);
    try {
      const res = await apiClient.post('/warehouse/incoming/deviation-email-preview', {
        customer_name: item.customer_name,
        order_number: item.order_number,
        article_name: item.article_name,
        article_id: item.article_id,
        dimensions: item.dimensions,
        expected_quantity: item.expected_quantity,
        delivered_quantity: delivered,
        deviation_type: tolerance?.status || 'over',
        language: lang
      });
      setEmailSubject(res.data.subject);
      setEmailIntro(res.data.intro_text);
      setEmailTableRows(res.data.table_rows);
      setEmailClosing(res.data.closing_text);
      setEmailSignOff(res.data.sign_off);
      setEmailCompany(res.data.company_name);
    } catch {
      toast({ title: "Fehler beim Laden", variant: "destructive" });
    } finally { setEmailLoading(false); }
  };

  const openEmailModal = async (item) => {
    emailItemRef.current = item;
    setEmailTo(item.customer_email || '');
    setEmailTab('edit');
    setEmailLang('de');
    setShowEmailModal(item);
    await loadEmailPreview(item, 'de');
  };

  const onEmailLangChange = (lang) => {
    setEmailLang(lang);
    if (emailItemRef.current) loadEmailPreview(emailItemRef.current, lang);
  };

  const buildEmailHtml = () => {
    const introHtml = emailIntro.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>').replace(/\n/g, '</p><p>');
    let tableHtml = '<table style="border-collapse:collapse;margin:16px 0;">';
    for (const row of emailTableRows) {
      tableHtml += `<tr><td style="padding:4px 12px;border:1px solid #ddd;"><strong>${row.label}</strong></td><td style="padding:4px 12px;border:1px solid #ddd;">${row.value}</td></tr>`;
    }
    tableHtml += '</table>';
    return `<p>${introHtml}</p>${tableHtml}<p>${emailClosing}</p><p>${emailSignOff}</p>${emailCompany ? `<p>${emailCompany}</p>` : ''}`;
  };

  const sendDeviationEmail = async () => {
    const item = emailItemRef.current;
    try {
      await apiClient.post('/warehouse/incoming/send-deviation-email', {
        to_email: emailTo,
        subject: emailSubject,
        body: buildEmailHtml(),
        order_id: item?.order_id,
        item_index: item?.item_index
      });
      toast({ title: "E-Mail gesendet", description: `An ${emailTo}` });
      if (item) {
        setItems(prev => prev.map(i =>
          i.order_id === item.order_id && i.item_index === item.item_index
            ? { ...i, deviation_email_sent: true }
            : i
        ));
      }
      closeEmailModal();
    } catch (err) {
      toast({ title: "Fehler", description: err.response?.data?.detail || "E-Mail konnte nicht gesendet werden", variant: "destructive" });
    }
  };

  const closeEmailModal = () => {
    setShowEmailModal(null);
    setEmailTo(''); setEmailSubject(''); setEmailIntro(''); setEmailTableRows([]);
    setEmailClosing(''); setEmailSignOff(''); setEmailCompany(''); emailItemRef.current = null;
  };

  const createReorder = async (item) => {
    try {
      await apiClient.post('/warehouse/incoming/reorder', {
        order_id: item.order_id,
        item_index: item.item_index,
        reorder_quantity: parseInt(reorderQty),
        target_week: parseInt(reorderWeek),
        target_year: parseInt(reorderYear)
      });
      toast({ title: "Nachproduktion erstellt", description: `${reorderQty} Stk für KW ${reorderWeek}/${reorderYear}` });
      setShowReorderModal(null);
      setReorderQty(''); setReorderWeek(''); setReorderYear('');
    } catch {
      toast({ title: "Fehler", variant: "destructive" });
    }
  };

  const hasEdits = Object.keys(editedQuantities).length > 0;

  const sendToLogistics = async (item) => {
    try {
      await apiClient.post('/warehouse/incoming/send-to-logistics', {
        items: [{ order_id: item.order_id, item_index: item.item_index }]
      });
      toast({ title: "An Logistik gesendet", description: `${item.article_name} wurde zur Pickliste geschickt` });
      loadItems();
    } catch {
      toast({ title: "Fehler", description: "Konnte nicht an Logistik senden", variant: "destructive" });
    }
  };

  const sendOrderToLogistics = async (orderItems) => {
    const eligible = orderItems.filter(i => !i.sent_to_logistics && i.delivered_quantity > 0);
    if (eligible.length === 0) return;
    try {
      await apiClient.post('/warehouse/incoming/send-to-logistics', {
        items: eligible.map(i => ({ order_id: i.order_id, item_index: i.item_index }))
      });
      toast({ title: "An Logistik gesendet", description: `${eligible.length} Position(en) als Frachtgruppe zur Pickliste geschickt` });
      loadItems();
    } catch {
      toast({ title: "Fehler", description: "Konnte nicht an Logistik senden", variant: "destructive" });
    }
  };

  // Muster: Teilmenge einer Position ins Musterlager (Stammdaten → Muster) buchen.
  // Die Ist-Menge bleibt stehen, abgezogen wird erst beim Versand an die Logistik.
  const openSampleModal = (item) => setSampleModal({ open: true, item, submitting: false });
  const closeSampleModal = () => setSampleModal({ open: false, item: null, submitting: false });

  const confirmSampleBooking = async ({ quantity, location, note }) => {
    setSampleModal(prev => ({ ...prev, submitting: true }));
    try {
      const res = await apiClient.post('/samples/from-incoming', {
        order_id: sampleModal.item.order_id,
        item_index: sampleModal.item.item_index,
        quantity,
        location,
        note,
      });
      toast({ title: "Ins Musterlager gebucht", description: res.data?.message });
      closeSampleModal();
      loadItems();
    } catch (err) {
      toast({
        title: "Fehler",
        description: err.response?.data?.detail || "Muster konnte nicht gebucht werden",
        variant: "destructive",
      });
      setSampleModal(prev => ({ ...prev, submitting: false }));
    }
  };

  const openCount = items.filter(i => !i.sent_to_logistics).length;
  const sentCount = items.filter(i => i.sent_to_logistics).length;

  const filteredItems = useMemo(() => {
    let result = items;
    if (filterLogistics === 'offen') result = result.filter(i => !i.sent_to_logistics);
    else if (filterLogistics === 'sent') result = result.filter(i => i.sent_to_logistics);
    if (!searchTerm.trim()) return result;
    const q = searchTerm.toLowerCase();
    return result.filter(i =>
      (i.order_number || '').toLowerCase().includes(q) ||
      (i.customer_name || '').toLowerCase().includes(q) ||
      (i.article_name || '').toLowerCase().includes(q) ||
      (i.variant_number || '').toLowerCase().includes(q) ||
      (i.dimensions || '').toLowerCase().includes(q)
    );
  }, [items, searchTerm, filterLogistics]);

  // Group filtered items by order_id
  const orderGroups = useMemo(() => {
    const map = {};
    filteredItems.forEach(item => {
      if (!map[item.order_id]) map[item.order_id] = [];
      map[item.order_id].push(item);
    });
    return Object.values(map);
  }, [filteredItems]);

  // Sortiert wird über **Gruppen**, nicht über einzelne Positionen — eine
  // Bestellung bleibt zusammen. Deshalb sind nur die Spalten klickbar, die auf
  // Gruppenebene überhaupt eine Bedeutung haben: KW, Bestellung und Kunde
  // stehen einmal je Gruppe, Soll- und Ist-Menge werden aufsummiert, „Logistik"
  // gilt erst als erledigt, wenn alle Positionen raus sind. „Produkt / Maße",
  // „Toleranz" und „Muster" gehören zur einzelnen Position und bleiben
  // absichtlich unsortierbar.
  const sort = useTableSort(orderGroups, {
    kw: (g) => g[0]?.kw_wish || g[0]?.delivery_week || null,
    order_number: (g) => g[0]?.order_number,
    customer: (g) => g[0]?.customer_name,
    expected: (g) => g.reduce((sum, i) => sum + (Number(i.expected_quantity) || 0), 0),
    delivered: (g) => g.reduce((sum, i) => sum + (Number(i.delivered_quantity) || 0), 0),
    logistics: (g) => (g.every((i) => i.sent_to_logistics) ? 1 : 0),
  }, 'kw', 'asc');

  const renderItemRow = (item, globalIdx, isMulti) => {
    const itemKey = `${item.order_id}_${item.item_index}`;
    const expanded = expandedIds.has(itemKey);
    const editedTol = getToleranceForEdited(item);
    const tol = editedTol || item.tolerance;
    const isDeviation = tol && tol.status !== 'ok';
    const qtyValue = getQuantityValue(item);

    return (
      <React.Fragment key={itemKey}>
        <tr
          className={`cursor-pointer transition-colors ${expanded ? 'bg-blue-50/60' : 'hover:bg-gray-50'} ${isDeviation ? (tol.status === 'under' ? 'bg-red-50/50' : 'bg-amber-50/50') : ''} ${isMulti ? 'border-l-4 border-l-purple-300' : ''}`}
          onClick={() => toggleExpand(itemKey)}
          data-testid={`incoming-item-${globalIdx}`}
        >
          <td className="py-2.5 px-3 text-center">
            <div className="flex items-center justify-center gap-1">
              <span className={`transition-transform duration-200 ${expanded ? 'rotate-180' : ''}`}>
                <ChevronDown className="h-3.5 w-3.5 text-gray-400" />
              </span>
              <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold bg-blue-50 text-blue-700 border border-blue-200" data-testid={`incoming-kw-${globalIdx}`}>
                {item.kw_wish ? `KW ${item.kw_wish}` : item.delivery_week ? `KW ${item.delivery_week}` : '–'}
              </span>
            </div>
            {item.kw_wish && <p className="text-[10px] text-gray-400 mt-0.5">Wunsch</p>}
            {!item.kw_wish && item.delivery_week && <p className="text-[10px] text-gray-400 mt-0.5">AB</p>}
          </td>
          <td className="py-2.5 px-3">
            <p className="font-mono text-xs">{item.order_number}</p>
          </td>
          <td className="py-2.5 px-3">
            <p className="font-medium text-gray-800">{item.customer_name}</p>
            {item.customer_email && <p className="text-xs text-gray-400">{item.customer_email}</p>}
          </td>
          <td className="py-2.5 px-3">
            <p className="font-medium">{item.article_name}</p>
            <p className="text-xs text-gray-500">{item.variant_number}</p>
            {item.dimensions && <p className="text-xs text-gray-400">{item.dimensions}</p>}
            <DeliveryNotes notes={item.delivery_notes} testId={`${item.order_id}-${item.item_index}`} />
          </td>
          <td className="py-2.5 px-3 text-right font-mono">
            {item.expected_quantity.toLocaleString('de-DE')} Stk
          </td>
          <td className="py-2.5 px-3 text-right" onClick={e => e.stopPropagation()}>
            <Input
              type="number"
              className="w-28 ml-auto text-right h-8 text-sm font-mono"
              value={qtyValue}
              onChange={e => setQuantity(item, e.target.value)}
              placeholder="Menge..."
              data-testid={`incoming-qty-${globalIdx}`}
            />
          </td>
          <td className="py-2.5 px-3 text-center">
            {tol ? (
              <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium border ${TOLERANCE_COLORS[tol.status]}`}>
                {tol.status === 'ok' && <Check className="h-3 w-3" />}
                {tol.status !== 'ok' && <AlertTriangle className="h-3 w-3" />}
                {tol.deviation_pct > 0 ? '+' : ''}{tol.deviation_pct}%
              </span>
            ) : (
              <span className="text-xs text-gray-300">–</span>
            )}
          </td>
          <td className="py-2.5 px-3 text-center" onClick={e => e.stopPropagation()}>
            {item.sample_quantity > 0 && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 mb-1 rounded-full text-xs font-medium border bg-[#86154B]/10 border-[#86154B]/30 text-[#86154B]"
                data-testid={`sample-badge-${globalIdx}`}>
                <FlaskConical className="h-3 w-3" /> {item.sample_quantity.toLocaleString('de-DE')} Stk
              </span>
            )}
            {!item.sent_to_logistics && item.delivered_quantity > 0 ? (
              <Button size="sm" variant="outline" className="h-7 text-xs px-2 block mx-auto border-[#86154B]/40 text-[#86154B] hover:bg-[#86154B]/10"
                onClick={() => openSampleModal(item)} data-testid={`sample-book-btn-${globalIdx}`}>
                <FlaskConical className="h-3 w-3 mr-1 inline" /> Muster
              </Button>
            ) : (!item.sample_quantity && <span className="text-xs text-gray-300">–</span>)}
          </td>
          <td className="py-2.5 px-3 text-center" onClick={e => e.stopPropagation()}>
            {item.sent_to_logistics ? (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium border bg-green-50 border-green-200 text-green-700">
                <Check className="h-3 w-3" /> Gesendet
              </span>
            ) : item.delivered_quantity > 0 ? (
              <Button size="sm" variant="outline" className="h-7 text-xs px-2 border-blue-300 text-blue-700 hover:bg-blue-50"
                onClick={() => sendToLogistics(item)} data-testid={`send-logistics-btn-${globalIdx}`}>
                <Send className="h-3 w-3 mr-1" /> An Logistik
              </Button>
            ) : (
              <span className="text-xs text-gray-300">–</span>
            )}
          </td>
          {/* Aktionen-Spalte entfernt: "E-Mail an Kunde" und "Nachproduktion" waren
              bereits in Etappe 3 in den Produktionsplan gewandert, "KW verschieben"
              ist dort ebenfalls verfügbar. Der Status "Abweichungs-Mail gesendet"
              wird im Produktionsplan an der Position angezeigt. */}
        </tr>
        {expanded && (
          <tr>
            <td colSpan="9" className="p-0 bg-white border-t border-blue-200">
              <ItemDetailPanel item={item} resolveProperty={resolveProperty} apiClient={apiClient} />
            </td>
          </tr>
        )}
      </React.Fragment>
    );
  };

  return (
    <div className="space-y-4">
      {/* Filter Badges */}
      <div className="flex items-center gap-3">
        <button
          className={`rounded-lg px-4 py-2.5 text-sm flex items-center gap-2 cursor-pointer transition-all select-none bg-blue-50 ${filterLogistics === 'offen' ? 'ring-2 ring-offset-1 ring-gray-900 shadow-sm' : 'hover:shadow-sm'}`}
          onClick={() => setFilterLogistics(prev => prev === 'offen' ? null : 'offen')}
          data-testid="filter-offen"
        >
          <Package className="h-4 w-4 text-blue-600" />
          <span className="text-blue-700 font-bold">{openCount}</span>
          <span className="text-blue-600">Offen</span>
        </button>
        <button
          className={`rounded-lg px-4 py-2.5 text-sm flex items-center gap-2 cursor-pointer transition-all select-none bg-green-50 ${filterLogistics === 'sent' ? 'ring-2 ring-offset-1 ring-gray-900 shadow-sm' : 'hover:shadow-sm'}`}
          onClick={() => setFilterLogistics(prev => prev === 'sent' ? null : 'sent')}
          data-testid="filter-in-logistik"
        >
          <Send className="h-4 w-4 text-green-600" />
          <span className="text-green-700 font-bold">{sentCount}</span>
          <span className="text-green-600">In Logistik</span>
        </button>
        {filterLogistics === null && (
          <button className="text-xs text-gray-400 hover:text-gray-600 flex items-center gap-1" onClick={() => setFilterLogistics('offen')}>
            <X className="h-3.5 w-3.5" /> Alle angezeigt
          </button>
        )}
      </div>

      {/* Filters */}
      <div className="flex gap-4 items-end">
        <div className="flex-1 max-w-xs">
          <label className="text-xs font-medium text-gray-500 mb-1 block">Lieferant</label>
          <select
            className="w-full h-9 rounded-md border border-gray-200 bg-white px-3 text-sm"
            value={selectedSupplier}
            onChange={e => { setSelectedSupplier(e.target.value); setSelectedWeek('all'); setSelectedYear(null); }}
            data-testid="warehouse-supplier-select"
          >
            <option value="">Alle Lieferanten</option>
            {suppliers.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </div>
        <div className="flex-1 max-w-xs">
            <label className="text-xs font-medium text-gray-500 mb-1 block">Kalenderwoche</label>
            <select
              className="w-full h-9 rounded-md border border-gray-200 bg-white px-3 text-sm"
              value={selectedWeek === 'all' ? 'all' : (selectedWeek != null ? `${selectedWeek}-${selectedYear}` : '')}
              onChange={e => {
                if (e.target.value === 'all') {
                  setSelectedWeek('all'); setSelectedYear(null);
                } else if (e.target.value) {
                  const [w, y] = e.target.value.split('-').map(Number);
                  setSelectedWeek(w); setSelectedYear(y);
                } else { setSelectedWeek(null); setSelectedYear(null); }
              }}
              data-testid="warehouse-week-select"
            >
              <option value="all">Alle KWs</option>
              {weeks.map(w => (
                <option key={`${w.week}-${w.year}`} value={w.week ? `${w.week}-${w.year}` : ''}>
                  {w.week ? `KW ${w.week} / ${w.year}` : (w.label || 'Ohne KW')} ({w.order_count} Best.)
                </option>
              ))}
            </select>
          </div>
        <div className="relative w-64">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-gray-400" />
          <Input
            className="pl-9 h-9 text-sm"
            placeholder="Bestellung, Kunde, Produkt..."
            value={searchTerm}
            onChange={e => setSearchTerm(e.target.value)}
            data-testid="incoming-search"
          />
        </div>
      </div>

      {/* Items Table */}
      {loading ? (
        <div className="text-center py-12 text-gray-400">Laden...</div>
      ) : items.length === 0 ? (
        <div className="text-center py-12 text-gray-400">
          <Package className="h-10 w-10 mx-auto mb-2 opacity-30" />
          <p>Keine Positionen für diese Auswahl</p>
        </div>
      ) : (
        <>
          {/* Tolerance legend */}
          <div className="flex gap-4 text-xs text-gray-500">
            <span>Toleranz: &lt;20.000 Stk = <strong>-10% / +20%</strong> | &ge;20.000 Stk = <strong>-10% / +10%</strong></span>
          </div>

          <div className="border rounded-lg overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-gray-50 border-b">
                  <SortableTh sort={sort} columnKey="kw" className="text-center py-2.5 px-3 text-xs font-medium text-gray-500">KW</SortableTh>
                  <SortableTh sort={sort} columnKey="order_number" className="text-left py-2.5 px-3 text-xs font-medium text-gray-500">Bestellung</SortableTh>
                  <SortableTh sort={sort} columnKey="customer" className="text-left py-2.5 px-3 text-xs font-medium text-gray-500">Kunde</SortableTh>
                  <th className="text-left py-2.5 px-3 text-xs font-medium text-gray-500">Produkt / Maße</th>
                  <SortableTh sort={sort} columnKey="expected" className="text-right py-2.5 px-3 text-xs font-medium text-gray-500">Soll-Menge</SortableTh>
                  <SortableTh sort={sort} columnKey="delivered" className="text-right py-2.5 px-3 text-xs font-medium text-gray-500 w-36">Ist-Menge</SortableTh>
                  <th className="text-center py-2.5 px-3 text-xs font-medium text-gray-500">Toleranz</th>
                  <th className="text-center py-2.5 px-3 text-xs font-medium text-gray-500">Muster</th>
                  <SortableTh sort={sort} columnKey="logistics" className="text-center py-2.5 px-3 text-xs font-medium text-gray-500">Logistik</SortableTh>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {sort.sorted.map((group) => {
                  const isMulti = group.length > 1;
                  const orderNum = group[0].order_number;
                  const custName = group[0].customer_name;
                  const eligibleForSend = group.filter(i => !i.sent_to_logistics && i.delivered_quantity > 0);
                  const allSent = group.every(i => i.sent_to_logistics);
                  return (
                    <React.Fragment key={group[0].order_id}>
                      {/* Order Group Header (only for multi-item orders) */}
                      {isMulti && (
                        <tr className="bg-purple-50/60 border-b border-purple-100" data-testid={`order-group-${orderNum}`}>
                          <td colSpan={6} className="py-2 px-3">
                            <div className="flex items-center gap-2">
                              <Package className="h-4 w-4 text-purple-600" />
                              <span className="font-semibold text-sm text-purple-800">{orderNum}</span>
                              <span className="text-xs text-purple-500">— {custName} — {group.length} Positionen</span>
                            </div>
                          </td>
                          <td colSpan={2} className="py-2 px-3"></td>
                          <td className="py-2 px-3 text-center">
                            {allSent ? (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-green-50 border border-green-200 text-green-700">
                                <Check className="h-3 w-3" /> Alle gesendet
                              </span>
                            ) : eligibleForSend.length > 0 ? (
                              <Button size="sm" variant="outline" className="h-7 text-xs px-3 border-purple-300 text-purple-700 hover:bg-purple-50"
                                onClick={() => sendOrderToLogistics(group)} data-testid={`send-order-logistics-btn-${orderNum}`}>
                                <Send className="h-3 w-3 mr-1" /> Alle an Logistik ({eligibleForSend.length})
                              </Button>
                            ) : null}
                          </td>
                        </tr>
                      )}
                      {/* Individual Items */}
                      {group.map((item, subIdx) => {
                        const globalIdx = filteredItems.indexOf(item);
                        return renderItemRow(item, globalIdx, isMulti);
                      })}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Save button */}
          {hasEdits && (
            <div className="flex justify-end">
              <Button onClick={saveAll} disabled={saving} data-testid="warehouse-save-btn">
                {saving ? 'Speichern...' : 'Mengen speichern'}
              </Button>
            </div>
          )}
        </>
      )}

      {/* Email Modal + Reorder Modal wurden nach Produktionsplan verschoben (Etappe 3). */}


      {/* Reorder Modal wurde nach Produktionsplan verschoben (Etappe 3). */}

      <SampleBookingModal
        open={sampleModal.open}
        onClose={closeSampleModal}
        onConfirm={confirmSampleBooking}
        item={sampleModal.item}
        submitting={sampleModal.submitting}
      />
    </div>
  );
};

export default WarenEingangTab;
