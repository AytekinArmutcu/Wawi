import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

// Die Bestellliste zeigt `total_amount` - das ist der Nettobetrag und heißt
// seit 2026-10-21 auch so (CLAUDE.md §5.5g). Vorher stand „Gesamtbetrag“
// darüber, auf dem PDF ist das aber Netto plus MwSt.

vi.mock('../../hooks/useConfirm', () => ({ useConfirm: () => vi.fn(() => Promise.resolve(true)) }));
vi.mock('../shared/useVorgaenge', () => ({ useVorgaenge: () => ({}) }));

import PurchaseOrdersPage from './PurchaseOrdersPage';

const BESTELLUNG = {
  id: 'b1', order_number: 'BEST-2026-00042', quote_number: 'ANG-2026-00001',
  customer_name: 'Kunde GmbH', status: 'draft', items: [{}], total_amount: 420,
  created_at: '2026-10-21T10:00:00', created_by: 'u1',
};

const apiClient = {
  get: vi.fn((url) => Promise.resolve({ data: url === '/purchase-orders' ? [BESTELLUNG] : [] })),
};

describe('PurchaseOrdersPage – Betrag', () => {
  it('nennt die Spalte Nettobetrag', async () => {
    render(<MemoryRouter><PurchaseOrdersPage apiClient={apiClient} /></MemoryRouter>);
    expect(await screen.findByText('BEST-2026-00042')).toBeInTheDocument();
    expect(screen.getByText('Nettobetrag')).toBeInTheDocument();
    expect(screen.queryByText('Gesamtbetrag')).toBeNull();
    expect(screen.getByText('420.00 €')).toBeInTheDocument();
  });
});
