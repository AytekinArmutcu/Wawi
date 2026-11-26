/**
 * Ware mehrerer Kunden in einer Fracht (seit 2026-11-26, CLAUDE.md §5.1c).
 *
 * Seit jede Position einer Sammelbestellung ihren eigenen Kunden trägt, kann
 * eine Fracht Ware verschiedener Kunden enthalten. Entscheidung des
 * Betreibers: **eine Warnung, keine Sperre** – Lieferschein und Rechnung gehen
 * an den Kunden der Fracht. Der Server speichert dieselbe Liste an der Fracht
 * (`mixed_customers`).
 */

const kundeVon = (p) => ({ id: p?.customer_id || null, name: p?.customer_name || '' });

/** Die verschiedenen Kunden der Positionen und der Fracht, als Namen sortiert. */
export const kundenDerFracht = (positionen, frachtKunde) => {
  const je = new Map();
  [...(positionen || []).map(kundeVon), frachtKunde ? kundeVon(frachtKunde) : null]
    .filter((k) => k && (k.id || k.name))
    .forEach((k) => {
      const schluessel = k.id || `name:${k.name}`;
      if (!je.has(schluessel) || (!je.get(schluessel) && k.name)) je.set(schluessel, k.name);
    });
  return [...je.entries()].map(([id, name]) => name || id).sort((a, b) => a.localeCompare(b, 'de'));
};

/**
 * Die Rückfrage vor dem Anmelden, oder `null`, wenn die Fracht nur einen
 * Kunden hat.
 */
export const gemischteFrachtFrage = (positionen, frachtKunde) => {
  const namen = kundenDerFracht(positionen, frachtKunde);
  if (namen.length <= 1) return null;
  const empfaenger = frachtKunde?.customer_name || frachtKunde?.customer_id || '–';
  return `Diese Fracht enthält Ware von mehreren Kunden: ${namen.join(', ')}. `
    + `Lieferschein und Rechnung gehen an ${empfaenger}. Trotzdem anmelden?`;
};

/** Das Kennzeichen an einer gespeicherten Fracht: die Namen, oder leer. */
export const gemischteKundenDerFracht = (fracht) => (
  Array.isArray(fracht?.mixed_customers) ? fracht.mixed_customers.filter(Boolean) : []
);
