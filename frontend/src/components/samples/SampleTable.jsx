import React, { useState } from 'react';
import {
  ChevronDown, FlaskConical, Trash2, MapPin, ArrowDownToLine, ArrowUpFromLine, Settings2, PackageX,
} from 'lucide-react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import TemplateValuesDisplay from '../shared/TemplateValuesDisplay';

const MOVEMENT_STYLES = {
  in: { icon: ArrowDownToLine, className: 'text-green-700', sign: '+' },
  out: { icon: ArrowUpFromLine, className: 'text-red-700', sign: '−' },
  correction: { icon: Settings2, className: 'text-blue-700', sign: '=' },
};

const formatDate = (value) => {
  if (!value) return '';
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleDateString('de-DE');
};

const MovementList = ({ entries }) => {
  if (!entries) {
    return <p className="text-xs text-gray-400 italic">Bewegungen werden geladen…</p>;
  }
  if (entries.length === 0) {
    return <p className="text-xs text-gray-400 italic">Noch keine Bewegungen erfasst.</p>;
  }
  return (
    <ul className="space-y-1">
      {entries.map((m) => {
        const style = MOVEMENT_STYLES[m.movement_type] || MOVEMENT_STYLES.correction;
        const Icon = style.icon;
        const target = m.customer_name || m.source_order_number || m.supplier_name;
        return (
          <li key={m.id} className="flex items-start gap-2 text-xs" data-testid={`sample-movement-${m.id}`}>
            <Icon className={`h-3.5 w-3.5 mt-0.5 flex-shrink-0 ${style.className}`} />
            <span className={`font-mono font-semibold w-16 text-right ${style.className}`}>
              {style.sign}{m.quantity.toLocaleString('de-DE')}
            </span>
            <span className="text-gray-500 w-20">{formatDate(m.created_at)}</span>
            <span className="text-gray-700 flex-1 min-w-0">
              {target && <span className="font-medium">{target}</span>}
              {m.note && <span className="text-gray-500">{target ? ' · ' : ''}{m.note}</span>}
              {m.quantity_after != null && (
                <span className="text-gray-400"> · Bestand danach: {m.quantity_after.toLocaleString('de-DE')}</span>
              )}
            </span>
            {m.created_by_email && <span className="text-gray-400">{m.created_by_email}</span>}
          </li>
        );
      })}
    </ul>
  );
};

