import React from 'react';
import { formatAnzahl } from './format';
import { titelFuer } from './useDashboard';
import Leiste, { LeistenFeld } from './Leiste';

const aufgabenText = (anzahl) => (anzahl === 1 ? '1 Aufgabe' : `${formatAnzahl(anzahl)} Aufgaben`);

/**
 * Im Überblick statt eigener Aufgaben: je Bereich mit offenen Aufgaben ein
 * Feld der Leiste. Ein Klick wechselt in diesen Reiter; einen Bereich ohne
 * Reiter (nicht erlaubt) gibt es nur als Text.
 */
const AufgabenUeberblick = ({ eintraege, reiter, onWaehle }) => (
  <Leiste testid="dashboard-aufgaben-je-bereich">
    {eintraege.filter((e) => Number(e.anzahl) > 0).map((e) => {
      const anzahl = Number(e.anzahl);
      const titel = titelFuer(e.bereich);
      return (
        <LeistenFeld
          key={e.bereich}
          anzahl={anzahl}
          titel={titel}
          tipp={`${titel}: ${aufgabenText(anzahl)}`}
          onClick={reiter.includes(e.bereich) ? () => onWaehle(e.bereich) : undefined}
          testid={`dashboard-aufgaben-${e.bereich}`}
        />
      );
    })}
  </Leiste>
);

export default AufgabenUeberblick;
