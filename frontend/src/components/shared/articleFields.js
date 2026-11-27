/**
 * Welche Felder ein Produkt hat, und wie daraus eine Angebotsposition wird.
 *
 * Das Produkt (`articles`) legt fest, welche Zusatzmaße es kennt
 * (`has_bottom_width`, `has_header` …) und ob Material, Druck und Länge überhaupt
 * erfasst werden (`has_material`, `has_printing`, `has_length`). Alles Weitere steht im
 * Produkt-Template (CLAUDE.md §5.1).
 *
 * Bis 2026-10-07 zeigte „Position hinzufügen" auf der Angebotsseite alle
 * Zusatzmaße fest verdrahtet und lud das Template gar nicht: die neue Position
 * kam ohne `template_values` an, PDF und Mail ohne die Template-Felder. Die
 * Regel steht deshalb einmal hier und wird von diesem Dialog, vom
 * Bearbeiten-Modus der Position (`QuoteItemCard`) und von
 * `PositionSpecifications` benutzt.
 *
 * Keine Importe: `tests/test_angebot_position_produktfelder.py` lädt die
 * Datei über Node (`tests/_node.js_aufrufen`).
 */

/** Zusatzmaße in Anzeigereihenfolge, mit dem Schalter am Produkt. */
export const ZUSATZMASSE = [
  { key: 'bottom_width', flag: 'has_bottom_width', label: 'Breite unten (mm)' },
  { key: 'bottom_fold', flag: 'has_bottom_fold', label: 'Bodenfalte (mm)' },
  { key: 'header_size', flag: 'has_header', label: 'Header (mm)' },
  { key: 'side_pocket', flag: 'has_side_pocket', label: 'Seitentasche (mm)' },
  { key: 'folds', flag: 'has_folds', label: 'Falten (mm)' },
  { key: 'flap', flag: 'has_flap', label: 'Klappe (mm)' },
];

/** Leer, `null` und 0 gelten als „keine Angabe" — wie im Fingerprint (§5.2). */
const gesetzt = (wert) =>
  wert !== null && wert !== undefined && wert !== '' && Number(wert) !== 0;

/**
 * Die Zusatzmaße, die zu zeigen sind.
 *
 * Ohne `position` (neue Position) nur die, die das Produkt hat. Mit
 * `position` (Bearbeiten) zusätzlich jedes Maß, das dort schon einen Wert
 * trägt — ein Altbeleg, dessen Produkt das Maß inzwischen abgeschaltet hat,
 * druckt den Wert weiter, also muss er sichtbar und änderbar bleiben.
 */
export const zusatzmasse = (article, position = null) =>
  ZUSATZMASSE.filter((m) =>
    Boolean(article && article[m.flag]) || Boolean(position && gesetzt(position[m.key])));

/** Material erfassen? Am Produkt standardmäßig an (`models/article.py`). */
export const hatMaterial = (article) => !article || article.has_material !== false;

/** Druck erfassen? Am Produkt standardmäßig an. */
export const hatDruck = (article) => !article || article.has_printing !== false;

/**
 * Länge erfassen? Am Produkt standardmäßig an (`has_length`, seit 2026-11-26);
 * Meterware (Folie auf Rolle) schaltet sie ab, dort zählt nur die Breite.
 * Ohne Produkt an. Trägt die Position schon eine Länge, bleibt das Feld
 * sichtbar — dieselbe Regel wie bei `zusatzmasse`: der Wert wird weiter
 * gedruckt, also muss er sichtbar und änderbar bleiben. Nichts wird geleert.
 */
export const hatLaenge = (article, position = null) =>
  !article || article.has_length !== false || Boolean(position && gesetzt(position.length));

/**
 * Template-Felder einer neuen Position.
 *
 * Wie `InquiryPositionForm`: ohne Artikel die Vorgabewerte des Templates, mit
 * Artikel dessen gespeicherte Werte samt Template-Version — sonst bekäme ein
 * bestehender Artikel andere Werte als die, unter denen er angelegt wurde.
 */
export const templateVorbelegung = (template, variant = null) => {
  if (variant && variant.template_values && typeof variant.template_values === 'object') {
    return {
      template_id: variant.template_id || (template ? template.id : null),
      template_version: variant.template_version || (template ? template.version : null),
      template_values: { ...variant.template_values },
    };
  }
  if (!template) return { template_id: null, template_version: null, template_values: {} };
  const werte = {};
  (template.fields || []).forEach((f) => {
    if (f.default_value !== null && f.default_value !== undefined) werte[f.key] = f.default_value;
  });
  return { template_id: template.id, template_version: template.version, template_values: werte };
};

const zahl = (wert) => {
  if (wert === null || wert === undefined || wert === '') return null;
  const n = parseFloat(String(wert).replace(',', '.'));
  return Number.isNaN(n) ? null : n;
};

/**
 * Staffelmengen aus dem Dialog: ganze Mengen über 0, jede nur einmal (die
 * erste zählt), mit optionalem VK je 1.000. Leere Zeilen fallen weg.
 */
