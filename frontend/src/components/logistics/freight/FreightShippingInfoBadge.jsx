import React, { useState } from 'react';
import { ChevronDown, ChevronRight, Info } from 'lucide-react';

export const FreightShippingInfoBadge = ({ items }) => {
  const [open, setOpen] = useState(false);
  const info = items.find((i) => i.shipping_info)?.shipping_info;
  if (!info) return null;

  const hasDetails =
    info.delivery_address || info.labels || info.shipping_conditions || info.delivery_terms
    || info.delivery_time || info.sample_enol || info.calendar_week_request
    || info.max_pallet_height || info.has_loading_dock !== undefined;

  return (
    <div className="mt-1">
      <button
        className="flex items-center gap-1.5 text-xs text-blue-700 bg-blue-50 border border-blue-200 rounded px-2 py-1 hover:bg-blue-100 transition-colors"
        onClick={(e) => { e.stopPropagation(); setOpen(!open); }}
        data-testid="freight-shipping-info-toggle"
      >
        <Info className="h-3.5 w-3.5" />
        <span>Versand & Lager</span>
        {open ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
      </button>
      {open && hasDetails && (
        <div className="mt-1 grid grid-cols-2 gap-x-4 gap-y-1 text-xs bg-blue-50/50 border border-blue-100 rounded p-2" onClick={(e) => e.stopPropagation()}>
          {info.delivery_address && <div><span className="text-gray-500">Lieferadresse:</span> <span className="font-medium">{info.delivery_address}</span></div>}
          {info.delivery_country && <div><span className="text-gray-500">Land:</span> <span className="font-medium">{info.delivery_country}</span></div>}
          {info.delivery_terms && <div><span className="text-gray-500">Lieferbed.:</span> <span className="font-medium">{info.delivery_terms}</span></div>}
          {info.delivery_time && <div><span className="text-gray-500">Anlieferzeiten:</span> <span className="font-medium">{info.delivery_time}</span></div>}
          {info.calendar_week_request && <div><span className="text-gray-500">KW-Wunsch:</span> <span className="font-medium">KW {info.calendar_week_request}</span></div>}
          {info.shipping_conditions && <div><span className="text-gray-500">Versand:</span> <span className="font-medium">{info.shipping_conditions}</span></div>}
          {info.labels && <div><span className="text-gray-500">Etiketten:</span> <span className="font-medium">{info.labels}</span></div>}
          {info.sample_enol && <div><span className="text-gray-500">Muster ENOL:</span> <span className="font-medium">{info.sample_enol}</span></div>}
          {info.max_pallet_height && <div><span className="text-gray-500">Max. Palettenhöhe:</span> <span className="font-semibold text-amber-700">{info.max_pallet_height} cm</span></div>}
          <div><span className="text-gray-500">Hebebühne:</span> <span className={`font-semibold ${info.has_loading_dock ? 'text-emerald-700' : 'text-orange-700'}`}>{info.has_loading_dock ? 'Ja' : 'Nein'}</span></div>
        </div>
      )}
    </div>
  );
};
