import React, { useRef, useEffect, useState } from 'react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { Package, Paperclip, Download, Upload, X, Calculator } from 'lucide-react';
import ProductSpecDisplay from '../../shared/ProductSpecDisplay';
import AlternativesDisplay from '../../shared/AlternativesDisplay';
import TemplateValuesDisplay from '../../shared/TemplateValuesDisplay';
import DynamicFormRenderer from '../../shared/DynamicFormRenderer';
import VariantsTable, { generateVariants } from './VariantsTable';
import ClicheCostsDisplay from '../../shared/ClicheCostsDisplay';

const PurchaseInquiryItemCard = ({
  item,
  index,
  editing,
  editForm,
  purchaseInquiry,
  article,
  suppliers,
  processingOptions,
  packagingOptions,
  resolveProperty,
  calculateMargin,
  updateItem,
  updateItemMultiple,
  handleFileUpload,
  removeAttachment,
  openPriceCalcModal,
  fileInputRefs,
  apiClient,
  colorCountOptions,
  productSettings,
}) => {
  const purchaseItem = purchaseInquiry.items?.find(p => p.position_number === item.position_number) || {};
  const editItem = editing ? editForm.salesItems[index] : item;
  
  // Generate variants if material_alternatives or staffed_prices exist
  // Use saved variants if available (from purchase inquiry item), otherwise generate fresh
  const savedVariants = purchaseItem.variants || [];
  const variants = savedVariants.length > 0 
    ? savedVariants 
    : generateVariants(item, resolveProperty, []);
  
  const salesPrice = item.price_per_1000 || 0;
  const purchasePrice = editing 
    ? editForm.salesItems[index]?.purchase_price_per_1000 
    : purchaseItem.purchase_price_per_1000;
  const margin = calculateMargin(salesPrice, purchasePrice);
  const marginValue = salesPrice - (purchasePrice || 0);

  const hasVariants = variants.length > 0;

  return (
    <div className="card" data-testid={`position-${index}`}>
      <div className="card-header flex justify-between items-center">
        <h3 className="card-title">Position {item.position_number}</h3>
        {!editing && (
          <Button 
            variant="outline" 
            size="sm"
            onClick={() => openPriceCalcModal({...item, price_calculation: purchaseItem.price_calculation}, index)}
            className="bg-green-50 border-green-300 text-green-700 hover:bg-green-100"
            data-testid={`price-calc-item-${index}`}
          >
            <Calculator className="h-3 w-3 mr-1" />
            Kalkulation
            {purchaseItem.price_calculation && (
              <span className="ml-1 text-xs bg-green-200 px-1 rounded">{'✓'}</span>
            )}
          </Button>
        )}
      </div>
      <div className="card-body space-y-6">
        
        {/* RPT/Purchasing fields section - hide Menge/EK/Lieferant when variants exist */}
        {!hasVariants && (
          item.rpt_infos && item.rpt_infos.length > 0 ? (
            <RptSection item={item} index={index} editing={editing} editForm={editForm} purchaseItem={purchaseItem} purchasePrice={purchasePrice} suppliers={suppliers} updateItem={updateItem} updateItemMultiple={updateItemMultiple} colorCountOptions={colorCountOptions} />
          ) : (
            <NoRptSection item={item} index={index} editing={editing} editForm={editForm} purchaseItem={purchaseItem} purchasePrice={purchasePrice} suppliers={suppliers} updateItem={updateItem} updateItemMultiple={updateItemMultiple} colorCountOptions={colorCountOptions} />
          )
        )}

        {/* When variants exist, only show Klischeekosten (not Menge/EK/Lieferant/Lieferzeit) */}
        {hasVariants && (
          <div className="p-3 bg-orange-50 rounded-lg border border-orange-200">
            <div className="grid grid-cols-2 gap-4">
              <ClicheCostsDisplay
                item={editing ? { ...item, ...editForm.salesItems[index] } : item}
                colorCountOptions={colorCountOptions}
                editing={editing}
                onChange={(v) => updateItem(index, 'cliche_costs', v)}
                testId={index}
              />
            </div>
          </div>
        )}

        {/* Produkt */}
        <ProductSection item={item} />

        {/* Produktspezifikation */}
        <SpecSection item={item} index={index} editing={editing} editItem={editItem} article={article} processingOptions={processingOptions} packagingOptions={packagingOptions} resolveProperty={resolveProperty} productSettings={productSettings} updateItem={updateItem} apiClient={apiClient} />

        {/* Staffelmengen */}
        {item.staffed_prices && item.staffed_prices.length > 0 && (
          <div className="border-t pt-4">
            <h4 className="font-semibold text-gray-900 mb-2 text-sm">Staffelmengen</h4>
            <div className="flex flex-wrap gap-2">
              {item.staffed_prices.map((staff, idx) => (
                <span key={idx} className="bg-gray-100 border rounded px-3 py-1 text-sm font-medium">
                  {(staff.quantity || 0).toLocaleString('de-DE')} Stk
                </span>
              ))}
            </div>
          </div>
        )}

        {/* Artikel (Material × Staffelmenge) */}
        {variants.length > 0 && (
          <VariantsTable
            variants={editing ? (editForm.salesItems[index]?.variants?.length > 0 ? editForm.salesItems[index].variants : variants) : variants}
            editing={editing}
            suppliers={suppliers}
            resolveProperty={resolveProperty}
            onUpdateVariant={(vi, fieldOrUpdates, value) => {
              const currentVariants = [...(editForm.salesItems[index]?.variants?.length > 0 ? editForm.salesItems[index].variants : variants)];
              const updates = typeof fieldOrUpdates === 'object' ? fieldOrUpdates : { [fieldOrUpdates]: value };
              currentVariants[vi] = { ...currentVariants[vi], ...updates };
              updateItem(index, 'variants', currentVariants);
            }}
            onApplyToAll={(vi) => {
              const currentVariants = [...(editForm.salesItems[index]?.variants?.length > 0 ? editForm.salesItems[index].variants : variants)];
              const source = currentVariants[vi];
              const updated = currentVariants.map((v, i) => i === vi ? v : {
                ...v,
                supplier_id: source.supplier_id,
                supplier_name: source.supplier_name,
                delivery_time_min: source.delivery_time_min,
                delivery_time_max: source.delivery_time_max,
              });
              updateItem(index, 'variants', updated);
            }}
          />
        )}

        {/* Anhänge */}
        <AttachmentsSection item={item} purchaseItem={purchaseItem} index={index} editing={editing} editForm={editForm} handleFileUpload={handleFileUpload} removeAttachment={removeAttachment} fileInputRefs={fileInputRefs} />
      </div>
    </div>
  );
};

