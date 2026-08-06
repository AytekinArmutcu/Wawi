import React, { useState, useEffect } from 'react';
import { ClipboardList } from 'lucide-react';

const FinalInvoiceModal = ({ invoice, onConfirm, onClose }) => {
  const [items, setItems] = useState([]);
  const [notes, setNotes] = useState('');

  useEffect(() => {
    if (!invoice) return;
    setItems((invoice.items || []).map(it => ({
      article_name: it.article_name || '', article_number: it.article_number || '',
      description: it.description || '', quantity: it.quantity || 0,
      price_per_1000: it.price_per_1000 || 0,
      total_price: it.total_price || parseFloat((((it.quantity || 0) / 1000) * (it.price_per_1000 || 0)).toFixed(2)),
      tax_rate: it.tax_rate ?? 19,
    })));
    setNotes('');
  }, [invoice]);

  const updateItem = (index, field, value) => {
    setItems(prev => prev.map((item, i) => {
      if (i !== index) return item;
      const newItem = { ...item, [field]: value };
      if (field === 'quantity' || field === 'price_per_1000') {
        const qty = field === 'quantity' ? parseFloat(value) || 0 : parseFloat(newItem.quantity) || 0;
        const p1000 = field === 'price_per_1000' ? parseFloat(value) || 0 : parseFloat(newItem.price_per_1000) || 0;
        newItem.total_price = parseFloat(((qty / 1000) * p1000).toFixed(2));
      }
      return newItem;
    }));
  };

  const vorkasseAmount = invoice?.vorkasse_amount || invoice?.paid_amount || 0;

  const netTotal = items.reduce((sum, it) => sum + (parseFloat(it.total_price) || 0), 0);
  const taxTotal = items.reduce((sum, it) => {
    const tp = parseFloat(it.total_price) || 0;
    const rate = parseFloat(it.tax_rate) || 19;
    return sum + tp * (rate / 100);
  }, 0);
  const grossTotal = netTotal + taxTotal;
  const difference = grossTotal - vorkasseAmount;

  if (!invoice) return null;

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50" data-testid="final-invoice-modal">
      <div className="bg-white rounded-lg p-6 w-full max-w-[820px] max-h-[90vh] overflow-y-auto">
        <h3 className="text-lg font-semibold mb-1">Schlussrechnung erstellen</h3>
        <p className="text-sm text-gray-500 mb-4">Vorkasse-Rechnung {invoice.invoice_number}</p>

        {/* Vorkasse-Info */}
        <div className="bg-purple-50 border border-purple-200 rounded-lg p-3 mb-4 text-sm">
          <div className="flex justify-between">
            <span className="text-purple-700">Bereits geleistete Vorkasse:</span>
            <span className="font-semibold text-purple-800">{vorkasseAmount.toFixed(2)} EUR</span>
          </div>
        </div>

        {/* Positionen */}
        <div className="mb-4">
          <label className="text-xs font-medium text-gray-600 block mb-2">Positionen (Warenwert)</label>
          <div className="border rounded-lg overflow-hidden">
            <table className="w-full text-sm" data-testid="final-invoice-items-table">
              <thead>
                <tr className="bg-gray-50 text-xs text-gray-600">
                  <th className="text-left p-2 font-medium">Artikel</th>
                  <th className="text-right p-2 font-medium w-24">Menge</th>
                  <th className="text-right p-2 font-medium w-28">Preis/1.000</th>
                  <th className="text-right p-2 font-medium w-24">Gesamt</th>
                  <th className="text-right p-2 font-medium w-16">MwSt</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {items.map((item, idx) => (
                  <tr key={idx} className="hover:bg-gray-50/50">
                    <td className="p-2">
                      <div className="text-sm font-medium">{item.article_name || '-'}</div>
                      {item.article_number && <div className="text-xs text-gray-400">{item.article_number}</div>}
                      {item.description && <div className="text-xs text-gray-500 truncate max-w-[200px]">{item.description}</div>}
                    </td>
                    <td className="p-2">
                      <input type="number" min="0" step="1"
                        value={item.quantity}
                        onChange={(e) => updateItem(idx, 'quantity', parseFloat(e.target.value) || 0)}
                        className="w-full border rounded p-1.5 text-right text-sm font-mono"
                        data-testid={`final-item-qty-${idx}`} />
                    </td>
                    <td className="p-2">
                      <input type="number" step="0.01" min="0"
                        value={item.price_per_1000}
                        onChange={(e) => updateItem(idx, 'price_per_1000', parseFloat(e.target.value) || 0)}
                        className="w-full border rounded p-1.5 text-right text-sm font-mono"
                        data-testid={`final-item-price-${idx}`} />
                    </td>
                    <td className="p-2 text-right font-mono text-sm font-medium">
                      {(parseFloat(item.total_price) || 0).toFixed(2)}
                    </td>
                    <td className="p-2 text-right text-xs text-gray-500">
                      {item.tax_rate}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Summen & Differenz */}
        <div className="flex justify-end mb-4">
          <div className="w-72 text-sm space-y-1" data-testid="final-invoice-totals">
            <div className="flex justify-between">
              <span className="text-gray-600">Warenwert netto:</span>
              <span className="font-mono">{netTotal.toFixed(2)} EUR</span>
            </div>
            <div className="flex justify-between">
              <span className="text-gray-600">MwSt:</span>
              <span className="font-mono">{taxTotal.toFixed(2)} EUR</span>
            </div>
            <div className="flex justify-between font-semibold border-t pt-1">
              <span>Warenwert brutto:</span>
              <span className="font-mono">{grossTotal.toFixed(2)} EUR</span>
            </div>
            <div className="flex justify-between text-purple-700">
              <span>Vorkasse:</span>
              <span className="font-mono">-{vorkasseAmount.toFixed(2)} EUR</span>
            </div>
            <div className={`flex justify-between font-bold border-t pt-1.5 text-base ${
              difference > 0.01 ? 'text-orange-600' : difference < -0.01 ? 'text-green-600' : 'text-gray-700'
            }`}>
              <span>{difference > 0.01 ? 'Nachzahlung:' : difference < -0.01 ? 'Gutschrift:' : 'Ausgeglichen:'}</span>
              <span className="font-mono">{Math.abs(difference).toFixed(2)} EUR</span>
            </div>
          </div>
        </div>

        {/* Notizen */}
        <div className="mb-4">
          <label className="text-xs font-medium text-gray-600 block mb-1">Notizen (optional)</label>
          <textarea className="w-full border rounded-lg p-2 text-sm" rows="2"
            value={notes} onChange={(e) => setNotes(e.target.value)}
            placeholder="z.B. Abweichungen, Teillieferung..."
            data-testid="final-invoice-notes" />
        </div>

        <div className="flex justify-end gap-2 pt-3 border-t">
          <button onClick={onClose} className="btn btn-secondary" data-testid="final-invoice-cancel">Abbrechen</button>
          <button onClick={() => onConfirm(items, notes)} className="btn btn-primary" data-testid="final-invoice-confirm"
            disabled={items.length === 0 || grossTotal <= 0}
            style={{ backgroundColor: '#4f46e5' }}>
            <ClipboardList className="h-4 w-4 mr-1" />
            Schlussrechnung erstellen
          </button>
        </div>
      </div>
    </div>
  );
};

export default FinalInvoiceModal;
