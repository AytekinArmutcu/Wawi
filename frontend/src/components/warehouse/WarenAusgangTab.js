import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { Truck, Tag, PackageCheck, CheckCircle2, Eye, EyeOff, Search, Undo2, Clock, X, FileText, Download, FileUp, Flame } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { Input } from '../../components/ui/input';
import { useToast } from '../../hooks/use-toast';
import { openPdfInNewTab } from '../../utils/downloadFile';
import GemischteKunden from '../logistics/freight/GemischteKundenBadge';

const STATUS_FLOW = ['packed', 'labeled', 'ready', 'picked_up'];

const STATUS_CONFIG = {
  packed: {
    label: 'Kommissioniert',
    color: 'bg-gray-50 text-gray-700 border-gray-200',
    dot: 'bg-gray-500',
    icon: PackageCheck,
    next: 'labeled',
    nextLabel: 'Palettenschein beklebt',
    prev: null,
  },
  labeled: {
    label: 'Palettenschein beklebt',
    color: 'bg-blue-50 text-blue-700 border-blue-200',
    dot: 'bg-blue-500',
    icon: Tag,
    next: 'ready',
    nextLabel: 'Bereit zur Abholung',
    prev: 'packed',
  },
  ready: {
    label: 'Bereit zur Abholung',
    color: 'bg-amber-50 text-amber-700 border-amber-200',
    dot: 'bg-amber-500',
    icon: PackageCheck,
    next: 'picked_up',
    nextLabel: 'Abgeholt',
    prev: 'labeled',
  },
  picked_up: {
    label: 'Abgeholt',
    color: 'bg-green-50 text-green-700 border-green-200',
    dot: 'bg-green-500',
    icon: CheckCircle2,
    next: null,
    nextLabel: null,
    prev: 'ready',
  },
};

const formatDate = (iso) => {
  if (!iso) return '';
  const d = new Date(iso);
  return d.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
};

