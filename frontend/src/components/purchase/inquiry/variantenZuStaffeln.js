import { variantenLabel } from './VariantsTable';

/**
 * Gleicht die Varianten (`item.variants`) einer Einkaufsposition an ihre
 * Staffeln an.
 *
 * Varianten entstehen je Material und Menge (`generateVariants`) und tragen
 * Lieferant, EK und Lieferzeit. Wurden danach die Staffeln geändert, blieben
 * bis 2026-10-13 die alten Varianten stehen: eine gestrichene Staffel behielt
 * ihre Variante, eine neue bekam keine, und `convert-to-quote` übernahm die
 * falschen Mengen ins Angebot.
 *
 * Regeln:
 * - Mengen sind `quantity` (die erste Staffel) und alle `staffed_prices`,
 *   in dieser Reihenfolge — wie in `generateVariants`.
 * - Eine Variante, deren Menge in keiner davon mehr vorkommt, fällt weg.
 * - Eine Variante mit passender Menge bleibt unverändert, samt Preisen und
 *   Kalkulation (auch die aus `AllCalcModal`/`PriceCalculationModal`).
 * - Fehlt zu einer Menge die Variante einer vorhandenen Kombination aus
 *   Material (Material, Stärke, wie der Schlüssel in `generateVariants`) und
 *   Lieferant, entsteht sie neu: mit dem Lieferanten, aber **ohne** Preise,
 *   Lieferzeiten und Kalkulation — die alten gelten nur für ihre Menge.
 * - Ohne Varianten entstehen keine (die Anzeige erzeugt sie bei Bedarf selbst).
 * - Passt alles, kommt die Position unverändert zurück (dasselbe Objekt).
 *   Sonst werden Reihenfolge (Material vor Menge), `label` und `is_base`
 *   neu gesetzt, wie `generateVariants` sie bilden würde.
 */

const menge = (wert) => {
  const n = Number(wert);
  return Number.isFinite(n) && n > 0 ? n : null;
};

/** Mengen der Position, wie `generateVariants` sie bildet, als Zahlen. */
export const staffelMengen = (position) => {
  const mengen = [];
  const dazu = (wert) => {
    const n = menge(wert);
    if (n !== null && !mengen.includes(n)) mengen.push(n);
  };
  dazu(position?.quantity);
  (position?.staffed_prices || []).forEach((sp) => dazu(sp?.quantity));
  return mengen;
};

/** Materialteil des Wiedererkennungsschlüssels aus `generateVariants`. */
const materialSchluessel = (v) => `${v.material}_${v.material_thickness}`;
const kombiSchluessel = (v) => `${materialSchluessel(v)}|${v.supplier_id || ''}`;

const istBasisMaterial = (v, position) => {
  if (!position?.material) return Boolean(v.is_base);
  return v.material === position.material
    && (Number(v.material_thickness) || 0) === (Number(position.material_thickness) || 0);
};

export function variantenZuStaffeln(position, resolveProperty = (v) => v) {
  const vorhanden = position?.variants || [];
  if (vorhanden.length === 0) return position;

  const mengen = staffelMengen(position);

  // Kombinationen in der Reihenfolge ihres ersten Auftretens — auch die von
  // Varianten, die gleich wegfallen: eine komplett ersetzte Staffelliste
  // bekommt so Varianten für dieselben Materialien und Lieferanten.
  const kombis = [];
  const kombiIndex = new Map();
  vorhanden.forEach((v) => {
    const k = kombiSchluessel(v);
    if (!kombiIndex.has(k)) {
      kombiIndex.set(k, kombis.length);
      kombis.push({ vorlage: v, varianten: [] });
    }
    kombis[kombiIndex.get(k)].varianten.push(v);
  });

  let geaendert = false;
  const ergebnis = [];
  kombis.forEach(({ vorlage, varianten }) => {
    mengen.forEach((m) => {
      const passend = varianten.filter((v) => menge(v.quantity) === m);
      if (passend.length > 0) {
        ergebnis.push(...passend);
        return;
      }
      geaendert = true;
      ergebnis.push({
        id: undefined,
        material: vorlage.material,
        material_thickness: vorlage.material_thickness,
        compound_materials: vorlage.compound_materials || [],
        quantity: m,
        is_base: false,
        label: '',
        supplier_id: vorlage.supplier_id || null,
        supplier_name: vorlage.supplier_name || null,
        purchase_price_per_1000: null,
        delivery_time_min: null,
        delivery_time_max: null,
        selected_vk_per_1000: null,
        supplier_delivery_time_min: null,
        supplier_delivery_time_max: null,
        price_calculation: null,
      });
    });
  });

  if (ergebnis.length !== vorhanden.length) geaendert = true;
  if (!geaendert) return position;

  const mehrereMaterialien = new Set(ergebnis.map(materialSchluessel)).size > 1;
  const mehrereMengen = new Set(ergebnis.map((v) => menge(v.quantity))).size > 1;
  const basisMenge = mengen[0] ?? null;

  const variants = ergebnis.map((v) => {
    const m = menge(v.quantity);
    return {
      ...v,
      is_base: istBasisMaterial(v, position) && m === basisMenge,
      label: variantenLabel(v, m, mehrereMaterialien, mehrereMengen, resolveProperty),
    };
  });
  return { ...position, variants };
}

export default variantenZuStaffeln;
