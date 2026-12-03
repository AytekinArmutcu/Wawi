import React from 'react';
import { Download } from 'lucide-react';
import { useToast } from '../../../hooks/use-toast';
import { openPdfInNewTab } from '../../../utils/downloadFile';

const ReadOnlyField = ({ label, value }) => (
  <div className="flex max-md:gap-2"><span className="w-28 text-gray-600 font-medium max-md:shrink-0">{label}:</span><span className={label === 'Kundenname' ? 'font-semibold' : 'truncate'}>{value || '-'}</span></div>
);

const ViewRunningSheetModal = ({ sheet, onClose }) => {
  const { toast } = useToast();

  // Im neuen Tab anzeigen statt herunterladen (`openPdfInNewTab`).
  const downloadPdf = async () => {
    if (!(await openPdfInNewTab(`/running-sheets/by-quote/${sheet.quote_id}/pdf`))) {
      toast({ title: 'Fehler', description: 'PDF konnte nicht geöffnet werden — bitte Popup-Blocker prüfen', variant: 'destructive' });
    }
  };

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" style={{ maxWidth: '98vw', width: '1600px' }} onClick={(e) => e.stopPropagation()}>
        <div className="modal-header border-b py-3 flex justify-between items-center max-md:flex-wrap max-md:gap-3">
          <div className="flex items-center gap-3 max-md:flex-wrap max-md:gap-y-1 max-md:min-w-0">
            <h3 className="modal-title text-xl font-bold">Laufzettel - {sheet.quote_number}</h3>
            <span className="text-sm text-gray-500">{new Date(sheet.date).toLocaleDateString('de-DE')}</span>
          </div>
          <button onClick={downloadPdf} className="btn btn-primary flex items-center gap-2">
            <Download className="h-4 w-4" />
            PDF Export
          </button>
        </div>
        <div className="modal-body p-5" style={{ maxHeight: 'calc(100vh - 160px)', overflowY: 'auto' }}>
          <div className="grid grid-cols-3 max-md:grid-cols-1 gap-4 text-sm">
            {/* Spalte 1: Kunde */}
            <div className="border rounded-lg p-4 bg-gray-50">
              <h4 className="font-bold text-sm text-gray-700 uppercase mb-3 border-b pb-2">Kunde</h4>
              <div className="space-y-2">
                <ReadOnlyField label="Kundenname" value={sheet.customer_name} />
                <ReadOnlyField label="Land" value={sheet.country} />
                <ReadOnlyField label="Kontakt" value={sheet.contact_person} />
                <ReadOnlyField label="Kunden-Nr." value={sheet.customer_number} />
                <ReadOnlyField label="Referenz" value={sheet.customer_reference} />
              </div>
            </div>

            {/* Spalte 2: Versand & Lager */}
            <div className="border rounded-lg p-4 bg-gray-50">
              <h4 className="font-bold text-sm text-gray-700 uppercase mb-3 border-b pb-2">Versand & Lager</h4>
              <div className="space-y-2">
                <ReadOnlyField label="Lieferadresse" value={sheet.delivery_address} />
                <ReadOnlyField label="Land" value={sheet.delivery_country} />
                <ReadOnlyField label="Lieferbed." value={sheet.delivery_terms} />
                <ReadOnlyField label="Anlieferzeiten" value={sheet.delivery_time} />
                <ReadOnlyField label="KW-Wunsch" value={sheet.calendar_week_request} />
                <ReadOnlyField label="Etiketten" value={sheet.neutral_labels ? 'neutral' : null} />
                <ReadOnlyField label="Sonstiges" value={sheet.labels} />
                <ReadOnlyField label="Versand" value={sheet.shipping_conditions} />
                <ReadOnlyField label="Muster ENOL" value={sheet.sample_enol} />
                {sheet.max_pallet_height && (
                  <div className="flex max-md:gap-2"><span className="w-28 text-gray-600 font-medium max-md:shrink-0">Max. Pal.-Höhe:</span><span className="font-semibold text-amber-700">{sheet.max_pallet_height} cm</span></div>
                )}
              </div>
            </div>

            {/* Spalte 3: Druck, Faktura, Zahlung, Sonstiges */}
            <div className="space-y-3">
              <div className="border rounded-lg p-4 bg-orange-50">
                <h4 className="font-bold text-sm text-gray-700 uppercase mb-3 border-b pb-2">Druck</h4>
                <ReadOnlyField label="Druckfreigabe" value={sheet.print_approval} />
              </div>
              <div className="border rounded-lg p-4 bg-blue-50">
                <h4 className="font-bold text-sm text-gray-700 uppercase mb-3 border-b pb-2">Faktura</h4>
                <div className="space-y-2">
                  <ReadOnlyField label="AB per Mail" value={sheet.order_confirmation_email} />
                  <ReadOnlyField label="RG per Mail" value={sheet.invoice_email} />
                </div>
              </div>
              {sheet.payment_terms && (
                <div className="border rounded-lg p-3 bg-green-50">
                  <h4 className="font-bold text-sm text-gray-700 uppercase mb-2 border-b pb-1">Zahlungsbedingungen</h4>
                  <p className="text-sm">{sheet.payment_terms}</p>
                </div>
              )}
              {sheet.miscellaneous && (
                <div className="border rounded-lg p-3 bg-yellow-50">
                  <h4 className="font-bold text-sm text-gray-700 uppercase mb-2 border-b pb-1">Sonstiges</h4>
                  <p className="text-sm">{sheet.miscellaneous}</p>
                </div>
              )}
            </div>
          </div>

          {/* Produkt Tabelle */}
          <div className="border rounded-lg p-4 mt-4">
            <h4 className="font-bold text-sm text-gray-700 uppercase mb-3 border-b pb-2">Produkte</h4>
            <div className="overflow-x-auto">
              <table className="w-full text-sm max-md:min-w-[36rem]">
                <thead>
                  <tr className="text-gray-600 border-b-2">
                    <th className="text-left py-2 px-2 font-semibold">Produktname / Format</th>
                    <th className="text-left py-2 px-2 font-semibold">Material</th>
                    <th className="text-left py-2 px-2 font-semibold">Info</th>
                    <th className="text-right py-2 px-2 font-semibold w-32">Menge</th>
                    <th className="text-right py-2 px-2 font-semibold w-32">Preis/1000 €</th>
                  </tr>
                </thead>
                <tbody>
                  {sheet.articles?.map((art, i) => (
                    <tr key={i} className="border-b">
                      <td className="py-2 px-2">{art.article_name || '-'}</td>
                      <td className="py-2 px-2">{art.material || '-'}</td>
                      <td className="py-2 px-2">{art.info || '-'}</td>
                      <td className="py-2 px-2 text-right">{art.quantity?.toLocaleString('de-DE')}</td>
                      <td className="py-2 px-2 text-right font-semibold">{art.price?.toFixed(2)} €</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
        <div className="modal-footer border-t py-3">
          <button className="btn btn-secondary" onClick={onClose}>Schließen</button>
        </div>
      </div>
    </div>
  );
};

export default ViewRunningSheetModal;
