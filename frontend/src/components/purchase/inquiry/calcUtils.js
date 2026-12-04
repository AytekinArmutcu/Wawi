// Shared price calculation utilities for PurchaseInquiry components
import { angeboteneSpezifikation, druckSchluessel, volleIdentitaet } from '../../../utils/preiszeilen';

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

// ── Maße mit Haken (seit 2026-12-04) ──
//
// Seitentasche, Bodenfalte, Falten, Header, Breite unten und Klappe stehen im
// Dialog als Haken mit Zahl. Im Payload gibt es sie zweimal: als Schalter mit
// `…_wert` und als `masse_…` - und **Make rechnet mit `masse_…`**. Bis
// 2026-12-04 kam `masse_…` beim Öffnen aus dem Produkt und änderte sich nie:
// wer die Seitentasche abwählte und Falten ergänzte, bekam trotzdem die
// Seitentasche gerechnet und keine Falten. Jetzt gibt es eine Quelle, Haken
// und Zahl; `masse_…` wird beim Senden daraus gebildet (`massFelder`).
export const MASS_OPTIONEN = [
  { key: 'seitentasche', wert: 'seitentasche_wert', masse: 'masse_seitentasche', quelle: 'side_pocket', label: 'Seitentasche' },
  { key: 'bodenfalte', wert: 'bodenfalte_wert', masse: 'masse_bodenfalte', quelle: 'bottom_fold', label: 'Bodenfalte' },
  { key: 'falten', wert: 'falten_wert', masse: 'masse_falten', quelle: 'folds', label: 'Falten' },
  { key: 'header', wert: 'header_wert', masse: 'masse_header', quelle: 'header_size', label: 'Header' },
  { key: 'breite_unten', wert: 'breite_unten_wert', masse: 'masse_breite_unten', quelle: 'bottom_width', label: 'Breite Unten' },
  // Die Klappe hatte bis 2026-12-04 kein Feld im Dialog; im Payload steht sie
  // nur als `masse_klappe` (kein Schalter - Make kennt keinen).
  { key: 'klappe', wert: 'klappe_wert', masse: 'masse_klappe', quelle: 'flap', label: 'Klappe' },
];

/** Steht `feld` in einer gespeicherten Kalkulation? Dann gilt es, auch als
 *  `false` oder leer - ein abgewählter Haken kommt sonst beim nächsten Öffnen
 *  aus dem Produkt zurück. */
