/**
 * Duplikaterkennung im Browser: die normalisierte Spezifikation einer Position.
 *
 * **Zeichen für Zeichen derselbe Text wie im Backend**
 * (`backend/routes/helpers/variants.py::variant_property_string`, AUDIT.md
 * #123). Das Backend ist die Vorlage: sein Hash daraus steht dauerhaft in der
 * Datenbank (Artikelvarianten, Musterlager). Deshalb bildet diese Datei
 * Pythons Verhalten nach — `float()`, `round(x, 2)`, `repr()` einer Kommazahl,
 * `f"{x:.4f}"` und die Sortierung nach Codepunkten —, auch dort, wo JavaScript
 * von sich aus anders schreiben würde.
 *
 * Vorher wich die Spiegelung ab: das Frontend kannte `compound_materials`
 * nicht (zwei Positionen mit anderem Verbund galten hier als Dublette, im
 * Server nicht), leer und 0 waren hier verschieden und dort gleich, 0,125 und
 * 0,12 hier verschieden und dort gleich.
 * `backend/tests/test_fingerprint_gespiegelt.py` ruft diese Datei über Node
 * mit denselben Fällen auf wie das Backend.
 *
 * Bekannte Grenze: JSON unterscheidet 2 und 2.0 nicht. Steht in einem
 * **Textfeld** (`color_count` …) eine Kommazahl, schreibt Python „2.0“, der
 * Browser sieht nur 2. In Zahlenfeldern und Template-Werten spielt das keine
 * Rolle — dort rechnen beide Seiten mit dem Zahlenwert.
 */

// ---------------------------------------------------------------------------
// Python nachgebildet
// ---------------------------------------------------------------------------

/** Wie Pythons `sorted()` für Texte: nach Codepunkten, nicht nach UTF-16. */
const byCodePoint = (a, b) => {
  const x = Array.from(a);
  const y = Array.from(b);
  const n = Math.min(x.length, y.length);
  for (let i = 0; i < n; i += 1) {
    const d = x[i].codePointAt(0) - y[i].codePointAt(0);
    if (d !== 0) return d;
  }
  return x.length - y.length;
};

/** Pythons `repr(float)`: kürzeste Ziffernfolge, „.0“ bei ganzen Zahlen,
 * Exponentschreibweise unter 1e-4 und ab 1e16. */
const pyFloatRepr = (x) => {
  if (Number.isNaN(x)) return 'nan';
  if (x === Infinity) return 'inf';
  if (x === -Infinity) return '-inf';
  if (x === 0) return Object.is(x, -0) ? '-0.0' : '0.0';
  const [mantisse, expText] = x.toExponential().split('e');
  const minus = mantisse.startsWith('-');
  const ziffern = mantisse.replace('-', '').replace('.', '');
  const exp = parseInt(expText, 10);
  let text;
  if (exp < -4 || exp >= 16) {
    const m = ziffern.length > 1 ? `${ziffern[0]}.${ziffern.slice(1)}` : ziffern;
    const e = String(Math.abs(exp)).padStart(2, '0');
    text = `${m}e${exp < 0 ? '-' : '+'}${e}`;
  } else if (exp >= 0) {
    const ganz = ziffern.slice(0, exp + 1).padEnd(exp + 1, '0');
    text = `${ganz}.${ziffern.slice(exp + 1) || '0'}`;
  } else {
    text = `0.${'0'.repeat(-exp - 1)}${ziffern}`;
  }
  return minus ? `-${text}` : text;
};

/** Pythons `str()` für die Werte, die in Textfeldern vorkommen. */
const pyStr = (v) => {
  if (typeof v === 'boolean') return v ? 'True' : 'False';
  if (typeof v === 'number') {
    return Number.isInteger(v) ? BigInt(v).toString() : pyFloatRepr(v);
  }
  return String(v);
};

// Pythons float()-Syntax: Vorzeichen, Ziffern mit einzelnen „_“, Punkt,
// Exponent; dazu inf/infinity/nan. Ein Komma ist dort **kein** Dezimalzeichen.
const ZIFFERN = String.raw`\d(?:_?\d)*`;
const PY_FLOAT = new RegExp(
  String.raw`^[+-]?(?:(?:${ZIFFERN}(?:\.(?:${ZIFFERN})?)?|\.${ZIFFERN})(?:[eE][+-]?${ZIFFERN})?|inf|infinity|nan)$`,
  'i',
);

/** Pythons `float(v)`; `null`, wenn Python einen Fehler würfe. */
const pyFloat = (v) => {
  if (typeof v === 'number') return v;
  if (typeof v === 'boolean') return v ? 1 : 0;
  if (typeof v !== 'string') return null;
  const s = v.trim();
  if (!PY_FLOAT.test(s)) return null;
  const t = s.replace(/_/g, '').toLowerCase();
  if (t.endsWith('nan')) return NaN;
  if (t.endsWith('inf') || t.endsWith('infinity')) return t.startsWith('-') ? -Infinity : Infinity;
  return Number(t);
};

/** Pythons `round(x, stellen)` — bei exaktem Gleichstand zur geraden Ziffer.
 * `toFixed` rundet dort vom Nullpunkt weg (0,125 → 0,13; Python 0,12). */
