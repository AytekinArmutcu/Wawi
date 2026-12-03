import React from 'react';
import ZuErledigen from './ZuErledigen';
import Kennzahlen from './Kennzahlen';
import UmsatzVerlauf from './UmsatzVerlauf';
import TopKunden from './TopKunden';
import OpAlter from './OpAlter';
import AufgabenUeberblick from './AufgabenUeberblick';

const liste = (wert) => (Array.isArray(wert) ? wert : null);

/** Jahr der Top-Kunden: aus dem Stand des Servers, sonst das laufende. */
export const jahrAus = (stand, heute = new Date()) => {
  const treffer = /^(\d{4})/.exec(String(stand || ''));
  return treffer ? Number(treffer[1]) : heute.getFullYear();
};

/**
 * Ein Bereich des Dashboards. Jeder Abschnitt erscheint nur, wenn der Server
 * ihn liefert – ein fehlendes Feld heißt fehlendes Recht, nicht „leer".
 */
const BereichAnsicht = ({ name, daten, reiter, onWaehle }) => {
  const zuErledigen = liste(daten.zu_erledigen);
  const kennzahlen = liste(daten.kennzahlen);
  const umsatz = liste(daten.umsatz_12_monate);
  const topKunden = liste(daten.top_kunden);
  const aufgaben = liste(daten.aufgaben_je_bereich);
  const opAlter = liste(daten.op_alter);

  return (
    <div className="space-y-6" data-testid={`dashboard-bereich-${name}`}>
      {aufgaben && <AufgabenUeberblick eintraege={aufgaben} reiter={reiter} onWaehle={onWaehle} />}
      {/* Der Überblick zeigt seine Aufgaben je Bereich, keine eigene Liste. */}
      {zuErledigen && !aufgaben && <ZuErledigen eintraege={zuErledigen} />}
      {kennzahlen && kennzahlen.length > 0 && <Kennzahlen kennzahlen={kennzahlen} />}
      {(umsatz || topKunden) && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          {umsatz && (
            <div className={topKunden ? 'lg:col-span-2' : 'lg:col-span-3'}>
              <UmsatzVerlauf monate={umsatz} />
            </div>
          )}
          {topKunden && (
            <div className={umsatz ? '' : 'lg:col-span-3'}>
              <TopKunden kunden={topKunden} jahr={jahrAus(daten.stand)} />
            </div>
          )}
        </div>
      )}
      {opAlter && <OpAlter gruppen={opAlter} />}
    </div>
  );
};

export default BereichAnsicht;
