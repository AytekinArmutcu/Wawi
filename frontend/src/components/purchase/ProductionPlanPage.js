import { masseText } from '../shared/masse';
import React, { useState, useEffect, useCallback } from 'react';
import { useToast } from '../../hooks/use-toast';
import { ladefehler } from '../../utils/ladefehler';
import { createPropertyResolver } from '../../utils/propertyResolver';
import ProductionPlanHeader from './production/ProductionPlanHeader';
import ProductionPlanTable from './production/ProductionPlanTable';
import QuickPurchaseOrderModal from './QuickPurchaseOrderModal';

const getWeekNumber = (date) => {
  const d = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
  const dayNum = d.getUTCDay() || 7;
  d.setUTCDate(d.getUTCDate() + 4 - dayNum);
  const yearStart = new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
  return Math.ceil((((d - yearStart) / 86400000) + 1) / 7);
};

const formatDimensions = (item) => {
  // Ohne Länge (Meterware) „Breite 400 mm“, kein Strich als Ersatz (shared/masse).
  let result = masseText(item.width, item.length, { trenner: ' × ' }) || '-';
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

const ProductionPlanPage = ({ apiClient }) => {
  const { toast } = useToast();

  const [entries, setEntries] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedWeek, setSelectedWeek] = useState(null);
  const [selectedYear, setSelectedYear] = useState(null);
  const [editingId, setEditingId] = useState(null);
  const [editForm, setEditForm] = useState({});
  const [searchTerm, setSearchTerm] = useState('');
  const [searchMode, setSearchMode] = useState(false);
  const [allEntries, setAllEntries] = useState([]);
  const [suppliers, setSuppliers] = useState([]);
  const [selectedSupplierId, setSelectedSupplierId] = useState('');
  const [expandedRows, setExpandedRows] = useState({});
  const [orderItems, setOrderItems] = useState({});
  const [loadingItems, setLoadingItems] = useState({});
  const [resolveProperty, setResolveProperty] = useState(() => (v) => v);
  const [showQuickCreate, setShowQuickCreate] = useState(false);
  const [quickCreateKey, setQuickCreateKey] = useState(0);
  const openQuickCreate = () => { setQuickCreateKey((k) => k + 1); setShowQuickCreate(true); };

  // Init: current week + load settings
  useEffect(() => {
    const today = new Date();
    setSelectedWeek(getWeekNumber(today));
    setSelectedYear(today.getFullYear());

    apiClient.get('/product-settings').then(res => {
      if (res.data) setResolveProperty(() => createPropertyResolver(res.data));
    }).catch(ladefehler(toast, 'Produkteinstellungen'));

    apiClient.get('/suppliers').then(res => {
      const data = res.data;
      setSuppliers(Array.isArray(data) ? data : data?.suppliers || []);
    }).catch(ladefehler(toast, 'Lieferanten'));
  }, [toast]);

  // `quiet: true` lädt ohne Spinner nach – sonst ersetzt der Ladezustand die
  // gesamte Tabelle und eine aufgeklappte Zeile flackert bei jeder Änderung.
  const fetchProductionPlan = useCallback(async ({ quiet = false } = {}) => {
    if (!quiet) setLoading(true);
    try {
      let url = `/production-plan?week=${selectedWeek}&year=${selectedYear}`;
      if (selectedSupplierId) url += `&supplier_id=${selectedSupplierId}`;
      const response = await apiClient.get(url);
      setEntries(response.data);
    } catch {
      toast({ title: "Fehler", description: "Produktionsplan konnte nicht geladen werden", variant: "destructive" });
    } finally {
      if (!quiet) setLoading(false);
    }
  }, [selectedWeek, selectedYear, selectedSupplierId, apiClient, toast]);

  /**
   * Nach dem Anlegen/Ändern/Löschen einer Lieferung: Mengenspalte neu berechnen
   * lassen. Ein lokales Hochzählen reicht nicht – das Backend baut die Zeilen aus
   * den Lieferungen auf (eine Zeile je KW + Rest-Zeile), eine neue Lieferung kann
   * also Zeilen entstehen oder verschwinden lassen.
   */
  const handleDeliveriesChanged = useCallback(async (entryId) => {
    // Positions-Cache der zugeklappten Geschwisterzeilen verwerfen: Lieferungen
    // hängen an den Positionen der Bestellung und sind damit über alle KW-Zeilen
    // derselben `{poId}::{supplierId}`-Gruppe geteilt. Sie werden beim nächsten
    // Aufklappen ohnehin neu geladen.
    const base = String(entryId || '').split('::').slice(0, 2).join('::');
    if (base) {
      setOrderItems(prev => {
        const next = { ...prev };
        Object.keys(next).forEach(key => {
          if (key !== entryId && key.startsWith(`${base}::`)) delete next[key];
        });
        return next;
      });
    }

    // Die auslösende Zeile ist aufgeklappt: direkt ersetzen statt löschen,
    // sonst wäre der Detailbereich bis zum Nachladen kurz leer.
    const refreshItems = entryId
      ? apiClient.get(`/production-plan/${entryId}/order-items`)
          .then(res => setOrderItems(prev => ({ ...prev, [entryId]: res.data })))
          .catch(() => {
            // Zeile existiert nach der Änderung evtl. nicht mehr (z. B. Rest-Zeile
            // vollständig beliefert) – dann Cache-Eintrag einfach entfernen.
            setOrderItems(prev => {
              const next = { ...prev };
              delete next[entryId];
              return next;
            });
          })
      : Promise.resolve();

    await Promise.all([fetchProductionPlan({ quiet: true }), refreshItems]);
  }, [fetchProductionPlan, apiClient]);

  useEffect(() => {
    if (selectedWeek && selectedYear) fetchProductionPlan();
  }, [selectedWeek, selectedYear, selectedSupplierId, fetchProductionPlan]);

  const navigateWeek = (direction) => {
    let newWeek = selectedWeek + direction;
    let newYear = selectedYear;
    if (newWeek > 52) { newWeek = 1; newYear += 1; }
    else if (newWeek < 1) { newWeek = 52; newYear -= 1; }
    setSelectedWeek(newWeek);
    setSelectedYear(newYear);
  };

  const toggleRowExpanded = async (entryId) => {
    if (expandedRows[entryId]) {
      setExpandedRows(prev => ({ ...prev, [entryId]: false }));
    } else {
      setExpandedRows(prev => ({ ...prev, [entryId]: true }));
      if (!orderItems[entryId]) {
        setLoadingItems(prev => ({ ...prev, [entryId]: true }));
        try {
          const response = await apiClient.get(`/production-plan/${entryId}/order-items`);
          setOrderItems(prev => ({ ...prev, [entryId]: response.data }));
        } catch {
          toast({ title: "Fehler", description: "Positionen konnten nicht geladen werden", variant: "destructive" });
        } finally {
          setLoadingItems(prev => ({ ...prev, [entryId]: false }));
        }
      }
    }
  };

  const startEdit = (entry) => {
    setEditingId(entry.id);
    setEditForm({
      is_repeat_order: entry.is_repeat_order,
      anonymous_labels: entry.anonymous_labels,
      delivery_week: entry.delivery_week || selectedWeek,
      delivery_year: entry.delivery_year || selectedYear,
      total_delivered: entry.total_delivered || 0,
      // `notes` bewusst NICHT aufnehmen: PUT /production-plan/{id} schreibt damit
      // `purchase_orders.notes` – und die steht auf dem Bestell-PDF und in der Mail
      // an den Lieferanten (services/templates/purchase_order.py). Der Produktions-
      // plan hat kein Eingabefeld dafür; ohne den Schlüssel kann auch nichts
      // versehentlich überschrieben werden. Interne Hinweise gehören an die
      // Lieferung (Notizfeld dort) oder in `internal_notes` der Bestellung.
    });
  };

  const saveEdit = async (entryId) => {
    try {
      await apiClient.put(`/production-plan/${entryId}`, editForm);
      toast({ title: "Erfolg", description: "Eintrag erfolgreich aktualisiert" });
      setEditingId(null);
      fetchProductionPlan();
    } catch {
      toast({ title: "Fehler", description: "Eintrag konnte nicht gespeichert werden", variant: "destructive" });
    }
  };

  const cancelEdit = () => { setEditingId(null); setEditForm({}); };

  const handleSearch = async () => {
    if (!searchTerm.trim()) { setSearchMode(false); setAllEntries([]); return; }
    setLoading(true);
    setSearchMode(true);
    try {
      const response = await apiClient.get(`/production-plan/search?q=${encodeURIComponent(searchTerm)}`);
      setAllEntries(response.data);
    } catch {
      toast({ title: "Fehler", description: "Suche konnte nicht durchgeführt werden", variant: "destructive" });
    } finally {
      setLoading(false);
    }
  };

  const clearSearch = () => { setSearchTerm(''); setSearchMode(false); setAllEntries([]); fetchProductionPlan(); };

  const saveDeliveredQuantity = async (entryId, itemIndex, quantity) => {
    try {
      const res = await apiClient.put(`/production-plan/${entryId}/items/${itemIndex}/delivered-quantity`, { delivered_quantity: quantity ? parseInt(quantity) : null });
      setOrderItems(prev => {
        const updated = { ...prev };
        if (updated[entryId]?.items?.[itemIndex]) {
          updated[entryId] = { ...updated[entryId], items: [...updated[entryId].items] };
          updated[entryId].items[itemIndex] = {
            ...updated[entryId].items[itemIndex],
            delivered_quantity: quantity ? parseInt(quantity) : null,
            ready_for_incoming: res.data?.ready_for_incoming || false
          };
        }
        return updated;
      });
      // Refresh the production plan to update the total_delivered column
      fetchProductionPlan();
      toast({ title: "Gespeichert", description: "Gelieferte Menge aktualisiert" });
    } catch {
      toast({ title: "Fehler", description: "Konnte nicht gespeichert werden", variant: "destructive" });
    }
  };

  const displayedEntries = searchMode ? allEntries : entries;

  if (loading && selectedWeek) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <ProductionPlanHeader
        searchTerm={searchTerm}
        setSearchTerm={setSearchTerm}
        searchMode={searchMode}
        onSearch={handleSearch}
        onClearSearch={clearSearch}
        allEntriesCount={allEntries.length}
        suppliers={suppliers}
        selectedSupplierId={selectedSupplierId}
        setSelectedSupplierId={setSelectedSupplierId}
        selectedWeek={selectedWeek}
        selectedYear={selectedYear}
        onNavigateWeek={navigateWeek}
        onCreateOrder={openQuickCreate}
      />

      <div className="card">
        <div className="card-body">
          <ProductionPlanTable
            entries={displayedEntries}
            selectedWeek={selectedWeek}
            selectedYear={selectedYear}
            editingId={editingId}
            editForm={editForm}
            setEditForm={setEditForm}
            expandedRows={expandedRows}
            loadingItems={loadingItems}
            orderItems={orderItems}
            onToggleExpand={toggleRowExpanded}
            onStartEdit={startEdit}
            onSaveEdit={saveEdit}
            onCancelEdit={cancelEdit}
            resolveProperty={resolveProperty}
            formatDimensions={formatDimensions}
            saveDeliveredQuantity={saveDeliveredQuantity}
            onDeliveriesChanged={handleDeliveriesChanged}
            apiClient={apiClient}
          />
        </div>
      </div>

      <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
        <p className="text-sm text-blue-800">
          <strong>Hinweis:</strong> Der Produktionsplan wird automatisch bef&uuml;llt, sobald eine Einkaufsbestellung
          den Status &quot;Bestellt&quot; erh&auml;lt. Klappen Sie eine Zeile auf, um pro Position die gelieferte Menge einzutragen.
          Nach dem Speichern erscheint die Position automatisch im <strong>Wareneingang</strong>.
        </p>
      </div>

      <QuickPurchaseOrderModal
        key={quickCreateKey}
        show={showQuickCreate}
        onClose={() => setShowQuickCreate(false)}
        onCreated={() => fetchProductionPlan()}
        apiClient={apiClient}
      />
    </div>
  );
};

export default ProductionPlanPage;
