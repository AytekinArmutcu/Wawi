/**
 * Boxen je Lieferung (CLAUDE.md §5.5 „Boxen je Lieferung“).
 *
 * Eine Lieferung im Produktionsplan kann festhalten, wie die Ware ankommt:
 * `boxes: [{ count: 10, per_box: 1000 }, { count: 1, per_box: 300 }]`.
 * Sind Box-Zeilen da, ist die Menge der Lieferung ihre Summe (10.300) – das
 * rechnet der Server (`routes/production_plan._menge_aus_boxen`); hier stehen nur
 * Summe und Schreibweise für den Dialog (`DeliveriesSection`) und die
 * Pickliste (`PacklistTab`), wortgleich mit `backend/utils/boxen.py`.
 */

/** Höchstens so viele Box-Zeilen je Lieferung (wie `utils/boxen.MAX_ZEILEN`). */
export const MAX_BOX_ZEILEN = 20;

const stueck = (n) => new Intl.NumberFormat('de-DE').format(n || 0);

/** Ganze Zahl ab 1 aus einem Eingabefeld (Text oder Zahl), sonst `null`. */
export const ganzeZahl = (wert) => {
  const text = String(wert ?? '').trim();
  if (!/^\d+$/.test(text)) return null;
  const zahl = parseInt(text, 10);
  return zahl >= 1 ? zahl : null;
};

/** Beide Felder der Zeile sind ganze Zahlen ab 1. */
export const boxZeileGueltig = (zeile) =>
  ganzeZahl(zeile?.count) !== null && ganzeZahl(zeile?.per_box) !== null;

const gueltige = (boxes) => (boxes || []).filter(boxZeileGueltig);

/** Stück über alle gültigen Box-Zeilen: Σ Anzahl × Stück je Box. */
export const boxenSumme = (boxes) =>
  gueltige(boxes).reduce((s, z) => s + ganzeZahl(z.count) * ganzeZahl(z.per_box), 0);

/** Boxen über alle gültigen Box-Zeilen: Σ Anzahl. */
export const boxenAnzahl = (boxes) =>
  gueltige(boxes).reduce((s, z) => s + ganzeZahl(z.count), 0);

/** `{count: 10, per_box: 1000}` → „10 × 1.000“. */
export const boxZeileText = (zeile) =>
  boxZeileGueltig(zeile) ? `${stueck(ganzeZahl(zeile.count))} × ${stueck(ganzeZahl(zeile.per_box))}` : '';

/** „10 × 1.000, 1 × 300“ – leer ohne Box-Zeilen. */
export const boxenText = (boxes) => gueltige(boxes).map(boxZeileText).join(', ');

/** „11 Boxen“, „1 Box“ – leer bei 0. */
export const boxenAnzahlText = (anzahl) => {
  const n = Number(anzahl) || 0;
  if (n <= 0) return '';
  return `${stueck(n)} ${n === 1 ? 'Box' : 'Boxen'}`;
};

/** „10 × 1.000 + 1 × 300 = 10.300“ – die Rechnung unter dem Mengenfeld. */
export const boxenRechnung = (boxes) => {
  const zeilen = gueltige(boxes);
  if (zeilen.length === 0) return '';
  return `${zeilen.map(boxZeileText).join(' + ')} = ${stueck(boxenSumme(zeilen))}`;
};

/** Die Zeilen für den Server: nur `count` und `per_box`, als Zahl. */
export const boxenNutzlast = (boxes) =>
  (boxes || []).map((z) => ({ count: ganzeZahl(z.count), per_box: ganzeZahl(z.per_box) }));
