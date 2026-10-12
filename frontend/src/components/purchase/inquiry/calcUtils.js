// Shared price calculation utilities for PurchaseInquiry components

export const priceCalcOptions = {
  folientyp: [
    '2 KLAPPENBEUTEL', 'FLACHBEUTEL', 'HEADERBEUTEL', 'BODENFALTENBEUTEL',
    'DRUCKVERSCHLUSSBEUTEL', 'FLACHBAHN', 'HAKENBEUTEL', 'HALBSCHLAUCH',
    'POSTBAG', 'SEITENFALTENBEUTEL', 'SEITENTASCHENBEUTEL', 'SPITZBEUTEL',
    'TRICHTERBEUTEL', 'ZUSCHNITTE'
  ],
  material: ['COEX', 'OPP', 'CPP', 'LDPE', 'PE Reg.', 'MDPE', 'Kraft Pap.', 'HDPE'],
  klebverschluss: [
    'OHNE', 'REVERSIBEL', 'PERMANENT', 'SUPER PER.', 'HOTMELT',
    '2x REVERSIBEL', '2x PERMANENT', '2x SÜPER PER.'
  ],
  stanzung: [
    'OHNE', 'mit Euroloch', 'mit Abgesch.Klappe', 'mit Luftloch',
    'Daumenloch.', 'mit Rillung', 'mit griffsloch'
  ],
  druck: ['OHNE', 'GP-05PP', '1 FARBIG BARCODE-LOGO', 'AB 2 FARBE'],
  inlay: ['MIT', 'OHNE']
};

// Reverse-Lookup: welcher Kalk-Wert gehört zu welcher Kategorie?
// Verbundmaterial teilt sich den Material-Pool (User-Entscheidung).
const CALC_VALUE_TO_CATEGORY = Object.entries(priceCalcOptions).reduce((acc, [cat, vals]) => {
  vals.forEach((v) => { acc[v] = cat; });
  return acc;
}, {});

/**
 * Wertet die Option-Mappings eines Templates für einen Item aus.
 *
 * Idee: Für jedes Feld des Templates, dessen Wert im Item gesetzt ist,
 * finde die passende Option und prüfe ihr `calc_mapping`. Ist es gesetzt,
 * ordne es in die richtige Kalk-Kategorie ein.
 *
 * Multiple Material-Werte werden zu `verbund_materialien` (Pool geteilt).
 *
 * @returns {object|null} - pro Kategorie der passende Kalk-Wert, oder null wenn keine Mappings greifen
 */
export const extractTemplateCalcValues = (item, templatesMap) => {
  const tplId = item?.template_id;
  if (!tplId || !templatesMap) return null;
  const template = templatesMap[tplId];
  if (!template) return null;
  const values = item.template_values || {};
  if (!template.fields?.length) return null;

  const out = {
    folientyp: null,
    material: null,
    verbund_materialien: [],
    klebverschluss: null,
    stanzung: null,
    druck: null,
    inlay: null,
  };
  let hasAnyMapping = false;

  for (const field of template.fields) {
    const rawValue = values[field.key];
    if (rawValue === undefined || rawValue === null || rawValue === '') continue;
    const selectedValues = Array.isArray(rawValue) ? rawValue : [rawValue];

    for (const sel of selectedValues) {
      const option = (field.options || []).find((o) => o.value === sel);
      if (!option?.calc_mapping) continue;
      const category = CALC_VALUE_TO_CATEGORY[option.calc_mapping];
      if (!category) continue;
      hasAnyMapping = true;

      if (category === 'material') {
        // Erste Material-Option wird Hauptmaterial, weitere landen in Verbundmaterial.
        if (!out.material) out.material = option.calc_mapping;
        else out.verbund_materialien.push({ material: option.calc_mapping, staerke: '' });
      } else if (!out[category]) {
        out[category] = option.calc_mapping;
      }
    }
  }

  return hasAnyMapping ? out : null;
};

