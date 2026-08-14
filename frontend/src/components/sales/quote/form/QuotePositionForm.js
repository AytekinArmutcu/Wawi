import React from 'react';
import { Input } from '../../../ui/input';
import { InquiryPositionForm } from '../../salesinquiry/InquiryPositionForm';
import ClicheCostsDisplay from '../../../shared/ClicheCostsDisplay';
import { QuoteVariantsSection } from '../QuoteItemCard';
import { positionQuantity } from './useQuoteForm';

/**
 * Eine Position im Neuanlage-Formular eines Angebots.
 *
 * Spezifikation, Template-Felder, Staffelmengen und Anhänge kommen unverändert
 * aus `InquiryPositionForm` (rein präsentational); ergänzt werden die
 * Angebotsdaten: Menge, VK/EK je 1.000, Lieferant, Lieferzeit, Klischeekosten.
 *
 * Sobald Varianten entstehen (mehrere Mengen oder Material-Alternativen), werden
 * Preise und Lieferant je Variante gepflegt — die Felder auf Positionsebene
 * entfallen dann, der Server spiegelt die Basis-Variante beim Speichern zurück.
 */
const QuotePositionForm = ({ qf, position, posIndex }) => {
  const hasVariants = (position.variants || []).length > 0;
  const update = (field, value) => qf.updatePosition(posIndex, field, value);

  // Die Menge wird nicht separat erfasst, sondern ist die erste Staffelmenge.
  const quantity = positionQuantity(position);
  const staffedCount = (position.staffed_prices || []).filter((sp) => Number(sp.quantity) > 0).length;
  const positionValue = position.total_price || 0;

  return (
    <div className="space-y-0">
      <InquiryPositionForm
        showOrderImport={false}
        position={position}
        posIndex={posIndex}
        canRemove={qf.form.items.length > 1}
        articles={qf.articles}
        suppliers={qf.suppliers}
        productSettings={qf.productSettings}
        weightRules={qf.weightRules}
        productTemplates={qf.productTemplates}
        articleSearchTerm={qf.articleSearchTerms[posIndex] || ''}
        onArticleSearchTermChange={(val) => qf.setArticleSearchTerms((prev) => ({ ...prev, [posIndex]: val }))}
        showArticleDropdown={qf.showArticleDropdown[posIndex] || false}
        onShowArticleDropdown={(val) => qf.setShowArticleDropdown((prev) => ({ ...prev, [posIndex]: val }))}
        variantSearchTerm={qf.variantSearchTerms[posIndex] || ''}
        onVariantSearchTermChange={(val) => qf.setVariantSearchTerms((prev) => ({ ...prev, [posIndex]: val }))}
        showVariantDropdown={qf.showVariantDropdown[posIndex] || false}
        onShowVariantDropdown={(val) => qf.setShowVariantDropdown((prev) => ({ ...prev, [posIndex]: val }))}
        customerId={qf.selectedCustomer}
        apiClient={qf.apiClient}
        toast={qf.toast}
        onUpdate={update}
        onPatchPosition={(patch) => qf.updatePositionFields(posIndex, patch)}
        onRemove={() => qf.removePosition(posIndex)}
        onAttachmentsChange={(next) => qf.setAttachments(posIndex, next)}
        onDuplicateForDimensions={() => qf.duplicatePositionForDimensions(posIndex)}
        groupPositions={qf.form.items.filter((p, i) => p.group_id && p.group_id === position.group_id && i !== posIndex)}
      />

      {/* Angebotsdaten */}
      <div className="card mt-4" data-testid={`quote-pos-pricing-${posIndex}`}>
        <div className="card-header">
          <h3 className="card-title">Menge, Preise und Lieferant</h3>
        </div>
        <div className="card-body space-y-4">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div>
              <label className="text-xs text-gray-600 block mb-1">Menge</label>
              <p className="font-medium text-sm py-2" data-testid={`quote-pos-quantity-${posIndex}`}>
                {quantity
                  ? `${quantity.toLocaleString('de-DE')} Stück`
                  : <span className="text-red-500">fehlt</span>}
              </p>
              <p className="text-[11px] text-gray-400 -mt-1">
                {staffedCount > 1
                  ? `aus ${staffedCount} Staffelmengen — Basis ist die erste`
                  : 'kommt aus der Staffelmenge oben'}
              </p>
            </div>
            {!hasVariants && (
              <>
                <div>
                  <label className="text-xs text-gray-600 block mb-1">VK / 1.000 (€) *</label>
                  <Input
                    type="number" step="0.01" placeholder="0.00"
                    value={position.price_per_1000 ?? ''}
                    onChange={(e) => update('price_per_1000', e.target.value)}
                    className="text-sm"
                    data-testid={`quote-pos-vk-${posIndex}`}
                  />
                </div>
                <div>
                  <label className="text-xs text-gray-600 block mb-1">EK / 1.000 (€)</label>
                  <Input
                    type="number" step="0.01" placeholder="0.00"
                    value={position.purchase_price_per_1000 ?? ''}
                    onChange={(e) => update('purchase_price_per_1000', e.target.value)}
                    className="text-sm"
                    data-testid={`quote-pos-ek-${posIndex}`}
                  />
                </div>
              </>
            )}
            <ClicheCostsDisplay
              item={position}
              colorCountOptions={qf.colorCountOptions}
              editing
              onChange={(val) => update('cliche_costs', val)}
              testId={`quote-pos-${posIndex}`}
            />
          </div>

          {!hasVariants && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="text-xs text-gray-600 block mb-1">Lieferant</label>
                <select
                  className="form-input w-full text-sm"
                  value={position.supplier_id || ''}
                  onChange={(e) => {
                    const supplier = qf.suppliers.find((s) => s.id === e.target.value);
                    qf.updatePositionFields(posIndex, {
                      supplier_id: e.target.value || null,
                      supplier_name: supplier?.name || null,
                    });
                  }}
                  data-testid={`quote-pos-supplier-${posIndex}`}
                >
                  <option value="">-- Wählen --</option>
                  {qf.suppliers.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>
              </div>
              <div>
                <label className="text-xs text-gray-600 block mb-1">Lieferzeit (Wochen)</label>
                <div className="flex items-center gap-2">
                  <Input
                    type="number" min="0" placeholder="von" className="w-20 text-sm"
                    value={position.delivery_time_min ?? ''}
                    onChange={(e) => update('delivery_time_min', e.target.value)}
                    data-testid={`quote-pos-dt-min-${posIndex}`}
                  />
                  <span className="text-gray-400 text-xs">&ndash;</span>
                  <Input
                    type="number" min="0" placeholder="bis" className="w-20 text-sm"
                    value={position.delivery_time_max ?? ''}
                    onChange={(e) => update('delivery_time_max', e.target.value)}
                    data-testid={`quote-pos-dt-max-${posIndex}`}
                  />
                </div>
              </div>
            </div>
          )}

          {hasVariants && (
            <p className="text-xs text-gray-500">
              Preise, Lieferant und Lieferzeit werden je Artikel gepflegt (Tabelle unten).
              Die Basis-Zeile gilt als Grundlage für die Position.
            </p>
          )}

          {hasVariants && (
          <QuoteVariantsSection
            variants={position.variants}
            index={posIndex}
            quote={{ status: 'draft' }}
            apiClient={qf.apiClient}
            toast={qf.toast}
            onLoadData={() => {}}
            editing
            editForm={qf.form}
            setEditForm={qf.setForm}
            suppliers={qf.suppliers}
            colorCountOptions={qf.colorCountOptions}
          />
          )}

          <div className="text-right text-sm border-t pt-3">
            <span className="text-gray-500">Positionswert: </span>
            <span className="font-semibold" data-testid={`quote-pos-total-${posIndex}`}>
              {positionValue.toFixed(2)} €
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};

export default QuotePositionForm;
