import React, { useMemo, useState } from 'react';
import { useConfirm } from '../../../hooks/useConfirm';
import { openPdfInNewTab } from '../../../utils/downloadFile';
import { LEVEL_LABELS, betragText, datumText, mahnbar, nochInFrist } from './mahnlauf';

/**
 * Dialog „Mahnlauf starten" (CLAUDE.md §5.6c): ein Brief an einen Kunden über
 * die angehakten Rechnungen. Vorbelegt sind alle mahnbaren Rechnungen der
 * Gruppe, oder – vom Knopf an einer Zeile aus – genau diese eine.
 *
 * Stufe, Frist und was mahnbar ist, entscheidet der Server
 * (`POST /dunning-runs`); der Dialog zeigt nur an, was die Arbeitsliste
 * mitbringt. Nach dem Anlegen öffnet sich der Brief im neuen Tab.
 */
const DunningRunModal = ({ gruppe, vorauswahl = null, apiClient, toast, onClose, onCreated }) => {
  const confirm = useConfirm();
  const rechnungen = useMemo(() => (gruppe?.rechnungen || []).filter(mahnbar), [gruppe]);
  const [gewaehlt, setGewaehlt] = useState(
    () => new Set(vorauswahl || rechnungen.map((r) => r.invoice_id)),
  );
  const [laeuft, setLaeuft] = useState(false);
  const frist = rechnungen.find((r) => r.run_payment_deadline)?.run_payment_deadline;
  const auswahl = rechnungen.filter((r) => gewaehlt.has(r.invoice_id));

  const umschalten = (id) => setGewaehlt((vorher) => {
    const neu = new Set(vorher);
    if (neu.has(id)) neu.delete(id); else neu.add(id);
    return neu;
  });

  const absenden = async (e) => {
    e.preventDefault();
    if (!auswahl.length || laeuft) return;
    const frisch = nochInFrist(auswahl);
    if (frisch.length) {
      const liste = frisch
        .map((r) => `${r.invoice_number} (nächste Stufe ab ${datumText(r.next_dunning_date)})`)
        .join('\n');
      const ok = await confirm({
        title: 'Frist der letzten Mahnung läuft noch',
        description: `Für diese Rechnungen läuft die Zahlungsfrist der letzten Mahnung noch:\n${liste}\n\nTrotzdem in diesen Mahnlauf aufnehmen?`,
        confirmText: 'Trotzdem mahnen',
      });
      if (!ok) return;
    }
    setLaeuft(true);
    try {
      const res = await apiClient.post('/dunning-runs', {
        customer_id: gruppe.customer_id,
        invoice_ids: auswahl.map((r) => r.invoice_id),
      });
      const lauf = res.data || {};
      const anzahl = (lauf.invoice_ids || []).length || auswahl.length;
      toast?.({
        title: 'Mahnlauf angelegt',
        description: `${LEVEL_LABELS[lauf.level] || 'Mahnung'} an ${gruppe.customer_name} über ${anzahl} ${anzahl === 1 ? 'Rechnung' : 'Rechnungen'}.`,
      });
      const geoeffnet = lauf.id ? await openPdfInNewTab(`/dunning-runs/${lauf.id}/pdf`) : false;
      if (!geoeffnet) {
        toast?.({
          title: 'Brief nicht geöffnet',
          description: 'Der Mahnlauf ist angelegt, das PDF ließ sich aber nicht öffnen — bitte Popup-Blocker prüfen. Der Brief steht unter „Mahnläufe".',
          variant: 'destructive',
        });
      }
      onCreated?.(lauf);
    } catch (err) {
      toast?.({
        title: 'Fehler',
        description: err.response?.data?.detail || 'Mahnlauf konnte nicht angelegt werden',
        variant: 'destructive',
      });
    } finally {
      setLaeuft(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50" data-testid="dunning-modal"
         onClick={(e) => { if (e.target === e.currentTarget) onClose?.(); }}>
      <div className="bg-white rounded-xl shadow-xl w-full max-w-2xl mx-4 max-md:min-w-0" onClick={(e) => e.stopPropagation()}>
        <div className="p-5 border-b">
          <h3 className="text-lg font-semibold">Mahnlauf starten</h3>
          <p className="text-sm text-gray-500 mt-0.5">{gruppe?.customer_name}</p>
        </div>
        <form onSubmit={absenden}>
          <div className="p-5 space-y-4">
            <div className="overflow-x-auto">
              <table className="w-full text-sm max-md:min-w-[40rem]" data-testid="dunning-run-invoices">
                <thead>
                  <tr className="text-left text-xs text-gray-500 border-b">
                    <th className="py-1 w-8"></th>
                    <th className="py-1">Rechnung</th>
                    <th className="py-1">Datum</th>
                    <th className="py-1 text-right">Brutto</th>
                    <th className="py-1 text-right">Tage offen</th>
                    <th className="py-1 pl-4">Nächste Stufe</th>
                  </tr>
                </thead>
                <tbody>
                  {rechnungen.map((r) => (
                    <tr key={r.invoice_id} className="border-b last:border-0" data-testid={`dunning-run-row-${r.invoice_id}`}>
                      <td className="py-1.5">
                        <input type="checkbox" checked={gewaehlt.has(r.invoice_id)}
                          onChange={() => umschalten(r.invoice_id)}
                          aria-label={`Rechnung ${r.invoice_number} mahnen`}
                          data-testid={`dunning-run-check-${r.invoice_id}`} />
                      </td>
                      <td className="py-1.5 font-mono whitespace-nowrap">{r.invoice_number}</td>
                      <td className="py-1.5">{datumText(r.invoice_date)}</td>
                      <td className="py-1.5 text-right whitespace-nowrap">{betragText(r.gross_total)} EUR</td>
                      <td className="py-1.5 text-right">{r.days_open ?? r.days_overdue}</td>
                      <td className="py-1.5 pl-4">{LEVEL_LABELS[r.suggested_next_level] || r.suggested_next_level}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {rechnungen.length === 0 && (
              <p className="text-sm text-gray-500">Für diesen Kunden ist keine Rechnung mahnbar.</p>
            )}
            <div className="text-xs text-gray-600 bg-amber-50 border border-amber-200 rounded-lg p-3" data-testid="dunning-run-hint">
              Ein Brief mit allen angehakten Rechnungen; Titel und Text richten sich nach der höchsten Stufe.
              {frist && <> Zahlungsfrist im Brief: <strong>{datumText(frist)}</strong>.</>}
            </div>
          </div>
          <div className="p-4 border-t flex justify-end gap-2">
            <button type="button" onClick={() => onClose?.()} className="btn btn-secondary"
              data-testid="dunning-cancel-btn">Abbrechen</button>
            <button type="submit" disabled={laeuft || auswahl.length === 0}
              className="btn btn-primary bg-amber-600 hover:bg-amber-700 text-white border-amber-600"
              data-testid="dunning-submit-btn">
              {laeuft ? 'Lege an...' : 'Mahnlauf anlegen'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

export default DunningRunModal;
