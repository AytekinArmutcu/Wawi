import React from 'react';

/**
 * Shared read-only alternatives display component.
 * Used across: QuoteItemCard, PurchaseInquiryItemCard, SalesInquiryItemCard.
 *
 * After the legacy-property cleanup only material alternatives remain;
 * everything else (Druck, Verarbeitung, Verpackung) is now expressed via
 * Produkt-Templates rather than fixed alternative arrays.
 *
 * @param {Object}   item            - The item/position data object
 * @param {Function} resolveProperty - Resolves property keys to labels
 */
const AlternativesDisplay = ({ item, resolveProperty }) => {
  const matAlts = item.material_alternatives || [];
  const printAlts = item.print_alternatives || [];
  if (!matAlts.length && !printAlts.length) return null;

  const formatMaterialAlt = (alt) => {
    const parts = [];
    const matLabel = resolveProperty(alt.material, 'material') || '';
    const thick = alt.material_thickness ? ` ${alt.material_thickness} µ` : '';
    if (matLabel || thick) parts.push(`${matLabel}${thick}`.trim());
    if (alt.material_look) {
      parts.push(`Optik: ${resolveProperty(alt.material_look, 'material_look')}`);
    }
    if (alt.compound_materials?.length > 0) {
      parts.push(`Verbund: ${alt.compound_materials.map((cm) => `${resolveProperty(cm.material, 'material') || ''} ${cm.thickness || ''} µ`).join(' + ')}`);
    }
    return parts.join(' | ');
  };

  const formatPrintAlt = (alt) => {
    const parts = [];
    if (alt.print_sides) parts.push(resolveProperty(alt.print_sides, 'print_sides'));
    if (alt.color_count) parts.push(`${resolveProperty(alt.color_count, 'color_count')} Farben`);
    if (alt.print_motif) parts.push(`Motiv: ${resolveProperty(alt.print_motif, 'print_motif')}`);
    return parts.join(' / ');
  };

  return (
    <div className="mt-3 space-y-2" data-testid="alternatives-display">
      {matAlts.length > 0 && (
        <div className="text-sm">
          <span className="text-gray-600">Material-Alternativen:</span>
          <span className="font-medium ml-2">
            {matAlts.map(formatMaterialAlt).filter(Boolean).join(' | ')}
          </span>
        </div>
      )}
      {printAlts.length > 0 && (
        <div className="text-sm">
          <span className="text-gray-600">Druck-Alternativen:</span>
          <span className="font-medium ml-2">
            {printAlts.map(formatPrintAlt).filter(Boolean).join(' | ')}
          </span>
        </div>
      )}
    </div>
  );
};

export default AlternativesDisplay;
