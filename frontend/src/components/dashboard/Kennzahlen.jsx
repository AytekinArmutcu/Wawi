import React from 'react';
import { formatWert, vorjahrVergleich } from './format';

const FARBE = {
  plus: 'text-green-700',
  minus: 'text-red-700',
  gleich: 'text-gray-500',
  keine: 'text-gray-400',
};

/**
 * Eine Kennzahl: Titel, Wert und darunter – jeweils nur, wenn geliefert –
 * das Vorjahr, die Zusatzzeile des Servers (etwa „Jahr: 512.400 €") und der
 * Hinweis.
 */
const Karte = ({ kennzahl }) => {
  const vergleich = vorjahrVergleich(kennzahl.wert, kennzahl.vorjahr, kennzahl.einheit);
  return (
    <div
      className="min-w-0 rounded-lg border border-gray-200 bg-white p-3 sm:p-4"
      data-testid={`dashboard-kpi-${kennzahl.schluessel}`}
    >
      <p className="text-xs font-medium text-gray-500">{kennzahl.titel}</p>
      <p className="mt-1 text-xl font-semibold text-gray-900 whitespace-nowrap sm:text-2xl">
        {formatWert(kennzahl.wert, kennzahl.einheit)}
      </p>
      {vergleich && (
        <p className={`mt-1 text-xs font-medium ${FARBE[vergleich.richtung]}`} data-testid="dashboard-kpi-vorjahr">
          {vergleich.text}
        </p>
      )}
      {kennzahl.zusatz && (
        <p className="mt-1 text-xs font-medium text-gray-700" data-testid="dashboard-kpi-zusatz">
          {kennzahl.zusatz}
        </p>
      )}
      {kennzahl.hinweis && <p className="mt-1 text-xs text-gray-500">{kennzahl.hinweis}</p>}
    </div>
  );
};

/**
 * Die Kennzahl-Karten, ganz oben im Bereich und ohne Überschrift (seit
 * 2026-12-03): auf dem Handy zwei Spalten, sonst so viele, wie hinpassen.
 */
const Kennzahlen = ({ kennzahlen }) => (
  <section
    aria-label="Kennzahlen"
    className="grid grid-cols-2 gap-3 sm:grid-cols-[repeat(auto-fill,minmax(12.5rem,1fr))]"
    data-testid="dashboard-kennzahlen"
  >
    {kennzahlen.map((kennzahl) => (
      <Karte key={kennzahl.schluessel} kennzahl={kennzahl} />
    ))}
  </section>
);

export default Kennzahlen;
