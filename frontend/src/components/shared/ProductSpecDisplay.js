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
 * @param {string}   [emptyMessage]   - Custom empty message
 */
const ProductSpecDisplay = ({
  item,
  resolveProperty,
  decorations,
  compoundAsVerbund = false,
  emptyMessage = 'Keine Produktspezifikationen vorhanden',
}) => {
  const d = decorations || {};
  const hasDecorations = Object.keys(d).length > 0;
  const decorate = (key, val) =>
    hasDecorations && d[key] ? <>{val} <span className="text-purple-600">{d[key]}</span></> : val;

  const specs = [];

  // Material
  if (item.material) {
    const matBase = `${resolveProperty(item.material, "material")}${item.material_thickness ? ` ${item.material_thickness} µ` : ''}`;
    const matVal = item.material_look
      ? `${matBase} / ${resolveProperty(item.material_look, 'material_look')}`
      : matBase;
    const cmParts = (item.compound_materials || []).filter(cm => cm.material && cm.thickness);

    if (compoundAsVerbund) {
      specs.push({ label: 'Material', value: hasDecorations ? decorate('material', matVal) : matVal });
      cmParts.forEach((cm, ci) => {
        specs.push({ label: `Verbund ${ci + 2}`, value: `${resolveProperty(cm.material, "material")} ${cm.thickness} µ` });
      });
    } else if (cmParts.length > 0) {
      const cmLabels = cmParts.map((cm, ci) => <span key={`${cm.material}-${cm.thickness}-${ci}`} className="text-gray-400"> / {resolveProperty(cm.material, "material")} {cm.thickness} µ</span>);
      specs.push({ label: 'Material', value: <>{decorate('material', matVal)}{cmLabels}</> });
    } else {
      specs.push({ label: 'Material', value: decorate('material', matVal) });
    }
  }

  // Druck (Hauptauswahl)
  const hasPrintSides = item.print_sides && item.print_sides !== 'none';
  // Farbanzahl ist ein Options-Slug aus den Produkteinstellungen, keine Zahl:
  // `parseInt('fz2')` ist NaN und hat die Angabe bisher verschluckt.
  // Spiegel der Backend-Prüfung in email_service.py::_format_print_chunk.
  const hasColorCount = item.color_count && String(item.color_count) !== '0';
  const hasPrintMotif = !!item.print_motif;
  if (hasPrintSides || hasColorCount || hasPrintMotif) {
    const parts = [
      hasPrintSides ? resolveProperty(item.print_sides, 'print_sides') : null,
      // Kein hartes "-farbig" mehr – das Label kommt aus den Einstellungen
      hasColorCount ? resolveProperty(item.color_count, 'color_count') : null,
      hasPrintMotif ? `Motiv: ${resolveProperty(item.print_motif, 'print_motif')}` : null,
    ].filter(Boolean).join(' / ');
    specs.push({ label: 'Druck', value: decorate('print_sides', parts) });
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

  const mid = Math.ceil(specs.length / 2);
  return (
    <div className="grid grid-cols-2 gap-x-6 text-sm" data-testid="product-spec-display">
      <div>
        {specs.slice(0, mid).map((s, i) => (
          <div key={`${s.label}-${i}`} className="flex justify-between py-1 border-b border-gray-200">
            <span className="text-gray-600">{s.label}:</span>
            <span className="font-medium">{s.value}</span>
          </div>
        ))}
      </div>
      <div>
        {specs.slice(mid).map((s, i) => (
          <div key={`${s.label}-b-${i}`} className="flex justify-between py-1 border-b border-gray-200">
            <span className="text-gray-600">{s.label}:</span>
            <span className="font-medium">{s.value}</span>
          </div>
        ))}
      </div>
    </div>
  );
};

export default ProductSpecDisplay;
