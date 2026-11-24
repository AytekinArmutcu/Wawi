import { render, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

// Keine Seite außer der Produktliste lädt `GET /articles` samt aller Artikel
// (seit 2026-11-24, CLAUDE.md §5.10). Je umgestellter Seite: sie fragt die
// schlanke Auswahl `/articles/lookup` – oder gar keine Produkte, wo sie nie
// gelesen wurden – und nie `/articles`. Der Quelltext-Sucher dazu steht in
// `backend/tests/test_keine_volle_produktliste.py`.

// Ein **stabiles** `toast` wie im echten Hook: die Angebotsseite hängt einen
// Effekt daran, mit einem neuen Objekt je Rendern liefe er ohne Ende.
const { TOAST } = vi.hoisted(() => ({ TOAST: { toast: () => {} } }));
vi.mock('../hooks/use-toast', () => ({ useToast: () => TOAST, toast: TOAST.toast }));
vi.mock('../hooks/useConfirm', () => ({ useConfirm: () => vi.fn(() => Promise.resolve(true)) }));

import AccountingPage from './AccountingPage';
import BusinessRulesPage from './settings/BusinessRulesPage';
import ProductTemplatesPage from './settings/ProductTemplatesPage';
import PurchaseOrderDetailPage from './purchase/PurchaseOrderDetailPage';
import PurchaseInquiryDetailPage from './purchase/PurchaseInquiryDetailPage';
import OrderConfirmationDetailPage from './sales/OrderConfirmationDetailPage';
import SalesQuoteDetailPage from './sales/SalesQuoteDetailPage';

const BELEG = {
  id: 'x1', status: 'draft', customer_id: 'k1', customer_name: 'Alpha', items: [],
  quote_number: 'ANG-1', confirmation_number: 'AB-1', order_number: 'BEST-1', inquiry_number: 'EA-1',
  sales_quote_id: 'q1',
};

const client = () => ({
  get: vi.fn((pfad) => {
    if (pfad === '/articles/lookup') return Promise.resolve({ data: [{ id: 'a', name: 'Beutel', has_material: true }] });
    if (/^\/(sales-quotes|order-confirmations|purchase-orders|purchase-inquiries)\/x1$/.test(pfad)) {
      return Promise.resolve({ data: BELEG });
    }
    return Promise.resolve({ data: [] });
  }),
  post: vi.fn(() => Promise.resolve({ data: {} })),
  put: vi.fn(() => Promise.resolve({ data: {} })),
  delete: vi.fn(() => Promise.resolve({ data: {} })),
});

const seiten = [
  ['Buchhaltung', AccountingPage, '/accounting', '/accounting', false],
  ['Geschäftsregeln', BusinessRulesPage, '/settings/business-rules', '/settings/business-rules', true],
  ['Produkt-Templates', ProductTemplatesPage, '/settings/product-templates', '/settings/product-templates', true],
  ['Bestellung', PurchaseOrderDetailPage, '/purchase/orders/:orderId', '/purchase/orders/x1', false],
  ['Einkaufsanfrage', PurchaseInquiryDetailPage, '/purchase/inquiries/:inquiryId', '/purchase/inquiries/x1', true],
  ['Auftragsbestätigung', OrderConfirmationDetailPage, '/sales/order-confirmations/:confirmationId',
    '/sales/order-confirmations/x1', true],
  ['Angebot', SalesQuoteDetailPage, '/sales/quotes/:quoteId', '/sales/quotes/x1', true],
];

describe('Seiten laden nicht mehr alle Produkte samt Artikeln', () => {
  it.each(seiten)('%s', async (_name, Seite, muster, pfad, mitAuswahl) => {
    const apiClient = client();
    render(
      <MemoryRouter initialEntries={[pfad]}>
        <Routes><Route path={muster} element={<Seite apiClient={apiClient} />} /></Routes>
      </MemoryRouter>,
    );
    await waitFor(() => expect(apiClient.get.mock.calls.length).toBeGreaterThan(1));
    // Alles, was die Seite beim Laden anstößt, abwarten.
    await new Promise((r) => { setTimeout(r, 50); });
    const pfade = apiClient.get.mock.calls.map(([p]) => p);
    expect(pfade).not.toContain('/articles');
    if (mitAuswahl) expect(pfade).toContain('/articles/lookup');
  });
});
