import React, { useState } from 'react';
import { Warehouse, X } from 'lucide-react';
import { Input } from '../../../ui/input';
import { Button } from '../../../ui/button';
import { InquiryPositionForm } from '../../salesinquiry/InquiryPositionForm';
import ClicheCostsDisplay from '../../../shared/ClicheCostsDisplay';
import { QuoteVariantsSection } from '../QuoteItemCard';
import StockArticlePicker from './StockArticlePicker';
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
 *
 * **Lagerware** (`is_stock_item`) ist der Gegenentwurf: die Ware liegt fertig im
 * Lager, es gibt weder Lieferant noch Lieferzeit noch Varianten. Der Festpreis
 * ist vorbelegt und bleibt änderbar; übersteigt die Menge den freien Bestand,
 * warnt das Formular, blockiert aber nicht — die Differenz wird nachbestellt.
 */
const QuotePositionForm = ({ qf, position, posIndex }) => {
  const isStock = Boolean(position.is_stock_item);
  const hasVariants = !isStock && (position.variants || []).length > 0;
  const update = (field, value) => qf.updatePosition(posIndex, field, value);
  const [pickerOpen, setPickerOpen] = useState(false);

  // Die Menge wird nicht separat erfasst, sondern ist die erste Staffelmenge.
  const quantity = positionQuantity(position);
  const staffedCount = (position.staffed_prices || []).filter((sp) => Number(sp.quantity) > 0).length;
  const positionValue = position.total_price || 0;

  const available = isStock ? qf.availableStock(position.article_id, position.variant_id) : 0;
  const shortfall = isStock && quantity > available ? quantity - available : 0;

  return (
    <div className="space-y-0">
      {/* Lagerware-Kopfzeile */}
      <div className="flex items-center gap-2 flex-wrap mb-2" data-testid={`quote-pos-stock-bar-${posIndex}`}>
        {isStock ? (
          <>
            <span className="text-[11px] font-semibold uppercase tracking-wide px-2 py-1 rounded border bg-emerald-50 text-emerald-700 border-emerald-200 inline-flex items-center gap-1">
              <Warehouse className="h-3 w-3" /> Lagerware
            </span>
            <span className="text-xs text-gray-600">
              Verfügbar: <strong className="tabular-nums">{available.toLocaleString('de-DE')}</strong> Stk.
            </span>
            <Button
              type="button" size="sm" variant="outline" className="text-xs h-7"
              onClick={() => setPickerOpen(true)}
              data-testid={`quote-pos-stock-change-${posIndex}`}
            >
              Andere Lagerware
            </Button>
            <Button
              type="button" size="sm" variant="ghost" className="text-xs h-7 text-gray-500"
              onClick={() => qf.clearStockArticle(posIndex)}
              data-testid={`quote-pos-stock-clear-${posIndex}`}
            >
              <X className="h-3 w-3 mr-1" /> Keine Lagerware
            </Button>
          </>
        ) : (
          <Button
            type="button" size="sm" variant="outline" className="text-xs h-7"
            onClick={() => setPickerOpen(true)}
            data-testid={`quote-pos-stock-pick-${posIndex}`}
          >
            <Warehouse className="h-3 w-3 mr-1" /> Aus Lagerware wählen
          </Button>
        )}
      </div>

      <StockArticlePicker
        open={pickerOpen}
        onClose={() => setPickerOpen(false)}
        onSelect={(sa) => { qf.applyStockArticle(posIndex, sa); setPickerOpen(false); }}
        stockArticles={qf.stockArticles}
        availableStock={qf.availableStock}
      />
      <InquiryPositionForm
        showOrderImport={false}
        specsLocked={isStock}
        position={position}
        posIndex={posIndex}
        canRemove={qf.form.items.length > 1}
        articles={qf.articles}
        mitArtikeln={qf.mitArtikeln}
        laedtArtikel={qf.laedtArtikel}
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
        onSearchFocus={qf.schliesseAlleListen}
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

          {/* Artikelnummer des Kunden: läuft bis in die AB und steht nur auf dem
              Lieferschein (CLAUDE.md §5.15). Auch bei Lagerware – sie gehört zum
              Kundenauftrag, nicht zum Produkt. */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="text-xs text-gray-600 block mb-1" htmlFor={`quote-pos-customer-article-number-${posIndex}`}>
                Kunden-Artikelnummer
              </label>
              <Input
                id={`quote-pos-customer-article-number-${posIndex}`}
                value={position.customer_article_number || ''}
                onChange={(e) => update('customer_article_number', e.target.value)}
                maxLength={60}
                className="text-sm"
                data-testid={`quote-pos-customer-article-number-${posIndex}`}
              />
              {/* Der Server setzt die gemerkte Nummer ein (CLAUDE.md §5.15). */}
              <p className="text-xs text-gray-500" data-testid={`quote-pos-customer-article-number-hint-${posIndex}`}>
                Leer lassen: die zuletzt für diesen Kunden und Artikel verwendete Nummer wird eingesetzt.
              </p>
            </div>
          </div>

          {shortfall > 0 && (
            <div
              className="rounded border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900"
              data-testid={`quote-pos-stock-warning-${posIndex}`}
            >
              <strong>{shortfall.toLocaleString('de-DE')} Stk. mehr als auf Lager.</strong>{' '}
              Verfügbar sind {available.toLocaleString('de-DE')} Stk. Das Angebot lässt sich
              trotzdem speichern — die Differenz muss nachbestellt werden.
            </div>
          )}

          {/* Lagerware hat keinen Lieferanten und keine Lieferzeit: sie liegt
              fertig im Lager und wird über die Auftragsbestätigung ausgelagert. */}
          {!hasVariants && !isStock && (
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

          {isStock && (
            <>
              <label className="flex items-start gap-2 text-sm cursor-pointer select-none">
                <input
                  type="checkbox"
                  className="h-4 w-4 rounded mt-0.5"
                  checked={Boolean(position.advance_delivery)}
                  onChange={(e) => update('advance_delivery', e.target.checked)}
                  data-testid={`quote-pos-advance-${posIndex}`}
                />
                <span>
                  <span className="font-medium">Vorab-Lieferung</span>
                  <span className="block text-[11px] text-gray-500">
                    Nimmt der Kunde eine Teillieferung an? Mit Haken geht der
                    vorhandene Lagerbestand sofort raus und die Fehlmenge folgt aus
                    der Bestellung; ohne Haken wartet die Position, bis die ganze
                    Menge im Lager liegt und geht dann komplett.
                  </span>
                  <span className="block text-[11px] text-gray-400">
                    Nachbestellt wird die Fehlmenge in beiden Fällen — der Haken
                    steuert nur, wann ausgelagert werden darf.
                  </span>
                </span>
              </label>
              <p className="text-xs text-gray-500">
                Lagerware wird nur bestellt, soweit der Bestand sie nicht deckt. Was da
                ist, wird auf der Auftragsbestätigung über „Lagerware auslagern"
                entnommen — die Fehlmenge kommt automatisch in die Bestellung.
              </p>
            </>
          )}

          {hasVariants && (
          <QuoteVariantsSection
            variants={position.variants}
            position={position}
            resolveProperty={qf.resolveProperty}
            index={posIndex}
            quote={{ status: 'draft' }}
            taxFactor={qf.steuerFaktor}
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
