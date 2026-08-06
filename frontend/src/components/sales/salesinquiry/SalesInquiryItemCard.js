import React from 'react';
import { Button } from '../../ui/button';
import { Package, Paperclip, Download } from 'lucide-react';
import ProductSpecDisplay from '../../shared/ProductSpecDisplay';
import AlternativesDisplay from '../../shared/AlternativesDisplay';
import TemplateValuesDisplay from '../../shared/TemplateValuesDisplay';
import { generateVariants } from '../../purchase/inquiry/VariantsTable';

const SalesInquiryItemCard = ({ item, index, resolveProperty, apiClient }) => (
  <div className="card" data-testid={`position-${index}`}>
    <div className="card-header">
      <h3 className="card-title">Position {item.position_number}</h3>
    </div>
    <div className="card-body space-y-6">
      {/* RPT-Info or Order Info */}
      {item.rpt_infos && item.rpt_infos.length > 0 ? (
        <RptInfoSection rptInfos={item.rpt_infos} />
      ) : (item.order_number || item.price_per_1000) ? (
        <OrderInfoSection item={item} />
      ) : null}

      {/* Klischeekosten und Lieferzeit */}
      {(item.cliche_costs || item.delivery_time_min || item.delivery_time_max) && (
        <div className="grid grid-cols-2 gap-4 p-3 bg-orange-50 rounded-lg border border-orange-200">
          <div>
            <p className="text-xs text-gray-600">Klischeekosten</p>
            <p className="font-medium">{item.cliche_costs ? `${item.cliche_costs.toFixed(2)} €` : '-'}</p>
          </div>
          <div>
            <p className="text-xs text-gray-600">Lieferzeit (Wochen)</p>
            <p className="font-medium">
              {item.delivery_time_min && item.delivery_time_max
                ? `${item.delivery_time_min} - ${item.delivery_time_max} Wochen`
                : item.delivery_time_min ? `${item.delivery_time_min} Wochen`
                : item.delivery_time_max ? `${item.delivery_time_max} Wochen` : '-'}
            </p>
          </div>
        </div>
      )}

      {/* Produkt */}
      <ProductSection item={item} />

      {/* Produktspezifikation */}
      <SpecSection item={item} resolveProperty={resolveProperty} apiClient={apiClient} />

      {/* Staffelmengen */}
      {item.staffed_prices && item.staffed_prices.length > 0 && (
        <div className="border-t pt-4">
          <h4 className="font-semibold text-gray-900 mb-2 text-sm">Staffelmengen</h4>
          <div className="flex flex-wrap gap-2">
            {item.staffed_prices.map((staff, idx) => (
              <span key={`staff-${staff.quantity || 0}-${idx}`} className="bg-gray-100 border rounded px-3 py-1 text-sm font-medium">
                {(staff.quantity || 0).toLocaleString('de-DE')} Stk
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Artikel (generiert aus Material-Alternativen × Staffelmengen) */}
      <VariantsPreview item={item} resolveProperty={resolveProperty} />
    </div>

    {/* Anh&auml;nge */}
    {item.attachments && item.attachments.length > 0 && (
      <div className="border-t pt-4 mt-4">
        <h5 className="text-sm font-semibold text-gray-700 mb-2">Anh&auml;nge:</h5>
        <div className="space-y-2">
          {item.attachments.map((att, attIndex) => (
            <div key={att.id || attIndex} className="flex items-center gap-3 p-2 border rounded bg-gray-50">
              <Paperclip className="h-4 w-4 text-gray-400" />
              <div className="flex-1">
                <p className="text-sm font-medium">{att.filename}</p>
                <p className="text-xs text-gray-500">{(att.file_size / 1024).toFixed(2)} KB</p>
              </div>
              <Button size="sm" variant="outline" onClick={() => {
                const link = document.createElement('a');
                link.href = `data:${att.file_type};base64,${att.file_data}`;
                link.download = att.filename;
                document.body.appendChild(link);
                link.click();
                document.body.removeChild(link);
              }}>
                <Download className="h-4 w-4" />
              </Button>
            </div>
          ))}
        </div>
      </div>
    )}
  </div>
);

/* ---- Sub-components ---- */

const RptInfoSection = ({ rptInfos }) => (
  <div className="space-y-2">
    <h4 className="font-semibold text-gray-900 text-sm">RPT-Info</h4>
    {rptInfos.map((rpt, rptIndex) => (
      <div key={`${rpt.order_number || 'rpt'}-${rpt.date || ''}-${rptIndex}`} className="grid grid-cols-5 gap-4 bg-gray-50 p-3 rounded-lg text-sm">
        <div><p className="text-xs text-gray-600">Bestellnummer</p><p className="font-medium">{rpt.order_number || '-'}</p></div>
        <div><p className="text-xs text-gray-600">Datum</p><p className="font-medium">{rpt.date ? new Date(rpt.date).toLocaleDateString('de-DE') : '-'}</p></div>
        <div><p className="text-xs text-gray-600">Menge</p><p className="font-medium">{rpt.quantity ? rpt.quantity.toLocaleString('de-DE') : '-'} St&uuml;ck</p></div>
        <div><p className="text-xs text-gray-600">Preis/1000</p><p className="font-medium text-primary">{rpt.price_per_1000 ? `${rpt.price_per_1000.toFixed(2)} €` : '-'}</p></div>
        <div><p className="text-xs text-gray-600">Lieferant</p><p className="font-medium">{rpt.supplier_name || '-'}</p></div>
      </div>
    ))}
  </div>
);

const OrderInfoSection = ({ item }) => (
  <div className="grid grid-cols-4 gap-4 bg-gray-50 p-4 rounded">
    <div><p className="text-xs text-gray-600">Bestellnummer</p><p className="font-medium">{item.order_number || '-'}</p></div>
    <div><p className="text-xs text-gray-600">Datum</p><p className="font-medium">{item.date ? new Date(item.date).toLocaleDateString('de-DE') : '-'}</p></div>
    <div><p className="text-xs text-gray-600">Menge</p><p className="font-medium text-lg">{item.quantity ? item.quantity.toLocaleString('de-DE') : '-'} St&uuml;ck</p></div>
    <div><p className="text-xs text-gray-600">Preis/1000 St&uuml;ck</p><p className="font-medium text-lg text-primary">{item.price_per_1000 ? `${item.price_per_1000.toFixed(2)} €` : '-'}</p></div>
  </div>
);

const ProductSection = ({ item }) => (
  <div>
    <h4 className="font-semibold text-gray-900 mb-3 flex items-center">
      <Package className="h-5 w-5 mr-2" />
      Produkt
    </h4>
    <div className="grid grid-cols-2 gap-4">
      <div><p className="text-sm text-gray-600">Artikelname</p><p className="font-medium">{item.article_name}</p></div>
      {item.variant_number && <div><p className="text-sm text-gray-600">Artikel</p><p className="font-medium">{item.variant_number}</p></div>}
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

const SpecSection = ({ item, resolveProperty, apiClient }) => {
  return (
    <div className="border-t pt-4">
      <h4 className="font-semibold text-gray-900 mb-3">Produktspezifikation</h4>
      <div className="bg-gray-50 rounded-lg p-3">
        <ProductSpecDisplay item={item} resolveProperty={resolveProperty} showBoxQuantity emptyMessage="Keine Spezifikationen" />
      </div>

      <TemplateValuesDisplay
        templateId={item.template_id}
        templateVersion={item.template_version}
        templateValues={item.template_values}
        apiClient={apiClient}
      />

      {/* Alternativen */}
      <AlternativesDisplay item={item} resolveProperty={resolveProperty} />
    </div>
  );
};

const VariantsPreview = ({ item, resolveProperty }) => {
  const variants = generateVariants(item, resolveProperty, []);
  if (variants.length <= 1) return null;

  return (
    <div className="border-t pt-4" data-testid="va-variants-preview">
      <h4 className="font-semibold text-gray-900 mb-2 text-sm">Artikel ({variants.length})</h4>
      <div className="overflow-x-auto">
        <table className="w-full text-sm border-collapse">
          <thead>
            <tr className="bg-gray-50 text-left">
              <th className="px-3 py-2 text-xs font-semibold text-gray-600 border-b">Artikel</th>
              <th className="px-3 py-2 text-xs font-semibold text-gray-600 border-b">Menge</th>
            </tr>
          </thead>
          <tbody>
            {variants.map((v, vi) => (
              <tr key={`${v.label || 'v'}-${vi}`} className={`border-b ${v.is_base ? 'bg-blue-50/50' : 'hover:bg-gray-50'}`}>
                <td className="px-3 py-2">
                  <div className="flex items-center gap-2">
                    {v.is_base && <span className="text-[10px] bg-blue-100 text-blue-700 px-1.5 py-0.5 rounded font-medium">Basis</span>}
                    <span className="font-medium">{v.label}</span>
                  </div>
                </td>
                <td className="px-3 py-2 font-medium">{v.quantity?.toLocaleString('de-DE')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export default SalesInquiryItemCard;
