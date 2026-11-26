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
    // Seit 2026-11-26 legt der Dialog an (`shared/InteressentSchnellanlage`,
    // optional mit Anschrift) und meldet den Kunden über `interessentAngelegt`.
    act(() => result.current.quickCreateCustomer());
    expect(result.current.schnellanlageOffen).toBe(true);
    act(() => result.current.interessentAngelegt(
      { id: 'k-neu', company: 'Neu KG', customer_number: 'INT-1', customer_type: 'interessent' }));
    expect(result.current.selectedCustomer).toBe('k-neu');
    expect(result.current.customers[0]).toMatchObject({ id: 'k-neu', name: 'Neu KG' });
  });
});

// Produktauswahl (seit 2026-11-24, CLAUDE.md §5.10): die schlanke Liste statt
// `GET /articles` samt aller Artikel; der Bestellimport löst die
// Artikelnummern je `variant_id` über `GET /articles/variants/{id}` auf.
describe('useSalesInquiries – Produktauswahl', () => {
  const BESTELLUNG = {
    id: 'po-1', order_number: 'BEST-1', customer_id: 'k-1',
    items: [
      { id: 'i1', article_id: 'a', variant_id: 'v1', variant_number: 'klein' },
      { id: 'i2', article_id: 'a', variant_id: 'v1', variant_number: 'klein' },
      { id: 'i3', article_id: 'a', variant_id: 'v-weg', variant_number: 'alt' },
      { id: 'i4', article_id: 'b' },
    ],
  };
  const produktClient = () => ({
    get: vi.fn((pfad) => {
      if (pfad === '/customers/lookup') return Promise.resolve({ data: AUSWAHL });
      if (pfad === '/articles/lookup') return Promise.resolve({ data: [{ id: 'a', name: 'Beutel', variant_count: 1 }] });
      if (pfad === '/purchase-orders/po-1') return Promise.resolve({ data: BESTELLUNG });
      if (pfad === '/articles/variants/v1') {
        return Promise.resolve({ data: { article: { id: 'a' }, variant: { id: 'v1', article_number_7: '1234567' } } });
      }
      if (pfad === '/articles/variants/v-weg') return Promise.reject({ response: { status: 404 } });
      return Promise.resolve({ data: [] });
    }),
    post: vi.fn(),
  });

  it('lädt /articles/lookup und nie /articles', async () => {
    const apiClient = produktClient();
    const { result } = renderHook(() => useSalesInquiries({ apiClient, toast: vi.fn() }), { wrapper: MemoryRouter });
    await waitFor(() => expect(result.current.articles).toHaveLength(1));
    expect(typeof result.current.mitArtikeln).toBe('function');
    const pfade = apiClient.get.mock.calls.map(([pfad]) => pfad);
    expect(pfade).toContain('/articles/lookup');
    expect(pfade).not.toContain('/articles');
  });

  it('Bestellimport: Artikelnummern je Artikel einmal, ein gelöschter ohne Meldung', async () => {
    const apiClient = produktClient();
    const toast = vi.fn();
    const { result } = renderHook(() => useSalesInquiries({ apiClient, toast }), { wrapper: MemoryRouter });
    await waitFor(() => expect(result.current.articles).toHaveLength(1));
    await act(() => result.current.selectPurchaseOrderForImport({ id: 'po-1', order_number: 'BEST-1' }));
    await waitFor(() => expect(result.current.poArtikelnummern).toEqual({ v1: '1234567' }));
    const pfade = apiClient.get.mock.calls.map(([pfad]) => pfad);
    expect(pfade.filter((p) => p === '/articles/variants/v1')).toHaveLength(1);
    expect(pfade).toContain('/articles/variants/v-weg');
    expect(toast).not.toHaveBeenCalledWith(expect.objectContaining({ title: 'Laden fehlgeschlagen' }));
  });
});
