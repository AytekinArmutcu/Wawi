import { act, renderHook, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

vi.mock('../../../hooks/useConfirm', () => ({ useConfirm: () => vi.fn(() => Promise.resolve(true)) }));

import useSalesInquiries from './useSalesInquiries';

// Kundenauswahl der Verkaufsanfrage (seit 2026-11-24): die schlanke,
// vollständige Liste statt `GET /customers` (höchstens 2.000 volle Sätze).
const AUSWAHL = [
  { id: 'k-1', name: 'Alpha GmbH', company: 'Alpha GmbH', customer_number: 'K-1', city: 'Köln', postal_code: '50667', is_active: true },
  { id: 'k-2', name: 'Beta AG', company: 'Beta AG', customer_number: 'K-2', city: 'Berlin', postal_code: '10115', is_active: true },
  { id: 'k-3', name: 'Gesperrt KG', customer_number: 'K-3', is_active: false },
];

const client = () => ({
  get: vi.fn((pfad) => Promise.resolve({ data: pfad === '/customers/lookup' ? AUSWAHL : [] })),
  post: vi.fn((pfad) => Promise.resolve({ data: pfad === '/customers/quick-create'
    ? { id: 'k-neu', company: 'Neu KG', customer_number: 'INT-1', customer_type: 'interessent' } : {} })),
});

describe('useSalesInquiries – Kundenauswahl', () => {
  const aufbauen = async (apiClient) => {
    const hook = renderHook(() => useSalesInquiries({ apiClient, toast: vi.fn() }), { wrapper: MemoryRouter });
    await waitFor(() => expect(hook.result.current.customers).toHaveLength(3));
    return hook;
  };

  it('lädt /customers/lookup und nie die volle Kundenliste', async () => {
    const apiClient = client();
    await aufbauen(apiClient);
    const pfade = apiClient.get.mock.calls.map(([pfad]) => pfad);
    expect(pfade).toContain('/customers/lookup');
    expect(pfade).not.toContain('/customers');
  });

  it('sucht über Ort und PLZ und blendet gesperrte aus', async () => {
    const { result } = await aufbauen(client());
    expect(result.current.getFilteredCustomers().map((k) => k.id)).toEqual(['k-1', 'k-2']);
    act(() => result.current.setCustomerSearchTerm('köln'));
    expect(result.current.getFilteredCustomers().map((k) => k.id)).toEqual(['k-1']);
    act(() => result.current.setCustomerSearchTerm('101'));
    expect(result.current.getFilteredCustomers().map((k) => k.id)).toEqual(['k-2']);
  });

  it('nimmt einen angelegten Interessenten in die Auswahl', async () => {
    const { result } = await aufbauen(client());
    act(() => result.current.setCustomerSearchTerm('Neu KG'));
    await act(() => result.current.quickCreateCustomer());
    expect(result.current.selectedCustomer).toBe('k-neu');
    expect(result.current.customers[0]).toMatchObject({ id: 'k-neu', name: 'Neu KG' });
  });
});
