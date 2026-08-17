import React from 'react';
import { ChevronDown, ChevronsUpDown, ChevronUp } from 'lucide-react';

/**
 * Anzeige-Helfer des Lagerbestand-Tabs — einmal definiert, weil Kopfzeile,
 * Zeilen und Detailbereiche exakt gleich aussehen müssen.
 */

export const formatNum = (n) => (n || 0).toLocaleString('de-DE');

export const formatPrice = (v) =>
  (v === null || v === undefined || v === '')
    ? '—'
    : `${Number(v).toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} €`;

// Spaltenraster der Tabelle. Gegenüber früher um die Festpreis-Spalte erweitert.
export const GRID_COLS = 'grid-cols-[24px_1fr_140px_120px_110px_110px_110px_110px]';

export const formatDateTime = (value) => {
  if (!value) return '';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n) => String(n).padStart(2, '0');
  return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
};

/**
 * Warnstufe einer Lagerware. Die Einstufung selbst kommt vom Server
 * (`logistics_service.stock_level`) — hier wird sie nur beschriftet, damit es
 * nicht zwei Auffassungen davon gibt, wann eine Ware kritisch ist.
 */
export const STOCK_LEVEL_LABELS = {
  empty: { label: 'leer', className: 'bg-red-100 text-red-700 border-red-200' },
  low: { label: 'fast leer', className: 'bg-amber-100 text-amber-800 border-amber-200' },
  ok: { label: 'Lagerware', className: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
  unmanaged: { label: 'nicht gepflegt', className: 'bg-gray-100 text-gray-500 border-gray-200' },
};

export const StockLevelBadge = ({ level, minStock, testId }) => {
  const cfg = STOCK_LEVEL_LABELS[level];
  if (!cfg) return null;
  const suffix = level === 'low' && minStock ? ` (Min. ${formatNum(minStock)})` : '';
  return (
    <span
      className={`text-[10px] font-semibold uppercase tracking-wide px-1.5 py-0.5 rounded border ${cfg.className}`}
      data-testid={testId}
    >
      {cfg.label}{suffix}
    </span>
  );
};

export const SortHeader = ({ label, sortKey, sortConfig, onSort, align = 'left' }) => {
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