const gespeichert = (calc, feld) => calc !== null && typeof calc === 'object'
  && calc[feld] !== undefined && calc[feld] !== null;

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

  // Gespeicherte Druckkosten gelten, auch geleerte; die Vorgabe der
  // Geschäftsregeln nur, solange noch nichts gespeichert ist.
  const druckkostenGespeichert = gespeichert(calc, 'druckkosten');
  let druckkosten = druckkostenGespeichert ? calc.druckkosten : '';
  const resolvedDruck = calc?.druck || tplCalc?.druck || lookup(druckMappings, cc, cc > 0 ? 'AB 2 FARBE' : 'OHNE');
  if (!druckkostenGespeichert && resolvedDruck && printCosts?.length > 0) {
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

  // Haken und Zahl je Maß: gespeichert geht vor (auch ein abgewählter Haken),
  // sonst aus dem Produkt. Die Zahl fällt bei leerem Wert auf das Produkt
  // zurück - wer den Haken wieder setzt, muss sie nicht neu tippen.
  const massOptionen = {};
  MASS_OPTIONEN.forEach(({ key, wert, quelle }) => {
    const ausProdukt = item[quelle] || salesItem?.[quelle];
    massOptionen[key] = gespeichert(calc, key) ? !!calc[key] : !!ausProdukt;
    massOptionen[wert] = calc?.[wert] || String(ausProdukt || '');
  });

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
    verschnitt: calc?.verschnitt || false,
    verschnitt_wert: calc?.verschnitt_wert || '',
    quotation: calc?.quotation || item.purchase_price_per_1000 || salesItem?.purchase_price_per_1000 || '',
    menge: calc?.menge || item.quantity || salesItem?.quantity || '',
    fob_zu_dap: calc?.fob_zu_dap ?? supplierFobToDap,
    druckkosten: druckkosten,
    extra_beutel: calc?.extra_beutel || false, extra_beutel_wert: calc?.extra_beutel_wert || '',
    ...massOptionen,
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

/** Die `masse_…`-Felder des Payloads aus Haken und Zahl (`MASS_OPTIONEN`):
 *  mit Haken die Zahl, ohne „0“. */
export const massFelder = (calc) => Object.fromEntries(
  MASS_OPTIONEN.map(({ key, wert, masse }) => [masse, calc?.[key] ? kommaText(calc[wert]) : '0']),
);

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
    // Dieselben Maße wie die Haken darunter - Make rechnet mit diesen Feldern.
    ...massFelder(calc),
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

// ── Kalkulationswerte je Preiszeile (seit 2026-11-27, CLAUDE.md §5.4) ──
//
// Eine Preiszeile (`item.variants[i]`) ist über Material, Stärke, Verbund und
// Menge bestimmt - daran finden PDF, Freigabe, Bestellung und
// `variantenZuStaffeln` sie wieder. Der Dialog „Alle kalkulieren“ schrieb bis
// 2026-11-27 seine Eingaben (Kalkulationsnamen wie „PE Reg.“, Stärke und Menge
// als Text) in genau diese Felder. Seitdem stehen sie getrennt unter
// `price_calculation.eingaben` der Zeile; die Zeile selbst bekommt aus dem
// Dialog nur die Quotation als EK (`purchase_price_per_1000`, als Zahl) und
// das Ergebnis.

/** Die Kalkulationseingaben einer Zeile, in dieser Form gespeichert. */
export const ZEILEN_EINGABEN = ['material', 'material_staerke', 'verbund_materialien', 'menge', 'quotation'];

const istObjekt = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);

/** Kalkulationsmaterial über die Material-Zuordnung der Geschäftsregeln
 *  (dieselbe wie `buildItemCalcDefaults`). Ohne Zuordnung der gleichnamige
 *  Kalkulationswert („ldpe“ → „LDPE“) - so belegte der Dialog bis 2026-11-27
 *  vor, und ohne das müsste man ohne gepflegte Zuordnung jede Zeile von Hand
 *  wählen. Sonst leer. Das ist nur eine Vorbelegung der Kalkulation; an der
 *  Preiszeile ändert sie nichts. */
export const kalkulationsMaterial = (materialMappings, material) => {
  if (!material) return '';
  const treffer = (materialMappings || []).find((m) => (m.product_types || []).includes(material));
  if (treffer && priceCalcOptions.material.includes(treffer.calc_type)) return treffer.calc_type;
  const gross = String(material).trim().toUpperCase();
  return priceCalcOptions.material.find((m) => m.toUpperCase() === gross) || '';
};

/** Zahl aus einer Eingabe („12,5“ und „12.5“); leer oder unlesbar: `null`. */
export const eingabeZahl = (wert) => {
  if (typeof wert === 'number') return Number.isFinite(wert) ? wert : null;
  const text = String(wert ?? '').trim().replace(',', '.');
  if (!text) return null;
  const n = Number(text);
  return Number.isFinite(n) ? n : null;
};

const leerWenn = (wert) => (wert === null || wert === undefined ? '' : wert);

/**
 * Die Kalkulationseingaben einer Preiszeile für den Dialog.
 *
 * Gespeicherte Eingaben (`price_calculation.eingaben`) gehen vor; die
 * Quotation kommt trotzdem aus dem EK der Zeile, wenn er gesetzt ist - er ist
 * der Preis des Lieferanten und kann seit der letzten Kalkulation in der
 * Tabelle geändert worden sein. Ohne gespeicherte Eingaben: Material und
 * Verbund über die Zuordnung, für Zeilen des Hauptmaterials (Schlüssel wie die
 * Basiszeile) ersatzweise das Kalkulationsmaterial der Position; Stärke, Menge
 * und EK aus der Zeile.
 *
 * @param {object} zeile  die Preiszeile
 * @param {object} form   die Kalkulationswerte der Position (`buildItemCalcDefaults`)
 * @param {Array} materialMappings  `business_rules.material_mapping.mappings`
 * @param {boolean} istHauptmaterial  Zeile gehört zum Hauptmaterial der Position
 */
