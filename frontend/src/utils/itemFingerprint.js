/**
 * Generates a fingerprint string from item properties for duplicate detection.
 * Mirrors the backend's generate_variant_property_hash logic (helpers.py).
 * Used when importing items from purchase orders into sales inquiries
 * to detect duplicates based on actual properties, not just variant_id.
 */

const normalizeString = (val) => {
  if (val === null || val === undefined || val === 'null' || val === 'none') return '';
  return String(val).toLowerCase().trim();
};

const normalizeNumeric = (val) => {
  if (val === null || val === undefined || val === '' || val === 'null') return '';
  const num = parseFloat(val);
  if (isNaN(num)) return '';
  return num.toString();
};

// ---------------------------------------------------------------------------
// Dynamic template field normalization
//   MUST mirror backend normalize_template_value / normalize_template_values
//   (/app/backend/routes/helpers.py) byte-for-byte, otherwise duplicate
//   detection silently breaks across the client/server boundary.
// ---------------------------------------------------------------------------

const normalizeNumericAsStr = (val) => {
  const num = parseFloat(val);
  if (isNaN(num)) return '';
  if (num === Math.trunc(num)) return String(Math.trunc(num));
  // 4-decimal precision, trim trailing zeros and dot (matches python f"{:.4f}")
  return num.toFixed(4).replace(/0+$/, '').replace(/\.$/, '');
};

const normalizeTemplateValue = (value) => {
  if (value === null || value === undefined || value === '' || value === 'null') return '';
  if (typeof value === 'boolean') return value ? '1' : '0';
  if (typeof value === 'number') return normalizeNumericAsStr(value);
  if (Array.isArray(value)) {
    const parts = value.map(normalizeTemplateValue).sort();
    return '[' + parts.join(',') + ']';
  }
  if (typeof value === 'object') {
    // Alternativen-Struktur: nur primary hashen
    if ('primary' in value && 'alternatives' in value) {
      return normalizeTemplateValue(value.primary);
    }
    const parts = Object.keys(value)
      .sort()
      .map((k) => `${k}=${normalizeTemplateValue(value[k])}`);
    return '{' + parts.join(',') + '}';
  }
  return String(value).toLowerCase().trim();
};

const normalizeTemplateValues = (values) => {
  if (!values || typeof values !== 'object') return '';
  const parts = [];
  Object.keys(values)
    .sort()
    .forEach((key) => {
      const normVal = normalizeTemplateValue(values[key]);
      if (normVal === '' || normVal === '0') return; // semantic: absent == falsy default
      parts.push(`${normalizeString(key)}=${normVal}`);
    });
  return parts.join('|');
};

export const generateItemFingerprint = (item) => {
  const properties = {
    material: normalizeString(item.material),
    material_look: normalizeString(item.material_look),
    material_thickness: normalizeNumeric(item.material_thickness),
    width: normalizeNumeric(item.width),
    length: normalizeNumeric(item.length),
    bottom_width: normalizeNumeric(item.bottom_width),
    bottom_fold: normalizeNumeric(item.bottom_fold),
    header_size: normalizeNumeric(item.header_size),
    side_pocket: normalizeNumeric(item.side_pocket),
    folds: normalizeNumeric(item.folds),
    flap: normalizeNumeric(item.flap),
    print_sides: normalizeString(item.print_sides),
    color_count: normalizeString(item.color_count),
    print_motif: normalizeString(item.print_motif),
    // Dynamic template values (Form Builder) – template_id/version intentionally
    // excluded so equal values across template versions still match.
    template_values: normalizeTemplateValues(item.template_values),
  };

  // Sort keys and join to create a stable string (same as backend)
  return Object.keys(properties)
    .sort()
    .map(k => `${k}:${properties[k]}`)
    .join('|');
};

/**
 * Finds the index of an existing position that matches the given item.
 * Uses three strategies, all scoped to same article_id:
 * 1. Property fingerprint (exact match on all product specifications)
 * 2. variant_id match (same variant regardless of minor property differences)
 * 3. article_id + variant_number match (same article & variant combination)
 * Items with different article_ids are NEVER considered duplicates.
 */
export const findDuplicatePosition = (positions, newItem) => {
  const newFingerprint = generateItemFingerprint(newItem);
  const newArticleId = newItem.article_id;

  for (let i = 0; i < positions.length; i++) {
    const pos = positions[i];

    // Different articles are never duplicates
    if (newArticleId && pos.article_id && newArticleId !== pos.article_id) {
      continue;
    }

    // Check 1: property fingerprint (only when same article or either has no article)
    const existingFingerprint = generateItemFingerprint(pos);
    if (newFingerprint === existingFingerprint) {
      return i;
    }

    // Check 2: same variant_id
    if (newItem.variant_id && pos.variant_id && newItem.variant_id === pos.variant_id) {
      return i;
    }

    // Check 3: same article_id + variant_number
    if (newArticleId && pos.article_id && newArticleId === pos.article_id) {
      const sameVariantName = normalizeString(pos.variant_number) === normalizeString(newItem.variant_number);
      const bothNoVariant = !pos.variant_id && !newItem.variant_id;
      if (sameVariantName || bothNoVariant) {
        return i;
      }
    }
  }

  return -1;
};
