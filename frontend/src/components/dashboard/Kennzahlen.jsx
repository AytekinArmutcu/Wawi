import React from 'react';
import { formatWert, vorjahrVergleich } from './format';

const FARBE = {
  plus: 'text-green-700',
  minus: 'text-red-700',
  gleich: 'text-gray-500',
  keine: 'text-gray-400',
};

/** Eine Kennzahl: Titel, Wert, Hinweis und – falls geliefert – das Vorjahr. */
const Karte = ({ kennzahl }) => {
  const vergleich = vorjahrVergleich(kennzahl.wert, kennzahl.vorjahr, kennzahl.einheit);
  return (
    <div className="rounded-lg bg-gray-50 p-4" data-testid={`dashboard-kpi-${kennzahl.schluessel}`}>
      <p className="text-xs font-medium text-gray-500">{kennzahl.titel}</p>
      <p className="mt-1 text-2xl font-semibold text-gray-900 whitespace-nowrap">
        {formatWert(kennzahl.wert, kennzahl.einheit)}
      </p>
      {kennzahl.hinweis && <p className="mt-1 text-xs text-gray-500">{kennzahl.hinweis}</p>}
      {vergleich && (
        <p className={`mt-1 text-xs font-medium ${FARBE[vergleich.richtung]}`} data-testid="dashboard-kpi-vorjahr">
          {vergleich.text}
        </p>
      )}
    </div>
  );
};

/** „Wie läuft es": Kennzahl-Karten im Raster, auf schmalen Schirmen einspaltig. */
const Kennzahlen = ({ kennzahlen }) => (
  <section className="space-y-3" data-testid="dashboard-kennzahlen">
    <h3 className="text-base font-semibold text-gray-900">Wie läuft es</h3>
    <div className="grid gap-4 grid-cols-[repeat(auto-fit,minmax(13rem,1fr))]">
      {kennzahlen.map((kennzahl) => (
        <Karte key={kennzahl.schluessel} kennzahl={kennzahl} />
      ))}
    </div>
  </section>
);

export default Kennzahlen;
