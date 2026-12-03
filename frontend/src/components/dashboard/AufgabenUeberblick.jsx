import React from 'react';
import { ChevronRight } from 'lucide-react';
import { formatAnzahl } from './format';
import { titelFuer } from './useDashboard';

const aufgabenText = (anzahl) => (anzahl === 1 ? '1 Aufgabe' : `${formatAnzahl(anzahl)} Aufgaben`);

/**
 * Im Überblick statt eigener Aufgaben: je Bereich eine Zeile mit der Zahl
 * offener Aufgaben. Ein Klick wechselt in diesen Reiter; einen Bereich ohne
 * Reiter (nicht erlaubt) gibt es nur als Text.
 */
const AufgabenUeberblick = ({ eintraege, reiter, onWaehle }) => (
  <section className="card" data-testid="dashboard-aufgaben-je-bereich">
    <div className="card-header">
      <h3 className="card-title">Zu erledigen</h3>
    </div>
    {eintraege.length === 0 ? (
      <p className="px-4 py-3 text-sm text-gray-500">Nichts zu erledigen</p>
    ) : (
      <ul>
        {eintraege.map((e) => {
          const anzahl = Number(e.anzahl) || 0;
          const offen = anzahl > 0;
          const wechselbar = reiter.includes(e.bereich);
          const inhalt = (
            <>
              <span className={`flex-1 text-sm ${offen ? 'font-medium text-gray-900' : 'text-gray-400'}`}>
                {titelFuer(e.bereich)} · {aufgabenText(anzahl)}
              </span>
              {wechselbar && <ChevronRight className="h-4 w-4 text-gray-400" />}
            </>
          );
          return (
            <li key={e.bereich} className="border-b border-gray-100 last:border-b-0">
              {wechselbar ? (
                <button
                  type="button"
                  onClick={() => onWaehle(e.bereich)}
                  data-testid={`dashboard-aufgaben-${e.bereich}`}
                  className="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-gray-50 transition-colors"
                >
                  {inhalt}
                </button>
              ) : (
                <div data-testid={`dashboard-aufgaben-${e.bereich}`} className="flex items-center gap-3 px-4 py-3">
                  {inhalt}
                </div>
              )}
            </li>
          );
        })}
      </ul>
    )}
  </section>
);

export default AufgabenUeberblick;