/* ---- Sub-components ---- */

const PurchaseFields = ({ index, editing, editForm, purchaseItem, purchasePrice, item, suppliers, updateItem, updateItemMultiple, cols = 3 }) => (
  <div className={`grid grid-cols-${cols} gap-4 bg-gray-50 p-4 rounded`}>
    <div>
      <p className="text-xs text-gray-600">Menge</p>
      {editing ? (
        <Input type="number" min="0" value={editForm.salesItems[index]?.quantity || ''} onChange={(e) => updateItem(index, 'quantity', parseInt(e.target.value) || 0)} className="mt-1" data-testid={`quantity-${index}`} />
      ) : (
        <p className="font-medium text-lg">{(purchaseItem.quantity || item.quantity || 0).toLocaleString('de-DE')} St&uuml;ck</p>
      )}
    </div>
    <div>
      <p className="text-xs text-gray-600">Einkaufspreis/1000</p>
      {editing ? (
        <Input type="number" step="0.01" value={editForm.salesItems[index]?.purchase_price_per_1000 || ''} onChange={(e) => updateItem(index, 'purchase_price_per_1000', parseFloat(e.target.value) || null)} placeholder="Preis" className="mt-1" data-testid={`purchase-price-${index}`} />
      ) : (
        <p className="font-medium text-lg">{purchasePrice ? `${purchasePrice.toFixed(2)} €` : '-'}</p>
      )}
    </div>
    <div>
      <p className="text-xs text-gray-600">Lieferant</p>
      {editing ? (
        <select className="form-input mt-1 text-sm" value={editForm.salesItems[index]?.supplier_id || ''} onChange={(e) => { const sid = e.target.value; const s = suppliers.find(x => x.id === sid); updateItemMultiple(index, { supplier_id: sid || null, supplier_name: s?.name || null }); }} data-testid={`supplier-select-${index}`}>
          <option value="">Ausw&auml;hlen...</option>
          {suppliers.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
      ) : (
        <p className="font-medium">{purchaseItem.supplier_name || item.supplier_name || '-'}</p>
      )}
    </div>
  </div>
);

const DeliveryFields = ({ index, editing, editForm, purchaseItem, item, updateItem, colorCountOptions }) => (
  <div className="grid grid-cols-2 gap-4 p-3 bg-orange-50 rounded-lg border border-orange-200">
    <ClicheCostsDisplay
      item={editing ? { ...item, ...editForm.salesItems[index] } : item}
      colorCountOptions={colorCountOptions}
      editing={editing}
      onChange={(v) => updateItem(index, 'cliche_costs', v)}
      testId={index}
    />
    <div>
      <label className="text-xs text-gray-600 block mb-1">Lieferzeit (Wochen)</label>
      {editing ? (
        <div className="flex items-center gap-2">
          <Input type="number" min="0" value={editForm.salesItems[index]?.delivery_time_min || ''} onChange={(e) => updateItem(index, 'delivery_time_min', e.target.value || null)} placeholder="Von" className="text-sm w-20" data-testid={`delivery-time-min-${index}`} />
          <span className="text-gray-500">bis</span>
          <Input type="number" min="0" value={editForm.salesItems[index]?.delivery_time_max || ''} onChange={(e) => updateItem(index, 'delivery_time_max', e.target.value || null)} placeholder="Bis" className="text-sm w-20" data-testid={`delivery-time-max-${index}`} />
          <span className="text-gray-500">Wochen</span>
        </div>
      ) : (
        <p className="font-medium">
          {(purchaseItem.delivery_time_min || item.delivery_time_min) && (purchaseItem.delivery_time_max || item.delivery_time_max)
            ? `${purchaseItem.delivery_time_min || item.delivery_time_min} - ${purchaseItem.delivery_time_max || item.delivery_time_max} Wochen`
            : (purchaseItem.delivery_time_min || item.delivery_time_min)
              ? `${purchaseItem.delivery_time_min || item.delivery_time_min} Wochen`
              : (purchaseItem.delivery_time_max || item.delivery_time_max)
                ? `${purchaseItem.delivery_time_max || item.delivery_time_max} Wochen`
                : '-'}
        </p>
      )}
    </div>
  </div>
);

const RptSection = ({ item, index, editing, editForm, purchaseItem, purchasePrice, suppliers, updateItem, updateItemMultiple, colorCountOptions }) => (
  <div className="space-y-2">
    <PurchaseFields index={index} editing={editing} editForm={editForm} purchaseItem={purchaseItem} purchasePrice={purchasePrice} item={item} suppliers={suppliers} updateItem={updateItem} updateItemMultiple={updateItemMultiple} />
    
    <h4 className="font-semibold text-gray-900 text-sm">RPT-Info</h4>
    {item.rpt_infos.map((rpt, rptIndex) => (
      <div key={rptIndex} className="grid grid-cols-5 gap-4 bg-gray-50 p-3 rounded-lg text-sm">
        <div>
          <p className="text-xs text-gray-600">Bestellnummer</p>
          <p className="font-medium">{rpt.order_number || '-'}</p>
        </div>
        <div>
          <p className="text-xs text-gray-600">Datum</p>
          <p className="font-medium">{rpt.date ? new Date(rpt.date).toLocaleDateString('de-DE') : '-'}</p>
        </div>
        <div>
          <p className="text-xs text-gray-600">Menge</p>
          <p className="font-medium">{rpt.quantity ? rpt.quantity.toLocaleString('de-DE') : '-'} St&uuml;ck</p>
        </div>
        <div>
          <p className="text-xs text-gray-600">Einkaufspreis/1000</p>
          {editing ? (
            <Input type="number" step="0.01" value={editForm.salesItems[index]?.rpt_purchase_prices?.[rptIndex] ?? rpt.price_per_1000 ?? ''} onChange={(e) => {
              const items = [...editForm.salesItems];
              if (!items[index].rpt_purchase_prices) items[index].rpt_purchase_prices = [];
              items[index].rpt_purchase_prices[rptIndex] = parseFloat(e.target.value) || null;
              // use direct form update via parent
            }} placeholder="Preis" className="text-sm" data-testid={`rpt-purchase-price-${index}-${rptIndex}`} />
          ) : (
            <p className="font-medium">
              {(() => { const price = item.rpt_purchase_prices?.[rptIndex] || rpt.price_per_1000; return price ? `${parseFloat(price).toFixed(2)} €` : '-'; })()}
            </p>
          )}
        </div>
        <div>
          <p className="text-xs text-gray-600">Lieferant</p>
          <p className="font-medium">{rpt.supplier_name || '-'}</p>
        </div>
      </div>
    ))}
    
    <DeliveryFields index={index} editing={editing} editForm={editForm} purchaseItem={purchaseItem} item={item} updateItem={updateItem} colorCountOptions={colorCountOptions} />
  </div>
);

const NoRptSection = ({ item, index, editing, editForm, purchaseItem, purchasePrice, suppliers, updateItem, updateItemMultiple, colorCountOptions }) => (
  <div className="space-y-4">
    <PurchaseFields index={index} editing={editing} editForm={editForm} purchaseItem={purchaseItem} purchasePrice={purchasePrice} item={item} suppliers={suppliers} updateItem={updateItem} updateItemMultiple={updateItemMultiple} cols={4} />
    <DeliveryFields index={index} editing={editing} editForm={editForm} purchaseItem={purchaseItem} item={item} updateItem={updateItem} colorCountOptions={colorCountOptions} />
  </div>
);

const ProductSection = ({ item }) => (
  <div>
    <h4 className="font-semibold text-gray-900 mb-3 flex items-center">
      <Package className="h-5 w-5 mr-2" />
      Produkt
    </h4>
    <div className="grid grid-cols-2 gap-4">
      <div>
        <p className="text-sm text-gray-600">Produktname</p>
        <p className="font-medium">{item.article_name}</p>
      </div>
      {item.variant_number && (
        <div>
          <p className="text-sm text-gray-600">Artikel</p>
          <p className="font-medium">{item.variant_number}</p>
        </div>
      )}
    </div>
    <div className="grid grid-cols-2 gap-4 mt-2">
      <div className="text-sm">
        <p className="text-gray-500">Ma&szlig;e</p>
        <p className="font-medium">
          {(() => {
            const parts = [
              (item.width || item.length) ? `${item.width || '-'} x ${item.length || '-'} mm` : null,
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
    {/* Group indicator */}
    {item.group_id && (
      <div className="mt-2 bg-amber-50 border border-amber-200 rounded px-2.5 py-1.5 text-xs text-amber-700">
        Gruppiert für Mail-Zusammenfassung
      </div>
    )}
  </div>
);

const SpecEditForm = ({ editItem, index, article, productSettings, updateItem, apiClient }) => {
  const [template, setTemplate] = useState(null);

  useEffect(() => {
    const articleId = editItem.article_id;
    if (!articleId || !apiClient) {
      setTemplate(null);
      return;
    }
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
  }, [editItem.article_id, apiClient]);

  return (
    <div className="space-y-4">
      {/* Material */}
      {article?.has_material && (
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="text-xs text-gray-600">Material</label>
            <select className="form-input mt-1 text-sm" value={editItem.material || ''} onChange={(e) => updateItem(index, 'material', e.target.value)}>
              <option value="">Nicht angegeben</option>
              <option value="ldpe">LDPE</option><option value="hdpe">HDPE</option><option value="pp">PP</option>
              <option value="opp">OPP</option><option value="cpp">CPP</option><option value="pet">PET</option>
              <option value="pla">PLA</option><option value="paper">Papier</option><option value="cardboard">Karton</option>
            </select>
          </div>
          <div>
            <label className="text-xs text-gray-600">Materialst&auml;rke (&micro;)</label>
            <Input type="number" step="0.1" value={editItem.material_thickness || ''} onChange={(e) => updateItem(index, 'material_thickness', parseFloat(e.target.value) || null)} className="mt-1" />
          </div>
        </div>
      )}
      {/* Format */}
      <div className="grid grid-cols-3 gap-4">
        <div><label className="text-xs text-gray-600">Breite (mm)</label><Input type="number" step="0.1" value={editItem.width || ''} onChange={(e) => updateItem(index, 'width', parseFloat(e.target.value) || null)} className="mt-1" /></div>
        <div><label className="text-xs text-gray-600">L&auml;nge (mm)</label><Input type="number" step="0.1" value={editItem.length || ''} onChange={(e) => updateItem(index, 'length', parseFloat(e.target.value) || null)} className="mt-1" /></div>
        <div><label className="text-xs text-gray-600">Gewicht/1000 (kg)</label><Input type="number" step="0.1" value={editItem.weight_per_1000 || ''} onChange={(e) => updateItem(index, 'weight_per_1000', parseFloat(e.target.value) || null)} className="mt-1" /></div>
      </div>
      {/* Zus&auml;tzliche Ma&szlig;e */}
      {(editItem.bottom_width || editItem.bottom_fold || editItem.header_size || editItem.side_pocket || editItem.folds || editItem.flap) && (
        <div className="grid grid-cols-3 gap-4">
          {editItem.bottom_width !== undefined && editItem.bottom_width !== null && <div><label className="text-xs text-gray-600">Breite unten (mm)</label><Input type="number" step="0.1" value={editItem.bottom_width || ''} onChange={(e) => updateItem(index, 'bottom_width', parseFloat(e.target.value) || null)} className="mt-1" /></div>}
          {editItem.bottom_fold !== undefined && editItem.bottom_fold !== null && <div><label className="text-xs text-gray-600">Bodenfalte (mm)</label><Input type="number" step="0.1" value={editItem.bottom_fold || ''} onChange={(e) => updateItem(index, 'bottom_fold', parseFloat(e.target.value) || null)} className="mt-1" /></div>}
          {editItem.header_size !== undefined && editItem.header_size !== null && <div><label className="text-xs text-gray-600">Header (mm)</label><Input type="number" step="0.1" value={editItem.header_size || ''} onChange={(e) => updateItem(index, 'header_size', parseFloat(e.target.value) || null)} className="mt-1" /></div>}
          {editItem.side_pocket !== undefined && editItem.side_pocket !== null && <div><label className="text-xs text-gray-600">Seitentasche (mm)</label><Input type="number" step="0.1" value={editItem.side_pocket || ''} onChange={(e) => updateItem(index, 'side_pocket', parseFloat(e.target.value) || null)} className="mt-1" /></div>}
          {editItem.folds !== undefined && editItem.folds !== null && <div><label className="text-xs text-gray-600">Falten (mm)</label><Input type="number" step="0.1" value={editItem.folds || ''} onChange={(e) => updateItem(index, 'folds', parseFloat(e.target.value) || null)} className="mt-1" /></div>}
          {editItem.flap !== undefined && editItem.flap !== null && <div><label className="text-xs text-gray-600">Klappe (mm)</label><Input type="number" step="0.1" value={editItem.flap || ''} onChange={(e) => updateItem(index, 'flap', parseFloat(e.target.value) || null)} className="mt-1" /></div>}
        </div>
      )}
      {/* Druck (Hauptauswahl) */}
      {article?.has_printing && (
        <div className="grid grid-cols-2 gap-4">
          {/* Beide Felder aus Einstellungen → Produkt. Vorher standen hier
              hartcodierte Werte (one_sided/two_sided) bzw. ein Zahlenfeld — die
              gepflegten Options-Slugs passten in keins von beidem, die Felder
              blieben leer und überschrieben den Wert beim Speichern. */}
          <div>
            <label className="text-xs text-gray-600">Druckseiten</label>
            <select className="form-input mt-1 text-sm" value={editItem.print_sides || ''}
              onChange={(e) => updateItem(index, 'print_sides', e.target.value)}
              data-testid={`print-sides-${index}`}>
              <option value="">Kein Druck</option>
              {(productSettings?.print_sides_options || []).filter(o => o.is_active !== false).map(o => (
                <option key={o.value} value={o.value}>{o.label}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="text-xs text-gray-600">Farbanzahl</label>
            <select className="form-input mt-1 text-sm" value={editItem.color_count || ''}
              onChange={(e) => updateItem(index, 'color_count', e.target.value)}
              data-testid={`color-count-${index}`}>
              <option value="">Keine Angabe</option>
              {(productSettings?.color_count_options || []).filter(o => o.is_active !== false).map(o => (
                <option key={o.value} value={o.value}>{o.label}</option>
              ))}
            </select>
          </div>
        </div>
      )}

      {/* Produkt-Template (editierbar) */}
      {template ? (
        <div className="border-t pt-4 mt-2">
          <div className="flex items-center justify-between mb-2">
            <div>
              <div className="text-sm font-semibold">Produkt-Template</div>
              <div className="text-xs text-gray-500">{template.name} (v{template.version})</div>
            </div>
          </div>
          <div className="p-3 bg-gray-50 border border-gray-200 rounded-lg">
            <DynamicFormRenderer
              template={template}
              values={editItem.template_values || {}}
              onChange={(vals) => updateItem(index, 'template_values', vals)}
            />
          </div>
        </div>
      ) : editItem.article_id ? (
        <div className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded p-2">
          Kein Produkt-Template f&uuml;r diesen Artikel hinterlegt.
        </div>
      ) : null}
    </div>
  );
};

const SpecReadOnly = ({ item, resolveProperty }) => {
  return <ProductSpecDisplay item={item} resolveProperty={resolveProperty}  emptyMessage="Keine Spezifikationen" />;
};

const SpecSection = ({ item, index, editing, editItem, article, processingOptions, packagingOptions, resolveProperty, productSettings, updateItem, apiClient }) => (
  <div className="border-t pt-4">
    <h4 className="font-semibold text-gray-900 mb-3">Produktspezifikation</h4>
    {editing ? (
      <SpecEditForm editItem={editItem} index={index} article={article} processingOptions={processingOptions} packagingOptions={packagingOptions} productSettings={productSettings} updateItem={updateItem} apiClient={apiClient} />
    ) : (
      <div className="bg-gray-50 rounded-lg p-3">
        <SpecReadOnly item={item} resolveProperty={resolveProperty} />
      </div>
    )}
    <TemplateValuesDisplay
      templateId={item.template_id}
      templateVersion={item.template_version}
      templateValues={item.template_values}
      apiClient={apiClient}
    />
    <AlternativesSection item={item} resolveProperty={resolveProperty} />
  </div>
);

const AlternativesSection = AlternativesDisplay;

const AttachmentsSection = ({ item, purchaseItem, index, editing, editForm, handleFileUpload, removeAttachment, fileInputRefs }) => {
  // Im Nicht-Edit-Modus: Anhänge aus purchaseItem bevorzugen (dort werden sie gespeichert)
  const displayAttachments = editing
    ? (editForm.salesItems[index]?.attachments || [])
    : (purchaseItem?.attachments || item.attachments || []);

  return (
  <div className="border-t pt-4">
    <h5 className="text-sm font-semibold text-gray-700 mb-2 flex items-center gap-2">
      <Paperclip className="h-4 w-4" />
      Anh&auml;nge
    </h5>
    
    {displayAttachments.length > 0 ? (
      <div className="space-y-2">
        {displayAttachments.map((att) => (
          <div key={att.id} className="flex items-center gap-3 p-2 border rounded bg-gray-50">
            <Paperclip className="h-4 w-4 text-gray-400" />
            <div className="flex-1">
              <p className="text-sm font-medium">{att.filename}</p>
              <p className="text-xs text-gray-500">{att.file_size ? `${(att.file_size / 1024).toFixed(2)} KB` : ''}</p>
            </div>
            <Button size="sm" variant="outline" onClick={() => { const link = document.createElement('a'); link.href = `data:${att.file_type};base64,${att.file_data}`; link.download = att.filename; document.body.appendChild(link); link.click(); document.body.removeChild(link); }}>
              <Download className="h-4 w-4" />
            </Button>
            {editing && (
              <Button size="sm" variant="outline" className="text-red-600 hover:bg-red-50" onClick={() => removeAttachment(index, att.id)}>
                <X className="h-4 w-4" />
              </Button>
            )}
          </div>
        ))}
      </div>
    ) : (
      <p className="text-sm text-gray-500">Keine Anh&auml;nge</p>
    )}
    
    {editing && (
      <div className="mt-3">
        <input type="file" multiple ref={el => fileInputRefs.current[index] = el} onChange={(e) => handleFileUpload(index, Array.from(e.target.files))} className="hidden" accept=".pdf,.doc,.docx,.xls,.xlsx,.jpg,.jpeg,.png,.gif" />
        <Button type="button" variant="outline" size="sm" onClick={() => fileInputRefs.current[index]?.click()}>
          <Upload className="h-4 w-4 mr-2" />
          Datei hinzuf&uuml;gen
        </Button>
      </div>
    )}
  </div>
  );
};

export default PurchaseInquiryItemCard;
