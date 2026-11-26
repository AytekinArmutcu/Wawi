/**
 * Suche und Kurzbeschreibung der Artikel eines Produkts (Reiter „Artikel“).
 *
 * Seit 2026-10-12. Vorher zeigte der Reiter je Artikel nur Nummer, Maße,
 * Material und Druck. Am Artikel steht aber mehr: Template-Werte (samt
 * Template und Version), Verbund, Material-Optik und Druckmotiv. Zwei Artikel,
 * die sich nur im Template unterscheiden, sahen gleich aus - der Fingerprint
 * (§5.2) hält sie zu Recht auseinander, nur sah man nicht, warum.
 *
 * Gesucht wird im Klartext, also so, wie es auf dem Bildschirm steht:
 * Optionen über das Template-Schema (`formatTemplateValueText`), Material und
 * Druck über den Resolver der Produkteinstellungen. Jedes Suchwort muss
 * vorkommen, die Reihenfolge ist egal („ldpe 200x300“ findet dasselbe wie
 * „200x300 ldpe“).
 */
import { ZUSATZMASSE } from '../shared/articleFields';
import { masseText as masseTextAllgemein } from '../shared/masse';
import { evaluateCondition, formatTemplateValueText } from '../shared/templateValueFormat';

/** Template und Version eines Artikels - der Schlüssel der geladenen Schemata. */
export const schemaSchluessel = (variant) =>
  (variant && variant.template_id
    ? `${variant.template_id}:${variant.template_version || 'latest'}`
    : null);

/** Leer, `null` und 0 sind „keine Angabe“, wie im Fingerprint (§5.2). */
export const gesetzt = (wert) =>
  wert !== null && wert !== undefined && wert !== '' && Number(wert) !== 0;

/** Zahl wie auf dem Beleg: „200“ statt „200.0“, „12,5“ statt „12.5“. */
export const zahl = (wert) => {
  if (!gesetzt(wert)) return '';
  const n = Number(wert);
  if (!Number.isFinite(n)) return String(wert);
  return n.toLocaleString('de-DE', { maximumFractionDigits: 3, useGrouping: false });
};

/**
 * „200 × 300“ (Breite × Länge), sonst das eine bekannte Maß mit Namen:
 * „Breite 400“ (Meterware, seit 2026-11-26; vorher stand die Zahl allein da).
 * Die Regel steht in `shared/masse`, ohne Einheit - die Spalte heißt „Maße“.
 */
export const masseText = (variant) => masseTextAllgemein(
  gesetzt(variant?.width) ? variant.width : null,
  gesetzt(variant?.length) ? variant.length : null,
  { trenner: ' × ', einheit: '', zahl },
);

/** Ein Wert ohne Schema (Template gelöscht): nie „[object Object]“, nie „true“. */
const rohText = (wert) => {
  if (wert === null || wert === undefined || wert === '') return '';
  if (typeof wert === 'boolean') return wert ? 'Ja' : 'Nein';
  if (Array.isArray(wert)) return wert.map(rohText).filter(Boolean).join(', ');
  if (typeof wert === 'object') {
    if ('primary' in wert) return rohText(wert.primary);
    return Object.values(wert).map(rohText).filter(Boolean).join(', ');
  }
  return String(wert);
};

/** Eine Instanz eines Mehrfachfelds: „Euroloch (Durchmesser: 8)“. */
const instanzText = (feld, instanz, kinderFelder) => {
  if (!instanz || typeof instanz !== 'object') return '';
  const haupt = formatTemplateValueText(feld, instanz[feld.key]);
  const kinder = instanz.children || {};
  const kontext = { [feld.key]: instanz[feld.key], ...kinder };
  const zusatz = kinderFelder
    .filter((kf) => evaluateCondition(kf, kontext))
    .map((kf) => {
      const text = formatTemplateValueText(kf, kinder[kf.key]);
      return text ? `${kf.label}: ${text}` : '';
    })
    .filter(Boolean);
  if (!zusatz.length) return haupt;
  return haupt ? `${haupt} (${zusatz.join(', ')})` : zusatz.join(', ');
};

/**
 * Die Template-Werte eines Artikels als Liste `{ key, label, text }`, in der
 * Reihenfolge des Templates. Dieselbe Auswahl wie `TemplateValuesDisplay`:
 * jeder gespeicherte Wert, Kinder eines Mehrfachfelds je Instanz. Ohne Schema
 * steht der Schlüssel als Name da.
 */
