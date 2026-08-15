import React from 'react';
import { Input } from '../ui/input';
import { resolveClicheMultiplier, calcItemCliche } from '../../utils/clicheCosts';

/**
 * Klischeekosten einer Position — Grundbetrag, Farb-Faktor und effektiver Betrag.
 *
 * Ersetzt sechs nahezu gleiche Blöcke in den Positions-Karten von
 * Einkaufsanfrage, Angebot/AB und Bestellung.
 *
 * Props:
 *  - item: Belegposition (nutzt `cliche_costs` und `color_count`)
 *  - colorCountOptions: `color_count_options` aus /product-settings
 *  - editing: Eingabefeld statt Text
 *  - onChange(value|null): neuer Grundbetrag
 *  - testId: Suffix für data-testid
 *  - compact: einzeilige Variante (Angebot/AB/Bestellung) statt Label-über-Wert
 */
const ClicheCostsDisplay = ({
  item, colorCountOptions, editing = false, onChange, testId = '', compact = false,
}) => {
  const base = parseFloat(item?.cliche_costs) || 0;
  const factor = resolveClicheMultiplier(item?.color_count, colorCountOptions);
  const effective = calcItemCliche(item, colorCountOptions);

  const fmt = (v) => `${v.toFixed(2)} €`;

  // Der Faktor lohnt die Anzeige nur, wenn er wirklich multipliziert
  const factorHint = factor > 1 && base > 0 ? (
    <span className="text-gray-500" data-testid={`cliche-factor-${testId}`}>
      {' '}× {factor} = <span className="font-semibold text-gray-800">{fmt(effective)}</span>
    </span>
  ) : null;

  if (compact) {
    return (
      <div>
        <span className="text-[#86154B]">Klischeekosten pro Farbe:</span>
        {editing ? (
          <>
            <Input
              type="number" step="0.01"
              className="h-7 w-28 inline-block ml-2 text-sm"
              value={item?.cliche_costs ?? ''}
              onChange={(e) => onChange(e.target.value === '' ? null : (parseFloat(e.target.value) || 0))}
              data-testid={`cliche-costs-${testId}`}
            />
            {factorHint}
          </>
        ) : (
          <span className="ml-2">
            <span className="font-medium">{fmt(base)}</span>
            {factorHint}
          </span>
        )}
      </div>
    );
  }

  return (
    <div>
      <label className="text-xs text-gray-600 block mb-1">Klischeekosten pro Farbe (€)</label>
      {editing ? (
        <>
          <Input
            type="number" step="0.01"
            value={item?.cliche_costs ?? ''}
            onChange={(e) => onChange(e.target.value === '' ? null : (parseFloat(e.target.value) || 0))}
            placeholder="0.00" className="text-sm"
            data-testid={`cliche-costs-${testId}`}
          />
          {factorHint && <p className="text-xs mt-0.5">{factorHint}</p>}
        </>
      ) : (
        <p className="font-medium">
          {base ? <>{fmt(base)}{factorHint}</> : '-'}
        </p>
      )}
    </div>
  );
};

export default ClicheCostsDisplay;
