import React from 'react';
import { ChevronDown, ChevronRight, FileUp, CheckCircle2, FileText, Edit2, Trash2, Upload, X } from 'lucide-react';
import { Button } from '../../ui/button';
import { FRACHT, logistikKlasse, logistikLabel } from '../../shared/logistikStatus';
import GemischteKunden from './GemischteKundenBadge';

export const RegisteredFreightList = ({
  items, expandedIds, onToggleExpand,
  onEdit, onDelete, onDownloadDeliveryNotePdf,
  onUploadDoc, onDeleteDoc, onDownloadDoc,
}) => (
  <>
    {items.map((f) => (
      <div key={f.id} className="border rounded-lg">
        <div className="flex items-center gap-2 p-3 cursor-pointer hover:bg-gray-50" onClick={() => onToggleExpand(f.id)}>
          {expandedIds.has(f.id) ? <ChevronDown className="h-4 w-4 text-gray-400" /> : <ChevronRight className="h-4 w-4 text-gray-400" />}
          <div className="flex-1 grid grid-cols-10 gap-2 text-sm items-center">
            <span className="font-mono text-xs font-medium">{f.freight_number || '-'}</span>
            <span className="truncate">{f.carrier || '-'}</span>
            <span className="min-w-0">
              <span className="block truncate">{f.customer_name || '-'}</span>
              <GemischteKunden fracht={f} className="inline-block mt-0.5" />
            </span>
            <span>{f.pickup_date ? new Date(f.pickup_date).toLocaleDateString('de-DE') : '-'}</span>
            <span className="truncate text-xs">{[f.delivery_zip, f.delivery_city].filter(Boolean).join(' ') || '-'}</span>
            <span className="text-center text-xs">
              {f.pack_type === 'palette' ? `${f.palette_width || '-'}x${f.palette_length || '-'}x${f.palette_height || '-'} cm` : 'Paket'}
            </span>
            <span className="text-right">{f.weight_kg ? `${f.weight_kg} kg` : '-'}</span>
            <span className="text-right font-medium">{f.price ? `${Number(f.price).toFixed(2)} €` : '-'}</span>
            <span className="text-right font-medium text-green-700">{f.transport_costs ? `${Number(f.transport_costs).toFixed(2)} €` : '-'}</span>
            <div className="flex items-center gap-1 justify-end">
              <span className={`text-xs px-2 py-0.5 rounded-full ${logistikKlasse(FRACHT, f.status)}`}>{logistikLabel(FRACHT, f.status)}</span>
              {f.has_customer_delivery_note && <FileUp className="h-3.5 w-3.5 text-blue-500" title="Kunden-Lieferschein vorhanden" data-testid={`customer-dn-icon-${f.id}`} />}
              {f.sent_to_warehouse && <CheckCircle2 className="h-3.5 w-3.5 text-green-600" title="Im Warenausgang" />}
            </div>
          </div>
        </div>
        {expandedIds.has(f.id) && (
          <div className="px-4 pb-4 border-t bg-gray-50/50 space-y-3 pt-3">
            <div className="flex items-center justify-between">
              <p className="text-xs text-gray-500">Bestellung: {f.order_number || '-'} | Beschreibung: {f.content_description || '-'}</p>
              <div className="flex gap-2">
                {f.sent_to_warehouse && (
                  <span className="inline-flex items-center gap-1 text-xs text-green-700 bg-green-50 border border-green-200 px-2 py-1 rounded">
                    <CheckCircle2 className="h-3 w-3" /> Im Warenausgang
                  </span>
                )}
                {f.delivery_note_id && (
                  <Button size="sm" variant="outline" className="h-7 text-xs text-[#86154B] border-[#86154B]/30 hover:bg-[#86154B]/5" onClick={() => onDownloadDeliveryNotePdf(f.delivery_note_id, f)}>
                    <FileText className="h-3 w-3 mr-1" /> Lieferschein PDF
                  </Button>
                )}
                <Button size="sm" variant="outline" className="h-7 text-xs" onClick={() => onEdit(f)}>
                  <Edit2 className="h-3 w-3 mr-1" /> Bearbeiten
                </Button>
                <Button size="sm" variant="outline" className="h-7 text-xs text-red-600 hover:bg-red-50" onClick={() => onDelete(f.id)}>
                  <Trash2 className="h-3 w-3 mr-1" /> Löschen
                </Button>
              </div>
            </div>
            <div>
              <p className="text-xs font-medium text-gray-600 mb-2">Dokumente ({(f.documents || []).length})</p>
              <div className="flex flex-wrap gap-2 mb-2">
                {(f.documents || []).map((doc) => (
                  <div key={doc.id} className="flex items-center gap-1 border rounded px-2 py-1 text-xs bg-white cursor-pointer hover:bg-blue-50 group" onClick={() => onDownloadDoc(f.id, doc)}>
                    <FileUp className="h-3 w-3 text-blue-500" />
                    <span className="group-hover:text-blue-600 underline-offset-2 group-hover:underline">{doc.filename}</span>
                    <span className="text-gray-400">({doc.doc_type})</span>
                    <button onClick={(e) => { e.stopPropagation(); onDeleteDoc(f.id, doc.id); }} className="ml-1 text-red-400 hover:text-red-600"><X className="h-3 w-3" /></button>
                  </div>
                ))}
              </div>
              <div className="flex gap-2">
                <label className="cursor-pointer">
                  <input type="file" className="hidden" onChange={(e) => e.target.files[0] && onUploadDoc(f.id, e.target.files[0], 'palettenschein')} />
                  <span className="inline-flex items-center gap-1 px-2 py-1 border rounded text-xs hover:bg-blue-50 text-blue-600"><Upload className="h-3 w-3" /> Palettenschein</span>
                </label>
                <label className="cursor-pointer">
                  <input type="file" className="hidden" onChange={(e) => e.target.files[0] && onUploadDoc(f.id, e.target.files[0], 'etikett')} />
                  <span className="inline-flex items-center gap-1 px-2 py-1 border rounded text-xs hover:bg-blue-50 text-blue-600"><Upload className="h-3 w-3" /> Paket-Etikett</span>
                </label>
              </div>
            </div>
          </div>
        )}
      </div>
    ))}
  </>
);
