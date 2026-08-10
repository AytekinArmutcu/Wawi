/**
 * Klischeekosten mit Farb-Multiplikator.
 *
 * Klischees (Druckplatten) fallen je Farbe an: der am Beleg erfasste
 * `cliche_costs` ist der Grundbetrag je Platte, multipliziert wird mit dem
 * Faktor der Farbanzahl-Option aus Einstellungen → Produkt.
 *
 * Spiegelbild von `backend/utils/pricing.py`
 * (`resolve_cliche_multiplier`, `calculate_item_cliche`, `sum_cliche`)
 * — bei Änderungen beide Seiten anfassen (CLAUDE.md §7).
 */

/**
 * Faktor zu einer Farbanzahl.
 * @param colorCount Wert des Feldes `color_count` einer Position
 * @param options    `color_count_options` aus /product-settings
 * Ohne Treffer oder ohne gepflegten Wert: 1.
 */
export function resolveClicheMultiplier(colorCount, options) {
  if (colorCount === null || colorCount === undefined || colorCount === '') return 1;
  const opt = (options || []).find((o) => String(o.value) === String(colorCount));
  const factor = parseInt(opt?.cliche_multiplier, 10);
  return Number.isFinite(factor) && factor >= 1 ? factor : 1;
}

/** Effektive Klischeekosten einer Position (Grundbetrag × Faktor). */
export function calcItemCliche(item, options) {
  if (!item || item.approved === false) return 0;
  const base = parseFloat(item.cliche_costs) || 0;
  if (!base) return 0;
  return Math.round(base * resolveClicheMultiplier(item.color_count, options) * 100) / 100;
}

/** Effektive Klischeekosten aller Positionen. */
export function sumCliche(items, options) {
  return Math.round(
    (items || []).reduce((sum, it) => sum + calcItemCliche(it, options), 0) * 100,
  ) / 100;
}
