import React, { useEffect, useState } from 'react';
import {
  Loader2, AlertCircle, Search, ChevronRight, ChevronDown, ChevronsUpDown, ChevronUp,
  Truck, History, Layers, CalendarClock, Undo2,
} from 'lucide-react';
import { Input } from '../ui/input';
import { Button } from '../ui/button';
import apiClient from '../../utils/apiClient';
import { useConfirm } from '../../hooks/useConfirm';
import LagerPickModal from './LagerPickModal';
import StockCorrectModal from './StockCorrectModal';

const formatNum = (n) => (n || 0).toLocaleString('de-DE');

// Spaltenraster der Tabelle – einmal definiert, weil Kopfzeile und jede Zeile
// exakt gleich aufgebaut sein müssen.
const GRID_COLS = 'grid-cols-[24px_1fr_140px_110px_110px_110px_110px]';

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

/** Detail-Ansicht einer geplanten (reservierten) Auslagerung. */
const PlannedDetails = ({ planned, onCancelPlan, onDelete }) => (
  <div className="border-t border-amber-200 bg-amber-50/40 px-4 py-3 space-y-3" data-testid={`planned-details-${planned.id}`}>
    <div className="grid grid-cols-2 gap-4">
      <div className="space-y-2">
        <h4 className="text-[11px] font-semibold uppercase tracking-wider text-gray-500">Planung</h4>
        <dl className="text-xs grid grid-cols-[130px_1fr] gap-y-1 gap-x-3">
          <dt className="text-gray-500">Menge</dt>
          <dd className="text-gray-800 font-medium">{formatNum(planned.quantity)} Stk.</dd>
          <dt className="text-gray-500">Empfänger</dt>
          <dd className="text-gray-800">{planned.planned_customer_name || '—'}</dd>
          <dt className="text-gray-500">Versand</dt>
          <dd className="text-gray-800">
            KW {planned.calendar_week}/{planned.calendar_year} · {formatDateTime(planned.scheduled_send_at)}
          </dd>
          <dt className="text-gray-500">In die Pickliste</dt>
          <dd className="text-gray-800">{formatDateTime(planned.handover_at) || '—'}</dd>
          <dt className="text-gray-500">Spediteur</dt>
          <dd className="text-gray-800">{planned.transport_provider || '—'}</dd>
        </dl>
      </div>

      <div className="space-y-2">
        <h4 className="text-[11px] font-semibold uppercase tracking-wider text-gray-500">Funktionen</h4>
        <div className="flex flex-wrap gap-2">
          <Button
            size="sm" variant="outline" className="text-xs h-8"
            onClick={() => onCancelPlan(planned)}
            data-testid={`planned-cancel-${planned.id}`}
          >
            <Undo2 className="h-3 w-3 mr-1" /> Planung aufheben
          </Button>
          <Button
            size="sm" variant="outline"
            className="text-xs h-8 border-red-200 text-red-600 hover:bg-red-50"
            onClick={() => onDelete(planned)}
            data-testid={`planned-delete-${planned.id}`}
          >
            Löschen
          </Button>
        </div>
        <p className="text-[11px] text-gray-500">
          „Planung aufheben" gibt die Menge als freien Bestand zurück. „Löschen"
          entfernt sie ganz — die Menge kommt nicht ins Lager zurück.
        </p>
      </div>
    </div>
  </div>
);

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
  const [planned, setPlanned] = useState([]);
  const [totals, setTotals] = useState({});
  const [plannedOnly, setPlannedOnly] = useState(false);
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
      // Reservierte Positionen kommen getrennt – sie zählen bewusst nicht in die
      // Bestandszeile des Artikels.
      setPlanned(res.data?.planned || []);
      setTotals(res.data?.totals || {});
    } catch (err) {
      // Netzwerk-/Serverfehler ist kein „kein Lager-Kunde" – Hinweis nicht fälschlich zeigen.
      setRows([]);
      setPlanned([]);
      setTotals({});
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

  // Freier Bestand und geplante Positionen landen in einer Liste, damit
  // Sortierung, Suche und Filter einheitlich wirken. Geplante Zeilen sind über
  // `isPlanned` unterscheidbar und bringen ihre Menge in `quantity` mit.
  const matchesSearch = (r) => {
    if (!search) return true;
    const s = search.toLowerCase();
    return (r.article_name || '').toLowerCase().includes(s)
      || (r.variant_number || '').toLowerCase().includes(s)
      || (r.planned_customer_name || '').toLowerCase().includes(s);
  };

  const stockRows = plannedOnly ? [] : rows.filter(matchesSearch).map((r) => ({
    ...r,
    isPlanned: false,
    key: `${r.article_id || '_'}|${r.variant_id || '_'}`,
    variant_number: r.variant_number || '',
  }));

  const plannedRows = planned.filter(matchesSearch).map((p) => ({
    ...p,
    isPlanned: true,
    key: `planned|${p.id}`,
    variant_number: p.variant_number || '',
  }));

  const groups = [...stockRows, ...plannedRows];

  // Sortierung
  const getVal = (g, key) => {
    switch (key) {
      case 'article_name': return (g.article_name || '').toLowerCase();
      case 'variant_number': return (g.variant_number || '').toLowerCase();
      // Geplante Zeilen führen ihre Menge in `quantity` und haben keine
      // Status-Mengen – bei den Bestandsspalten zählen sie als 0.
      case 'eingelagert': return g.isPlanned ? 0 : (g.offen || 0);
      case 'geplant': return g.isPlanned ? (g.quantity || 0) : 0;
      case 'in_verpackung': return g.isPlanned ? 0 : (g.in_verpackung || 0);
      case 'fertig': return g.isPlanned ? 0 : (g.fertig || 0);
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

  const cancelPlan = async (p) => {
    const ok = await confirm({
      title: 'Planung aufheben',
      description:
        `Soll die geplante Auslagerung von ${formatNum(p.quantity)} Stk. „${p.article_name}" `
        + `an „${p.planned_customer_name || '—'}" (KW ${p.calendar_week}) aufgehoben werden? `
        + 'Die Menge steht danach wieder als freier Lagerbestand zur Verfügung.',
      confirmText: 'Planung aufheben',
      cancelText: 'Abbrechen',
    });
    if (!ok) return;
    try {
      const res = await apiClient.post('/packing-items/cancel-lager-plan', { packing_item_id: p.id });
      toast({ title: 'Planung aufgehoben', description: res.data.message });
      load();
    } catch (err) {
      toast({
        title: 'Fehler',
        description: err.response?.data?.detail || 'Aufheben fehlgeschlagen',
        variant: 'destructive',
      });
    }
  };

  const deletePlanned = async (p) => {
    const ok = await confirm({
      title: 'Geplante Position löschen',
      description:
        `Sollen ${formatNum(p.quantity)} Stk. „${p.article_name}" endgültig entfernt werden? `
        + 'Die Menge kommt nicht in den Lagerbestand zurück – dafür „Planung aufheben" nutzen.',
      confirmText: 'Löschen',
      cancelText: 'Abbrechen',
    });
    if (!ok) return;
    try {
      await apiClient.delete(`/packing-items/${p.id}`);
      toast({ title: 'Gelöscht', description: 'Geplante Position entfernt' });
      load();
    } catch (err) {
      toast({
        title: 'Fehler',
        description: err.response?.data?.detail || 'Löschen fehlgeschlagen',
        variant: 'destructive',
      });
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
      {/* Suche + Filter */}
      <div className="flex items-center gap-3 flex-wrap">
        <div className="relative max-w-sm flex-1 min-w-[220px]">
          <Search className="absolute left-2.5 top-2 h-4 w-4 text-gray-400" />
          <Input
            className="pl-8 h-8 text-sm"
            placeholder="Produkt / Artikel suchen..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            data-testid="stock-search"
          />
        </div>
        <label className="flex items-center gap-2 text-sm cursor-pointer select-none">
          <input
            type="checkbox"
            className="h-4 w-4 rounded"
            checked={plannedOnly}
            onChange={(e) => setPlannedOnly(e.target.checked)}
            data-testid="stock-planned-only"
          />
          Nur geplante
          {totals.geplant > 0 && (
            <span className="text-[11px] font-semibold text-amber-800 bg-amber-100 px-1.5 py-0.5 rounded">
              {formatNum(totals.geplant)} Stk.
            </span>
          )}
        </label>
      </div>

      {/* Tabellen-Header */}
      <div className={`grid ${GRID_COLS} gap-2 px-3 text-xs font-medium text-gray-500 uppercase tracking-wider`}>
        <span></span>
        <SortHeader label="Produkt" sortKey="article_name" sortConfig={sortConfig} onSort={requestSort} />
        <SortHeader label="Artikel" sortKey="variant_number" sortConfig={sortConfig} onSort={requestSort} />
        <SortHeader label="Eingelagert" sortKey="eingelagert" sortConfig={sortConfig} onSort={requestSort} align="right" />
        <SortHeader label="Geplant" sortKey="geplant" sortConfig={sortConfig} onSort={requestSort} align="right" />
        <SortHeader label="In Kommissionierung" sortKey="in_verpackung" sortConfig={sortConfig} onSort={requestSort} align="right" />
        <SortHeader label="Fertig" sortKey="fertig" sortConfig={sortConfig} onSort={requestSort} align="right" />
      </div>

      {/* Artikel-Gruppen */}
      <div className="space-y-1.5">
        {groups.length === 0 && (
          <div className="text-center text-gray-400 py-10 border rounded" data-testid="stock-empty">
            {plannedOnly ? 'Keine geplanten Auslagerungen vorhanden.' : 'Keine Lagerbestände vorhanden.'}
          </div>
        )}

        {groups.map((g) => {
          const isOpen = expanded.has(g.key);
          if (g.isPlanned) {
            return (
              <div key={g.key} className="border rounded-lg bg-amber-50/50 border-amber-200 shadow-sm" data-testid={`stock-planned-${g.id}`}>
                <button
                  type="button"
                  onClick={() => toggle(g.key)}
                  className={`w-full grid ${GRID_COLS} gap-2 px-3 py-3 items-center hover:bg-amber-50 text-left`}
                  data-testid={`stock-toggle-${g.key}`}
                >
                  {isOpen ? <ChevronDown className="h-4 w-4 text-amber-500" /> : <ChevronRight className="h-4 w-4 text-amber-500" />}
                  <span className="min-w-0">
                    <span className="font-semibold text-gray-900 text-sm truncate block">{g.article_name}</span>
                    <span className="text-[11px] text-amber-800 inline-flex items-center gap-1">
                      <CalendarClock className="h-3 w-3" />
                      GEPLANT KW {g.calendar_week}/{g.calendar_year} → {g.planned_customer_name || '—'}
                    </span>
                  </span>
                  <span className="text-gray-600 text-sm truncate">{g.variant_number || '—'}</span>
                  <span className="text-right text-sm text-gray-300">—</span>
                  <span className="text-right tabular-nums text-sm font-semibold text-amber-700">{formatNum(g.quantity)}</span>
                  <span className="text-right text-sm text-gray-300">—</span>
                  <span className="text-right text-sm text-gray-300">—</span>
                </button>

                {isOpen && (
                  <PlannedDetails
                    planned={g}
                    onCancelPlan={cancelPlan}
                    onDelete={deletePlanned}
                  />
                )}
              </div>
            );
          }
          return (
            <div key={g.key} className="border rounded-lg bg-white shadow-sm" data-testid={`stock-group-${g.key}`}>
              <button
                type="button"
                onClick={() => toggle(g.key)}
                className={`w-full grid ${GRID_COLS} gap-2 px-3 py-3 items-center hover:bg-gray-50 text-left`}
                data-testid={`stock-toggle-${g.key}`}
              >
                {isOpen ? <ChevronDown className="h-4 w-4 text-gray-400" /> : <ChevronRight className="h-4 w-4 text-gray-400" />}
                <span className="font-semibold text-gray-900 text-sm truncate">{g.article_name}</span>
                <span className="text-gray-600 text-sm truncate">{g.variant_number || '—'}</span>
                <span className="text-right tabular-nums text-sm font-semibold text-[#86154B]">{formatNum(g.offen)}</span>
                <span className="text-right text-sm text-gray-300">—</span>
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
