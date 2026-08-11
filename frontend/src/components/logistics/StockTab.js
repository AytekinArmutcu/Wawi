import React, { useEffect, useState } from 'react';
import {
  Loader2, AlertCircle, Search, ChevronRight, ChevronDown, ChevronsUpDown, ChevronUp,
  Truck, History, Layers,
} from 'lucide-react';
import { Input } from '../ui/input';
import { Button } from '../ui/button';
import apiClient from '../../utils/apiClient';
import { useConfirm } from '../../hooks/useConfirm';
import LagerPickModal from './LagerPickModal';
import StockCorrectModal from './StockCorrectModal';

const formatNum = (n) => (n || 0).toLocaleString('de-DE');

const formatDateTime = (value) => {
  if (!value) return '';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n) => String(n).padStart(2, '0');
  return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
};

const SortHeader = ({ label, sortKey, sortConfig, onSort, align = 'left' }) => {
  const active = sortConfig.key === sortKey;
  const Icon = active ? (sortConfig.direction === 'asc' ? ChevronUp : ChevronDown) : ChevronsUpDown;
  const alignCls = align === 'center' ? 'justify-center' : align === 'right' ? 'justify-end' : 'justify-start';
  return (
    <button
      type="button"
      onClick={() => onSort(sortKey)}
      className={`flex items-center gap-1 ${alignCls} hover:text-gray-800 transition-colors uppercase tracking-wider`}
      data-testid={`stock-sort-header-${sortKey}`}
    >
      <span>{label}</span>
      <Icon className={`h-3 w-3 ${active ? 'text-[#86154B]' : 'text-gray-300'}`} />
    </button>
  );
};

/**
 * Detail-Ansicht im aufgeklappten Bereich: Funktionen, Produkt-Informationen und Audit-Historie
 * eines aggregierten Artikel+Varianten-Bestands.
 *
 * Produkt-Infos und Historie kommen fertig aufbereitet aus
 * `GET /api/internal-warehouse-stock` (Referenz-Item + zusammengeführte
 * warehouse_notes, neueste zuerst).
 */