export const merkmale = (variant, schema) => {
  const werte = variant?.template_values;
  if (!werte || typeof werte !== 'object') return [];
  const felder = [...(schema?.fields || [])].sort((a, b) => (a.order || 0) - (b.order || 0));
  const bekannt = new Set(felder.map((f) => f.key));
  const mehrfach = new Set(felder.filter((f) => f.allow_multiple).map((f) => f.key));
  const liste = [];
  const zeile = (key, label, text) => { if (text) liste.push({ key, label, text }); };

  felder.forEach((f) => {
    if (!(f.key in werte)) return;
    if (f.condition && mehrfach.has(f.condition.field_key)) return;
    if (f.allow_multiple) {
      const kinder = felder.filter((kf) => kf.condition?.field_key === f.key);
      const instanzen = Array.isArray(werte[f.key]) ? werte[f.key] : [];
      zeile(f.key, f.label, instanzen.map((i) => instanzText(f, i, kinder)).filter(Boolean).join('; '));
      return;
    }
    zeile(f.key, f.label, formatTemplateValueText(f, werte[f.key]));
  });
  Object.keys(werte).forEach((k) => {
    if (!bekannt.has(k)) zeile(k, k, rohText(werte[k]));
  });
  return liste;
};

/** Die Merkmale in einer Zeile, für die Tabelle. */
export const merkmaleKurz = (variant, schema) =>
  merkmale(variant, schema).map((m) => `${m.label}: ${m.text}`).join(' · ');

/** „LDPE 50 µ / PET 12 µ“ - Hauptmaterial, dann der Verbund. */
export const materialText = (variant, resolveProperty = (v) => v) => {
  const schicht = (material, staerke) => {
    const name = material ? resolveProperty(material, 'material') : '';
    const dicke = zahl(staerke);
    // Geschützte Leerzeichen: „LDPE 50 µ“ bricht in der Spalte nicht auseinander.
    return [name, dicke && `${dicke}\u00a0µ`].filter(Boolean).join('\u00a0');
  };
  return [
    schicht(variant?.material, variant?.material_thickness),
    ...(variant?.compound_materials || [])
      .filter((cm) => cm && (cm.material || gesetzt(cm.thickness)))
      .map((cm) => schicht(cm.material, cm.thickness)),
  ].filter(Boolean).join(' / ');
};

/** „1-seitig, 2 Farben“ - Druckseiten und Farbanzahl aufgelöst. */
export const druckText = (variant, resolveProperty = (v) => v) => [
  variant?.print_sides && variant.print_sides !== 'none'
    ? resolveProperty(variant.print_sides, 'print_sides') : '',
  variant?.color_count && String(variant.color_count) !== '0'
    ? resolveProperty(variant.color_count, 'color_count') : '',
].filter(Boolean).join(', ');

/** Alles, worin gesucht wird, kleingeschrieben in einem Text. */
export const suchtext = (variant, { schema = null, resolveProperty = (v) => v } = {}) => {
  if (!variant) return '';
  const b = zahl(variant.width);
  const l = zahl(variant.length);
  const masse = [variant.width, variant.length, variant.weight_per_1000,
    ...ZUSATZMASSE.map((m) => variant[m.key])].filter(gesetzt);
  const teile = [
    variant.article_number_7,
    variant.name,
    b && l ? `${b}x${l}` : '',
    // Beide Schreibweisen der Zahlen: „12,5“ wie angezeigt, „12.5“ wie getippt.
    ...masse.map(zahl),
    ...masse.map(String),
    materialText(variant, resolveProperty),
    variant.material,
    gesetzt(variant.material_thickness) ? `${zahl(variant.material_thickness)}µ` : '',
    variant.material_look ? resolveProperty(variant.material_look, 'material_look') : '',
    druckText(variant, resolveProperty),
    variant.print_motif ? resolveProperty(variant.print_motif, 'print_motif') : '',
    ...merkmale(variant, schema).map((m) => `${m.label}: ${m.text}`),
  ];
  return teile.filter(Boolean).join(' | ').toLowerCase().replace(/×/g, 'x');
};

/** Der Suchbegriff als Wörter, „×“ wie „x“. */
export const suchwoerter = (begriff) =>
  (begriff || '').toLowerCase().replace(/×/g, 'x').split(/\s+/).filter(Boolean);

/**
 * Die passenden Artikel als `{ variant, index }`. `index` ist die Stelle in
 * `article.variants` (Zeilenschlüssel für Artikel ohne ID). Gelöscht wird seit
 * 2026-11-25 über `variant.id`, nicht über eine Stelle.
 */
export const filterArtikel = (variants, begriff, { schemaFuer = () => null, resolveProperty } = {}) => {
  const alle = (variants || []).map((variant, index) => ({ variant, index }));
  const woerter = suchwoerter(begriff);
  if (!woerter.length) return alle;
  return alle.filter(({ variant }) => {
    const text = suchtext(variant, { schema: schemaFuer(variant), resolveProperty });
    return woerter.every((w) => text.includes(w));
  });
};
