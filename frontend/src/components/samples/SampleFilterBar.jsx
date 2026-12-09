import React, { useMemo, useState } from 'react';
import { ChevronDown, Search, SlidersHorizontal, X } from 'lucide-react';
import { Input } from '../ui/input';
import { farbenText, suchtext } from './musterAnzeige';

export const EMPTY_FILTERS = {
  search: '',
  article_name: 'all',
  material: 'all',
  material_thickness: 'all',
  print_sides: 'all',
  color_count: 'all',
  customer_id: 'all',
  supplier_id: 'all',
  source_order_number: 'all',
};

const leer = (v) => v === null || v === undefined || v === '';

/** Ein einzelnes Feld des Musters als Auswahlwert. */
const feld = (name, beschriftung) => (muster, resolveProperty) => (
  leer(muster[name])
    ? []
    : [{
      value: String(muster[name]),
      label: beschriftung ? beschriftung(muster, resolveProperty) : String(muster[name]),
    }]
);

/**
 * Kunden und Lieferanten sind Listen (`[{ id, name }]`, seit 2026-12-09): ein
 * Muster wächst über mehrere Bestellungen zusammen, und der Filter soll es bei
 * jedem seiner Kunden finden. Ohne ID (Altbestand) dient der Name als Wert.
 */
const liste = (name, rueckfallId, rueckfallName) => (muster) => {
  const eintraege = (muster[name] || [])
    .map((e) => ({ value: String(e?.id || e?.name || ''), label: e?.name || '' }))
    .filter((e) => e.value && e.label);
  if (eintraege.length > 0) return eintraege;
  return leer(muster[rueckfallName])
    ? []
    : [{ value: String(muster[rueckfallId] || muster[rueckfallName]), label: muster[rueckfallName] }];
};

// `werte(muster, resolveProperty)` liefert alle Auswahlwerte eines Musters;
// es passt zum Filter, sobald einer davon gewählt ist.
const SELECTS = [
  // „Produkt“ statt „Produktart“ (seit 2026-12-09): die Produktart war der
  // Name des Templates und damit derselbe wie der des Produkts.
  { key: 'article_name', label: 'Produkt', werte: feld('article_name') },
  {
    key: 'material',
    label: 'Material',
    werte: feld('material', (m, resolve) => String(resolve(m.material, 'material'))),
  },
  { key: 'material_thickness', label: 'Stärke (µm)', werte: feld('material_thickness') },
  {
    key: 'print_sides',
    label: 'Druck',
    werte: feld('print_sides', (m, resolve) => String(resolve(m.print_sides, 'print_sides'))),
  },
  {
    key: 'color_count',
    label: 'Farben',
    werte: feld('color_count', (m, resolve) => farbenText(m, resolve) || String(m.color_count)),
  },
  { key: 'customer_id', label: 'Kunde', werte: liste('customers', 'customer_id', 'customer_name') },
  { key: 'supplier_id', label: 'Lieferant', werte: liste('suppliers', 'supplier_id', 'supplier_name') },
  {
    key: 'source_order_number',
    label: 'Bestellung',
    werte: (m) => (m.source_order_numbers || []).filter((n) => !leer(n)).map((n) => ({ value: String(n), label: String(n) })),
  },
];

const ident = (v) => v;

/** Wie viele Auswahlfilter gesetzt sind - die Suche zählt nicht mit. */
export const aktiveFilter = (filters) => SELECTS
  .filter(({ key }) => filters[key] && filters[key] !== 'all').length;

/** Wendet die Filter auf die Musterliste an – auch vom SamplesPage-Zähler genutzt. */
export const applySampleFilters = (samples, filters, resolveProperty = ident) => {
  const woerter = (filters.search || '').trim().toLowerCase().split(/\s+/).filter(Boolean);
  return samples.filter((s) => {
    for (const { key, werte } of SELECTS) {
      const active = filters[key];
      if (!active || active === 'all') continue;
      if (!werte(s, resolveProperty).some((w) => w.value === active)) return false;
    }
    if (woerter.length === 0) return true;
    // Jedes Wort muss vorkommen, wie in der Artikelsuche: „flach ldpe“
    // findet den Flachbeutel aus LDPE.
    const text = suchtext(s, resolveProperty);
    return woerter.every((w) => text.includes(w));
  });
};