export const zeilenEingaben = (zeile, form, materialMappings, istHauptmaterial = false) => {
  const ek = zeile?.purchase_price_per_1000;
  const alt = zeile?.price_calculation?.eingaben;
  // Ohne eigene Stärke die der Position: bis 2026-12-04 ging sie in dem Fall
  // still raus, während das Feld leer aussah. Jetzt steht sie im Feld, und
  // geschickt wird, was dort steht (`zeilenPayload`).
  const positionsStaerke = form?.material_staerke;
  if (istObjekt(alt)) {
    return {
      material: alt.material || '',
      material_staerke: leerWenn(alt.material_staerke ?? positionsStaerke),
      verbund_materialien: (Array.isArray(alt.verbund_materialien) ? alt.verbund_materialien : [])
        .filter(istObjekt)
        .map((vm) => ({ material: vm.material || '', staerke: leerWenn(vm.staerke) })),
      menge: leerWenn(alt.menge),
      quotation: leerWenn(ek ?? alt.quotation),
    };
  }
  const gueltig = (wert) => (priceCalcOptions.material.includes(wert) ? wert : '');
  const hauptVerbund = istHauptmaterial ? (form?.verbund_materialien || []) : [];
  return {
    material: kalkulationsMaterial(materialMappings, zeile?.material)
      || (istHauptmaterial ? gueltig(form?.material) : ''),
    material_staerke: leerWenn(zeile?.material_thickness ?? positionsStaerke),
    verbund_materialien: (zeile?.compound_materials || []).filter(istObjekt).map((cm, ci) => ({
      material: kalkulationsMaterial(materialMappings, cm.material) || gueltig(hauptVerbund[ci]?.material),
      staerke: leerWenn(cm.thickness),
    })),
    menge: leerWenn(zeile?.quantity),
    quotation: leerWenn(ek),
  };
};

/** Ist die Zeile kalkulierbar? Kalkulationsmaterial, Menge und Quotation. */
export const zeilenEingabenVollstaendig = (eingaben) => (
  !!eingaben?.material && !!eingabeZahl(eingaben.menge) && !!eingabeZahl(eingaben.quotation)
);

// ── Druck je Preiszeile (seit 2026-11-27, Preis je Kombination) ──
//
// Preiszeilen gibt es je Material × Druck × Menge. Vom Druck hängen im
// Payload `druck` (Kalkulationswert aus der Druck-Zuordnung der
// Geschäftsregeln), `druckkosten` (Vorgabe je Kalkulationsdruck) und
// `rpt_druck` (Ja/Nein) ab. Bis 2026-11-27 kamen alle drei für jede Zeile aus
// der Position.

/** Kalkulationsdruck zu Druckseiten und Farbanzahl - dieselbe Zuordnung wie
 *  `buildItemCalcDefaults` (über die Farbanzahl; „kein Druck“ = OHNE). */
export const kalkulationsDruck = (druckMappings, quelle) => {
  const ohne = !quelle?.print_sides || quelle.print_sides === 'none';
  const cc = ohne && quelle?.print_sides === 'none' ? null : quelle?.color_count;
  if (!cc) return 'OHNE';
  const treffer = (druckMappings || []).find((m) => (m.product_types || []).includes(cc));
  if (treffer) return treffer.calc_type;
  return cc > 0 ? 'AB 2 FARBE' : 'OHNE';
};

