import { render, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import QuickPurchaseOrderModal from './QuickPurchaseOrderModal';

// Schnellanlage (seit 2026-11-24): die Kundenauswahl kommt aus
// /customers/lookup, geladen erst beim Öffnen.
const AUSWAHL = [
  { id: 'k-1', name: 'Alpha GmbH', customer_number: 'K-1', is_active: true },
  { id: 'k-2', name: 'Gesperrt AG', customer_number: 'K-2', is_active: false },
];
const client = () => ({
  get: vi.fn((pfad) => Promise.resolve({ data: pfad === '/customers/lookup' ? AUSWAHL : [] })),
  post: vi.fn(),
});

describe('QuickPurchaseOrderModal – Kunden', () => {
  it('lädt die Auswahl erst beim Öffnen und nie /customers', async () => {
    const apiClient = client();
    const { rerender } = render(<QuickPurchaseOrderModal show={false} onClose={() => {}} apiClient={apiClient} />);
    expect(apiClient.get).not.toHaveBeenCalled();
    rerender(<QuickPurchaseOrderModal show onClose={() => {}} apiClient={apiClient} />);
    const feld = await screen.findByTestId('quick-po-customer');
    await waitFor(() => expect(within(feld).getAllByRole('option')).toHaveLength(2));
    expect(within(feld).getAllByRole('option').map((o) => o.textContent)).toEqual(['Bitte wählen…', 'Alpha GmbH']);
    const pfade = apiClient.get.mock.calls.map(([pfad]) => pfad);
    expect(pfade).toContain('/customers/lookup');
    expect(pfade).not.toContain('/customers');
  });
});
