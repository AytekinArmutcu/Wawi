import React, { useState, useEffect, useCallback } from 'react';
import { AlertCircle, Download, ChevronDown, ChevronUp, Clock, AlertTriangle, XCircle, CheckCircle, Send } from 'lucide-react';
import { openPdfInNewTab } from '../../utils/downloadFile';
import { ladefehler } from '../../utils/ladefehler';
import { useTableSort, SortableTh } from '../shared/useTableSort';
import DunningRunModal from './dunning/DunningRunModal';
import DunningRunsList from './dunning/DunningRunsList';
import { LEVEL_COLORS, LEVEL_LABELS, betragText, gruppiereNachKunde } from './dunning/mahnlauf';

/**
 * Buchhaltung → Mahnwesen.
 *
 * Gemahnt wird je Kunde (CLAUDE.md §5.6c): die überfälligen Rechnungen
 * stehen nach Kunde gruppiert, „Mahnlauf starten" schreibt **einen** Brief
 * über die angehakten Rechnungen. Mahngebühr und Verzugszinsen gibt es nicht
 * mehr. Darunter die Mahnläufe je Kunde mit ihrem Brief.
 */
const OHNE_TOAST = () => {};

const DunningTab = ({ apiClient, toast: toastProp }) => {
  const toast = toastProp || OHNE_TOAST;
  const [overdueInvoices, setOverdueInvoices] = useState([]);
  const [summary, setSummary] = useState(null);
  const [laeufe, setLaeufe] = useState([]);
  // `{ gruppe, vorauswahl }` – vorauswahl `null` heißt: alle mahnbaren der Gruppe
  const [mahnlauf, setMahnlauf] = useState(null);
  const [expandedHistory, setExpandedHistory] = useState({});
  const [historyData, setHistoryData] = useState({});

  const fetchData = useCallback(async () => {
    try {
      const [overdueRes, summaryRes, laeufeRes] = await Promise.all([
        apiClient.get('/dunning-processes/overdue-invoices'),
        apiClient.get('/dunning-processes/summary'),
        apiClient.get('/dunning-runs').catch(ladefehler(toast, 'Mahnläufe', { data: [] })),
      ]);
      setOverdueInvoices(overdueRes.data || []);
      setSummary(summaryRes.data || null);
      setLaeufe(laeufeRes?.data || []);
    } catch (e) {
      ladefehler(toast, 'Mahnwesen')(e);
    }
  }, [apiClient, toast]);

  useEffect(() => { fetchData(); }, [fetchData]);

  const loadHistory = async (invoiceId) => {
    try {
      const res = await apiClient.get(`/dunning-processes/invoice/${invoiceId}`);
      setHistoryData(prev => ({ ...prev, [invoiceId]: res.data || [] }));
    } catch (e) {
      ladefehler(toast, 'Mahnhistorie')(e);
    }
  };

  const toggleHistory = (invoiceId) => {
    const isExpanded = expandedHistory[invoiceId];
    setExpandedHistory(prev => ({ ...prev, [invoiceId]: !isExpanded }));
    if (!isExpanded && !historyData[invoiceId]) {
      loadHistory(invoiceId);
    }
  };

  const handleRunCreated = (lauf) => {
    setMahnlauf(null);
    fetchData();
    // Aufgeklappte Historien der gemahnten Rechnungen neu laden
    (lauf?.invoice_ids || []).forEach((id) => { if (expandedHistory[id]) loadHistory(id); });
  };

  // Beleg-PDFs werden im neuen Tab **angezeigt** statt heruntergeladen
  // (`utils/downloadFile.openPdfInNewTab`). Speichern geht aus dem PDF-Viewer.
  // Eine Mahnung aus einem Mahnlauf liefert dessen Brief (CLAUDE.md §5.6c).
  const openPdf = async (pfad) => {
    if (!(await openPdfInNewTab(pfad))) {
      toast({ title: 'Fehler', description: 'PDF konnte nicht geöffnet werden — bitte Popup-Blocker prüfen', variant: 'destructive' });
    }
  };
  const handleDownloadPdf = (dunningId) => openPdf(`/dunning-processes/${dunningId}/pdf`);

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
  // Reihenfolge, in der man die Liste abarbeitet. Gruppiert wird danach: ein
  // Kunde steht dort, wo seine erste Rechnung landet (CLAUDE.md §5.1a).
  const sort = useTableSort(overdueInvoices, {
    invoice_number: (oi) => oi.invoice_number,
    customer: (oi) => oi.customer_name,
    due_date: (oi) => oi.due_date,
    days_overdue: (oi) => oi.days_overdue || 0,
    due_amount: (oi) => oi.due_amount || 0,
    last_level: (oi) => LEVEL_LABELS[oi.last_dunning_level] || oi.last_dunning_level,
    next_level: (oi) => LEVEL_LABELS[oi.suggested_next_level] || oi.suggested_next_level,
  }, 'days_overdue', 'desc');
  const gruppen = gruppiereNachKunde(sort.sorted);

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

      {/* Overdue Invoices Table, nach Kunde gruppiert */}
      <div className="card">
        <div className="card-body p-0 overflow-x-auto">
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
              {gruppen.map((gruppe) => (
                <React.Fragment key={gruppe.schluessel}>
                  <tr className="bg-gray-50" data-testid={`dunning-customer-${gruppe.schluessel}`}>
                    <td colSpan={5} className="text-sm">
                      <span className="font-semibold">{gruppe.customer_name || 'Unbekannter Kunde'}</span>
                      <span className="text-gray-500 ml-2">
                        {gruppe.rechnungen.length} {gruppe.rechnungen.length === 1 ? 'Rechnung' : 'Rechnungen'}
                      </span>
                    </td>
                    <td className="text-sm font-semibold">{betragText(gruppe.offen)} EUR</td>
                    <td colSpan={2}></td>
                    <td>
                      <button type="button"
                        onClick={() => setMahnlauf({ gruppe, vorauswahl: null })}
                        disabled={!gruppe.customer_id || gruppe.mahnbar.length === 0}
                        className="btn btn-sm btn-warning whitespace-nowrap disabled:opacity-40"
                        title={gruppe.mahnbar.length ? 'Ein Brief über alle mahnbaren Rechnungen' : 'Keine mahnbare Rechnung'}
                        data-testid={`start-dunning-run-${gruppe.schluessel}`}>
                        <Send className="h-3 w-3 mr-1 inline" />
                        Mahnlauf starten
                      </button>
                    </td>
                  </tr>
                  {gruppe.rechnungen.map((oi) => (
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
                            {/* Mahnlauf nur für diese Rechnung (ein Brief, CLAUDE.md §5.6c) */}
                            {oi.can_create_dunning && oi.customer_id && (
                              <button onClick={() => setMahnlauf({ gruppe, vorauswahl: [oi.invoice_id] })}
                                className="btn btn-sm btn-warning" title="Mahnlauf nur für diese Rechnung"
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
                                        {d.dunning_run_id && <div className="text-xs text-gray-500">im Mahnlauf</div>}
                                        {d.notes && <div className="text-xs text-gray-400 italic">{d.notes}</div>}
                                      </div>
                                      <button onClick={() => handleDownloadPdf(d.id)}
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

      <DunningRunsList laeufe={laeufe} onPdf={(lauf) => openPdf(`/dunning-runs/${lauf.id}/pdf`)} />

      {mahnlauf && (
        <DunningRunModal
          gruppe={mahnlauf.gruppe}
          vorauswahl={mahnlauf.vorauswahl}
          apiClient={apiClient}
          toast={toast}
          onClose={() => setMahnlauf(null)}
          onCreated={handleRunCreated}
        />
      )}
    </div>
  );
};

export default DunningTab;
