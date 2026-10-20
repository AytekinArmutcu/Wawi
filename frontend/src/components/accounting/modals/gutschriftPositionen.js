/**
 * Gutschriftspositionen aus der Rechnung (CLAUDE.md §5.6d).
 *
 * Der Dialog baut die Positionen der Rechnungskorrektur aus den Positionen
 * der Rechnung. Sie bringen mit, was das Gutschrift-PDF zeigt (Spezifikation,
 * Template-Werte, Kunden-Artikelnummer, Produkt für die Warennummer) und den
 * Verweis auf ihre Rechnungsposition, über die das PDF die Bestellmenge in der
 * AB findet.
 * Dazu je Position zwei Liefermengen: „laut Rechnung" (vorbelegt) und
 * „tatsächlich" (leer). Sind beide gefüllt, schlägt der Dialog die
 * Differenz als gutgeschriebene Menge vor – änderbar.
 */

/** Ganze Stückzahl ab 0 aus einer Eingabe – sonst `null` (auch leer). */
export const ganzeMenge = (wert) => {
  if (wert === '' || wert === null || wert === undefined) return null;
  const zahl = Number(wert);
  return Number.isInteger(zahl) && zahl >= 0 ? zahl : null;
};

/**
 * Eine Gutschriftsposition aus einer Rechnungsposition.
 *
 * `felder` ist die Feldliste der Rechnungsposition (`POSITIONSFELDER` im
 * Rechnungsformular) – eine Liste für beide, damit die Gutschrift nicht still
 * weniger trägt als die Rechnung.
 */
export const gutschriftPosition = (rechnungsposition, felder) => {
  const ziel = {};
  felder.forEach((feld) => {
    const wert = rechnungsposition?.[feld];
    if (wert !== undefined && wert !== null && wert !== '') ziel[feld] = wert;
  });
  ziel.article_name = ziel.article_name || '';
  ziel.description = ziel.description || '';
  ziel.price_per_1000 = ziel.price_per_1000 || 0;
  ziel.total_price = ziel.total_price || 0;
  // Ohne Klischee schriebe die Gutschrift weniger gut, als die Rechnung
  // gefordert hat — die Differenz bliebe als Restforderung.
  ziel.cliche_costs = ziel.cliche_costs || 0;
  ziel.invoice_item_id = rechnungsposition?.id || null;
  const menge = ganzeMenge(rechnungsposition?.quantity);
  ziel.invoiced_quantity = menge === null ? '' : menge;
  ziel.actual_quantity = '';
  return ziel;
};

/** Die Rechnungsposition zu einer Gutschriftsposition: über den Verweis,
 *  ohne ihn (ältere Daten) über die Stelle in der Liste. */
export const rechnungspositionZu = (position, rechnungspositionen, index) => {
  const liste = rechnungspositionen || [];
  if (position?.invoice_item_id) {
    return liste.find((p) => p.id === position.invoice_item_id) || null;
  }
  return liste[index] || null;
};

/** Gutgeschriebene Menge als Differenz der beiden Liefermengen – `null`,
 *  solange eine fehlt. Nie negativ: mehr geliefert als berechnet ist keine
 *  Gutschrift. */
export const differenzVorschlag = (position) => {
  const laut = ganzeMenge(position?.invoiced_quantity);
  const tatsaechlich = ganzeMenge(position?.actual_quantity);
  if (laut === null || tatsaechlich === null) return null;
  return Math.max(0, laut - tatsaechlich);
};

/** Nettobetrag einer Position aus Menge und Preis je 1.000, auf Cent. */
export const positionsbetrag = (menge, preisJe1000) =>
  parseFloat((((parseFloat(menge) || 0) / 1000) * (parseFloat(preisJe1000) || 0)).toFixed(2));

/** Was der Dialog an `POST /credit-notes` schickt: die Liefermengen als
 *  ganze Zahl oder `null` statt eines leeren Feldes. */
export const gutschriftNutzlast = (daten) => ({
  ...daten,
  items: (daten.items || []).map((position) => ({
    ...position,
    invoiced_quantity: ganzeMenge(position.invoiced_quantity),
    actual_quantity: ganzeMenge(position.actual_quantity),
  })),
});
