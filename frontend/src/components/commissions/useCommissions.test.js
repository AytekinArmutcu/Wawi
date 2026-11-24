import { renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { useCommissions } from './useCommissions';

// Provisionen (seit 2026-11-24): der Kundenname kommt vom Server an Provision
// und Rechnung; die Seite lädt keine Kundenliste mehr.
describe('useCommissions – Kundennamen', () => {
  it('zeigt customer_name und lädt /customers nicht', async () => {
    const apiClient = { get: vi.fn((pfad) => Promise.resolve({ data: pfad === '/commissions'
      ? [{ id: 'p1', invoice_id: 'r1', customer_id: 'k', customer_name: 'Firma GmbH' }] : [] })) };
    const { result } = renderHook(() => useCommissions(apiClient, vi.fn()));
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.getCustomerName(result.current.commissions[0])).toBe('Firma GmbH');
    expect(result.current.getCustomerName({ customer_id: 'k' })).toBe('Unbekannt');
    expect(apiClient.get.mock.calls.map(([pfad]) => pfad)).not.toContain('/customers');
  });
});
