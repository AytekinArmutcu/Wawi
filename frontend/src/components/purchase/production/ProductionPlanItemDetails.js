import { masseText } from '../../shared/masse';
import React from 'react';
import { Package, Layers } from 'lucide-react';
import AttachmentList from '../../shared/AttachmentList';
import TemplateValuesDisplay from '../../shared/TemplateValuesDisplay';
import DeliveriesSection from './DeliveriesSection';

const ProductionPlanItemDetails = ({ entryId, loadingItems, orderItems, resolveProperty, formatDimensions, apiClient, entryWeek, entryYear, onDeliveriesChanged }) => {
  const isLoading = loadingItems[entryId];
  const container = orderItems[entryId];
  const items = container?.items;
  const customer = container?.customer;

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-8">
        <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-[#86154B]"></div>
        <span className="ml-2 text-gray-500">Positionen werden geladen...</span>
      </div>
    );
  }

  if (!items || items.length === 0) {
    return (
      <div className="py-8 text-center text-gray-500">
        <Layers className="h-8 w-8 mx-auto mb-2 text-gray-300" />
        <p>Keine Positionen gefunden</p>
      </div>
    );
  }

  return (
    <div className="p-4">
      <div className="flex items-center gap-2 mb-3">
        <Package className="h-5 w-5 text-[#86154B]" />
        <h4 className="font-semibold text-gray-900">
          Positionen ({items.length})
        </h4>
      </div>
      <div className="space-y-3">
        {items.map((item, idx) => (
          <ItemCard
            key={item.id || idx}
            item={item}
            idx={idx}
            entryId={entryId}
            resolveProperty={resolveProperty}
            formatDimensions={formatDimensions}
            apiClient={apiClient}
            customer={customer}
            orderContext={orderItems[entryId]}
            entryWeek={entryWeek}
            entryYear={entryYear}
            onDeliveriesChanged={onDeliveriesChanged}
          />
        ))}
      </div>
    </div>
  );
};

const PropertyField = ({ label, value }) => (
  <div style={{ breakInside: 'avoid' }} className="mb-2">
    <span className="text-gray-500">{label}:</span>
    <div className="font-medium">{value}</div>
  </div>
);

const ItemCard = ({ item, idx, entryId, resolveProperty, formatDimensions, apiClient, customer, orderContext, entryWeek, entryYear, onDeliveriesChanged }) => {
  const isReady = item.ready_for_incoming;
  // Realen Item-Index in der raw PO items[]-Liste; nötig für Downstream-Endpoints
  // (Deviation-Mail, Nachproduktion) bei composite entry_ids (Split pro Lieferant).
  const realIndex = typeof item._real_index === 'number' ? item._real_index : idx;
  // Order-ID = reine PO-ID (composite entry_id per `::` splitten)
  const orderId = entryId.split('::')[0];

  const materialText = item.material ? [
    `${resolveProperty(item.material, 'material')} ${item.material_thickness || item.thickness || ''} \u00b5`.trim(),
    ...(item.compound_materials || []).filter(cm => cm.material && cm.thickness).map(cm =>
      `${resolveProperty(cm.material, 'material')} ${cm.thickness} \u00b5`
    )
  ].filter(Boolean).join(' / ') : null;

  // `print_sides` und `color_count` sind Options-Slugs aus Einstellungen → Produkt
  // (z. B. `ds1`/`ds2`, `fz`/`fz2`) – nicht `one_sided`/`two_sided` und keine Zahlen.
  // Die frühere Hartcodierung zeigte deshalb jeden Wert außer `one_sided` als
  // „Beidseitig", und `parseInt('fz')` (NaN) verschluckte die Farbanzahl ganz.
  // Auflösung über den Resolver, wie in shared/ProductSpecDisplay.js.
  const hasPrintSides = item.print_sides && item.print_sides !== 'none';
  const hasColorCount = item.color_count && String(item.color_count) !== '0';
  const printText = (hasPrintSides || hasColorCount) ? [
    hasPrintSides ? resolveProperty(item.print_sides, 'print_sides') : null,
    hasColorCount ? resolveProperty(item.color_count, 'color_count') : null,
  ].filter(Boolean).join(' / ') : null;

  return (
    <div className={`border rounded-lg p-3 ${isReady ? 'bg-green-50 border-green-200' : 'bg-gray-50'}`} data-testid={`item-card-${idx}`}>
      <div className="flex items-start justify-between mb-2">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold bg-blue-100 text-blue-800 px-2 py-0.5 rounded">
            Pos. {item.position_number || idx + 1}
          </span>
          <span className="font-medium">{item.article_name}</span>
          {item.variant_number && (
            <span className="text-sm text-gray-500">({item.variant_number})</span>
          )}
          {isReady && (
            <span className="text-xs font-medium bg-green-100 text-green-800 px-2 py-0.5 rounded border border-green-300" data-testid={`ready-badge-${idx}`}>
              Im Wareneingang
            </span>
          )}
        </div>
        <span className="font-semibold text-[#86154B]">
          {new Intl.NumberFormat('de-DE').format(item.quantity)} Stk
        </span>
      </div>

      {/* Lieferungen (mit integrierter Toleranz-Anzeige + Aktions-Buttons unten rechts) */}
      <DeliveriesSection
        entryId={entryId}
        itemIndex={idx}
        initialDeliveries={item.deliveries || []}
        targetQuantity={item.quantity}
        apiClient={apiClient}
        defaultWeek={entryWeek}
        defaultYear={entryYear}
        onChange={() => onDeliveriesChanged?.(entryId)}
        deviationContext={{
          order_id: orderId,
          item_index: realIndex,
          order_number: item.order_number || orderContext?.order_number,
          article_name: item.article_name,
          article_id: item.article_id,
          dimensions: masseText(item.width, item.length),
          customer_email: customer?.email || '',
          customer_name: customer?.name || '',
          deviation_email_sent: item.deviation_email_sent,
        }}
      />

      <div className="text-sm" style={{ columns: '4', columnGap: '0.75rem' }}>
        <PropertyField label="Format" value={formatDimensions(item)} />
        {materialText && <PropertyField label="Material" value={materialText} />}
        {printText && <PropertyField label="Druck" value={printText} />}
        {item.weight_per_1000 && <PropertyField label="Gewicht/1000" value={`${item.weight_per_1000} kg`} />}
      </div>

      {/* Produkt-Template Werte */}
      <TemplateValuesDisplay
        templateId={item.template_id}
        templateVersion={item.template_version}
        templateValues={item.template_values}
        apiClient={apiClient}
        compact
        showAlternatives={false}
      />

      <div className="mt-2 pt-2 border-t flex justify-between items-center text-sm">
        <div>
          <span className="text-gray-500">Lieferant:</span>
          <span className="ml-2 font-medium">{item.supplier_name || '-'}</span>
        </div>
      </div>

      {/* Anh\u00e4nge */}
      <AttachmentList attachments={item.attachments} />
    </div>
  );
};

export default ProductionPlanItemDetails;
