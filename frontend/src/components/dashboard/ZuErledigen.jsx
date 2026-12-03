import React from 'react';
import { formatEuro } from './format';
import { iconFuer, zielFuer } from './ziele';
import Leiste, { LeistenFeld } from './Leiste';

/** Was beim Überfahren steht: der Hinweis der Aufgabe und ihr Betrag. */
export const tippFuer = (eintrag) => {
  const mitBetrag = eintrag.betrag !== null && eintrag.betrag !== undefined;
  const teile = [eintrag.hinweis, mitBetrag ? formatEuro(eintrag.betrag) : null].filter(Boolean);
  return teile.length ? teile.join(' · ') : undefined;
};

/**
 * „Zu erledigen" als Leiste (seit 2026-12-03, vorher eine Liste mit einer
 * Zeile je Aufgabe): nur Aufgaben mit einer Anzahl über 0, jede führt auf
 * ihre Liste. Erledigte Punkte stehen nicht mehr da.
 */
const ZuErledigen = ({ eintraege }) => (
  <Leiste testid="dashboard-zu-erledigen">
    {eintraege.filter((e) => Number(e.anzahl) > 0).map((eintrag) => (
      <LeistenFeld
        key={eintrag.schluessel}
        anzahl={Number(eintrag.anzahl)}
        titel={eintrag.titel}
        tipp={tippFuer(eintrag)}
        ziel={zielFuer(eintrag.schluessel)}
        icon={iconFuer(eintrag.schluessel)}
        testid={`dashboard-todo-${eintrag.schluessel}`}
      />
    ))}
  </Leiste>
);

export default ZuErledigen;
