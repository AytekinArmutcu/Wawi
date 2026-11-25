/**
 * Der letzte Einkaufspreis einer Anfrageposition – als **Hinweis** im
 * Vorab-Dialog „Angebot erstellen“, nie als Vorbelegung des VK (seit
 * 2026-11-25, CLAUDE.md §5.1b).
 *
 * Gezeigt wird die **jüngste** RPT-Angabe mit Preis (nach Datum; ohne Datum
 * zählt sie als älteste, bei Gleichstand die erste). Sie ist der Preis, zu
 * dem zuletzt eingekauft wurde – ältere Angaben nennt die Detailseite.
 */

const datumWert = (d) => {
  const t = d ? Date.parse(d) : NaN;
  return Number.isFinite(t) ? t : -Infinity;
};

export function letzterEinkauf(position) {
  const infos = position?.rpt_infos?.length
    ? position.rpt_infos
    // Altformat ohne `rpt_infos`: die Angabe stand direkt an der Position
    // (wie `utils/rptPreis.ekPreise`).
    : (position?.order_number ? [{
        order_number: position.order_number, date: position.date,
        price_per_1000: position.price_per_1000,
      }] : []);
  const mitPreis = infos.filter((r) => r && parseFloat(r.price_per_1000) > 0);
  if (!mitPreis.length) return null;
  return mitPreis.reduce((best, r) => (datumWert(r.date) > datumWert(best.date) ? r : best));
}

const preisText = (preis) => parseFloat(preis).toLocaleString('de-DE', {
  minimumFractionDigits: 2, maximumFractionDigits: 2,
});

// Aus dem Text, nicht über `Date`: „2025-03-04T00:00:00“ ohne Zone läse der
// Browser als Ortszeit, und je nach Zone stünde der Vortag da.
const datumText = (d) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(d || ''));
  return m ? `${m[3]}.${m[2]}.${m[1]}` : (d ? String(d) : '');
};

/** „Letzter Einkaufspreis: 123,45 €/1000 (BEST-2025-00042, 04.03.2025)“ – oder ''. */
export function letzterEinkaufText(position) {
  const rpt = letzterEinkauf(position);
  if (!rpt) return '';
  const herkunft = [rpt.order_number, datumText(rpt.date)].filter(Boolean).join(', ');
  return `Letzter Einkaufspreis: ${preisText(rpt.price_per_1000)} €/1000${herkunft ? ` (${herkunft})` : ''}`;
}