const StockGroupDetails = ({ group, onOpenPick, onCorrect, onDelete }) => {
  const ref = group.reference || {};
  const dims = [ref.width, ref.length, ref.height].filter(Boolean);
  const dimStr = dims.length ? dims.join(' × ') + ' mm' : '—';

  const auditEntries = group.history || [];
  // Nur eingelagerte Positionen sind korrigierbar – was in der Verpackung oder
  // fertig ist, wird dort bearbeitet.
  const openPositions = (group.positions || []).filter((p) => p.status === 'offen');

  return (
    <div className="border-t bg-gray-50/60 px-4 py-3 space-y-3" data-testid={`stock-details-${group.key}`}>
      <div className="grid grid-cols-2 gap-4">
        {/* Funktionen */}
        <div className="space-y-2">
          <h4 className="text-[11px] font-semibold uppercase tracking-wider text-gray-500">Funktionen</h4>
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              className="text-xs h-8 bg-[#86154B] hover:bg-[#6e1140]"
              onClick={() => onOpenPick(group)}
              disabled={group.offen <= 0}
              data-testid={`stock-action-pick-${group.key}`}
            >
              <Truck className="h-3 w-3 mr-1" /> An Kunde versenden
            </Button>
          </div>
        </div>

        {/* Produkt-Infos */}
        <div className="space-y-2">
          <h4 className="text-[11px] font-semibold uppercase tracking-wider text-gray-500">Produkt-Informationen</h4>
          <dl className="text-xs grid grid-cols-[110px_1fr] gap-y-1 gap-x-3" data-testid={`stock-info-${group.key}`}>
            <dt className="text-gray-500">Maße</dt>
            <dd className="text-gray-800 font-medium">{dimStr}</dd>
            <dt className="text-gray-500">Material-Optik</dt>
            <dd className="text-gray-800">{ref.material_look || '—'}</dd>
            <dt className="text-gray-500">Druckmotiv</dt>
            <dd className="text-gray-800">{ref.print_motif || '—'}</dd>
            <dt className="text-gray-500">Gewicht / 1.000</dt>
            <dd className="text-gray-800">{ref.weight_per_1000 ? `${ref.weight_per_1000} kg` : '—'}</dd>
            <dt className="text-gray-500">Verp.-Typ</dt>
            <dd className="text-gray-800">{ref.pack_type || '—'}</dd>
          </dl>
        </div>
      </div>

      {/* Einzelpositionen – Korrektur bei Fehlbuchungen */}
      {openPositions.length > 0 && (
        <div>
          <h4 className="text-[11px] font-semibold uppercase tracking-wider text-gray-500 flex items-center gap-1 mb-1.5">
            <Layers className="h-3 w-3" /> Eingelagerte Positionen ({openPositions.length})
          </h4>
          <ul className="text-xs divide-y bg-white border rounded" data-testid={`stock-positions-${group.key}`}>
            {openPositions.map((p) => (
              <li key={p.id} className="flex items-center justify-between gap-3 px-2 py-1.5">
                <span className="text-gray-700 truncate">
                  <span className="tabular-nums font-semibold">{formatNum(p.quantity_production)}</span> Stk.
                  {p.order_number ? <span className="text-gray-400 ml-1.5">· {p.order_number}</span> : null}
                  <span className="text-gray-400 ml-1.5">{formatDateTime(p.created_at)}</span>
                </span>
                <span className="flex gap-1 flex-shrink-0">
                  <button
                    type="button"
                    className="h-6 px-2 rounded text-[11px] bg-gray-100 text-gray-600 hover:bg-gray-200"
                    onClick={() => onCorrect(group, p)}
                    data-testid={`stock-correct-${p.id}`}
                  >
                    Menge korrigieren
                  </button>
                  <button
                    type="button"
                    className="h-6 px-2 rounded text-[11px] bg-red-50 text-red-600 hover:bg-red-100"
                    onClick={() => onDelete(group, p)}
                    data-testid={`stock-delete-${p.id}`}
                  >
                    Löschen
                  </button>
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Audit-Historie */}
      <div>
        <h4 className="text-[11px] font-semibold uppercase tracking-wider text-gray-500 flex items-center gap-1 mb-1.5">
          <History className="h-3 w-3" /> Historie ({group.history_count || 0})
        </h4>
        {auditEntries.length === 0 ? (
          <p className="text-xs text-gray-400 italic">Noch keine Bewegungs-Notizen vorhanden.</p>
        ) : (
          <ul className="text-xs space-y-1 max-h-32 overflow-y-auto bg-white border rounded p-2" data-testid={`stock-history-${group.key}`}>
            {auditEntries.slice(0, 20).map((e, i) => (
              <li key={`${e.item_id}-${i}`} className="text-gray-700">
                <span className="text-gray-400 mr-1.5">{formatDateTime(e.created_at)}</span>
                {e.text}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
};

/** Lagerbestand-Tab: Bestände aggregiert pro Artikel + Variante (Fingerprint-konsistent).
 *
 *  Aggregation, Zählweise und Historie kommen serverseitig aus
 *  `GET /api/internal-warehouse-stock` – dort ist auch festgelegt, dass
 *  `versendet` Historie und kein Bestand ist (STOCK_STATUSES).
 */
const StockTab = ({ toast }) => {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [hasWarehouse, setHasWarehouse] = useState(true);
  const [search, setSearch] = useState('');
  const [expanded, setExpanded] = useState(new Set());
  const [sortConfig, setSortConfig] = useState({ key: 'article_name', direction: 'asc' });
  const [pickModal, setPickModal] = useState({ open: false, group: null, submitting: false });
  const [correctModal, setCorrectModal] = useState({ open: false, group: null, position: null, submitting: false });
  const confirm = useConfirm();

  useEffect(() => { load(); }, []);

  const load = async () => {
    setLoading(true);
    try {
      const res = await apiClient.get('/internal-warehouse-stock');
      // Ohne definierten Lager-Kunden liefert der Endpunkt warehouse_customer: null.
      setHasWarehouse(Boolean(res.data?.warehouse_customer));
      setRows(res.data?.items || []);
    } catch (err) {
      // Netzwerk-/Serverfehler ist kein „kein Lager-Kunde" – Hinweis nicht fälschlich zeigen.
      setRows([]);
      toast({
        title: 'Fehler',
        description: err.response?.data?.detail || 'Lagerbestand konnte nicht geladen werden',
        variant: 'destructive',
      });
    }
    setLoading(false);
  };

  const requestSort = (key) => {
    setSortConfig((prev) => prev.key === key
      ? { key, direction: prev.direction === 'asc' ? 'desc' : 'asc' }
      : { key, direction: 'asc' });
  };

  const toggle = (key) => {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key); else next.add(key);
      return next;
    });
  };

  // Filter (die Aggregation selbst kommt bereits fertig vom Server)
  const filtered = !search ? rows : rows.filter((r) => {
    const s = search.toLowerCase();
    return (r.article_name || '').toLowerCase().includes(s)
      || (r.variant_number || '').toLowerCase().includes(s);
  });

  const groups = filtered.map((r) => ({
    ...r,
    key: `${r.article_id || '_'}|${r.variant_id || '_'}`,
    variant_number: r.variant_number || '',
  }));

  // Sortierung
  const getVal = (g, key) => {
    switch (key) {
      case 'article_name': return (g.article_name || '').toLowerCase();
      case 'variant_number': return (g.variant_number || '').toLowerCase();
      case 'eingelagert': return g.offen;
      case 'in_verpackung': return g.in_verpackung;
      case 'fertig': return g.fertig;
      default: return 0;
    }
  };
  groups.sort((a, b) => {
    const av = getVal(a, sortConfig.key);
    const bv = getVal(b, sortConfig.key);
    const cmp = typeof av === 'number' && typeof bv === 'number' ? av - bv : String(av).localeCompare(String(bv), 'de');
    return sortConfig.direction === 'asc' ? cmp : -cmp;
  });

  // Pick-Modal
  const openPick = (group) => setPickModal({ open: true, group, submitting: false });
  const closePick = () => setPickModal({ open: false, group: null, submitting: false });
  const confirmPick = async ({ quantity, customer_id, transport_provider, scheduled_at }) => {
    setPickModal((p) => ({ ...p, submitting: true }));
    try {
      const res = await apiClient.post('/packing-items/lager-pick', {
        article_id: pickModal.group.article_id,
        variant_id: pickModal.group.variant_id,
        quantity, customer_id, transport_provider, scheduled_at,
      });
      toast({
        title: scheduled_at ? 'Reserviert & geplant' : 'Ausgelagert',
        description: res.data.message,
      });
      closePick();
      load();
    } catch (err) {
      toast({ title: 'Fehler', description: err.response?.data?.detail || 'Auslagern fehlgeschlagen', variant: 'destructive' });
      setPickModal((p) => ({ ...p, submitting: false }));
    }
  };

  // Korrektur einzelner Lager-Positionen: seit Lagerware nicht mehr in der
  // Packliste steht, ist das hier der einzige Weg, eine Fehlbuchung zu heilen.
  const openCorrect = (group, position) =>
    setCorrectModal({ open: true, group, position, submitting: false });
  const closeCorrect = () =>
    setCorrectModal({ open: false, group: null, position: null, submitting: false });

  const confirmCorrect = async ({ quantity, note }) => {
    setCorrectModal((p) => ({ ...p, submitting: true }));
    try {
      const res = await apiClient.post('/packing-items/lager-correct', {
        packing_item_id: correctModal.position.id,
        quantity, note,
      });
      toast({ title: 'Korrigiert', description: res.data.message });
      closeCorrect();
      load();
    } catch (err) {
      toast({
        title: 'Fehler',
        description: err.response?.data?.detail || 'Korrektur fehlgeschlagen',
        variant: 'destructive',
      });
      setCorrectModal((p) => ({ ...p, submitting: false }));
    }
  };

  const deletePosition = async (group, position) => {
    const ok = await confirm({
      title: 'Position löschen',
      description:
        `Sollen ${(position.quantity_production || 0).toLocaleString('de-DE')} Stk. `
        + `„${group.article_name}" endgültig aus dem Lagerbestand entfernt werden? `
        + 'Die Menge wird nicht an die Ursprungsposition zurückgegeben.',
      confirmText: 'Löschen',
      cancelText: 'Abbrechen',
    });
    if (!ok) return;
    try {
      await apiClient.delete(`/packing-items/${position.id}`);
      toast({ title: 'Gelöscht', description: 'Position aus dem Lagerbestand entfernt' });
      load();
    } catch (err) {
      toast({
        title: 'Fehler',
        description: err.response?.data?.detail || 'Löschen fehlgeschlagen',
        variant: 'destructive',
      });
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center py-12 text-gray-500">
        <Loader2 className="h-5 w-5 animate-spin mr-2" /> Lade Lagerbestand...
      </div>
    );
  }

  if (!hasWarehouse) {
    return (
      <div className="rounded-lg border border-amber-200 bg-amber-50 p-6 flex items-start gap-3" data-testid="stock-no-warehouse-customer">
        <AlertCircle className="h-6 w-6 text-amber-600 flex-shrink-0 mt-0.5" />
        <div>
          <h3 className="font-semibold text-amber-900">Kein Lager-Kunde definiert</h3>
          <p className="text-sm text-amber-800 mt-1">
            Bitte zuerst einen Kunden in der Stammdatenverwaltung anlegen und die Option
            <em> &bdquo;Eigenes Lager (Lagerware-Kunde)&ldquo;</em> aktivieren.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Suche */}
      <div className="relative max-w-sm">
        <Search className="absolute left-2.5 top-2 h-4 w-4 text-gray-400" />
        <Input
          className="pl-8 h-8 text-sm"
          placeholder="Artikel / Variante suchen..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          data-testid="stock-search"
        />
      </div>

      {/* Tabellen-Header */}
      <div className="grid grid-cols-[24px_1fr_140px_110px_110px_110px] gap-2 px-3 text-xs font-medium text-gray-500 uppercase tracking-wider">
        <span></span>
        <SortHeader label="Artikel" sortKey="article_name" sortConfig={sortConfig} onSort={requestSort} />
        <SortHeader label="Variante" sortKey="variant_number" sortConfig={sortConfig} onSort={requestSort} />
        <SortHeader label="Eingelagert" sortKey="eingelagert" sortConfig={sortConfig} onSort={requestSort} align="right" />
        <SortHeader label="In Verpackung" sortKey="in_verpackung" sortConfig={sortConfig} onSort={requestSort} align="right" />
        <SortHeader label="Fertig" sortKey="fertig" sortConfig={sortConfig} onSort={requestSort} align="right" />
      </div>

      {/* Artikel-Gruppen */}
      <div className="space-y-1.5">
        {groups.length === 0 && (
          <div className="text-center text-gray-400 py-10 border rounded" data-testid="stock-empty">
            Keine Lagerbestände vorhanden.
          </div>
        )}

        {groups.map((g) => {
          const isOpen = expanded.has(g.key);
          return (
            <div key={g.key} className="border rounded-lg bg-white shadow-sm" data-testid={`stock-group-${g.key}`}>
              <button
                type="button"
                onClick={() => toggle(g.key)}
                className="w-full grid grid-cols-[24px_1fr_140px_110px_110px_110px] gap-2 px-3 py-3 items-center hover:bg-gray-50 text-left"
                data-testid={`stock-toggle-${g.key}`}
              >
                {isOpen ? <ChevronDown className="h-4 w-4 text-gray-400" /> : <ChevronRight className="h-4 w-4 text-gray-400" />}
                <span className="font-semibold text-gray-900 text-sm truncate">{g.article_name}</span>
                <span className="text-gray-600 text-sm truncate">{g.variant_number || '—'}</span>
                <span className="text-right tabular-nums text-sm font-semibold text-[#86154B]">{formatNum(g.offen)}</span>
                <span className="text-right tabular-nums text-sm">{formatNum(g.in_verpackung)}</span>
                <span className="text-right tabular-nums text-sm">{formatNum(g.fertig)}</span>
              </button>

              {isOpen && (
                <StockGroupDetails
                  group={g}
                  onOpenPick={openPick}
                  onCorrect={openCorrect}
                  onDelete={deletePosition}
                />
              )}
            </div>
          );
        })}
      </div>

      <LagerPickModal
        open={pickModal.open}
        onClose={closePick}
        onConfirm={confirmPick}
        groupInfo={pickModal.group ? {
          article_id: pickModal.group.article_id,
          article_name: pickModal.group.article_name,
          variant_id: pickModal.group.variant_id,
          variant_number: pickModal.group.variant_number,
          available_qty: pickModal.group.offen,
        } : null}
        submitting={pickModal.submitting}
      />

      <StockCorrectModal
        open={correctModal.open}
        onClose={closeCorrect}
        onConfirm={confirmCorrect}
        position={correctModal.position}
        articleName={correctModal.group?.article_name}
        submitting={correctModal.submitting}
      />
    </div>
  );
};

export default StockTab;
