import React from 'react';
import { Search } from 'lucide-react';
import { Input } from '../ui/input';

/**
 * Suchfeld über einer Auswahlliste, mit Trefferanzeige.
 *
 * Kapselt nur das Eingabefeld — gefiltert wird beim Aufrufer, weil sich die
 * Trefferregeln je Liste unterscheiden (beim Lieferanten zählt auch die
 * Postfach-Bezeichnung, beim Kunden die Firmierung).
 *
 * Die Trefferanzeige erscheint erst bei aktiver Suche: ohne Suchbegriff ist
 * „12 von 12" nur Rauschen.
 */
const SearchField = ({
  value,
  onChange,
  placeholder,
  resultCount,
  totalCount,
  entityLabel = 'Einträge',
  emptyText,
  testId = 'search',
  className = '',
}) => (
  <div className={className}>
    <div className="relative">
      <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-gray-400" />
      <Input
        className="pl-8"
        placeholder={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        data-testid={testId}
      />
    </div>
    {value.trim() !== '' && resultCount != null && (
      <p className="text-xs text-gray-500 mt-1" data-testid={`${testId}-count`}>
        {resultCount === 0
          ? (emptyText || `Keine ${entityLabel} gefunden`)
          : `${resultCount} von ${totalCount} ${entityLabel}`}
      </p>
    )}
  </div>
);

export default SearchField;