/**
 * Filterleiste des Musterlagers.
 *
 * Das Suchfeld steht immer da, die acht Auswahlfelder liegen hinter dem Knopf
 * „Filter“ (seit 2026-12-09). Offen nahmen sie zwei Zeilen ein, am Handy den
 * ganzen Bildschirm - die Tabelle begann erst darunter. Der Knopf zählt die
 * gesetzten Filter, damit ein zugeklappter Filter nicht unbemerkt wirkt.
 *
 * Die Auswahlwerte werden aus den geladenen Mustern abgeleitet, damit nie
 * leere Optionen angeboten werden.
 */
const SampleFilterBar = ({ samples, filters, onChange, resolveProperty = ident }) => {
  const [offen, setOffen] = useState(false);

  const options = useMemo(() => {
    const result = {};
    SELECTS.forEach(({ key, werte }) => {
      const seen = new Map();
      samples.forEach((s) => {
        werte(s, resolveProperty).forEach(({ value, label }) => {
          if (!seen.has(value)) seen.set(value, label);
        });
      });
      result[key] = [...seen.entries()]
        .map(([value, label]) => ({ value, label }))
        .sort((a, b) => a.label.localeCompare(b.label, 'de', { numeric: true }));
    });
    return result;
  }, [samples, resolveProperty]);

  const gesetzt = aktiveFilter(filters);
  const hasActiveFilter = Object.keys(EMPTY_FILTERS).some((k) => filters[k] !== EMPTY_FILTERS[k]);

  return (
    <div className="bg-white rounded-lg shadow p-4 space-y-3" data-testid="sample-filter-bar">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-[12rem] max-w-md">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-gray-400" />
          <Input
            className="pl-8"
            placeholder="Muster suchen (Produkt, Maße, Material, Kunde, Bestellung …)"
            value={filters.search}
            onChange={(e) => onChange({ ...filters, search: e.target.value })}
            data-testid="sample-search"
          />
        </div>

        <button
          type="button"
          className={`h-10 px-3 rounded-md border text-sm flex items-center gap-2 transition-colors ${
            gesetzt > 0
              ? 'border-[#86154B] text-[#86154B] bg-[#86154B]/5'
              : 'border-gray-200 text-gray-700 hover:bg-gray-50'
          }`}
          onClick={() => setOffen((v) => !v)}
          aria-expanded={offen}
          aria-controls="sample-filter-panel"
          data-testid="sample-filter-toggle"
        >
          <SlidersHorizontal className="h-4 w-4" />
          Filter
          {gesetzt > 0 && (
            <span
              className="min-w-[1.25rem] h-5 px-1 rounded-full bg-[#86154B] text-white text-xs font-semibold flex items-center justify-center"
              data-testid="sample-filter-count"
            >
              {gesetzt}
            </span>
          )}
          <ChevronDown className={`h-4 w-4 transition-transform ${offen ? 'rotate-180' : ''}`} />
        </button>

        {hasActiveFilter && (
          <button
            type="button"
            className="h-10 text-xs text-gray-500 hover:text-gray-800 flex items-center gap-1 px-2"
            onClick={() => onChange({ ...EMPTY_FILTERS })}
            data-testid="sample-clear-filters"
          >
            <X className="h-3.5 w-3.5" /> Zurücksetzen
          </button>
        )}
      </div>

      {offen && (
        <div
          id="sample-filter-panel"
          className="grid grid-cols-2 md:grid-cols-4 gap-3 pt-3 border-t"
          data-testid="sample-filter-panel"
        >
          {SELECTS.map(({ key, label }) => (
            <div key={key} className="min-w-0">
              <label className="text-xs font-medium text-gray-500 mb-1 block" htmlFor={`sample-filter-${key}`}>
                {label}
              </label>
              <select
                id={`sample-filter-${key}`}
                className="w-full h-9 rounded-md border border-gray-200 bg-white px-3 text-sm"
                value={filters[key]}
                onChange={(e) => onChange({ ...filters, [key]: e.target.value })}
                data-testid={`sample-filter-${key.replace(/_/g, '-')}`}
                disabled={options[key].length === 0}
              >
                <option value="all">Alle</option>
                {options[key].map((o) => (
                  <option key={o.value} value={o.value}>{o.label}</option>
                ))}
              </select>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

export default SampleFilterBar;
