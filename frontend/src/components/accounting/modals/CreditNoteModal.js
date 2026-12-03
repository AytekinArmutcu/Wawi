import React from 'react';
import { Trash2 } from 'lucide-react';
import { differenzVorschlag, positionsbetrag, rechnungspositionZu } from './gutschriftPositionen';

const creditNoteReasons = [
  { value: 'cancellation', label: 'Stornierung' },
  { value: 'discount', label: 'Rabatt' },
  { value: 'return', label: 'Retoure' },
  { value: 'complaint', label: 'Reklamation' },
  { value: 'correction', label: 'Korrektur' },
];

const CreditNoteModal = ({ selectedInvoice, creditNoteData, setCreditNoteData, onSubmit, onClose }) => {
  const items = creditNoteData.items || [];

  // Die Rechnungsposition zu einer Zeile – über den Verweis, damit das
  // Entfernen einer Zeile die Höchstmenge nicht verschiebt.
  const origItemOf = (item, idx) => rechnungspositionZu(item, selectedInvoice.items, idx);
  const maxQtyOf = (item, idx) => {
    const orig = origItemOf(item, idx);
    return orig ? orig.quantity : Infinity;
  };

  const updateItem = (index, field, value) => {
    const updated = items.map((item, i) => {
      if (i !== index) return item;
      const newItem = { ...item, [field]: value };
      if (field === 'invoiced_quantity' || field === 'actual_quantity') {
        // Sind beide Liefermengen gefüllt, wird die Differenz als Menge
        // vorgeschlagen; ändern lässt sie sich danach wie bisher.
        const vorschlag = differenzVorschlag(newItem);
        if (vorschlag !== null) {
          newItem.quantity = Math.min(vorschlag, maxQtyOf(item, i));
          newItem.total_price = positionsbetrag(newItem.quantity, newItem.price_per_1000);
        }
      }
      if (field === 'quantity' || field === 'price_per_1000') {
        newItem.total_price = positionsbetrag(newItem.quantity, newItem.price_per_1000);
      }
      return newItem;
    });
    setCreditNoteData({ ...creditNoteData, items: updated });
  };

  const removeItem = (index) => {
    setCreditNoteData({ ...creditNoteData, items: items.filter((_, i) => i !== index) });
  };

  const netTotal = items.reduce((sum, it) => sum + (parseFloat(it.total_price) || 0), 0);
  const taxTotal = items.reduce((sum, it) => {
    const tp = parseFloat(it.total_price) || 0;
    const rate = parseFloat(it.tax_rate) || 19;
    return sum + tp * (rate / 100);
  }, 0);
  const grossTotal = netTotal + taxTotal;

  return (
    <div className="modal-overlay" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="modal" style={{ maxWidth: '820px' }} onClick={(e) => e.stopPropagation()}>
        <div className="modal-header"><h3 className="modal-title">Rechnungskorrektur erstellen für {selectedInvoice.invoice_number}</h3></div>
        <form onSubmit={onSubmit}>
          <div className="modal-body space-y-4">
            <div className="grid grid-cols-2 max-md:grid-cols-1 gap-3">
              <div className="form-group">
                <label className="form-label">Grund *</label>
                <select className="form-input" value={creditNoteData.reason}
                  onChange={(e) => setCreditNoteData({ ...creditNoteData, reason: e.target.value })}
                  data-testid="credit-note-reason">
                  {creditNoteReasons.map(r => <option key={r.value} value={r.value}>{r.label}</option>)}
                </select>
              </div>
              <div className="form-group">
                <label className="form-label">Verrechnungsart *</label>
                <div className="flex gap-2">
                  <label className={`flex items-center gap-1.5 px-3 py-2 border rounded cursor-pointer text-sm flex-1 ${creditNoteData.settlement_type === 'verrechnung' ? 'bg-blue-50 border-blue-300' : 'hover:bg-gray-50'}`}>
                    <input type="radio" name="settlement" value="verrechnung"
                      checked={creditNoteData.settlement_type === 'verrechnung'}
                      onChange={() => setCreditNoteData({ ...creditNoteData, settlement_type: 'verrechnung' })}
                      data-testid="credit-note-verrechnung" className="h-3.5 w-3.5" />
                    Verrechnung
                  </label>
                  <label className={`flex items-center gap-1.5 px-3 py-2 border rounded cursor-pointer text-sm flex-1 ${creditNoteData.settlement_type === 'auszahlung' ? 'bg-blue-50 border-blue-300' : 'hover:bg-gray-50'}`}>
                    <input type="radio" name="settlement" value="auszahlung"
                      checked={creditNoteData.settlement_type === 'auszahlung'}
                      onChange={() => setCreditNoteData({ ...creditNoteData, settlement_type: 'auszahlung' })}
                      data-testid="credit-note-auszahlung" className="h-3.5 w-3.5" />
                    Auszahlung
                  </label>
                </div>
              </div>
            </div>

            {/* Positionen */}
            <div>
              <label className="form-label mb-2">Positionen</label>
              <div className="border rounded-lg overflow-x-auto">
                <table className="w-full text-sm max-md:min-w-[40rem]" data-testid="credit-note-items-table">
                  <thead>
                    <tr className="bg-gray-50 text-xs text-gray-600">
                      <th className="text-left p-2 font-medium">Artikel</th>
                      <th className="text-right p-2 font-medium w-24">Menge</th>
                      <th className="text-right p-2 font-medium w-28">Preis/1.000</th>
                      <th className="text-right p-2 font-medium w-24">Gesamt</th>
                      <th className="text-right p-2 font-medium w-16">MwSt</th>
                      <th className="p-2 w-10"></th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {items.map((item, idx) => {
                      const origItem = origItemOf(item, idx);
                      const maxQty = maxQtyOf(item, idx);
                      return (
                        <React.Fragment key={item.invoice_item_id || `pos-${idx}`}>
                        <tr className="hover:bg-gray-50/50">
                          <td className="p-2">
                            <div className="text-sm font-medium">{item.article_name || '-'}</div>
                            {item.description && <div className="text-xs text-gray-500 truncate max-w-[200px]">{item.description}</div>}
                          </td>
                          <td className="p-2">
                            <input type="number" min="0" max={maxQty} step="1"
                              value={item.quantity}
                              onChange={(e) => {
                                let val = parseFloat(e.target.value) || 0;
                                if (val > maxQty) val = maxQty;
                                updateItem(idx, 'quantity', val);
                              }}
                              className="w-full border rounded p-1.5 text-right text-sm font-mono"
                              data-testid={`credit-item-qty-${idx}`} />
                            {origItem && item.quantity < origItem.quantity && (
                              <div className="text-[10px] text-gray-400 text-right mt-0.5">von {origItem.quantity.toLocaleString('de-DE')}</div>
                            )}
                          </td>
                          <td className="p-2">
                            <input type="number" step="0.01" min="0"
                              value={item.price_per_1000}
                              onChange={(e) => updateItem(idx, 'price_per_1000', parseFloat(e.target.value) || 0)}
                              className="w-full border rounded p-1.5 text-right text-sm font-mono"
                              data-testid={`credit-item-price-${idx}`} />
                          </td>
                          <td className="p-2 text-right font-mono text-sm font-medium">
                            {(parseFloat(item.total_price) || 0).toFixed(2)}
                          </td>
                          <td className="p-2 text-right text-xs text-gray-500">
                            {item.tax_rate}%
                          </td>
                          <td className="p-2 text-center">
                            {items.length > 1 && (
                              <button type="button" onClick={() => removeItem(idx)}
                                className="text-gray-400 hover:text-red-500 p-0.5"
                                data-testid={`credit-item-remove-${idx}`}>
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            )}
                          </td>
                        </tr>
                        {/* Liefermengen – stehen nur auf dem Gutschrift-PDF (CLAUDE.md §5.6d) */}
                        <tr className="border-t-0">
                          <td colSpan={6} className="px-2 pb-2 pt-0">
                            <div className="flex flex-wrap gap-4 text-xs text-gray-600">
                              <label className="flex items-center gap-2">
                                Liefermenge laut Rechnung
                                <input type="number" min="0" step="1"
                                  value={item.invoiced_quantity ?? ''}
                                  onChange={(e) => updateItem(idx, 'invoiced_quantity', e.target.value)}
                                  className="w-28 border rounded p-1 text-right text-sm font-mono"
                                  data-testid={`credit-item-invoiced-qty-${idx}`} />
                              </label>
                              <label className="flex items-center gap-2">
                                tatsächliche Liefermenge
                                <input type="number" min="0" step="1"
                                  value={item.actual_quantity ?? ''}
                                  onChange={(e) => updateItem(idx, 'actual_quantity', e.target.value)}
                                  className="w-28 border rounded p-1 text-right text-sm font-mono"
                                  data-testid={`credit-item-actual-qty-${idx}`} />
                              </label>
                            </div>
                          </td>
                        </tr>
                        </React.Fragment>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {/* Summen */}
              <div className="flex justify-end mt-2">
                <div className="w-64 text-sm space-y-1" data-testid="credit-note-totals">
                  <div className="flex justify-between">
                    <span className="text-gray-600">Netto:</span>
                    <span className="font-mono">{netTotal.toFixed(2)} EUR</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-gray-600">MwSt:</span>
                    <span className="font-mono">{taxTotal.toFixed(2)} EUR</span>
                  </div>
                  <div className="flex justify-between font-semibold border-t pt-1">
                    <span>Gutschriftbetrag:</span>
                    <span className="font-mono text-red-600">{grossTotal.toFixed(2)} EUR</span>
                  </div>
                </div>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="form-group">
                <label className="form-label">Beschreibung</label>
                <textarea className="form-input" rows="2" value={creditNoteData.reason_description}
                  onChange={(e) => setCreditNoteData({ ...creditNoteData, reason_description: e.target.value })} />
              </div>
              <div className="form-group">
                <label className="form-label">Notizen</label>
                <textarea className="form-input" rows="2" value={creditNoteData.notes}
                  onChange={(e) => setCreditNoteData({ ...creditNoteData, notes: e.target.value })} />
              </div>
            </div>
          </div>
          <div className="modal-footer">
            <button type="button" onClick={onClose} className="btn btn-secondary">Abbrechen</button>
            <button type="submit" className="btn btn-primary" data-testid="create-credit-note-btn"
              disabled={items.length === 0 || grossTotal <= 0}>
              Rechnungskorrektur erstellen ({grossTotal.toFixed(2)} EUR)
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

export { creditNoteReasons };
export default CreditNoteModal;
