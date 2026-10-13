/**
 * Zulauf einer Bestandszeile: nachbestellte Ware, die noch nicht eingelagert
 * ist. Die Einträge liefert `GET /internal-warehouse-stock` je Zeile in
 * `zulauf` (nach Jahr und KW sortiert, ohne KW zuletzt), die Summe in
 * `zulauf_menge`. Hier wird nur beschriftet — gerechnet wird nichts, was der
 * Server nicht schon weiß, außer der Summe als Rückfall für ältere Antworten.
 */

const num = (n) => (Number(n) || 0).toLocaleString('de-DE');

const eintraege = (group) => (Array.isArray(group?.zulauf) ? group.zulauf : []);

const hatKw = (e) => e && e.delivery_week !== null && e.delivery_week !== undefined && e.delivery_week !== '';

/** Einträge nach (Jahr, KW), ohne KW zuletzt — unabhängig von der Serverreihenfolge. */
export const sortiereZulauf = (liste) => [...(liste || [])].sort((a, b) => {
  const ak = hatKw(a);
  const bk = hatKw(b);
  if (ak !== bk) return ak ? -1 : 1;
  if (!ak) return 0;
  const jahr = (Number(a.delivery_year) || 0) - (Number(b.delivery_year) || 0);
  if (jahr !== 0) return jahr;
  return (Number(a.delivery_week) || 0) - (Number(b.delivery_week) || 0);
});

export const kwText = (week, year) => {
  if (week === null || week === undefined || week === '') return 'KW offen';
  return year ? `KW ${week}/${year}` : `KW ${week}`;
};

export const zulaufZusammenfassung = (group) => {
  const liste = eintraege(group);
  const menge = typeof group?.zulauf_menge === 'number'
    ? group.zulauf_menge
    : liste.reduce((s, e) => s + (Number(e.quantity) || 0), 0);
  const frueheste = sortiereZulauf(liste).find(hatKw);
  const kw = frueheste ? { week: frueheste.delivery_week, year: frueheste.delivery_year } : null;
  const anzahl = new Set(liste.map((e) => e.order_id)).size;
  return { menge, kw, anzahl };
};

export const zulaufBadgeText = (group) => {
  const { menge, kw, anzahl } = zulaufZusammenfassung(group);
  const teile = [`Zulauf ${num(menge)} Stk`];
  if (anzahl > 1) {
    teile.push(kw ? `ab ${kwText(kw.week, kw.year)}` : 'KW offen');
    teile.push(`${anzahl} Bestellungen`);
  } else {
    teile.push(kw ? kwText(kw.week, kw.year) : 'KW offen');
  }
  return teile.join(' · ');
};

const eintragText = (e) => {
  const teile = [`${num(e.quantity)} Stk`, kwText(e.delivery_week, e.delivery_year)];
  if (e.supplier_name) teile.push(e.supplier_name);
  return `${e.order_number || 'Bestellung'}: ${teile.join(', ')}${e.im_wareneingang ? ' (im Wareneingang)' : ''}`;
};

export const zulaufTooltip = (group) => sortiereZulauf(eintraege(group)).map(eintragText).join('\n');

/** Hinweis im Nachbestellen-Dialog: „20.000 Stk (BEST-…, KW 45/2026)". */
export const zulaufHinweis = (group) => {
  const liste = sortiereZulauf(eintraege(group));
  const { menge } = zulaufZusammenfassung(group);
  if (menge <= 0) return '';
  // Je Bestellung und KW eine Nennung: eine Bestellung mit mehreren
  // Positionen derselben Ware stünde sonst mehrfach da.
  const belege = [...new Set(
    liste.map((e) => `${e.order_number || 'Bestellung'}, ${kwText(e.delivery_week, e.delivery_year)}`),
  )];
  return `${num(menge)} Stk${belege.length ? ` (${belege.join('; ')})` : ''}`;
};

/** Mengenvorschlag beim Nachbestellen: Fehlmenge zum Mindestbestand abzüglich Zulauf, nie unter 0. */
export const nachbestellVorschlag = (group) => {
  const minStock = Number(group?.stock_article?.min_stock) || 0;
  const frei = Number(group?.offen) || 0;
  return Math.max(0, minStock - frei - zulaufZusammenfassung(group).menge);
};