export const buildItemCalcDefaults = (item, salesItem, calc, mappings, printCosts, supplierFobToDap, templatesMap) => {
  const { materialMappings, druckMappings, folientypMappings } = mappings;
  const rm = (maps, val, fb) => { if (!val || !maps?.length) return fb; const m = maps.find(x => (x.product_types || []).includes(val)); return m ? m.calc_type : fb; };

  // Template-Option-Mappings haben Vorrang vor Business-Regeln.
  // Sobald das Item ein Template mit Mappings hat, werden ALLE Business-Regel-
  // Lookups für dieses Item deaktiviert (User-Entscheidung 2c).
  const tplCalc = extractTemplateCalcValues(item, templatesMap)
    || extractTemplateCalcValues(salesItem, templatesMap);
  const useTemplates = !!tplCalc;
  // Wenn Template greift, wird rm() zum Fallback-Value ohne Mapping-Lookup.
  const lookup = (maps, val, fb) => (useTemplates ? fb : rm(maps, val, fb));

  const mat = item.material || salesItem?.material;
  const cc = item.color_count || salesItem?.color_count;
  const artName = (salesItem?.article_name || item.article_name || '').toLowerCase();

  let druckkosten = calc?.druckkosten || '';
  const resolvedDruck = calc?.druck || tplCalc?.druck || lookup(druckMappings, cc, cc > 0 ? 'AB 2 FARBE' : 'OHNE');
  if (!druckkosten && resolvedDruck && printCosts?.length > 0) {
    const costMatch = printCosts.find(d => d.print_type === resolvedDruck);
    if (costMatch?.cost > 0) druckkosten = costMatch.cost;
  }

  const verbundMat = calc?.verbund_materialien || (() => {
    // Priorität 1: Template-Mapping (Multi-Material-Optionen)
    if (tplCalc?.verbund_materialien?.length) return tplCalc.verbund_materialien;
    const cm = item.compound_materials || salesItem?.compound_materials || [];
    if (!cm.length) return [];
    return cm.map(vm => ({
      material: lookup(materialMappings, vm.material, (vm.material || '').toUpperCase()),
      staerke: vm.thickness || ''
    }));
  })();

  return {
    position_number: item.position_number,
    article_name: salesItem?.article_name || salesItem?.variant_number || item.article_name || item.variant_number || '',
    folientyp: calc?.folientyp || tplCalc?.folientyp || lookup(folientypMappings, artName, ''),
    material: calc?.material || tplCalc?.material || lookup(materialMappings, mat, (mat || '').toUpperCase()),
    material_staerke: calc?.material_staerke || item.material_thickness || salesItem?.material_thickness || '',
    verbund_materialien: verbundMat,
    klebverschluss: calc?.klebverschluss || tplCalc?.klebverschluss || '',
    stanzung: calc?.stanzung || tplCalc?.stanzung || 'OHNE',
    druck: resolvedDruck,
    inlay: calc?.inlay || tplCalc?.inlay || 'OHNE',
    masse_breite: calc?.masse_breite || item.width || salesItem?.width || '',
    masse_laenge: calc?.masse_laenge || item.length || salesItem?.length || '',
    masse_breite_unten: calc?.masse_breite_unten || item.bottom_width || salesItem?.bottom_width || '',
    masse_bodenfalte: calc?.masse_bodenfalte || item.bottom_fold || salesItem?.bottom_fold || '',
    masse_header: calc?.masse_header || item.header_size || salesItem?.header_size || '',
    masse_seitentasche: calc?.masse_seitentasche || item.side_pocket || salesItem?.side_pocket || '',
    masse_falten: calc?.masse_falten || item.folds || salesItem?.folds || '',
    masse_klappe: calc?.masse_klappe || item.flap || salesItem?.flap || '',
    verschnitt: calc?.verschnitt || false,
    verschnitt_wert: calc?.verschnitt_wert || '',
    quotation: calc?.quotation || item.purchase_price_per_1000 || salesItem?.purchase_price_per_1000 || '',
    menge: calc?.menge || item.quantity || salesItem?.quantity || '',
    fob_zu_dap: calc?.fob_zu_dap ?? supplierFobToDap,
    druckkosten: druckkosten,
    extra_beutel: calc?.extra_beutel || false, extra_beutel_wert: calc?.extra_beutel_wert || '',
    seitentasche: calc?.seitentasche || !!(item.side_pocket || salesItem?.side_pocket), seitentasche_wert: calc?.seitentasche_wert || String(item.side_pocket || salesItem?.side_pocket || ''),
    bodenfalte: calc?.bodenfalte || !!(item.bottom_fold || salesItem?.bottom_fold), bodenfalte_wert: calc?.bodenfalte_wert || String(item.bottom_fold || salesItem?.bottom_fold || ''),
    falten: calc?.falten || !!(item.folds || salesItem?.folds), falten_wert: calc?.falten_wert || String(item.folds || salesItem?.folds || ''),
    header: calc?.header || !!(item.header_size || salesItem?.header_size), header_wert: calc?.header_wert || String(item.header_size || salesItem?.header_size || ''),
    breite_unten: calc?.breite_unten || !!(item.bottom_width || salesItem?.bottom_width), breite_unten_wert: calc?.breite_unten_wert || String(item.bottom_width || salesItem?.bottom_width || ''),
    rpt_infos: salesItem?.rpt_infos || item.rpt_infos || [],
    rpt_klebverschluss: calc?.rpt_klebverschluss || ((calc?.klebverschluss || tplCalc?.klebverschluss) && (calc?.klebverschluss || tplCalc?.klebverschluss) !== 'OHNE' ? 'Ja' : 'Nein'),
    rpt_druck: calc?.rpt_druck || ((resolvedDruck && resolvedDruck !== 'OHNE') ? 'Ja' : 'Nein'),
    rpt_material: calc?.rpt_material || (calc?.material || tplCalc?.material || lookup(materialMappings, mat, (mat || '').toUpperCase())),
    rpt_verbundmaterial: calc?.rpt_verbundmaterial || (verbundMat.length > 0 ? 'Ja' : 'Nein'),
    rpt_ek_preis: calc?.rpt_ek_preis || (salesItem?.rpt_infos || item.rpt_infos || [])[0]?.price_per_1000 || '',
    rpt_menge_val: calc?.rpt_menge_val || (salesItem?.rpt_infos || item.rpt_infos || [])[0]?.quantity || ''
  };
};

