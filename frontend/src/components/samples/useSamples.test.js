import { renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { useSamples } from './useSamples';

// Musterlager (seit 2026-11-24): die Kunden für „Entnahme an Kunde“ kommen
// aus der schlanken Auswahl, ohne den Lager-Kunden.
describe('useSamples – Kunden', () => {
  it('baut die Kundenoptionen aus /customers/lookup', async () => {
    const apiClient = {
      get: vi.fn((pfad) => Promise.resolve({ data: pfad === '/customers/lookup' ? [
        { id: 'lager', name: 'Eigenes Lager', is_internal_warehouse: true },
        { id: 'k-1', name: 'Alpha GmbH', customer_number: 'K-1' },
      ] : (pfad === '/product-settings' ? null : []) })),
    };
    const { result } = renderHook(() => useSamples(apiClient));
    await waitFor(() => expect(result.current.customerOptions).toHaveLength(1));
    expect(result.current.customerOptions[0]).toEqual({ id: 'k-1', label: 'Alpha GmbH', customer_number: 'K-1' });
    expect(apiClient.get).not.toHaveBeenCalledWith('/customers');
  });
});
