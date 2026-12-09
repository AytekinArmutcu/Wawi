import React, { useMemo, useState } from 'react';
import {
  ChevronDown, FlaskConical, Trash2, MapPin, ArrowDownToLine, ArrowUpFromLine, Settings2, PackageX,
} from 'lucide-react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import TemplateValuesDisplay from '../shared/TemplateValuesDisplay';
import { useTableSort, SortableTh } from '../shared/useTableSort';
import {
  bestellnummern, druckText, ersterUndRest, kundenNamen, lieferantenNamen,
  masseSortwert, materialText, motivText, optikText,
} from './musterAnzeige';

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
        // Der Name kommt vom Server (`created_by_name`, seit 2026-12-09). Die
        // Liste las vorher `created_by_email`, das seit der Umstellung auf
        // Nutzer-IDs niemand mehr schreibt - nur Altbestand trägt es noch.
        const gebuchtVon = m.created_by_name || m.created_by_email;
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
            {gebuchtVon && (
              <span className="text-gray-400 whitespace-nowrap" data-testid={`sample-movement-user-${m.id}`}>
                {gebuchtVon}
              </span>
            )}
          </li>
        );
      })}
    </ul>
  );
};

/**
 * Woher das Muster stammt, ausgeschrieben. Die Tabelle kürzt auf den ersten
 * Eintrag und „+2“; am Handy gibt es kein Darüberfahren, deshalb steht hier
 * alles.
 */
