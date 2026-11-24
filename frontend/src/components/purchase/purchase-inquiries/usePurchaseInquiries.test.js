import { renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

vi.mock('react-router-dom', () => ({
  useNavigate: () => vi.fn(),
  useLocation: () => ({ search: '?stock_article=sa-1' }),
}));
vi.mock('../../../hooks/useConfirm', () => ({ useConfirm: () => vi.fn(() => Promise.resolve(true)) }));

import usePurchaseInquiries from './usePurchaseInquiries';

const LAGER = { id: 'lager-1', company: 'Eigenes Lager', customer_number: 'LAGER', is_internal_warehouse: true };
const LAGERWARE = {
  id: 'sa-1', article_id: 'art-1', variant_id: 'v-1', article_name: 'Beutel',
  variant_number: '1234567', supplier_id: '', price_per_1000: 50,
};

const apiClientMit = (kundenliste) => ({
  get: vi.fn((pfad) => {
    if (pfad === '/customers/internal-warehouse') return Promise.resolve({ data: LAGER });
    if (pfad === '/customers') return Promise.resolve({ data: kundenliste });
    if (pfad === '/stock-articles') return Promise.resolve({ data: [LAGERWARE] });
    if (pfad === '/product-settings') return Promise.resolve({ data: null });
    if (pfad === '/articles/lookup') return Promise.resolve({ data: [{ id: 'art-1', name: 'Beutel', variant_count: 1 }] });
    if (pfad === '/articles/variants/v-1') {
      return Promise.resolve({ data: { article: { id: 'art-1', name: 'Beutel' }, variant: {
        id: 'v-1', article_number_7: '1234567', material: 'LDPE', width: 200,
        template_values: { stanzung: 'euroloch' } } } });
    }
    return Promise.resolve({ data: [] });
  }),
  post: vi.fn(), put: vi.fn(), delete: vi.fn(),
});

// „Nachbestellen" ohne Lieferant (seit 2026-11-24): der Lager-Kunde kommt
// gezielt über GET /customers/internal-warehouse, nicht aus der Kundenliste.
// Die liefert höchstens 2.000 Kunden, neueste zuerst – der Lager-Kunde fiel
// bei einem großen Stamm heraus, und der Knopf meldete „Kein Lager-Kunde".
describe('usePurchaseInquiries – Nachbestellen aus der Lagerware', () => {
  it('findet den Lager-Kunden, auch wenn er nicht in der Kundenliste steht', async () => {
    const apiClient = apiClientMit([{ id: 'k-1', company: 'Irgendwer' }]);
    const toast = vi.fn();
    const { result } = renderHook(() => usePurchaseInquiries({ apiClient, toast }));
    await waitFor(() => expect(result.current.showForm).toBe(true));
    expect(result.current.selectedCustomer).toBe('lager-1');
    expect(result.current.reorderStockArticle.customer_name).toBe('Eigenes Lager');
    expect(apiClient.get).toHaveBeenCalledWith('/customers/internal-warehouse');
    expect(toast).not.toHaveBeenCalledWith(expect.objectContaining({ title: 'Kein Lager-Kunde' }));
  });

  it('meldet einen Fehler, wenn der Lager-Kunde nicht zu laden ist', async () => {
    const apiClient = apiClientMit([]);
    const original = apiClient.get.getMockImplementation();
    apiClient.get.mockImplementation((pfad) => (pfad === '/customers/internal-warehouse'
      ? Promise.reject(new Error('503')) : original(pfad)));
    const toast = vi.fn();
    const { result } = renderHook(() => usePurchaseInquiries({ apiClient, toast }));
    await waitFor(() => expect(toast).toHaveBeenCalled());
    expect(result.current.showForm).toBe(false);
    expect(result.current.selectedCustomer).toBe('');
  });
});

// Kundenauswahl (seit 2026-11-24): die schlanke Liste, nicht GET /customers.
describe('usePurchaseInquiries – Kundenauswahl', () => {
  it('lädt /customers/lookup und nie die volle Kundenliste', async () => {
    const apiClient = apiClientMit([]);
    const original = apiClient.get.getMockImplementation();
    apiClient.get.mockImplementation((pfad) => (pfad === '/customers/lookup'
      ? Promise.resolve({ data: [{ id: 'k-1', name: 'Alpha GmbH', is_active: true }] }) : original(pfad)));
    const { result } = renderHook(() => usePurchaseInquiries({ apiClient, toast: vi.fn() }));
    await waitFor(() => expect(result.current.customers).toHaveLength(1));
    const pfade = apiClient.get.mock.calls.map(([pfad]) => pfad);
    expect(pfade).toContain('/customers/lookup');
    expect(pfade).not.toContain('/customers');
  });
});

// Produktauswahl (seit 2026-11-24, CLAUDE.md §5.10): die schlanke Liste statt
// `GET /articles`, beim Nachbestellen nur der eine Artikel der Lagerware.
describe('usePurchaseInquiries – Produktauswahl', () => {
  it('Nachbestellen übernimmt die Spezifikation aus GET /articles/variants/{id}', async () => {
    const apiClient = apiClientMit([]);
    const { result } = renderHook(() => usePurchaseInquiries({ apiClient, toast: vi.fn() }));
    await waitFor(() => expect(result.current.showForm).toBe(true));
    expect(result.current.positions[0]).toMatchObject({
      article_id: 'art-1', variant_id: 'v-1', variant_number: '1234567',
      material: 'LDPE', width: 200, template_values: { stanzung: 'euroloch' },
    });
    const pfade = apiClient.get.mock.calls.map(([pfad]) => pfad);
    expect(pfade).toContain('/articles/variants/v-1');
    expect(pfade).toContain('/articles/lookup');
    expect(pfade).not.toContain('/articles');
    expect(typeof result.current.mitArtikeln).toBe('function');
  });
});
