import React from 'react';
import { statusKlasse, statusLabel, vorgangLabel, vorgangPunkt } from './belegStatus';

const FORM = {
  // In Tabellen und Listen.
  liste: 'inline-block px-2 py-1 text-xs rounded whitespace-nowrap',
  // Im Statusfeld der Detailseiten.
  detail: 'inline-block px-3 py-1 mt-1 rounded-full text-sm font-medium',
};

/** Der Status eines Belegs - Wort und Farbe aus `belegStatus.js`. */
export function StatusBadge({ status, form = 'liste', className = '', ...rest }) {
  return (
    <span className={`${FORM[form] || FORM.liste} ${statusKlasse(status)} ${className}`} {...rest}>
      {statusLabel(status)}
    </span>
  );
}

/**
 * Wie weit der ganze Vorgang ist (`GET /vorgaenge`), neben dem Belegstatus.
 *
 * Bewusst anders geformt als das Status-Badge - Punkt und Text statt einer
 * Pille: es ist eine Zusatzangabe über den Vorgang, nicht der Status dieses
 * Belegs. Ohne Stand (kein Projekt, keine Rechte) zeigt es nichts.
 */
export function VorgangBadge({ stufe, className = '' }) {
  if (!stufe) return null;
  return (
    <span className={`inline-flex items-center gap-1 text-xs text-gray-600 whitespace-nowrap ${className}`}
          title="Stand des ganzen Vorgangs über alle Belege dieses Projekts"
          data-testid="vorgang-badge">
      <span className={`inline-block h-2 w-2 rounded-full ${vorgangPunkt(stufe)}`} aria-hidden="true" />
      Vorgang: {vorgangLabel(stufe)}
    </span>
  );
}

export default StatusBadge;
