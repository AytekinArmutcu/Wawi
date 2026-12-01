import React from 'react';
import { belegAnzeige } from './belegStatus';
import { FORM } from './StatusBadge';

/**
 * Statusfeld eines Belegs: **eine Pille** (seit 2026-12-01).
 *
 * Die Datei heißt bewusst nicht `BelegStatus.jsx`: unter Windows (Dateisystem
 * ohne Groß-/Kleinschreibung) löste `import './BelegStatus'` zuerst
 * `belegStatus.js` auf, weil `.js` vor `.jsx` probiert wird.
 *
 * Der vorderste Beleg eines Vorgangs zeigt seinen eigenen Status, die Belege
 * davor zeigen, wohin der Vorgang weitergegangen ist („Im Angebot", „In
 * Bestellung" …). Die Regel steht allein in `belegStatus.belegAnzeige`; zeigt
 * die Pille die Stufe, nennt der Tooltip den eigenen Status des Belegs.
 *
 * @param {string} status   Belegstatus aus der Datenbank
 * @param {string} stufe    Vorgangsstand aus `useVorgaenge` (optional)
 * @param {string} belegart „Anfrage", „Einkaufsanfrage", „Angebot", „Bestellung", „AB"
 * @param {string} projekt  Projektnummer, nur für den Tooltip
 * @param {string} form     'liste' | 'detail'
 * @param {string} testId   `data-testid` der Pille; sonst `vorgang-badge`
 *                          (zeigt die Stufe) bzw. `status-badge`
 */
export function BelegStatus({
  status, stufe, belegart = '', projekt, form = 'liste', className = '', testId,
}) {
  const anzeige = belegAnzeige(belegart, status, stufe);
  if (!anzeige) return null;
  const formKlasse = FORM[form] || FORM.liste;

  let titel;
  if (anzeige.vomVorgang) {
    const eigen = status ? belegAnzeige(belegart, status, null).label : '';
    titel = `Stand des ganzen Vorgangs${projekt ? ` (Projekt ${projekt})` : ''}`
      + (eigen ? `; dieser Beleg: ${`${belegart} ${eigen}`.trim()}` : '');
  } else if (projekt) {
    titel = `Projekt ${projekt}`;
  }

  return (
    <span className={`${formKlasse} ${anzeige.klasse} ${className}`}
          title={titel}
          data-testid={testId || (anzeige.vomVorgang ? 'vorgang-badge' : 'status-badge')}>
      {anzeige.label}
    </span>
  );
}

export default BelegStatus;
