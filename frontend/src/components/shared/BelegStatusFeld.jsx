import React from 'react';
import { statusKlasse, statusLabel, vorgangKlasse, vorgangLabel } from './belegStatus';
import { FORM } from './StatusBadge';

/** „Versendet" -> „versendet", „In Prüfung" -> „in Prüfung": nur der erste Buchstabe. */
const klein = (wort) => (wort ? wort.charAt(0).toLowerCase() + wort.slice(1) : '');

/**
 * Statusfeld eines Belegs mit Vorgangsstand (seit 2026-10-13).
 *
 * Die Datei heißt bewusst nicht `BelegStatus.jsx`: unter Windows (Dateisystem
 * ohne Groß-/Kleinschreibung) löste `import './BelegStatus'` zuerst
 * `belegStatus.js` auf, weil `.js` vor `.jsx` probiert wird.
 *
 * **Die Pille ist der Vorgangsstand**, damit alle Belege eines Projekts
 * dasselbe Wort in derselben Farbe tragen. Der Belegstatus steht klein
 * darunter als „<Belegart> <status>" („Angebot versendet") - auch wenn er
 * dasselbe Wort trägt: dann sieht man, dass der Beleg selbst so weit ist.
 *
 * Ohne Vorgangsstand (kein Projekt, kein Recht) zeigt die Pille den
 * Belegstatus wie `StatusBadge`, ohne Zeile darunter. Ohne beides: nichts.
 *
 * @param {string} status   Belegstatus aus der Datenbank
 * @param {string} stufe    Vorgangsstand aus `useVorgaenge` (optional)
 * @param {string} belegart „Angebot", „AB" … für die Zeile darunter
 * @param {string} projekt  Projektnummer, nur für den Tooltip
 * @param {string} form     'liste' | 'detail'
 * @param {string} testId   `data-testid` der Pille; sonst `vorgang-badge`
 *                          (zeigt den Vorgang) bzw. `status-badge`
 */
export function BelegStatus({
  status, stufe, belegart = '', projekt, form = 'liste', className = '', testId,
}) {
  if (!stufe && !status) return null;
  const formKlasse = FORM[form] || FORM.liste;

  if (!stufe) {
    return (
      <span className={`${formKlasse} ${statusKlasse(status)} ${className}`}
            data-testid={testId || 'status-badge'}>
        {statusLabel(status)}
      </span>
    );
  }

  const zeile = status ? `${belegart} ${klein(statusLabel(status))}`.trim() : '';
  const titel = `Stand des ganzen Vorgangs${projekt ? ` (Projekt ${projekt})` : ''}`
    + (zeile ? `; dieser Beleg: ${belegart} ${statusLabel(status)}`.replace(':  ', ': ') : '');
  return (
    <>
      <span className={`${formKlasse} ${vorgangKlasse(stufe)} ${className}`}
            title={titel}
            data-testid={testId || 'vorgang-badge'}>
        {vorgangLabel(stufe)}
      </span>
      {zeile && (
        <div className="text-[11px] text-gray-500 mt-0.5 whitespace-nowrap" data-testid="belegstatus-zeile">
          {zeile}
        </div>
      )}
    </>
  );
}

export default BelegStatus;
