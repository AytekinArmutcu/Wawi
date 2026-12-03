import React from 'react';
import { Link } from 'react-router-dom';
import { ChevronRight } from 'lucide-react';
import { formatAnzahl } from './format';

const FELD = 'inline-flex max-w-full items-center gap-1.5 rounded-md bg-[#86154B]/10 px-2.5 py-1.5 '
  + 'text-sm text-[#86154B]';
const KLICKBAR = `${FELD} transition-colors hover:bg-[#86154B]/20 `
  + 'focus:outline-none focus-visible:ring-2 focus-visible:ring-[#86154B]/50';

/**
 * Ein Feld der Aufgabenleiste: Anzahl und Titel. Mit `ziel` ein Link, mit
 * `onClick` ein Knopf, sonst nur Text. `tipp` steht beim Überfahren da
 * (Hinweis und Betrag der Aufgabe) – im Feld selbst wäre dafür kein Platz.
 */
export const LeistenFeld = ({ anzahl, titel, tipp, ziel, onClick, icon: Icon, testid }) => {
  const klickbar = Boolean(ziel || onClick);
  const inhalt = (
    <>
      {Icon && <Icon className="h-4 w-4 flex-shrink-0" aria-hidden="true" />}
      <span className="font-semibold">{formatAnzahl(anzahl)}</span>
      <span className="truncate">{titel}</span>
      {klickbar && <ChevronRight className="h-3.5 w-3.5 flex-shrink-0 opacity-60" aria-hidden="true" />}
    </>
  );
  if (ziel) {
    return <Link to={ziel} title={tipp} data-testid={testid} className={KLICKBAR}>{inhalt}</Link>;
  }
  if (onClick) {
    return (
      <button type="button" onClick={onClick} title={tipp} data-testid={testid} className={KLICKBAR}>
        {inhalt}
      </button>
    );
  }
  return <span title={tipp} data-testid={testid} className={FELD}>{inhalt}</span>;
};

/**
 * Die Aufgabenleiste: „Zu erledigen" und dahinter je offener Aufgabe ein
 * Feld, in einer Zeile, die bei Bedarf umbricht. Ohne Feld steht „Nichts zu
 * erledigen" da – die Leiste verschwindet nicht, sonst sähe „alles erledigt"
 * aus wie „nicht geladen".
 */
const Leiste = ({ testid, children }) => {
  const felder = React.Children.toArray(children);
  return (
    <section className="card px-4 py-3" data-testid={testid}>
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="mr-1 text-sm font-semibold text-gray-900">Zu erledigen</h3>
        {felder.length === 0 ? (
          <p className="text-sm text-gray-500" data-testid="dashboard-nichts-zu-erledigen">
            Nichts zu erledigen
          </p>
        ) : felder}
      </div>
    </section>
  );
};

export default Leiste;
