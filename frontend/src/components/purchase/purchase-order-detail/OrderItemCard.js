import { masseText } from '../../shared/masse';
import React, { useEffect, useState } from 'react';
import { AlertTriangle, Package, Sparkles, Warehouse } from 'lucide-react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import ProductSpecDisplay from '../../shared/ProductSpecDisplay';
import AttachmentUploader from '../../shared/AttachmentUploader';
import TemplateValuesDisplay from '../../shared/TemplateValuesDisplay';
import DynamicFormRenderer from '../../shared/DynamicFormRenderer';
import ClicheCostsDisplay from '../../shared/ClicheCostsDisplay';

// Ist an dieser Position schon Ware erfasst? Dieselben Felder, mit denen der
// Server die Spezifikation sperrt (`purchase._ware_an_der_position`,
// CLAUDE.md §5.5d). Der Server prüft zusätzlich die Verpackungspositionen und
// bleibt maßgeblich; hier geht es nur darum, die Felder gar nicht erst
// anzubieten.
const menge = (wert) => (parseFloat(wert) || 0) > 0;
export const positionMitWare = (item) => Boolean(item && (
  (Array.isArray(item.deliveries) && item.deliveries.length > 0)
  || menge(item.delivered_quantity)
  || menge(item.received_quantity)
  || menge(item.sample_quantity)
  || item.sent_to_logistics
));

