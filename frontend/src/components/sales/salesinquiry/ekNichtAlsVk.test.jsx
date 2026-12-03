import React from 'react';
import { act, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

// Der Preis der letzten Bestellung wird nie zum Verkaufspreis (seit
// 2026-11-25, CLAUDE.md §5.5g/§5.1b). Bis dahin spiegelte das Formular den
// Preis der ersten RPT-Angabe in `price_per_1000` der Position, der
// Bestellimport setzte ihn auf EK oder VK der alten Bestellung, und der
// Vorab-Dialog „Angebot erstellen“ belegte sein Pflichtfeld damit vor.

vi.mock('../../../hooks/useConfirm', () => ({ useConfirm: () => vi.fn(() => Promise.resolve(true)) }));
vi.mock('../../../hooks/use-toast', () => ({ useToast: () => ({ toast: vi.fn() }) }));

import useSalesInquiries from './useSalesInquiries';
import QuotePreCheckModal from './QuotePreCheckModal';
import SalesInquiryItemCard from './SalesInquiryItemCard';
import SalesInquiryDetailPage from '../SalesInquiryDetailPage';
import { letzterEinkauf, letzterEinkaufText } from './letzterEinkauf';
import { bearbeitungsPositionen } from '../../purchase/inquiry/bearbeitungsPositionen';

const EK = 123.45;
const VK = 987.65;

const RPT = { order_number: 'BEST-2025-00042', date: '2025-03-04', quantity: 20000, price_per_1000: EK,
  supplier_id: 's1', supplier_name: 'Folien AG' };

const BESTELLUNG = {
  id: 'po-1', order_number: 'BEST-2025-00042', customer_id: 'k-1', created_at: '2025-03-04T10:00:00Z',
  items: [{ id: 'i1', article_id: 'a', article_name: 'Beutel', quantity: 20000, width: 100, length: 200,
    purchase_price_per_1000: EK, price_per_1000: VK, supplier_id: 's1', supplier_name: 'Folien AG' }],
};

const hookClient = (anfrage) => ({
  get: vi.fn((pfad) => {
    if (pfad === '/purchase-orders/po-1') return Promise.resolve({ data: BESTELLUNG });
    if (pfad === '/customers/lookup') return Promise.resolve({ data: [{ id: 'k-1', company: 'Alpha GmbH', is_active: true }] });
    if (pfad === '/sales-inquiries/va-1') return Promise.resolve({ data: anfrage });
    return Promise.resolve({ data: [] });
  }),
  post: vi.fn(() => Promise.resolve({ data: { id: 'va-neu', inquiry_number: 'VA-1' } })),
  put: vi.fn(() => Promise.resolve({ data: {} })),
});

const hook = async (anfrage, url = '/') => {
  const apiClient = hookClient(anfrage);
  const wrapper = ({ children }) => <MemoryRouter initialEntries={[url]}>{children}</MemoryRouter>;
  const toast = vi.fn();
  const r = renderHook(() => useSalesInquiries({ apiClient, toast }), { wrapper });
  await waitFor(() => expect(r.result.current.customers).toHaveLength(1));
  return { apiClient, toast, result: r.result };
};

describe('Verkaufsanfrage-Formular: der RPT-Preis bleibt in der RPT-Angabe', () => {
  it('Bestellimport: kein Positionspreis, im Rumpf 0 – die Angabe trägt den EK', async () => {
    const { apiClient, result } = await hook();
    act(() => result.current.selectCustomer({ id: 'k-1', company: 'Alpha GmbH' }));
    await act(() => result.current.selectPurchaseOrderForImport({ id: 'po-1', order_number: 'BEST-2025-00042' }));
    await act(() => result.current.importSelectedPoItems());
    const [pos] = result.current.positions;
    expect(pos.price_per_1000).toBe('');
    expect(pos.rpt_infos[0].price_per_1000).toBe(EK);

    await act(() => result.current.handleSubmit({ preventDefault: () => {} }));
    const rumpf = apiClient.post.mock.calls.find(([pfad]) => pfad === '/sales-inquiries')[1];
    expect(rumpf.items[0].price_per_1000).toBe(0);
    expect(rumpf.items[0].rpt_infos[0].price_per_1000).toBe(EK);
  });

  it('updateRptInfo: der Preis der ersten Angabe wird nicht zum Positionspreis', async () => {
    const { result } = await hook();
    act(() => result.current.addRptInfo(0));
    act(() => result.current.updateRptInfo(0, 0, 'price_per_1000', '123.45'));
    act(() => result.current.updateRptInfo(0, 0, 'order_number', 'BEST-7'));
    const [pos] = result.current.positions;
    expect(pos.rpt_infos[0].price_per_1000).toBe('123.45');
    expect(pos.price_per_1000).toBe('');
    expect(pos.order_number).toBe('BEST-7'); // die übrigen Spiegel bleiben
  });

  it('Bearbeiten: ein alter Spiegel des RPT-Preises fällt weg, ein echter VK bleibt; Speichern nimmt nur ihn', async () => {
    const anfrage = { id: 'va-1', inquiry_number: 'VA-1', customer_id: 'k-1', items: [
      { position_number: 1, article_id: 'a', article_name: 'Beutel', quantity: 10000, price_per_1000: EK, rpt_infos: [RPT], staffed_prices: [{ quantity: 10000 }] },
      { position_number: 2, article_id: 'b', article_name: 'Tüte', quantity: 5000, price_per_1000: 150, rpt_infos: [RPT], staffed_prices: [{ quantity: 5000 }] },
    ] };
    // Bearbeiten öffnet die Liste mit `?edit=<id>`.
    const { apiClient, result } = await hook(anfrage, '/sales/inquiries?edit=va-1');
    await waitFor(() => expect(result.current.positions).toHaveLength(2));
    expect(result.current.positions.map((p) => p.price_per_1000)).toEqual(['', 150]);

    await act(() => result.current.handleSubmit({ preventDefault: () => {} }));
    const rumpf = apiClient.put.mock.calls.find(([pfad]) => pfad === '/sales-inquiries/va-1')[1];
    expect(rumpf.items.map((i) => i.price_per_1000)).toEqual([0, 150]);
    expect(rumpf.items.map((i) => i.rpt_infos[0].price_per_1000)).toEqual([EK, EK]);
  });
});

describe('letzterEinkauf', () => {
  it('die jüngste Angabe mit Preis; ohne Preis keine', () => {
    const pos = { rpt_infos: [
      { order_number: 'BEST-1', date: '2024-01-10', price_per_1000: 100 },
      { order_number: 'BEST-2', date: '2025-03-04T00:00:00', price_per_1000: EK },
      { order_number: 'BEST-3', date: '2026-01-01', price_per_1000: 0 },
    ] };
    expect(letzterEinkauf(pos).order_number).toBe('BEST-2');
    expect(letzterEinkaufText(pos)).toBe('Letzter Einkaufspreis: 123,45 €/1000 (BEST-2, 04.03.2025)');
    expect(letzterEinkaufText({ rpt_infos: [{ price_per_1000: 0 }] })).toBe('');
    expect(letzterEinkaufText({})).toBe('');
    expect(letzterEinkaufText({ rpt_infos: [{ price_per_1000: 1234.5 }] })).toBe('Letzter Einkaufspreis: 1.234,50 €/1000');
  });

  it('Altformat: die Angabe stand direkt an der Position', () => {
    expect(letzterEinkaufText({ order_number: 'BEST-9', date: '2024-05-06', price_per_1000: EK }))
      .toBe('Letzter Einkaufspreis: 123,45 €/1000 (BEST-9, 06.05.2024)');
  });
});

describe('QuotePreCheckModal', () => {
  const item = (extra = {}) => ({ index: 0, position_number: 1, article_name: 'Beutel', quantity: 10000,
    price_per_1000: '', missing: ['Preis/1000'],
    letzter_ek: 'Letzter Einkaufspreis: 123,45 €/1000 (BEST-2025-00042, 04.03.2025)', ...extra });

  it('Preisfeld leer, Hinweis daneben, leer nicht absendbar', () => {
    const update = vi.fn();
    render(<QuotePreCheckModal quotePreItems={[item()]} updateQuotePreItem={update} onConfirm={vi.fn()} onClose={vi.fn()} />);
    expect(screen.getByTestId('quote-pre-price-0').value).toBe('');
    expect(screen.getByTestId('precheck-letzter-ek-0').textContent)
      .toBe('Letzter Einkaufspreis: 123,45 €/1000 (BEST-2025-00042, 04.03.2025)');
    expect(screen.getByTestId('confirm-create-quote-btn').disabled).toBe(true);
    fireEvent.change(screen.getByTestId('quote-pre-price-0'), { target: { value: '150' } });
    expect(update).toHaveBeenCalledWith(0, 'price_per_1000', 150);
  });

  it('ohne RPT-Angabe kein Hinweis; mit Preis absendbar', () => {
    render(<QuotePreCheckModal quotePreItems={[item({ letzter_ek: '', price_per_1000: 150, missing: [] })]}
      updateQuotePreItem={vi.fn()} onConfirm={vi.fn()} onClose={vi.fn()} />);
    expect(screen.queryByTestId('precheck-letzter-ek-0')).toBeNull();
    expect(screen.getByTestId('confirm-create-quote-btn').disabled).toBe(false);
  });
});

describe('Detailseite: Angebot aus der Anfrage', () => {
  const ANFRAGE = { id: 'va-1', inquiry_number: 'VA-2026-00001', customer_id: 'k-1', customer_name: 'Alpha GmbH',
    status: 'pending', items: [{ position_number: 1, article_id: 'a', article_name: 'Beutel', quantity: 10000,
      price_per_1000: EK, order_number: 'BEST-2025-00042', rpt_infos: [RPT] }] };

  const detailClient = () => ({
    get: vi.fn((pfad) => {
      if (pfad === '/sales-inquiries/va-1') return Promise.resolve({ data: ANFRAGE });
      if (pfad.startsWith('/check-conversions/')) return Promise.resolve({ data: { has_conversions: false, existing: [] } });
      return Promise.resolve({ data: pfad === '/product-settings' ? null : [] });
    }),
    put: vi.fn(() => Promise.resolve({ data: {} })),
    post: vi.fn(() => Promise.resolve({ data: { quote_id: 'q-1', quote_number: 'ANG-1' } })),
    delete: vi.fn(),
  });

  it('Dialog leer mit Hinweis; der eingegebene VK geht ausdrücklich in den Rumpf', async () => {
    const apiClient = detailClient();
    render(
      <MemoryRouter initialEntries={['/sales/inquiries/va-1']}>
        <Routes>
          <Route path="/sales/inquiries/:inquiryId" element={<SalesInquiryDetailPage apiClient={apiClient} />} />
          <Route path="/sales/quotes/:id" element={<div>Angebot</div>} />
        </Routes>
      </MemoryRouter>,
    );
    fireEvent.click(await screen.findByTestId('forward-btn'));
    fireEvent.click(screen.getByTestId('forward-to-quote-btn'));
    const feld = await screen.findByTestId('quote-pre-price-0');
    expect(feld.value).toBe('');
    expect(screen.getByTestId('precheck-letzter-ek-0').textContent).toContain('123,45 €/1000 (BEST-2025-00042, 04.03.2025)');
    expect(screen.getByTestId('confirm-create-quote-btn').disabled).toBe(true);

    fireEvent.change(feld, { target: { value: '150' } });
    fireEvent.click(screen.getByTestId('confirm-create-quote-btn'));
    await waitFor(() => expect(apiClient.post).toHaveBeenCalledWith(
      '/sales-inquiries/va-1/convert-to-quote', { items: [{ position_number: 1, price_per_1000: 150 }] }));
    expect(apiClient.put.mock.calls[0][1].items[0].price_per_1000).toBe(150);
  });
});

describe('Beschriftung', () => {
  it('Detailseite: „Letzter Einkaufspreis/1000“ mit Hinweis auf den Lieferanten', () => {
    render(<SalesInquiryItemCard item={{ position_number: 1, rpt_infos: [RPT] }} index={0}
      resolveProperty={(v) => v} apiClient={{ get: vi.fn(() => Promise.resolve({ data: [] })) }} />);
    expect(screen.getByText('Letzter Einkaufspreis/1000')).toBeTruthy();
    expect(screen.getByText(/geht an den Lieferanten, nicht ins Angebot/)).toBeTruthy();
    expect(screen.queryByText('Preis/1000')).toBeNull();
  });

  it('Altformat ohne Angaben: ebenso', () => {
    render(<SalesInquiryItemCard item={{ position_number: 1, order_number: 'BEST-1', price_per_1000: EK }} index={0}
      resolveProperty={(v) => v} apiClient={{ get: vi.fn(() => Promise.resolve({ data: [] })) }} />);
    expect(screen.getByText('Letzter Einkaufspreis/1000')).toBeTruthy();
    expect(screen.queryByText('Preis/1000 Stück')).toBeNull();
  });
});

describe('Einkaufsanfrage: der RPT-Preis der Verkaufsanfrage ist kein VK', () => {
  it('alter Spiegel fällt weg, ein VK der Einkaufsanfrage gilt; ein RPT-Preis dort auch nicht', () => {
    const si = { position_number: 1, price_per_1000: EK, rpt_infos: [RPT] };
    const [a] = bearbeitungsPositionen({ items: [{ position_number: 1, sales_price_per_1000: 140 }] }, { items: [si] });
    expect(a.price_per_1000).toBe(140);
    const [b] = bearbeitungsPositionen({ items: [{ position_number: 1, sales_price_per_1000: EK }] }, { items: [si] });
    expect(b.price_per_1000).toBe(0);
    const [c] = bearbeitungsPositionen({ items: [{ position_number: 1, sales_price_per_1000: 0 }] },
      { items: [{ ...si, price_per_1000: 150 }] });
    expect(c.price_per_1000).toBe(150);
  });
});
