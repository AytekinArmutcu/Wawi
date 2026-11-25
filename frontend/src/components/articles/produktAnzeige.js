/**
 * Anzeige der Produktliste (Stammdaten → Produkte, seit 2026-11-25,
 * CLAUDE.md §5.1a, §5.10).
 */
import { SEITENGROESSE, zahl } from '../shared/useSeitenListe';

export { SEITENGROESSE, zahl };

/** „1.012 Produkte“ ohne Suche, „37 Treffer“ mit. */
export const trefferText = (gesamt, mitSuche) => {
  if (mitSuche) return `${zahl(gesamt)} Treffer`;
  return `${zahl(gesamt)} ${gesamt === 1 ? 'Produkt' : 'Produkte'}`;
};

const masszahl = (wert) => Number(wert).toLocaleString('de-DE', { maximumFractionDigits: 2 });
const gesetzt = (wert) => wert !== null && wert !== undefined && wert !== '' && Number(wert) !== 0
  && Number.isFinite(Number(wert));

/**
 * Kurzangaben eines Treffers der Artikelsuche: Material, Stärke, Maße -
 * soweit vorhanden, sonst leer. „ldpe · 50 µm · 100 × 200 mm“.
 */
export const kurzangaben = (artikel) => {
  const teile = [];
  if (typeof artikel?.material === 'string' && artikel.material.trim()) teile.push(artikel.material.trim());
  if (gesetzt(artikel?.material_thickness)) teile.push(`${masszahl(artikel.material_thickness)} µm`);
  const breite = gesetzt(artikel?.width);
  const laenge = gesetzt(artikel?.length);
  if (breite && laenge) teile.push(`${masszahl(artikel.width)} × ${masszahl(artikel.length)} mm`);
  else if (breite) teile.push(`Breite ${masszahl(artikel.width)} mm`);
  else if (laenge) teile.push(`Länge ${masszahl(artikel.length)} mm`);
  return teile.join(' · ');
};

/**
 * Pfad zum Produkt, gefiltert auf einen Artikel: Reiter „Artikel“, die
 * Nummer im Suchfeld (Verhalten der Detailseite seit 2026-10-12).
 */
export const artikelPfad = (produktId, artikel) =>
  `/articles/${produktId}?artikel=${encodeURIComponent(artikel?.article_number_7 || artikel?.name || '')}`;
