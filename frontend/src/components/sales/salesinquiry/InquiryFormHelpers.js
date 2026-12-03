// Pure utility functions and constants for Sales Inquiries
// Bewusst ohne Importe: tests/test_gewicht_an_angebotsposition.py laedt die
// Datei einzeln ueber Node. Statuswort und -farbe stehen in shared/belegStatus.js.

export function createEmptyPosition(positionNumber, groupId = null) {
  return {
    position_number: positionNumber,
    group_id: groupId,
    rpt_infos: [],
    order_number: '',
    date: new Date().toISOString().split('T')[0],
    quantity: '',
    price_per_1000: '',
    article_id: '',
    article_name: '',
    variant_id: '',
    variant_number: '',
    supplier_id: '',
    supplier_name: '',
    // Kern-Spezifikation (statisch, Rest läuft über Templates)
    material: '',
    material_thickness: '',
    material_look: '',
    material_alternatives: [],
    print_sides: 'none',
    color_count: '0',
    print_motif: '',
    print_alternatives: [],
    width: '',
    length: '',
    weight_per_1000: '',
    bottom_width: '',
    bottom_fold: '',
    header_size: '',
    side_pocket: '',
    folds: '',
    flap: '',
    compound_materials: [],
    staffed_prices: [],
    attachments: [],
    // Dynamic Product Template (Form Builder)
    template_id: null,
    template_version: null,
    template_values: {},
    total_price: ''
  };
}


// ---------------------------------------------------------------------------
// Weight calculation – mirrors the backend logic in /backend/utils/weight.py
// (area-formula × thickness × material density). The previous simplified
// formula returned huge nonsensical numbers because it ignored unit
// conversions and material density entirely.
// ---------------------------------------------------------------------------
const _VAR_MAP = {
  // longest names first → matched before shorter prefixes
  'breite unten': 'bottom_width',
  'breite': 'width',
  'länge': 'length',
  'laenge': 'length',
  'seitentasche': 'side_pocket',
  'falten': 'folds',
  'header': 'header_size',
  'bodenfalte': 'bottom_fold',
  'klappe': 'flap',
};

// Tiny safe arithmetic evaluator (only +, -, *, /, parentheses, decimals).
// We deliberately avoid `eval`/`new Function` even on regex-validated input
// to match the security stance of the backend AST whitelist.
function _safeEval(expr) {
  const s = expr.replace(/\s+/g, '');
  if (!s) return null;
  let pos = 0;
  const peek = () => s[pos];
  const consume = () => s[pos++];

  function parseNumber() {
    let n = '';
    while (pos < s.length && /[\d.]/.test(s[pos])) n += s[pos++];
    const v = parseFloat(n);
    return Number.isFinite(v) ? v : null;
  }
  function parseFactor() {
    if (peek() === '(') {
      consume();
      const v = parseExpr();
      if (peek() === ')') consume();
      return v;
    }
    if (peek() === '-') { consume(); const v = parseFactor(); return v === null ? null : -v; }
    if (peek() === '+') { consume(); return parseFactor(); }
    return parseNumber();
  }
  function parseTerm() {
    let v = parseFactor();
    while (v !== null && (peek() === '*' || peek() === '/')) {
      const op = consume();
      const r = parseFactor();
      if (r === null) return null;
      v = op === '*' ? v * r : (r === 0 ? null : v / r);
    }
    return v;
  }
  function parseExpr() {
    let v = parseTerm();
    while (v !== null && (peek() === '+' || peek() === '-')) {
      const op = consume();
      const r = parseTerm();
      if (r === null) return null;
      v = op === '+' ? v + r : v - r;
    }
    return v;
  }
  const result = parseExpr();
  if (pos < s.length) return null;
  return Number.isFinite(result) ? result : null;
}

