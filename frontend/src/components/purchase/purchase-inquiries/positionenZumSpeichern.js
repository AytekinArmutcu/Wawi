/**
 * Positionen des Einkaufsanfrage-Formulars für `POST`/`PUT /purchase-inquiries`.
 *
 * **Die erste Staffel ist die Menge** (CLAUDE.md §5.1b), wie in der
 * Verkaufsanfrage (`useSalesInquiries.handleSubmit`). Das Formular hat seit
 * 2026-10-13 kein eigenes Mengenfeld mehr; `quantity` wird hier aus der ersten
 * Staffel abgeleitet. Ohne Staffeln bleibt `quantity`, wie es an der Position
 * steht (Altbestand, der nie durchs Formular lief).
 *
 * Leere Staffelzeilen fallen weg: `StaffedPrice.quantity` ist im Modell eine
 * Ganzzahl, eine leere Zeile ließe den Server mit 422 ablehnen.
 *
 * Vorhandene Varianten (Bearbeiten über `?edit=`) folgen den Staffeln
 * (`inquiry/variantenZuStaffeln`): gestrichene Mengen fallen weg, neue
 * bekommen Varianten ohne Preise. `resolveProperty` beschriftet sie.
 */
import { variantenZuStaffeln } from '../inquiry/variantenZuStaffeln';

const zahl = (wert) => parseFloat(wert) || null;

export const staffelnBereinigt = (staffedPrices) => (staffedPrices || [])
  .map((sp) => {
    const quantity = parseInt(sp?.quantity, 10) || 0;
    const preis = sp?.price_per_1000;
    return preis !== undefined && preis !== null && preis !== ''
      ? { quantity, price_per_1000: parseFloat(preis) || 0 }
      : { quantity };
  })
  .filter((sp) => sp.quantity > 0);

/** Menge der Position: erste Staffel, sonst das Feld `quantity`. */
export const positionsMenge = (position) => {
  const staffeln = staffelnBereinigt(position?.staffed_prices);
  if (staffeln.length > 0) return staffeln[0].quantity;
  return parseInt(position?.quantity, 10) || 0;
};

/**
 * Verbundmaterialien wie in der Verkaufsanfrage (`useSalesInquiries.handleSubmit`):
 * Stärke als Zahl, nur Einträge mit Material **und** Stärke – so liest sie
 * auch der Fingerprint (`utils/itemFingerprint`), die Mail und das PDF.
 */
export const verbundBereinigt = (liste) => (liste || [])
  .filter((cm) => cm && typeof cm === 'object')
  .map((cm) => ({ material: cm.material || null, thickness: parseFloat(cm.thickness) || null }))
  .filter((cm) => cm.material && cm.thickness);

export const positionenZumSpeichern = (positions, resolveProperty) => (positions || [])
  .filter((p) => p.article_id || positionsMenge(p) > 0)
  .map((p) => ({
    ...p,
    quantity: positionsMenge(p),
    staffed_prices: staffelnBereinigt(p.staffed_prices),
    sales_price_per_1000: parseFloat(p.sales_price_per_1000) || 0,
    purchase_price_per_1000: zahl(p.purchase_price_per_1000),
    material_thickness: zahl(p.material_thickness),
    width: zahl(p.width), length: zahl(p.length),
    weight_per_1000: zahl(p.weight_per_1000),
    bottom_width: zahl(p.bottom_width), bottom_fold: zahl(p.bottom_fold),
    header_size: zahl(p.header_size), side_pocket: zahl(p.side_pocket),
    folds: zahl(p.folds), flap: zahl(p.flap),
    // Die Farbanzahl ist im Modell ein **String** (`PurchaseInquiryItem`,
    // ebenso in Verkaufsanfrage und Angebot) — sie kann auch Werte wie „4+1"
    // tragen. Das frühere `parseInt(...) || 0` schickte eine Zahl, und der
    // Server lehnte damit **jede** Anfrage aus diesem Formular mit 422 ab.
    color_count: p.color_count || null,
    compound_materials: verbundBereinigt(p.compound_materials),
  }))
  .map((p) => variantenZuStaffeln(p, resolveProperty));

/**
 * Staffeln einer geladenen Position fürs Formular.
 *
 * Eine Einkaufsanfrage mit `quantity`, aber ohne `staffed_prices` (Altbestand)
 * zeigt ihre Menge als erste Staffel — sonst stünde im Formular, das kein
 * eigenes Mengenfeld mehr hat, gar keine Menge. Ohne beides eine leere Zeile,
 * damit die Menge sofort eintippbar ist.
 */
export const staffelnFuersFormular = (position) => {
  const staffeln = position?.staffed_prices || [];
  if (staffeln.length > 0) return staffeln;
  const menge = parseInt(position?.quantity, 10) || 0;
  return [{ quantity: menge > 0 ? menge : '' }];
};
