import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../../ui/dialog';
import { useEffect, useState } from 'react';
import apiClient from '../../../utils/apiClient';
import { useToast } from '../../../hooks/use-toast';
import { ladefehler } from '../../../utils/ladefehler';

const PAYMENT_METHOD_LABELS = {
  bank_transfer: 'Überweisung',
  direct_debit: 'Lastschrift',
  credit_card: 'Kreditkarte',
  cash: 'Bar',
  paypal: 'PayPal',
  check: 'Scheck',
};

const PaymentHistoryModal = ({ invoice, open, onClose }) => {
  const [paymentInfo, setPaymentInfo] = useState(null);
  const [loading, setLoading] = useState(false);
  const { toast } = useToast();

  useEffect(() => {
    if (!open || !invoice) return;
    setLoading(true);
    // Ohne Meldung sah ein Ladefehler aus wie „keine Zahlungen" (AUDIT.md #138).
    apiClient.get(`/invoices/${invoice.id}/payment-info`)
      .then(res => setPaymentInfo(res.data))
      .catch(ladefehler(toast, 'Zahlungen'))
      .finally(() => setLoading(false));
  }, [open, invoice, toast]);

  if (!open || !invoice) return null;

  const payments = paymentInfo?.payments || [];
  const settledCredits = paymentInfo?.settled_credits || [];
  const hasEntries = payments.length > 0 || settledCredits.length > 0;

  return (
    <Dialog open={open} onOpenChange={onClose}>
      <DialogContent className="max-w-lg" data-testid="payment-history-modal">
        <DialogHeader>
          <DialogTitle>Zahlungsverlauf - {invoice.invoice_number}</DialogTitle>
        </DialogHeader>

        {loading ? (
          <div className="text-center py-4 text-sm text-gray-500">Laden...</div>
        ) : paymentInfo ? (
          <div className="space-y-4">
            {/* Summary */}
            <div className="grid grid-cols-2 gap-3 text-sm">
              <div className="bg-gray-50 rounded-lg p-3">
                <div className="text-gray-500 text-xs">Rechnungsbetrag</div>
                <div className="font-semibold text-lg">{paymentInfo.gross_total?.toFixed(2)} EUR</div>
              </div>
              <div className="bg-gray-50 rounded-lg p-3">
                <div className="text-gray-500 text-xs">Restbetrag</div>
                <div className={`font-semibold text-lg ${paymentInfo.remaining_amount <= 0 ? 'text-green-600' : 'text-orange-600'}`}>
                  {paymentInfo.remaining_amount?.toFixed(2)} EUR
                </div>
              </div>
            </div>

            {/* Payment entries */}
            {hasEntries ? (
              <div className="border rounded-lg divide-y" data-testid="payment-history-entries">
                {payments.map((p, idx) => (
                  <div key={`pay-${idx}`} className="p-3 flex justify-between items-start">
                    <div>
                      <div className="text-sm font-medium">
                        {p.date ? new Date(p.date).toLocaleDateString('de-DE') : '-'}
                      </div>
                      <div className="text-xs text-gray-500 mt-0.5">
                        {p.payment_method && (
                          <span className="inline-block bg-gray-200 text-gray-700 rounded px-1.5 py-0.5 mr-1 text-[10px] font-medium">
                            {PAYMENT_METHOD_LABELS[p.payment_method] || p.payment_method}
                          </span>
                        )}
                        {p.notes || 'Zahlung'}
                        {p.skonto_applied && (
                          <span className="ml-1 text-blue-600">(inkl. Skonto -{(p.skonto_amount || 0).toFixed(2)} EUR)</span>
                        )}
                      </div>
                      {p.credit_note_ids?.length > 0 && (
                        <div className="text-xs text-purple-600 mt-0.5">
                          Mit Gutschrift verrechnet
                        </div>
                      )}
                    </div>
                    <div className="text-right">
                      <div className="font-semibold text-green-700">+{(p.amount || 0).toFixed(2)} EUR</div>
                      {p.credit_amount > 0 && (
                        <div className="text-xs text-purple-600">+ {p.credit_amount.toFixed(2)} Gutschrift</div>
                      )}
                    </div>
                  </div>
                ))}
                {settledCredits.map((sc) => (
                  <div key={`cn-${sc.id}`} className="p-3 flex justify-between items-start bg-purple-50/50">
                    <div>
                      <div className="text-sm font-medium">
                        {sc.settled_date ? new Date(sc.settled_date).toLocaleDateString('de-DE') : '-'}
                      </div>
                      <div className="text-xs text-purple-700 mt-0.5">
                        Gutschrift {sc.credit_note_number} verrechnet
                      </div>
                    </div>
                    <div className="text-right">
                      <div className="font-semibold text-purple-700">-{sc.amount.toFixed(2)} EUR</div>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-center py-6 text-sm text-gray-400" data-testid="no-payments-message">
                Noch keine Zahlungen erfasst.
              </div>
            )}

            {/* Total summary */}
            {hasEntries && (
              <div className="bg-gray-50 rounded-lg p-3 text-sm">
                <div className="flex justify-between">
                  <span className="text-gray-600">Summe Zahlungen:</span>
                  <span className="font-medium">{paymentInfo.total_paid?.toFixed(2)} EUR</span>
                </div>
                {paymentInfo.settled_credit_total > 0 && (
                  <div className="flex justify-between mt-1">
                    <span className="text-gray-600">Verrechnete Gutschriften:</span>
                    <span className="font-medium text-purple-700">{paymentInfo.settled_credit_total.toFixed(2)} EUR</span>
                  </div>
                )}
              </div>
            )}
          </div>
        ) : null}
      </DialogContent>
    </Dialog>
  );
};

export default PaymentHistoryModal;
