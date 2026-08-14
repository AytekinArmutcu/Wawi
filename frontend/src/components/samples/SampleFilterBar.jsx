import React, { useMemo } from 'react';
import { Search, X } from 'lucide-react';
import { Input } from '../ui/input';

export const EMPTY_FILTERS = {
  search: '',
  template_name: 'all',
  material: 'all',
  material_thickness: 'all',
  print_sides: 'all',
  color_count: 'all',
  customer_id: 'all',
  supplier_id: 'all',
  source_order_number: 'all',
};

// `multi: true` = das Feld am Muster ist eine Liste (ein Muster kann über
// mehrere Wareneingänge zusammenwachsen); dann zählt „enthält".
const SELECTS = [
  { key: 'template_name', label: 'Produktart', field: 'template_name' },
  { key: 'material', label: 'Material', field: 'material', resolveAs: 'material' },
  { key: 'material_thickness', label: 'Stärke (µm)', field: 'material_thickness' },
  { key: 'print_sides', label: 'Druck', field: 'print_sides', resolveAs: 'print_sides' },
  { key: 'color_count', label: 'Farben', field: 'color_count', resolveAs: 'color_count' },
  { key: 'customer_id', label: 'Kunde', field: 'customer_id', labelField: 'customer_name' },
  { key: 'supplier_id', label: 'Lieferant', field: 'supplier_id', labelField: 'supplier_name' },
  { key: 'source_order_number', label: 'Bestellung', field: 'source_order_numbers', multi: true },
];

const orderNumbers = (sample) => sample.source_order_numbers || [];

/** Wendet die Filter auf die Musterliste an – auch vom SamplesPage-Zähler genutzt. */
export const applySampleFilters = (samples, filters) => {
  const q = (filters.search || '').trim().toLowerCase();
  return samples.filter((s) => {
    for (const { key, field, multi } of SELECTS) {
      const active = filters[key];
      if (!active || active === 'all') continue;
      if (multi) {
        if (!(s[field] || []).map(String).includes(active)) return false;
      } else if (String(s[field] ?? '') !== active) {
        return false;
      }
    }
    if (!q) return true;
    return [
      s.article_name, s.variant_number, s.dimensions, s.material, s.template_name,
      s.customer_name, s.supplier_name, s.location, s.notes,
      ...orderNumbers(s),
    ].some((v) => (v || '').toString().toLowerCase().includes(q));
  });
};

/**
 * Filterleiste des Musterlagers. Die Auswahlwerte werden aus den geladenen
 * Mustern abgeleitet, damit nie leere Optionen angeboten werden.
 */
const SampleFilterBar = ({ samples, filters, onChange, resolveProperty }) => {
  const options = useMemo(() => {
    const result = {};
    SELECTS.forEach(({ key, field, labelField, resolveAs, multi }) => {
      const seen = new Map();
      samples.forEach((s) => {
        const values = multi ? (s[field] || []) : [s[field]];
        values.forEach((value) => {
          if (value === null || value === undefined || value === '') return;
          const raw = String(value);
          if (seen.has(raw)) return;
          let label = labelField ? (s[labelField] || raw) : raw;
          if (resolveAs) label = resolveProperty(raw, resolveAs);
          seen.set(raw, label);
        });
      });
      result[key] = [...seen.entries()]
        .map(([value, label]) => ({ value, label }))
        .sort((a, b) => a.label.localeCompare(b.label, 'de', { numeric: true }));
    });
    return result;
  }, [samples, resolveProperty]);

  const hasActiveFilter = Object.keys(EMPTY_FILTERS).some((k) => filters[k] !== EMPTY_FILTERS[k]);

  return (
    <div className="bg-white rounded-lg shadow p-4 space-y-3" data-testid="sample-filter-bar">
      <div className="relative max-w-md">
        <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-gray-400" />
        <Input
          className="pl-8"
          placeholder="Muster suchen (Produkt, Variante, Maße, Material, Lagerplatz, Bestellung)..."
          value={filters.search}
          onChange={(e) => onChange({ ...filters, search: e.target.value })}
          data-testid="sample-search"
        />
      </div>

      <div className="flex flex-wrap gap-3 items-end">
        {SELECTS.map(({ key, label }) => (
          <div key={key} className="min-w-[9rem]">
            <label className="text-xs font-medium text-gray-500 mb-1 block">{label}</label>
            <select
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

        {hasActiveFilter && (
          <button
            className="h-9 text-xs text-gray-500 hover:text-gray-800 flex items-center gap-1 px-2"
            onClick={() => onChange({ ...EMPTY_FILTERS })}
            data-testid="sample-clear-filters"
          >
            <X className="h-3.5 w-3.5" /> Filter zurücksetzen
          </button>
        )}
      </div>
    </div>
  );
};

export default SampleFilterBar;
