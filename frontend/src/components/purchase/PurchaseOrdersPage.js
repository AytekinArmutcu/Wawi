import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { FileCheck, FolderPlus, X, Search, ChevronDown, ChevronRight, Combine } from 'lucide-react';
import { useToast } from '../../hooks/use-toast';

import { useConfirm } from '../../hooks/useConfirm';
import { CreatorFilter, getDefaultCreatorFilters, matchesCreatorFilter } from '../shared/CreatorFilter';
import { useTableSort, SortableTh, creatorSortName } from '../shared/useTableSort';
import JahrFilter from '../shared/JahrFilter';
const PurchaseOrdersPage = ({ apiClient }) => {
  const navigate = useNavigate();
  const confirm = useConfirm();
  const { toast } = useToast();
  const [orders, setOrders] = useState([]);
  const [folders, setFolders] = useState([]);
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  
  // Folder state
  const [selectedFolder, setSelectedFolder] = useState('all');
  const [showFolderModal, setShowFolderModal] = useState(false);
  const [folderName, setFolderName] = useState('');
  const [folderColor, setFolderColor] = useState('#3B82F6');
  const [folderIsPublic, setFolderIsPublic] = useState(false);
  
  // Search state
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  // Ersteller-Filter (Mehrfachauswahl), Vorbelegung = nur eigene Bestellungen
  const [creatorFilters, setCreatorFilters] = useState(getDefaultCreatorFilters);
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
      const [ordersRes, foldersRes, usersRes] = await Promise.all([
        apiClient.get('/purchase-orders', { params: jahr ? { jahr } : {} }),
        apiClient.get('/order-folders'),
        apiClient.get('/users').catch(() => ({ data: [] }))
      ]);
      setOrders(ordersRes.data);
      setFolders(foldersRes.data);
      setUsers(usersRes.data);
    } catch (error) {
      console.error('Error loading data:', error);
    } finally {
      setLoading(false);
    }
  };

  const createFolder = async () => {
    if (!folderName.trim()) {
      toast({ title: 'Name fehlt', description: 'Bitte einen Ordner-Namen eingeben', variant: 'destructive' });
      return;
    }
    try {
      await apiClient.post('/order-folders', {
        name: folderName,
        color: folderColor,
        is_public: folderIsPublic
      });
      setFolderName('');
      setFolderColor('#3B82F6');
      setFolderIsPublic(false);
      setShowFolderModal(false);
      fetchData();
    } catch (error) {
      console.error('Error creating folder:', error);
    }
  };

  const deleteFolder = async (folderId) => {
    if (!(await confirm('Ordner wirklich löschen?'))) return;
    try {
      await apiClient.delete(`/order-folders/${folderId}`);
      setSelectedFolder('all');
      fetchData();
    } catch (error) {
      console.error('Error deleting folder:', error);
    }
  };

  const assignToFolder = async (orderId, folderId) => {
    try {
      await apiClient.put(`/purchase-orders/${orderId}`, {
        folder_id: folderId || null
      });
      fetchData();
    } catch (error) {
      console.error('Error assigning to folder:', error);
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

  // Filter orders
  const filteredOrders = orders.filter(order => {
    const searchMatch = !searchTerm || 
      order.order_number?.toLowerCase().includes(searchTerm.toLowerCase()) ||
      order.customer_name?.toLowerCase().includes(searchTerm.toLowerCase()) ||
      order.quote_number?.toLowerCase().includes(searchTerm.toLowerCase());
    
    const folderMatch = selectedFolder === 'all' 
      || (selectedFolder === 'none' && !order.folder_id)
      || order.folder_id === selectedFolder;
    
    const statusMatch = statusFilter === 'all' || order.status === statusFilter;

    const creatorMatch = matchesCreatorFilter(creatorFilters, order.created_by);

    return searchMatch && folderMatch && statusMatch && creatorMatch;
  });

  // Die Gruppierung nach Teilbestellungen bleibt erhalten: eine Gruppe steht
  // dort, wo ihre erste Bestellung in der Sortierung landet.
  const sort = useTableSort(filteredOrders, {
    order_number: (o) => o.order_number,
    quote: (o) => o.quote_number,
    customer: (o) => o.customer_name,
    folder: (o) => folders.find((f) => f.id === o.folder_id)?.name,
    positions: (o) => o.items?.length || 0,
    total: (o) => o.total_amount || 0,
    status: (o) => o.status,
    created: (o) => o.created_at,
    creator: (o) => creatorSortName(users, o.created_by),
  }, 'created', 'desc');
  const sortedOrders = sort.sorted;

  // Status translation
  const getStatusLabel = (status) => {
    const labels = {
      'draft': 'Entwurf',
      'pending': 'Ausstehend',
      'ordered': 'Bestellt',
      'delivered': 'Geliefert',
      'completed': 'Abgeschlossen',
      'cancelled': 'Storniert',
      'merged': 'Zusammengeführt'
    };
    return labels[status] || status;
  };

  if (loading) {
    return <div className="flex items-center justify-center h-64"><div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div></div>;
  }

  const getUserShortName = (userId) => {
    const user = users.find(u => u.id === userId);
    if (!user) return '–';
    const fn = (user.first_name || '').trim();
    const ln = (user.last_name || '').trim();
    if (fn && ln) return (fn.substring(0, 2) + ln.substring(0, 1)).toUpperCase();
    if (fn) return fn.substring(0, 3).toUpperCase();
    const prefix = (user.email || '').split('@')[0];
    return prefix.substring(0, 3).toUpperCase();
  };

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Einkaufsbestellungen</h1>
          <p className="text-gray-600">Übersicht der Bestellungen aus Angeboten</p>
        </div>
        <div className="flex gap-2">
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
                onClick={() => setShowFolderModal(true)}
                className="btn btn-secondary flex items-center gap-2"
              >
                <FolderPlus className="h-4 w-4" />
                Neuer Ordner
              </button>
            </>
          )}
        </div>
      </div>

      {/* Folder Filter Buttons */}
      <div className="flex flex-wrap gap-2">
        <button
          onClick={() => setSelectedFolder('all')}
          className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
            selectedFolder === 'all' ? 'bg-[#86154B] text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
          }`}
        >
          Alle ({orders.length})
        </button>
        <button
          onClick={() => setSelectedFolder('none')}
          className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
            selectedFolder === 'none' ? 'bg-[#86154B] text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
          }`}
        >
          Ohne Ordner ({orders.filter(o => !o.folder_id).length})
        </button>
        {folders.map(folder => (
          <button
            key={folder.id}
            onClick={() => setSelectedFolder(folder.id)}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors flex items-center gap-2 ${
              selectedFolder === folder.id ? 'bg-[#86154B] text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
            }`}
            style={selectedFolder === folder.id ? {} : { borderLeft: `4px solid ${folder.color || '#3B82F6'}` }}
          >
            {folder.name} ({orders.filter(o => o.folder_id === folder.id).length})
            {selectedFolder === folder.id && (
              <X 
                className="h-4 w-4 hover:text-red-200" 
                onClick={(e) => { e.stopPropagation(); deleteFolder(folder.id); }}
              />
            )}
          </button>
        ))}
      </div>

      {/* Search Box and Status Filter */}
      <div className="flex gap-4 items-center">
        <div className="relative flex-1">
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
          <option value="pending">Ausstehend</option>
          <option value="ordered">Bestellt</option>
          <option value="delivered">Geliefert</option>
          <option value="completed">Abgeschlossen</option>
          <option value="merged">Zusammengeführt</option>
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

      <div className="card">
        <div className="card-body">
          {filteredOrders.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="min-w-full">
                <thead>
                  <tr className="border-b">
                    {combineMode && <th className="py-2 px-2 w-10"></th>}
                    <SortableTh sort={sort} columnKey="order_number" className="text-left py-2 px-4">Bestellnummer</SortableTh>
                    <SortableTh sort={sort} columnKey="quote" className="text-left py-2 px-4">Von Angebot</SortableTh>
                    <SortableTh sort={sort} columnKey="customer" className="text-left py-2 px-4">Kunde</SortableTh>
                    <SortableTh sort={sort} columnKey="folder" className="text-left py-2 px-4">Ordner</SortableTh>
                    <SortableTh sort={sort} columnKey="positions" className="text-left py-2 px-4">Positionen</SortableTh>
                    <SortableTh sort={sort} columnKey="total" className="text-left py-2 px-4">Gesamtbetrag</SortableTh>
                    <SortableTh sort={sort} columnKey="status" className="text-left py-2 px-4">Status</SortableTh>
                    <SortableTh sort={sort} columnKey="created" className="text-left py-2 px-4">Erstellt / Vertreter</SortableTh>
                  </tr>
                </thead>
                <tbody>
                  {(() => {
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
                    
                    const rows = [];
                    const rendered = new Set();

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

                    const renderOrderRow = (order, { indent = false, isParentInGroup = false } = {}) => {
                      const { canSelect, reason } = computeSelectability(order);
                      const isLocked = combineMode && !canSelect;
                      return (
                      <tr key={order.id}
                        className={`border-b hover:bg-gray-50 ${isLocked ? 'opacity-40 cursor-not-allowed bg-gray-50' : 'cursor-pointer'} ${indent ? 'bg-gray-50' : ''} ${isParentInGroup ? 'bg-blue-50/30' : ''} ${selectedOrders.has(order.id) ? 'bg-blue-50' : ''}`}
                        title={isLocked ? reason : undefined}
                        onClick={() => combineMode ? (canSelect && toggleOrderSelection(order.id)) : navigate(`/purchase/orders/${order.id}`)}
                      >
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
                          <select value={order.folder_id || ''} onChange={(e) => assignToFolder(order.id, e.target.value)} className="text-xs border rounded px-1 py-0.5">
                            <option value="">-</option>
                            {folders.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
                          </select>
                        </td>
                        <td className="py-2 px-4 text-sm">{order.items?.length || 0}</td>
                        <td className="py-2 px-4 text-sm font-semibold">{order.total_amount?.toFixed(2)} €</td>
                        <td className="py-2 px-4">
                          <span className={`px-2 py-1 text-xs rounded ${order.status === 'draft' ? 'bg-gray-100 text-gray-800' : order.status === 'pending' ? 'bg-yellow-100 text-yellow-800' : order.status === 'ordered' ? 'bg-blue-100 text-blue-800' : order.status === 'delivered' ? 'bg-green-100 text-green-800' : order.status === 'merged' ? 'bg-orange-100 text-orange-800' : 'bg-gray-100 text-gray-800'}`}>{getStatusLabel(order.status)}</span>
                        </td>
                        <td className="py-2 px-4 text-xs text-gray-500">
                          <div>{new Date(order.created_at).toLocaleDateString('de-DE')}</div>
                          <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-primary/10 text-primary text-[10px] font-bold mt-0.5" title={users.find(u => u.id === order.created_by)?.email || ''}>{getUserShortName(order.created_by)}</span>
                        </td>
                      </tr>
                    );
                    };
                    
                    sortedOrders.forEach(order => {
                      if (rendered.has(order.id)) return;
                      
                      // Skip children – they are rendered as part of their parent group (only if parent exists)
                      if (order.parent_order_number && parentOrders[order.parent_order_number]) return;
                      
                      // If this child has siblings but no parent order exists, render as group
                      if (order.parent_order_number && groups[order.parent_order_number] && !parentOrders[order.parent_order_number]) {
                        const siblings = groups[order.parent_order_number];
                        siblings.forEach(s => rendered.add(s.id));
                        
                        const isExpanded = expandedGroups[order.parent_order_number];
                        const totalAmount = siblings.reduce((s, o) => s + (o.total_amount || 0), 0);
                        const totalItems = siblings.reduce((s, o) => s + (o.items?.length || 0), 0);
                        
                        rows.push(
                          <tr key={`group-${order.parent_order_number}`} 
                            className="border-b bg-blue-50 hover:bg-blue-100 cursor-pointer"
                            onClick={() => setExpandedGroups(prev => ({ ...prev, [order.parent_order_number]: !prev[order.parent_order_number] }))}
                          >
                            {combineMode && <td className="py-3 px-2"></td>}
                            <td className="py-3 px-4 font-mono font-semibold flex items-center gap-2">
                              {isExpanded ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                              {order.parent_order_number}
                              <span className="ml-2 px-2 py-0.5 bg-blue-200 text-blue-800 text-xs rounded-full">{siblings.length} Teilbestellungen</span>
                            </td>
                            <td className="py-3 px-4 text-sm text-gray-600">{siblings[0]?.quote_number || '-'}</td>
                            <td className="py-3 px-4">{siblings[0]?.customer_name}</td>
                            <td className="py-3 px-4"></td>
                            <td className="py-3 px-4">{totalItems}</td>
                            <td className="py-3 px-4 font-semibold">{totalAmount.toFixed(2)} €</td>
                            <td className="py-3 px-4"><span className="px-2 py-1 text-xs rounded bg-gray-100 text-gray-800">Entwurf</span></td>
                            <td className="py-3 px-4 text-xs text-gray-500">
                              <div>{new Date(siblings[0]?.created_at).toLocaleDateString('de-DE')}</div>
                            </td>
                          </tr>
                        );
                        
                        if (isExpanded) {
                          siblings.forEach(child => {
                            rows.push(renderOrderRow(child, { indent: true }));
                          });
                        }
                        return;
                      }
                      
                      // Check if this order is a parent with Nachproduktionen
                      const children = groups[order.order_number];
                      if (children && children.length > 0) {
                        rendered.add(order.id);
                        children.forEach(c => rendered.add(c.id));
                        
                        const allInGroup = [order, ...children];
                        const isExpanded = expandedGroups[order.order_number];
                        const totalAmount = allInGroup.reduce((s, o) => s + (o.total_amount || 0), 0);
                        const totalItems = allInGroup.reduce((s, o) => s + (o.items?.length || 0), 0);
                        
                        // Group header
                        rows.push(
                          <tr key={`group-${order.order_number}`} 
                            className="border-b bg-blue-50 hover:bg-blue-100 cursor-pointer"
                            onClick={() => setExpandedGroups(prev => ({ ...prev, [order.order_number]: !prev[order.order_number] }))}
                          >
                            {combineMode && <td className="py-3 px-2"></td>}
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
                              <span className={`px-2 py-1 text-xs rounded ${order.status === 'draft' ? 'bg-gray-100 text-gray-800' : order.status === 'pending' ? 'bg-yellow-100 text-yellow-800' : order.status === 'ordered' ? 'bg-blue-100 text-blue-800' : order.status === 'delivered' ? 'bg-green-100 text-green-800' : order.status === 'merged' ? 'bg-orange-100 text-orange-800' : 'bg-gray-100 text-gray-800'}`}>{getStatusLabel(order.status)}</span>
                            </td>
                            <td className="py-3 px-4 text-sm text-gray-600">
                              <div>{new Date(order.created_at).toLocaleDateString('de-DE')}</div>
                              <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-primary/10 text-primary text-[10px] font-bold mt-1" title={users.find(u => u.id === order.created_by)?.email || ''}>{getUserShortName(order.created_by)}</span>
                            </td>
                          </tr>
                        );
                        
                        // Expanded: show parent + children
                        if (isExpanded) {
                          rows.push(renderOrderRow(order, { indent: true, isParentInGroup: true }));
                          children.forEach(child => {
                            rows.push(renderOrderRow(child, { indent: true }));
                          });
                        }
                      } else if (order.merged_into) {
                        // This order was merged into another – skip it, shown as sub-row
                        rendered.add(order.id);
                      } else {
                        // Standalone order (or combined/Sammel order)
                        rendered.add(order.id);
                        const mergedChildren = mergeMap[order.order_number] || [];
                        const hasMergedChildren = mergedChildren.length > 0;
                        const isMerged = order.status === 'merged';
                        const canSelect = combineMode && !isMerged && !hasMergedChildren && !['ordered', 'delivered', 'completed'].includes(order.status);
                        const isSelected = selectedOrders.has(order.id);

                        if (hasMergedChildren) {
                          // Sammelbestellung group header
                          const mergeKey = `merge_${order.order_number}`;
                          const isExpanded = expandedGroups[mergeKey];
                          
                          rows.push(
                            <tr key={order.id} className="border-b bg-green-50 hover:bg-green-100 cursor-pointer" data-testid={`merge-group-${order.order_number}`}>
                              {combineMode && <td className="py-3 px-2"></td>}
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
                                <select value={order.folder_id || ''} onChange={(e) => assignToFolder(order.id, e.target.value)} className="text-sm border rounded px-2 py-1">
                                  <option value="">Kein Ordner</option>
                                  {folders.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
                                </select>
                              </td>
                              <td className="py-3 px-4 cursor-pointer" onClick={() => navigate(`/purchase/orders/${order.id}`)}>{order.items?.length || 0}</td>
                              <td className="py-3 px-4 font-semibold cursor-pointer" onClick={() => navigate(`/purchase/orders/${order.id}`)}>{order.total_amount?.toFixed(2)} €</td>
                              <td className="py-3 px-4 cursor-pointer" onClick={() => navigate(`/purchase/orders/${order.id}`)}>
                                <span className={`px-2 py-1 text-xs rounded ${order.status === 'pending' ? 'bg-yellow-100 text-yellow-800' : order.status === 'ordered' ? 'bg-blue-100 text-blue-800' : order.status === 'delivered' ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-800'}`}>{getStatusLabel(order.status)}</span>
                              </td>
                              <td className="py-3 px-4 text-sm text-gray-600 cursor-pointer" onClick={() => navigate(`/purchase/orders/${order.id}`)}>
                                <div>{new Date(order.created_at).toLocaleDateString('de-DE')}</div>
                                <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-primary/10 text-primary text-[10px] font-bold mt-1" title={users.find(u => u.id === order.created_by)?.email || ''}>{getUserShortName(order.created_by)}</span>
                              </td>
                            </tr>
                          );

                          // Sub-rows: merged children
                          if (isExpanded) {
                            mergedChildren.forEach(child => {
                              rendered.add(child.id);
                              rows.push(
                                <tr key={child.id}
                                  className="border-b hover:bg-gray-50 cursor-pointer bg-orange-50/40"
                                  onClick={() => navigate(`/purchase/orders/${child.id}`)}
                                  data-testid={`merged-child-${child.order_number}`}
                                >
                                  {combineMode && <td className="py-2 px-2"></td>}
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
                                    <span className="px-2 py-1 text-xs rounded bg-orange-100 text-orange-800">{getStatusLabel(child.status)}</span>
                                  </td>
                                  <td className="py-2 px-4 text-xs text-gray-400">
                                    <div>{new Date(child.created_at).toLocaleDateString('de-DE')}</div>
                                  </td>
                                </tr>
                              );
                            });
                          } else {
                            mergedChildren.forEach(c => rendered.add(c.id));
                          }
                        } else {
                          // Normal standalone order
                          rows.push(
                            <tr key={order.id} className={`border-b hover:bg-gray-50 cursor-pointer ${isSelected ? 'bg-blue-50' : ''}`} onClick={() => combineMode ? (canSelect && toggleOrderSelection(order.id)) : navigate(`/purchase/orders/${order.id}`)}>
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
                                <select value={order.folder_id || ''} onChange={(e) => assignToFolder(order.id, e.target.value)} className="text-sm border rounded px-2 py-1">
                                  <option value="">Kein Ordner</option>
                                  {folders.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
                                </select>
                              </td>
                              <td className="py-3 px-4">{order.items?.length || 0}</td>
                              <td className="py-3 px-4 font-semibold">{order.total_amount?.toFixed(2)} €</td>
                              <td className="py-3 px-4">
                                <span className={`px-2 py-1 text-xs rounded ${order.status === 'pending' ? 'bg-yellow-100 text-yellow-800' : order.status === 'ordered' ? 'bg-blue-100 text-blue-800' : order.status === 'delivered' ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-800'}`}>{getStatusLabel(order.status)}</span>
                              </td>
                              <td className="py-3 px-4 text-sm text-gray-600">
                                <div>{new Date(order.created_at).toLocaleDateString('de-DE')}</div>
                                <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-primary/10 text-primary text-[10px] font-bold mt-1" title={users.find(u => u.id === order.created_by)?.email || ''}>{getUserShortName(order.created_by)}</span>
                              </td>
                            </tr>
                          );
                        }
                      }
                    });
                    return rows;
                  })()}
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

      {/* New Folder Modal */}
      {showFolderModal && (
        <div className="modal-overlay" onClick={() => setShowFolderModal(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3 className="modal-title">Neuer Ordner</h3>
            </div>
            <div className="modal-body space-y-4">
              <div>
                <label className="form-label">Ordner-Name</label>
                <input
                  type="text"
                  value={folderName}
                  onChange={(e) => setFolderName(e.target.value)}
                  className="form-input"
                  placeholder="z.B. Dringende Bestellungen"
                />
              </div>
              <div>
                <label className="form-label">Farbe</label>
                <input
                  type="color"
                  value={folderColor}
                  onChange={(e) => setFolderColor(e.target.value)}
                  className="w-full h-10 cursor-pointer"
                />
              </div>
              <label className="flex items-center gap-2 cursor-pointer select-none text-sm">
                <input
                  type="checkbox"
                  checked={folderIsPublic}
                  onChange={(e) => setFolderIsPublic(e.target.checked)}
                  className="h-4 w-4 accent-[#86154B]"
                  data-testid="folder-is-public-input"
                />
                <span>Ordner öffentlich (für alle User sichtbar)</span>
              </label>
            </div>
            <div className="modal-footer">
              <button className="btn btn-secondary" onClick={() => setShowFolderModal(false)}>Abbrechen</button>
              <button className="btn btn-primary" onClick={createFolder}>Erstellen</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default PurchaseOrdersPage;