const OrderItemCard = ({
  item,
  index,
  editing,
  editItem,
  suppliers,
  productSettings,
  resolveProperty,
  updateItem,
  openDecorateModal,
  apiClient,
  order,
  toast,
}) => {
  const colorCountOptions = productSettings?.color_count_options || [];
  // Lagerware (auch die Fehlmenge einer Lagerware) und Positionen mit Ware:
  // die Spezifikation bleibt beim Bearbeiten nur lesbar (§5.5c, §5.5d).
  const lagerware = Boolean(item.is_stock_item || item.is_stock_shortfall);
  const specGesperrt = lagerware || positionMitWare(item);

  // Load product-template for dynamic form in edit mode
  const [template, setTemplate] = useState(null);
  useEffect(() => {
    const articleId = editing ? editItem?.article_id : item?.article_id;
    if (!editing || !articleId || !apiClient) { setTemplate(null); return; }
    let cancelled = false;
    (async () => {
      try {
        const res = await apiClient.get(`/articles/${articleId}/template`);
        if (!cancelled) setTemplate(res.data);
      } catch {
        if (!cancelled) setTemplate(null);
      }
    })();
    return () => { cancelled = true; };
  }, [editing, editItem?.article_id, item?.article_id, apiClient]);

  // Editable specification rendering
  const renderEditableSpecs = () => (
    <div className="border-t pt-4">
      <h4 className="font-semibold text-gray-900 text-sm mb-3">Produktspezifikation bearbeiten</h4>
      <div className="space-y-3">
        {/* Material */}
        <div>
          <p className="text-xs font-semibold text-gray-700 mb-1.5">Material</p>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs text-gray-500">Material</label>
              <select className="form-input w-full text-sm" value={editItem?.material || ''} onChange={(e) => updateItem(index, 'material', e.target.value)} data-testid={`item-material-${index}`}>
                <option value="">-- Auswählen --</option>
                {productSettings?.material_types?.map(opt => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
              </select>
            </div>
            <div>
              <label className="text-xs text-gray-500">Stärke (µ)</label>
              <Input type="number" value={editItem?.material_thickness ?? ''} onChange={(e) => updateItem(index, 'material_thickness', e.target.value ? parseFloat(e.target.value) : null)} data-testid={`item-thickness-${index}`} />
            </div>
          </div>
        </div>
        {/* Maße */}
        <div>
          <p className="text-xs font-semibold text-gray-700 mb-1.5">Maße</p>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="text-xs text-gray-500">Breite (mm)</label>
              <Input type="number" step="0.1" value={editItem?.width ?? ''} onChange={(e) => updateItem(index, 'width', e.target.value ? parseFloat(e.target.value) : null)} data-testid={`item-width-${index}`} />
            </div>
            <div>
              <label className="text-xs text-gray-500">Länge (mm)</label>
              <Input type="number" step="0.1" value={editItem?.length ?? ''} onChange={(e) => updateItem(index, 'length', e.target.value ? parseFloat(e.target.value) : null)} data-testid={`item-length-${index}`} />
            </div>
            <div>
              <label className="text-xs text-gray-500">Gewicht/1000 (kg)</label>
              <Input type="number" step="0.1" value={editItem?.weight_per_1000 ?? ''} onChange={(e) => updateItem(index, 'weight_per_1000', e.target.value ? parseFloat(e.target.value) : null)} data-testid={`item-weight-${index}`} />
            </div>
          </div>
        </div>
        {/* Druck */}
        <div>
          <p className="text-xs font-semibold text-gray-700 mb-1.5">Druck</p>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs text-gray-500">Druckseiten</label>
              <select className="form-input w-full text-sm" value={editItem?.print_sides || 'none'} onChange={(e) => updateItem(index, 'print_sides', e.target.value)} data-testid={`item-print-sides-${index}`}>
                <option value="none">Kein Druck</option>
                {productSettings?.print_sides_options?.map(opt => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
              </select>
            </div>
            <div>
              <label className="text-xs text-gray-500">Farben</label>
              <select className="form-input w-full text-sm" value={editItem?.color_count || '0'} onChange={(e) => updateItem(index, 'color_count', e.target.value)} data-testid={`item-color-count-${index}`}>
                <option value="0">0</option>
                {productSettings?.color_count_options?.map(opt => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
              </select>
            </div>
          </div>
        </div>

        {/* Produkt-Template (dynamisch, editierbar) */}
        {template ? (
          <div className="border-t pt-3">
            <div className="flex items-center justify-between mb-2">
              <div>
                <div className="text-xs font-semibold text-gray-700">Produkt-Template</div>
                <div className="text-[10px] text-gray-500">{template.name} (v{template.version})</div>
              </div>
            </div>
            <div className="p-3 bg-gray-50 border border-gray-200 rounded-lg" data-testid={`order-template-edit-${index}`}>
              <DynamicFormRenderer
                template={template}
                values={editItem?.template_values || {}}
                onChange={(vals) => updateItem(index, 'template_values', vals)}
              />
            </div>
          </div>
        ) : editItem?.article_id ? (
          <div className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded p-2">
            Kein Produkt-Template für diesen Artikel hinterlegt.
          </div>
        ) : null}
      </div>
    </div>
  );

  return (
    <div className="card">
      <div className="card-header flex justify-between items-center">
        <div className="min-w-0">
          <h3 className="card-title flex items-center gap-2 flex-wrap">
            <Package className="h-4 w-4" />
            Position {item.position_number} - {item.article_name}
            {/* Fehlmenge einer Lagerware: nur der vom Bestand nicht gedeckte
                Rest wird bestellt (§5.5c). */}
            {item.is_stock_shortfall && (
              <span
                className="text-xs bg-amber-50 text-amber-700 border border-amber-200 px-2 py-0.5 rounded-full inline-flex items-center gap-1"
                data-testid={`order-item-stock-shortfall-${index}`}
              >
                <Warehouse className="h-3 w-3" /> Fehlmenge Lagerware
              </span>
            )}
            {item.decorated_number && (
              <span className="text-xs bg-[#86154B]/10 text-[#86154B] px-2 py-0.5 rounded-full">{item.decoration_name || item.decorated_number}</span>
            )}
            {item.source_order_number && (
              <span className="text-xs bg-gray-100 text-gray-600 px-2 py-0.5 rounded-full" title={`Ursprung: ${item.source_order_number}`}>
                {item.source_order_number}{item.source_customer_name ? ` – ${item.source_customer_name}` : ''}
              </span>
            )}
          </h3>
          {/* Artikelnummer wie auf dem Beleg (pdf_service._render_position_row). */}
          {item.variant_number && (
            <p
              className="text-xs text-gray-500 mt-0.5"
              data-testid={`order-item-variant-number-${index}`}
            >
              Artikel {item.variant_number}
            </p>
          )}
        </div>
        {!editing && (
          <Button variant="outline" size="sm" onClick={() => openDecorateModal(item, index)}
            className={`${item.decorations && Object.keys(item.decorations).length > 0 ? 'bg-[#86154B]/5 border-[#86154B]/30 text-[#86154B]' : ''}`}
            data-testid={`decorate-btn-${index}`}>
            <Sparkles className="h-3 w-3 mr-1" />Schmücken
            {item.decorations && Object.keys(item.decorations).length > 0 && <span className="ml-1 text-xs bg-[#86154B]/20 px-1 rounded">✓</span>}
          </Button>
        )}
      </div>
      <div className="card-body space-y-4">
        {/* Das Angebot berechnet dem Kunden Klischee, der Einkauf des
            Lieferanten ist nicht bekannt (§5.4). Weg, sobald das Klischeefeld
            geändert und gespeichert ist. */}
        {(editing ? editItem?.cliche_ek_pruefen : item.cliche_ek_pruefen) && (
          <div
            className="flex items-start gap-2 bg-yellow-50 border border-yellow-200 text-yellow-800 rounded-lg p-2 text-xs"
            data-testid={`cliche-ek-pruefen-${index}`}
          >
            <AlertTriangle className="h-3.5 w-3.5 mt-0.5 shrink-0" />
            <span>
              Klischee EK prüfen: Im Angebot sind Klischeekosten berechnet, der Einkaufsbetrag
              des Lieferanten ist nicht bekannt. Bitte hier eintragen (0, wenn keine anfallen).
            </span>
          </div>
        )}
        {/* Menge, Preis, Lieferzeit */}
        <div className="grid grid-cols-4 gap-4">
          <div>
            <p className="text-xs text-gray-600 mb-1">Menge</p>
            {editing ? (
              <Input type="number" value={editItem?.quantity || ''} onChange={(e) => updateItem(index, 'quantity', parseInt(e.target.value) || 0)} data-testid={`item-quantity-${index}`} />
            ) : (
              <p className="font-medium">{item.quantity?.toLocaleString('de-DE')} Stück</p>
            )}
          </div>
          <div>
            <p className="text-xs text-gray-600 mb-1">EK / 1.000 Stk.</p>
            {editing ? (
              <Input type="number" step="0.01" value={editItem?.purchase_price_per_1000 != null ? Math.round(editItem.purchase_price_per_1000 * 100) / 100 : (editItem?.price_per_1000 != null ? Math.round(editItem.price_per_1000 * 100) / 100 : '')} onChange={(e) => updateItem(index, 'purchase_price_per_1000', e.target.value)} data-testid={`item-price-per-1000-${index}`} className="font-semibold" />
            ) : (
              <p className="font-semibold text-primary">{(item.purchase_price_per_1000 || item.price_per_1000 || 0).toFixed(2)} € / 1.000</p>
            )}
          </div>
          <div>
            <p className="text-xs text-gray-600 mb-1">Gesamtpreis</p>
            {(() => {
              const displayItem = editing ? editItem : item;
              const ekPrice = displayItem?.purchase_price_per_1000 || displayItem?.price_per_1000 || 0;
              const qty = displayItem?.quantity || 0;
              const computedTotal = Math.round((qty / 1000) * ekPrice * 100) / 100;
              return <p className="font-semibold text-primary">{computedTotal.toFixed(2)} €</p>;
            })()}
          </div>
          <div>
            <p className="text-xs text-gray-600 mb-1">Lieferzeit (Wochen)</p>
            {editing ? (
              <div className="flex gap-1 items-center">
                <Input type="number" min="0" className="w-16 text-sm" placeholder="von" value={editItem?.delivery_time_min ?? ''} onChange={(e) => updateItem(index, 'delivery_time_min', e.target.value ? parseInt(e.target.value) : null)} data-testid={`item-delivery-min-${index}`} />
                <span className="text-gray-400 text-xs">–</span>
                <Input type="number" min="0" className="w-16 text-sm" placeholder="bis" value={editItem?.delivery_time_max ?? ''} onChange={(e) => updateItem(index, 'delivery_time_max', e.target.value ? parseInt(e.target.value) : null)} data-testid={`item-delivery-max-${index}`} />
              </div>
            ) : (
              <p className="font-medium">
                {item.delivery_time_min && item.delivery_time_max
                  ? `${item.delivery_time_min} - ${item.delivery_time_max} Wo.`
                  : item.delivery_time_min
                    ? `ab ${item.delivery_time_min} Wo.`
                    : item.delivery_time_max
                      ? `bis ${item.delivery_time_max} Wo.`
                      : '–'}
              </p>
            )}
          </div>
        </div>

        {/* Klischeekosten + Lieferant in edit mode */}
        {editing && (
          <div className="grid grid-cols-4 gap-4">
            <ClicheCostsDisplay
              item={{ ...item, ...editItem }}
              colorCountOptions={colorCountOptions}
              editing
              onChange={(v) => updateItem(index, 'cliche_costs', v)}
              testId={`item-${index}`}
            />
            <div className="col-span-2">
              <p className="text-xs text-gray-600 mb-1">Lieferant</p>
              <select
                className="form-input w-full text-sm"
                value={editItem?.supplier_id || ''}
                onChange={(e) => updateItem(index, 'supplier_id', e.target.value || null)}
                data-testid={`item-supplier-${index}`}
              >
                <option value="">-- Lieferant wählen --</option>
                {(suppliers || []).map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}{s.supplier_number ? ` (#${s.supplier_number})` : ''}
                  </option>
                ))}
              </select>
            </div>
          </div>
        )}

        {/* Einkaufsinformationen (read-only) */}
        {!editing && (item.supplier_name || item.cliche_costs !== null || item.delivery_time_min || item.delivery_time_max || item.supplier_delivery_time_min || item.supplier_delivery_time_max) && (
          <div className="bg-blue-50 border border-blue-200 rounded-lg p-3">
            <h4 className="font-semibold text-blue-800 mb-2 text-sm flex items-center gap-2">
              <Package className="h-4 w-4" />
              Einkaufsinformationen
            </h4>
            <div className="grid grid-cols-3 gap-4 text-sm">
              {item.supplier_name && (
                <div>
                  <span className="text-[#86154B]">Lieferant:</span>
                  <span className="font-medium ml-2" data-testid={`item-supplier-name-${index}`}>{item.supplier_name}</span>
                </div>
              )}
              {(item.cliche_costs !== null && item.cliche_costs !== undefined) && (
                <ClicheCostsDisplay item={item} colorCountOptions={colorCountOptions} testId={`item-${index}`} compact />
              )}
              {(item.supplier_delivery_time_min || item.supplier_delivery_time_max) && (
                <div>
                  <span className="text-[#86154B]">Lieferant-Lieferzeit:</span>
                  <span className="font-medium ml-2">
                    {item.supplier_delivery_time_min && item.supplier_delivery_time_max
                      ? `${item.supplier_delivery_time_min} - ${item.supplier_delivery_time_max} Wo.`
                      : item.supplier_delivery_time_min
                        ? `ab ${item.supplier_delivery_time_min} Wo.`
                        : `bis ${item.supplier_delivery_time_max} Wo.`
                    }
                  </span>
                </div>
              )}
            </div>
          </div>
        )}

        {/* Maße & Gewicht */}
        <div className="grid grid-cols-2 gap-4 mt-2">
          <div className="text-sm">
            <p className="text-gray-500">Maße</p>
            <p className="font-medium">
              {(() => {
                const parts = [
                  masseText(item.width, item.length) || null,
                  item.bottom_width ? `Breite u.: ${item.bottom_width}` : null,
                  item.bottom_fold ? `Bodenf.: ${item.bottom_fold}` : null,
                  item.header_size ? `Header: ${item.header_size}` : null,
                  item.side_pocket ? `Seit.: ${item.side_pocket}` : null,
                  item.folds ? `Falten: ${item.folds}` : null,
                  item.flap ? `Klappe: ${item.flap}` : null
                ].filter(Boolean);
                return parts.length > 0 ? parts.join(' | ') : '-';
              })()}
            </p>
          </div>
          <div className="text-sm">
            <p className="text-gray-500">Gewicht</p>
            <p className="font-medium">{item.weight_per_1000 ? `${item.weight_per_1000} kg/1000` : '-'}</p>
          </div>
        </div>

        {/* Specs section */}
        {editing && !specGesperrt ? renderEditableSpecs() : (
          <div className="border-t pt-4">
            <div className="flex items-center justify-between mb-3">
              <h4 className="font-semibold text-gray-900 text-sm">Produktspezifikation</h4>
              {item.decorated_number && (
                <span className="text-xs bg-[#86154B]/10 text-[#86154B] px-2 py-0.5 rounded-full flex items-center gap-1">
                  <Sparkles className="h-3 w-3" />{item.decoration_name || item.decorated_number}
                </span>
              )}
            </div>
            {editing && lagerware && (
              <p className="text-xs text-gray-500 mb-2" data-testid={`spez-lagerware-${index}`}>
                Lagerware: Spezifikation wird am Artikel gepflegt.
              </p>
            )}
            {editing && !lagerware && (
              <p className="text-xs text-gray-500 mb-2" data-testid={`spez-gesperrt-${index}`}>
                Spezifikation gesperrt: zu dieser Position ist bereits Ware erfasst.
              </p>
            )}
            {/* Das Gewicht gehört nicht zum Artikel (nicht im Fingerprint) und
                bleibt deshalb auch bei gesperrter Spezifikation änderbar. */}
            {editing && (
              <div className="mb-3 max-w-[12rem]">
                <label className="text-xs text-gray-500">Gewicht/1000 (kg)</label>
                <Input type="number" step="0.1" value={editItem?.weight_per_1000 ?? ''} onChange={(e) => updateItem(index, 'weight_per_1000', e.target.value ? parseFloat(e.target.value) : null)} data-testid={`item-weight-${index}`} />
              </div>
            )}
            <div className="bg-gray-50 rounded-lg p-3">
              <ProductSpecDisplay item={item} resolveProperty={resolveProperty} decorations={item.decorations} />
            </div>

            <TemplateValuesDisplay
              templateId={item.template_id}
              templateVersion={item.template_version}
              templateValues={item.template_values}
              apiClient={apiClient}
              decorations={item.decorations}
            />

            {/* Staffelmengen */}
            {item.staffed_prices && item.staffed_prices.length > 0 && (
              <div className="mt-3 border-t pt-3">
                <h5 className="font-semibold text-gray-900 mb-2 text-sm">Staffelmengen</h5>
                <div className="flex flex-wrap gap-2">
                  {item.staffed_prices.map((staff, idx) => (
                    <span key={idx} className="bg-gray-100 border rounded px-3 py-1 text-sm font-medium">
                      {(staff.quantity || 0).toLocaleString('de-DE')} Stk
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Notiz für den Lieferanten: steht auf dem Bestell-PDF unter der
            Spezifikation, auf keinem Kundenbeleg (CLAUDE.md §5.5g). */}
        {(editing || item.notes) && (
          <div className="border-t pt-4">
            <label
              className="font-semibold text-gray-900 text-sm mb-2 block"
              htmlFor={`order-item-notes-${index}`}
            >
              Notiz für den Lieferanten
            </label>
            {editing ? (
              <textarea
                id={`order-item-notes-${index}`}
                className="form-input w-full text-sm"
                rows={3}
                maxLength={2000}
                value={editItem?.notes ?? ''}
                onChange={(e) => updateItem(index, 'notes', e.target.value)}
                data-testid={`order-item-notes-${index}`}
              />
            ) : (
              <p
                className="text-sm text-gray-900 whitespace-pre-wrap"
                data-testid={`order-item-notes-view-${index}`}
              >
                {item.notes}
              </p>
            )}
          </div>
        )}

        {/* Anhänge — bei Sammelbestellungen gehört die Position dem Herkunftskunden */}
        <AttachmentUploader
          readOnly={!editing}
          customerId={item.source_customer_id || order?.customer_id}
          attachments={(editing ? editItem?.attachments : item.attachments) || []}
          onChange={(next) => updateItem(index, 'attachments', next)}
          apiClient={apiClient}
          toast={toast}
          readOnlyHint={'Zum Hochladen oben auf „Bearbeiten" klicken'}
          testIdPrefix={`position-${index}-attachment`}
        />
      </div>
    </div>
  );
};

export default OrderItemCard;
