import { useCallback, useEffect, useRef, useState } from 'react';
import { getDefaultCreatorFilters } from './CreatorFilter';

/**
 * Ersteller-Filter der Belegübersichten, gemerkt je Benutzer (seit 2026-11-11).
 *
 * Eine **gemeinsame** Auswahl für Verkaufsanfragen, Angebote,
 * Auftragsbestätigungen, Einkaufsanfragen und Bestellungen. Vorher setzte jede
 * Liste den Filter bei jedem Öffnen auf „nur meine“ zurück.
 *
 * - Gespeichert im `localStorage` unter `wawi.erstellerFilter.<userId>`, als
 *   JSON-Array von User-IDs. `[]` heißt „Alle Ersteller“ und wird als solches
 *   gemerkt.
 * - Kein Eintrag oder ein unlesbarer (kein JSON, kein Array von Texten): die
 *   Vorgabe wie bisher, nur die eigenen Vorgänge (`getDefaultCreatorFilters`).
 * - Ohne Speicher (privates Fenster, gesperrt) funktioniert die Seite weiter,
 *   nur ohne Gedächtnis.
 * - Mit `users` (aus `GET /users/lookup`): ist die Liste geladen und nicht leer,
 *   fallen gemerkte IDs heraus, die es nicht mehr gibt (gelöschter Zugang).
 *   Bleibt nichts übrig, gilt „Alle Ersteller“ – sonst filterte eine tote ID
 *   die Liste dauerhaft leer.
 *
 * Rückgabe wie `useState`: `[creatorFilters, setCreatorFilters]`.
 */

const PRAEFIX = 'wawi.erstellerFilter.';

/** Die eigene User-ID, wie in `getDefaultCreatorFilters` aus `localStorage.user`. */
const eigeneId = () => {
  try {
    const u = JSON.parse(localStorage.getItem('user') || '{}');
    return u?.id || null;
  } catch {
    return null; // kein lesbarer Benutzer – dann gibt es nichts zu merken
  }
};

/** Speicherschlüssel je Benutzer; `null` ohne angemeldeten Benutzer. */
export const erstellerFilterSchluessel = (userId = eigeneId()) =>
  (userId ? `${PRAEFIX}${userId}` : null);

const istIdListe = (wert) => Array.isArray(wert) && wert.every((id) => typeof id === 'string');

/** Die gemerkte Auswahl, oder `null` (kein oder unlesbarer Eintrag). */
export const leseErstellerFilter = () => {
  const schluessel = erstellerFilterSchluessel();
  if (!schluessel) return null;
  try {
    const roh = localStorage.getItem(schluessel);
    if (roh == null) return null;
    const wert = JSON.parse(roh);
    return istIdListe(wert) ? wert : null;
  } catch {
    return null; // kein Speicher oder kein JSON: Vorgabe statt Fehler
  }
};

const merkeErstellerFilter = (auswahl) => {
  const schluessel = erstellerFilterSchluessel();
  if (!schluessel) return;
  try {
    localStorage.setItem(schluessel, JSON.stringify(auswahl));
  } catch {
    // Speicher voll oder gesperrt: die Auswahl gilt dann nur bis zum Neuladen
  }
};

/** Entfernt IDs, die nicht in `users` stehen. Gibt dasselbe Array zurück, wenn nichts fehlt. */
export const bereinigeErstellerFilter = (auswahl, users) => {
  if (!Array.isArray(users) || users.length === 0) return auswahl;
  const bekannt = new Set(users.map((u) => u?.id).filter(Boolean));
  const rein = (auswahl || []).filter((id) => bekannt.has(id));
  return rein.length === (auswahl || []).length ? auswahl : rein;
};

export const useCreatorFilters = (users) => {
  const [creatorFilters, setState] = useState(
    () => leseErstellerFilter() ?? getDefaultCreatorFilters(),
  );
  const aktuell = useRef(creatorFilters);
  aktuell.current = creatorFilters;

  const setCreatorFilters = useCallback((naechste) => {
    const wert = typeof naechste === 'function' ? naechste(aktuell.current) : naechste;
    const auswahl = Array.isArray(wert) ? wert : [];
    aktuell.current = auswahl;
    merkeErstellerFilter(auswahl);
    setState(auswahl);
  }, []);

  // Abhängig von den IDs als Text, nicht vom Array: die Seiten bauen `users`
  // nicht je Rendern neu, aber ein Aufrufer mit `users || []` täte es, und der
  // Effekt liefe dann ohne Ende.
  const bekannteIds = Array.isArray(users) ? users.map((u) => u?.id || '').join('\u0000') : '';
  useEffect(() => {
    if (!bekannteIds) return;
    const liste = bekannteIds.split('\u0000').map((id) => ({ id }));
    const rein = bereinigeErstellerFilter(aktuell.current, liste);
    if (rein !== aktuell.current) setCreatorFilters(rein);
  }, [bekannteIds, setCreatorFilters]);

  return [creatorFilters, setCreatorFilters];
};

export default useCreatorFilters;
