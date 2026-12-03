/**
 * Was das Dashboard im Browser merkt: gewählter Reiter und „Nur meine | Alle"
 * im Verkauf. Die eine Stelle dafür – das Dashboard (`useDashboard`) und die
 * Glocke im Kopf (`useAufgabenGlocke`) lesen und schreiben nur hierüber.
 *
 * Ein kaputter oder gesperrter Speicher ist kein Fehler: dann gilt die
 * Vorgabe („Nur meine", erster Reiter).
 */

export const SPEICHER_REITER = 'wawi.dashboard.reiter';
export const SPEICHER_NUR_MEINE = 'wawi.dashboard.nurMeine';

/** Ereignis am `window`: die Aufgaben der Glocke sofort neu laden. */
export const AUFGABEN_NEU = 'wawi:aufgaben-neu';

export const lesen = (schluessel) => {
  try {
    return window.localStorage.getItem(schluessel);
  } catch {
    return null; // Speicher gesperrt: Vorgabe statt Fehler
  }
};

export const merken = (schluessel, wert) => {
  try {
    window.localStorage.setItem(schluessel, wert);
  } catch {
    // Speicher voll oder gesperrt: die Wahl gilt dann bis zum Neuladen
  }
};

/** „Nur meine" ist die Vorgabe; nur ein gemerktes `false` schaltet auf „Alle". */
export const startNurMeine = () => lesen(SPEICHER_NUR_MEINE) !== 'false';

export const merkeNurMeine = (wert) => merken(SPEICHER_NUR_MEINE, wert ? 'true' : 'false');

/** Sagt der Glocke, dass sich ihre Zahlen geändert haben können. */
export const meldeAufgabenNeu = () => {
  if (typeof window === 'undefined' || typeof window.dispatchEvent !== 'function') return;
  window.dispatchEvent(new window.Event(AUFGABEN_NEU));
};
