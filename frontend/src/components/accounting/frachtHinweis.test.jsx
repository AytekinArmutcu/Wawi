import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

vi.mock('../../hooks/useConfirm', () => ({ useConfirm: () => vi.fn(() => Promise.resolve(true)) }));

import OutgoingInvoicesTab from './OutgoingInvoicesTab';

// Fracht nur auf der ersten Rechnung eines Auftrags (seit 2026-11-26,
// CLAUDE.md §5.6b): die Vorbelegung schlägt dann 0 vor und nennt die Rechnung,
// die die Fracht schon trägt – das Formular zeigt es an, damit niemand sie für
// vergessen hält. Der Hinweis geht nicht mit an den Server.

const AB = { id: 'ab-1', confirmation_number: 'AB-2026-00007', customer_name: 'Alpha GmbH', status: 'confirmed' };

const vorbelegung = (hinweis) => ({
  customer_id: 'k-1', order_confirmation_id: 'ab-1', confirmation_number: 'AB-2026-00007',
  items: [{ article_name: 'Beutel', quantity: 10000, price_per_1000: 30, total_price: 300 }],
  transport_costs: hinweis ? 0 : 85, transport_provider: 'Spedition',
  fracht_bereits_berechnet: hinweis, payment_terms: 'net_30',
});

const zeige = (antwort) => {
  const apiClient = {
    get: vi.fn((pfad) => Promise.resolve({
      data: pfad === '/invoices/prefill-from-order-confirmation/ab-1' ? antwort : [], headers: {},
    })),
    post: vi.fn(() => Promise.resolve({ data: { id: 'neu' } })),
    put: vi.fn(() => Promise.resolve({ data: {} })),
  };
  render(<OutgoingInvoicesTab apiClient={apiClient} toast={vi.fn()} customers={[{ id: 'k-1', name: 'Alpha GmbH', is_active: true }]}
    suppliers={[]} productSettings={null} deliveryNotes={[]} orderConfirmations={[AB]} />);
  return apiClient;
};

const ausDerAb = async () => {
  fireEvent.click(await screen.findByTestId('create-from-order-confirmation-btn'));
  fireEvent.click(await screen.findByTestId('oc-select-AB-2026-00007'));
  return screen.findByTestId('invoice-transport-costs');
};

describe('Rechnung aus der AB – Fracht schon berechnet', () => {
  it('nennt die Rechnung, die die Fracht trägt, und schlägt 0 vor', async () => {
    zeige(vorbelegung({ invoice_id: 'r-1', invoice_number: 'AR-2026-00042', betrag: 85 }));
    expect(await ausDerAb()).toHaveValue(0);
    expect(screen.getByTestId('invoice-fracht-bereits-berechnet'))
      .toHaveTextContent('Fracht wurde bereits auf AR-2026-00042 berechnet (85,00 €).');
  });

  it('ohne frühere Rechnung kein Hinweis, die Fracht steht drin', async () => {
    zeige(vorbelegung(null));
    expect(await ausDerAb()).toHaveValue(85);
    expect(screen.queryByTestId('invoice-fracht-bereits-berechnet')).toBeNull();
  });

  it('der Hinweis geht nicht mit an den Server', async () => {
    const apiClient = zeige(vorbelegung({ invoice_id: 'r-1', invoice_number: 'AR-2026-00042', betrag: 85 }));
    const feld = await ausDerAb();
    fireEvent.submit(feld.closest('form'));
    await waitFor(() => expect(apiClient.post).toHaveBeenCalled());
    const [pfad, rumpf] = apiClient.post.mock.calls[0];
    expect(pfad).toBe('/invoices');
    expect(rumpf).not.toHaveProperty('fracht_bereits_berechnet');
    expect(rumpf.transport_costs).toBe(0);
  });
});