function _parseFormula(formulaStr, position) {
  if (!formulaStr) return null;
  let expr = String(formulaStr).toLowerCase();
  // Replace 'x'-multiplication around parens / spaces with '*'
  expr = expr.replace(/\)\s*x\s*\(/g, ')*(');
  expr = expr.replace(/\)\s*x\s*/g, ')*');
  expr = expr.replace(/\s*x\s*\(/g, '*(');
  expr = expr.replace(/\s+x\s+/g, '*');
  // Replace variable names (longest first to avoid partial-prefix matches).
  const sortedVars = Object.keys(_VAR_MAP).sort((a, b) => b.length - a.length);
  for (const varName of sortedVars) {
    const fieldKey = _VAR_MAP[varName];
    const raw = position[fieldKey];
    const num = (raw === undefined || raw === null || raw === '') ? 0 : parseFloat(raw);
    const safeNum = Number.isFinite(num) ? num : 0;
    expr = expr.split(varName).join(String(safeNum));
  }
  // Normalise " + " spacing
  expr = expr.replace(/\s*\+\s*/g, '+');
  // German thousands-separator inside numeric literals: "1.000" → "1000"
  expr = expr.replace(/(\d)\.(\d{3})\b/g, '$1$2');
  // Final whitelist guard: only digits, operators, parens and decimal points
  if (!/^[\d+\-*/().\s]+$/.test(expr)) return null;
  const result = _safeEval(expr);
  return (result && result > 0) ? result : null;
}

export function calculateWeight(pos, articleName, weightRules /* productSettings */) {
  const r = computeWeight(pos, articleName, weightRules);
  return r ? r.weight : null;
}

/** Felder, nach deren Änderung das Gewicht/1000 neu gerechnet wird. */
export const GEWICHTSFELDER = [
  'material', 'material_thickness', 'width', 'length', 'side_pocket',
  'folds', 'header_size', 'bottom_fold', 'flap', 'bottom_width', 'compound_materials',
];

/**
 * Die Position nach einer Änderung an `feld`: ist es ein Gewichtsfeld und
 * lässt sich das Gewicht rechnen, steht es danach in `weight_per_1000`
 * (als Zahl). Sonst bleibt die Position unverändert — ein von Hand
 * eingetragenes Gewicht wird nur durch einen gerechneten Wert ersetzt.
 *
 * Für „Position hinzufügen" und das Bearbeiten am Angebot und an der AB
 * (seit 2026-10-07); Anfrage und „Neues Angebot" rechnen genauso.
 */
export function mitGewicht(pos, feld, weightRules, articleName = pos.article_name || '') {
  if (!GEWICHTSFELDER.includes(feld)) return pos;
  return gewichtGerechnet(pos, weightRules, articleName);
}

/**
 * Das Gewicht rechnen, unabhängig davon, welches Feld sich geändert hat — für
 * die Auswahl eines Produkts oder Artikels, die alle Felder auf einmal setzt.
 * „Neues Angebot" rechnet an dieser Stelle ebenso (`updatePositionFields`).
 * Ist nichts zu rechnen, bleibt die Position unverändert.
 */
export function gewichtGerechnet(pos, weightRules, articleName = pos.article_name || '') {
  const gewicht = calculateWeight(pos, articleName, weightRules);
  return gewicht !== null ? { ...pos, weight_per_1000: parseFloat(gewicht) } : pos;
}

/**
 * Returns a human-readable, multi-line description of how the weight was
 * (or would be) calculated — used as a tooltip in the position UI.
 * Returns `null` when auto-calculation is not active so callers can hide
 * the tooltip.
 */
export function describeWeightCalculation(pos, articleName, weightRules) {
  if (!weightRules || !weightRules.enabled) return null;
  const r = computeWeight(pos, articleName, weightRules);
  if (!r) {
    // Diagnose why the calculation could not run, so the user understands
    // which input is missing instead of seeing an empty field.
    const missing = [];
    const formulas = weightRules.formulas || [];
    const articleLower = (articleName || '').toLowerCase();
    // Dieselbe Formel wie `computeWeight`: die erste, deren Produkttyp im Namen steht.
    const passend = formulas.find((f) => (f.product_types || []).some((t) => t && articleLower.includes(String(t).toLowerCase())));
    // Die Länge fehlt nur, wenn die Formel sie benutzt - „Pro 1.000 Meter“
    // (Meterware) rechnet nur mit der Breite (seit 2026-11-26). Ohne
    // passende Formel bleibt sie im Hinweis, die Formel ist ja noch offen.
    const formelText = String(passend?.formula || '').toLowerCase();
    const brauchtLaenge = !passend || formelText.includes('länge') || formelText.includes('laenge');
    if (!pos.material) missing.push('Material');
    if (!pos.material_thickness) missing.push('Materialstärke (μm)');
    if (!pos.width) missing.push('Breite');
    if (!pos.length && brauchtLaenge) missing.push('Länge');
    const densities = weightRules.material_densities || [];
    if (pos.material && !densities.find((d) => (d.material || '').toLowerCase() === String(pos.material).toLowerCase())) {
      missing.push(`Dichte für „${pos.material}" in Geschäftsregeln`);
    }
    const hasMatch = Boolean(passend);
    if (!hasMatch && articleName) {
      missing.push(`Formel-Zuordnung für Artikel „${articleName}"`);
    }
    if (missing.length === 0) return 'Auto-Berechnung verfügbar.';
    return `Auto-Berechnung wartet auf:\n• ${missing.join('\n• ')}`;
  }
  const lines = [
    `Formel: ${r.formulaName ? `${r.formulaName} · ` : ''}${r.formula}`,
    `Material: ${r.materialLabel} · Dichte ${r.density} g/cm³`,
    `Stärke: ${r.thicknessUm} μm`,
    `Fläche: ${Math.round(r.areaMm2).toLocaleString('de-DE')} mm²`,
  ];
  if (r.lengthAdjustment) {
    lines.push(`Längen-Zuschlag: +${r.lengthAdjustment} mm (${r.lengthAdjustmentName})`);
  }
  lines.push(`= ${r.weight} kg / 1000 Stk`);
  return lines.join('\n');
}