// Zahl als Text mit Komma fuer den Make-Webhook: "12,5", ganze Zahlen "12",
// leer "0". Seit 2026-09-28 fuer jede Zahl der Preiskalkulation, vorher nur
// fuer druckkosten und extra_beutel_wert - der Rest ging als Zahl mit Punkt.
export const kommaText = (val) => (parseFloat(val) || 0).toString().replace('.', ',');
const kommaGanz = (val) => String(parseInt(val) || 0);

export const buildCalcPayload = (item, calc, extraBeutelThresholds = []) => {
  if (!calc) return null;
  return {
    position_number: item.position_number,
    article_name: item.article_name || item.variant_number || '',
    folientyp: calc.folientyp || '',
    material: calc.material || '',
    material_staerke: kommaText(calc.material_staerke),
    verbund_materialien: (calc.verbund_materialien || []).map(vm => ({ material: vm.material, staerke: kommaText(vm.staerke) })),
    klebverschluss: calc.klebverschluss || '',
    stanzung: calc.stanzung || '',
    druck: calc.druck || '',
    inlay: calc.inlay || '',
    masse_breite: kommaText(calc.masse_breite),
    masse_laenge: kommaText(calc.masse_laenge),
    masse_breite_unten: kommaText(calc.masse_breite_unten),
    masse_bodenfalte: kommaText(calc.masse_bodenfalte),
    masse_header: kommaText(calc.masse_header),
    masse_seitentasche: kommaText(calc.masse_seitentasche),
    masse_falten: kommaText(calc.masse_falten),
    masse_klappe: kommaText(calc.masse_klappe),
    verschnitt: calc.verschnitt || false,
    verschnitt_wert: calc.verschnitt ? kommaText(calc.verschnitt_wert) : '0',
    quotation: kommaText(calc.quotation),
    menge: kommaGanz(calc.menge),
    fob_zu_dap: calc.fob_zu_dap || false,
    druckkosten: kommaText(calc.druckkosten),
    extra_beutel: calc.extra_beutel || false,
    extra_beutel_wert: calc.extra_beutel ? applyExtraBeutelRule(calc.extra_beutel_wert, extraBeutelThresholds) : "0",
    seitentasche: calc.seitentasche || false,
    seitentasche_wert: calc.seitentasche ? kommaText(calc.seitentasche_wert) : '0',
    bodenfalte: calc.bodenfalte || false,
    bodenfalte_wert: calc.bodenfalte ? kommaText(calc.bodenfalte_wert) : '0',
    falten: calc.falten || false,
    falten_wert: calc.falten ? kommaText(calc.falten_wert) : '0',
    header: calc.header || false,
    header_wert: calc.header ? kommaText(calc.header_wert) : '0',
    breite_unten: calc.breite_unten || false,
    breite_unten_wert: calc.breite_unten ? kommaText(calc.breite_unten_wert) : '0',
    // RPT-Info
    rpt_menge_1: kommaText(calc.rpt_menge_val),
    rpt_ek_preis: kommaText(calc.rpt_ek_preis),
    rpt_material: calc.rpt_material || '',
    rpt_klebverschluss: calc.rpt_klebverschluss || '',
    rpt_druck: calc.rpt_druck || '',
    rpt_verbundmaterial: calc.rpt_verbundmaterial || ''
  };
};

