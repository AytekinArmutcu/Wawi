import { materialText as schichten, zahl } from '../article-detail/artikelSuche';

/**
 * Wie ein Muster in Tabelle, Filter und Suche heißt (seit 2026-12-09).
 *
 * Eine Stelle für alle drei: liefen sie auseinander, fände die Suche etwas,
 * das die Zeile nicht zeigt. Maße kommen fertig vom Server (`dimensions`,
 * `dimensions_legend`), Kunden und Lieferanten als `[{ id, name }]`.
 */

const namen = (liste, rueckfall) => {
  const gefunden = (liste || []).map((e) => (e?.name || '').trim()).filter(Boolean);
  return gefunden.length > 0 || !rueckfall ? gefunden : [rueckfall];
};

/** Alle Kunden, aus deren Ware zugebucht wurde - der der ersten Buchung zuerst. */
export const kundenNamen = (muster) => namen(muster?.customers, muster?.customer_name);

/** Dasselbe für die Lieferanten. */
export const lieferantenNamen = (muster) => namen(muster?.suppliers, muster?.supplier_name);

export const bestellnummern = (muster) => (muster?.source_order_numbers || []).filter(Boolean).map(String);

/**
 * Eine Liste für eine schmale Spalte: der erste Eintrag, dahinter „+2“.
 * `alle` ist der ganze Text, für den Hinweis beim Darüberfahren.
 */
export const ersterUndRest = (liste) => ({
  erster: liste[0] || '',
  rest: Math.max(0, liste.length - 1),
  alle: liste.join(', '),
});

/** „LDPE 50 µ / PET 12 µ“ - Hauptmaterial und Verbund. */
export const materialText = (muster, resolveProperty = (v) => v) => schichten(muster, resolveProperty);

/** Die Optik (transparent, weiß …), aufgelöst. Ältere Muster haben keine. */
export const optikText = (muster, resolveProperty = (v) => v) => (
  muster?.material_look ? String(resolveProperty(muster.material_look, 'material_look')) : ''
);

/**
 * Die Farbanzahl ist ein Optionswert aus Einstellungen → Produkt, keine Zahl
 * (CLAUDE.md §5.6b): „fz“ oder „4c“ sind gültig. Bis 2026-12-09 zeigte das
 * Musterlager sie nur, wenn `parseInt` etwas über 0 ergab - ein Kürzel fiel
 * still weg. Eine blanke Zahl ohne Bezeichnung in den Einstellungen bekommt
 * weiter „-farbig“ angehängt.
 */
export const farbenText = (muster, resolveProperty = (v) => v) => {
  const roh = muster?.color_count;
  if (roh === null || roh === undefined || roh === '' || String(roh) === '0') return '';
  const text = String(resolveProperty(String(roh), 'color_count'));
  return /^\d+$/.test(text) ? `${text}-farbig` : text;
};

/** „1-seitig, 2-farbig“ - Druckseiten und Farbanzahl. */
export const druckText = (muster, resolveProperty = (v) => v) => [
  muster?.print_sides && muster.print_sides !== 'none'
    ? String(resolveProperty(muster.print_sides, 'print_sides')) : '',
  farbenText(muster, resolveProperty),
].filter(Boolean).join(', ');

/** Das Druckmotiv, aufgelöst. Ältere Muster haben keines. */
export const motivText = (muster, resolveProperty = (v) => v) => (
  muster?.print_motif && muster.print_motif !== 'none'
    ? String(resolveProperty(muster.print_motif, 'print_motif')) : ''
);

/** Breite und Länge als Zahlen, zum Sortieren der Spalte „Maße“. */
export const masseSortwert = (muster) => [
  typeof muster?.width === 'number' ? muster.width : null,
  typeof muster?.length === 'number' ? muster.length : null,
];

/** Alles, worin das Suchfeld sucht, kleingeschrieben. */
export const suchtext = (muster, resolveProperty = (v) => v) => [
  muster.article_name, muster.variant_number,
  muster.dimensions, zahl(muster.width), zahl(muster.length),
  muster.material, materialText(muster, resolveProperty), optikText(muster, resolveProperty),
  druckText(muster, resolveProperty), motivText(muster, resolveProperty),
  ...kundenNamen(muster), ...lieferantenNamen(muster), ...bestellnummern(muster),
  muster.location, muster.notes,
].filter((v) => v !== null && v !== undefined && v !== '').join(' ').toLowerCase();

/** „1 Eintrag“, „3 Einträge“. */
export const eintraege = (anzahl) => `${anzahl.toLocaleString('de-DE')} ${anzahl === 1 ? 'Eintrag' : 'Einträge'}`;