// Internal: returns full calculation metadata, or null.
function computeWeight(pos, articleName, weightRules) {
  if (!weightRules || !weightRules.enabled) return null;
  const formulas = weightRules.formulas || [];
  const densities = weightRules.material_densities || [];
  const adjustments = weightRules.length_adjustments || [];

  const material = (pos.material || '').toLowerCase().trim();
  const thicknessUm = parseFloat(pos.material_thickness);
  if (!material || !thicknessUm || !Number.isFinite(thicknessUm)) return null;

  const densityRow = densities.find((d) => (d.material || '').toLowerCase() === material);
  const density = densityRow ? parseFloat(densityRow.density) : null;
  if (!density || !Number.isFinite(density)) return null;

  const adjusted = { ...pos };
  const articleLower = (articleName || '').toLowerCase();
  let lengthAdjustment = 0;
  let lengthAdjustmentName = null;
  for (const adj of adjustments) {
    const adjMaterials = (adj.materials || []).map((m) => (m || '').toLowerCase());
    const adjTypes = (adj.product_types || []).map((t) => (t || '').toLowerCase());
    if (adjMaterials.includes(material) && adjTypes.some((t) => t && articleLower.includes(t))) {
      const cur = parseFloat(adjusted.length) || 0;
      const add = parseFloat(adj.add_mm) || 0;
      adjusted.length = cur + add;
      lengthAdjustment = add;
      lengthAdjustmentName = adj.name || adj.id || null;
    }
  }

  let matched = null;
  for (const f of formulas) {
    const ptypes = (f.product_types || []).map((t) => (t || '').toLowerCase());
    if (ptypes.some((t) => t && articleLower.includes(t))) {
      matched = f;
      break;
    }
  }
  if (!matched) return null;

  const areaMm2 = _parseFormula(matched.formula, adjusted);
  if (!areaMm2) return null;

  const thicknessMm = thicknessUm / 1000;
  const volumeCm3 = (areaMm2 * thicknessMm) / 1000;
  const weightPer1000Kg = volumeCm3 * density;
  if (!Number.isFinite(weightPer1000Kg) || weightPer1000Kg <= 0) return null;

  return {
    weight: weightPer1000Kg.toFixed(3),
    formula: matched.formula,
    formulaName: matched.name || null,
    materialLabel: densityRow.label || densityRow.material,
    density,
    thicknessUm,
    areaMm2,
    lengthAdjustment,
    lengthAdjustmentName,
  };
}

/**
 * Der Preis je 1.000 einer RPT-Angabe aus dem Bestellimport (seit 2026-11-25).
 *
 * **Nur der Einkaufspreis** der alten Bestellposition
 * (`purchase_price_per_1000`). Die RPT-Angabe geht an den Lieferanten
 * (Mail der Einkaufsanfrage, Bestell-PDF, CLAUDE.md §5.5g); `price_per_1000`
 * ist an jeder Bestellung der **Verkaufspreis** (Angebot → Bestellung,
 * Einkaufsanfrage → Bestellung, Schnellanlage). Vorher fiel der Import ohne
 * EK auf ihn zurück, und der Lieferant las den Kundenpreis als „letzten
 * Preis“. Ohne EK bleibt der Preis leer; Nummer, Datum und Menge bleiben.
 */
export function rptPreisAusBestellung(poItem) {
  const ek = parseFloat(poItem?.purchase_price_per_1000);
  return ek > 0 ? ek : '';
}
