import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { FileCheck, FolderPlus, X, Search, ChevronDown, ChevronRight, Combine } from 'lucide-react';
import { useToast } from '../../hooks/use-toast';
import { useMitarbeiterAuswahl } from '../shared/useMitarbeiterAuswahl';

import { useConfirm } from '../../hooks/useConfirm';
import { CreatorFilter, matchesCreatorFilter } from '../shared/CreatorFilter';
import { useCreatorFilters } from '../shared/useCreatorFilters';
import { useTableSort, SortableTh, creatorSortName } from '../shared/useTableSort';
import JahrFilter from '../shared/JahrFilter';
import {
  anzeigeOptionen, anzeigeWort, statusLabel, statusSortwert,
} from '../shared/belegStatus';
import { BelegStatus } from '../shared/BelegStatusFeld';
import { useVorgaenge } from '../shared/useVorgaenge';
import { useOrdner } from '../shared/ordner/useOrdner';
import { useBelegAuswahl } from '../shared/ordner/useBelegAuswahl';
import { OrdnerLeiste } from '../shared/ordner/OrdnerLeiste';
import { OrdnerDialog } from '../shared/ordner/OrdnerDialog';
import { OrdnerAuswahlLeiste } from '../shared/ordner/OrdnerAuswahlLeiste';
import { AuswahlKopf, AuswahlLeer, AuswahlZelle, OrdnerFeld } from '../shared/ordner/OrdnerZellen';
import { kuerzelZuNutzer, nutzerTitel } from '../../utils/vertreterKuerzel';
const PurchaseOrdersPage = ({ apiClient }) => {
  const navigate = useNavigate();
  const confirm = useConfirm();
  const { toast } = useToast();
  const [orders, setOrders] = useState([]);
  const vorgaenge = useVorgaenge(orders.map((o) => o.project_number));
  // Schlanke Mitarbeiterliste fuer Kuerzel, Namen und Ersteller-Filter -
  // fuer jeden Angemeldeten (GET /users/lookup, CLAUDE.md §5.11).
  const { mitarbeiter: users } = useMitarbeiterAuswahl(apiClient, toast);
  const [loading, setLoading] = useState(true);
  
  // Search state
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  // Ersteller-Filter (Mehrfachauswahl), Vorbelegung = nur eigene Bestellungen
  // Gemeinsam für alle fünf Belegübersichten, je Benutzer gemerkt (shared/useCreatorFilters).
  const [creatorFilters, setCreatorFilters] = useCreatorFilters(users);
  const [expandedGroups, setExpandedGroups] = useState({});
  
  // Combine state
  const [combineMode, setCombineMode] = useState(false);
  const [selectedOrders, setSelectedOrders] = useState(new Set());
  const [combining, setCombining] = useState(false);

  // Der Jahresfilter geht an den **Server** (AUDIT.md #41): ohne ihn kommen
  // nur die 2.000 neuesten Belege an, und die Suche in dieser Tabelle findet
  // einen aelteren nie - er ist gar nicht geladen.
  const [jahr, setJahr] = useState(0);

  useEffect(() => {
    fetchData();
  }, [jahr]);

  const fetchData = async () => {
    try {
      const ordersRes = await apiClient.get('/purchase-orders', { params: jahr ? { jahr } : {} });
      setOrders(ordersRes.data);
    } catch (error) {
      console.error('Error loading data:', error);
    } finally {
      setLoading(false);
    }
  };

  const toggleOrderSelection = (orderId) => {
    setSelectedOrders(prev => {
      const next = new Set(prev);
      if (next.has(orderId)) next.delete(orderId);
      else next.add(orderId);
      return next;
    });
  };

  const canCombineSelected = () => {
    if (selectedOrders.size < 2) return { ok: false, reason: 'Mindestens 2 Bestellungen auswählen' };
    const selected = orders.filter(o => selectedOrders.has(o.id));
    const suppliers = new Set(selected.map(o => o.supplier_id || o.supplier_name).filter(Boolean));
    if (suppliers.size > 1) return { ok: false, reason: 'Nur Bestellungen desselben Lieferanten können kombiniert werden' };
    if (suppliers.size === 0) return { ok: false, reason: 'Bestellungen haben keinen Lieferanten' };
    return { ok: true, reason: null };
  };

  const combineOrders = async () => {
    const check = canCombineSelected();
    if (!check.ok) {
      toast({ title: "Fehler", description: check.reason, variant: "destructive" });
      return;
    }
    const selected = orders.filter(o => selectedOrders.has(o.id));
    const supplierName = selected[0]?.supplier_name || 'Unbekannt';
    const orderNums = selected.map(o => o.order_number).join(', ');
    if (!(await confirm(`${selected.length} Bestellungen (${orderNums}) zu einer Sammelbestellung für ${supplierName} zusammenführen?`))) return;
    
    setCombining(true);
    try {
      const response = await apiClient.post('/purchase-orders/combine', {
        order_ids: [...selectedOrders]
      });
      toast({ title: "Erfolg", description: `Sammelbestellung ${response.data.order_number} erstellt (${response.data.items?.length || 0} Positionen)` });
      setCombineMode(false);
      setSelectedOrders(new Set());
      fetchData();
    } catch (error) {
      toast({ title: "Fehler", description: error.response?.data?.detail || "Zusammenführen fehlgeschlagen", variant: "destructive" });
    } finally {
      setCombining(false);
    }
  };

  // Filter orders - erst alles außer Suche und Ordner: darüber zählen die
  // Ordner-Chips, damit ihre Zahl zur Liste passt.
  const ohneSuche = orders.filter(order => {
    // Gefiltert wird über das Wort der Pille (`belegStatus.belegAnzeige`).
    const statusMatch = statusFilter === 'all'
      || anzeigeWort(vorgaenge, order, 'Bestellung') === statusFilter;

    const creatorMatch = matchesCreatorFilter(creatorFilters, order.created_by);

    return statusMatch && creatorMatch;
  });

  // Ordner samt Regeln, Ausblenden und Sammelzuordnung (`shared/ordner`).
  const ordner = useOrdner({
    pfad: 'order-folders', apiClient, toast, belege: orders, zaehlBelege: ohneSuche, vorgaenge,
    suchbegriff: searchTerm, nachLaden: fetchData,
  });

  const vorgefiltert = ohneSuche.filter(order => !searchTerm ||
    order.order_number?.toLowerCase().includes(searchTerm.toLowerCase()) ||
    order.customer_name?.toLowerCase().includes(searchTerm.toLowerCase()) ||
    order.quote_number?.toLowerCase().includes(searchTerm.toLowerCase()));
  // Der Ordner zuletzt: nach dem wirksamen Ordner, mit Ausblenden (`ordnerRegel`).
  const { sichtbar: filteredOrders, ausgeblendet } = ordner.filtern(vorgefiltert);

  // Die Gruppierung nach Teilbestellungen bleibt erhalten: eine Gruppe steht
  // dort, wo ihre erste Bestellung in der Sortierung landet.
  const sort = useTableSort(filteredOrders, {
    order_number: (o) => o.order_number,
    quote: (o) => o.quote_number,
    customer: (o) => o.customer_name,
    folder: (o) => ordner.ordnerName(o),
    positions: (o) => o.items?.length || 0,
    total: (o) => o.total_amount || 0,
    status: (o) => statusSortwert(vorgaenge, o, 'Bestellung'),
    created: (o) => o.created_at,
    creator: (o) => creatorSortName(users, o.created_by),
  }, 'created', 'desc');
  const sortedOrders = sort.sorted;

  // Der Zeilenplan der Tabelle: Teilbestellungen unter ihrem Original bzw. als
  // Gruppe, Quellen unter ihrer Sammelbestellung. Erst der Plan, dann die
  // Zeilen - die Ordner-Häkchen müssen wissen, welche Bestellungen dastehen.
  const zeilenplan = (() => {
    // Group orders by parent_order_number (Teilbestellungen)
    const groups = {};
    const parentOrders = {};

    // Build merge map: merged_into -> [orders that were merged]
    const mergeMap = {};
    sortedOrders.forEach(order => {
      if (order.merged_into) {
        if (!mergeMap[order.merged_into]) mergeMap[order.merged_into] = [];
        mergeMap[order.merged_into].push(order);
      }
    });

    // First pass: identify children and parents
    sortedOrders.forEach(order => {
      const parent = order.parent_order_number;
      if (parent) {
        if (!groups[parent]) groups[parent] = [];
        groups[parent].push(order);
      }
    });

    // Second pass: find parent orders that have children
    sortedOrders.forEach(order => {
      if (groups[order.order_number]) {
        parentOrders[order.order_number] = order;
      }
    });

    const plan = [];
    const rendered = new Set();

    sortedOrders.forEach(order => {
      if (rendered.has(order.id)) return;

      // Skip children – they are rendered as part of their parent group (only if parent exists)
      if (order.parent_order_number && parentOrders[order.parent_order_number]) return;

      // If this child has siblings but no parent order exists, render as group
      if (order.parent_order_number && groups[order.parent_order_number] && !parentOrders[order.parent_order_number]) {
        const siblings = groups[order.parent_order_number];
        siblings.forEach(s => rendered.add(s.id));
        const isExpanded = expandedGroups[order.parent_order_number];
        plan.push({ art: 'teilgruppe', parent: order.parent_order_number, siblings, isExpanded });
        if (isExpanded) {
          siblings.forEach(child => plan.push({ art: 'zeile', order: child, indent: true }));
        }
        return;
      }

      // Check if this order is a parent with Nachproduktionen
      const children = groups[order.order_number];
      if (children && children.length > 0) {
        rendered.add(order.id);
        children.forEach(c => rendered.add(c.id));
        const isExpanded = expandedGroups[order.order_number];
        plan.push({ art: 'originalgruppe', order, allInGroup: [order, ...children], isExpanded });
        // Expanded: show parent + children
        if (isExpanded) {
          plan.push({ art: 'zeile', order, indent: true, isParentInGroup: true });
          children.forEach(child => plan.push({ art: 'zeile', order: child, indent: true }));
        }
      } else if (order.merged_into) {
        // This order was merged into another – skip it, shown as sub-row
        rendered.add(order.id);
      } else {
        // Standalone order (or combined/Sammel order)
        rendered.add(order.id);
        const mergedChildren = mergeMap[order.order_number] || [];
        if (mergedChildren.length > 0) {
          const mergeKey = `merge_${order.order_number}`;
          const isExpanded = expandedGroups[mergeKey];
          plan.push({ art: 'sammel', order, mergedChildren, mergeKey, isExpanded });
          mergedChildren.forEach(c => rendered.add(c.id));
          // Sub-rows: merged children
          if (isExpanded) mergedChildren.forEach(child => plan.push({ art: 'quelle', order: child }));
        } else {
          plan.push({ art: 'einzeln', order });
        }
      }
    });
    return plan;
  })();
  // Ordner-Häkchen tragen nur Zeilen mit Ordnerfeld (keine Gruppenköpfe und
  // keine Quellen einer Sammelbestellung) und nur außerhalb des
  // Kombinier-Modus; dort gilt dessen eigene Auswahl.
  const MIT_ORDNER = ['zeile', 'sammel', 'einzeln'];
  const auswahl = useBelegAuswahl(combineMode
    ? [] : zeilenplan.filter((z) => MIT_ORDNER.includes(z.art)).map((z) => z.order.id));

  // Status translation
  // Wort aus `shared/belegStatus.js` - dasselbe wie auf jeder anderen Seite.
  const getStatusLabel = statusLabel;

  if (loading) {
    return <div className="flex items-center justify-center h-64"><div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div></div>;
  }

  // Compute supplier-id of first already-selected order (lock supplier in combine mode)
  const selectedOrderObjs = sortedOrders.filter(o => selectedOrders.has(o.id));
  const lockedSupplierId = selectedOrderObjs[0]?.supplier_id || null;

  const computeSelectability = (order) => {
    if (!combineMode) return { canSelect: true, reason: null };
    if (['ordered', 'delivered', 'completed', 'merged'].includes(order.status)) {
      return { canSelect: false, reason: 'Bereits versendet/abgeschlossen' };
    }
    if (!order.supplier_id) {
      return { canSelect: false, reason: 'Bestellung hat keinen Lieferanten – kann nicht kombiniert werden' };
    }
    if (lockedSupplierId && order.supplier_id !== lockedSupplierId && !selectedOrders.has(order.id)) {
      return { canSelect: false, reason: 'Anderer Lieferant – nur Bestellungen desselben Lieferanten können kombiniert werden' };
    }
    return { canSelect: true, reason: null };
  };

  // Häkchenspalte ganz vorne: im Kombinier-Modus dessen Auswahl, sonst die
  // Ordner-Auswahl (`shared/ordner`); Gruppenköpfe bekommen eine leere Zelle.
  const ordnerHaken = (order) => (combineMode ? null : <AuswahlZelle auswahl={auswahl} id={order.id} />);
  const leererHaken = combineMode ? <td className="py-3 px-2"></td> : <AuswahlLeer />;
  const markiert = (order) => (auswahl.istGewaehlt(order.id) ? 'bg-[#86154B]/5' : '');

  const renderOrderRow = (order, { indent = false, isParentInGroup = false } = {}) => {
    const { canSelect, reason } = computeSelectability(order);
    const isLocked = combineMode && !canSelect;
    return (
    <tr key={order.id}
      className={`border-b hover:bg-gray-50 ${isLocked ? 'opacity-40 cursor-not-allowed bg-gray-50' : 'cursor-pointer'} ${indent ? 'bg-gray-50' : ''} ${isParentInGroup ? 'bg-blue-50/30' : ''} ${selectedOrders.has(order.id) ? 'bg-blue-50' : ''} ${markiert(order)}`}
      title={isLocked ? reason : undefined}
      onClick={() => combineMode ? (canSelect && toggleOrderSelection(order.id)) : navigate(`/purchase/orders/${order.id}`)}
    >
      {ordnerHaken(order)}
      {combineMode && (
        <td className="py-2 px-2 text-center" onClick={(e) => e.stopPropagation()} title={reason || undefined}>
          {!['ordered', 'delivered', 'completed', 'merged'].includes(order.status) && (
            <input
              type="checkbox"
              checked={selectedOrders.has(order.id)}
              disabled={!canSelect}
              onChange={() => canSelect && toggleOrderSelection(order.id)}
              className={`h-4 w-4 rounded ${canSelect ? 'cursor-pointer' : 'cursor-not-allowed'}`}
              data-testid={`combine-checkbox-${order.id}`}
            />
          )}
        </td>
      )}
      <td className={`py-2 px-4 font-mono text-sm ${indent ? 'pl-10' : ''}`}>
        {indent && <span className="mr-1 text-blue-400">└</span>}
        {order.order_number}
        {isParentInGroup && <span className="ml-2 text-xs text-gray-400">(Original)</span>}
      </td>
      <td className="py-2 px-4 text-sm text-gray-600">{order.quote_number || '-'}</td>
      <td className="py-2 px-4 text-sm">{order.customer_name}</td>
      <td className="py-2 px-4" onClick={(e) => e.stopPropagation()}>
        <OrdnerFeld ordner={ordner} beleg={order} leer="-" className="text-xs border rounded px-1 py-0.5" />
      </td>
      <td className="py-2 px-4 text-sm">{order.items?.length || 0}</td>
      <td className="py-2 px-4 text-sm font-semibold">{order.total_amount?.toFixed(2)} €</td>
      <td className="py-2 px-4">
        <BelegStatus status={order.status} stufe={vorgaenge[order.project_number]} projekt={order.project_number} belegart="Bestellung" />
      </td>
      <td className="py-2 px-4 text-xs text-gray-500">
        <div>{new Date(order.created_at).toLocaleDateString('de-DE')}</div>
        <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-primary/10 text-primary text-[10px] font-bold mt-0.5" title={nutzerTitel(users, order.created_by)}>{kuerzelZuNutzer(users, order.created_by)}</span>
      </td>
    </tr>
  );
  };

  /** Eine Zeile des Zeilenplans (`zeilenplan`) als Tabellenzeile. */
  const planZeile = (z) => {
    if (z.art === 'zeile') return renderOrderRow(z.order, { indent: z.indent, isParentInGroup: z.isParentInGroup });

    if (z.art === 'teilgruppe') {
      const { parent, siblings, isExpanded } = z;
      const totalAmount = siblings.reduce((s, o) => s + (o.total_amount || 0), 0);
      const totalItems = siblings.reduce((s, o) => s + (o.items?.length || 0), 0);
      return (
        <tr key={`group-${parent}`}
          className="border-b bg-blue-50 hover:bg-blue-100 cursor-pointer"
          onClick={() => setExpandedGroups(prev => ({ ...prev, [parent]: !prev[parent] }))}
        >
          {leererHaken}
          <td className="py-3 px-4 font-mono font-semibold flex items-center gap-2">
            {isExpanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
            {parent}
            <span className="ml-2 px-2 py-0.5 bg-blue-200 text-blue-800 text-xs rounded-full">{siblings.length} Teilbestellungen</span>
          </td>
          <td className="py-3 px-4 text-sm text-gray-600">{siblings[0]?.quote_number || '-'}</td>
          <td className="py-3 px-4">{siblings[0]?.customer_name}</td>
          <td className="py-3 px-4"></td>
          <td className="py-3 px-4">{totalItems}</td>
          <td className="py-3 px-4 font-semibold">{totalAmount.toFixed(2)} €</td>
          <td className="py-3 px-4">
            {/* Die Gruppe steht für ihre erste Teilbestellung (§5.1a, Sortierung über die Gruppe). */}
            <BelegStatus status={siblings[0]?.status} stufe={vorgaenge[siblings[0]?.project_number]} projekt={siblings[0]?.project_number} belegart="Bestellung" />
          </td>
          <td className="py-3 px-4 text-xs text-gray-500">
            <div>{new Date(siblings[0]?.created_at).toLocaleDateString('de-DE')}</div>
          </td>
        </tr>
      );
    }

    if (z.art === 'originalgruppe') {
      const { order, allInGroup, isExpanded } = z;
      const totalAmount = allInGroup.reduce((s, o) => s + (o.total_amount || 0), 0);
      const totalItems = allInGroup.reduce((s, o) => s + (o.items?.length || 0), 0);
      // Group header
      return (
        <tr key={`group-${order.order_number}`}
          className="border-b bg-blue-50 hover:bg-blue-100 cursor-pointer"
          onClick={() => setExpandedGroups(prev => ({ ...prev, [order.order_number]: !prev[order.order_number] }))}
        >
          {leererHaken}
          <td className="py-3 px-4 font-mono font-semibold flex items-center gap-2">
            {isExpanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
            {order.order_number}
            <span className="ml-2 px-2 py-0.5 bg-blue-200 text-blue-800 text-xs rounded-full">{allInGroup.length} Bestellungen</span>
          </td>
          <td className="py-3 px-4 text-sm text-gray-600">{order.quote_number || '-'}</td>
          <td className="py-3 px-4">{order.customer_name}</td>
          <td className="py-3 px-4"></td>
          <td className="py-3 px-4">{totalItems}</td>
          <td className="py-3 px-4 font-semibold">{totalAmount.toFixed(2)} €</td>
          <td className="py-3 px-4">
            <BelegStatus status={order.status} stufe={vorgaenge[order.project_number]} projekt={order.project_number} belegart="Bestellung" />
          </td>
          <td className="py-3 px-4 text-sm text-gray-600">
            <div>{new Date(order.created_at).toLocaleDateString('de-DE')}</div>
            <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-primary/10 text-primary text-[10px] font-bold mt-1" title={nutzerTitel(users, order.created_by)}>{kuerzelZuNutzer(users, order.created_by)}</span>
          </td>
        </tr>
      );
    }

    if (z.art === 'sammel') {
      // Sammelbestellung group header
      const { order, mergedChildren, mergeKey, isExpanded } = z;
      return (
        <tr key={order.id} className={`border-b bg-green-50 hover:bg-green-100 cursor-pointer ${markiert(order)}`} data-testid={`merge-group-${order.order_number}`}>
          {combineMode ? <td className="py-3 px-2"></td> : ordnerHaken(order)}
          <td className="py-3 px-4 font-mono font-semibold">
            <div className="flex items-center gap-2">
              <button onClick={(e) => { e.stopPropagation(); setExpandedGroups(prev => ({ ...prev, [mergeKey]: !prev[mergeKey] })); }} className="p-0.5 rounded hover:bg-green-200 transition-colors" data-testid={`merge-expand-btn-${order.order_number}`}>
                {isExpanded ? <ChevronDown className="h-4 w-4 text-green-700" /> : <ChevronRight className="h-4 w-4 text-green-700" />}
              </button>
              <span className="cursor-pointer" onClick={() => navigate(`/purchase/orders/${order.id}`)}>{order.order_number}</span>
              <span className="px-2 py-0.5 bg-green-200 text-green-800 text-xs rounded-full font-medium">Sammel ({mergedChildren.length})</span>
            </div>
          </td>
          <td className="py-3 px-4 text-sm text-gray-600 cursor-pointer" onClick={() => navigate(`/purchase/orders/${order.id}`)}>{order.quote_number}</td>
          <td className="py-3 px-4 cursor-pointer" onClick={() => navigate(`/purchase/orders/${order.id}`)}>{order.customer_name}</td>
          <td className="py-3 px-4" onClick={(e) => e.stopPropagation()}>
            <OrdnerFeld ordner={ordner} beleg={order} />
          </td>
          <td className="py-3 px-4 cursor-pointer" onClick={() => navigate(`/purchase/orders/${order.id}`)}>{order.items?.length || 0}</td>
          <td className="py-3 px-4 font-semibold cursor-pointer" onClick={() => navigate(`/purchase/orders/${order.id}`)}>{order.total_amount?.toFixed(2)} €</td>
          <td className="py-3 px-4 cursor-pointer" onClick={() => navigate(`/purchase/orders/${order.id}`)}>
            <BelegStatus status={order.status} stufe={vorgaenge[order.project_number]} projekt={order.project_number} belegart="Bestellung" />
          </td>
          <td className="py-3 px-4 text-sm text-gray-600 cursor-pointer" onClick={() => navigate(`/purchase/orders/${order.id}`)}>
            <div>{new Date(order.created_at).toLocaleDateString('de-DE')}</div>
            <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-primary/10 text-primary text-[10px] font-bold mt-1" title={nutzerTitel(users, order.created_by)}>{kuerzelZuNutzer(users, order.created_by)}</span>
          </td>
        </tr>
      );
    }

    if (z.art === 'quelle') {
      const child = z.order;
      return (
        <tr key={child.id}
          className="border-b hover:bg-gray-50 cursor-pointer bg-orange-50/40"
          onClick={() => navigate(`/purchase/orders/${child.id}`)}
          data-testid={`merged-child-${child.order_number}`}
        >
          {combineMode ? <td className="py-2 px-2"></td> : <AuswahlLeer />}
          <td className="py-2 px-4 pl-10 font-mono text-sm text-gray-500">
            <span className="mr-1 text-orange-400">└</span>
            {child.order_number}
          </td>
          <td className="py-2 px-4 text-sm text-gray-500">{child.quote_number}</td>
          <td className="py-2 px-4 text-sm text-gray-500">{child.customer_name}</td>
          <td className="py-2 px-4"></td>
          <td className="py-2 px-4 text-sm text-gray-500">{child.items?.length || 0}</td>
          <td className="py-2 px-4 text-sm text-gray-500">{child.total_amount?.toFixed(2)} €</td>
          <td className="py-2 px-4">
            <BelegStatus status={child.status} stufe={vorgaenge[child.project_number]} projekt={child.project_number} belegart="Bestellung" />
          </td>
          <td className="py-2 px-4 text-xs text-gray-400">
            <div>{new Date(child.created_at).toLocaleDateString('de-DE')}</div>
          </td>
        </tr>
      );
    }

    // Normal standalone order
    const { order } = z;
    const isMerged = order.status === 'merged';
    const canSelect = combineMode && !isMerged && !['ordered', 'delivered', 'completed'].includes(order.status);
    const isSelected = selectedOrders.has(order.id);
    return (
      <tr key={order.id} className={`border-b hover:bg-gray-50 cursor-pointer ${isSelected ? 'bg-blue-50' : ''} ${markiert(order)}`} onClick={() => combineMode ? (canSelect && toggleOrderSelection(order.id)) : navigate(`/purchase/orders/${order.id}`)}>
        {ordnerHaken(order)}
        {combineMode && (
          <td className="py-3 px-2 text-center" onClick={(e) => e.stopPropagation()}>
            {canSelect && (
              <input type="checkbox" checked={isSelected} onChange={() => toggleOrderSelection(order.id)} className="h-4 w-4 rounded cursor-pointer" data-testid={`combine-checkbox-${order.id}`} />
            )}
          </td>
        )}
        <td className="py-3 px-4 font-mono">{order.order_number}</td>
        <td className="py-3 px-4 text-sm text-gray-600">{order.quote_number}</td>
        <td className="py-3 px-4">{order.customer_name}</td>
        <td className="py-3 px-4" onClick={(e) => e.stopPropagation()}>
          <OrdnerFeld ordner={ordner} beleg={order} />
        </td>
        <td className="py-3 px-4">{order.items?.length || 0}</td>
        <td className="py-3 px-4 font-semibold">{order.total_amount?.toFixed(2)} €</td>
        <td className="py-3 px-4">
          <BelegStatus status={order.status} stufe={vorgaenge[order.project_number]} projekt={order.project_number} belegart="Bestellung" />
        </td>
        <td className="py-3 px-4 text-sm text-gray-600">
          <div>{new Date(order.created_at).toLocaleDateString('de-DE')}</div>
          <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-primary/10 text-primary text-[10px] font-bold mt-1" title={nutzerTitel(users, order.created_by)}>{kuerzelZuNutzer(users, order.created_by)}</span>
        </td>
      </tr>
    );
  };

  return (
    <div className="space-y-6">
      <div className="seitenkopf">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Einkaufsbestellungen</h1>
          <p className="text-gray-600">Übersicht der Bestellungen aus Angeboten</p>
        </div>
        <div className="knopfleiste">
          {combineMode ? (
            <>
              <button
                onClick={() => { setCombineMode(false); setSelectedOrders(new Set()); }}
                className="btn btn-secondary flex items-center gap-2"
              >
                <X className="h-4 w-4" />
                Abbrechen
              </button>
              <button
                onClick={combineOrders}
                disabled={combining || selectedOrders.size < 2 || !canCombineSelected().ok}
                title={canCombineSelected().reason || ''}
                className="btn btn-primary flex items-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
                data-testid="confirm-combine-btn"
              >
                <Combine className="h-4 w-4" />
                {combining ? 'Wird zusammengeführt...' : `${selectedOrders.size} Bestellungen kombinieren`}
              </button>
            </>
          ) : (
            <>
              <button
                onClick={() => setCombineMode(true)}
                className="btn btn-secondary flex items-center gap-2"
                data-testid="combine-mode-btn"
              >
                <Combine className="h-4 w-4" />
                Bestellungen kombinieren
              </button>
              <button
                onClick={() => ordner.dialogOeffnen()}
                className="btn btn-secondary flex items-center gap-2"
                data-testid="new-folder-btn"
              >
                <FolderPlus className="h-4 w-4" />
                Neuer Ordner
              </button>
            </>
          )}
        </div>
      </div>

      {/* Ordnerleiste (`shared/ordner`) */}
      <OrdnerLeiste ordner={ordner} ausgeblendet={ausgeblendet} />

      {/* Search Box and Status Filter */}
      <div className="knopfleiste gap-4 items-center">
        <div className="relative flex-1 max-md:min-w-[14rem]">
          <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 h-5 w-5 text-gray-400" />
          <input
            type="text"
            placeholder="Suchen nach Bestell-Nr., Angebots-Nr. oder Kunde..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full pl-10 pr-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-[#86154B]"
          />
        </div>
        <select
          className="border rounded px-3 py-2 w-40"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="all">Alle Status</option>
          {anzeigeOptionen(orders, 'Bestellung', vorgaenge, statusFilter).map((wort) => (
            <option key={wort} value={wort}>{wort}</option>
          ))}
        </select>
        <CreatorFilter
          users={users}
          value={creatorFilters}
          onChange={setCreatorFilters}
          testId="purchase-order-creator-filter"
        />
        {/* Geht an den Server, nicht an die geladene Liste (AUDIT.md #41). */}
        <JahrFilter jahr={jahr} onChange={setJahr} />
      </div>

      {/* Combine Mode Info */}
      {combineMode && (
        <div className="bg-blue-50 border border-blue-200 rounded-lg p-3 text-sm text-blue-800">
          <strong>Kombinier-Modus:</strong> Wählen Sie 2 oder mehr Bestellungen <strong>desselben Lieferanten</strong> aus, die noch nicht versendet wurden.
          {selectedOrders.size > 0 && (() => {
            const check = canCombineSelected();
            const selected = orders.filter(o => selectedOrders.has(o.id));
            const supplierName = selected[0]?.supplier_name || '–';
            return (
              <span className="ml-2">
                | <strong>{selectedOrders.size} ausgewählt</strong> (Lieferant: {supplierName})
                {!check.ok && <span className="text-red-600 ml-2">{check.reason}</span>}
              </span>
            );
          })()}
        </div>
      )}

      {!combineMode && <OrdnerAuswahlLeiste ordner={ordner} auswahl={auswahl} />}

      <div className="card">
        <div className="card-body">
          {filteredOrders.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="min-w-full">
                <thead>
                  <tr className="border-b">
                    {combineMode ? <th className="py-2 px-2 w-10"></th> : <AuswahlKopf auswahl={auswahl} />}
                    <SortableTh sort={sort} columnKey="order_number" className="text-left py-2 px-4">Bestellnummer</SortableTh>
                    <SortableTh sort={sort} columnKey="quote" className="text-left py-2 px-4">Von Angebot</SortableTh>
                    <SortableTh sort={sort} columnKey="customer" className="text-left py-2 px-4">Kunde</SortableTh>
                    <SortableTh sort={sort} columnKey="folder" className="text-left py-2 px-4">Ordner</SortableTh>
                    <SortableTh sort={sort} columnKey="positions" className="text-left py-2 px-4">Positionen</SortableTh>
                    {/* `total_amount` ist der Nettobetrag (CLAUDE.md §5.5g). */}
                    <SortableTh sort={sort} columnKey="total" className="text-left py-2 px-4">Nettobetrag</SortableTh>
                    <SortableTh sort={sort} columnKey="status" className="text-left py-2 px-4">Status</SortableTh>
                    <SortableTh sort={sort} columnKey="created" className="text-left py-2 px-4">Erstellt / Vertreter</SortableTh>
                  </tr>
                </thead>
                <tbody>
                  {zeilenplan.map(planZeile)}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="text-center py-12">
              <FileCheck className="h-16 w-16 mx-auto mb-4 text-gray-300" />
              <p className="text-gray-500">Keine Bestellungen gefunden</p>
              <p className="text-sm text-gray-400 mt-2">Erstellen Sie Bestellungen aus freigegebenen Angeboten</p>
            </div>
          )}
        </div>
      </div>

      {/* Ordner anlegen und bearbeiten (`shared/ordner`) */}
      <OrdnerDialog ordner={ordner} />
    </div>
  );
};

export default PurchaseOrdersPage;
