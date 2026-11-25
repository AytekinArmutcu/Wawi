import React, { useState } from 'react';
import { ChevronDown, ChevronUp, ChevronsUpDown } from 'lucide-react';

/**
 * Klickbare Spaltenköpfe für die Belegübersichten (Verkauf und Einkauf).
 *
 * Eine Übersicht meldet je Spalte an, **welchen Wert** sie sortiert
 * (`accessors`); die Darstellung bleibt beim Aufrufer. Das ist Absicht: die
 * Spalte „Vertreter" zeigt ein Kürzel, sortiert werden soll aber der Name, und
 * „Ordner" zeigt ein Auswahlfeld.
 *
 * Der Vergleich ist bewusst genügsam:
 *  - Zahlen numerisch, alles andere über `localeCompare` mit `numeric` — damit
 *    landen `ANG-2026-00009` und `ANG-2026-00010` in der richtigen Reihenfolge,
 *    auch wenn der Nummernkreis irgendwann fünfstellig wird.
 *  - **Leere Werte stehen immer unten**, in beide Richtungen. Ein Beleg ohne
 *    Ordner ist keine „kleinste" Sortierung, sondern eine fehlende Angabe.
 *  - **Mehrere Schlüssel** liefert ein Accessor als Liste (`[rang, wort]`):
 *    verglichen wird Stelle für Stelle, der nächste Schlüssel entscheidet nur
 *    bei Gleichstand. Die Regel für leere Werte gilt je Stelle - so steht in
 *    der Statusspalte ein Beleg ohne Vorgangsstand unter allen mit Stand und
 *    ist dort trotzdem nach seinem Belegstatus geordnet.
 */
const isEmpty = (v) => v === null || v === undefined || v === '';

const compareValues = (a, b) => {
  if (typeof a === 'number' && typeof b === 'number') return a - b;
  return String(a).localeCompare(String(b), 'de', { numeric: true, sensitivity: 'base' });
};

const compareRows = (a, b, dir) => {
  const as = Array.isArray(a) ? a : [a];
  const bs = Array.isArray(b) ? b : [b];
  for (let i = 0; i < Math.max(as.length, bs.length); i += 1) {
    const x = as[i];
    const y = bs[i];
    if (isEmpty(x) && isEmpty(y)) continue;
    if (isEmpty(x)) return 1;
    if (isEmpty(y)) return -1;
    const c = compareValues(x, y);
    if (c !== 0) return dir === 'asc' ? c : -c;
  }
  return 0;
};

/**
 * Name des Erstellers zum Sortieren der Spalte „Vertreter".
 *
 * Angezeigt wird dort ein Kürzel (`utils/vertreterKuerzel`), sortiert wird aber der
 * Name: nach „ABC" sucht niemand, und zwei Kollegen können dasselbe Kürzel
 * tragen. Ohne Namen bleibt die E-Mail — ohne Treffer der leere Wert, damit die
 * Zeile unten landet statt unter „–".
 */
export const creatorSortName = (users, userId) => {
  const user = (users || []).find((u) => u.id === userId);
  if (!user) return '';
  const name = `${user.last_name || ''} ${user.first_name || ''}`.trim();
  return name || user.email || '';
};

/**
 * @param {Array}  rows       bereits gefilterte Zeilen
 * @param {Object} accessors  `{ spaltenKey: (row) => wert }`
 * @param {string} initialKey Startspalte (optional — ohne bleibt die Serverreihenfolge)
 * @param {string} initialDir 'asc' | 'desc'
 */
export const useTableSort = (rows, accessors, initialKey = null, initialDir = 'asc') => {
  const [state, setState] = useState({ key: initialKey, dir: initialDir });

  const toggle = (key) => setState((prev) => (
    prev.key === key
      ? { key, dir: prev.dir === 'asc' ? 'desc' : 'asc' }
      : { key, dir: 'asc' }
  ));

  const accessor = accessors[state.key];
  // Ohne Sortierspalte bleibt die Reihenfolge, wie sie vom Server kam.
  const sorted = accessor
    ? [...rows].sort((ra, rb) => compareRows(accessor(ra), accessor(rb), state.dir))
    : rows;

  return { sorted, key: state.key, dir: state.dir, toggle };
};

/**
 * Spaltenkopf mit Sortier-Klick. `className` wird durchgereicht, damit jede
 * Tabelle ihr eigenes Padding und ihre Ausrichtung behält.
 */
export const SortableTh = ({ sort, columnKey, className = '', children }) => {
  const active = sort.key === columnKey;
  const Icon = !active ? ChevronsUpDown : (sort.dir === 'asc' ? ChevronUp : ChevronDown);
  const rightAligned = className.includes('text-right');
  return (
    <th
      className={`${className} cursor-pointer select-none hover:text-[#86154B]`}
      onClick={() => sort.toggle(columnKey)}
      title="Nach dieser Spalte sortieren"
      data-testid={`sort-${columnKey}`}
      aria-sort={active ? (sort.dir === 'asc' ? 'ascending' : 'descending') : 'none'}
    >
      <span className={`inline-flex items-center gap-1 ${rightAligned ? 'flex-row-reverse' : ''}`}>
        {children}
        <Icon className={`h-3.5 w-3.5 flex-shrink-0 ${active ? 'text-[#86154B]' : 'text-gray-300'}`} />
      </span>
    </th>
  );
};

export default useTableSort;
