import React from 'react';
import { Input } from '../../ui/input';
import { Copy } from 'lucide-react';

/**
 * Beschriftung einer Variante: Material (samt Verbund), wenn es mehrere
 * Materialien gibt, und Menge, wenn es mehrere Mengen gibt. Eine Stelle für
 * `generateVariants` und den Abgleich `variantenZuStaffeln`.
 */
export const variantenLabel = (mat, qty, hasMaterialAlts, hasQuantityAlts, resolveProperty = (v) => v) => {
  const labelParts = [];
  if (hasMaterialAlts) {
    const matLabel = resolveProperty(mat.material, 'material');
    const thickLabel = mat.material_thickness ? ` ${mat.material_thickness} µ` : '';
    const cmLabel = (mat.compound_materials || [])
      .filter((cm) => cm.material && cm.thickness)
      .map((cm) => `${resolveProperty(cm.material, 'material')} ${cm.thickness} µ`)
      .join(' / ');
    labelParts.push(`${matLabel}${thickLabel}${cmLabel ? ' / ' + cmLabel : ''}`);
  }
  if (hasQuantityAlts) {
    labelParts.push(`${qty.toLocaleString('de-DE')} Stk`);
  }
  return labelParts.join(' – ');
};

/**
 * Generates variants from material (base + alternatives) × quantities (base + staffed).
 * Each variant is a unique combination across both dimensions.
 *
 * Note: Druck-, Verarbeitungs- und Verpackungs-Alternativen wurden mit dem
 * Legacy-Cleanup entfernt – sämtliche Eigenschaften kommen jetzt aus den
 * Produkt-Templates. Daher generieren wir nur noch Material × Menge.
 */
export const generateVariants = (item, resolveProperty, existingVariants = []) => {
  // ── Materials ──
  const materials = [];
  if (item.material) {
    materials.push({
      material: item.material,
      material_thickness: item.material_thickness,
      compound_materials: item.compound_materials || [],
      is_base: true,
    });
  }
  (item.material_alternatives || []).forEach((alt) => {
    if (alt.material) {
      materials.push({
        material: alt.material,
        material_thickness: alt.material_thickness || null,
        compound_materials: alt.compound_materials || [],
        is_base: false,
      });
    }
  });

  // ── Quantities ──
  const quantities = [];
  if (item.quantity) quantities.push(item.quantity);
  (item.staffed_prices || []).forEach((sp) => {
    if (sp.quantity && !quantities.includes(sp.quantity)) quantities.push(sp.quantity);
  });

  // Only generate variants if any dimension has >1 option
  if (materials.length <= 1 && quantities.length <= 1) return [];

  // Build lookup for existing variants (preserve EK / supplier across regenerations)
  const existingMap = {};
  (existingVariants || []).forEach((v) => {
    const key = `${v.material}_${v.material_thickness}_${v.quantity}`;
    existingMap[key] = v;
  });

  const hasMaterialAlts = materials.length > 1;
  const hasQuantityAlts = quantities.length > 1;

  const variants = [];
  for (const mat of materials) {
    for (const qty of quantities) {
      const key = `${mat.material}_${mat.material_thickness}_${qty}`;
      const existing = existingMap[key];

      const label = variantenLabel(mat, qty, hasMaterialAlts, hasQuantityAlts, resolveProperty);
      const isBase = mat.is_base && qty === item.quantity;

      variants.push({
        id: existing?.id || undefined,
        material: mat.material,
        material_thickness: mat.material_thickness,
        compound_materials: mat.compound_materials,
        quantity: qty,
        is_base: isBase,
        label,
        supplier_id: existing?.supplier_id || null,
        supplier_name: existing?.supplier_name || null,
        purchase_price_per_1000: existing?.purchase_price_per_1000 ?? null,
        delivery_time_min: existing?.delivery_time_min ?? null,
        delivery_time_max: existing?.delivery_time_max ?? null,
        // VK und Transportzeit des Lieferanten mit übernehmen — ohne das löscht
        // jede Regeneration die im Angebotsformular eingegebenen Preise.
        // In der Einkaufsanfrage werden beide Felder nie gesetzt (No-Op).
        selected_vk_per_1000: existing?.selected_vk_per_1000 ?? null,
        supplier_delivery_time_min: existing?.supplier_delivery_time_min ?? null,
        supplier_delivery_time_max: existing?.supplier_delivery_time_max ?? null,
        price_calculation: existing?.price_calculation || null,
      });
    }
  }
  return variants;
};


/**
 * Inline variant editing table for a purchase inquiry position.
 */
