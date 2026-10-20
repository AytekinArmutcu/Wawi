import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { openPdfInNewTab } from '../../utils/downloadFile';
import DunningTab from './DunningTab';

const { confirmAttrappe } = vi.hoisted(() => ({ confirmAttrappe: vi.fn() }));
vi.mock('../../hooks/useConfirm', () => ({ useConfirm: () => confirmAttrappe }));
vi.mock('../../utils/downloadFile', () => ({ openPdfInNewTab: vi.fn() }));

// Mahnwesen, nach Kunde gruppiert, mit Mahnlauf je Kunde (CLAUDE.md §5.6c).

const rechnung = (id, kunde, felder = {}) => ({
  invoice_id: id, invoice_number: `AR-${id}`, customer_id: kunde, customer_name: `Kunde ${kunde}`,
  due_date: '2026-09-01T00:00:00', invoice_date: '2026-08-02T00:00:00', due_amount: 100, gross_total: 100,
  days_overdue: 40, existing_dunnings: 0, suggested_next_level: 'zahlungserinnerung',
  can_create_dunning: true, all_levels_exhausted: false, run_payment_deadline: '2026-10-26T00:00:00+00:00',
  ...felder,
});

const ueberfaellig = [
  rechnung('1', 'a', { days_overdue: 50 }),
  rechnung('2', 'b', { days_overdue: 45 }),
  rechnung('3', 'a', { days_overdue: 10, due_amount: 250.5 }),
];

const laeufe = [
  { id: 'l1', customer_id: 'a', customer_name: 'Kunde a', run_date: '2026-10-14T00:00:00+00:00',
    level: 'first_reminder', invoice_numbers: ['AR-1', 'AR-3'] },
];

const apiAttrappe = () => ({
  get: vi.fn((pfad) => {
    if (pfad === '/dunning-processes/overdue-invoices') return Promise.resolve({ data: ueberfaellig });
    if (pfad === '/dunning-processes/summary') {
      return Promise.resolve({ data: { total_overdue_invoices: 3, total_overdue_amount: 450.5,
        total_dunnings: 2, dunning_count_by_level: {} } });
    }
    if (pfad === '/dunning-runs') return Promise.resolve({ data: laeufe });
    return Promise.resolve({ data: [] });
  }),
  post: vi.fn().mockResolvedValue({ data: { id: 'l2', level: 'zahlungserinnerung', invoice_ids: ['1', '3'] } }),
});

beforeEach(() => {
  openPdfInNewTab.mockReset();
  openPdfInNewTab.mockResolvedValue(true);
});

describe('DunningTab', () => {
  it('gruppiert die überfälligen Rechnungen nach Kunde, in der Sortierung der ersten Rechnung', async () => {
    render(<DunningTab apiClient={apiAttrappe()} toast={vi.fn()} />);
    const kopfA = await screen.findByTestId('dunning-customer-a');
    expect(kopfA).toHaveTextContent('Kunde a');
    expect(kopfA).toHaveTextContent('2 Rechnungen');
    expect(kopfA).toHaveTextContent('350,50 EUR');

    const zeilen = screen.getAllByTestId(/^(dunning-customer-|dunning-row-)/).map((z) => z.dataset.testid);
    expect(zeilen).toEqual(['dunning-customer-a', 'dunning-row-1', 'dunning-row-3',
      'dunning-customer-b', 'dunning-row-2']);
  });

  it('startet den Mahnlauf eines Kunden mit allen seinen mahnbaren Rechnungen', async () => {
    const apiClient = apiAttrappe();
    render(<DunningTab apiClient={apiClient} toast={vi.fn()} />);
    fireEvent.click(await screen.findByTestId('start-dunning-run-a'));

    const dialog = screen.getByTestId('dunning-modal');
    expect(within(dialog).getByTestId('dunning-run-check-1')).toBeChecked();
    expect(within(dialog).getByTestId('dunning-run-check-3')).toBeChecked();
    expect(within(dialog).queryByTestId('dunning-run-check-2')).toBeNull();

    fireEvent.click(within(dialog).getByTestId('dunning-submit-btn'));
    await waitFor(() => expect(apiClient.post).toHaveBeenCalledWith('/dunning-runs',
      { customer_id: 'a', invoice_ids: ['1', '3'] }));
    await waitFor(() => expect(screen.queryByTestId('dunning-modal')).toBeNull());
    expect(openPdfInNewTab).toHaveBeenCalledWith('/dunning-runs/l2/pdf');
  });

  it('der Knopf an einer Zeile öffnet den Mahnlauf nur für diese Rechnung', async () => {
    render(<DunningTab apiClient={apiAttrappe()} toast={vi.fn()} />);
    fireEvent.click(await screen.findByTestId('create-dunning-btn-3'));
    expect(screen.getByTestId('dunning-run-check-3')).toBeChecked();
    expect(screen.getByTestId('dunning-run-check-1')).not.toBeChecked();
  });

  it('listet die Mahnläufe je Kunde mit Datum, Stufe, Rechnungen und PDF', async () => {
    render(<DunningTab apiClient={apiAttrappe()} toast={vi.fn()} />);
    const lauf = await screen.findByTestId('dunning-run-l1');
    expect(lauf).toHaveTextContent('14.10.2026');
    expect(lauf).toHaveTextContent('1. Mahnung');
    expect(lauf).toHaveTextContent('AR-1, AR-3');
    fireEvent.click(screen.getByTestId('dunning-run-pdf-l1'));
    await waitFor(() => expect(openPdfInNewTab).toHaveBeenCalledWith('/dunning-runs/l1/pdf'));
  });

  it('zeigt keine Mahngebühr mehr an', async () => {
    render(<DunningTab apiClient={apiAttrappe()} toast={vi.fn()} />);
    fireEvent.click(await screen.findByTestId('start-dunning-run-b'));
    expect(screen.queryByText(/Gebühr/)).toBeNull();
    expect(screen.queryByTestId('dunning-fee-input')).toBeNull();
  });
});
