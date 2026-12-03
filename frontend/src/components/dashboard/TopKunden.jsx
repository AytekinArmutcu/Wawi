import React from 'react';
import { formatEuro } from './format';

/** „Top 5 Kunden {Jahr}" mit Nettoumsatz, in der Reihenfolge des Servers. */
const TopKunden = ({ kunden, jahr }) => (
  <section className="card" data-testid="dashboard-top-kunden">
    <div className="card-header">
      <h3 className="card-title">Top 5 Kunden {jahr}</h3>
    </div>
    {kunden.length === 0 ? (
      <p className="px-4 py-3 text-sm text-gray-500">Noch kein Umsatz in diesem Jahr.</p>
    ) : (
      <ol>
        {kunden.map((kunde, i) => (
          <li
            key={kunde.kunde_id || kunde.name}
            className="flex items-center gap-3 border-b border-gray-100 px-4 py-2.5 last:border-b-0"
          >
            <span className="w-5 text-sm font-semibold text-[#86154B]">{i + 1}.</span>
            <span className="min-w-0 flex-1 truncate text-sm text-gray-900">{kunde.name}</span>
            <span className="text-sm font-medium text-gray-900 whitespace-nowrap">{formatEuro(kunde.netto)}</span>
          </li>
        ))}
      </ol>
    )}
  </section>
);

export default TopKunden;