const HistoryModal = ({ item, onClose }) => {
  const history = item?.outgoing_status_history || [];
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={onClose}>
      <div className="bg-white rounded-xl shadow-xl w-full max-w-md mx-4" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between px-5 py-4 border-b">
          <h3 className="font-semibold text-gray-900">Statusverlauf</h3>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600" data-testid="history-close">
            <X className="h-5 w-5" />
          </button>
        </div>
        <div className="px-5 py-4">
          <p className="text-sm text-gray-500 mb-3">
            {item.order_number || '-'} &middot; {item.customer_name || '-'}
          </p>
          {history.length === 0 ? (
            <p className="text-sm text-gray-400 py-4 text-center">Noch keine Statusänderungen</p>
          ) : (
            <div className="space-y-0">
              {history.map((h, i) => (
                <div key={`${h.changed_at || 'h'}-${h.to_status || ''}-${i}`} className="flex gap-3 relative">
                  <div className="flex flex-col items-center">
                    <div className={`h-2.5 w-2.5 rounded-full mt-1.5 ${STATUS_CONFIG[h.to_status]?.dot || 'bg-gray-400'}`} />
                    {i < history.length - 1 && <div className="w-px flex-1 bg-gray-200 my-1" />}
                  </div>
                  <div className="pb-4">
                    <p className="text-sm font-medium text-gray-800">
                      {h.from_label} <span className="text-gray-400 mx-1">&rarr;</span> {h.to_label}
                    </p>
                    <p className="text-xs text-gray-400 mt-0.5">
                      {formatDate(h.changed_at)}{(h.changed_by_name || h.changed_by) ? ` · ${h.changed_by_name || h.changed_by}` : ''}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

const DocumentsSection = ({ item, apiClient, toast }) => {
  const docs = item.documents || [];
  const hasDeliveryNote = !!item.delivery_note_id;

  const downloadDocument = async (doc) => {
    try {
      const res = await apiClient.get(`/registered-freight/${item.id}/documents/${doc.id}/download`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const a = document.createElement('a'); a.href = url; a.download = doc.filename; a.click();
      window.URL.revokeObjectURL(url);
    } catch {
      toast({ title: "Fehler", description: "Download fehlgeschlagen", variant: "destructive" });
    }
  };

  // Im neuen Tab anzeigen — als Server-URL statt Blob (`openPdfInNewTab`):
  // Chrome blockiert `blob:`-URLs im Iframe.
  const viewDeliveryNote = async () => {
    if (!(await openPdfInNewTab(`/delivery-notes/${item.delivery_note_id}/pdf`))) {
      toast({ title: "Fehler", description: "Lieferschein konnte nicht geöffnet werden — bitte Popup-Blocker prüfen", variant: "destructive" });
    }
  };

  if (docs.length === 0 && !hasDeliveryNote) return null;

  return (
    <div className="flex flex-wrap items-center gap-2 mt-2">
      {hasDeliveryNote && (
        <button
          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 border border-[#86154B]/20 rounded-lg text-xs text-[#86154B] bg-[#86154B]/5 hover:bg-[#86154B]/10 transition-colors"
          onClick={viewDeliveryNote}
          data-testid={`outgoing-delivery-note-${item.id}`}
        >
          <FileText className="h-3.5 w-3.5" />
          {item.delivery_note_number || 'Lieferschein'}
        </button>
      )}
      {docs.map(doc => (
        <button
          key={doc.id}
          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 border rounded-lg text-xs text-blue-700 bg-blue-50 hover:bg-blue-100 transition-colors"
          onClick={() => downloadDocument(doc)}
          data-testid={`outgoing-doc-${doc.id}`}
        >
          <FileUp className="h-3.5 w-3.5" />
          {doc.filename}
          <Download className="h-3 w-3 text-blue-400" />
        </button>
      ))}
    </div>
  );
};

const WarenAusgangTab = ({ apiClient }) => {
  const { toast } = useToast();
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showPickedUp, setShowPickedUp] = useState(false);
  const [updatingItem, setUpdatingItem] = useState(null);
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState(null);
  const [historyItem, setHistoryItem] = useState(null);

  const loadItems = useCallback(() => {
    setLoading(true);
    apiClient
      .get(`/warehouse/outgoing/items?show_picked_up=${showPickedUp}`)
      .then((res) => setItems(res.data))
      .catch(() => setItems([]))
      .finally(() => setLoading(false));
  }, [apiClient, showPickedUp]);

  useEffect(() => { loadItems(); }, [loadItems]);

  const updateStatus = async (item, newStatus) => {
    setUpdatingItem(item.id);
    try {
      const res = await apiClient.put('/warehouse/outgoing/update-status', {
        freight_id: item.id,
        new_status: newStatus,
      });
      if (res.data.invoice_number) {
        toast({ title: 'Rechnung erstellt', description: `${res.data.invoice_number} automatisch angelegt` });
      }
      // Je Fracht entsteht höchstens eine Rechnung (AUDIT.md #63) — auch nach
      // „Zurück" und erneutem „Abgeholt". Gesagt wird es trotzdem, damit
      // niemand eine fehlende zweite Rechnung für einen Fehler hält.
      if (res.data.invoice_existing) {
        toast({ title: 'Rechnung besteht bereits',
                description: `${res.data.invoice_existing} — es wurde keine zweite angelegt.` });
      }
      if (res.data.invoice_in_progress) {
        toast({ title: 'Rechnung wird gerade angelegt',
                description: 'Ein zweiter Klick legt keine weitere an.' });
      }
      // Die Ware ist abgeholt — das lässt sich nicht zurückdrehen, auch wenn
      // die Rechnung nicht entstand oder ohne Preis blieb. Beides muss
      // trotzdem **hier** auffallen und nicht erst beim Kunden (AUDIT.md #33).
      if (res.data.invoice_error) {
        toast({ title: 'Keine Rechnung angelegt', description: res.data.invoice_error,
                variant: 'destructive' });
      }
      if (res.data.invoice_positions_without_price?.length) {
        toast({
          title: 'Rechnung ohne Preis',
          description: `${res.data.invoice_positions_without_price.join(', ')} — Preis in der Buchhaltung nachtragen.`,
          variant: 'destructive',
        });
      }
      toast({ title: 'Status aktualisiert', description: `→ ${res.data.label}` });
      loadItems();
    } catch {
      toast({ title: 'Fehler beim Aktualisieren', variant: 'destructive' });
    } finally {
      setUpdatingItem(null);
    }
  };

  const counts = {
    packed: items.filter((i) => i.outgoing_status === 'packed').length,
    labeled: items.filter((i) => i.outgoing_status === 'labeled').length,
    ready: items.filter((i) => i.outgoing_status === 'ready').length,
    picked_up: items.filter((i) => i.outgoing_status === 'picked_up').length,
  };

  const filteredItems = useMemo(() => {
    let result = items;
    if (statusFilter) {
      result = result.filter(i => i.outgoing_status === statusFilter);
    }
    if (searchTerm.trim()) {
      const q = searchTerm.toLowerCase();
      result = result.filter(i =>
        (i.order_number || '').toLowerCase().includes(q) ||
        (i.customer_name || '').toLowerCase().includes(q) ||
        (i.content_description || '').toLowerCase().includes(q) ||
        (i.carrier || '').toLowerCase().includes(q) ||
        (i.freight_number || '').toLowerCase().includes(q)
      );
    }
    return result;
  }, [items, searchTerm, statusFilter]);

  const toggleStatusFilter = (status) => {
    setStatusFilter(prev => prev === status ? null : status);
  };

  const badgeClass = (status) => {
    const isActive = statusFilter === status;
    return `rounded-lg px-4 py-2.5 text-sm flex items-center gap-2 cursor-pointer transition-all select-none ${
      isActive ? 'ring-2 ring-offset-1 ring-gray-900 shadow-sm' : 'hover:shadow-sm'
    }`;
  };

  return (
    <div className="space-y-4">
      {/* Summary badges (clickable filter) + Search */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="knopfleiste gap-3">
          <button className={`${badgeClass('packed')} bg-gray-100`} onClick={() => toggleStatusFilter('packed')} data-testid="filter-packed">
            <PackageCheck className="h-4 w-4 text-gray-600" />
            <span className="text-gray-700 font-bold">{counts.packed}</span>
            <span className="text-gray-500">Kommissioniert</span>
          </button>
          <button className={`${badgeClass('labeled')} bg-blue-50`} onClick={() => toggleStatusFilter('labeled')} data-testid="filter-labeled">
            <Tag className="h-4 w-4 text-blue-600" />
            <span className="text-blue-600 font-bold">{counts.labeled}</span>
            <span className="text-blue-500">Beklebt</span>
          </button>
          <button className={`${badgeClass('ready')} bg-amber-50`} onClick={() => toggleStatusFilter('ready')} data-testid="filter-ready">
            <PackageCheck className="h-4 w-4 text-amber-600" />
            <span className="text-amber-600 font-bold">{counts.ready}</span>
            <span className="text-amber-500">Bereit</span>
          </button>
          {showPickedUp && (
            <button className={`${badgeClass('picked_up')} bg-green-50`} onClick={() => toggleStatusFilter('picked_up')} data-testid="filter-picked-up">
              <CheckCircle2 className="h-4 w-4 text-green-600" />
              <span className="text-green-600 font-bold">{counts.picked_up}</span>
              <span className="text-green-500">Abgeholt</span>
            </button>
          )}
          {statusFilter && (
            <button className="text-xs text-gray-400 hover:text-gray-600 flex items-center gap-1" onClick={() => setStatusFilter(null)} data-testid="clear-filter">
              <X className="h-3.5 w-3.5" /> Filter aufheben
            </button>
          )}
        </div>
        <div className="knopfleiste gap-3 items-center">
          <div className="relative w-64">
            <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-gray-400" />
            <Input
              className="pl-9 h-9 text-sm"
              placeholder="Fracht, Kunde, Spediteur..."
              value={searchTerm}
              onChange={e => setSearchTerm(e.target.value)}
              data-testid="outgoing-search"
            />
          </div>
          <button
            className="flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-700 transition-colors whitespace-nowrap"
            onClick={() => setShowPickedUp((v) => !v)}
            data-testid="toggle-picked-up"
          >
            {showPickedUp ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
            {showPickedUp ? 'Abgeholte ausblenden' : 'Abgeholte einblenden'}
          </button>
        </div>
      </div>

      {loading ? (
        <div className="text-center py-12 text-gray-400">Laden...</div>
      ) : items.length === 0 ? (
        <div className="text-center py-16 text-gray-400">
          <Truck className="h-10 w-10 mx-auto mb-2 opacity-30" />
          <p className="font-medium">Keine Positionen im Warenausgang</p>
          <p className="text-sm mt-1">Frachten werden aus der Logistik hierher gesendet</p>
        </div>
      ) : filteredItems.length === 0 ? (
        <div className="text-center py-12 text-gray-400">
          <Search className="h-8 w-8 mx-auto mb-2 opacity-30" />
          <p>Keine Ergebnisse für diesen Filter</p>
        </div>
      ) : (
        <div className="max-md:overflow-x-auto">
          {/* Jede Zeile ist ein festes Raster aus sieben Spalten: schmal wird
              die Liste als Ganzes gewischt, statt zusammengedrueckt zu werden. */}
          <div className="max-md:min-w-[60rem] space-y-3">
            {filteredItems.map((item) => {
              const cfg = STATUS_CONFIG[item.outgoing_status] || STATUS_CONFIG.packed;
              const isUpdating = updatingItem === item.id;
              const hasHistory = (item.outgoing_status_history || []).length > 0;
              const docCount = (item.documents || []).length + (item.delivery_note_id ? 1 : 0);

              return (
                <div
                  key={item.id}
                  className={`border rounded-lg overflow-hidden ${item.outgoing_status === 'picked_up' ? 'bg-gray-50/50 opacity-60' : ''}`}
                  data-testid={`outgoing-item-${item.id}`}
                >
                  <div className="flex items-center gap-3 p-3">
                    <div className="flex-1 grid grid-cols-7 gap-3 text-sm items-center">
                      <div>
                        <p className="font-mono text-xs font-medium">{item.freight_number || '-'}</p>
                        <p className="text-xs text-gray-400">{item.order_number || '-'}</p>
                      </div>
                      <div>
                        <p className="font-medium text-gray-800">{item.customer_name || '-'}<GemischteKunden fracht={item} /></p>
                        <p className="text-xs text-gray-400">{item.carrier || '-'}</p>
                      </div>
                      <div className="text-xs text-gray-600">
                        <p>{item.content_description || '-'}</p>
                        {item.pack_type === 'palette' && (
                          <p className="text-gray-400">{item.palette_width||'-'}x{item.palette_length||'-'}x{item.palette_height||'-'} cm</p>
                        )}
                      </div>
                      <div className="text-center">
                        <p className="text-xs text-gray-600">{item.weight_kg ? `${item.weight_kg} kg` : '-'}</p>
                        <p className="text-xs text-gray-400">{item.pickup_date ? new Date(item.pickup_date).toLocaleDateString('de-DE') : '-'}</p>
                      </div>
                      <div className="text-center">
                        <span className="text-xs text-gray-500">{docCount} Dok.</span>
                      </div>
                      <div className="text-center">
                        <span
                          className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium border ${cfg.color}`}
                          data-testid={`outgoing-status-${item.id}`}
                        >
                          <span className={`h-1.5 w-1.5 rounded-full ${cfg.dot}`} />
                          {cfg.label}
                        </span>
                      </div>
                      <div className="flex items-center justify-end gap-1.5">
                        <button
                          className={`h-7 w-7 rounded flex items-center justify-center transition-colors ${
                            hasHistory ? 'bg-gray-100 text-gray-600 hover:bg-gray-200' : 'bg-gray-50 text-gray-300'
                          }`}
                          onClick={() => setHistoryItem(item)}
                          title="Statusverlauf"
                          data-testid={`history-btn-${item.id}`}
                        >
                          <Clock className="h-3.5 w-3.5" />
                        </button>
                        {cfg.prev && (
                          <button
                            className="h-7 w-7 rounded flex items-center justify-center bg-gray-100 text-gray-500 hover:bg-red-50 hover:text-red-600 transition-colors"
                            onClick={() => updateStatus(item, cfg.prev)}
                            disabled={isUpdating}
                            title={`Zurück zu "${STATUS_CONFIG[cfg.prev].label}"`}
                            data-testid={`undo-btn-${item.id}`}
                          >
                            <Undo2 className="h-3.5 w-3.5" />
                          </button>
                        )}
                        {cfg.next && (
                          <Button
                            size="sm"
                            variant={cfg.next === 'picked_up' ? 'default' : 'outline'}
                            className="h-7 text-xs"
                            onClick={() => updateStatus(item, cfg.next)}
                            disabled={isUpdating}
                            data-testid={`outgoing-action-${item.id}`}
                          >
                            {isUpdating ? 'Aktualisiere...' : (
                              <>
                                {cfg.next === 'labeled' && <Tag className="h-3 w-3 mr-1" />}
                                {cfg.next === 'ready' && <PackageCheck className="h-3 w-3 mr-1" />}
                                {cfg.next === 'picked_up' && <CheckCircle2 className="h-3 w-3 mr-1" />}
                                {cfg.nextLabel}
                              </>
                            )}
                          </Button>
                        )}
                      </div>
                    </div>
                  </div>
                  {/* Documents row */}
                  <div className="flex flex-wrap items-center gap-2">
                    {item.invoice_number && (
                      <span className="inline-flex items-center gap-1.5 px-2.5 py-1.5 ml-3 mb-2 border border-green-200 rounded-lg text-xs text-green-700 bg-green-50" data-testid={`outgoing-invoice-${item.id}`}>
                        <FileText className="h-3.5 w-3.5" />
                        Rechnung: {item.invoice_number}
                      </span>
                    )}
                  </div>
                  <DocumentsSection item={item} apiClient={apiClient} toast={toast} />
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* History Modal */}
      {historyItem && <HistoryModal item={historyItem} onClose={() => setHistoryItem(null)} />}
    </div>
  );
};

export default WarenAusgangTab;
