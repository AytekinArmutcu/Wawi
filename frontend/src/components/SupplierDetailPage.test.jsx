import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

// „Unsere Kundennummer beim Lieferanten“ (2026-10-21): steht auf dem
// Bestell-PDF im zweiten Kasten (CLAUDE.md §5.5g), gepflegt bei den
// Grundinformationen des Lieferanten.

vi.mock('../hooks/useConfirm', () => ({ useConfirm: () => vi.fn(() => Promise.resolve(true)) }));
vi.mock('./shared/AuskunftButton', () => ({ default: () => null }));

import SupplierDetailPage from './SupplierDetailPage';

const LIEFERANT = {
  id: 'l1', supplier_number: 'L-2026-00001', name: 'AS Plastik', contacts: [],
  language: 'tr', customer_number_at_supplier: '7051',
};

const zeigen = (pfad, apiClient) => render(
  <MemoryRouter initialEntries={[pfad]}>
    <Routes>
      <Route path="/suppliers/:supplierId" element={<SupplierDetailPage apiClient={apiClient} />} />
      <Route path="/suppliers" element={<div>Liste</div>} />
    </Routes>
  </MemoryRouter>,
);

describe('SupplierDetailPage – Kundennummer beim Lieferanten', () => {
  it('zeigt sie beim bestehenden Lieferanten an', async () => {
    const apiClient = { get: vi.fn(() => Promise.resolve({ data: LIEFERANT })) };
    zeigen('/suppliers/l1', apiClient);
    expect(await screen.findByTestId('supplier-customer-number-view')).toHaveTextContent('7051');
  });

  it('nimmt sie beim Anlegen auf und schickt sie bereinigt mit', async () => {
    const apiClient = {
      get: vi.fn(() => Promise.resolve({ data: [] })),
      post: vi.fn(() => Promise.resolve({ data: { id: 'neu' } })),
    };
    zeigen('/suppliers/new', apiClient);
    fireEvent.change(screen.getByLabelText('Unsere Kundennummer beim Lieferanten'),
      { target: { value: '  KD-4711 ' } });
    expect(screen.getByTestId('supplier-customer-number')).toHaveValue('  KD-4711 ');
    fireEvent.click(screen.getByRole('button', { name: /speichern|erstellen/i }));
    await waitFor(() => expect(apiClient.post).toHaveBeenCalled());
    expect(apiClient.post.mock.calls[0][1].customer_number_at_supplier).toBe('KD-4711');
  });

  it('schickt ein leeres Feld als null', async () => {
    const apiClient = {
      get: vi.fn(() => Promise.resolve({ data: [] })),
      post: vi.fn(() => Promise.resolve({ data: { id: 'neu' } })),
    };
    zeigen('/suppliers/new', apiClient);
    fireEvent.click(screen.getByRole('button', { name: /speichern|erstellen/i }));
    await waitFor(() => expect(apiClient.post).toHaveBeenCalled());
    expect(apiClient.post.mock.calls[0][1].customer_number_at_supplier).toBeNull();
  });
});

describe('SupplierDetailPage – Zahlungsziel Vorkasse', () => {
  it('zeigt Vorkasse beim Lieferanten an', async () => {
    const apiClient = { get: vi.fn(() => Promise.resolve({ data: { ...LIEFERANT, payment_terms: 'prepayment' } })) };
    zeigen('/suppliers/l1', apiClient);
    expect(await screen.findByText('Vorkasse')).toBeInTheDocument();
  });

  it('bietet Vorkasse beim Anlegen an', () => {
    const apiClient = { get: vi.fn(() => Promise.resolve({ data: [] })) };
    zeigen('/suppliers/new', apiClient);
    expect(screen.getByRole('option', { name: 'Vorkasse' })).toHaveValue('prepayment');
  });
});
