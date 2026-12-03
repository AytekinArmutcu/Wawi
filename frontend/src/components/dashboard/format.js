/**
 * Zahlen des Dashboards in deutscher Schreibweise.
 *
 * Der Server liefert Rohwerte samt Einheit (`eur`, `stueck`, `prozent`,
 * `anzahl`, `tage`); wie sie aussehen, entscheidet nur diese Datei. Ein fehlender
 * Wert (`null`) ist keine 0, sondern „–".
 */

export const LEER = '–';

const istZahl = (wert) => typeof wert === 'number' && Number.isFinite(wert);

const zahl = (wert, nachkomma = 0) => wert.toLocaleString('de-DE', {
  minimumFractionDigits: nachkomma,
  maximumFractionDigits: nachkomma,
});

/** „84.300 €", ab einer Million „1,02 Mio €". */
export const formatEuro = (wert) => {
  if (!istZahl(wert)) return LEER;
  if (Math.abs(wert) >= 1_000_000) return `${zahl(wert / 1_000_000, 2)} Mio €`;
  return `${zahl(Math.round(wert))} €`;
};

/** „412.000 Stk." */
export const formatStueck = (wert) => (istZahl(wert) ? `${zahl(Math.round(wert))} Stk.` : LEER);

/** „42 %", mit höchstens einer Nachkommastelle („42,5 %"). */
export const formatProzent = (wert) => {
  if (!istZahl(wert)) return LEER;
  return `${wert.toLocaleString('de-DE', { maximumFractionDigits: 1 })} %`;
};

/** Eine Anzahl: „1.204". */
export const formatAnzahl = (wert) => (istZahl(wert) ? zahl(Math.round(wert)) : LEER);

/** Eine Dauer: „2,4 Tage", „12 Tage", genau eins ist „1 Tag". */
export const formatTage = (wert) => {
  if (!istZahl(wert)) return LEER;
  const text = wert.toLocaleString('de-DE', { maximumFractionDigits: 1 });
  return `${text} ${text === '1' ? 'Tag' : 'Tage'}`;
};

// Die Einheiten des Servers (`dashboard_bereiche.EINHEITEN`); ein Test dort
// hält beide Listen aneinander.
const FORMATE = {
  eur: formatEuro,
  stueck: formatStueck,
  prozent: formatProzent,
  anzahl: formatAnzahl,
  tage: formatTage,
};

/** Wert nach Einheit; eine unbekannte Einheit zählt wie `anzahl`. */
export const formatWert = (wert, einheit) => (FORMATE[einheit] || formatAnzahl)(wert);

/**
 * Veränderung zum Vorjahr in Prozent, oder `null`, wenn sie sich nicht
 * sinnvoll angeben lässt (Vorjahr 0 oder fehlend, Wert fehlend).
 */
export const veraenderungProzent = (wert, vorjahr) => {
  if (!istZahl(wert) || !istZahl(vorjahr) || vorjahr === 0) return null;
  return ((wert - vorjahr) / Math.abs(vorjahr)) * 100;
};

/**
 * Was unter einer Kennzahl zum Vorjahr steht.
 *
 * - `vorjahr` fehlt oder ist `null` (Kennzahl ohne Vergleich): nichts (`null`).
 * - Veränderung berechenbar: `{ text: '+12 % zum Vorjahr', richtung: 'plus' }`.
 * - Vorjahr 0: `{ text: 'Vorjahr: –', richtung: 'keine' }`.
 */
export const vorjahrVergleich = (wert, vorjahr, einheit) => {
  if (vorjahr === undefined || vorjahr === null) return null;
  const prozent = veraenderungProzent(wert, vorjahr);
  if (prozent === null) {
    // Nur ohne Vorjahreswert der Strich; fehlt der aktuelle Wert, steht der
    // Vorjahreswert selbst da, statt etwas Falsches zu behaupten.
    const text = istZahl(vorjahr) && vorjahr !== 0 ? formatWert(vorjahr, einheit) : LEER;
    return { text: `Vorjahr: ${text}`, richtung: 'keine' };
  }
  const gerundet = Math.round(prozent);
  if (gerundet === 0) return { text: '±0 % zum Vorjahr', richtung: 'gleich' };
  const vorzeichen = gerundet > 0 ? '+' : '−';
  return {
    text: `${vorzeichen}${zahl(Math.abs(gerundet))} % zum Vorjahr`,
    richtung: gerundet > 0 ? 'plus' : 'minus',
  };
};

const MONATE = ['Jan', 'Feb', 'Mär', 'Apr', 'Mai', 'Jun', 'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Dez'];

/** „2026-03" → „Mär"; Unlesbares bleibt, wie es ist. */
export const monatKurz = (monat) => {
  const treffer = /^\d{4}-(\d{2})/.exec(String(monat || ''));
  const index = treffer ? Number(treffer[1]) - 1 : -1;
  return MONATE[index] || String(monat || '');
};

/** Betrag in Tausend Euro für Balkenbeschriftungen: 84.300 → „84", 500 → „0,5". */
export const formatTausend = (wert) => {
  if (!istZahl(wert)) return LEER;
  const tsd = wert / 1000;
  return Math.abs(tsd) < 10 && tsd !== 0 ? zahl(tsd, 1) : zahl(Math.round(tsd));
};

/** „2026-12" für ein Datum, in Ortszeit. */
export const monatSchluessel = (datum = new Date()) =>
  `${datum.getFullYear()}-${String(datum.getMonth() + 1).padStart(2, '0')}`;
