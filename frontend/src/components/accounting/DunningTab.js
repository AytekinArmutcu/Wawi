import React, { useState, useEffect, useCallback } from 'react';
import { AlertCircle, Download, ChevronDown, ChevronUp, Clock, FileText, AlertTriangle, XCircle, CheckCircle } from 'lucide-react';
import { openPdfInNewTab } from '../../utils/downloadFile';
import { useTableSort, SortableTh } from '../shared/useTableSort';

const LEVEL_LABELS = {
  zahlungserinnerung: 'Zahlungserinnerung',
  first_reminder: '1. Mahnung',
  second_reminder: '2. Mahnung',
  final_notice: 'Letzte Mahnung',
  legal_action: 'Rechtliche Schritte',
};

const LEVEL_ORDER = ['zahlungserinnerung', 'first_reminder', 'second_reminder', 'final_notice'];

const LEVEL_COLORS = {
  zahlungserinnerung: 'bg-blue-100 text-blue-800',
  first_reminder: 'bg-yellow-100 text-yellow-800',
  second_reminder: 'bg-orange-100 text-orange-800',
  final_notice: 'bg-red-100 text-red-800',
  legal_action: 'bg-red-200 text-red-900',
};

const DunningTab = ({ apiClient, toast }) => {
  const [overdueInvoices, setOverdueInvoices] = useState([]);
  const [summary, setSummary] = useState(null);
  const [showDunningModal, setShowDunningModal] = useState(false);
  const [selectedInvoice, setSelectedInvoice] = useState(null);
  const [expandedHistory, setExpandedHistory] = useState({});
  const [historyData, setHistoryData] = useState({});
  const [dunningForm, setDunningForm] = useState({
    invoice_id: '', dunning_level: 'zahlungserinnerung', dunning_fee: 0, notes: '',
  });
  const [loading, setLoading] = useState(false);

  const fetchData = useCallback(async () => {
    try {
      const [overdueRes, summaryRes] = await Promise.all([
        apiClient.get('/dunning-processes/overdue-invoices'),
        apiClient.get('/dunning-processes/summary'),
      ]);
      setOverdueInvoices(overdueRes.data || []);
      setSummary(summaryRes.data || null);
    } catch (e) {
      console.error('Fehler beim Laden:', e);
    }
  }, [apiClient]);

  useEffect(() => { fetchData(); }, [fetchData]);

  const openDunningModal = (oi) => {
    setSelectedInvoice(oi);
    const level = oi.suggested_next_level || 'zahlungserinnerung';
    setDunningForm({
      invoice_id: oi.invoice_id,
      dunning_level: level,
      dunning_fee: oi.suggested_next_fee || 0,
      notes: '',
    });
    setShowDunningModal(true);
  };

  const handleDunningSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      await apiClient.post('/dunning-processes', dunningForm);
      toast?.({ title: 'Mahnung erstellt', description: `${LEVEL_LABELS[dunningForm.dunning_level]} wurde erfolgreich erstellt.` });
      setShowDunningModal(false);
      setSelectedInvoice(null);
      fetchData();
      // Refresh history if expanded
      if (expandedHistory[dunningForm.invoice_id]) {
        loadHistory(dunningForm.invoice_id);
      }
    } catch (e) {
      const detail = e.response?.data?.detail || 'Fehler beim Erstellen der Mahnung';
      toast?.({ title: 'Fehler', description: detail, variant: 'destructive' });
    } finally {
      setLoading(false);
    }
  };

  const loadHistory = async (invoiceId) => {
    try {
      const res = await apiClient.get(`/dunning-processes/invoice/${invoiceId}`);
      setHistoryData(prev => ({ ...prev, [invoiceId]: res.data || [] }));
    } catch (e) {
      console.error('Fehler beim Laden der Mahnhistorie:', e);
    }
  };

  const toggleHistory = (invoiceId) => {
    const isExpanded = expandedHistory[invoiceId];
    setExpandedHistory(prev => ({ ...prev, [invoiceId]: !isExpanded }));
    if (!isExpanded && !historyData[invoiceId]) {
      loadHistory(invoiceId);
    }
  };

  // Beleg-PDFs werden im neuen Tab **angezeigt** statt heruntergeladen
  // (`utils/downloadFile.openPdfInNewTab`). Speichern geht aus dem PDF-Viewer.
  const handleDownloadPdf = async (dunningId) => {
    if (!(await openPdfInNewTab(`/dunning-processes/${dunningId}/pdf`))) {
      toast?.({ title: 'Fehler', description: 'PDF konnte nicht geöffnet werden — bitte Popup-Blocker prüfen', variant: 'destructive' });
    }
  };

  const formatDate = (dateStr) => {
    if (!dateStr) return '-';
    try {
      return new Date(dateStr).toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' });
    } catch { return '-'; }
  };

  const getLevelIcon = (level) => {
    switch (level) {
      case 'zahlungserinnerung': return <Clock className="h-3.5 w-3.5" />;
      case 'first_reminder': return <AlertCircle className="h-3.5 w-3.5" />;
      case 'second_reminder': return <AlertTriangle className="h-3.5 w-3.5" />;
      case 'final_notice': return <XCircle className="h-3.5 w-3.5" />;
      default: return <AlertCircle className="h-3.5 w-3.5" />;
    }
  };

  // Sortiert wird der angezeigte Wert; bei den Mahnstufen das Label statt des
  // Schlüssels. Vorbelegung „am längsten überfällig zuerst" — das ist die
  // Reihenfolge, in der man die Liste abarbeitet.
  const sort = useTableSort(overdueInvoices, {
    invoice_number: (oi) => oi.invoice_number,
    customer: (oi) => oi.customer_name,
    due_date: (oi) => oi.due_date,
    days_overdue: (oi) => oi.days_overdue || 0,
    due_amount: (oi) => oi.due_amount || 0,
    last_level: (oi) => LEVEL_LABELS[oi.last_dunning_level] || oi.last_dunning_level,
    next_level: (oi) => LEVEL_LABELS[oi.suggested_next_level] || oi.suggested_next_level,
  }, 'days_overdue', 'desc');

  return (
    <div className="space-y-4" data-testid="dunning-tab">
      {/* Summary Bar */}
      {summary && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3" data-testid="dunning-summary">
          <div className="bg-white border rounded-lg p-3">
            <div className="text-xs text-gray-500 mb-1">Überfällige Rechnungen</div>
            <div className="text-xl font-bold text-red-600" data-testid="summary-overdue-count">{summary.total_overdue_invoices}</div>
          </div>
          <div className="bg-white border rounded-lg p-3">
            <div className="text-xs text-gray-500 mb-1">Gesamtbetrag offen</div>
            <div className="text-xl font-bold text-red-600" data-testid="summary-overdue-amount">{summary.total_overdue_amount?.toLocaleString('de-DE', { minimumFractionDigits: 2 })} EUR</div>
          </div>
          <div className="bg-white border rounded-lg p-3">
            <div className="text-xs text-gray-500 mb-1">Mahnungen gesamt</div>
            <div className="text-xl font-bold" data-testid="summary-total-dunnings">{summary.total_dunnings}</div>
          </div>
          <div className="bg-white border rounded-lg p-3">
            <div className="text-xs text-gray-500 mb-1">Nach Stufe</div>
            <div className="flex flex-wrap gap-1" data-testid="summary-by-level">
              {Object.entries(summary.dunning_count_by_level || {}).map(([level, count]) => (
                <span key={level} className={`text-xs px-1.5 py-0.5 rounded ${LEVEL_COLORS[level] || 'bg-gray-100 text-gray-700'}`}>
                  {LEVEL_LABELS[level] || level}: {count}
                </span>
              ))}
              {Object.keys(summary.dunning_count_by_level || {}).length === 0 && (
                <span className="text-xs text-gray-400">Keine</span>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Overdue Invoices Table */}
      <div className="card">
        <div className="card-body p-0">
          <table className="table" data-testid="dunning-table">
            <thead>
              <tr>
                <th></th>
                <SortableTh sort={sort} columnKey="invoice_number">Rechnung</SortableTh>
                <SortableTh sort={sort} columnKey="customer">Kunde</SortableTh>
                <SortableTh sort={sort} columnKey="due_date">Fällig seit</SortableTh>
                <SortableTh sort={sort} columnKey="days_overdue">Überfällig</SortableTh>
                <SortableTh sort={sort} columnKey="due_amount">Offener Betrag</SortableTh>
                <SortableTh sort={sort} columnKey="last_level">Letzte Stufe</SortableTh>
                <SortableTh sort={sort} columnKey="next_level">Nächste Stufe</SortableTh>
                <th>Aktionen</th>
              </tr>
            </thead>
            <tbody>
              {sort.sorted.map((oi) => (
                <React.Fragment key={oi.invoice_id}>
                  <tr data-testid={`dunning-row-${oi.invoice_id}`}
                      className={oi.all_levels_exhausted ? 'bg-red-50' : ''}>
                    <td>
                      {oi.existing_dunnings > 0 && (
                        <button onClick={() => toggleHistory(oi.invoice_id)} className="p-1 hover:bg-gray-100 rounded" data-testid={`toggle-history-${oi.invoice_id}`}>
                          {expandedHistory[oi.invoice_id] ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                        </button>
                      )}
                    </td>
                    <td className="font-mono text-sm font-semibold">{oi.invoice_number}</td>
                    <td className="text-sm">{oi.customer_name}</td>
                    <td className="text-sm">{formatDate(oi.due_date)}</td>
                    <td>
                      <span className={`text-sm font-semibold ${oi.days_overdue > 30 ? 'text-red-600' : oi.days_overdue > 14 ? 'text-orange-600' : 'text-yellow-600'}`}>
                        {oi.days_overdue} Tage
                      </span>
                    </td>
                    <td className="font-semibold text-sm">{oi.due_amount?.toLocaleString('de-DE', { minimumFractionDigits: 2 })} EUR</td>
                    <td>
                      {oi.last_dunning_level ? (
                        <span className={`inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full font-medium ${LEVEL_COLORS[oi.last_dunning_level] || 'bg-gray-100'}`}>
                          {getLevelIcon(oi.last_dunning_level)}
                          {LEVEL_LABELS[oi.last_dunning_level] || oi.last_dunning_level}
                        </span>
                      ) : (
                        <span className="text-xs text-gray-400">Keine</span>
                      )}
                    </td>
                    <td>
                      {oi.suggested_next_level ? (
                        <div>
                          <span className={`inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full font-medium ${LEVEL_COLORS[oi.suggested_next_level] || 'bg-gray-100'}`}>
                            {getLevelIcon(oi.suggested_next_level)}
                            {LEVEL_LABELS[oi.suggested_next_level]}
                          </span>
                          {!oi.can_create_dunning && oi.next_dunning_date && (
                            <div className="text-[10px] text-gray-400 mt-0.5">ab {formatDate(oi.next_dunning_date)}</div>
                          )}
                        </div>
                      ) : (
                        <span className="text-xs text-red-500 font-medium">Alle Stufen ausgeschöpft</span>
                      )}
                    </td>
                    <td>
                      <div className="flex items-center space-x-1">
                        {oi.can_create_dunning && (
                          <button onClick={() => openDunningModal(oi)}
                            className="btn btn-sm btn-warning" title="Mahnung erstellen"
                            data-testid={`create-dunning-btn-${oi.invoice_id}`}>
                            <AlertCircle className="h-3 w-3" />
                          </button>
                        )}
                        {!oi.can_create_dunning && !oi.all_levels_exhausted && (
                          <button disabled className="btn btn-sm opacity-40" title={`Nächste Mahnung erst ab ${formatDate(oi.next_dunning_date)}`}>
                            <Clock className="h-3 w-3" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                  {/* Expandable History */}
                  {expandedHistory[oi.invoice_id] && (
                    <tr>
                      <td colSpan={9} className="p-0">
                        <div className="bg-gray-50 border-t border-b px-6 py-3" data-testid={`dunning-history-${oi.invoice_id}`}>
                          <div className="text-xs font-semibold text-gray-600 mb-2">Mahnhistorie</div>
                          {(historyData[oi.invoice_id] || []).length === 0 ? (
                            <div className="text-xs text-gray-400">Keine Mahnungen vorhanden</div>
                          ) : (
                            <div className="space-y-2">
                              {(historyData[oi.invoice_id] || []).map((d, idx) => (
                                <div key={d.id || idx} className="flex items-center justify-between bg-white rounded border px-3 py-2" data-testid={`history-item-${d.id}`}>
                                  <div className="flex items-center gap-3">
                                    <div className="flex items-center justify-center w-6 h-6 rounded-full bg-gray-100 text-gray-600 text-xs font-bold">{idx + 1}</div>
                                    <div>
                                      <span className={`inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full font-medium ${LEVEL_COLORS[d.dunning_level] || 'bg-gray-100'}`}>
                                        {getLevelIcon(d.dunning_level)}
                                        {LEVEL_LABELS[d.dunning_level] || d.dunning_level}
                                      </span>
                                      <span className="text-xs text-gray-500 ml-2">{d.dunning_number}</span>
                                    </div>
                                    <div className="text-xs text-gray-500">{formatDate(d.created_at)}</div>
                                    {d.dunning_fee > 0 && <div className="text-xs text-gray-500">Gebühr: {d.dunning_fee?.toFixed(2)} EUR</div>}
                                    {d.interest_amount > 0 && <div className="text-xs text-gray-500">Zinsen: {d.interest_amount?.toFixed(2)} EUR</div>}
                                    {d.notes && <div className="text-xs text-gray-400 italic">{d.notes}</div>}
                                  </div>
                                  <button onClick={() => handleDownloadPdf(d.id, d.dunning_number)}
                                    className="btn btn-sm btn-secondary" title="Mahnschreiben PDF" data-testid={`download-dunning-pdf-${d.id}`}>
                                    <Download className="h-3 w-3" />
                                  </button>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              ))}
            </tbody>
          </table>
          {overdueInvoices.length === 0 && (
            <div className="text-center py-8 text-gray-500" data-testid="no-overdue-invoices">
              <CheckCircle className="h-12 w-12 mx-auto mb-4 text-green-300" />
              <p className="font-medium">Keine überfälligen Rechnungen</p>
              <p className="text-sm mt-1">Alle Rechnungen sind im Zeitplan.</p>
            </div>
          )}
        </div>
      </div>

      {/* Dunning Modal */}
      {showDunningModal && selectedInvoice && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50" data-testid="dunning-modal"
             onClick={(e) => { if (e.target === e.currentTarget) setShowDunningModal(false); }}>
          <div className="bg-white rounded-xl shadow-xl w-full max-w-lg mx-4" onClick={(e) => e.stopPropagation()}>
            <div className="p-5 border-b">
              <h3 className="text-lg font-semibold">Mahnung erstellen</h3>
              <p className="text-sm text-gray-500 mt-0.5">
                Rechnung {selectedInvoice.invoice_number} – {selectedInvoice.customer_name}
              </p>
            </div>
            <form onSubmit={handleDunningSubmit}>
              <div className="p-5 space-y-4">
                {/* Invoice info */}
                <div className="bg-gray-50 rounded-lg p-3 grid grid-cols-3 gap-2 text-sm">
                  <div>
                    <div className="text-xs text-gray-500">Offener Betrag</div>
                    <div className="font-semibold">{selectedInvoice.due_amount?.toLocaleString('de-DE', { minimumFractionDigits: 2 })} EUR</div>
                  </div>
                  <div>
                    <div className="text-xs text-gray-500">Überfällig seit</div>
                    <div className="font-semibold text-red-600">{selectedInvoice.days_overdue} Tage</div>
                  </div>
                  <div>
                    <div className="text-xs text-gray-500">Bisherige Mahnungen</div>
                    <div className="font-semibold">{selectedInvoice.existing_dunnings}</div>
                  </div>
                </div>

                {/* Level */}
                <div>
                  <label className="text-sm font-medium text-gray-700 mb-1 block">Mahnstufe *</label>
                  <select className="w-full border rounded-lg p-2 text-sm" value={dunningForm.dunning_level}
                    data-testid="dunning-level-select"
                    onChange={(e) => {
                      const feeMap = { zahlungserinnerung: 0, first_reminder: 5, second_reminder: 10, final_notice: 15, legal_action: 25 };
                      setDunningForm(prev => ({ ...prev, dunning_level: e.target.value, dunning_fee: feeMap[e.target.value] || 0 }));
                    }}>
                    {LEVEL_ORDER.map(lvl => {
                      const feeMap = { zahlungserinnerung: 0, first_reminder: 5, second_reminder: 10, final_notice: 15 };
                      return (
                        <option key={lvl} value={lvl}>
                          {LEVEL_LABELS[lvl]} ({(feeMap[lvl] || 0).toFixed(2)} EUR)
                        </option>
                      );
                    })}
                  </select>
                  {selectedInvoice.suggested_next_level && (
                    <p className="text-xs text-blue-600 mt-1">
                      Empfohlen: {LEVEL_LABELS[selectedInvoice.suggested_next_level]}
                    </p>
                  )}
                </div>

                {/* Fee */}
                <div>
                  <label className="text-sm font-medium text-gray-700 mb-1 block">Mahngebühr (EUR)</label>
                  <input type="number" step="0.01" value={dunningForm.dunning_fee}
                    className="w-full border rounded-lg p-2 text-sm text-right font-mono"
                    data-testid="dunning-fee-input"
                    onChange={(e) => setDunningForm(prev => ({ ...prev, dunning_fee: parseFloat(e.target.value) || 0 }))} />
                </div>

                {/* Notes */}
                <div>
                  <label className="text-sm font-medium text-gray-700 mb-1 block">Notizen</label>
                  <textarea rows="2" value={dunningForm.notes}
                    className="w-full border rounded-lg p-2 text-sm"
                    data-testid="dunning-notes-input"
                    placeholder="Optionale Notizen zur Mahnung..."
                    onChange={(e) => setDunningForm(prev => ({ ...prev, notes: e.target.value }))} />
                </div>

                {/* Info text */}
                <div className="text-xs text-gray-500 bg-amber-50 border border-amber-200 rounded-lg p-3">
                  <strong>Mahnablauf:</strong> Zahlungserinnerung → 1. Mahnung (nach 6 Tagen) → 2. Mahnung (nach 6 Tagen) → Letzte Mahnung (nach 6 Tagen). Ein PDF-Mahnschreiben wird automatisch generiert.
                </div>
              </div>
              <div className="p-4 border-t flex justify-end gap-2">
                <button type="button" onClick={() => { setShowDunningModal(false); setSelectedInvoice(null); }}
                  className="btn btn-secondary" data-testid="dunning-cancel-btn">Abbrechen</button>
                <button type="submit" disabled={loading}
                  className="btn btn-primary bg-amber-600 hover:bg-amber-700 text-white border-amber-600"
                  data-testid="dunning-submit-btn">
                  {loading ? 'Erstelle...' : 'Mahnung erstellen'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default DunningTab;