const VariantsTable = ({
  variants,
  editing,
  suppliers,
  onUpdateVariant,
  onApplyToAll,
  resolveProperty,
}) => {
  if (!variants || variants.length === 0) return null;

  const hasApplyToAll = editing && onApplyToAll && variants.length > 1;

  return (
    <div className="border-t pt-4" data-testid="variants-section">
      <h4 className="font-semibold text-gray-900 mb-3 text-sm">
        Artikel ({variants.length})
      </h4>
      <div className="overflow-x-auto">
        <table className="w-full text-sm border-collapse">
          <thead>
            <tr className="bg-gray-50 text-left">
              <th className="px-3 py-2 text-xs font-semibold text-gray-600 border-b">Artikel</th>
              <th className="px-3 py-2 text-xs font-semibold text-gray-600 border-b">Menge</th>
              <th className="px-3 py-2 text-xs font-semibold text-gray-600 border-b">EK/1.000</th>
              <th className="px-3 py-2 text-xs font-semibold text-gray-600 border-b">Lieferant</th>
              <th className="px-3 py-2 text-xs font-semibold text-gray-600 border-b">Lieferzeit (Wo.)</th>
              {hasApplyToAll && <th className="px-2 py-2 text-xs font-semibold text-gray-600 border-b w-10"></th>}
            </tr>
          </thead>
          <tbody>
            {variants.map((v, vi) => (
              <tr key={vi} className={`border-b ${v.is_base ? 'bg-blue-50/50' : 'hover:bg-gray-50'}`} data-testid={`variant-row-${vi}`}>
                <td className="px-3 py-2">
                  <div className="flex items-center gap-2">
                    {v.is_base && <span className="text-[10px] bg-blue-100 text-blue-700 px-1.5 py-0.5 rounded font-medium">Basis</span>}
                    <span className="font-medium">{v.label}</span>
                  </div>
                </td>
                <td className="px-3 py-2 font-medium">{v.quantity?.toLocaleString('de-DE')}</td>
                <td className="px-3 py-2">
                  {editing ? (
                    <Input
                      type="number" step="0.01" placeholder="EK"
                      value={v.purchase_price_per_1000 ?? ''}
                      onChange={(e) => onUpdateVariant(vi, 'purchase_price_per_1000', e.target.value ? parseFloat(e.target.value) : null)}
                      className="w-24 h-8 text-sm"
                      data-testid={`variant-ek-${vi}`}
                    />
                  ) : (
                    <span>{v.purchase_price_per_1000 != null ? `${v.purchase_price_per_1000.toFixed(2)} €` : '-'}</span>
                  )}
                </td>
                <td className="px-3 py-2">
                  {editing ? (
                    <select
                      className="form-input text-sm w-full min-w-[220px]"
                      value={v.supplier_id || ''}
                      onChange={(e) => {
                        const s = suppliers.find(x => x.id === e.target.value);
                        onUpdateVariant(vi, { supplier_id: e.target.value || null, supplier_name: s?.name || null });
                      }}
                      data-testid={`variant-supplier-${vi}`}
                    >
                      <option value="">--</option>
                      {suppliers.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
                    </select>
                  ) : (
                    <span>{v.supplier_name || '-'}</span>
                  )}
                </td>
                <td className="px-3 py-2">
                  {editing ? (
                    <div className="flex items-center gap-1">
                      <Input type="number" min="0" placeholder="von" className="w-14 h-8 text-sm"
                        value={v.delivery_time_min ?? ''}
                        onChange={(e) => onUpdateVariant(vi, 'delivery_time_min', e.target.value ? parseInt(e.target.value) : null)}
                        data-testid={`variant-dt-min-${vi}`}
                      />
                      <span className="text-gray-400 text-xs">&ndash;</span>
                      <Input type="number" min="0" placeholder="bis" className="w-14 h-8 text-sm"
                        value={v.delivery_time_max ?? ''}
                        onChange={(e) => onUpdateVariant(vi, 'delivery_time_max', e.target.value ? parseInt(e.target.value) : null)}
                        data-testid={`variant-dt-max-${vi}`}
                      />
                    </div>
                  ) : (
                    <span>
                      {v.delivery_time_min && v.delivery_time_max ? `${v.delivery_time_min}–${v.delivery_time_max}` :
                       v.delivery_time_min ? `ab ${v.delivery_time_min}` :
                       v.delivery_time_max ? `bis ${v.delivery_time_max}` : '-'}
                    </span>
                  )}
                </td>
                {hasApplyToAll && (
                  <td className="px-2 py-2">
                    {(v.supplier_id || v.delivery_time_min != null || v.delivery_time_max != null) && (
                      <button
                        type="button"
                        title="Lieferant & Lieferzeit auf alle Artikel übernehmen"
                        className="p-1.5 rounded hover:bg-gray-200 text-gray-500 hover:text-gray-800 transition-colors"
                        onClick={() => onApplyToAll(vi)}
                        data-testid={`variant-apply-all-${vi}`}
                      >
                        <Copy className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export default VariantsTable;
