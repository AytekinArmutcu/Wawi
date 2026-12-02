import React, { useEffect, useRef } from 'react';

/**
 * Bausteine der Tabellen für Ordner und Auswahl (seit 2026-12-02).
 *
 * - `AuswahlKopf`: Kopfhäkchen, wählt alle sichtbaren Zeilen (halb gesetzt,
 *   wenn nur ein Teil gewählt ist).
 * - `AuswahlZelle`: Häkchen einer Zeile; der Klick öffnet nicht den Beleg.
 * - `OrdnerFeld`: Auswahlfeld der manuellen Zuordnung, darunter klein der
 *   automatische Ordner, wenn der Beleg keinen eigenen hat. Das Feld ist
 *   höchstens 9rem breit, der Zusatz einzeilig abgeschnitten (voller Text im
 *   `title`) und so breit wie die Spalte (`w-0 min-w-full`): er verbreitert
 *   sie nicht.
 */
export function AuswahlKopf({ auswahl, className = 'py-2 px-1 w-8' }) {
  const ref = useRef(null);
  useEffect(() => {
    if (ref.current) ref.current.indeterminate = auswahl.teilweise;
  }, [auswahl.teilweise]);
  return (
    <th className={className}>
      <input
        ref={ref}
        type="checkbox"
        checked={auswahl.alle}
        onChange={auswahl.alleUmschalten}
        className="h-4 w-4 rounded cursor-pointer accent-[#86154B]"
        aria-label="Alle sichtbaren auswählen"
        data-testid="ordner-auswahl-alle"
      />
    </th>
  );
}

export function AuswahlZelle({ auswahl, id, className = 'py-2 px-1 w-8 text-center' }) {
  return (
    <td className={className} onClick={(e) => e.stopPropagation()}>
      <input
        type="checkbox"
        checked={auswahl.istGewaehlt(id)}
        onChange={() => auswahl.umschalten(id)}
        className="h-4 w-4 rounded cursor-pointer accent-[#86154B]"
        aria-label="Auswählen"
        data-testid={`ordner-auswahl-${id}`}
      />
    </td>
  );
}

/** Leere Zelle in der Häkchenspalte (Gruppenköpfe, Zeilen ohne Ordner). */
export function AuswahlLeer({ className = 'py-2 px-1 w-8' }) {
  return <td className={className} />;
}

export function OrdnerFeld({
  ordner, beleg, leer = 'Kein Ordner', className = 'text-sm border rounded px-2 py-1',
}) {
  const eintrag = ordner.eintrag(beleg);
  const manuell = eintrag && !eintrag.automatisch ? eintrag.ordner.id : '';
  return (
    <div className="max-w-[9rem]" onClick={(e) => e.stopPropagation()}>
      <select
        className={`${className} max-w-[9rem] truncate`}
        value={manuell}
        onChange={(e) => ordner.zuordnen([beleg.id], e.target.value || null, { still: true })}
        data-testid={`folder-select-${beleg.id}`}
      >
        <option value="">{leer}</option>
        {ordner.ordner.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
      </select>
      {eintrag?.automatisch && (
        <div
          className="text-xs text-gray-400 italic mt-0.5 truncate w-0 min-w-full max-w-[9rem]"
          title={`${eintrag.ordner.name} (automatisch)`}
          data-testid={`folder-auto-${beleg.id}`}
        >
          {eintrag.ordner.name} (automatisch)
        </div>
      )}
    </div>
  );
}
