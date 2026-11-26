import React from 'react';
import { ChevronDown } from 'lucide-react';
import {
  DropdownMenu, DropdownMenuTrigger, DropdownMenuContent,
  DropdownMenuCheckboxItem, DropdownMenuSeparator,
} from '../ui/dropdown-menu';

/**
 * Anzeigename eines Users für Dropdown-Einträge und Button-Beschriftung: Vor-
 * und Nachname, sonst das Kürzel. Die Liste kommt seit 2026-11-26 aus
 * `GET /users/lookup` (ohne E-Mail-Adresse); vorher las die Funktion `name` –
 * ein Feld, das es am Nutzer nie gab – und zeigte die Adresse.
 */
export const getUserLabel = (user) =>
  `${user?.first_name || ''} ${user?.last_name || ''}`.trim()
  || user?.kuerzel || user?.email || user?.id || '';

/**
 * Standard-Vorbelegung des Ersteller-Filters: nur die eigenen Vorgänge.
 * Eine leere Liste bedeutet "alle Ersteller" (kein Filter aktiv).
 * Die User-ID wird lazy aus localStorage gelesen, damit die Listenseiten
 * unabhängig von einem Auth-Context bleiben.
 */
export const getDefaultCreatorFilters = () => {
  try {
    const u = JSON.parse(localStorage.getItem('user') || '{}');
    return u?.id ? [u.id] : [];
  } catch {
    return [];
  }
};

/** Prüft, ob ein Datensatz zum aktuellen Ersteller-Filter passt. */
export const matchesCreatorFilter = (creatorFilters, createdBy) => {
  const active = creatorFilters || [];
  return active.length === 0 || active.includes(createdBy);
};

/**
 * Mehrfachauswahl-Filter über die Ersteller (Vertreter) einer Belegliste.
 *
 * @param users     Liste aller User (aus GET /users/lookup, `useMitarbeiterAuswahl`)
 * @param value     Array der aktiven user_ids; leeres Array = alle anzeigen
 * @param onChange  Callback mit dem neuen Array
 * @param testId    data-testid des Trigger-Buttons; die Einträge erhalten
 *                  zusätzlich `{testId}-option-all` bzw. `{testId}-option-{userId}`
 */
export const CreatorFilter = ({
  users, value, onChange,
  testId = 'creator-filter',
  className = 'w-48',
}) => {
  const active = value || [];
  const hasFilter = active.length > 0;

  const toggle = (userId) => {
    onChange?.(
      active.includes(userId)
        ? active.filter(id => id !== userId)
        : [...active, userId]
    );
  };

  const buttonLabel = () => {
    if (!hasFilter) return 'Alle Ersteller';
    if (active.length === 1) {
      return getUserLabel((users || []).find(u => u.id === active[0])) || '1 Ersteller';
    }
    return `${active.length} Ersteller`;
  };

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button
          type="button"
          className={`border rounded px-3 py-2 flex items-center justify-between gap-2 bg-white text-left ${className}`}
          data-testid={testId}
          title="Ersteller / Vertreter"
        >
          <span className="truncate">{buttonLabel()}</span>
          <ChevronDown className="h-4 w-4 flex-shrink-0 text-gray-500" />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-56 max-h-80 overflow-y-auto">
        <DropdownMenuCheckboxItem
          checked={!hasFilter}
          onCheckedChange={() => onChange?.([])}
          onSelect={(e) => e.preventDefault()}
          data-testid={`${testId}-option-all`}
        >
          Alle Ersteller
        </DropdownMenuCheckboxItem>
        <DropdownMenuSeparator />
        {(users || []).map((u) => (
          <DropdownMenuCheckboxItem
            key={u.id}
            checked={active.includes(u.id)}
            onCheckedChange={() => toggle(u.id)}
            onSelect={(e) => e.preventDefault()}
            data-testid={`${testId}-option-${u.id}`}
          >
            {getUserLabel(u)}
          </DropdownMenuCheckboxItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
};

export default CreatorFilter;
