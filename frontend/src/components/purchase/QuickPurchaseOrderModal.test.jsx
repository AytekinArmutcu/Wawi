import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

// Die Template-Felder sind hier nicht Gegenstand.
vi.mock('../shared/DynamicFormRenderer', () => ({ default: () => null }));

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

// Produktauswahl (seit 2026-11-24, CLAUDE.md §5.10): die Liste ohne Artikel
// beim Öffnen, die Artikel des gewählten Produkts nachgeladen.
const produktClient = () => ({
  get: vi.fn((pfad) => {
    if (pfad === '/articles/lookup') {
      return Promise.resolve({ data: [
        { id: 'a', name: 'Bodenbeutel', is_active: true, variant_count: 2 },
        { id: 'x', name: 'Altbeutel', is_active: false, variant_count: 0 },
      ] });
    }
    if (pfad === '/articles/a') {
      return Promise.resolve({ data: { id: 'a', name: 'Bodenbeutel', variants: [
        { id: 'v1', article_number_7: '1000001', material: 'ldpe', width: 120 },
      ] } });
    }
    return Promise.resolve({ data: [] });
  }),
  post: vi.fn(),
});

describe('QuickPurchaseOrderModal – Produktauswahl', () => {
  it('lädt beim Öffnen die schlanke Liste, dann die Artikel des gewählten Produkts', async () => {
    const apiClient = produktClient();
    const { rerender } = render(<QuickPurchaseOrderModal show={false} onClose={vi.fn()} apiClient={apiClient} />);
    expect(apiClient.get).not.toHaveBeenCalledWith('/articles/lookup');
    rerender(<QuickPurchaseOrderModal show onClose={vi.fn()} apiClient={apiClient} />);
    const produkt = screen.getByTestId('quick-po-article-0');
    await waitFor(() => expect(screen.getByRole('option', { name: 'Bodenbeutel' })).toBeInTheDocument());
    // Stillgelegte stehen nicht zur Wahl.
    expect(screen.queryByRole('option', { name: 'Altbeutel' })).not.toBeInTheDocument();
    fireEvent.change(produkt, { target: { value: 'a' } });
    expect(await screen.findByRole('option', { name: '1000001' })).toBeInTheDocument();
    fireEvent.change(screen.getByTestId('quick-po-variant-0'), { target: { value: 'v1' } });
    expect(screen.getByTestId('quick-po-variant-0')).toHaveValue('v1');
    const pfade = apiClient.get.mock.calls.map(([p]) => p);
    expect(pfade).toContain('/articles/a');
    expect(pfade).not.toContain('/articles');
  });
});