export const staffelnBereinigt = (staffeln) => {
  const gesehen = new Set();
  const aus = [];
  (staffeln || []).forEach((s) => {
    const menge = Math.round(zahl(s && s.quantity) || 0);
    if (menge <= 0 || gesehen.has(menge)) return;
    gesehen.add(menge);
    const vk = zahl(s.price_per_1000);
    aus.push({ quantity: menge, price_per_1000: vk && vk > 0 ? vk : null });
  });
  return aus;
};

/**
 * Je Staffelmenge eine Variante, im Aufbau wie
 * `purchase/inquiry/VariantsTable.generateVariants` (Menge × Material, hier
 * ohne Materialalternativen) - die Detailseite zeigt sie in der
 * Artikeltabelle, dort kommen EK und Lieferant dazu. Anders als dort auch
 * ohne Material: sonst gäbe es für ein Produkt ohne Material keinen VK je
 * Menge. Der eingegebene VK steht in `selected_vk_per_1000`.
 *
 * Seit 2026-11-27 trägt jede Zeile ihre volle Identität wie die aus
 * `generateVariants` (`key_version` 2: Optik und Druck der Position,
 * „Anbieten“ an, CLAUDE.md §5.4).
 */
const staffelVarianten = (position, staffeln) => staffeln.map((s) => ({
  material: position.material,
  material_thickness: position.material_thickness,
  material_look: position.material_look ?? null,
  compound_materials: position.compound_materials,
  print_sides: position.print_sides ?? null,
  color_count: position.color_count == null ? null : String(position.color_count),
  print_motif: position.print_motif ?? null,
  quantity: s.quantity,
  is_base: s.quantity === position.quantity,
  label: `${s.quantity.toLocaleString('de-DE')} Stk`,
  is_offered: true,
  key_version: 2,
  supplier_id: null,
  supplier_name: null,
  purchase_price_per_1000: null,
  delivery_time_min: null,
  delivery_time_max: null,
  selected_vk_per_1000: s.price_per_1000,
  supplier_delivery_time_min: null,
  supplier_delivery_time_max: null,
  price_calculation: null,
}));

/**
 * Die neue Angebotsposition aus Produkt, Artikel, Template und Formular.
 *
 * Was das Produkt nicht hat, wird nicht gespeichert: ein abgeschaltetes
 * Zusatzmaß bleibt `null`, ohne Material gibt es kein Material, ohne Druck
 * „Kein Druck". Sonst stünde auf dem Beleg etwas, das im Dialog gar nicht
 * zu sehen war.
 */
export const neuePosition = ({
  id, positionNumber, article, variant = null, form = {}, template = null, templateFelder = null,
  staffeln = null,
}) => {
  // Mit Staffeln (seit 2026-10-12) ist die erste die Menge, wie beim
  // Neuanlegen (`useQuoteForm.positionQuantity`); ohne gilt das Formular.
  const mengen = staffeln ? staffelnBereinigt(staffeln) : [];
  const erste = mengen[0] || null;
  const menge = erste ? erste.quantity : (zahl(form.quantity) || 0);
  const preisJe1000 = (erste && erste.price_per_1000) || zahl(form.price_per_1000) || 0;
  const material = hatMaterial(article);
  const druck = hatDruck(article);
  // `templateFelder`: was im Dialog im Template steht; ohne die Vorbelegung.
  const tpl = templateFelder || templateVorbelegung(template, variant);

  const position = {
    id,
    position_number: positionNumber,
    article_id: article.id,
    article_name: article.name,
    variant_id: variant ? variant.id : null,
    variant_number: variant ? (variant.article_number_7 || variant.name || null) : null,
    quantity: menge,
    price_per_1000: preisJe1000,
    unit_price: preisJe1000 / 1000,
    total_price: menge * preisJe1000 / 1000,
    width: zahl(form.width),
    length: zahl(form.length),
    weight_per_1000: zahl(form.weight_per_1000),
    material: material ? (form.material || null) : null,
    material_thickness: material ? zahl(form.material_thickness) : null,
    material_look: material ? (form.material_look || null) : null,
    compound_materials: material ? (form.compound_materials || []) : [],
    print_sides: druck ? (form.print_sides || 'none') : 'none',
    color_count: druck ? (form.color_count || '0') : '0',
    print_motif: druck ? (form.print_motif || null) : null,
    material_alternatives: [],
    staffed_prices: [],
    attachments: [],
    ...tpl,
  };
  const erlaubt = new Set(zusatzmasse(article).map((m) => m.key));
  ZUSATZMASSE.forEach((m) => {
    position[m.key] = erlaubt.has(m.key) ? zahl(form[m.key]) : null;
  });
  // Eine Menge bleibt eine einfache Position; erst ab zwei gibt es Staffeln
  // und je Menge eine Variante.
  if (mengen.length > 1) {
    position.staffed_prices = mengen.map((s) => ({ quantity: s.quantity }));
    position.variants = staffelVarianten(position, mengen);
  }
  return position;
};

/** Formularwerte aus einem gewählten Artikel (Variante). */
export const formAusVariante = (variant) => {
  const form = {};
  [
    'material', 'material_thickness', 'material_look', 'compound_materials',
    'width', 'length', 'weight_per_1000',
    'print_sides', 'color_count', 'print_motif',
    ...ZUSATZMASSE.map((m) => m.key),
  ].forEach((k) => {
    if (variant && variant[k] !== null && variant[k] !== undefined) form[k] = variant[k];
  });
  return form;
};
