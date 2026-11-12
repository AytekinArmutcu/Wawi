import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import OrderConfirmationDetailPage from './OrderConfirmationDetailPage';
import { ConfirmProvider } from '../../hooks/useConfirm';

// Eine AB löscht nur ein Admin, und nur ohne Folgebelege (CLAUDE.md §5.5e,
// 2026-11-12). Der Server prüft beides; der Knopf steht nur für Admins da.

const AB = {
  id: 'c1', confirmation_number: 'AB-2026-00001', status: 'draft', items: [],
  customer_name: 'Testkunde',
};

const api = () => ({
  get: vi.fn((pfad) => Promise.resolve({
    data: pfad === '/order-confirmations/c1' ? AB : (pfad.endsWith('s') ? [] : null),
  })),
  delete: vi.fn(),
});

const zeigen = (rolle) => {
  localStorage.setItem('user', JSON.stringify({ id: 'u1', role: rolle }));
  return render(
    <ConfirmProvider>
      <MemoryRouter initialEntries={['/sales/order-confirmations/c1']}>
        <Routes>
          <Route path="/sales/order-confirmations/:confirmationId"
            element={<OrderConfirmationDetailPage apiClient={api()} />} />
        </Routes>
      </MemoryRouter>
    </ConfirmProvider>,
  );
};

afterEach(() => localStorage.clear());

describe('OrderConfirmationDetailPage: Löschen', () => {
  it('zeigt den Löschknopf einem Admin', async () => {
    zeigen('admin');
    expect(await screen.findByTestId('delete-confirmation-btn')).toBeInTheDocument();
  });

  it('versteckt ihn vor einem Mitarbeiter', async () => {
    zeigen('employee');
    expect((await screen.findAllByText(/AB-2026-00001/)).length).toBeGreaterThan(0);
    expect(screen.queryByTestId('delete-confirmation-btn')).not.toBeInTheDocument();
  });
});
