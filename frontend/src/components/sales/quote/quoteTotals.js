import { sumCliche } from '../../../utils/clicheCosts';
import { REGELSATZ } from '../../../utils/taxRate';

/** Vorgabe der Frei-Haus-Freigrenze; Spiegel von `utils/pricing.FREI_HAUS_SCHWELLE`. */
export const FREI_HAUS_SCHWELLE = 900;

/**
 * Summenlogik eines Angebots — Spiegel von `backend/utils/pricing.py`
 * (`calculate_item_total`, `recalculate_totals`). Bei Änderungen beide Seiten
 * anfassen (CLAUDE.md §7).
 *
 * Genutzt von `QuoteItemCard` (inkl. `QuoteVariantsSection`) und vom
 * Neuanlage-Formular unter `quote/form/`.
 */

/** Positionswert: vor der Freigabe die Basis-Variante, danach die gewählte. */
export const calcItemTotalFromVariants = (item, quoteStatus) => {
  // Eine abgewählte Position zählt nicht — wie `calculate_item_total` im
  // Backend. Ohne diese Zeile wich die Vorschau der Freigabe vom Server ab.
  if (item?.approved === false) return 0;
  const vars = item.variants || [];
  if (vars.length === 0) return item.total_price || 0;
  const isApproved = quoteStatus === 'approved' || quoteStatus === 'ordered';
  let targetVariant;
  if (isApproved) {
    const selectedQty = item.selected_quantity;
    targetVariant = selectedQty
      ? vars.find(v => v.quantity === selectedQty) || vars[0]
      : vars[0];
  } else {
    targetVariant = vars[0];
  }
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
 * Erreicht der Warenwert der gewählten Transportkombination die Freigrenze,
 * liefert das Haus frei. `transport_costs` bleibt dabei **gesetzt** — es ist,
 * was der Spediteur nimmt, nicht was der Kunde zahlt.
 */
export const istFreiHaus = (beleg, schwelle = FREI_HAUS_SCHWELLE) => {
  const daten = beleg?.transport_calculation_data || {};
  const kombinationen = daten.combinations || [];
  const auswahl = daten.combo_selections || {};
  if (!kombinationen.length || !Object.keys(auswahl).length) return false;
  const grenze = parseFloat(schwelle);
  const grenzwert = Number.isFinite(grenze) ? grenze : FREI_HAUS_SCHWELLE;
  for (const kombination of kombinationen) {
    const bezeichnung = kombination.label || kombination.titel || '';
    if (bezeichnung in auswahl) {
      return (parseFloat(kombination.wert_eur) || 0) >= grenzwert;
    }
  }
  return false;
};

/** Was dem Kunden an Fracht berechnet wird — 0 bei Frei Haus. */
export const frachtbetrag = (beleg, schwelle = FREI_HAUS_SCHWELLE) => (
  istFreiHaus(beleg, schwelle) ? 0 : (parseFloat(beleg?.transport_costs) || 0)
);
