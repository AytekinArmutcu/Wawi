import { act, renderHook, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

// Nachbestellen aus dem Lagerbestand (seit 2026-11-24, CLAUDE.md §5.10): die
// Spezifikation kommt aus dem einen Artikel (`GET /articles/variants/{id}`),
// nicht mehr aus dem ganzen Produkt samt aller Artikel.

const { api } = vi.hoisted(() => ({ api: { get: vi.fn(), post: vi.fn(), delete: vi.fn() } }));
vi.mock('../../../utils/apiClient', () => ({ default: api }));
vi.mock('../../../hooks/useConfirm', () => ({ useConfirm: () => vi.fn(() => Promise.resolve(true)) }));

import useStockData from './useStockData';

const GRUPPE = {
  article_id: 'a', article_name: 'Beutel', variant_id: 'v1', variant_number: '1234567',
  stock_article: { id: 'sa-1', supplier_id: 's-1', price_per_1000: 80, purchase_price_per_1000: 40 },
};

beforeEach(() => {
  api.get.mockReset();
  api.post.mockReset();
  api.get.mockImplementation((pfad) => {
    if (pfad === '/internal-warehouse-stock') {
      return Promise.resolve({ data: { warehouse_customer: { id: 'lager' }, items: [], planned: [], totals: {} } });
    }
    if (pfad === '/articles/variants/v1') {
      return Promise.resolve({ data: { article: { id: 'a' }, variant: {
        id: 'v1', material: 'LDPE', width: 200, template_values: { stanzung: 'euroloch' } } } });
    }
    return Promise.reject({ response: { status: 404 } });
  });
  api.post.mockResolvedValue({ data: { order_number: 'BEST-1' } });
});

describe('useStockData – Nachbestellen', () => {
  it('lädt nur den einen Artikel und übernimmt seine Spezifikation', async () => {
    const { result } = renderHook(() => useStockData({ toast: vi.fn() }));
    await waitFor(() => expect(result.current.loading).toBe(false));
    await act(() => result.current.reorder(GRUPPE, { quantity: 5000, week: 10, year: 2027 }));
    const pfade = api.get.mock.calls.map(([p]) => p);
    expect(pfade).toContain('/articles/variants/v1');
    expect(pfade).not.toContain('/articles/a');
    const [pfad, rumpf] = api.post.mock.calls[0];
    expect(pfad).toBe('/purchase-orders/quick-create');
    expect(rumpf.items[0]).toMatchObject({
      variant_id: 'v1', material: 'LDPE', width: 200, template_values: { stanzung: 'euroloch' }, quantity: 5000,
    });
  });

  it('ein gelöschter Artikel: Bestellung ohne Spezifikation', async () => {
    const { result } = renderHook(() => useStockData({ toast: vi.fn() }));
    await waitFor(() => expect(result.current.loading).toBe(false));
    await act(() => result.current.reorder({ ...GRUPPE, variant_id: 'weg' }, { quantity: 1, week: 1, year: 2027 }));
    expect(api.post.mock.calls[0][1].items[0].material).toBeUndefined();
  });
});
