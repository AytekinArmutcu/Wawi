import React, { useState, useEffect } from 'react';
import { Upload, FileText, Download, Trash2, Edit2, Check, X, Search, ChevronDown, ChevronRight, DollarSign, Eye, Plus, ArrowRightLeft, AlertTriangle, CheckCircle, XCircle, MinusCircle } from 'lucide-react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import apiClient from '../../utils/apiClient';

import { useConfirm } from '../../hooks/useConfirm';
const STATUS_CONFIG = {
  ok: { label: 'OK', color: 'bg-green-100 text-green-800 border-green-300', icon: CheckCircle },
  warning: { label: 'Abweichung', color: 'bg-yellow-100 text-yellow-800 border-yellow-300', icon: AlertTriangle },
  critical: { label: 'Kritisch', color: 'bg-red-100 text-red-800 border-red-300', icon: XCircle },
  unmatched: { label: 'Kein Match', color: 'bg-gray-100 text-gray-600 border-gray-300', icon: MinusCircle },
  missing_in_invoice: { label: 'Fehlt in Rechnung', color: 'bg-orange-100 text-orange-700 border-orange-300', icon: AlertTriangle },
};

const IncomingInvoicesTab = ({ toast }) => {
  const [invoices, setInvoices] = useState([]);
  const confirm = useConfirm();
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showUploadModal, setShowUploadModal] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [expandedIds, setExpandedIds] = useState(new Set());
  const [search, setSearch] = useState('');
  const [filterPaid, setFilterPaid] = useState(null);

  // Upload form
  const [file, setFile] = useState(null);
  const [selectedOrderIds, setSelectedOrderIds] = useState([]);
  const [notes, setNotes] = useState('');

  // Edit form
  const [editNotes, setEditNotes] = useState('');
  const [editOrderIds, setEditOrderIds] = useState([]);

  // Positions editor
  const [editingPositionsId, setEditingPositionsId] = useState(null);
  const [positionsForm, setPositionsForm] = useState([]);

  // Matching state
  const [matchingData, setMatchingData] = useState({});
  const [showMatchingId, setShowMatchingId] = useState(null);
  const [matchingLoading, setMatchingLoading] = useState(null);

  useEffect(() => { loadInvoices(); loadOrders(); }, []);

  const loadInvoices = async () => {
    setLoading(true);
    try {
      const res = await apiClient.get('/incoming-invoices');
      setInvoices(res.data || []);
    } catch { setInvoices([]); }
    setLoading(false);
  };

  const loadOrders = async () => {
    try {
      const res = await apiClient.get('/purchase-orders');
      setOrders(res.data || []);
    } catch { setOrders([]); }
  };

  const uploadInvoice = async () => {
    if (!file) { toast({ title: "Hinweis", description: "Bitte eine Datei auswählen", variant: "destructive" }); return; }
    const formData = new FormData();
    formData.append('file', file);
    formData.append('purchase_order_ids', selectedOrderIds.join(','));
    formData.append('notes', notes);
    try {
      const res = await apiClient.post('/incoming-invoices', formData, { headers: { 'Content-Type': 'multipart/form-data' } });
      const newInvoiceId = res.data?.id;

      // Auto-prefill positions from assigned orders
      if (newInvoiceId && selectedOrderIds.length > 0) {
        try {
          const prefillRes = await apiClient.get(`/incoming-invoices/prefill-from-orders?order_ids=${selectedOrderIds.join(',')}`);
          if (prefillRes.data?.length > 0) {
            await apiClient.put(`/incoming-invoices/${newInvoiceId}/positions`, { positions: prefillRes.data });
            toast({ title: "Hochgeladen", description: `${file.name} hochgeladen mit ${prefillRes.data.length} Positionen aus Bestellungen` });
          } else {
            toast({ title: "Hochgeladen", description: `${file.name} wurde hochgeladen` });
          }
        } catch {
          toast({ title: "Hochgeladen", description: `${file.name} wurde hochgeladen (Positionen manuell erfassen)` });
        }
      } else {
        toast({ title: "Hochgeladen", description: `${file.name} wurde hochgeladen` });
      }

      resetUploadForm();
      loadInvoices();
    } catch {
      toast({ title: "Fehler", description: "Upload fehlgeschlagen", variant: "destructive" });
    }
  };

  const togglePaid = async (id) => {
    try {
      const res = await apiClient.put(`/incoming-invoices/${id}/toggle-paid`);
      toast({ title: res.data.is_paid ? "Bezahlt" : "Offen", description: res.data.is_paid ? "Als bezahlt markiert" : "Als offen markiert" });
      loadInvoices();
    } catch { toast({ title: "Fehler", variant: "destructive" }); }
  };

  const deleteInvoice = async (id) => {
    if (!(await confirm('Eingangsrechnung wirklich löschen?'))) return;
    try {
      await apiClient.delete(`/incoming-invoices/${id}`);
      toast({ title: "Gelöscht" });
      loadInvoices();
    } catch { toast({ title: "Fehler", variant: "destructive" }); }
  };

  const downloadInvoice = async (inv) => {
    try {
      const res = await apiClient.get(`/incoming-invoices/${inv.id}/download`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const a = document.createElement('a'); a.href = url; a.download = inv.filename; a.click();
      window.URL.revokeObjectURL(url);
    } catch { toast({ title: "Fehler", variant: "destructive" }); }
  };

  const viewInvoice = async (inv) => {
    try {
      const res = await apiClient.get(`/incoming-invoices/${inv.id}/download`, { responseType: 'blob' });
      const blob = new Blob([res.data], { type: inv.file_type || 'application/pdf' });
      window.open(window.URL.createObjectURL(blob), '_blank');
    } catch { toast({ title: "Fehler", variant: "destructive" }); }
  };

  const startEdit = (inv) => {
    setEditingId(inv.id);
    setEditNotes(inv.notes || '');
    setEditOrderIds(inv.purchase_order_ids || []);
    setExpandedIds(prev => new Set(prev).add(inv.id));
  };

  const saveEdit = async (id) => {
    try {
      const inv = invoices.find(i => i.id === id);
      const oldOrderIds = inv?.purchase_order_ids || [];
      const newOrderIds = editOrderIds.filter(oid => !oldOrderIds.includes(oid));

      await apiClient.put(`/incoming-invoices/${id}`, { notes: editNotes, purchase_order_ids: editOrderIds });

      // Auto-prefill positions if new orders added and no positions yet
      if (newOrderIds.length > 0 && (!inv?.positions || inv.positions.length === 0)) {
        try {
          const prefillRes = await apiClient.get(`/incoming-invoices/prefill-from-orders?order_ids=${editOrderIds.join(',')}`);
          if (prefillRes.data?.length > 0) {
            await apiClient.put(`/incoming-invoices/${id}/positions`, { positions: prefillRes.data });
            toast({ title: "Gespeichert", description: `${prefillRes.data.length} Positionen aus Bestellungen übernommen` });
          } else {
            toast({ title: "Gespeichert" });
          }
        } catch {
          toast({ title: "Gespeichert" });
        }
      } else {
        toast({ title: "Gespeichert" });
      }

      setEditingId(null);
      // Clear cached matching data so it gets re-fetched
      setMatchingData(prev => { const next = { ...prev }; delete next[id]; return next; });
      loadInvoices();
    } catch { toast({ title: "Fehler", variant: "destructive" }); }
  };

  const cancelEdit = () => { setEditingId(null); };

  const resetUploadForm = () => {
    setFile(null); setSelectedOrderIds([]); setNotes(''); setShowUploadModal(false);
  };

  const toggleOrderSelection = (orderId, setter) => {
    setter(prev => prev.includes(orderId) ? prev.filter(id => id !== orderId) : [...prev, orderId]);
  };

  const toggleExpand = (id) => {
    setExpandedIds(prev => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  };

  // === Position Editor ===
  const startEditPositions = (inv) => {
    setEditingPositionsId(inv.id);
    setPositionsForm(inv.positions && inv.positions.length > 0
      ? inv.positions.map(p => ({ ...p }))
      : [{ id: crypto.randomUUID(), article_name: '', quantity: 0, price_per_1000: 0, total_price: 0 }]
    );
    setExpandedIds(prev => new Set(prev).add(inv.id));
  };

  const addPosition = () => {
    setPositionsForm(prev => [...prev, { id: crypto.randomUUID(), article_name: '', quantity: 0, price_per_1000: 0, total_price: 0 }]);
  };

  const removePosition = (idx) => {
    setPositionsForm(prev => prev.filter((_, i) => i !== idx));
  };

  const updatePosition = (idx, field, value) => {
    setPositionsForm(prev => {
      const updated = [...prev];
      updated[idx] = { ...updated[idx], [field]: value };
      // Auto-calc total
      if (field === 'quantity' || field === 'price_per_1000') {
        const qty = field === 'quantity' ? value : updated[idx].quantity;
        const price = field === 'price_per_1000' ? value : updated[idx].price_per_1000;
        updated[idx].total_price = Math.round(((qty || 0) / 1000) * (price || 0) * 100) / 100;
      }
      return updated;
    });
  };

  const savePositions = async (invoiceId) => {
    try {
      await apiClient.put(`/incoming-invoices/${invoiceId}/positions`, { positions: positionsForm });
      toast({ title: "Positionen gespeichert" });
      setEditingPositionsId(null);
      // Clear cached matching data so it gets re-fetched
      setMatchingData(prev => { const next = { ...prev }; delete next[invoiceId]; return next; });
      loadInvoices();
    } catch { toast({ title: "Fehler", variant: "destructive" }); }
  };

  // === Matching ===
  const loadMatching = async (invoiceId) => {
    if (showMatchingId === invoiceId) {
      setShowMatchingId(null);
      return;
    }
    setMatchingLoading(invoiceId);
    try {
      const res = await apiClient.get(`/incoming-invoices/${invoiceId}/matching`);
      setMatchingData(prev => ({ ...prev, [invoiceId]: res.data }));
      setShowMatchingId(invoiceId);
    } catch {
      toast({ title: "Fehler", description: "Abgleich konnte nicht geladen werden", variant: "destructive" });
    }
    setMatchingLoading(null);
  };

  const paidCount = invoices.filter(i => i.is_paid).length;
  const openCount = invoices.filter(i => !i.is_paid).length;

  const filtered = invoices.filter(i => {
    if (filterPaid === true && !i.is_paid) return false;
    if (filterPaid === false && i.is_paid) return false;
    if (!search) return true;
    const s = search.toLowerCase();
    return (i.filename || '').toLowerCase().includes(s) ||
      (i.notes || '').toLowerCase().includes(s) ||
      (i.purchase_order_refs || []).some(r => (r.order_number || '').toLowerCase().includes(s) || (r.supplier_name || '').toLowerCase().includes(s));
  });

  const getAssignedOrderIds = (excludeInvoiceId) => {
    const ids = new Set();
    invoices.forEach(inv => {
      if (excludeInvoiceId && inv.id === excludeInvoiceId) return;
      (inv.purchase_order_ids || []).forEach(id => ids.add(id));
    });
    return ids;
  };

  const availableOrdersForCreate = orders.filter(o => !getAssignedOrderIds(null).has(o.id));
  const availableOrdersForEdit = orders.filter(o => !getAssignedOrderIds(editingId).has(o.id));

  const toggleFilter = (val) => setFilterPaid(prev => prev === val ? null : val);
  const badgeClass = (active) =>
    `rounded-lg px-4 py-2.5 text-sm flex items-center gap-2 cursor-pointer transition-all select-none ${active ? 'ring-2 ring-offset-1 ring-gray-900 shadow-sm' : 'hover:shadow-sm'}`;

  const MatchingStatusBadge = ({ status }) => {
    const cfg = STATUS_CONFIG[status] || STATUS_CONFIG.unmatched;
    const Icon = cfg.icon;
    return (
      <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium border ${cfg.color}`}>
        <Icon className="h-3 w-3" />
        {cfg.label}
      </span>
    );
  };

  return (
    <div className="space-y-4" data-testid="incoming-invoices-tab">
      {/* Badges + Search */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex gap-3">
          <button className={`${badgeClass(filterPaid === false)} bg-amber-50`} onClick={() => toggleFilter(false)} data-testid="filter-open">
            <DollarSign className="h-4 w-4 text-amber-600" />
            <span className="text-amber-700 font-bold">{openCount}</span>
            <span className="text-amber-600">Offen</span>
          </button>
          <button className={`${badgeClass(filterPaid === true)} bg-green-50`} onClick={() => toggleFilter(true)} data-testid="filter-paid">
            <Check className="h-4 w-4 text-green-600" />
            <span className="text-green-700 font-bold">{paidCount}</span>
            <span className="text-green-600">Bezahlt</span>
          </button>
          {filterPaid !== null && (
            <button className="text-xs text-gray-400 hover:text-gray-600 flex items-center gap-1" onClick={() => setFilterPaid(null)}>
              <X className="h-3.5 w-3.5" /> Filter aufheben
            </button>
          )}
        </div>
        <div className="flex items-center gap-2">
          <div className="relative w-64">
            <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-gray-400" />
            <Input className="pl-9 h-9 text-sm" placeholder="Suchen..." value={search} onChange={e => setSearch(e.target.value)} data-testid="incoming-invoice-search" />
          </div>
          <Button size="sm" className="h-9 bg-[#86154B] hover:bg-[#6e1140] text-xs" onClick={() => setShowUploadModal(true)} data-testid="upload-incoming-invoice-btn">
            <Upload className="h-3.5 w-3.5 mr-1" /> Rechnung hochladen
          </Button>
        </div>
      </div>

      {/* List */}
      {loading ? (
        <div className="text-center py-8 text-gray-500">Laden...</div>
      ) : filtered.length === 0 ? (
        <div className="text-center py-12 text-gray-400">
          <FileText className="h-10 w-10 mx-auto mb-2 opacity-50" />
          <p className="text-sm">Keine Eingangsrechnungen vorhanden</p>
          <p className="text-xs mt-1">Laden Sie eine Rechnung hoch</p>
        </div>
      ) : (
        <div className="space-y-2">
          {filtered.map(inv => {
            const expanded = expandedIds.has(inv.id);
            const isEditing = editingId === inv.id;
            const refs = inv.purchase_order_refs || [];
            const posCount = (inv.positions || []).length;
            const ms = inv.matching_status;

            return (
              <div key={inv.id} className={`border rounded-lg ${inv.is_paid ? 'bg-green-50/30 border-green-200' : 'border-gray-200'}`} data-testid={`incoming-invoice-${inv.id}`}>
                <div className="flex items-center gap-3 p-3 cursor-pointer hover:bg-gray-50/50" onClick={() => toggleExpand(inv.id)}>
                  {expanded ? <ChevronDown className="h-4 w-4 text-gray-400 shrink-0" /> : <ChevronRight className="h-4 w-4 text-gray-400 shrink-0" />}
                  <div className="flex-1 grid grid-cols-7 gap-3 text-sm items-center">
                    <div className="flex items-center gap-2">
                      <FileText className="h-4 w-4 text-gray-400 shrink-0" />
                      <span className="font-medium truncate">{inv.filename}</span>
                    </div>
                    <div className="text-xs text-gray-500">
                      {refs.length > 0 ? refs.map(r => r.order_number).join(', ') : '-'}
                    </div>
                    <div className="text-xs text-gray-500 truncate">{inv.notes || '-'}</div>
                    <div className="text-xs text-gray-400">
                      {inv.created_at ? new Date(inv.created_at).toLocaleDateString('de-DE') : '-'}
                    </div>
                    <div className="flex items-center gap-1">
                      {posCount > 0 && (
                        <span className="text-xs px-1.5 py-0.5 rounded bg-blue-50 text-blue-700 font-medium">{posCount} Pos.</span>
                      )}
                      {ms && ms !== 'keine_positionen' && (
                        <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${
                          ms === 'ok' ? 'bg-green-100 text-green-700' : ms === 'abweichungen' ? 'bg-orange-100 text-orange-700' : 'bg-gray-100 text-gray-500'
                        }`}>
                          {ms === 'ok' ? 'Abgleich OK' : ms === 'abweichungen' ? 'Abweichungen' : ms}
                        </span>
                      )}
                    </div>
                    <div>
                      <button
                        className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium border transition-colors ${
                          inv.is_paid
                            ? 'bg-green-100 text-green-800 border-green-300 hover:bg-green-200'
                            : 'bg-amber-100 text-amber-800 border-amber-300 hover:bg-amber-200'
                        }`}
                        onClick={(e) => { e.stopPropagation(); togglePaid(inv.id); }}
                        data-testid={`toggle-paid-${inv.id}`}
                      >
                        {inv.is_paid ? <Check className="h-3 w-3" /> : <DollarSign className="h-3 w-3" />}
                        {inv.is_paid ? 'Bezahlt' : 'Offen'}
                      </button>
                    </div>
                    <div className="flex items-center justify-end gap-1">
                      {refs.length > 0 && (
                        <button className="h-7 w-7 rounded flex items-center justify-center bg-indigo-50 text-indigo-600 hover:bg-indigo-100"
                          onClick={(e) => { e.stopPropagation(); loadMatching(inv.id); }}
                          title="Positionsabgleich" data-testid={`matching-btn-${inv.id}`}>
                          <ArrowRightLeft className="h-3.5 w-3.5" />
                        </button>
                      )}
                      <button className="h-7 w-7 rounded flex items-center justify-center bg-purple-50 text-purple-600 hover:bg-purple-100"
                        onClick={(e) => { e.stopPropagation(); startEditPositions(inv); }}
                        title="Positionen bearbeiten" data-testid={`edit-positions-btn-${inv.id}`}>
                        <Plus className="h-3.5 w-3.5" />
                      </button>
                      <button className="h-7 w-7 rounded flex items-center justify-center bg-gray-100 text-gray-500 hover:bg-blue-50 hover:text-blue-600"
                        onClick={(e) => { e.stopPropagation(); viewInvoice(inv); }} title="Anzeigen" data-testid={`view-invoice-${inv.id}`}>
                        <Eye className="h-3.5 w-3.5" />
                      </button>
                      <button className="h-7 w-7 rounded flex items-center justify-center bg-gray-100 text-gray-500 hover:bg-blue-50 hover:text-blue-600"
                        onClick={(e) => { e.stopPropagation(); downloadInvoice(inv); }} title="Herunterladen" data-testid={`download-invoice-${inv.id}`}>
                        <Download className="h-3.5 w-3.5" />
                      </button>
                      <button className="h-7 w-7 rounded flex items-center justify-center bg-gray-100 text-gray-500 hover:bg-amber-50 hover:text-amber-600"
                        onClick={(e) => { e.stopPropagation(); startEdit(inv); }} title="Bearbeiten" data-testid={`edit-invoice-${inv.id}`}>
                        <Edit2 className="h-3.5 w-3.5" />
                      </button>
                      <button className="h-7 w-7 rounded flex items-center justify-center bg-gray-100 text-gray-500 hover:bg-red-50 hover:text-red-600"
                        onClick={(e) => { e.stopPropagation(); deleteInvoice(inv.id); }} title="Löschen" data-testid={`delete-invoice-${inv.id}`}>
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                </div>

                {/* Expanded content */}
                {expanded && (
                  <div className="px-4 pb-4 border-t bg-gray-50/50 pt-3 space-y-3">
                    {isEditing ? (
                      <>
                        <div>
                          <label className="text-xs text-gray-500 font-medium">Notiz</label>
                          <Input className="h-8 text-sm mt-1" value={editNotes} onChange={e => setEditNotes(e.target.value)} placeholder="Notiz..." data-testid="edit-notes-input" />
                        </div>
                        <div>
                          <label className="text-xs text-gray-500 font-medium">Bestellungen zuordnen</label>
                          <OrderSelector orders={availableOrdersForEdit} selectedIds={editOrderIds}
                            onToggle={(id) => toggleOrderSelection(id, setEditOrderIds)} />
                        </div>
                        <div className="flex gap-2 justify-end">
                          <Button size="sm" variant="ghost" className="h-7 text-xs" onClick={cancelEdit}>Abbrechen</Button>
                          <Button size="sm" className="h-7 text-xs bg-[#86154B] hover:bg-[#6e1140]" onClick={() => saveEdit(inv.id)} data-testid="save-edit-btn">Speichern</Button>
                        </div>
                      </>
                    ) : editingPositionsId === inv.id ? (
                      /* Position Editor */
                      <div data-testid={`positions-editor-${inv.id}`}>
                        <div className="flex items-center justify-between mb-2">
                          <label className="text-xs font-semibold text-gray-700">Rechnungspositionen</label>
                          <button onClick={addPosition} className="text-xs text-blue-600 hover:text-blue-800 flex items-center gap-1" data-testid="add-position-btn">
                            <Plus className="h-3 w-3" /> Position hinzufügen
                          </button>
                        </div>
                        <div className="space-y-2">
                          {positionsForm.map((pos, idx) => (
                            <div key={pos.id || idx} className="grid grid-cols-12 gap-2 items-center bg-white border rounded p-2" data-testid={`position-row-${idx}`}>
                              <div className="col-span-1 text-xs text-gray-400 text-center font-mono">{idx + 1}</div>
                              <div className="col-span-4">
                                <Input className="h-7 text-xs" placeholder="Artikelbezeichnung"
                                  value={pos.article_name} data-testid={`pos-article-${idx}`}
                                  onChange={e => updatePosition(idx, 'article_name', e.target.value)} />
                              </div>
                              <div className="col-span-2">
                                <Input className="h-7 text-xs text-right font-mono" placeholder="Menge"
                                  type="number" value={pos.quantity || ''} data-testid={`pos-quantity-${idx}`}
                                  onChange={e => updatePosition(idx, 'quantity', parseInt(e.target.value) || 0)} />
                              </div>
                              <div className="col-span-2">
                                <Input className="h-7 text-xs text-right font-mono" placeholder="Preis/1000"
                                  type="number" step="0.01" value={pos.price_per_1000 || ''} data-testid={`pos-price-${idx}`}
                                  onChange={e => updatePosition(idx, 'price_per_1000', parseFloat(e.target.value) || 0)} />
                              </div>
                              <div className="col-span-2 text-xs text-right font-mono text-gray-600">
                                {pos.total_price?.toLocaleString('de-DE', { minimumFractionDigits: 2 })} EUR
                              </div>
                              <div className="col-span-1 flex justify-center">
                                <button onClick={() => removePosition(idx)} className="text-gray-400 hover:text-red-500" data-testid={`remove-pos-${idx}`}>
                                  <X className="h-3.5 w-3.5" />
                                </button>
                              </div>
                            </div>
                          ))}
                        </div>
                        <div className="flex gap-2 justify-end mt-3">
                          <Button size="sm" variant="ghost" className="h-7 text-xs" onClick={() => setEditingPositionsId(null)}>Abbrechen</Button>
                          <Button size="sm" className="h-7 text-xs bg-[#86154B] hover:bg-[#6e1140]" onClick={() => savePositions(inv.id)} data-testid="save-positions-btn">
                            Positionen speichern
                          </Button>
                        </div>
                      </div>
                    ) : (
                      /* Normal expanded view */
                      <>
                        <div className="grid grid-cols-3 gap-4 text-sm">
                          <div>
                            <p className="text-xs text-gray-500">Dateiname</p>
                            <p className="font-medium">{inv.filename}</p>
                          </div>
                          <div>
                            <p className="text-xs text-gray-500">Hochgeladen am</p>
                            <p>{inv.created_at ? new Date(inv.created_at).toLocaleString('de-DE') : '-'}</p>
                          </div>
                          <div>
                            <p className="text-xs text-gray-500">Hochgeladen von</p>
                            <p>{inv.uploaded_by || '-'}</p>
                          </div>
                        </div>
                        {inv.notes && (
                          <div>
                            <p className="text-xs text-gray-500">Notiz</p>
                            <p className="text-sm bg-white border rounded px-2 py-1.5">{inv.notes}</p>
                          </div>
                        )}
                        {refs.length > 0 && (
                          <div>
                            <p className="text-xs text-gray-500">Zugeordnete Bestellungen</p>
                            <div className="flex flex-wrap gap-1.5 mt-1">
                              {refs.map(r => (
                                <span key={r.id} className="inline-flex items-center gap-1 px-2 py-1 bg-blue-50 text-blue-700 text-xs rounded border border-blue-200">
                                  {r.order_number}{r.supplier_name ? ` (${r.supplier_name})` : ''}
                                </span>
                              ))}
                            </div>
                          </div>
                        )}
                        {/* Saved positions display */}
                        {posCount > 0 && (
                          <div>
                            <p className="text-xs text-gray-500 mb-1">Rechnungspositionen ({posCount})</p>
                            <div className="border rounded overflow-hidden bg-white">
                              <table className="w-full text-xs">
                                <thead>
                                  <tr className="bg-gray-50 border-b">
                                    <th className="text-left px-2 py-1.5 font-medium text-gray-600 w-8">#</th>
                                    <th className="text-left px-2 py-1.5 font-medium text-gray-600">Artikel</th>
                                    <th className="text-right px-2 py-1.5 font-medium text-gray-600">Menge</th>
                                    <th className="text-right px-2 py-1.5 font-medium text-gray-600">Preis/1000</th>
                                    <th className="text-right px-2 py-1.5 font-medium text-gray-600">Gesamt</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {(inv.positions || []).map((p, i) => (
                                    <tr key={p.id || i} className="border-b last:border-0">
                                      <td className="px-2 py-1 text-gray-400 font-mono">{i + 1}</td>
                                      <td className="px-2 py-1">{p.article_name}</td>
                                      <td className="px-2 py-1 text-right font-mono">{p.quantity?.toLocaleString('de-DE')}</td>
                                      <td className="px-2 py-1 text-right font-mono">{p.price_per_1000?.toLocaleString('de-DE', { minimumFractionDigits: 2 })}</td>
                                      <td className="px-2 py-1 text-right font-mono font-medium">{p.total_price?.toLocaleString('de-DE', { minimumFractionDigits: 2 })} EUR</td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          </div>
                        )}
                      </>
                    )}
                  </div>
                )}

                {/* Matching Panel */}
                {showMatchingId === inv.id && matchingData[inv.id] && (
                  <MatchingPanel data={matchingData[inv.id]} MatchingStatusBadge={MatchingStatusBadge} />
                )}
                {matchingLoading === inv.id && (
                  <div className="px-4 py-3 border-t text-sm text-gray-500 text-center">Abgleich wird geladen...</div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* Upload Modal */}
      {showUploadModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50" data-testid="upload-modal">
          <div className="bg-white rounded-lg w-full max-w-lg max-h-[80vh] overflow-y-auto">
            <div className="p-4 border-b flex justify-between items-center sticky top-0 bg-white z-10">
              <h3 className="font-semibold">Eingangsrechnung hochladen</h3>
              <button onClick={resetUploadForm} className="text-gray-400 hover:text-gray-600"><X className="h-5 w-5" /></button>
            </div>
            <div className="p-4 space-y-4">
              <div>
                <label className="text-xs text-gray-500 font-medium">Rechnung (PDF, Bild) *</label>
                <div className="mt-1">
                  {file ? (
                    <div className="flex items-center gap-2 p-3 border rounded-lg bg-blue-50/50">
                      <FileText className="h-5 w-5 text-blue-500 shrink-0" />
                      <span className="text-sm font-medium flex-1 truncate">{file.name}</span>
                      <button onClick={() => setFile(null)} className="text-gray-400 hover:text-red-500"><X className="h-4 w-4" /></button>
                    </div>
                  ) : (
                    <label className="flex flex-col items-center justify-center p-6 border-2 border-dashed rounded-lg cursor-pointer hover:bg-gray-50 transition-colors">
                      <Upload className="h-8 w-8 text-gray-300 mb-2" />
                      <p className="text-sm text-gray-500">Klicken zum Auswählen</p>
                      <p className="text-xs text-gray-400 mt-1">PDF, JPG, PNG</p>
                      <input type="file" className="hidden" accept=".pdf,.jpg,.jpeg,.png,.tiff,.tif"
                        onChange={(e) => e.target.files[0] && setFile(e.target.files[0])} data-testid="invoice-file-input" />
                    </label>
                  )}
                </div>
              </div>
              <div>
                <label className="text-xs text-gray-500 font-medium">Notiz</label>
                <Input className="h-8 text-sm mt-1" value={notes} onChange={e => setNotes(e.target.value)} placeholder="Optionale Notiz..." data-testid="invoice-notes-input" />
              </div>
              <div>
                <label className="text-xs text-gray-500 font-medium">Bestellungen zuordnen (optional)</label>
                <OrderSelector orders={availableOrdersForCreate} selectedIds={selectedOrderIds}
                  onToggle={(id) => toggleOrderSelection(id, setSelectedOrderIds)} />
              </div>
            </div>
            <div className="p-4 border-t flex justify-end gap-2">
              <Button variant="ghost" onClick={resetUploadForm}>Abbrechen</Button>
              <Button onClick={uploadInvoice} disabled={!file} className="bg-[#86154B] hover:bg-[#6e1140]" data-testid="save-incoming-invoice-btn">
                <Upload className="h-4 w-4 mr-1" /> Hochladen
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

// === Matching Panel Component ===
const MatchingPanel = ({ data, MatchingStatusBadge }) => {
  const { matching_results = [], summary = {} } = data;
  return (
    <div className="px-4 pb-4 border-t bg-indigo-50/30" data-testid="matching-panel">
      {/* Summary */}
      <div className="flex items-center justify-between py-3">
        <div className="flex items-center gap-3">
          <ArrowRightLeft className="h-4 w-4 text-indigo-600" />
          <span className="text-sm font-semibold text-gray-800">Positionsabgleich</span>
        </div>
        <div className="flex items-center gap-3 text-xs">
          <span className="text-gray-500">Bestellpositionen: <strong>{summary.total_order_positions}</strong></span>
          <span className="text-gray-500">Rechnungspositionen: <strong>{summary.total_invoice_positions}</strong></span>
          <span className="text-gray-500">Abgeglichen: <strong>{summary.matched}</strong></span>
          {summary.deviations > 0 && (
            <span className="text-orange-600 font-semibold">{summary.deviations} Abweichung(en)</span>
          )}
          <span className={`px-2 py-0.5 rounded-full font-medium ${
            summary.status === 'ok' ? 'bg-green-100 text-green-700' :
            summary.status === 'abweichungen' ? 'bg-orange-100 text-orange-700' :
            'bg-gray-100 text-gray-500'
          }`}>
            {summary.status === 'ok' ? 'Alles OK' : summary.status === 'abweichungen' ? 'Abweichungen' : summary.status === 'keine_bestellungen' ? 'Keine Bestellungen' : 'Keine Positionen'}
          </span>
        </div>
      </div>

      {/* Results table */}
      {matching_results.length > 0 ? (
        <div className="border rounded overflow-hidden bg-white">
          <table className="w-full text-xs" data-testid="matching-table">
            <thead>
              <tr className="bg-gray-50 border-b">
                <th className="text-left px-2 py-1.5 font-medium text-gray-600">Status</th>
                <th className="text-left px-2 py-1.5 font-medium text-gray-600">Rechnungsposition</th>
                <th className="text-left px-2 py-1.5 font-medium text-gray-600">Bestellposition</th>
                <th className="text-right px-2 py-1.5 font-medium text-gray-600">Menge (RE)</th>
                <th className="text-right px-2 py-1.5 font-medium text-gray-600">Menge (Best.)</th>
                <th className="text-right px-2 py-1.5 font-medium text-gray-600">Menge (WE)</th>
                <th className="text-center px-2 py-1.5 font-medium text-gray-600">Abw. Menge</th>
                <th className="text-right px-2 py-1.5 font-medium text-gray-600">Preis (RE)</th>
                <th className="text-right px-2 py-1.5 font-medium text-gray-600">Preis (Best.)</th>
                <th className="text-center px-2 py-1.5 font-medium text-gray-600">Abw. Preis</th>
              </tr>
            </thead>
            <tbody>
              {matching_results.map((r, idx) => {
                const ip = r.invoice_position;
                const op = r.order_position;
                const qc = r.quantity_comparison;
                const pc = r.price_comparison;
                return (
                  <tr key={idx} className={`border-b last:border-0 ${
                    r.status === 'critical' ? 'bg-red-50/50' :
                    r.status === 'warning' ? 'bg-yellow-50/30' :
                    r.status === 'unmatched' || r.status === 'missing_in_invoice' ? 'bg-gray-50/50' : ''
                  }`} data-testid={`matching-row-${idx}`}>
                    <td className="px-2 py-1.5"><MatchingStatusBadge status={r.status} /></td>
                    <td className="px-2 py-1.5 font-medium">{ip?.article_name || '-'}</td>
                    <td className="px-2 py-1.5">
                      {op ? (
                        <span>{op.article_name} <span className="text-gray-400">({op.order_number})</span></span>
                      ) : '-'}
                    </td>
                    <td className="px-2 py-1.5 text-right font-mono">{ip ? ip.quantity?.toLocaleString('de-DE') : '-'}</td>
                    <td className="px-2 py-1.5 text-right font-mono">{op ? op.order_quantity?.toLocaleString('de-DE') : '-'}</td>
                    <td className="px-2 py-1.5 text-right font-mono">{op ? op.received_quantity?.toLocaleString('de-DE') : '-'}</td>
                    <td className="px-2 py-1.5 text-center">
                      {qc ? (
                        <span className={`font-mono font-medium ${
                          qc.status === 'ok' ? 'text-green-600' : qc.status === 'critical' ? 'text-red-600' : 'text-yellow-600'
                        }`}>
                          {qc.difference > 0 ? '+' : ''}{qc.difference?.toLocaleString('de-DE')} ({qc.difference_pct > 0 ? '+' : ''}{qc.difference_pct}%)
                        </span>
                      ) : '-'}
                    </td>
                    <td className="px-2 py-1.5 text-right font-mono">{pc ? pc.invoice_price_per_1000?.toLocaleString('de-DE', { minimumFractionDigits: 2 }) : (ip ? ip.price_per_1000?.toLocaleString('de-DE', { minimumFractionDigits: 2 }) : '-')}</td>
                    <td className="px-2 py-1.5 text-right font-mono">{pc ? pc.order_price_per_1000?.toLocaleString('de-DE', { minimumFractionDigits: 2 }) : (op ? op.purchase_price_per_1000?.toLocaleString('de-DE', { minimumFractionDigits: 2 }) : '-')}</td>
                    <td className="px-2 py-1.5 text-center">
                      {pc ? (
                        <span className={`font-mono font-medium ${
                          pc.status === 'ok' ? 'text-green-600' : pc.status === 'critical' ? 'text-red-600' : 'text-yellow-600'
                        }`}>
                          {pc.difference > 0 ? '+' : ''}{pc.difference?.toLocaleString('de-DE', { minimumFractionDigits: 2 })} ({pc.difference_pct > 0 ? '+' : ''}{pc.difference_pct}%)
                        </span>
                      ) : '-'}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="text-center py-4 text-xs text-gray-400 bg-white border rounded">
          {summary.total_invoice_positions === 0
            ? 'Bitte zuerst Rechnungspositionen erfassen, um den Abgleich durchzuführen.'
            : 'Keine Bestellpositionen zum Abgleich verfügbar.'}
        </div>
      )}
    </div>
  );
};

// Reusable order selector
const OrderSelector = ({ orders, selectedIds, onToggle }) => {
  const [search, setSearch] = useState('');
  const filtered = orders.filter(o => {
    if (!search) return true;
    const s = search.toLowerCase();
    return (o.order_number || '').toLowerCase().includes(s) ||
      (o.supplier_name || '').toLowerCase().includes(s) ||
      (o.customer_name || '').toLowerCase().includes(s);
  });

  return (
    <div className="mt-1 border rounded-lg overflow-hidden">
      <div className="p-2 border-b bg-gray-50">
        <Input className="h-7 text-xs" placeholder="Bestellung suchen..." value={search} onChange={e => setSearch(e.target.value)} />
      </div>
      <div className="max-h-40 overflow-y-auto">
        {filtered.length === 0 ? (
          <p className="text-xs text-gray-400 p-3 text-center">Keine Bestellungen gefunden</p>
        ) : filtered.map(o => {
          const selected = selectedIds.includes(o.id);
          return (
            <button key={o.id} onClick={() => onToggle(o.id)}
              className={`w-full text-left px-3 py-1.5 text-xs flex items-center gap-2 hover:bg-blue-50 transition-colors ${selected ? 'bg-blue-50' : ''}`}
              data-testid={`order-select-${o.id}`}>
              <div className={`h-4 w-4 rounded border flex items-center justify-center shrink-0 ${selected ? 'bg-[#86154B] border-[#86154B]' : 'border-gray-300'}`}>
                {selected && <Check className="h-3 w-3 text-white" />}
              </div>
              <span className="font-mono">{o.order_number}</span>
              <span className="text-gray-500 truncate">{o.supplier_name || o.customer_name || ''}</span>
            </button>
          );
        })}
      </div>
      {selectedIds.length > 0 && (
        <div className="p-2 border-t bg-gray-50 text-xs text-gray-500">
          {selectedIds.length} Bestellung(en) ausgewählt
        </div>
      )}
    </div>
  );
};

export default IncomingInvoicesTab;
