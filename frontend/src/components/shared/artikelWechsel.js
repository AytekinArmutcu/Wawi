// Der Artikel folgt der Spezifikation (seit 2026-11-12): ändert ein Speichern
// Maße, Material, Druck oder Template-Werte einer Position, verknüpft der
// Server sie mit dem passenden Artikel oder legt einen neuen an – am Angebot
// (CLAUDE.md §5.1b) wie an der Bestellung (§5.5d). Beide Detailseiten sagen
// das im Erfolgs-Toast.
//
// Verglichen wird über die Positions-`id`, der Stand vor dem Speichern gegen
// die Antwort des Servers. Eine neue Position (ohne Vorgänger) meldet nichts.

/**
 * Meldungen für alle Positionen, deren Artikelnummer sich beim Speichern
 * geändert hat.
 *
 * @param {Array} vorher Positionen vor dem Speichern (gespeicherter Stand)
 * @param {Array} nachher Positionen aus der Antwort des Servers
 * @returns {string[]} je Position „Position N: Spezifikation geändert – Artikel jetzt 1234567."
 */
export function artikelWechsel(vorher, nachher) {
  const alt = new Map();
  (Array.isArray(vorher) ? vorher : []).forEach((p) => {
    if (p && p.id) alt.set(p.id, p);
  });
  const meldungen = [];
  (Array.isArray(nachher) ? nachher : []).forEach((p) => {
    if (!p || !p.id || !alt.has(p.id)) return;
    const neu = p.variant_number;
    if (!neu || neu === alt.get(p.id).variant_number) return;
    meldungen.push(`Position ${p.position_number}: Spezifikation geändert – Artikel jetzt ${neu}.`);
  });
  return meldungen;
}

// Ab diesen Status liegt die Bestellung beim Lieferanten (CLAUDE.md §5.5d).
const BESTELLT = ['ordered', 'delivered', 'completed'];

/**
 * Wie `artikelWechsel`, für die Bestellung: liegt sie schon beim Lieferanten,
 * kommt die Bitte dazu, sie erneut zu senden – er ordnet über die
 * Artikelnummer auf dem Bestell-PDF zu.
 *
 * @param {Array} vorher Positionen vor dem Speichern (gespeicherter Stand)
 * @param {Array} nachher Positionen aus der Antwort des Servers
 * @param {string} status Status der Bestellung nach dem Speichern
 * @returns {string[]}
 */
export function artikelWechselBestellung(vorher, nachher, status) {
  const meldungen = artikelWechsel(vorher, nachher);
  if (meldungen.length && BESTELLT.includes(status)) {
    meldungen.push('Bitte die Bestellung erneut an den Lieferanten senden.');
  }
  return meldungen;
}
