import React from 'react';
import { angemeldeterNutzer } from '../../utils/sessionUser';
import { useMitarbeiterAuswahl } from './useMitarbeiterAuswahl';

/**
 * Verkäufer eines Angebots (seit 2026-11-26, CLAUDE.md §5.11): eine Nutzer-ID
 * (`seller_id`), nicht der Anleger. Der Name kommt vom Server (`seller_name`).
 *
 * Die Auswahl zeigt die aktiven Mitarbeiter aus der schlanken Liste
 * `GET /users/lookup` (`shared/useMitarbeiterAuswahl`) – demselben Weg, über
 * den die Belegübersichten ihre Kürzel laden, und für jeden Angemeldeten.
 * Bis 2026-11-26 kam sie aus `GET /users` (nur Admins): ein Mitarbeiter sah
 * nur den bisherigen Verkäufer und sich selbst.
 */

const nutzerName = (u) => {
  const name = `${u?.first_name || ''} ${u?.last_name || ''}`.trim();
  return name || u?.email || u?.id || '';
};

/** Die Mitarbeiter der schlanken Liste (aktive und deaktivierte). */
export const useMitarbeiter = (apiClient, toast) => useMitarbeiterAuswahl(apiClient, toast).mitarbeiter;

/**
 * Auswahl: aktive, nicht gelöschte Mitarbeiter, dazu immer der bisherige
 * Verkäufer (auch wenn er nicht mehr aktiv ist – sonst verschwände der Wert)
 * und der angemeldete Nutzer.
 */
export const verkaeuferOptionen = (users, value, name, ich = angemeldeterNutzer()) => {
  const optionen = (users || [])
    .filter((u) => u.is_active !== false && !u.geloescht_am)
    .map((u) => ({ id: u.id, label: nutzerName(u) }));
  const hinzu = (id, label) => {
    if (id && !optionen.some((o) => o.id === id)) optionen.push({ id, label: label || id });
  };
  // Erst ich: ohne Mitarbeiterliste ist der vorbelegte Wert meist meine ID.
  if (ich?.id) hinzu(ich.id, nutzerName(ich));
  hinzu(value, name || nutzerName((users || []).find((u) => u.id === value)));
  return optionen.sort((a, b) => a.label.localeCompare(b.label, 'de'));
};

export default function VerkaeuferFeld({ value, name, users, editing, onChange, testId }) {
  if (!editing) {
    return (
      <div>
        <p className="text-sm text-gray-600">Verkäufer</p>
        <p className="font-medium mt-1" data-testid={testId}>{name || '–'}</p>
      </div>
    );
  }
  return (
    <div>
      <label className="text-sm text-gray-600">Verkäufer</label>
      <select className="form-input w-full mt-1" value={value || ''}
        onChange={(e) => onChange(e.target.value)} data-testid={testId}>
        {!value && <option value="">– bitte wählen –</option>}
        {verkaeuferOptionen(users, value, name).map((o) => (
          <option key={o.id} value={o.id}>{o.label}</option>
        ))}
      </select>
    </div>
  );
}
