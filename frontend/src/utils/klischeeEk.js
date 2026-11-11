/**
 * Klischee-Einkauf an der Bestellung (seit 2026-11-11, CLAUDE.md §5.4).
 *
 * Das Angebot führt in `cliche_costs` den Kundenbetrag. Beim Anlegen der
 * Bestellung übernimmt der Server den Einkauf des Lieferanten
 * (`utils/pricing.klischee_fuer_bestellung`); ist der nicht bekannt, bleibt
 * der Betrag leer und die Position trägt `cliche_ek_pruefen`.
 */

/** Wie viele Positionen den Hinweis „Klischee EK prüfen“ tragen. */
export const klischeeEkOffen = (items) =>
  (items || []).filter((it) => it && it.cliche_ek_pruefen).length;

/**
 * Die Position nach einer Änderung am Klischeefeld: wer einen Betrag
 * einträgt (auch 0 oder leer), hat den Einkauf geprüft. Ohne Kennzeichen
 * bleibt die Position, wie sie ist.
 */
export const klischeeGeprueft = (item) =>
  (item && item.cliche_ek_pruefen ? { ...item, cliche_ek_pruefen: false } : item);

/**
 * Zusatz zur Erfolgsmeldung von „Bestellung erzeugen“ (Antwortfeld
 * `cliche_ek_offen` von `convert-to-purchase-order`); leer ohne Fund.
 */
export const klischeeEkMeldung = (antwort) => {
  const anzahl = (antwort?.cliche_ek_offen || []).length;
  if (!anzahl) return '';
  return `Klischee-Einkauf prüfen: bei ${anzahl} Position(en) ist der Einkaufsbetrag `
    + 'nicht bekannt. Bitte in der Bestellung eintragen.';
};

/** Zusatzzeile der Rückfrage vor „Bestellt“; leer ohne offene Positionen. */
export const klischeeEkRueckfrage = (items) => {
  const anzahl = klischeeEkOffen(items);
  if (!anzahl) return '';
  return `Bei ${anzahl} Position(en) ist der Klischee-Einkauf nicht geprüft.`;
};
