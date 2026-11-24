import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../../utils/apiClient', () => ({ default: { get: vi.fn() } }));

import apiClient from '../../utils/apiClient';
import LagerPickModal from './LagerPickModal';

// Auslagern an einen Kunden (seit 2026-11-24): schlanke Kundenauswahl, ohne
// den Lager-Kunden, Suche auch über die PLZ; ein Ladefehler wird gemeldet.
const AUSWAHL = [
  { id: 'lager', name: 'Eigenes Lager', customer_number: 'LAGER', is_internal_warehouse: true, is_active: true },
  { id: 'k-1', name: 'Alpha GmbH', customer_number: 'K-1', postal_code: '50667', city: 'Köln', is_active: true },
  { id: 'k-2', name: 'Beta AG', customer_number: 'K-2', postal_code: '10115', city: 'Berlin', is_active: true },
];
const GRUPPE = { article_id: 'a', article_name: 'Beutel', available_qty: 100 };

describe('LagerPickModal – Kunden', () => {
  beforeEach(() => {
    apiClient.get.mockReset();
    apiClient.get.mockImplementation((pfad) => Promise.resolve({ data: pfad === '/customers/lookup' ? AUSWAHL : [] }));
  });

  it('lädt /customers/lookup, ohne Lager-Kunden, und sucht über die PLZ', async () => {
    render(<LagerPickModal open onClose={() => {}} onConfirm={() => {}} groupInfo={GRUPPE} />);
    const feld = await screen.findByTestId('lager-pick-customer-select');
    await waitFor(() => expect(within(feld).getAllByRole('option')).toHaveLength(3));
    expect(screen.queryByTestId('lager-pick-customer-lager')).toBeNull();
    fireEvent.change(screen.getByTestId('lager-pick-customer-search'), { target: { value: '101' } });
    expect(within(feld).getAllByRole('option').map((o) => o.value)).toEqual(['', 'k-2']);
    expect(apiClient.get).toHaveBeenCalledWith('/customers/lookup');
    expect(apiClient.get).not.toHaveBeenCalledWith('/customers');
  });
});