const SampleDetailPanel = ({ sample, movements, apiClient, onSaveMeta }) => {
  const [location, setLocation] = useState(sample.location || '');
  const [notes, setNotes] = useState(sample.notes || '');
  const [savingMeta, setSavingMeta] = useState(false);

  const dirty = location !== (sample.location || '') || notes !== (sample.notes || '');

  const save = async () => {
    setSavingMeta(true);
    await onSaveMeta(sample.id, { location: location.trim(), notes: notes.trim() });
    setSavingMeta(false);
  };

  return (
    <div className="px-4 py-3" data-testid={`sample-detail-panel-${sample.id}`}>
      <div className="border rounded-lg p-3 bg-gray-50 space-y-3">
        {/* Produkt-Template Werte */}
        <TemplateValuesDisplay
          templateId={sample.template_id}
          templateVersion={sample.template_version}
          templateValues={sample.template_values}
          apiClient={apiClient}
          compact
          showAlternatives={false}
        />

        {/* Lagerplatz + Notiz */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div>
            <label className="text-xs font-medium text-gray-500 mb-1 block">Lagerplatz</label>
            <Input
              className="h-8 text-sm"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              placeholder="z. B. Regal B / Fach 3"
              data-testid={`sample-location-${sample.id}`}
            />
          </div>
          <div>
            <label className="text-xs font-medium text-gray-500 mb-1 block">Notiz</label>
            <Input
              className="h-8 text-sm"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Interne Notiz zum Muster"
              data-testid={`sample-notes-${sample.id}`}
            />
          </div>
        </div>
        {dirty && (
          <Button
            size="sm"
            className="h-7 text-xs bg-[#86154B] hover:bg-[#6e1140]"
            onClick={save}
            disabled={savingMeta}
            data-testid={`sample-save-meta-${sample.id}`}
          >
            Speichern
          </Button>
        )}

        {/* Bewegungshistorie */}
        <div className="pt-2 border-t">
          <p className="text-xs font-semibold text-gray-600 mb-1.5">Bewegungen</p>
          <MovementList entries={movements} />
        </div>
      </div>
    </div>
  );
};

/**
 * Tabelle des Musterlagers. Zeilen sind aufklappbar und zeigen dann
 * Template-Werte, Lagerplatz/Notiz und die Bewegungshistorie.
 */
const SampleTable = ({
  samples, movements, apiClient, resolveProperty, isAdmin,
  onAdjust, onDelete, onSaveMeta, onExpand,
}) => {
  const [expandedIds, setExpandedIds] = useState(new Set());

  const toggleExpand = (sampleId) => {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(sampleId)) {
        next.delete(sampleId);
      } else {
        next.add(sampleId);
        onExpand(sampleId);
      }
      return next;
    });
  };

  const materialText = (s) => {
    if (!s.material) return '–';
    const base = `${resolveProperty(s.material, 'material')}${s.material_thickness ? ` ${s.material_thickness} µ` : ''}`;
    const compounds = (s.compound_materials || [])
      .filter((cm) => cm.material && cm.thickness)
      .map((cm) => `${resolveProperty(cm.material, 'material')} ${cm.thickness} µ`);
    return [base, ...compounds].join(' / ');
  };

  const printText = (s) => {
    const parts = [];
    if (s.print_sides && s.print_sides !== 'none') parts.push(resolveProperty(s.print_sides, 'print_sides'));
    if (s.color_count && parseInt(s.color_count, 10) > 0) parts.push(`${s.color_count}-farbig`);
    return parts.length > 0 ? parts.join(' / ') : '–';
  };

  if (samples.length === 0) {
    return (
      <div className="card">
        <div className="card-body text-center py-12 text-gray-500" data-testid="sample-empty-state">
          <FlaskConical className="h-12 w-12 mx-auto mb-4 text-gray-300" />
          Keine Muster gefunden.
          <p className="text-xs text-gray-400 mt-1">
            Muster werden im Lager unter „Wareneingang" gebucht.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="card">
      <div className="card-body p-0 overflow-x-auto">
        <table className="table">
          <thead>
            <tr>
              <th className="w-8"></th>
              <th>Produkt</th>
              <th>Produktart</th>
              <th>Material</th>
              <th>Maße</th>
              <th>Druck</th>
              <th>Kunde / Lieferant</th>
              <th>Lagerplatz</th>
              <th className="text-right">Bestand</th>
              <th className="text-center">Aktionen</th>
            </tr>
          </thead>
          <tbody>
            {samples.map((s) => {
              const expanded = expandedIds.has(s.id);
              const isEmpty = (s.quantity || 0) === 0;
              return (
                <React.Fragment key={s.id}>
                  <tr
                    className={`cursor-pointer transition-colors ${expanded ? 'bg-blue-50/60' : 'hover:bg-gray-50'} ${isEmpty ? 'opacity-60' : ''}`}
                    onClick={() => toggleExpand(s.id)}
                    data-testid={`sample-row-${s.id}`}
                  >
                    <td className="py-2.5 px-3 text-center">
                      <ChevronDown className={`h-3.5 w-3.5 text-gray-400 transition-transform duration-200 ${expanded ? 'rotate-180' : ''}`} />
                    </td>
                    <td className="py-2.5 px-3">
                      <p className="font-medium">{s.article_name || '–'}</p>
                      {s.variant_number && <p className="text-xs text-gray-500">{s.variant_number}</p>}
                    </td>
                    <td className="py-2.5 px-3 text-sm text-gray-700">{s.template_name || '–'}</td>
                    <td className="py-2.5 px-3 text-sm text-gray-700">{materialText(s)}</td>
                    <td className="py-2.5 px-3 text-xs text-gray-600">{s.dimensions || '–'}</td>
                    <td className="py-2.5 px-3 text-sm text-gray-700">{printText(s)}</td>
                    <td className="py-2.5 px-3 text-xs">
                      <p className="text-gray-800">{s.customer_name || '–'}</p>
                      {s.supplier_name && <p className="text-gray-400">{s.supplier_name}</p>}
                    </td>
                    <td className="py-2.5 px-3 text-xs text-gray-600">
                      {s.location ? (
                        <span className="inline-flex items-center gap-1">
                          <MapPin className="h-3 w-3 text-gray-400" />{s.location}
                        </span>
                      ) : '–'}
                    </td>
                    <td className="py-2.5 px-3 text-right">
                      <span className={`font-mono font-semibold ${isEmpty ? 'text-gray-400' : 'text-[#86154B]'}`}>
                        {(s.quantity || 0).toLocaleString('de-DE')}
                      </span>
                      <span className="text-xs text-gray-400"> Stk</span>
                    </td>
                    <td className="py-2.5 px-3 text-center" onClick={(e) => e.stopPropagation()}>
                      <div className="flex items-center justify-center gap-1">
                        <Button
                          size="sm"
                          variant="outline"
                          className="h-7 text-xs px-2"
                          onClick={() => onAdjust(s)}
                          data-testid={`sample-adjust-btn-${s.id}`}
                        >
                          Buchen
                        </Button>
                        {/* Zweistufig: mit Bestand aufbrauchen (jeder), ohne
                            Bestand endgültig löschen (nur Admin). */}
                        {(!isEmpty || isAdmin) && (
                          <Button
                            size="sm"
                            variant="outline"
                            className={`h-7 px-2 ${isEmpty
                              ? 'border-red-200 text-red-600 hover:bg-red-50'
                              : 'border-gray-200 text-gray-500 hover:bg-gray-50'}`}
                            onClick={() => onDelete(s)}
                            title={isEmpty ? 'Endgültig löschen' : 'Als aufgebraucht markieren'}
                            data-testid={`sample-delete-btn-${s.id}`}
                          >
                            {isEmpty ? <Trash2 className="h-3 w-3" /> : <PackageX className="h-3 w-3" />}
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                  {expanded && (
                    <tr>
                      <td colSpan="10" className="p-0 bg-white border-t border-blue-200">
                        <SampleDetailPanel
                          sample={s}
                          movements={movements[s.id]}
                          apiClient={apiClient}
                          onSaveMeta={onSaveMeta}
                        />
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export default SampleTable;
