/**
 * Positionen der Einkaufsanfrage-Detailseite, für Anzeige **und** Bearbeiten.
 *
 * Grundlage sind die Positionen der **Einkaufsanfrage**; die der
 * Verkaufsanfrage kommen nur dazu, wenn es eine gibt (Zuordnung über
 * `position_number`). Bis 2026-10-13 war es andersherum: die Liste entstand
 * aus `salesInquiry.items`. Eine Einkaufsanfrage ohne Verkaufsanfrage
 * (Nachbestellung aus dem Lagerbestand, Direktanlage) zeigte beim Klick auf
 * „Bearbeiten" deshalb **keine** Position mehr, und Speichern hätte ihre
 * Positionen durch eine leere Liste ersetzt.
 *
 * Regeln je Feld:
 * - Alles, was die Einkaufsposition trägt, gilt; die Verkaufsposition füllt nur
 *   Felder auf, die dort fehlen (etwa `rpt_infos`).
 * - Lieferant, Klischee, Lieferzeit, Menge und RPT-EK fallen bei leerem Wert
 *   auf die Verkaufsposition zurück, Template-Werte nur bei fehlendem
 *   (`??`) — wie vorher.
 * - Der Verkaufspreis steht in der Verkaufsposition als `price_per_1000`, in
 *   der Einkaufsposition als `sales_price_per_1000`. `price_per_1000` ist hier
 *   der VK, den Karte (Marge) und Speichern lesen: zuerst der der
 *   Verkaufsanfrage, sonst der der Einkaufsanfrage.
 * - Ein VK, der dem Preis einer RPT-Angabe gleicht, ist keiner (`ohneEkPreis`).
 */
import { ohneEkPreis } from '../../../utils/rptPreis';

/** Nur gesetzte Felder: ein `null` der Einkaufsposition verdeckt sonst den
 *  Wert der Verkaufsposition (die Konvertierung schreibt etwa `notes: null`). */
const gesetzt = (position) => Object.fromEntries(
  Object.entries(position).filter(([, wert]) => wert !== null && wert !== undefined),
);

export function bearbeitungsPositionen(purchaseInquiry, salesInquiry) {
  const einkauf = purchaseInquiry?.items || [];
  const verkauf = salesInquiry?.items || [];

  return einkauf.map((pi) => {
    const si = verkauf.find((s) => s.position_number === pi.position_number) || {};
    return {
      ...si,
      ...gesetzt(pi),
      // Nie der Preis einer RPT-Angabe: der ist ein Einkaufspreis (seit
      // 2026-11-25, `utils/rptPreis`). Die Verkaufsanfrage trug ihn bis dahin
      // in `price_per_1000`, die Einkaufsanfrage daraus als VK.
      price_per_1000: ohneEkPreis(si.price_per_1000, si)
        || ohneEkPreis(pi.sales_price_per_1000, pi, si) || 0,
      purchase_price_per_1000: pi.purchase_price_per_1000 || null,
      supplier_id: pi.supplier_id || si.supplier_id || null,
      supplier_name: pi.supplier_name || si.supplier_name || null,
      cliche_costs: pi.cliche_costs ?? si.cliche_costs ?? null,
      delivery_time_min: pi.delivery_time_min ?? si.delivery_time_min ?? null,
      delivery_time_max: pi.delivery_time_max ?? si.delivery_time_max ?? null,
      quantity: pi.quantity || si.quantity || 0,
      staffed_prices: (pi.staffed_prices?.length ? pi.staffed_prices : si.staffed_prices) || [],
      // RPT-Angaben: die eigene Kopie der Einkaufsanfrage (dort steht ein
      // geänderter Preis, seit 2026-11-26), ohne sie die der Verkaufsanfrage
      // – dieselbe Regel wie Mail und Bestellung im Server.
      rpt_infos: (pi.rpt_infos?.length ? pi.rpt_infos : si.rpt_infos) || [],
      variants: pi.variants || [],
      template_id: pi.template_id ?? si.template_id ?? null,
      template_version: pi.template_version ?? si.template_version ?? null,
      template_values: pi.template_values ?? si.template_values ?? {},
    };
  });
}

export default bearbeitungsPositionen;
