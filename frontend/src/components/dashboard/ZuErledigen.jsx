import React from 'react';
import { Link } from 'react-router-dom';
import { ChevronRight } from 'lucide-react';
import { formatAnzahl, formatEuro } from './format';
import { iconFuer, zielFuer } from './ziele';

/**
 * „Zu erledigen": je Aufgabe eine Zeile mit Anzahl, die auf die passende
 * Liste führt. Eine Zeile mit 0 bleibt stehen, nur grau – sonst wüsste
 * niemand, dass es den Punkt gibt und er gerade erledigt ist.
 */
const Zeile = ({ eintrag }) => {
  const anzahl = Number(eintrag.anzahl) || 0;
  const offen = anzahl > 0;
  const ziel = zielFuer(eintrag.schluessel);
  const Icon = iconFuer(eintrag.schluessel);
  const mitBetrag = eintrag.betrag !== null && eintrag.betrag !== undefined;

  const inhalt = (
    <>
      <Icon className={`h-5 w-5 flex-shrink-0 ${offen ? 'text-[#86154B]' : 'text-gray-300'}`} />
      <div className="min-w-0 flex-1">
        <p className={`text-sm font-medium ${offen ? 'text-gray-900' : 'text-gray-400'}`}>{eintrag.titel}</p>
        {eintrag.hinweis && <p className="text-xs text-gray-500">{eintrag.hinweis}</p>}
      </div>
      <div className="text-right">
        <p className={`text-xl font-semibold ${offen ? 'text-gray-900' : 'text-gray-400'}`}>{formatAnzahl(anzahl)}</p>
        {mitBetrag && (
          <p className={`text-xs whitespace-nowrap ${offen ? 'text-gray-600' : 'text-gray-400'}`}>
            {formatEuro(eintrag.betrag)}
          </p>
        )}
      </div>
      <ChevronRight className={`h-4 w-4 flex-shrink-0 ${ziel ? 'text-gray-400' : 'invisible'}`} />
    </>
  );

  const klasse = 'flex items-center gap-3 px-4 py-3';
  return (
    <li className="border-b border-gray-100 last:border-b-0">
      {ziel ? (
        <Link
          to={ziel}
          data-testid={`dashboard-todo-${eintrag.schluessel}`}
          className={`${klasse} hover:bg-gray-50 transition-colors`}
        >
          {inhalt}
        </Link>
      ) : (
        <div data-testid={`dashboard-todo-${eintrag.schluessel}`} className={klasse}>
          {inhalt}
        </div>
      )}
    </li>
  );
};

const ZuErledigen = ({ eintraege }) => {
  const nichtsOffen = eintraege.every((e) => !(Number(e.anzahl) > 0));
  return (
    <section className="card" data-testid="dashboard-zu-erledigen">
      <div className="card-header">
        <h3 className="card-title">Zu erledigen</h3>
      </div>
      {nichtsOffen && (
        <p className="px-4 pt-3 text-sm text-gray-500" data-testid="dashboard-nichts-zu-erledigen">
          Nichts zu erledigen
        </p>
      )}
      {eintraege.length > 0 && (
        <ul>
          {eintraege.map((eintrag) => (
            <Zeile key={eintrag.schluessel} eintrag={eintrag} />
          ))}
        </ul>
      )}
    </section>
  );
};

export default ZuErledigen;
