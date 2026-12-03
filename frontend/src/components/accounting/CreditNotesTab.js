import React, { useState, useEffect, useCallback } from 'react';
import { FileText, Download, CheckCircle, ArrowRightLeft, Banknote } from 'lucide-react';
import { Button } from '../ui/button';
import { openPdfInNewTab } from '../../utils/downloadFile';
import { useTableSort, SortableTh } from '../shared/useTableSort';

const settlementStatusOptions = [
  { value: 'offen', label: 'Offen', color: 'bg-amber-100 text-amber-800' },
  { value: 'verrechnet', label: 'Verrechnet', color: 'bg-blue-100 text-blue-800' },
  { value: 'ausgezahlt', label: 'Ausgezahlt', color: 'bg-green-100 text-green-800' },
];

const reasonLabels = {
  cancellation: 'Stornierung', discount: 'Rabatt', return: 'Retoure',
  complaint: 'Reklamation', correction: 'Korrektur',
};

const calculateItemTotal = (item) => {
  const qty = parseFloat(item.quantity) || 0;
  const p1000 = parseFloat(item.price_per_1000) || 0;
  const netAmount = item.total_price || item.net_amount || ((qty / 1000) * p1000);
  const taxAmount = item.tax_amount || netAmount * ((item.tax_rate || 19) / 100);
  return { netAmount, taxAmount, grossAmount: netAmount + taxAmount };
};

const calculateTotal = (items) => {
  let netTotal = 0, taxTotal = 0;
  (items || []).forEach(item => {
    const { netAmount, taxAmount } = calculateItemTotal(item);
    netTotal += netAmount;
    taxTotal += taxAmount;
  });
  return { netTotal, taxTotal, grossTotal: netTotal + taxTotal };
};

