import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { PackageCheck, Check, Flame, Search, Combine, Save, CheckCircle2, ChevronDown, ChevronRight, EyeOff, Unlink, Layers, Info, AlertTriangle, FlaskConical } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Input } from '../../components/ui/input';
import { useToast } from '../../hooks/use-toast';

const EURO_PALLET = { width: 80, length: 120, height: 14.4 };

const ShippingInfoBadge = ({ items }) => {
  const [open, setOpen] = useState(false);
  // Use shipping_info from the first item that has it
  const info = items.find(i => i.shipping_info)?.shipping_info;
  if (!info) return null;

  const hasDetails = info.delivery_address || info.labels || info.shipping_conditions || info.delivery_terms || info.delivery_time || info.sample_enol || info.calendar_week_request || info.max_pallet_height || info.has_loading_dock !== undefined;

  return (
    <div className="mt-1">
      <button
        className="flex items-center gap-1.5 text-xs text-blue-700 bg-blue-50 border border-blue-200 rounded px-2 py-1 hover:bg-blue-100 transition-colors"
        onClick={(e) => { e.stopPropagation(); setOpen(!open); }}
        data-testid="shipping-info-toggle"
      >
        <Info className="h-3.5 w-3.5" />
        <span>Versand & Lager</span>
        {open ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
      </button>
      {open && hasDetails && (
        <div className="mt-1 grid grid-cols-2 gap-x-4 gap-y-1 text-xs bg-blue-50/50 border border-blue-100 rounded p-2" onClick={e => e.stopPropagation()}>
          {info.delivery_address && <div><span className="text-gray-500">Lieferadresse:</span> <span className="font-medium">{info.delivery_address}</span></div>}
          {info.delivery_country && <div><span className="text-gray-500">Land:</span> <span className="font-medium">{info.delivery_country}</span></div>}
          {info.delivery_terms && <div><span className="text-gray-500">Lieferbed.:</span> <span className="font-medium">{info.delivery_terms}</span></div>}
          {info.delivery_time && <div><span className="text-gray-500">Anlieferzeiten:</span> <span className="font-medium">{info.delivery_time}</span></div>}
          {info.calendar_week_request && <div><span className="text-gray-500">KW-Wunsch:</span> <span className="font-medium">KW {info.calendar_week_request}</span></div>}
          {info.shipping_conditions && <div><span className="text-gray-500">Versand:</span> <span className="font-medium">{info.shipping_conditions}</span></div>}
          {info.labels && <div><span className="text-gray-500">Etiketten:</span> <span className="font-medium">{info.labels}</span></div>}
          {info.sample_enol && <div><span className="text-gray-500">Muster ENOL:</span> <span className="font-medium">{info.sample_enol}</span></div>}
          {info.max_pallet_height && <div><span className="text-gray-500">Max. Palettenhöhe:</span> <span className="font-semibold text-amber-700">{info.max_pallet_height} cm</span></div>}
          <div><span className="text-gray-500">Hebebühne:</span> <span className={`font-semibold ${info.has_loading_dock ? 'text-emerald-700' : 'text-orange-700'}`}>{info.has_loading_dock ? 'Ja' : 'Nein'}</span></div>
        </div>
      )}
    </div>
  );
};

const ExpandedPackingForm = ({ item, editedFields, setFieldValue, isGrouped }) => {
  const getVal = (field) => {
    if (item.id in editedFields && field in editedFields[item.id]) {
      return editedFields[item.id][field];
    }
    return item[field] ?? '';
  };

  const packType = getVal('pack_type') || '';
  const paletteType = getVal('palette_type') || '';

  const handlePaletteTypeChange = (value) => {
    setFieldValue(item.id, 'palette_type', value);
    if (value === 'euro') {
      setFieldValue(item.id, 'palette_width', 80);
      setFieldValue(item.id, 'palette_length', 120);
    }
  };

  // If item is in a pallet group, palette dims are managed at group level
  const showPaletteDims = !isGrouped && !item.pallet_group_id;

  return (
    <div className="px-4 pb-4 border-t bg-gray-50/50 space-y-3">
      <div className={`grid ${showPaletteDims ? 'grid-cols-5' : 'grid-cols-3'} gap-3 pt-3`}>
        <div>
          <label className="text-xs text-gray-500">Stk. verpackt</label>
          <Input className="h-8 text-sm" type="number"
            value={getVal('quantity_packed')}
            onChange={e => setFieldValue(item.id, 'quantity_packed', e.target.value)}
            data-testid={`verpackung-packed-qty-${item.id}`} />
        </div>
        {showPaletteDims && (
          <div>
            <label className="text-xs text-gray-500">Packart</label>
            <select className="h-8 w-full border rounded px-2 text-sm"
              value={packType}
              onChange={e => setFieldValue(item.id, 'pack_type', e.target.value)}
              data-testid={`verpackung-pack-type-${item.id}`}>
              <option value="">-</option>
              <option value="paket">Paket</option>
              <option value="palette">Palette</option>
            </select>
          </div>
        )}
        {showPaletteDims && packType === 'palette' && (
          <div>
            <label className="text-xs text-gray-500">Paletten-Art</label>
            <select className="h-8 w-full border rounded px-2 text-sm"
              value={paletteType}
              onChange={e => handlePaletteTypeChange(e.target.value)}
              data-testid={`verpackung-palette-type-${item.id}`}>
              <option value="">-</option>
              <option value="euro">Europalette</option>
              <option value="einweg">Einwegpalette</option>
            </select>
          </div>
        )}
        <div className={showPaletteDims ? 'col-span-2' : 'col-span-2'}>
          <label className="text-xs text-gray-500">Lager-Notiz</label>
          <Input className="h-8 text-sm"
            value={getVal('warehouse_notes')}
            onChange={e => setFieldValue(item.id, 'warehouse_notes', e.target.value)}
            placeholder="Lager-Notiz..."
            data-testid={`verpackung-notes-${item.id}`} />
        </div>
      </div>
      {showPaletteDims && packType === 'palette' && (
        <div className="grid grid-cols-3 gap-3">
          <div>
            <label className="text-xs text-gray-500">Palette Breite (cm)</label>
            <Input className="h-8 text-sm" type="number"
              value={getVal('palette_width')}
              onChange={e => setFieldValue(item.id, 'palette_width', e.target.value)} />
          </div>
          <div>
            <label className="text-xs text-gray-500">Palette Länge (cm)</label>
            <Input className="h-8 text-sm" type="number"
              value={getVal('palette_length')}
              onChange={e => setFieldValue(item.id, 'palette_length', e.target.value)} />
          </div>
          <div>
            <label className="text-xs text-gray-500">Palette Höhe (cm)</label>
            <div className="flex items-center gap-1">
              <Input className="h-8 text-sm" type="number"
                value={getVal('palette_height')}
                onChange={e => setFieldValue(item.id, 'palette_height', e.target.value)} />
              {paletteType === 'euro' && <span className="text-xs text-gray-400 whitespace-nowrap">+{EURO_PALLET.height}</span>}
            </div>
            {(() => {
              const maxH = item.shipping_info?.max_pallet_height;
              if (!maxH) return null;
              const currentH = (parseFloat(getVal('palette_height')) || 0) + (paletteType === 'euro' ? EURO_PALLET.height : 0);
              if (currentH > maxH) {
                return (
                  <div className="flex items-center gap-1 mt-1 text-xs text-red-600 bg-red-50 border border-red-200 rounded px-2 py-0.5" data-testid="height-warning">
                    <AlertTriangle className="h-3 w-3 shrink-0" />
                    <span>{currentH.toFixed(1)} cm überschreitet Max. {maxH} cm!</span>
                  </div>
                );
              }
              return null;
            })()}
          </div>
        </div>
      )}
      {item.notes && (
        <div>
          <label className="text-xs text-gray-500">Notiz aus Pickliste</label>
          <p className="text-sm text-gray-600 bg-white border rounded px-2 py-1.5">{item.notes}</p>
        </div>
      )}
    </div>
  );
};

const VerpackungTab = ({ apiClient }) => {
  const { toast } = useToast();
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [editedFields, setEditedFields] = useState({});
  const [saving, setSaving] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [markingDone, setMarkingDone] = useState(false);
  const [expandedIds, setExpandedIds] = useState(new Set());
  const [selectedIds, setSelectedIds] = useState(new Set());

  const loadItems = useCallback(() => {
    setLoading(true);
    apiClient.get('/warehouse/packing/items')
      .then(res => { setItems(res.data); setEditedFields({}); setSelectedIds(new Set()); })
      .catch(() => setItems([]))
      .finally(() => setLoading(false));
  }, [apiClient]);

  useEffect(() => { loadItems(); }, [loadItems]);

  const getVal = (item, field) => {
    if (item.id in editedFields && field in editedFields[item.id]) {
      return editedFields[item.id][field];
    }
    return item[field] ?? '';
  };

  const setFieldValue = (itemId, field, value) => {
    setEditedFields(prev => ({
      ...prev,
      [itemId]: { ...(prev[itemId] || {}), [field]: value }
    }));
  };

  const toggleExpand = (id) => {
    setExpandedIds(prev => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  };

  const toggleSelect = (id) => {
    setSelectedIds(prev => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  };

  const saveAll = async () => {
    const entries = Object.entries(editedFields)
      .filter(([, fields]) => Object.keys(fields).length > 0)
      .map(([itemId, fields]) => {
        const entry = { packing_item_id: itemId };
        for (const [k, v] of Object.entries(fields)) {
          if (k === 'quantity_packed') entry[k] = parseInt(v) || 0;
          else if (['palette_width', 'palette_length', 'palette_height'].includes(k)) entry[k] = v ? parseFloat(v) : null;
          else entry[k] = v || null;
        }
        return entry;
      });
    if (entries.length === 0) { toast({ title: "Keine Änderungen" }); return; }
    setSaving(true);
    try {
      await apiClient.put('/warehouse/packing/update', { items: entries });
      toast({ title: "Gespeichert", description: `${entries.length} Position(en) aktualisiert` });
      loadItems();
    } catch {
      toast({ title: "Fehler", variant: "destructive" });
    } finally { setSaving(false); }
  };

  const markDone = async (itemIds) => {
    setMarkingDone(true);
    try {
      const res = await apiClient.put('/warehouse/packing/mark-done', { packing_item_ids: itemIds });
      toast({ title: "Fertig", description: res.data.message });
      loadItems();
    } catch {
      toast({ title: "Fehler", variant: "destructive" });
    } finally { setMarkingDone(false); }
  };

  /**
   * Musterentnahme bestätigen: erst jetzt sinkt die Menge und der Musterbestand
   * entsteht. Beauftragt wird der Auftrag in der Packliste.
   */
  const [confirmingSample, setConfirmingSample] = useState(null);

  const confirmSampleRequest = async (item) => {
    setConfirmingSample(item.id);
    try {
      const res = await apiClient.post(`/samples/packing-request/${item.id}/confirm`);
      toast({ title: 'Muster entnommen', description: res.data.message });
      loadItems();
    } catch (err) {
      toast({
        title: 'Fehler',
        description: err.response?.data?.detail || 'Bestätigung fehlgeschlagen',
        variant: 'destructive',
      });
    } finally {
      setConfirmingSample(null);
    }
  };

  // Pallet group management
  const createPalletGroup = async () => {
    const ids = Array.from(selectedIds);
    if (ids.length < 2) {
      toast({ title: "Hinweis", description: "Mindestens 2 Positionen auswählen", variant: "destructive" });
      return;
    }
    // Check same customer
    const selectedItems = items.filter(i => selectedIds.has(i.id));
    const customers = new Set(selectedItems.map(i => i.customer_id || i.customer_name));
    if (customers.size > 1) {
      toast({ title: "Fehler", description: "Paletten-Gruppe nur für Positionen vom gleichen Kunden erlaubt", variant: "destructive" });
      return;
    }
    try {
      await apiClient.post('/warehouse/packing/group-pallet', { item_ids: ids });
      toast({ title: "Paletten-Gruppe erstellt", description: `${ids.length} Positionen auf eine Palette` });
      loadItems();
    } catch (err) {
      toast({ title: "Fehler", description: err?.response?.data?.detail || "Gruppierung fehlgeschlagen", variant: "destructive" });
    }
  };

  const ungroupPallet = async (groupId) => {
    try {
      await apiClient.post('/warehouse/packing/ungroup-pallet', { pallet_group_id: groupId });
      toast({ title: "Entgruppiert", description: "Paletten-Gruppe aufgelöst" });
      loadItems();
    } catch {
      toast({ title: "Fehler", variant: "destructive" });
    }
  };

  // Pallet group fields
  const [palletGroupFields, setPalletGroupFields] = useState({});

  const getPalletGroupVal = (pgid, field) => {
    if (palletGroupFields[pgid]?.[field] !== undefined) return palletGroupFields[pgid][field];
    const firstItem = items.find(i => i.pallet_group_id === pgid);
    if (firstItem) return firstItem[field] ?? '';
    return '';
  };

  const setPalletGroupFieldValue = (pgid, field, value, pgItems) => {
    setPalletGroupFields(prev => ({
      ...prev,
      [pgid]: { ...(prev[pgid] || {}), [field]: value }
    }));
    if (['palette_width', 'palette_length', 'palette_height', 'pack_type', 'palette_type'].includes(field)) {
      pgItems.forEach(item => setFieldValue(item.id, field, value));
    }
  };

  const handlePalletGroupPaletteTypeChange = (pgid, value, pgItems) => {
    setPalletGroupFieldValue(pgid, 'palette_type', value, pgItems);
    if (value === 'euro') {
      setPalletGroupFieldValue(pgid, 'palette_width', 80, pgItems);
      setPalletGroupFieldValue(pgid, 'palette_length', 120, pgItems);
    }
  };

  const hasEdits = Object.keys(editedFields).length > 0;
  const urgentCount = items.filter(i => i.is_urgent).length;
  const anonymousCount = items.filter(i => i.is_anonymous).length;

  const filteredItems = useMemo(() => {
    if (!searchTerm.trim()) return items;
    const q = searchTerm.toLowerCase();
    return items.filter(i =>
      (i.order_number || '').toLowerCase().includes(q) ||
      (i.customer_name || '').toLowerCase().includes(q) ||
      (i.article_name || '').toLowerCase().includes(q) ||
      (i.variant_number || '').toLowerCase().includes(q) ||
      (i.customer_number || '').toLowerCase().includes(q)
    );
  }, [items, searchTerm]);

  // Group by freight_group_id
  const freightGroups = {};
  const ungrouped = [];
  filteredItems.forEach(item => {
    if (item.freight_group_id) {
      if (!freightGroups[item.freight_group_id]) freightGroups[item.freight_group_id] = [];
      freightGroups[item.freight_group_id].push(item);
    } else {
      ungrouped.push(item);
    }
  });

  // Sub-group ungrouped items by pallet_group_id
  const ungroupedPalletGroups = {};
  const trulyUngrouped = [];
  ungrouped.forEach(item => {
    if (item.pallet_group_id) {
      if (!ungroupedPalletGroups[item.pallet_group_id]) ungroupedPalletGroups[item.pallet_group_id] = [];
      ungroupedPalletGroups[item.pallet_group_id].push(item);
    } else {
      trulyUngrouped.push(item);
    }
  });

  // Check if selected items can form a pallet group (same customer, 2+)
  const selectedItems = items.filter(i => selectedIds.has(i.id));
  const selectedCustomers = new Set(selectedItems.map(i => i.customer_id || i.customer_name));
  const canCreatePalletGroup = selectedIds.size >= 2 && selectedCustomers.size === 1;

  const renderItemRow = (item, showFertigBtn = true, showCheckbox = true) => {
    const packed = parseInt(getVal(item, 'quantity_packed')) || 0;
    const total = item.quantity_production || 0;
    const progress = total > 0 ? Math.min(100, Math.round((packed / total) * 100)) : 0;
    const expanded = expandedIds.has(item.id);
    const selected = selectedIds.has(item.id);

    return (
      <div key={item.id} className={`border-b last:border-b-0 ${item.is_urgent ? 'bg-red-50/60' : ''} ${selected ? 'ring-1 ring-inset ring-blue-300' : ''}`} data-testid={`verpackung-item-${item.id}`}>
        <div className="flex items-center gap-3 px-3 py-2.5 cursor-pointer hover:bg-gray-50/50" onClick={() => toggleExpand(item.id)}>
          {showCheckbox && !item.pallet_group_id && (
            <input type="checkbox" checked={selected} className="h-4 w-4 rounded shrink-0"
              onClick={e => e.stopPropagation()} onChange={() => toggleSelect(item.id)}
              data-testid={`pallet-select-${item.id}`} />
          )}
          {expanded ? <ChevronDown className="h-4 w-4 text-gray-400 shrink-0" /> : <ChevronRight className="h-4 w-4 text-gray-400 shrink-0" />}
          <div className="flex-1 grid grid-cols-7 gap-2 text-sm items-center">
            <div>
              <p className="font-mono text-xs">{item.order_number}</p>
              {item.is_anonymous && <span className="text-[10px] font-bold text-indigo-600 bg-indigo-100 px-1.5 py-0.5 rounded mt-0.5 inline-block">ANONYM</span>}
              {item.is_urgent && <span className="text-[10px] font-bold text-red-600 bg-red-100 px-1.5 py-0.5 rounded mt-0.5 inline-block">EILIG</span>}
            </div>
            <div>
              <p className="font-medium text-gray-800 truncate">{item.customer_name}</p>
              <p className="text-xs text-gray-400">{item.customer_number}</p>
            </div>
            <div>
              <p className="font-medium truncate">{item.article_name}</p>
              {item.variant_number && <p className="text-xs text-gray-500 truncate">{item.variant_number}</p>}
            </div>
            <div className="text-right font-mono text-gray-600">
              {(total).toLocaleString('de-DE')}
            </div>
            <div className="text-right font-mono font-medium">
              {packed.toLocaleString('de-DE')}
            </div>
            <div>
              <div className="flex items-center gap-2">
                <div className="flex-1 h-2 bg-gray-200 rounded-full overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all ${progress >= 100 ? 'bg-green-500' : progress > 50 ? 'bg-blue-500' : 'bg-amber-500'}`}
                    style={{ width: `${progress}%` }}
                  />
                </div>
                <span className="text-xs text-gray-500 w-8 text-right">{progress}%</span>
              </div>
            </div>
            <div className="flex items-center justify-end">
              {showFertigBtn && !item.freight_group_id && !item.pallet_group_id && (
                <Button
                  size="sm" variant="outline"
                  className="h-7 text-xs text-green-700 border-green-300 hover:bg-green-50"
                  disabled={markingDone}
                  onClick={(e) => { e.stopPropagation(); markDone([item.id]); }}
                  data-testid={`mark-done-btn-${item.id}`}
                >
                  <CheckCircle2 className="h-3.5 w-3.5 mr-1" /> Fertig
                </Button>
              )}
            </div>
          </div>
        </div>
        {/* Offener Musterauftrag aus der Packliste — bewusst immer sichtbar,
            nicht erst beim Aufklappen: er ist ein Arbeitsauftrag. */}
        {item.sample_request && (
          <div className="mx-3 mb-2 px-3 py-2 rounded border border-purple-200 bg-purple-50 flex items-center justify-between gap-3"
            data-testid={`sample-request-${item.id}`}>
            <div className="flex items-center gap-2 text-sm">
              <FlaskConical className="h-4 w-4 text-purple-700 shrink-0" />
              <span className="text-purple-900">
                <strong>Muster entnehmen: {(item.sample_request.quantity || 0).toLocaleString('de-DE')} Stk.</strong>
                {item.sample_request.location && ` · Lagerplatz ${item.sample_request.location}`}
                {item.sample_request.note && ` · ${item.sample_request.note}`}
              </span>
            </div>
            <Button
              size="sm"
              className="h-7 text-xs bg-purple-700 hover:bg-purple-800 shrink-0"
              disabled={confirmingSample === item.id}
              onClick={(e) => { e.stopPropagation(); confirmSampleRequest(item); }}
              data-testid={`confirm-sample-${item.id}`}
            >
              <Check className="h-3.5 w-3.5 mr-1" /> Muster entnommen
            </Button>
          </div>
        )}
        {expanded && (
          <>
            {item.shipping_info && !item.freight_group_id && !item.pallet_group_id && (
              <div className="px-4 pt-2">
                <ShippingInfoBadge items={[item]} />
              </div>
            )}
            <ExpandedPackingForm item={item} editedFields={editedFields} setFieldValue={setFieldValue} isGrouped={!!item.freight_group_id || !!item.pallet_group_id} />
          </>
        )}
      </div>
    );
  };

  const renderPalletGroup = (pgid, pgItems) => {
    const totalHeight = parseFloat(getPalletGroupVal(pgid, 'palette_height')) || 0;
    const pgPackType = getPalletGroupVal(pgid, 'pack_type') || 'palette';
    const pgPaletteType = getPalletGroupVal(pgid, 'palette_type') || '';
    const allIds = pgItems.map(i => i.id);
    const maxPalletHeight = pgItems.find(i => i.shipping_info?.max_pallet_height)?.shipping_info?.max_pallet_height;
    const effectiveHeight = totalHeight + (pgPaletteType === 'euro' ? EURO_PALLET.height : 0);
    const heightExceeded = maxPalletHeight && effectiveHeight > maxPalletHeight;

    return (
      <div key={pgid} className={`mb-2 border-2 rounded-lg overflow-hidden ${heightExceeded ? 'border-red-300 bg-red-50/10' : 'border-teal-200 bg-teal-50/20'}`} data-testid={`pallet-group-${pgid}`}>
        <div className="px-4 py-2 bg-teal-50/50 space-y-2">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Layers className="h-4 w-4 text-teal-600" />
              <span className="text-xs font-medium text-teal-700">Paletten-Gruppe ({pgItems.length} Pos.)</span>
              {totalHeight > 0 && !heightExceeded && (
                <span className="text-xs text-gray-500">Höhe: {totalHeight.toFixed(1)} cm</span>
              )}
              {heightExceeded && (
                <span className="flex items-center gap-1 text-xs font-semibold text-red-600 bg-red-50 border border-red-200 rounded px-1.5 py-0.5" data-testid={`pallet-group-height-warning-${pgid}`}>
                  <AlertTriangle className="h-3 w-3" />
                  {effectiveHeight.toFixed(1)} cm {'›'} Max. {maxPalletHeight} cm
                </span>
              )}
            </div>
            <div className="flex gap-2">
              <button
                className="h-7 px-2 rounded text-xs flex items-center gap-1 bg-gray-100 text-gray-500 hover:bg-gray-200 transition-colors"
                onClick={() => ungroupPallet(pgid)}
                data-testid={`ungroup-pallet-btn-${pgid}`}
              >
                <Unlink className="h-3.5 w-3.5" /> Entgruppieren
              </button>
            </div>
          </div>
          <ShippingInfoBadge items={pgItems} />
          {/* Pallet group palette fields */}
          <div className="grid grid-cols-5 gap-3 pt-1 pb-1">
            <div>
              <label className="text-xs text-gray-500">Packart</label>
              <select className="h-8 w-full border rounded px-2 text-sm bg-white"
                value={pgPackType}
                onChange={e => setPalletGroupFieldValue(pgid, 'pack_type', e.target.value, pgItems)}
                data-testid={`pallet-group-pack-type-${pgid}`}>
                <option value="">-</option>
                <option value="paket">Paket</option>
                <option value="palette">Palette</option>
              </select>
            </div>
            {pgPackType === 'palette' && (
              <>
                <div>
                  <label className="text-xs text-gray-500">Paletten-Art</label>
                  <select className="h-8 w-full border rounded px-2 text-sm bg-white"
                    value={pgPaletteType}
                    onChange={e => handlePalletGroupPaletteTypeChange(pgid, e.target.value, pgItems)}
                    data-testid={`pallet-group-palette-type-${pgid}`}>
                    <option value="">-</option>
                    <option value="euro">Europalette</option>
                    <option value="einweg">Einwegpalette</option>
                  </select>
                </div>
                <div>
                  <label className="text-xs text-gray-500">Breite (cm)</label>
                  <Input className="h-8 text-sm bg-white" type="number"
                    value={getPalletGroupVal(pgid, 'palette_width')}
                    onChange={e => setPalletGroupFieldValue(pgid, 'palette_width', e.target.value, pgItems)}
                    data-testid={`pallet-group-width-${pgid}`} />
                </div>
                <div>
                  <label className="text-xs text-gray-500">Länge (cm)</label>
                  <Input className="h-8 text-sm bg-white" type="number"
                    value={getPalletGroupVal(pgid, 'palette_length')}
                    onChange={e => setPalletGroupFieldValue(pgid, 'palette_length', e.target.value, pgItems)}
                    data-testid={`pallet-group-length-${pgid}`} />
                </div>
                <div>
                  <label className="text-xs text-gray-500">Höhe (cm)</label>
                  <div className="flex items-center gap-1">
                    <Input className={`h-8 text-sm bg-white ${heightExceeded ? 'border-red-400 ring-1 ring-red-300' : ''}`} type="number"
                      value={getPalletGroupVal(pgid, 'palette_height')}
                      onChange={e => setPalletGroupFieldValue(pgid, 'palette_height', e.target.value, pgItems)}
                      data-testid={`pallet-group-height-${pgid}`} />
                    {pgPaletteType === 'euro' && <span className="text-xs text-gray-400 whitespace-nowrap">+{EURO_PALLET.height}</span>}
                  </div>
                  {heightExceeded && (
                    <div className="flex items-center gap-1 mt-1 text-xs text-red-600" data-testid={`pallet-group-height-input-warning-${pgid}`}>
                      <AlertTriangle className="h-3 w-3 shrink-0" />
                      <span>Max. {maxPalletHeight} cm überschritten!</span>
                    </div>
                  )}
                </div>
              </>
            )}
          </div>
        </div>
        {pgItems.map(item => renderItemRow(item, false, false))}
      </div>
    );
  };

  const renderFreightGroup = (gid, gItems) => {
    const anyUrgent = gItems.some(i => i.is_urgent);
    const anyAnonymous = gItems.some(i => i.is_anonymous);
    const allIds = gItems.map(i => i.id);

    // Sub-group by pallet_group_id within this freight group
    const palletSubGroups = {};
    const freightUngrouped = [];
    gItems.forEach(item => {
      if (item.pallet_group_id) {
        if (!palletSubGroups[item.pallet_group_id]) palletSubGroups[item.pallet_group_id] = [];
        palletSubGroups[item.pallet_group_id].push(item);
      } else {
        freightUngrouped.push(item);
      }
    });

    return (
      <div key={gid} className={`mb-4 border-2 rounded-lg overflow-hidden ${anyUrgent ? 'border-red-200 bg-red-50/10' : 'border-purple-200 bg-purple-50/20'}`} data-testid={`freight-group-${gid}`}>
        <div className="px-4 py-2 bg-purple-50/50">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Combine className="h-4 w-4 text-purple-500" />
              <span className="text-xs font-medium text-purple-700">Frachtgruppe ({gItems.length} Pos.)</span>
              {anyAnonymous && (
                <span className="text-[10px] font-bold text-indigo-600 bg-indigo-100 px-1.5 py-0.5 rounded flex items-center gap-1">
                  <EyeOff className="h-3 w-3" /> ANONYM
                </span>
              )}
              {anyUrgent && (
                <span className="text-[10px] font-bold text-red-600 bg-red-100 px-1.5 py-0.5 rounded flex items-center gap-1">
                  <Flame className="h-3 w-3" /> EILIG
                </span>
              )}
            </div>
            <Button
              size="sm" variant="outline"
              className="h-7 text-xs text-green-700 border-green-300 hover:bg-green-50"
              disabled={markingDone}
              onClick={() => markDone(allIds)}
              data-testid={`mark-done-group-${gid}`}
            >
              <CheckCircle2 className="h-3.5 w-3.5 mr-1" /> Gruppe fertig
            </Button>
          </div>
          <ShippingInfoBadge items={gItems} />
        </div>
        <div className="p-2 space-y-2">
          {/* Pallet sub-groups within freight group */}
          {Object.entries(palletSubGroups).map(([pgid, pgItems]) => renderPalletGroup(pgid, pgItems))}
          {/* Ungrouped items within freight group */}
          {freightUngrouped.length > 0 && (
            <div className="border rounded-lg overflow-hidden">
              {freightUngrouped.map(item => renderItemRow(item, false, true))}
            </div>
          )}
        </div>
      </div>
    );
  };

  return (
    <div className="space-y-4">
      {/* Summary + Search + Pallet group button */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="knopfleiste gap-4 items-center">
          <div className="bg-gray-50 rounded-lg px-4 py-2.5 text-sm">
            <span className="text-gray-500">In Kommissionierung:</span> <span className="font-bold">{items.length}</span> Positionen
          </div>
          {anonymousCount > 0 && (
            <span className="inline-flex items-center gap-1 px-3 py-1 rounded-full text-xs font-medium bg-indigo-100 text-indigo-700">
              <EyeOff className="h-3.5 w-3.5" />
              <span className="font-bold">{anonymousCount}</span> ANONYM
            </span>
          )}
          {urgentCount > 0 && (
            <div className="bg-red-50 rounded-lg px-4 py-2.5 text-sm text-red-700 flex items-center gap-1.5">
              <Flame className="h-4 w-4" />
              <span className="font-bold">{urgentCount}</span> EILIG
            </div>
          )}
          {selectedIds.size >= 2 && (
            <Button size="sm" className={`h-8 text-xs ${canCreatePalletGroup ? 'bg-teal-600 hover:bg-teal-700' : 'bg-gray-300 cursor-not-allowed'}`}
              disabled={!canCreatePalletGroup}
              onClick={createPalletGroup}
              data-testid="create-pallet-group-btn">
              <Layers className="h-3.5 w-3.5 mr-1" /> Paletten-Gruppe erstellen ({selectedIds.size})
            </Button>
          )}
          {selectedIds.size >= 2 && !canCreatePalletGroup && selectedCustomers.size > 1 && (
            <span className="text-xs text-red-500">Nur gleicher Kunde erlaubt</span>
          )}
        </div>
        <div className="relative w-64">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-gray-400" />
          <Input className="pl-9 h-9 text-sm" placeholder="Bestellung, Kunde, Produkt..."
            value={searchTerm} onChange={e => setSearchTerm(e.target.value)}
            data-testid="verpackung-search" />
        </div>
      </div>

      {loading ? (
        <div className="text-center py-12 text-gray-400">Laden...</div>
      ) : items.length === 0 ? (
        <div className="text-center py-12 text-gray-400">
          <PackageCheck className="h-10 w-10 mx-auto mb-2 opacity-30" />
          <p>Keine Positionen in der Kommissionierung</p>
          <p className="text-xs mt-1 text-gray-300">Positionen werden aus der Pickliste (Logistik) hierher gesendet</p>
        </div>
      ) : (
        <>
          {/* Kopf und Zeilen teilen sich feste Spalten: schmal wird die Liste als
              Ganzes gewischt, statt zusammengedrueckt zu werden. */}
          <div className="max-md:overflow-x-auto">
            <div className="max-md:min-w-[60rem] space-y-4">
              {/* Table header */}
              <div className="grid grid-cols-7 gap-2 px-14 text-xs font-medium text-gray-500 uppercase tracking-wider">
                <span>Bestellung</span>
                <span>Kunde</span>
                <span>Produkt</span>
                <span className="text-right">Prod.-Menge</span>
                <span className="text-right">Verpackt</span>
                <span className="text-center">Fortschritt</span>
                <span></span>
              </div>

              {/* Freight groups */}
              {Object.entries(freightGroups).map(([gid, gItems]) => renderFreightGroup(gid, gItems))}

              {/* Standalone pallet groups (no freight group) */}
              {Object.entries(ungroupedPalletGroups).map(([pgid, pgItems]) => renderPalletGroup(pgid, pgItems))}

              {/* Truly ungrouped items */}
              {trulyUngrouped.length > 0 && (
                <div className="border rounded-lg overflow-hidden">
                  {trulyUngrouped.map(item => renderItemRow(item))}
                </div>
              )}
            </div>
          </div>

          {hasEdits && (
            <div className="flex justify-end">
              <Button onClick={saveAll} disabled={saving} data-testid="verpackung-save-btn" className="bg-[#86154B] hover:bg-[#6e1140]">
                <Save className="h-4 w-4 mr-1" />
                {saving ? 'Speichern...' : 'Änderungen speichern'}
              </Button>
            </div>
          )}
        </>
      )}
    </div>
  );
};

export default VerpackungTab;
