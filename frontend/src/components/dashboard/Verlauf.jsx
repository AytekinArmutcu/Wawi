import React from 'react';
import { formatEuro, formatTausend, monatKurz, monatSchluessel } from './format';

/**
 * Zwölf Monate als einfache Balken, ohne Bibliothek – Umsatz,
 * Auftragseingang oder Bestellvolumen (`titel`). Der laufende Monat steht
 * kräftig, die übrigen blass. Steht er nicht in der Reihe, gilt der letzte
 * Eintrag als laufender. `kennung` trennt die Test-IDs mehrerer Verläufe.
 */
const Verlauf = ({ titel, monate, kennung = 'umsatz', heute = new Date() }) => {
  const jetzt = monatSchluessel(heute);
  const aktuellerIndex = monate.some((m) => m.monat === jetzt)
    ? monate.findIndex((m) => m.monat === jetzt)
    : monate.length - 1;
  const hoechster = Math.max(0, ...monate.map((m) => Number(m.netto) || 0));

  return (
    <section className="card" data-testid={`dashboard-${kennung}-12-monate`}>
      <div className="card-header">
        <h3 className="card-title">{titel}</h3>
        <p className="text-xs text-gray-500">in Tsd. €</p>
      </div>
      <div className="card-body">
        <div className="flex h-40 items-end gap-1 sm:gap-2">
          {monate.map((m, i) => {
            const netto = Number(m.netto) || 0;
            const hoehe = hoechster > 0 ? Math.max(0, (netto / hoechster) * 100) : 0;
            const aktuell = i === aktuellerIndex;
            return (
              <div
                key={m.monat}
                className="flex h-full min-w-0 flex-1 flex-col items-center justify-end"
                title={`${monatKurz(m.monat)}: ${formatEuro(netto)}`}
                data-testid={`dashboard-${kennung}-${m.monat}`}
              >
                <span className={`mb-1 text-[10px] sm:text-xs ${aktuell ? 'font-semibold text-gray-900' : 'text-gray-500'}`}>
                  {formatTausend(netto)}
                </span>
                <div
                  className={`w-full rounded-t ${aktuell ? 'bg-[#86154B]' : 'bg-[#86154B]/30'}`}
                  style={{ height: `${hoehe}%` }}
                />
                <span className={`mt-1 text-[10px] sm:text-xs ${aktuell ? 'font-semibold text-gray-900' : 'text-gray-500'}`}>
                  {monatKurz(m.monat)}
                </span>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
};

export default Verlauf;
