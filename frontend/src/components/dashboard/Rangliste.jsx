import React from 'react';
import { formatEuro } from './format';

/**
 * Eine Rangliste mit Nettobetrag, in der Reihenfolge des Servers – die fünf
 * besten Kunden oder Lieferanten. `untertitel` sagt, wonach gereiht ist;
 * `leer` steht da, wenn es noch keinen Eintrag gibt.
 */
const Rangliste = ({ titel, untertitel, eintraege, leer, testid }) => (
  <section className="card" data-testid={testid}>
    <div className="card-header">
      <h3 className="card-title">{titel}</h3>
      {untertitel && <p className="text-xs text-gray-500">{untertitel}</p>}
    </div>
    {eintraege.length === 0 ? (
      <p className="px-4 py-3 text-sm text-gray-500">{leer}</p>
    ) : (
      <ol>
        {eintraege.map((eintrag, i) => (
          <li
            key={eintrag.kunde_id || eintrag.lieferant_id || eintrag.name}
            className="flex items-center gap-3 border-b border-gray-100 px-4 py-2.5 last:border-b-0"
          >
            <span className="w-5 text-sm font-semibold text-[#86154B]">{i + 1}.</span>
            <span className="min-w-0 flex-1 truncate text-sm text-gray-900">{eintrag.name}</span>
            <span className="text-sm font-medium text-gray-900 whitespace-nowrap">{formatEuro(eintrag.netto)}</span>
          </li>
        ))}
      </ol>
    )}
  </section>
);

export default Rangliste;