/**
 * Die Druckwerte des Payloads für eine Preiszeile, oder `null`, wenn die
 * Werte der Position gelten: bei einer Altzeile (Druck als Joker, rechnet wie
 * bisher) und bei einer Zeile mit dem Hauptdruck der Position (dort gelten
 * die im Dialog eingestellten Werte der Position). Sonst Kalkulationsdruck
 * der Zeile, seine Druckkosten-Vorgabe und `rpt_druck`.
 *
 * @param {object} zeile           die Preiszeile
 * @param {object} position        die Position (Hauptdruck)
 * @param {Array}  druckMappings   `business_rules.druck_mapping.mappings`
 * @param {Array}  printCosts      `business_rules.print_cost_defaults.costs`
 */
export const zeilenDruck = (zeile, position, druckMappings = [], printCosts = []) => {
  if (!istObjekt(zeile) || !volleIdentitaet(zeile)) return null;
  if (druckSchluessel(zeile) === druckSchluessel(angeboteneSpezifikation(position))) return null;
  const druck = kalkulationsDruck(druckMappings, zeile);
  const kosten = (printCosts || []).find((d) => d.print_type === druck);
  return {
    druck,
    druckkosten: kosten?.cost > 0 ? kosten.cost : '',
    rpt_druck: druck && druck !== 'OHNE' ? 'Ja' : 'Nein',
  };
};

/** Payload an den Webhook für eine Zeile: die Werte der Position, Material,
 *  Stärke, Verbund, Menge und Quotation aus den Kalkulationseingaben, der
 *  Druck aus `druck` (`zeilenDruck`, sonst der der Position). Format wie
 *  bisher (Komma-Text, CLAUDE.md §7).
 *
 *  **Geschickt wird, was in den Feldern der Zeile steht** (seit 2026-12-04):
 *  kein stiller Rückfall auf Stärke oder Quotation der Position. Den Rückfall
 *  gibt es als sichtbare Vorbelegung in `zeilenEingaben`. */
export const zeilenPayload = (form, eingaben, extraBeutelThresholds = [], druck = null) => ({
  ...buildCalcPayload(form, form, extraBeutelThresholds),
  material: eingaben.material || '',
  material_staerke: kommaText(eingaben.material_staerke),
  verbund_materialien: (eingaben.verbund_materialien || []).map((vm) => ({ material: vm.material, staerke: kommaText(vm.staerke) })),
  menge: String(parseInt(eingaben.menge) || 0),
  quotation: kommaText(eingaben.quotation),
  ...(druck ? {
    druck: druck.druck || '',
    druckkosten: kommaText(druck.druckkosten),
    rpt_druck: druck.rpt_druck || '',
  } : {}),
});

/** Entfernt `_variants` und `_itemIndex` - auch verschachtelt. Bis 2026-11-27
 *  legte jeder Lauf eine Kopie aller Zeilen in jede Zeile (Faktor 4 je Lauf). */
export const ohneVerschachtelung = (wert) => {
  if (Array.isArray(wert)) return wert.map(ohneVerschachtelung);
  if (!istObjekt(wert)) return wert;
  const aus = {};
  Object.entries(wert).forEach(([k, v]) => {
    if (k === '_variants' || k === '_itemIndex') return;
    aus[k] = ohneVerschachtelung(v);
  });
  return aus;
};

/** Die gespeicherte Form der Eingaben: Zahlen als Zahlen, leer als `null`. */
const eingabenZumSpeichern = (eingaben) => ({
  material: eingaben.material || null,
  material_staerke: eingabeZahl(eingaben.material_staerke),
  verbund_materialien: (eingaben.verbund_materialien || []).map((vm) => ({
    material: vm.material || null, staerke: eingabeZahl(vm.staerke),
  })),
  menge: eingabeZahl(eingaben.menge) === null ? null : Math.trunc(eingabeZahl(eingaben.menge)),
  quotation: eingabeZahl(eingaben.quotation),
});

