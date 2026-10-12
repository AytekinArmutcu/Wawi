import React from 'react';
import { statusKlasse, statusLabel } from './belegStatus';

export const FORM = {
  // In Tabellen und Listen.
  liste: 'inline-block px-2 py-1 text-xs rounded whitespace-nowrap',
  // Im Statusfeld der Detailseiten.
  detail: 'inline-block px-3 py-1 mt-1 rounded-full text-sm font-medium',
};

/**
 * Der Status eines Belegs - Wort und Farbe aus `belegStatus.js`.
 *
 * Für Belege mit Vorgangsstand (Anfragen, Angebot, AB, Bestellung) gibt es
 * `BelegStatus.jsx`; dieses Badge bleibt für alles ohne Vorgang daneben
 * (Rechnungen, Suche, Kundenverlauf, Produkthistorie).
 */
export function StatusBadge({ status, form = 'liste', className = '', ...rest }) {
  return (
    <span className={`${FORM[form] || FORM.liste} ${statusKlasse(status)} ${className}`} {...rest}>
      {statusLabel(status)}
    </span>
  );
}

export default StatusBadge;
