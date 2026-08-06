import React from 'react';
import { Wallet } from 'lucide-react';

const VorkasseModal = ({ vorkasseInvoice, vorkasseForm, setVorkasseForm, onConfirm, onClose }) => {
  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50" data-testid="vorkasse-modal">
      <div className="bg-white rounded-lg p-6 w-full max-w-md">
        <h3 className="text-lg font-semibold mb-1">Vorkasse vermerken</h3>
        <p className="text-sm text-gray-500 mb-4">Rechnung {vorkasseInvoice.invoice_number}</p>

        <div className="space-y-3">
          <div>
            <label className="text-xs font-medium text-gray-600 block mb-1">Vorauszahlungs-Betrag (EUR)</label>
            <input type="number" step="0.01" value={vorkasseForm.amount}
              onChange={e => setVorkasseForm(prev => ({ ...prev, amount: e.target.value }))}
              className="w-full border rounded-lg p-2 text-sm text-right font-mono" data-testid="vorkasse-amount" />
          </div>
          <div>
            <label className="text-xs font-medium text-gray-600 block mb-1">Zahlungsdatum</label>
            <input type="date" value={vorkasseForm.date}
              onChange={e => setVorkasseForm(prev => ({ ...prev, date: e.target.value }))}
              className="w-full border rounded-lg p-2 text-sm" data-testid="vorkasse-date" />
          </div>
          <div className="bg-purple-50 border border-purple-200 rounded-lg p-3 text-xs text-purple-800">
            Nach der Vorkasse-Bestätigung wird die Rechnung als bezahlt markiert. Wenn die Ware geliefert wird, können Sie eine Schlussrechnung erstellen, die die Differenz berechnet.
          </div>
        </div>

        <div className="flex justify-end gap-2 mt-4 pt-3 border-t">
          <button onClick={onClose} className="btn btn-secondary" data-testid="vorkasse-cancel">Abbrechen</button>
          <button onClick={onConfirm} className="btn btn-primary" data-testid="vorkasse-confirm" style={{ backgroundColor: '#7c3aed' }}>
            <Wallet className="h-4 w-4 mr-1" />
            Vorkasse bestätigen
          </button>
        </div>
      </div>
    </div>
  );
};

export default VorkasseModal;