/**
 * Die Zeile, wie sie nach einem Lauf gespeichert wird: Identität unverändert
 * (auch eine Zeile ohne Menge bleibt ohne Menge - die Menge der Kalkulation
 * steht in `eingaben.menge`), EK = Quotation (als Zahl), bei Erfolg
 * `price_calculation` = gemeinsame Kalkulationswerte der Position (ohne die
 * fünf Zeilenfelder, mit dem Druck der Zeile aus `druck`) + `eingaben` +
 * `result`. Bei einem Fehler bleibt die bisherige Kalkulation stehen.
 */
export const kalkulierteZeile = (zeile, form, eingaben, ergebnis, druck = null) => {
  const ek = eingabeZahl(eingaben?.quotation);
  const gemeinsam = ohneVerschachtelung(form || {});
  ZEILEN_EINGABEN.forEach((k) => { delete gemeinsam[k]; });
  // Mit eigenem Druck (`zeilenDruck`) steht der der Zeile in der Kalkulation.
  if (druck) Object.assign(gemeinsam, druck);
  const erfolgreich = ergebnis && !ergebnis.error;
  return {
    ...zeile,
    purchase_price_per_1000: ek ?? zeile.purchase_price_per_1000 ?? null,
    price_calculation: erfolgreich
      ? { ...gemeinsam, eingaben: eingabenZumSpeichern(eingaben), result: ergebnis }
      : ohneVerschachtelung(zeile.price_calculation ?? null),
  };
};

/**
 * Die Kalkulationswerte der **Position**, wie der letzte Lauf sie geschickt
 * hat - für das nächste Öffnen des Dialogs und für die Ansicht.
 *
 * Mit Preiszeilen speichert der Dialog nur die Zeilen (`save_item_variants`);
 * die Werte der Position (Folientyp, Stanzung, Maße, Haken …) stehen dabei in
 * der Kalkulation jeder Zeile, `item.price_calculation` bleibt, wie es war.
 * Bis 2026-12-04 las die Seite trotzdem nur `item.price_calculation`: nach
 * jedem Lauf standen wieder die Vorgaben da, und ein zweiter Klick schickte
 * das Unangepasste.
 *
 * Quelle ist eine Zeile, die mit den Werten der Position gerechnet wurde
 * (Altzeile oder Hauptdruck, bevorzugt die Basiszeile). Gibt es nur Zeilen
 * mit eigenem Druck (`zeilenDruck`), kommen Druck, Druckkosten und
 * `rpt_druck` nicht von dort. Ohne kalkulierte Zeile `null` - dann gilt
 * `item.price_calculation`.
 *
 * @param {object} position  die Position (Hauptdruck)
 * @param {Array}  zeilen    ihre Preiszeilen
 */
export const positionsKalkulation = (position, zeilen = []) => {
  const kalkuliert = (zeilen || []).filter((z) => istObjekt(z) && istObjekt(z.price_calculation));
  if (!kalkuliert.length) return null;
  const hauptdruck = druckSchluessel(angeboteneSpezifikation(position || {}));
  const wiePosition = (z) => !volleIdentitaet(z) || druckSchluessel(z) === hauptdruck;
  const quelle = kalkuliert.find((z) => z.is_base && wiePosition(z))
    || kalkuliert.find(wiePosition) || kalkuliert[0];
  const werte = ohneVerschachtelung(quelle.price_calculation);
  ['eingaben', 'result', ...ZEILEN_EINGABEN].forEach((k) => { delete werte[k]; });
  if (!wiePosition(quelle)) ['druck', 'druckkosten', 'rpt_druck'].forEach((k) => { delete werte[k]; });
  return Object.keys(werte).length ? werte : null;
};

// Die Make.com-URL stand bis 2026-09-09 hier — und damit im Browser-Bundle,
// also bei jedem, der die Seite je geladen hat. Eine Webhook-URL ist ein
// Zugangsdatum: wer sie kennt, loest das Szenario aus und verbraucht das
// Kontingent. Der Aufruf laeuft jetzt ueber das Backend (AUDIT.md #2), die
// URL steht dort in `MAKE_PRICECALC_WEBHOOK_URL`.
export const PRICE_CALC_ENDPOINT = '/price-calculations/webhook';
