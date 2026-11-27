import React from 'react';

/**
 * Shared read-only product specification display component.
 * Used across: OrderItemCard, QuoteItemCard, PurchaseInquiryItemCard,
 * SalesInquiryItemCard, OrderConfirmationDetailPage.
 *
 * @param {Object}   item             - The item/position data object
 * @param {Function} resolveProperty  - Resolves property keys to labels
 * @param {Object}   [decorations]    - Optional decoration overrides (purple text)
 * @param {boolean}  [compoundAsVerbund] - Show compound materials as separate "Verbund X" rows
 * @param {boolean}  [mitAlternativen] - Material- und Druck-Alternativen als
 *   Etiketten „Alt. n: …“ in der Zeile ihrer Hauptauswahl zeigen (Anfragen und
 *   Angebot). Bestellung und AB lassen es aus – dort ist entschieden.
 * @param {string}   [emptyMessage]   - Custom empty message
 */

// Verbundmaterialien zählen nur mit Material und Stärke – wie in der Hauptzeile.
const verbundTeile = (src) => (src.compound_materials || []).filter(cm => cm.material && cm.thickness);

// „LDPE 50 µ / transparent“ – ohne Verbund. Gilt für Hauptauswahl und Alternative.
const materialGrundtext = (src, resolveProperty) => {
  const name = src.material ? (resolveProperty(src.material, 'material') || '') : '';
  const staerke = src.material_thickness ? ` ${src.material_thickness} µ` : '';
  const basis = `${name}${staerke}`.trim();
  const optik = src.material_look ? resolveProperty(src.material_look, 'material_look') : '';
  return [basis, optik].filter(Boolean).join(' / ');
};

const verbundText = (cm, resolveProperty) => `${resolveProperty(cm.material, 'material')} ${cm.thickness} µ`;

/** Text einer Material-Alternative, Schreibweise wie die Hauptzeile; leer = nichts zu zeigen. */
export const materialAlternativeText = (alt, resolveProperty) => {
  if (!alt) return '';
  return [materialGrundtext(alt, resolveProperty), ...verbundTeile(alt).map(cm => verbundText(cm, resolveProperty))]
    .filter(Boolean).join(' / ');
};

// Druck: Seiten / Farbanzahl / „Motiv: …“. Farbanzahl ist ein Options-Slug aus den
// Produkteinstellungen, keine Zahl: `parseInt('fz2')` ist NaN und hat die Angabe
// bisher verschluckt. Spiegel der Backend-Prüfung in email_service.py::_format_print_chunk.
// Kein hartes „-farbig“/„Farben“ – das Label kommt aus den Einstellungen.
const druckText = (src, resolveProperty) => {
  if (!src) return '';
  const hatSeiten = src.print_sides && src.print_sides !== 'none';
  const hatFarben = src.color_count && String(src.color_count) !== '0';
  return [
    hatSeiten ? resolveProperty(src.print_sides, 'print_sides') : null,
    hatFarben ? resolveProperty(src.color_count, 'color_count') : null,
    src.print_motif ? `Motiv: ${resolveProperty(src.print_motif, 'print_motif')}` : null,
  ].filter(Boolean).join(' / ');
};

/** Text einer Druck-Alternative; leer = nichts zu zeigen. */
export const druckAlternativeText = druckText;

const Etiketten = ({ texte, testId }) => (
  <span className="flex flex-wrap items-center gap-x-2 gap-y-1" data-testid={testId}>
    {texte.map((text, i) => (
      <span key={`${i}-${text}`} className="inline-flex items-center rounded bg-gray-200 text-gray-700 text-xs px-1.5 py-0.5">
        Alt. {i + 1}:&nbsp;<span className="font-medium">{text}</span>
      </span>
    ))}
  </span>
);

/**
 * Nur die Alternativen einer Art, als Etiketten mit Vorspann – für Formulare,
 * in denen die Hauptauswahl als Eingabefeld darüber steht (Einkaufsanfrage im
 * Bearbeiten-Modus). Ohne Alternativen nichts.
 */
export const AlternativenZeile = ({ item, resolveProperty, art }) => {
  const druck = art === 'druck';
  const texte = ((druck ? item?.print_alternatives : item?.material_alternatives) || [])
    .map(a => (druck ? druckText(a, resolveProperty) : materialAlternativeText(a, resolveProperty)))
    .filter(Boolean);
  if (!texte.length) return null;
  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
      <span className="text-gray-600">{druck ? 'Druck-Alternativen' : 'Material-Alternativen'}:</span>
      <Etiketten texte={texte} testId={druck ? 'spec-druck-alternativen' : 'spec-material-alternativen'} />
    </div>
  );
};

