import React from 'react';
import { FileText, Paperclip } from 'lucide-react';
import { formatFileSize, groupFilesBySupplier, originLabel, supplierNamesOf } from './usePrintFiles';

/**
 * Blöcke der Auswahlliste — **alle** Dateien der Anfrage, nie gefiltert.
 *
 * Zuerst die des Empfängers, dann die ohne Zuordnung, zuletzt die fremder
 * Lieferanten nach Lieferant gruppiert. Letztere sind normalerweise nicht
 * angehakt (siehe `preselectedFileIds`), stehen aber zur Verfügung: mal muss
 * man die Druckdaten eines anderen Lieferanten mitschicken, und wer sie nicht
 * sieht, kann sie auch nicht auswählen.
 */
const buildGroups = ({ own, unassigned, foreign }, supplierId) => {
  const groups = [];

  if (own.length > 0) {
    groups.push({ key: '__own__', label: null, files: own });
  }
  if (unassigned.length > 0) {
    groups.push({
      key: '__unassigned__',
      label: supplierId
        ? 'Ohne Lieferantenzuordnung — geht an jeden Empfänger'
        : 'Ohne Lieferantenzuordnung',
      files: unassigned,
    });
  }

  const bySupplier = new Map();
  for (const file of foreign) {
    const names = supplierNamesOf(file);
    const label = names.length > 0 ? names.join(', ') : 'Anderer Lieferant';
    if (!bySupplier.has(label)) bySupplier.set(label, []);
    bySupplier.get(label).push(file);
  }
  for (const [label, files] of bySupplier) {
    groups.push({ key: label, label: `Zugeordnet zu ${label}`, files });
  }

  return groups;
};

/**
 * Auswahlliste der Druckdaten für den E-Mail-Versand.
 *
 * Eine Instanz je Empfänger: Bei der Einkaufsanfrage geht dieselbe Anfrage an
 * mehrere Lieferanten, und jeder soll nur seine eigenen Druckdaten bekommen.
 * `supplierId` filtert dafür vor — Dateien ohne Lieferantenzuordnung stehen in
 * einem eigenen Block, weil sie jedem Empfänger angeboten werden und sonst
 * unbemerkt an alle gingen.
 *
 * Props:
 *  - files: Ergebnis von `usePrintFiles`
 *  - selectedIds / onToggle / onSetAll: Auswahlzustand (liegt beim Aufrufer,
 *    damit ein Modal mehrere Empfänger getrennt halten kann)
 *  - supplierId: Empfänger-Lieferant; ohne ihn gilt alles als „ohne Zuordnung"
 *  - testId: Präfix für data-testid
 */
const PrintDataSelector = ({
  files = [],
  selectedIds = [],
  onToggle,
  onSetAll,
  supplierId = null,
  loading = false,
  title = 'Druckdaten',
  hint = null,
  testId = 'print-data',
}) => {
  const grouped = groupFilesBySupplier(files, supplierId);
  const visible = [...grouped.own, ...grouped.unassigned, ...grouped.foreign];

  if (loading) {
    return <p className="text-xs text-gray-400" data-testid={`${testId}-loading`}>Druckdaten werden geladen…</p>;
  }
  if (visible.length === 0) {
    return (
      <p className="text-xs text-gray-400" data-testid={`${testId}-empty`}>
        Keine Druckdaten an den Positionen hinterlegt.
      </p>
    );
  }

  const visibleIds = visible.map(f => f.file_id);
  const selectedCount = visibleIds.filter(id => selectedIds.includes(id)).length;
  const allSelected = selectedCount === visibleIds.length;

  const row = (file) => {
    const checked = selectedIds.includes(file.file_id);
    const origin = originLabel(file);
    const size = formatFileSize(file.file_size);
    return (
      <label
        key={file.file_id}
        className="flex items-start gap-2 px-2 py-1.5 hover:bg-gray-50 cursor-pointer"
      >
        <input
          type="checkbox"
          className="mt-0.5 h-4 w-4 rounded border-gray-300"
          checked={checked}
          onChange={() => onToggle(file.file_id)}
          data-testid={`${testId}-file-${file.file_id}`}
        />
        <FileText className="h-3.5 w-3.5 mt-0.5 text-gray-400 shrink-0" />
        <span className="flex-1 min-w-0">
          <span className={`block text-sm truncate ${checked ? 'text-gray-900' : 'text-gray-500'}`}>
            {file.display_name || file.filename}
          </span>
          <span className="block text-[11px] text-gray-400 truncate">
            {[origin, size].filter(Boolean).join(' · ')}
          </span>
        </span>
      </label>
    );
  };

  return (
    <div data-testid={testId}>
      <div className="flex items-center justify-between mb-1">
        <label className="text-sm font-medium text-gray-700 flex items-center gap-1.5">
          <Paperclip className="h-3.5 w-3.5 text-gray-400" />
          {title} ({selectedCount}/{visibleIds.length})
        </label>
        <button
          type="button"
          className="text-xs text-blue-600 hover:text-blue-800"
          onClick={() => onSetAll(!allSelected, visibleIds)}
          data-testid={`${testId}-toggle-all`}
        >
          {allSelected ? 'Alle abwählen' : 'Alle auswählen'}
        </button>
      </div>

      <div className="border rounded-lg divide-y max-h-48 overflow-auto">
        {buildGroups(grouped, supplierId).map(group => (
          <React.Fragment key={group.key}>
            {group.label && (
              <div className="px-2 py-1 bg-gray-50 text-[11px] uppercase tracking-wide text-gray-400">
                {group.label}
              </div>
            )}
            {group.files.map(row)}
          </React.Fragment>
        ))}
      </div>

      {hint && <p className="text-xs text-gray-500 mt-1">{hint}</p>}
    </div>
  );
};

export default PrintDataSelector;
