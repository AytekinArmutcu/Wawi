import React from 'react';
import ZuErledigen from './ZuErledigen';
import Kennzahlen from './Kennzahlen';
import Verlauf from './Verlauf';
import Rangliste from './Rangliste';
import OpAlter from './OpAlter';
import AufgabenUeberblick from './AufgabenUeberblick';

const liste = (wert) => (Array.isArray(wert) ? wert : null);

/** Jahr der Ranglisten: aus dem Stand des Servers, sonst das laufende. */
export const jahrAus = (stand, heute = new Date()) => {
  const treffer = /^(\d{4})/.exec(String(stand || ''));
  return treffer ? Number(treffer[1]) : heute.getFullYear();
};

/**
 * Verlauf und Rangliste je Bereich: Feld der Antwort, Überschrift und
 * Kennung der Test-IDs. Welche es gibt, entscheidet der Server – hier steht
 * nur, wie ein geliefertes Feld heißt.
 */
export const VERLAEUFE = [
  { feld: 'umsatz_12_monate', titel: 'Umsatz netto, letzte 12 Monate', kennung: 'umsatz' },
  { feld: 'auftragseingang_12_monate', titel: 'Auftragseingang netto, letzte 12 Monate', kennung: 'auftragseingang' },
  { feld: 'bestellvolumen_12_monate', titel: 'Bestellvolumen netto, letzte 12 Monate', kennung: 'bestellvolumen' },
];

export const RANGLISTEN = [
  {
    feld: 'top_kunden',
    titel: (jahr) => `Top 5 Kunden ${jahr}`,
    untertitel: 'nach Umsatz, netto',
    leer: 'Noch kein Umsatz in diesem Jahr.',
    testid: 'dashboard-top-kunden',
  },
  {
    feld: 'top_kunden_auftrag',
    titel: (jahr) => `Top 5 Kunden ${jahr}`,
    untertitel: 'nach Auftragseingang, netto',
    leer: 'Noch kein Auftrag in diesem Jahr.',
    testid: 'dashboard-top-kunden-auftrag',
  },
  {
    feld: 'top_lieferanten',
    titel: (jahr) => `Top 5 Lieferanten ${jahr}`,
    untertitel: 'nach Bestellvolumen, netto',
    leer: 'Noch keine Bestellung in diesem Jahr.',
    testid: 'dashboard-top-lieferanten',
  },
];

/**
 * Ein Bereich des Dashboards: oben die Kennzahlen, darunter die
 * Aufgabenleiste, dann Verlauf und Rangliste (seit 2026-12-03 in dieser
 * Reihenfolge). Jeder Abschnitt erscheint nur, wenn der Server ihn liefert –
 * ein fehlendes Feld heißt fehlendes Recht, nicht „leer".
 */
const BereichAnsicht = ({ name, daten, reiter, onWaehle }) => {
  const zuErledigen = liste(daten.zu_erledigen);
  const kennzahlen = liste(daten.kennzahlen);
  const aufgaben = liste(daten.aufgaben_je_bereich);
  const opAlter = liste(daten.op_alter);
  const verlaeufe = VERLAEUFE.filter((v) => liste(daten[v.feld]));
  const ranglisten = RANGLISTEN.filter((r) => liste(daten[r.feld]));
  const jahr = jahrAus(daten.stand);
  // Verlauf (breit) und Rangliste (schmal) nebeneinander; gibt es nur eine
  // Sorte, nimmt sie die ganze Breite.
  const nebeneinander = verlaeufe.length > 0 && ranglisten.length > 0;

  return (
    <div className="space-y-5" data-testid={`dashboard-bereich-${name}`}>
      {kennzahlen && kennzahlen.length > 0 && <Kennzahlen kennzahlen={kennzahlen} />}
      {aufgaben && <AufgabenUeberblick eintraege={aufgaben} reiter={reiter} onWaehle={onWaehle} />}
      {/* Der Überblick zeigt seine Aufgaben je Bereich, keine eigene Leiste. */}
      {zuErledigen && !aufgaben && <ZuErledigen eintraege={zuErledigen} />}
      {(verlaeufe.length > 0 || ranglisten.length > 0) && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
          {verlaeufe.map((v) => (
            <div key={v.feld} className={nebeneinander ? 'lg:col-span-2' : 'lg:col-span-3'}>
              <Verlauf titel={v.titel} monate={daten[v.feld]} kennung={v.kennung} />
            </div>
          ))}
          {ranglisten.map((r) => (
            <div key={r.feld} className={nebeneinander ? '' : 'lg:col-span-3'}>
              <Rangliste
                titel={r.titel(jahr)}
                untertitel={r.untertitel}
                eintraege={daten[r.feld]}
                leer={r.leer}
                testid={r.testid}
              />
            </div>
          ))}
        </div>
      )}
      {opAlter && <OpAlter gruppen={opAlter} />}
    </div>
  );
};

export default BereichAnsicht;