const ProductSpecDisplay = ({
  item,
  resolveProperty,
  decorations,
  compoundAsVerbund = false,
  mitAlternativen = false,
  emptyMessage = 'Keine Produktspezifikationen vorhanden',
}) => {
  const d = decorations || {};
  const hasDecorations = Object.keys(d).length > 0;
  const decorate = (key, val) =>
    hasDecorations && d[key] ? <>{val} <span className="text-purple-600">{d[key]}</span></> : val;

  const matAlts = mitAlternativen
    ? (item.material_alternatives || []).map(a => materialAlternativeText(a, resolveProperty)).filter(Boolean)
    : [];
  const druckAlts = mitAlternativen
    ? (item.print_alternatives || []).map(a => druckText(a, resolveProperty)).filter(Boolean)
    : [];

  const specs = [];

  // Material
  if (item.material) {
    const matVal = materialGrundtext(item, resolveProperty);
    const cmParts = verbundTeile(item);
    const alternativen = matAlts.length ? { texte: matAlts, testId: 'spec-material-alternativen' } : null;

    if (compoundAsVerbund) {
      specs.push({ label: 'Material', value: hasDecorations ? decorate('material', matVal) : matVal, alternativen });
      cmParts.forEach((cm, ci) => {
        specs.push({ label: `Verbund ${ci + 2}`, value: verbundText(cm, resolveProperty) });
      });
    } else if (cmParts.length > 0) {
      const cmLabels = cmParts.map((cm, ci) => <span key={`${cm.material}-${cm.thickness}-${ci}`} className="text-gray-400"> / {verbundText(cm, resolveProperty)}</span>);
      specs.push({ label: 'Material', value: <>{decorate('material', matVal)}{cmLabels}</>, alternativen });
    } else {
      specs.push({ label: 'Material', value: decorate('material', matVal), alternativen });
    }
  } else if (matAlts.length) {
    // Alternativen ohne Hauptauswahl: die Zeile steht trotzdem, mit „–“.
    specs.push({ label: 'Material', value: '–', alternativen: { texte: matAlts, testId: 'spec-material-alternativen' } });
  }

  // Druck (Hauptauswahl)
  const druckVal = druckText(item, resolveProperty);
  const druckAlternativen = druckAlts.length ? { texte: druckAlts, testId: 'spec-druck-alternativen' } : null;
  if (druckVal) {
    specs.push({ label: 'Druck', value: decorate('print_sides', druckVal), alternativen: druckAlternativen });
  } else if (druckAlternativen) {
    specs.push({ label: 'Druck', value: '–', alternativen: druckAlternativen });
  }

  // Simple property fields (entfernt: adhesive_strip/die_cut/bundling/box/filling/inlay/zip/roll/packaging → jetzt über Template)
  const fields = [];

  for (const { key, label } of fields) {
    const val = item[key];
    if (!val || val === 'none') continue;
    const display = resolveProperty(val, key);
    specs.push({ label, value: decorate(key, display) });
  }

  if (specs.length === 0) {
    return <p className="text-sm text-gray-400 text-center py-2" data-testid="spec-empty">{emptyMessage}</p>;
  }

  // Zeilen mit Alternativen gehen über die volle Breite, oberhalb der zweispaltigen Liste.
  const breit = specs.filter(s => s.alternativen);
  const spalten = specs.filter(s => !s.alternativen);
  const mid = Math.ceil(spalten.length / 2);
  return (
    <div className="text-sm" data-testid="product-spec-display">
      {breit.map((s, i) => (
        <div key={`${s.label}-w-${i}`} className="flex flex-wrap items-center gap-x-2 gap-y-1 py-1 border-b border-gray-200">
          <span className="text-gray-600">{s.label}:</span>
          <span className="font-medium">{s.value}</span>
          <Etiketten texte={s.alternativen.texte} testId={s.alternativen.testId} />
        </div>
      ))}
      {spalten.length > 0 && (
        <div className="grid grid-cols-2 gap-x-6">
          <div>
            {spalten.slice(0, mid).map((s, i) => (
              <div key={`${s.label}-${i}`} className="flex justify-between py-1 border-b border-gray-200">
                <span className="text-gray-600">{s.label}:</span>
                <span className="font-medium">{s.value}</span>
              </div>
            ))}
          </div>
          <div>
            {spalten.slice(mid).map((s, i) => (
              <div key={`${s.label}-b-${i}`} className="flex justify-between py-1 border-b border-gray-200">
                <span className="text-gray-600">{s.label}:</span>
                <span className="font-medium">{s.value}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};

export default ProductSpecDisplay;
