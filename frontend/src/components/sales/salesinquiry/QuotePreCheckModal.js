import React from 'react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { FileText, X } from 'lucide-react';

const QuotePreCheckModal = ({ quotePreItems, updateQuotePreItem, onConfirm, onClose }) => (
  <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
    <div className="bg-white rounded-lg shadow-xl w-full max-w-2xl mx-4">
      <div className="modal-header flex justify-between items-center">
        <h3 className="text-lg font-semibold">Angebot erstellen - Daten pr&uuml;fen</h3>
        <button onClick={onClose}><X className="h-5 w-5 text-gray-400 hover:text-gray-600" /></button>
      </div>
      <div className="modal-body space-y-4">
        <p className="text-sm text-gray-600">Bitte pr&uuml;fen und erg&auml;nzen Sie die Pflichtfelder f&uuml;r jede Position, bevor das Angebot erstellt wird.</p>
        <div className="space-y-3">
          {quotePreItems.map((item, idx) => (
            <div key={idx} className={`border rounded-lg p-4 ${item.missing.length > 0 ? 'border-amber-300 bg-amber-50' : 'border-green-300 bg-green-50'}`}>
              <div className="flex items-center justify-between mb-3">
                <span className="font-semibold text-sm">Pos. {item.position_number} &ndash; {item.article_name}</span>
                {item.missing.length > 0 ? (
                  <span className="text-xs text-amber-700 font-medium">Fehlend: {item.missing.join(', ')}</span>
                ) : (
                  <span className="text-xs text-green-700 font-medium">Vollst&auml;ndig</span>
                )}
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-xs text-gray-600 font-medium">Menge *</label>
                  <Input type="number" min="0" value={item.quantity || ''} placeholder="z.B. 10000"
                    onChange={e => updateQuotePreItem(idx, 'quantity', parseInt(e.target.value) || 0)}
                    className={!item.quantity ? 'border-amber-400' : ''} data-testid={`quote-pre-qty-${idx}`} />
                </div>
                <div>
                  <label className="text-xs text-gray-600 font-medium">Verkaufspreis/1000 (&euro;) *</label>
                  <Input type="number" min="0" step="0.01" value={item.price_per_1000 || ''} placeholder="z.B. 70.93"
                    onChange={e => updateQuotePreItem(idx, 'price_per_1000', parseFloat(e.target.value) || 0)}
                    className={!item.price_per_1000 ? 'border-amber-400' : ''} data-testid={`quote-pre-price-${idx}`} />
                  {/* Nur ein Hinweis: der Preis der letzten Bestellung ist ein
                      Einkaufspreis und belegt das Feld nicht vor (seit 2026-11-25). */}
                  {item.letzter_ek && (
                    <p className="text-xs text-gray-500 mt-1" data-testid={`precheck-letzter-ek-${idx}`}>{item.letzter_ek}</p>
                  )}
                </div>
              </div>
              <div className="grid grid-cols-3 gap-4 mt-2">
                <div>
                  <label className="text-xs text-gray-600 font-medium">Klischeekosten pro Farbe (&euro;)</label>
                  <Input type="number" min="0" step="0.01" value={item.cliche_costs || ''} placeholder="z.B. 150"
                    onChange={e => updateQuotePreItem(idx, 'cliche_costs', e.target.value)} />
                </div>
                <div>
                  <label className="text-xs text-gray-600 font-medium">Lieferzeit von (Wo.)</label>
                  <Input type="number" min="0" value={item.delivery_time_min || ''} placeholder="z.B. 2"
                    onChange={e => updateQuotePreItem(idx, 'delivery_time_min', e.target.value)} />
                </div>
                <div>
                  <label className="text-xs text-gray-600 font-medium">Lieferzeit bis (Wo.)</label>
                  <Input type="number" min="0" value={item.delivery_time_max || ''} placeholder="z.B. 4"
                    onChange={e => updateQuotePreItem(idx, 'delivery_time_max', e.target.value)} />
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
      <div className="modal-footer flex justify-end gap-2">
        <Button variant="ghost" onClick={onClose}>Abbrechen</Button>
        <Button onClick={onConfirm} disabled={quotePreItems.some(it => !it.quantity || !it.price_per_1000)} data-testid="confirm-create-quote-btn">
          <FileText className="h-4 w-4 mr-2" />
          Angebot erstellen
        </Button>
      </div>
    </div>
  </div>
);

export default QuotePreCheckModal;
