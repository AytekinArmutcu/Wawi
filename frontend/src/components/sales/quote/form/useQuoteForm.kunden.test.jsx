import { renderHook, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

import useQuoteForm from './useQuoteForm';

// Kundenauswahl des Angebotsformulars (seit 2026-11-24): schlanke Liste,
// Steuersatz aus ihrem `is_vat_free`, beim Duplizieren eines Altbelegs ohne
// Kundennamen genau dieser eine Kunde nachgeladen.
const VORLAGE = { id: 'q1', quote_number: 'ANG-1', customer_id: 'k-frei', items: [] };
const AUSWAHL = [
  { id: 'k-frei', name: 'Ausland Ltd', customer_number: 'K-9', is_vat_free: true, is_active: true },
];

const client = () => ({
  get: vi.fn((pfad) => {
    if (pfad === '/customers/lookup') return Promise.resolve({ data: AUSWAHL });
    if (pfad === '/sales-quotes/q1') return Promise.resolve({ data: VORLAGE });
    if (pfad === '/customers/k-frei') return Promise.resolve({ data: { id: 'k-frei', company: 'Ausland Ltd' } });
    return Promise.resolve({ data: [] });
  }),
  post: vi.fn(),
});

describe('useQuoteForm – Kundenauswahl', () => {
  it('lädt die Auswahl, nicht /customers, und den Vorlagenkunden gezielt', async () => {
    const apiClient = client();
    const { result } = renderHook(() => useQuoteForm({ apiClient, toast: vi.fn(), duplicateFrom: 'q1' }),
      { wrapper: MemoryRouter });
    await waitFor(() => expect(result.current.customerSearchTerm).toBe('Ausland Ltd'));
    const pfade = apiClient.get.mock.calls.map(([pfad]) => pfad);
    expect(pfade).toContain('/customers/lookup');
    expect(pfade).toContain('/customers/k-frei');
    expect(pfade).not.toContain('/customers');
  });

  it('rechnet den Steuersatz aus der Auswahl, auch wenn sie nach dem Kunden kommt', async () => {
    const { result } = renderHook(() => useQuoteForm({ apiClient: client(), toast: vi.fn(), duplicateFrom: 'q1' }),
      { wrapper: MemoryRouter });
    await waitFor(() => expect(result.current.selectedCustomer).toBe('k-frei'));
    await waitFor(() => expect(result.current.steuerFaktor).toBe(0));
    expect(result.current.steuerLabel).toBe('MwSt.');
  });
});
