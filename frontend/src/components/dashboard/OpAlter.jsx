import React from 'react';
import { formatAnzahl, formatEuro } from './format';

const GRUPPEN = {
  '0-30': '0–30 Tage',
  '31-60': '31–60 Tage',
  '61-90': '61–90 Tage',
  'ueber-90': 'über 90 Tage',
};

/** „Offene Posten nach Alter": je Altersgruppe ein waagerechter Balken mit Betrag. */
const OpAlter = ({ gruppen }) => {
  const hoechster = Math.max(0, ...gruppen.map((g) => Number(g.betrag) || 0));
  return (
    <section className="card" data-testid="dashboard-op-alter">
      <div className="card-header">
        <h3 className="card-title">Offene Posten nach Alter</h3>
      </div>
      <div className="card-body space-y-3">
        {gruppen.map((g) => {
          const betrag = Number(g.betrag) || 0;
          const breite = hoechster > 0 ? (betrag / hoechster) * 100 : 0;
          return (
            <div key={g.bereich} data-testid={`dashboard-op-${g.bereich}`}>
              <div className="flex items-baseline justify-between gap-3 text-sm">
                <span className="text-gray-700">{GRUPPEN[g.bereich] || g.bereich}</span>
                <span className="font-medium text-gray-900 whitespace-nowrap">
                  {formatEuro(betrag)}
                  {g.anzahl !== null && g.anzahl !== undefined && (
                    <span className="ml-2 text-xs font-normal text-gray-500">
                      {formatAnzahl(g.anzahl)} Posten
                    </span>
                  )}
                </span>
              </div>
              <div className="mt-1 h-2.5 w-full rounded bg-gray-100">
                <div className="h-2.5 rounded bg-[#86154B]" style={{ width: `${breite}%` }} />
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
};

export default OpAlter;