export const loadCalcMappings = async (apiClient) => {
  let printCosts = [], materialMappings = [], druckMappings = [], folientypMappings = [], extraBeutelThresholds = [];
  let templatesMap = {};
  try {
    const [rulesRes, templatesRes] = await Promise.all([
      // Ohne Regeln rechnet die Kalkulation mit leeren Zuordnungen weiter; ohne
      // Leserecht Einkauf fehlen sie im Auszug ohnehin. Die Templates kommen
      // trotzdem, sie haengen nicht an den Regeln.
      apiClient.get('/business-rules/forms').catch(() => ({ data: null })),
      apiClient.get('/product-templates', { params: { include_inactive: false } }).catch(() => ({ data: [] })),
    ]);
    const r = rulesRes.data || {};
    if (r?.print_cost_defaults?.enabled && r.print_cost_defaults.costs) printCosts = r.print_cost_defaults.costs;
    if (r?.material_mapping?.enabled && r.material_mapping.mappings) materialMappings = r.material_mapping.mappings;
    if (r?.druck_mapping?.enabled && r.druck_mapping.mappings) druckMappings = r.druck_mapping.mappings;
    if (r?.folientyp_mapping?.enabled && r.folientyp_mapping.mappings) folientypMappings = r.folientyp_mapping.mappings;
    if (r?.extra_beutel_rules?.enabled && r.extra_beutel_rules.thresholds) extraBeutelThresholds = r.extra_beutel_rules.thresholds;

    (templatesRes.data || []).forEach((t) => { templatesMap[t.id] = t; });
  } catch { /* defaults remain empty */ }
  return {
    printCosts, extraBeutelThresholds, templatesMap,
    mappings: { materialMappings, druckMappings, folientypMappings }
  };
};

/**
 * Apply extra beutel threshold rule:
 * Sort thresholds descending by schwellenwert.
 * Find first threshold where inputValue > schwellenwert.
 * Return the mapped wert as comma-formatted string.
 * If no threshold matches, return the original value as comma-formatted string.
 */
export const applyExtraBeutelRule = (inputValue, thresholds) => {
  const val = parseFloat(inputValue) || 0;
  if (!thresholds || thresholds.length === 0) return val.toString().replace('.', ',');
  const sorted = [...thresholds].sort((a, b) => b.schwellenwert - a.schwellenwert);
  for (const t of sorted) {
    if (val > t.schwellenwert) {
      return t.wert.toString().replace('.', ',');
    }
  }
  return val.toString().replace('.', ',');
};

// Die Make.com-URL stand bis 2026-09-09 hier — und damit im Browser-Bundle,
// also bei jedem, der die Seite je geladen hat. Eine Webhook-URL ist ein
// Zugangsdatum: wer sie kennt, loest das Szenario aus und verbraucht das
// Kontingent. Der Aufruf laeuft jetzt ueber das Backend (AUDIT.md #2), die
// URL steht dort in `MAKE_PRICECALC_WEBHOOK_URL`.
export const PRICE_CALC_ENDPOINT = '/price-calculations/webhook';
