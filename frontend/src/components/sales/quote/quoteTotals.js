import { sumCliche } from '../../../utils/clicheCosts';
import { REGELSATZ } from '../../../utils/taxRate';
import { angebotsbasis, angeboteneZeilen, gewaehlteZeile } from '../../../utils/preiszeilen';
import { auftragFreiHaus, FREI_HAUS_VORGABE } from './transportKombinationen';

/** Vorgabe der Frei-Haus-Freigrenze; Spiegel von `utils/pricing.FREI_HAUS_SCHWELLE`. */
export const FREI_HAUS_SCHWELLE = FREI_HAUS_VORGABE;

/**
 * Summenlogik eines Angebots — Spiegel von `backend/utils/pricing.py`
 * (`calculate_item_total`, `recalculate_totals`). Bei Änderungen beide Seiten
 * anfassen (CLAUDE.md §7).
 *
 * Genutzt von `QuoteItemCard` (inkl. `QuoteVariantsSection`) und vom
 * Neuanlage-Formular unter `quote/form/`.
 */

/**
 * Positionswert: vor der Freigabe die Basiszeile unter den angebotenen
 * (`utils/preiszeilen.angebotsbasis`), danach die gewählte Zeile
 * (`utils/preiszeilen.gewaehlteZeile`: Menge, dann Material mit Stärke und
 * Verbund, Optik und Druck – seit 2026-11-27, vorher die erste Zeile der
 * Menge). Gibt es zur freigegebenen Menge keine Zeile, rechnet sie wie bisher
 * mit der ersten (angebotenen). Nicht angebotene Zeilen zählen nie; ohne
 * angebotene Zeile ist der Wert 0.
 */
export const calcItemTotalFromVariants = (item, quoteStatus) => {
  // Eine abgewählte Position zählt nicht — wie `calculate_item_total` im
  // Backend. Ohne diese Zeile wich die Vorschau der Freigabe vom Server ab.
  if (item?.approved === false) return 0;
  const vars = item.variants || [];
  if (vars.length === 0) return item.total_price || 0;
  const angeboten = angeboteneZeilen(item);
  if (angeboten.length === 0) return 0;
  const isApproved = quoteStatus === 'approved' || quoteStatus === 'ordered';
  const targetVariant = isApproved && item.selected_quantity
    ? gewaehlteZeile(item) || angeboten[0]
    : angebotsbasis(item) || angeboten[0];
  const vk = parseFloat(targetVariant.selected_vk_per_1000) || 0;
  const qty = parseFloat(targetVariant.quantity) || 0;
  return vk * qty / 1000;
};

/**
 * Klischeekosten zählen zum Netto (Spiegel von utils/pricing.recalculate_totals).
 *
 * `taxFactor` ist der Steuersatz als Faktor (AUDIT.md #17) — 0.19 oder 0. Er
 * kommt aus `utils/taxRate`: im Formular über den ausgewählten Kunden
 * (`taxFactorForCustomer`), auf einer Detailseite aus dem geladenen Beleg
 * selbst (`taxFactorFromDocument`). Ohne Angabe gilt der Regelsatz, genau wie
 * serverseitig bei `customer=None`.
 */
export const recalcTotals = (items, quoteStatus, colorCountOptions,
                             taxFactor = REGELSATZ / 100, transportCosts = 0) => {
  const goods = (items || []).reduce((sum, it) => {
    return sum + (it.variants?.length > 0 ? calcItemTotalFromVariants(it, quoteStatus) : (it.total_price || 0));
  }, 0);
  const fracht = Math.max(parseFloat(transportCosts) || 0, 0);
  const subtotal = goods + sumCliche(items, colorCountOptions) + fracht;
  const tax_amount = subtotal * taxFactor;
  return { subtotal, tax_amount, total_amount: subtotal + tax_amount };
};

/**
 * Wird die Fracht dem Kunden **erlassen**? Spiegel von
 * `backend/utils/pricing.ist_frei_haus` (CLAUDE.md §7).
 *
 * Seit 2026-11-26 entscheidet der **Warenwert des Auftrags** über die
 * Positionen des Belegs (`transportKombinationen.auftragFreiHaus`, dieselbe
 * Regel wie der Liefertext des Angebots-PDFs), nicht mehr die gewählte
 * Transportkombination. `{ bestaetigt: true }` für die AB (deren Menge).
 * Wer Positionen ändert, übergibt den Beleg **mit den neuen Positionen**.
 * `transport_costs` bleibt dabei **gesetzt** — es ist, was der Spediteur
 * nimmt, nicht was der Kunde zahlt.
 */
export const istFreiHaus = (beleg, schwelle = FREI_HAUS_SCHWELLE, { bestaetigt = false } = {}) => (
  auftragFreiHaus(beleg?.items, beleg?.transport_calculation_data,
    schwelle ?? FREI_HAUS_SCHWELLE, { bestaetigt })
);

/** Was dem Kunden an Fracht berechnet wird — 0 bei Frei Haus. */
export const frachtbetrag = (beleg, schwelle = FREI_HAUS_SCHWELLE, optionen = {}) => (
  istFreiHaus(beleg, schwelle, optionen) ? 0 : (parseFloat(beleg?.transport_costs) || 0)
);
