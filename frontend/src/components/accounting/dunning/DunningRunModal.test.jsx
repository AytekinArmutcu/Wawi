import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { openPdfInNewTab } from '../../../utils/downloadFile';
import DunningRunModal from './DunningRunModal';

// `vi.mock` wird vor die Importe gehoben; die Attrappe dafuer ueber `vi.hoisted`.
const { confirmAttrappe } = vi.hoisted(() => ({ confirmAttrappe: vi.fn() }));
vi.mock('../../../hooks/useConfirm', () => ({ useConfirm: () => confirmAttrappe }));
vi.mock('../../../utils/downloadFile', () => ({ openPdfInNewTab: vi.fn() }));

// Dialog „Mahnlauf starten" (CLAUDE.md §5.6c).

const rechnung = (id, felder = {}) => ({
  invoice_id: id, invoice_number: `AR-2026-0000${id}`, customer_id: 'k1', customer_name: 'Fischer GmbH',
  invoice_date: '2026-08-17T10:00:00', gross_total: 1190, due_amount: 1190, days_overdue: 30, days_open: 60,
  suggested_next_level: 'zahlungserinnerung', can_create_dunning: true,
  run_payment_deadline: '2026-10-26T00:00:00+00:00', ...felder,
});

const gruppe = (rechnungen) => ({ schluessel: 'k1', customer_id: 'k1', customer_name: 'Fischer GmbH', rechnungen });

const apiAttrappe = (antwort = { id: 'lauf-1', level: 'first_reminder', invoice_ids: ['1', '2'] }) => ({
  post: vi.fn().mockResolvedValue({ data: antwort }),
});

beforeEach(() => {
  confirmAttrappe.mockReset();
  openPdfInNewTab.mockReset();
  openPdfInNewTab.mockResolvedValue(true);
});

describe('DunningRunModal', () => {
  it('hakt alle mahnbaren Rechnungen vor und zeigt Nummer, Datum, Brutto, Tage, Stufe und die Frist', () => {
    render(<DunningRunModal gruppe={gruppe([rechnung('1'), rechnung('2', { suggested_next_level: 'first_reminder' }),
      rechnung('3', { suggested_next_level: null, all_levels_exhausted: true })])}
      apiClient={apiAttrappe()} toast={vi.fn()} onClose={() => {}} />);

    expect(screen.getByTestId('dunning-run-check-1')).toBeChecked();
    expect(screen.getByTestId('dunning-run-check-2')).toBeChecked();
    expect(screen.queryByTestId('dunning-run-row-3')).toBeNull();
    const zeile = screen.getByTestId('dunning-run-row-2');
    expect(zeile).toHaveTextContent('AR-2026-00002');
    expect(zeile).toHaveTextContent('17.08.2026');
    expect(zeile).toHaveTextContent('1.190,00 EUR');
    expect(zeile).toHaveTextContent('60');
    expect(zeile).toHaveTextContent('1. Mahnung');
    expect(screen.getByTestId('dunning-run-hint')).toHaveTextContent('26.10.2026');
    expect(screen.queryByText(/Gebühr/)).toBeNull();
  });

  it('legt den Lauf mit den angehakten Rechnungen an und öffnet den Brief', async () => {
    const apiClient = apiAttrappe();
    const toast = vi.fn();
    const onCreated = vi.fn();
    render(<DunningRunModal gruppe={gruppe([rechnung('1'), rechnung('2'), rechnung('3')])}
      apiClient={apiClient} toast={toast} onClose={() => {}} onCreated={onCreated} />);

    fireEvent.click(screen.getByTestId('dunning-run-check-2'));
    fireEvent.click(screen.getByTestId('dunning-submit-btn'));

    await waitFor(() => expect(onCreated).toHaveBeenCalled());
    expect(apiClient.post).toHaveBeenCalledWith('/dunning-runs', { customer_id: 'k1', invoice_ids: ['1', '3'] });
    expect(openPdfInNewTab).toHaveBeenCalledWith('/dunning-runs/lauf-1/pdf');
    expect(toast).toHaveBeenCalledWith(expect.objectContaining({ title: 'Mahnlauf angelegt' }));
    expect(confirmAttrappe).not.toHaveBeenCalled();
  });

  it('nimmt vom Knopf an der Zeile nur diese eine Rechnung', async () => {
    const apiClient = apiAttrappe();
    render(<DunningRunModal gruppe={gruppe([rechnung('1'), rechnung('2')])} vorauswahl={['2']}
      apiClient={apiClient} toast={vi.fn()} onClose={() => {}} />);
    expect(screen.getByTestId('dunning-run-check-1')).not.toBeChecked();
    fireEvent.click(screen.getByTestId('dunning-submit-btn'));
    await waitFor(() => expect(apiClient.post).toHaveBeenCalled());
    expect(apiClient.post.mock.calls[0][1].invoice_ids).toEqual(['2']);
  });

  it('fragt nach, wenn die Frist der letzten Mahnung noch läuft, und legt bei Nein nichts an', async () => {
    confirmAttrappe.mockResolvedValue(false);
    const apiClient = apiAttrappe();
    render(<DunningRunModal gruppe={gruppe([rechnung('1', { can_create_dunning: false,
      next_dunning_date: '2026-10-22T00:00:00+00:00' })])}
      apiClient={apiClient} toast={vi.fn()} onClose={() => {}} />);
    fireEvent.click(screen.getByTestId('dunning-submit-btn'));
    await waitFor(() => expect(confirmAttrappe).toHaveBeenCalled());
    expect(confirmAttrappe.mock.calls[0][0].description).toContain('AR-2026-00001');
    expect(apiClient.post).not.toHaveBeenCalled();
  });

  it('sperrt den Knopf ohne Auswahl und meldet Fehler per Toast', async () => {
    const apiClient = { post: vi.fn().mockRejectedValue({ response: { data: { detail: 'Nicht mahnbar: AR-1' } } }) };
    const toast = vi.fn();
    render(<DunningRunModal gruppe={gruppe([rechnung('1')])} apiClient={apiClient} toast={toast} onClose={() => {}} />);
    fireEvent.click(screen.getByTestId('dunning-run-check-1'));
    expect(screen.getByTestId('dunning-submit-btn')).toBeDisabled();
    fireEvent.click(screen.getByTestId('dunning-run-check-1'));
    fireEvent.click(screen.getByTestId('dunning-submit-btn'));
    await waitFor(() => expect(toast).toHaveBeenCalledWith(expect.objectContaining({
      variant: 'destructive', description: 'Nicht mahnbar: AR-1' })));
    expect(openPdfInNewTab).not.toHaveBeenCalled();
  });
});
