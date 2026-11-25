/**
 * Der Preis der letzten Bestellung ist ein Einkaufspreis (CLAUDE.md §5.5g).
 *
 * Gespiegelt aus `backend/utils/rpt.py` (`ek_preise`, `ohne_ek_preis`); beide
 * Seiten gleich halten, `backend/tests/test_ek_nicht_als_vk.py` vergleicht
 * sie über Node.
 *
 * Die Verkaufsanfrage hat kein eigenes VK-Feld. Bis 2026-11-25 spiegelte ihr
 * Formular den Preis der ersten RPT-Angabe in `price_per_1000` der Position,
 * und daraus wurde der Kundenpreis. Ein gespeicherter Positionspreis gilt
 * deshalb nur als VK, wenn er von jedem RPT-Preis abweicht.
 *
 * Keine Importe: der Spiegeltest lädt nur diese eine Datei.
 */

/** Zwei Preise je 1.000 gelten als gleich, wenn sie auf den Cent stimmen. */
export const GLEICH_BIS = 0.005;

// Wie Pythons `float(wert or 0)`: "12,5" ist keine Zahl (0), " 12.5 " schon.
const zahl = (wert) => {
  const n = Number(wert || 0);
  return Number.isFinite(n) ? n : 0;
};

const rptPreis = (rpt) => rpt.price_per_1000 || rpt.sales_price_per_1000 || null;

/** Die Einkaufspreise früherer Bestellungen an diesen Positionen: der Preis
 *  jeder RPT-Angabe; im Altformat (ohne `rpt_infos`, Bestellnummer direkt an
 *  der Position) der `price_per_1000` der Position. */
export function ekPreise(...positionen) {
  const preise = [];
  for (const pos of positionen) {
    if (!pos || typeof pos !== 'object') continue;
    const infos = (pos.rpt_infos || []).filter((r) => r && typeof r === 'object');
    if (infos.length) {
      for (const r of infos) {
        const p = zahl(rptPreis(r));
        if (p > 0) preise.push(p);
      }
    } else if (pos.order_number) {
      const p = zahl(pos.price_per_1000);
      if (p > 0) preise.push(p);
    }
  }
  return preise;
}

/** `preis` als Verkaufspreis – oder 0, wenn er der Preis einer RPT-Angabe
 *  der Positionen ist. */
export function ohneEkPreis(preis, ...positionen) {
  const p = zahl(preis);
  if (p <= 0) return 0;
  if (ekPreise(...positionen).some((ek) => Math.abs(p - ek) < GLEICH_BIS)) return 0;
  return p;
}
