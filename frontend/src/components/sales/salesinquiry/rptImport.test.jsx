import { act, renderHook, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

vi.mock('../../../hooks/useConfirm', () => ({ useConfirm: () => vi.fn(() => Promise.resolve(true)) }));

import useSalesInquiries from './useSalesInquiries';
import { rptPreisAusBestellung } from './InquiryFormHelpers';

// Bestellimport in die Verkaufsanfrage (seit 2026-11-25): der Preis der
// RPT-Angabe ist nur der Einkaufspreis der alten Bestellung. `price_per_1000`
// ist an einer Bestellung der Verkaufspreis – er ging vorher ohne EK als
// „letzter Preis“ an den Lieferanten (CLAUDE.md §5.5g).

const VK = 987.65;
const EK = 123.45;

const BESTELLUNG = {
  id: 'po-1', order_number: 'BEST-2025-00042', customer_id: 'k-1', created_at: '2025-03-04T10:00:00Z',
  items: [
    { id: 'i1', article_id: 'a', article_name: 'Mit EK', quantity: 20000, width: 100, length: 200,
      purchase_price_per_1000: EK, price_per_1000: VK, supplier_id: 's1', supplier_name: 'Folien AG' },
    { id: 'i2', article_id: 'b', article_name: 'Ohne EK', quantity: 30000, width: 300, length: 400,
      purchase_price_per_1000: null, price_per_1000: VK, supplier_id: 's1', supplier_name: 'Folien AG' },
  ],
};

const client = () => ({
  get: vi.fn((pfad) => {
    if (pfad === '/purchase-orders/po-1') return Promise.resolve({ data: BESTELLUNG });
    if (pfad === '/customers/lookup') return Promise.resolve({ data: [{ id: 'k-1', company: 'Alpha GmbH', is_active: true }] });
    return Promise.resolve({ data: [] });
  }),
  post: vi.fn(() => Promise.resolve({ data: { id: 'va-neu', inquiry_number: 'VA-1' } })),
  put: vi.fn(),
});

describe('rptPreisAusBestellung', () => {
  it('nimmt nur den Einkaufspreis', () => {
    expect(rptPreisAusBestellung({ purchase_price_per_1000: EK, price_per_1000: VK })).toBe(EK);
    expect(rptPreisAusBestellung({ purchase_price_per_1000: null, price_per_1000: VK })).toBe('');
    expect(rptPreisAusBestellung({ purchase_price_per_1000: 0, price_per_1000: VK })).toBe('');
    expect(rptPreisAusBestellung({ purchase_price_per_1000: '45.5' })).toBe(45.5);
    expect(rptPreisAusBestellung(undefined)).toBe('');
  });
});

describe('useSalesInquiries – Bestellimport', () => {
  it('RPT-Preis = EK; ohne EK leer, Nummer, Datum und Menge bleiben; kein VK im Rumpf', async () => {
    const apiClient = client();
    const { result } = renderHook(() => useSalesInquiries({ apiClient, toast: vi.fn() }), { wrapper: MemoryRouter });
    await waitFor(() => expect(result.current.customers).toHaveLength(1));
    act(() => result.current.selectCustomer({ id: 'k-1', company: 'Alpha GmbH' }));
    await act(() => result.current.selectPurchaseOrderForImport({ id: 'po-1', order_number: 'BEST-2025-00042' }));
    await act(() => result.current.importSelectedPoItems());

    const rpt = result.current.positions.map((p) => p.rpt_infos[0]);
    expect(rpt[0]).toMatchObject({ order_number: 'BEST-2025-00042', date: '2025-03-04', quantity: 20000, price_per_1000: EK });
    expect(rpt[1]).toMatchObject({ order_number: 'BEST-2025-00042', date: '2025-03-04', quantity: 30000, price_per_1000: '' });

    await act(() => result.current.handleSubmit({ preventDefault: () => {} }));
    const rumpf = apiClient.post.mock.calls.find(([pfad]) => pfad === '/sales-inquiries')[1];
    const preise = rumpf.items.flatMap((i) => i.rpt_infos.map((r) => r.price_per_1000));
    expect(preise).toEqual([EK, 0]);
    expect(JSON.stringify(rumpf.items.map((i) => i.rpt_infos))).not.toContain(String(VK));
  });
});
