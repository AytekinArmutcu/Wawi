import React from 'react';
import { CreditCard, Wallet } from 'lucide-react';

const PaymentModal = ({ paymentInvoice, paymentInfo, paymentForm, setPaymentForm, onConfirm, onClose, toggleCreditNote }) => {
  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50" data-testid="payment-modal">
      <div className="bg-white rounded-lg p-6 w-full max-w-lg max-h-[90vh] flex flex-col">
        <h3 className="text-lg font-semibold mb-1">Zahlung bestätigen</h3>
        <p className="text-sm text-gray-500 mb-4">Rechnung {paymentInvoice.invoice_number}</p>

        {paymentInfo && (
          <div className="space-y-4 overflow-y-auto flex-1 min-h-0 pr-1">
            <div className="bg-gray-50 rounded-lg p-3 space-y-1.5 text-sm">
              <div className="flex justify-between">
                <span className="text-gray-600">Rechnungsbetrag (brutto):</span>
                <span className="font-semibold">{paymentInfo.gross_total.toFixed(2)} EUR</span>
              </div>
              {paymentInfo.total_paid > 0 && (
                <div className="flex justify-between text-green-600">
                  <span>Bereits bezahlt:</span>
                  <span className="font-medium">-{paymentInfo.total_paid.toFixed(2)} EUR</span>
                </div>
              )}
              {paymentInfo.settled_credit_total > 0 && (
                <div className="flex justify-between text-red-600">
                  <span>Verrechnete Gutschriften:</span>
                  <span className="font-medium">-{paymentInfo.settled_credit_total.toFixed(2)} EUR</span>
                </div>
              )}
              <div className="flex justify-between font-semibold border-t pt-1.5">
                <span>Restbetrag:</span>
                <span>{paymentInfo.remaining_amount.toFixed(2)} EUR</span>
              </div>
              {paymentInfo.skonto_percentage > 0 && (
                <>
                  <div className="border-t pt-1.5 mt-1.5" />
                  <div className="flex justify-between items-center">
                    <span className="text-gray-600">Skonto ({paymentInfo.skonto_percentage}% / {paymentInfo.skonto_days} Tage):</span>
                    <span className={paymentInfo.within_skonto ? 'text-green-600 font-medium' : 'text-gray-400'}>-{paymentInfo.skonto_amount.toFixed(2)} EUR</span>
                  </div>
                  <div className="flex justify-between items-center text-xs">
                    <span className="text-gray-500">Skonto-Frist bis: {new Date(paymentInfo.skonto_deadline).toLocaleDateString('de-DE')}</span>
                    <span className={`font-medium ${paymentInfo.within_skonto ? 'text-green-600' : 'text-red-500'}`}>
                      {paymentInfo.within_skonto ? 'Innerhalb der Frist' : 'Frist abgelaufen'}
                    </span>
                  </div>
                </>
              )}
            </div>

            {paymentInfo.skonto_percentage > 0 && (
              <label className={`flex items-center gap-3 p-3 border rounded-lg cursor-pointer ${paymentForm.skonto_applied ? 'bg-green-50 border-green-300' : 'bg-white'}`}>
                <input type="checkbox" checked={paymentForm.skonto_applied}
                  onChange={e => {
                    const checked = e.target.checked;
                    setPaymentForm(prev => ({
                      ...prev, skonto_applied: checked,
                      amount: checked ? paymentInfo.expected_with_skonto : paymentInfo.remaining_amount,
                    }));
                  }}
                  data-testid="skonto-checkbox" className="h-4 w-4" />
                <div>
                  <div className="text-sm font-medium">{paymentInfo.skonto_percentage}% Skonto abziehen</div>
                  <div className="text-xs text-gray-500">
                    Erwarteter Betrag: {paymentForm.skonto_applied ? paymentInfo.expected_with_skonto.toFixed(2) : paymentInfo.remaining_amount.toFixed(2)} EUR
                  </div>
                </div>
              </label>
            )}

            {paymentInfo.open_credits.length > 0 && (
              <div className="border rounded-lg p-3">
                <div className="text-sm font-medium mb-2">Offene Gutschriften ({paymentInfo.total_open_credit.toFixed(2)} EUR)</div>
                {paymentInfo.open_credits.map(cn => (
                  <label key={cn.id} className="flex items-center gap-2 text-sm p-1.5 hover:bg-gray-50 rounded cursor-pointer">
                    <input type="checkbox" checked={paymentForm.credit_note_ids.includes(cn.id)}
                      onChange={() => toggleCreditNote(cn.id)} className="h-3.5 w-3.5"
                      data-testid={`credit-checkbox-${cn.id}`} />
                    <span>{cn.credit_note_number}</span>
                    <span className="text-red-600 font-medium ml-auto">-{cn.amount.toFixed(2)} EUR</span>
                  </label>
                ))}
              </div>
            )}

            {(paymentInfo.payments.length > 0 || (paymentInfo.settled_credits && paymentInfo.settled_credits.length > 0)) && (
              <div className="border rounded-lg p-3 bg-gray-50">
                <div className="text-sm font-medium mb-2">Bisherige Zahlungen</div>
                {paymentInfo.payments.map((p, idx) => (
                  <div key={`pay-${idx}`} className="flex justify-between text-xs py-1 border-b last:border-0">
                    <span className="text-gray-600">{p.date} {p.notes && `– ${p.notes}`}</span>
                    <span className="font-medium text-green-700">{(p.amount || 0).toFixed(2)} EUR
                      {p.skonto_applied && <span className="text-blue-600 ml-1">(Skonto)</span>}
                    </span>
                  </div>
                ))}
                {paymentInfo.settled_credits && paymentInfo.settled_credits.map((sc) => (
                  <div key={`cn-${sc.id}`} className="flex justify-between text-xs py-1 border-b last:border-0">
                    <span className="text-gray-600">
                      {sc.settled_date ? new Date(sc.settled_date).toLocaleDateString('de-DE') : '-'}
                      {' – Gutschrift '}{sc.credit_note_number}
                    </span>
                    <span className="font-medium text-red-600">-{sc.amount.toFixed(2)} EUR</span>
                  </div>
                ))}
              </div>
            )}

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-medium text-gray-600 block mb-1">Zahlungsdatum</label>
                <input type="date" value={paymentForm.date}
                  onChange={e => setPaymentForm(prev => ({ ...prev, date: e.target.value }))}
                  className="w-full border rounded-lg p-2 text-sm" data-testid="payment-date" />
              </div>
              <div>
                <label className="text-xs font-medium text-gray-600 block mb-1">Gezahlter Betrag</label>
                <input type="number" step="0.01" value={paymentForm.amount}
                  onChange={e => setPaymentForm(prev => ({ ...prev, amount: e.target.value }))}
                  className="w-full border rounded-lg p-2 text-sm text-right font-mono" data-testid="payment-amount" />
              </div>
            </div>

            <div>
              <label className="text-xs font-medium text-gray-600 block mb-1">Zahlungsart</label>
              <select value={paymentForm.payment_method || 'bank_transfer'}
                onChange={e => setPaymentForm(prev => ({ ...prev, payment_method: e.target.value }))}
                className="w-full border rounded-lg p-2 text-sm" data-testid="payment-method-select">
                <option value="bank_transfer">Überweisung</option>
                <option value="direct_debit">Lastschrift</option>
                <option value="credit_card">Kreditkarte</option>
                <option value="cash">Bar</option>
                <option value="paypal">PayPal</option>
                <option value="check">Scheck</option>
              </select>
            </div>

            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={paymentForm.is_full_payment}
                onChange={e => setPaymentForm(prev => ({ ...prev, is_full_payment: e.target.checked }))}
                className="h-3.5 w-3.5" data-testid="full-payment-checkbox" />
              Vollständige Zahlung (Rechnung auf "Bezahlt" setzen)
            </label>

            <div>
              <label className="text-xs font-medium text-gray-600 block mb-1">Bemerkung (optional)</label>
              <input type="text" value={paymentForm.notes}
                onChange={e => setPaymentForm(prev => ({ ...prev, notes: e.target.value }))}
                placeholder="z.B. Banküberweisung, Scheck..."
                className="w-full border rounded-lg p-2 text-sm" data-testid="payment-notes" />
            </div>
          </div>
        )}

        <div className="flex justify-end gap-2 mt-4 pt-3 border-t flex-shrink-0">
          <button onClick={onClose} className="btn btn-secondary" data-testid="payment-cancel">Abbrechen</button>
          <button onClick={onConfirm} className="btn btn-primary" data-testid="payment-confirm">
            <CreditCard className="h-4 w-4 mr-1" />
            {paymentForm.is_full_payment ? 'Zahlung bestätigen' : 'Teilzahlung erfassen'}
          </button>
        </div>
      </div>
    </div>
  );
};

export default PaymentModal;
