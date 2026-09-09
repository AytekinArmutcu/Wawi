import React from 'react';

/**
 * Jahresfilter für eine Belegübersicht (AUDIT.md #41).
 *
 * Die Übersichten laden bis zu 2.000 Belege und filtern den Rest im Browser.
 * Bei rund 1.000 Belegen im Jahr reicht das ein paar Jahre — danach fehlen
 * die ältesten, und **die Suche im Browser findet sie nicht**, weil sie gar
 * nicht geladen sind. Dieser Filter geht deshalb an den Server: er schränkt
 * die Abfrage auf ein Jahr ein, und darin ist wieder alles da.
 *
 * Serverseitig läuft er über die **Belegnummer** (`ANG-2026-00001`), nicht
 * über ein Datum — `created_at` liegt je nach Erzeuger als Zeichenkette oder
 * als Date vor (CLAUDE.md §5.5a), ein Datumsvergleich wäre unzuverlässig.
 *
 * Die Jahresliste ist bewusst **nicht** aus den geladenen Belegen abgeleitet:
 * genau die fehlenden Jahre stünden dann nicht zur Wahl.
 */

/** Wie viele Jahre zurück zur Auswahl stehen. */
const JAHRE_ZURUECK = 8;

export const jahresAuswahl = (bis = new Date().getFullYear()) =>
  Array.from({ length: JAHRE_ZURUECK }, (_, i) => bis - i);

const JahrFilter = ({ jahr, onChange, label = 'Jahr', className = '' }) => (
  <div className={`flex items-center gap-2 ${className}`}>
    <label className="text-sm text-gray-600 whitespace-nowrap">{label}</label>
    <select
      className="form-select text-sm"
      value={jahr || ''}
      onChange={(e) => onChange(e.target.value ? Number(e.target.value) : 0)}
      data-testid="jahr-filter"
      title="Ältere Belege sind nur geladen, wenn ihr Jahr ausgewählt ist"
    >
      <option value="">Alle (neueste zuerst)</option>
      {jahresAuswahl().map((j) => (
        <option key={j} value={j}>{j}</option>
      ))}
    </select>
  </div>
);

export default JahrFilter;