const Herkunft = ({ sample }) => {
  const zeilen = [
    ['Kunden', kundenNamen(sample)],
    ['Lieferanten', lieferantenNamen(sample)],
    ['Bestellungen', bestellnummern(sample)],
  ].filter(([, werte]) => werte.length > 0);
  if (zeilen.length === 0) return null;
  return (
    <dl className="grid grid-cols-1 md:grid-cols-3 gap-x-4 gap-y-1 text-xs" data-testid={`sample-origin-${sample.id}`}>
      {zeilen.map(([titel, werte]) => (
        <div key={titel} className="min-w-0">
          <dt className="font-medium text-gray-500">{titel}</dt>
          <dd className="text-gray-700 break-words">{werte.join(', ')}</dd>
        </div>
      ))}
    </dl>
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
        <Herkunft sample={sample} />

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

/** Erster Eintrag und „+2“, der ganze Text beim Darüberfahren. */
const Gekuerzt = ({ liste, className = '', testid }) => {
  const { erster, rest, alle } = ersterUndRest(liste);
  if (!erster) return null;
  return (
    <p className={`flex items-baseline gap-1 min-w-0 ${className}`} title={alle} data-testid={testid}>
      <span className="truncate">{erster}</span>
      {rest > 0 && <span className="flex-shrink-0 text-[11px] text-gray-400">+{rest}</span>}
    </p>
  );
};

/**
 * Tabelle des Musterlagers. Zeilen sind aufklappbar und zeigen dann Herkunft,
 * Template-Werte, Lagerplatz/Notiz und die Bewegungshistorie.
 *
 * Sortiert wird über die Spaltenköpfe (`shared/useTableSort`, seit
 * 2026-12-09); ohne Klick bleibt die Reihenfolge des Servers: zuletzt
 * gebucht zuerst.
 */
const SampleTable = ({
  samples, movements, apiClient, resolveProperty, isAdmin,
  onAdjust, onDelete, onSaveMeta, onExpand,
}) => {
  const [expandedIds, setExpandedIds] = useState(new Set());

  const accessors = useMemo(() => ({
    produkt: (s) => [s.article_name, s.variant_number],
    material: (s) => materialText(s, resolveProperty),
    masse: masseSortwert,
    druck: (s) => [druckText(s, resolveProperty), motivText(s, resolveProperty)],
    kunde: (s) => [kundenNamen(s)[0], lieferantenNamen(s)[0]],
    bestellung: (s) => bestellnummern(s)[0],
    lagerplatz: (s) => s.location,
    bestand: (s) => s.quantity || 0,
  }), [resolveProperty]);
  const sort = useTableSort(samples, accessors);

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

  if (samples.length === 0) {
    return (
      <div className="card">
        <div className="card-body text-center py-12 text-gray-500" data-testid="sample-empty-state">
          <FlaskConical className="h-12 w-12 mx-auto mb-4 text-gray-300" />
          Keine Muster gefunden.
          <p className="text-xs text-gray-400 mt-1">
            Muster entstehen im Lager beim Wareneingang oder über „Muster entnehmen" in der Pickliste.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="card">
      <div className="card-body p-0 overflow-x-auto">
        {/* `!px-2.5`: `.table td` aus App.css setzt 1rem je Seite und gewinnt
            gegen eine einfache Utility. Mit zehn Spalten passte die Tabelle
            sonst auf keinen Laptop-Bildschirm. */}
        <table className="table">
          <thead>
            <tr>
              <SortableTh sort={sort} columnKey="produkt" className="!px-2.5">Produkt</SortableTh>
              <SortableTh sort={sort} columnKey="material" className="!px-2.5">Material</SortableTh>
              <SortableTh sort={sort} columnKey="masse" className="!px-2.5">Maße</SortableTh>
              <SortableTh sort={sort} columnKey="druck" className="!px-2.5">Druck</SortableTh>
              <SortableTh sort={sort} columnKey="kunde" className="!px-2.5">Kunde / Lieferant</SortableTh>
              <SortableTh sort={sort} columnKey="bestellung" className="!px-2.5">Bestellung</SortableTh>
              <SortableTh sort={sort} columnKey="lagerplatz" className="!px-2.5">Lagerplatz</SortableTh>
              <SortableTh sort={sort} columnKey="bestand" className="text-right !px-2.5">Bestand</SortableTh>
              <th className="text-center !px-2.5">Aktionen</th>
            </tr>
          </thead>
          <tbody>
            {sort.sorted.map((s) => {
              const expanded = expandedIds.has(s.id);
              const isEmpty = (s.quantity || 0) === 0;
              const material = materialText(s, resolveProperty);
              const optik = optikText(s, resolveProperty);
              const druck = druckText(s, resolveProperty);
              const motiv = motivText(s, resolveProperty);
              const kunden = kundenNamen(s);
              const lieferanten = lieferantenNamen(s);
              const bestellungen = bestellnummern(s);
              return (
                <React.Fragment key={s.id}>
                  <tr
                    className={`cursor-pointer transition-colors ${expanded ? 'bg-blue-50/60' : 'hover:bg-gray-50'} ${isEmpty ? 'opacity-60' : ''}`}
                    onClick={() => toggleExpand(s.id)}
                    data-testid={`sample-row-${s.id}`}
                  >
                    {/* Der Pfeil steht in der Produktzelle statt in einer
                        eigenen Spalte - die 34 px braucht der Kundenname. */}
                    <td className="!px-2.5">
                      <div className="flex items-center gap-2">
                        <ChevronDown className={`h-3.5 w-3.5 flex-shrink-0 text-gray-400 transition-transform duration-200 ${expanded ? 'rotate-180' : ''}`} />
                        <div className="min-w-0">
                          <p className="font-medium">{s.article_name || '–'}</p>
                          {s.variant_number && <p className="text-xs text-gray-500">{s.variant_number}</p>}
                        </div>
                      </div>
                    </td>
                    <td className="!px-2.5 text-sm text-gray-700" data-testid={`sample-material-${s.id}`}>
                      <p>{material || '–'}</p>
                      {optik && <p className="text-xs text-gray-500">{optik}</p>}
                    </td>
                    <td className="!px-2.5 text-sm text-gray-700" data-testid={`sample-dimensions-${s.id}`}>
                      <p className="whitespace-nowrap">{s.dimensions || '–'}</p>
                      {s.dimensions_legend && <p className="text-[11px] text-gray-400">{s.dimensions_legend}</p>}
                    </td>
                    <td className="!px-2.5 text-sm text-gray-700" data-testid={`sample-print-${s.id}`}>
                      <p>{druck || '–'}</p>
                      {motiv && <p className="text-xs text-gray-500">{motiv}</p>}
                    </td>
                    {/* Eine Zeile je Name, gekürzt: sonst brach ein langer
                        Firmenname auf fünf Zeilen um. Der ganze Name steht im
                        Hinweis und aufgeklappt unter „Kunden“.
                        `max-w-0` mit einer Breite in Prozent: die Spalte gibt
                        nach, wenn der Bildschirm schmal ist, statt die
                        Tabelle über den Rand zu schieben - und nutzt den
                        Platz, wenn er da ist. Ebenso der Lagerplatz. */}
                    <td className="!px-2.5 text-xs w-[22%] min-w-[7rem] max-w-0">
                      {kunden.length > 0
                        ? <Gekuerzt liste={kunden} className="text-gray-800" testid={`sample-customers-${s.id}`} />
                        : <p className="text-gray-800">–</p>}
                      <Gekuerzt liste={lieferanten} className="text-gray-400" testid={`sample-suppliers-${s.id}`} />
                    </td>
                    <td className="!px-2.5 text-xs text-gray-600 whitespace-nowrap">
                      {bestellungen.length > 0
                        ? <Gekuerzt liste={bestellungen} testid={`sample-orders-${s.id}`} />
                        : '–'}
                    </td>
                    <td className="!px-2.5 text-xs text-gray-600 w-[12%] min-w-[5rem] max-w-0">
                      {s.location ? (
                        <span className="flex items-center gap-1 min-w-0" title={s.location}>
                          <MapPin className="h-3 w-3 text-gray-400 flex-shrink-0" />
                          <span className="truncate">{s.location}</span>
                        </span>
                      ) : '–'}
                    </td>
                    <td className="!px-2.5 text-right whitespace-nowrap">
                      <span className={`font-mono font-semibold ${isEmpty ? 'text-gray-400' : 'text-[#86154B]'}`}>
                        {(s.quantity || 0).toLocaleString('de-DE')}
                      </span>
                      <span className="text-xs text-gray-400"> Stk</span>
                    </td>
                    <td className="!px-2.5 text-center" onClick={(e) => e.stopPropagation()}>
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
                      <td colSpan="9" className="!p-0 bg-white border-t border-blue-200">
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
