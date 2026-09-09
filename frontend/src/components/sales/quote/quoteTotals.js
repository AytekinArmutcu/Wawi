import { sumCliche } from '../../../utils/clicheCosts';
import { REGELSATZ } from '../../../utils/taxRate';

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
                             taxFactor = REGELSATZ / 100) => {
  const goods = (items || []).reduce((sum, it) => {
    return sum + (it.variants?.length > 0 ? calcItemTotalFromVariants(it, quoteStatus) : (it.total_price || 0));
  }, 0);
  const subtotal = goods + sumCliche(items, colorCountOptions);
  const tax_amount = subtotal * taxFactor;
  return { subtotal, tax_amount, total_amount: subtotal + tax_amount };
};