const pyRoundText = (x, stellen) => {
  const nenner = 2 ** (stellen + 1); // Gleichstand genau bei k / 2^(stellen+1), k ungerade
  const skaliert = x * nenner;
  if (Number.isInteger(skaliert) && Math.abs(skaliert) % 2 === 1) {
    const faktor = 10 ** stellen;
    const unten = Math.floor(x * faktor);
    const n = unten % 2 === 0 ? unten : unten + 1;
    const ziffern = String(Math.abs(n)).padStart(stellen + 1, '0');
    const vorzeichen = n < 0 ? '-' : '';
    return `${vorzeichen}${ziffern.slice(0, -stellen)}.${ziffern.slice(-stellen)}`;
  }
  return x.toFixed(stellen);
};

// ---------------------------------------------------------------------------
// Die Normalisierung — je Funktion das Gegenstück in variants.py
// ---------------------------------------------------------------------------

/** `normalize_string` */
const normalizeString = (val) => {
  if (val === null || val === undefined || val === 'null' || val === 'none') return '';
  return pyStr(val).toLowerCase().trim();
};

/** `normalize_numeric` — als Zahl; geschrieben wird sie über `pyFloatRepr`. */
const normalizeNumeric = (val) => {
  if (val === null || val === undefined || val === '' || val === 'null') return 0;
  const x = pyFloat(val);
  if (x === null) return 0;
  // ±0 unverändert: `(-0).toFixed(2)` verlöre das Vorzeichen, Python schreibt „-0.0“.
  if (x === 0 || !Number.isFinite(x) || Math.abs(x) >= 1e21) return x;
  return Number(pyRoundText(x, 2));
};

/** `normalize_numeric_as_str` */
const normalizeNumericAsStr = (num) => {
  if (!Number.isFinite(num)) return '';
  if (Number.isInteger(num)) return BigInt(num).toString();
  return pyRoundText(num, 4).replace(/0+$/, '').replace(/\.$/, '');
};

/** `normalize_template_value` */
const normalizeTemplateValue = (value) => {
  if (value === null || value === undefined || value === '' || value === 'null') return '';
  if (typeof value === 'boolean') return value ? '1' : '0';
  if (typeof value === 'number') return normalizeNumericAsStr(value);
  if (Array.isArray(value)) {
    return `[${value.map(normalizeTemplateValue).sort(byCodePoint).join(',')}]`;
  }
  if (typeof value === 'object') {
    // Alternativen-Struktur: nur primary hashen
    if ('primary' in value && 'alternatives' in value) {
      return normalizeTemplateValue(value.primary);
    }
    // Python sortiert die fertigen „k=v“-Teile, nicht die Schlüssel.
    const parts = Object.keys(value).map((k) => `${k}=${normalizeTemplateValue(value[k])}`);
    return `{${parts.sort(byCodePoint).join(',')}}`;
  }
  return pyStr(value).toLowerCase().trim();
};

/** `normalize_template_values` */
const normalizeTemplateValues = (values) => {
  if (!values || typeof values !== 'object' || Array.isArray(values)) return '';
  const parts = [];
  Object.keys(values)
    .sort(byCodePoint)
    .forEach((key) => {
      const normVal = normalizeTemplateValue(values[key]);
      if (normVal === '' || normVal === '0') return; // semantic: absent == falsy default
      parts.push(`${normalizeString(key)}=${normVal}`);
    });
  return parts.join('|');
};

/** Verbundmaterialien wie im Backend: sortiert nach Material, dann Stärke. */
const normalizeCompoundMaterials = (list) => {
  if (!Array.isArray(list) || list.length === 0) return '';
  return list
    .map((cm) => ({ m: normalizeString((cm || {}).material), t: normalizeNumeric((cm || {}).thickness) }))
    .sort((a, b) => byCodePoint(a.m, b.m) || (a.t < b.t ? -1 : a.t > b.t ? 1 : 0))
    .map(({ m, t }) => `${m}:${pyFloatRepr(t)}`)
    .join('|');
};

const STRING_FIELDS = ['material', 'material_look', 'print_sides', 'color_count', 'print_motif'];
const NUMERIC_FIELDS = [
  'material_thickness', 'width', 'length', 'bottom_width', 'bottom_fold',
  'header_size', 'side_pocket', 'folds', 'flap',
];

/** `variant_property_string` — derselbe Text wie im Backend. */
export const generateItemFingerprint = (item) => {
  const source = item || {};
  const properties = {};
  STRING_FIELDS.forEach((f) => { properties[f] = normalizeString(source[f]); });
  NUMERIC_FIELDS.forEach((f) => { properties[f] = pyFloatRepr(normalizeNumeric(source[f])); });
  properties.compound_materials = normalizeCompoundMaterials(source.compound_materials);
  // template_id/version bewusst nicht: gleiche Werte aus verschiedenen
  // Template-Versionen sollen als Dublette gelten.
  properties.template_values = normalizeTemplateValues(source.template_values);

  return Object.keys(properties)
    .sort(byCodePoint)
    .map((k) => `${k}:${properties[k]}`)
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
