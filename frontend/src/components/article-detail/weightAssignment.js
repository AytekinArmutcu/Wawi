/**
 * Zuordnung Produkt ↔ Gewichtsformel / Längenzuschlag.
 *
 * Spiegelt `backend/routes/helpers/weight_rules.py::read_weight_assignment`.
 * Gespeichert wird ausschließlich in den Geschäftsregeln
 * (`business_rules.weight_calculation.*.product_types`, kleingeschriebene
 * Produktnamen) – hier wird nur gelesen, geschrieben wird über
 * `PUT /articles/{id}/weight-assignment`.
 *
 * Das Matching in der Berechnung (`InquiryFormHelpers.js::computeWeight` und
 * `backend/utils/weight.py`) läuft per Teilstring auf dem Artikelnamen. Eine
 * Zuordnung kann deshalb auch greifen, ohne exakt auf dieses Produkt zu zeigen
 * – solche Treffer werden als `inherited*` gemeldet, damit die Maske sie nicht
 * verschweigt.
 */

export const normalizeProductKey = (name) => (name || '').trim().toLowerCase();

const typesOf = (row) => (row?.product_types || []).map(normalizeProductKey).filter(Boolean);

export function resolveWeightAssignment(businessRules, articleName) {
  const key = normalizeProductKey(articleName);
  const wc = businessRules?.weight_calculation || {};
  const formulas = wc.formulas || [];
  const adjustments = wc.length_adjustments || [];

  let formulaId = null;
  let inheritedFormula = null;
  for (const f of formulas) {
    const types = typesOf(f);
    if (key && types.includes(key)) { formulaId = f.id; inheritedFormula = null; break; }
    if (!inheritedFormula && key) {
      const matchedBy = types.find((t) => key.includes(t));
      if (matchedBy) inheritedFormula = { id: f.id, name: f.name, matchedBy };
    }
  }

  const adjustmentIds = [];
  const inheritedAdjustments = [];
  for (const a of adjustments) {
    const types = typesOf(a);
    if (key && types.includes(key)) {
      adjustmentIds.push(a.id);
    } else if (key) {
      const matchedBy = types.find((t) => key.includes(t));
      if (matchedBy) inheritedAdjustments.push({ id: a.id, name: a.name, matchedBy });
    }
  }

  return { formulaId, adjustmentIds, inheritedFormula, inheritedAdjustments };
}

/** Folientyp-Zuordnung (nur lesend, gepflegt in den Geschäftsregeln). */
export function resolveFolientyp(businessRules, articleName) {
  const key = normalizeProductKey(articleName);
  if (!key) return null;
  const mapping = (businessRules?.folientyp_mapping?.mappings || [])
    .find((m) => typesOf(m).some((t) => key === t || key.includes(t)));
  return mapping ? mapping.calc_type : null;
}
