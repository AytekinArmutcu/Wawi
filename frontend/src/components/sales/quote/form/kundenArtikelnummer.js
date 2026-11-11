/**
 * Kunden-Artikelnummern beim Duplizieren (CLAUDE.md §5.15, seit 2026-11-11).
 *
 * Der Server merkt sich die Nummer je Kunde und Artikel. Eine aus der Vorlage
 * übernommene Nummer gehört dem Kunden der Vorlage; wechselt der Kunde, würde
 * sie sonst für den neuen gemerkt. Deshalb trägt jede übernommene Position den
 * Wert der Vorlage in `VORLAGE_FELD` mit, und beim Kundenwechsel verschwinden
 * genau die Nummern, die noch so dastehen. Eine nach dem Laden geänderte oder
 * neu eingetippte Nummer bleibt.
 */

export const VORLAGE_FELD = '_vorlage_kunden_artikelnummer';

/** Merkt sich an einer aus der Vorlage übernommenen Position ihre Nummer. */
export const mitVorlagenNummer = (position) => ({
  ...position,
  [VORLAGE_FELD]: position.customer_article_number || null,
});

/**
 * Positionen nach einem Kundenwechsel: übernommene, unveränderte Nummern
 * geleert, das Kennzeichen entfernt. Positionen ohne Kennzeichen bleiben
 * unverändert (dieselben Objekte).
 */
export const ohneVorlagenNummern = (positionen) => positionen.map((pos) => {
  if (!(VORLAGE_FELD in pos)) return pos;
  const { [VORLAGE_FELD]: vorlage, ...rest } = pos;
  const unveraendert = vorlage && (pos.customer_article_number || '') === vorlage;
  return unveraendert ? { ...rest, customer_article_number: '' } : rest;
});