const CreditNotesTab = ({ apiClient, toast }) => {
  const [creditNotes, setCreditNotes] = useState([]);
  const [showSettleModal, setShowSettleModal] = useState(false);
  const [selectedCreditNote, setSelectedCreditNote] = useState(null);
  const [settleType, setSettleType] = useState('verrechnung');
  const [settleInvoiceId, setSettleInvoiceId] = useState('');
  const [availableInvoices, setAvailableInvoices] = useState([]);

  const fetchCreditNotes = useCallback(async () => {
    try {
      const res = await apiClient.get('/credit-notes');
      setCreditNotes(res.data || []);
    } catch (e) { console.error('Fehler beim Laden der Gutschriften:', e); }
  }, [apiClient]);

  useEffect(() => { fetchCreditNotes(); }, [fetchCreditNotes]);

  // Der Name kommt vom Server (`helpers/kunden.mit_kundennamen`, seit
  // 2026-11-24). Vorher aus der Kundenliste, mit `company_name`, das es am
  // Kunden nicht gibt: ein Firmenkunde erschien als Person.
  const getCustomerName = (cn) => cn.customer_name || 'Unbekannt';

  // Beleg-PDFs werden im neuen Tab **angezeigt** statt heruntergeladen
  // (`utils/downloadFile.openPdfInNewTab`). Speichern geht aus dem PDF-Viewer.
  const handleDownloadPdf = async (creditNoteId) => {
    if (!(await openPdfInNewTab(`/credit-notes/${creditNoteId}/pdf`))) {
      toast?.({ title: 'Fehler', description: 'PDF konnte nicht geöffnet werden — bitte Popup-Blocker prüfen', variant: 'destructive' });
    }
  };

  const openSettleModal = async (cn) => {
    setSelectedCreditNote(cn);
    setSettleType(cn.settlement_type || 'verrechnung');
    setSettleInvoiceId('');
    // Fetch invoices for this customer (for Verrechnung)
    try {
      const res = await apiClient.get('/invoices');
      const customerInvoices = (res.data || []).filter(
        i => i.customer_id === cn.customer_id && i.invoice_type === 'outgoing'
          && !i.is_storno && i.status !== 'storniert' && i.status !== 'cancelled'
      );
      setAvailableInvoices(customerInvoices);
    } catch { setAvailableInvoices([]); }
    setShowSettleModal(true);
  };

  const handleSettle = async () => {
    if (!selectedCreditNote) return;
    try {
      const body = { settlement_type: settleType };
      if (settleType === 'verrechnung' && settleInvoiceId) {
        body.invoice_id = settleInvoiceId;
      }
      const res = await apiClient.put(`/credit-notes/${selectedCreditNote.id}/settle`, body);
      // Die Verrechnung bucht seit AUDIT.md #89 auch an der Rechnung - die
      // Rueckmeldung sagt, mit welcher und ob sie damit bezahlt ist.
      if (res.data?.invoice_status) {
        toast?.({
          title: 'Verrechnet',
          description: `${res.data.message}${res.data.invoice_status === 'paid' ? ' – Rechnung ist damit bezahlt.' : '.'}`,
        });
      }
      setShowSettleModal(false);
      setSelectedCreditNote(null);
      fetchCreditNotes();
    } catch (e) {
      const msg = e.response?.data?.detail || 'Fehler beim Verrechnen';
      toast?.({ title: 'Nicht möglich', description: msg, variant: 'destructive' });
    }
  };

  const getSettlementBadge = (status) => {
    const opt = settlementStatusOptions.find(o => o.value === status);
    return opt || { label: status || 'Offen', color: 'bg-gray-100 text-gray-800' };
  };

  // Sortiert wird der angezeigte Wert — beim Kunden sein Name, beim Grund und
  // beim Status das Label, nicht der rohe Schlüssel.
  const sort = useTableSort(creditNotes, {
    credit_note_number: (cn) => cn.credit_note_number,
    original_invoice: (cn) => cn.original_invoice_number,
    customer: (cn) => getCustomerName(cn),
    credit_date: (cn) => cn.credit_date,
    reason: (cn) => reasonLabels[cn.reason] || cn.reason,
    // Betragshöhe, nicht das Vorzeichen: angezeigt wird durchweg negativ.
    amount: (cn) => calculateTotal(cn.items).grossTotal,
    settlement_type: (cn) => cn.settlement_type,
    settlement_status: (cn) => getSettlementBadge(cn.settlement_status).label,
  }, 'credit_date', 'desc');

  // Summary
  const openCount = creditNotes.filter(cn => cn.settlement_status === 'offen').length;
  const openTotal = creditNotes
    .filter(cn => cn.settlement_status === 'offen')
    .reduce((sum, cn) => sum + calculateTotal(cn.items).grossTotal, 0);

  return (
    <div>
      {/* Summary bar */}
      {creditNotes.length > 0 && (
        <div className="flex gap-4 mb-4">
          <div className="bg-amber-50 border border-amber-200 rounded-lg px-4 py-2 flex items-center gap-2" data-testid="open-credits-summary">
            <Banknote className="h-4 w-4 text-amber-600" />
            <span className="text-sm font-medium text-amber-800">
              {openCount} offene Gutschrift{openCount !== 1 ? 'en' : ''}: {openTotal.toFixed(2)} EUR
            </span>
          </div>
        </div>
      )}

      <div className="card">
        <div className="card-body p-0 overflow-x-auto">
          <table className="table" data-testid="credit-notes-table">
            <thead>
              <tr>
                <SortableTh sort={sort} columnKey="credit_note_number">Korrektur-Nr.</SortableTh>
                <SortableTh sort={sort} columnKey="original_invoice">Zu Rechnung</SortableTh>
                <SortableTh sort={sort} columnKey="customer">Kunde</SortableTh>
                <SortableTh sort={sort} columnKey="credit_date">Datum</SortableTh>
                <SortableTh sort={sort} columnKey="reason">Grund</SortableTh>
                <SortableTh sort={sort} columnKey="amount">Betrag</SortableTh>
                <SortableTh sort={sort} columnKey="settlement_type">Verrechnungsart</SortableTh>
                <SortableTh sort={sort} columnKey="settlement_status">Status</SortableTh>
                <th>Aktionen</th>
              </tr>
            </thead>
            <tbody>
              {sort.sorted.map((cn) => {
                const total = calculateTotal(cn.items);
                const badge = getSettlementBadge(cn.settlement_status);
                return (
                  <tr key={cn.id} data-testid={`credit-note-row-${cn.id}`}
                    className={cn.settlement_status !== 'offen' ? 'opacity-60' : ''}>
                    <td className="font-mono text-sm font-semibold">{cn.credit_note_number}</td>
                    <td className="text-sm text-gray-600">{cn.original_invoice_number || '-'}</td>
                    <td>{getCustomerName(cn)}</td>
                    <td>{new Date(cn.credit_date).toLocaleDateString('de-DE')}</td>
                    <td className="text-sm">{reasonLabels[cn.reason] || cn.reason}</td>
                    <td className="font-semibold text-red-600">-{total.grossTotal.toFixed(2)}</td>
                    <td className="text-sm">
                      {cn.settlement_type === 'verrechnung' ? (
                        <span className="flex items-center gap-1"><ArrowRightLeft className="h-3 w-3" /> Verrechnung</span>
                      ) : cn.settlement_type === 'auszahlung' ? (
                        <span className="flex items-center gap-1"><Banknote className="h-3 w-3" /> Auszahlung</span>
                      ) : '-'}
                      {cn.settled_invoice_number && (
                        <div className="text-xs text-gray-500 mt-0.5">mit {cn.settled_invoice_number}</div>
                      )}
                    </td>
                    <td>
                      <span className={`px-2 py-0.5 rounded text-xs font-medium ${badge.color}`}>{badge.label}</span>
                    </td>
                    <td>
                      <div className="flex items-center space-x-2">
                        <button onClick={() => handleDownloadPdf(cn.id, cn.credit_note_number)}
                          className="btn btn-sm btn-secondary" title="PDF herunterladen" data-testid="download-credit-note-pdf-btn">
                          <Download className="h-3 w-3" />
                        </button>
                        {cn.settlement_status === 'offen' && (
                          <button onClick={() => openSettleModal(cn)}
                            className="btn btn-sm btn-primary" title="Verrechnen / Auszahlen" data-testid="settle-credit-note-btn">
                            <CheckCircle className="h-3 w-3" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {creditNotes.length === 0 && (
            <div className="text-center py-8 text-gray-500">
              <FileText className="h-12 w-12 mx-auto mb-4 text-gray-300" />
              <p>Keine Rechnungskorrekturen gefunden</p>
            </div>
          )}
        </div>
      </div>

      {/* Settle Modal */}
      {showSettleModal && selectedCreditNote && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50" data-testid="settle-modal">
          <div className="bg-white rounded-lg p-6 w-full max-w-md">
            <h3 className="text-lg font-semibold mb-4">Gutschrift verrechnen / auszahlen</h3>
            <p className="text-sm text-gray-600 mb-4">
              Gutschrift <strong>{selectedCreditNote.credit_note_number}</strong> – Betrag: <strong>{calculateTotal(selectedCreditNote.items).grossTotal.toFixed(2)} EUR</strong>
            </p>

            <div className="space-y-3 mb-4">
              <label className="flex items-center gap-2 p-3 border rounded-lg cursor-pointer hover:bg-gray-50">
                <input type="radio" name="settle" value="verrechnung" checked={settleType === 'verrechnung'}
                  onChange={() => setSettleType('verrechnung')} data-testid="settle-verrechnung" />
                <div>
                  <div className="font-medium text-sm">Verrechnung mit Rechnung</div>
                  <div className="text-xs text-gray-500">Guthaben wird mit einer bestehenden Rechnung verrechnet</div>
                </div>
              </label>

              {settleType === 'verrechnung' && (
                <select value={settleInvoiceId} onChange={e => setSettleInvoiceId(e.target.value)}
                  className="w-full border rounded-lg p-2 text-sm" data-testid="settle-invoice-select">
                  <option value="">Rechnung auswählen...</option>
                  {availableInvoices.map(inv => (
                    <option key={inv.id} value={inv.id}>
                      {inv.invoice_number} – {inv.gross_total?.toFixed(2) || '?'} EUR
                    </option>
                  ))}
                </select>
              )}

              <label className="flex items-center gap-2 p-3 border rounded-lg cursor-pointer hover:bg-gray-50">
                <input type="radio" name="settle" value="auszahlung" checked={settleType === 'auszahlung'}
                  onChange={() => setSettleType('auszahlung')} data-testid="settle-auszahlung" />
                <div>
                  <div className="font-medium text-sm">Auszahlung an Kunden</div>
                  <div className="text-xs text-gray-500">Betrag wird dem Kunden ausgezahlt</div>
                </div>
              </label>
            </div>

            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={() => setShowSettleModal(false)} data-testid="settle-cancel">Abbrechen</Button>
              <Button onClick={handleSettle} disabled={settleType === 'verrechnung' && !settleInvoiceId} data-testid="settle-confirm">
                {settleType === 'verrechnung' ? 'Verrechnen' : 'Als ausgezahlt markieren'}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default CreditNotesTab;
