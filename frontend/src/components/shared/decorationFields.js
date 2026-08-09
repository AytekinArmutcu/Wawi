/**
 * Welche Felder einer Position lassen sich „schmücken"?
 *
 * Schmückungen liegen flach in `item.decorations` als `{key: zusatztext}`.
 * Kernfelder nutzen ihren blanken Feldnamen, Template-Felder das Präfix `tpl:` —
 * sonst würde ein Template-Feld namens „material" die Kernfeld-Schmückung
 * überschreiben.
 *
 * Spiegelbild von `backend/services/template_renderer.py`
 * (`DECORATION_PREFIX`, `decoration_key`) — bei Änderungen beide Seiten anfassen.
 */
import { evaluateCondition, formatTemplateValueText } from './templateValueFormat';

export const DECORATION_PREFIX = 'tpl:';

/** Kernfelder der Spezifikation (bisher die einzigen schmückbaren Felder). */
export const DECORATION_CORE_FIELDS = [
  { key: 'material', label: 'Material' },
  { key: 'print_sides', label: 'Druckseiten' },
];

/**
 * Schlüssel einer Template-Schmückung.
 * `instanceIdx` ist 1-basiert und bezieht sich auf die Position im ROHEN
 * Instanz-Array – identisch zum Backend, sonst zeigt eine Schmückung auf die
 * falsche Instanz, sobald eine davon leer ist.
 */
export const decorationKey = (fieldKey, instanceIdx = null) => {
  const base = `${DECORATION_PREFIX}${fieldKey}`;
  return instanceIdx === null || instanceIdx === undefined ? base : `${base}#${instanceIdx}`;
};

/**
 * Alle schmückbaren Felder einer Position.
 *
 * @param item           Belegposition (mit template_values, material, …)
 * @param schema         Produkt-Template-Schema oder null
 * @param resolveProperty (wert, feldname) => Label, aus createPropertyResolver
 * @returns [{ key, label, displayValue }] – `key` ist der Schlüssel in `decorations`
 *
 * Felder ohne Wert werden weggelassen; bei Template-Feldern gilt zusätzlich die
 * bedingte Sichtbarkeit. So steht im Modal nichts, was im Beleg gar nicht
 * erscheint.
 */
export function buildDecoratableFields(item, schema, resolveProperty = (v) => v) {
  if (!item) return [];
  const out = [];

  // 1. Kernfelder
  DECORATION_CORE_FIELDS.forEach((f) => {
    const raw = item[f.key];
    if (!raw || raw === 'none') return;
    out.push({
      key: f.key,
      label: f.label,
      displayValue: String(resolveProperty(raw, f.key) ?? raw),
    });
  });

  // 2. Template-Felder
  const templateValues = item.template_values || {};
  const fields = schema?.fields || [];
  if (fields.length === 0 || Object.keys(templateValues).length === 0) return out;

  const multiParentKeys = new Set(fields.filter((f) => f.allow_multiple).map((f) => f.key));
  const sorted = [...fields].sort((a, b) => (a.order || 0) - (b.order || 0));

  sorted.forEach((f) => {
    if (!(f.key in templateValues)) return;
    // Kinder eines Mehrfachfeldes gehören zur Instanz, nicht auf die oberste Ebene
    if (f.condition && multiParentKeys.has(f.condition.field_key)) return;
    if (!evaluateCondition(f, templateValues)) return;

    const label = f.label || f.key;

    if (f.allow_multiple) {
      const instances = templateValues[f.key];
      if (!Array.isArray(instances)) return;
      instances.forEach((inst, idx) => {
        if (!inst || typeof inst !== 'object') return;
        const displayValue = formatTemplateValueText(f, inst[f.key]);
        if (!displayValue) return;
        out.push({
          key: decorationKey(f.key, idx + 1),
          label: instances.length > 1 ? `${label} #${idx + 1}` : label,
          displayValue,
        });
      });
      return;
    }

    const displayValue = formatTemplateValueText(f, templateValues[f.key]);
    if (!displayValue) return;
    out.push({ key: decorationKey(f.key), label, displayValue });
  });

  return out;
}

/**
 * Eine gespeicherte Schmückung auf die aktuelle Position eindampfen.
 *
 * Eine Katalog-Schmückung kann von einem Artikel mit anderem Template stammen;
 * fremde Schlüssel würden sonst unsichtbar mitgeschleppt und nie gerendert.
 */
export function pickApplicableDecorations(decorations, decoratableFields) {
  const allowed = new Set(decoratableFields.map((f) => f.key));
  return Object.fromEntries(
    Object.entries(decorations || {}).filter(([key]) => allowed.has(key)),
  );
}
