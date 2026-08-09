/**
 * Formatierung und Sichtbarkeit von Produkt-Template-Werten.
 *
 * Spiegelbild von `backend/services/template_renderer.py`
 * (`format_template_value`, `is_field_visible`) — bei Änderungen beide Seiten
 * anfassen (CLAUDE.md §5.1).
 *
 * Bewusst reines JS ohne JSX: die Funktionen liefern Klartext und werden sowohl
 * von der Anzeige als auch vom Schmück-Modal genutzt.
 */

/** Bei Alternativen-Struktur `{primary, alternatives}` den Hauptwert holen. */
export const getPrimary = (val) => {
  if (val && typeof val === 'object' && !Array.isArray(val) && 'primary' in val) {
    return val.primary;
  }
  return val;
};

export const getAlternatives = (val) => {
  if (val && typeof val === 'object' && !Array.isArray(val) && 'alternatives' in val) {
    return Array.isArray(val.alternatives) ? val.alternatives : [];
  }
  return [];
};

/** Bedingte Sichtbarkeit eines Feldes. Spiegel von `is_field_visible`. */
export const evaluateCondition = (field, values) => {
  const cond = field && field.condition;
  if (!cond || !cond.field_key) return true;
  const triggers = (cond.values || []).map((v) => String(v));
  if (triggers.length === 0) return true;
  const parentVal = getPrimary((values || {})[cond.field_key]);
  if (parentVal === null || parentVal === undefined || parentVal === '') return false;
  if (Array.isArray(parentVal)) {
    return parentVal.some((v) => triggers.includes(String(v)));
  }
  if (typeof parentVal === 'boolean') {
    return triggers.includes(String(parentVal));
  }
  return triggers.includes(String(parentVal));
};

/**
 * Einen Template-Wert als Klartext formatieren.
 *
 * Deckt dieselben Fälle ab wie der Backend-Renderer: Alternativen,
 * select/multiselect (Options-Label), toggle (Ja/Nein), date (DD.MM.YYYY).
 * Leere Werte ergeben einen leeren String – die Aufrufer entscheiden, ob sie
 * dafür „—" anzeigen oder die Zeile weglassen.
 */
export function formatTemplateValueText(field, val, { showAlternatives = true } = {}) {
  if (val && typeof val === 'object' && !Array.isArray(val) && 'primary' in val) {
    const primary = formatTemplateValueText(field, val.primary, { showAlternatives });
    if (!primary) return '';
    const alts = getAlternatives(val)
      .map((a) => formatTemplateValueText(field, a, { showAlternatives }))
      .filter(Boolean);
    if (!showAlternatives || alts.length === 0) return primary;
    return `${primary} (Alt: ${alts.join(', ')})`;
  }

  if (val === null || val === undefined || val === '') return '';
  if (Array.isArray(val) && val.length === 0) return '';

  const type = field?.type;

  if (type === 'toggle') return val ? 'Ja' : 'Nein';

  if (type === 'select') {
    const opt = (field.options || []).find((o) => o.value === val);
    if (opt) return opt.label || String(val);
    return typeof val === 'object' ? '' : String(val);
  }

  if (type === 'multiselect' && Array.isArray(val)) {
    return val
      .map((v) => (field.options || []).find((o) => o.value === v)?.label || v)
      .join(', ');
  }

  if (type === 'date') {
    try {
      return new Date(val).toLocaleDateString('de-DE');
    } catch {
      return String(val);
    }
  }

  return String(val);
}
