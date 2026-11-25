import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

vi.mock('../../hooks/useConfirm', () => ({ useConfirm: () => vi.fn(() => Promise.resolve(true)) }));

import PurchaseInquiryDetailPage from './PurchaseInquiryDetailPage';
import PurchaseOrderDetailPage from './PurchaseOrderDetailPage';

// Detailseiten von Einkaufsanfrage und Bestellung: interne Notizen anzeigen,
// bearbeiten und speichern (seit 2026-11-25, CLAUDE.md §5.1d). Die Bestellung
// schickte `internal_notes` vorher gar nicht mit, das Feld speicherte nie.

const antworten = (feste) => ({
  get: vi.fn((pfad) => Promise.resolve({
    data: pfad in feste ? feste[pfad] : (pfad === '/product-settings' || pfad.startsWith('/customers/') ? null : []),
  })),
  post: vi.fn(() => Promise.resolve({ data: {} })),
  put: vi.fn((pfad, rumpf) => Promise.resolve({ data: { ...feste[pfad], ...rumpf } })),
  delete: vi.fn(),
});

const zeigen = (pfad, muster, element) => render(
  <MemoryRouter initialEntries={[pfad]}>
    <Routes><Route path={muster} element={element} /></Routes>
  </MemoryRouter>,
);

describe('PurchaseInquiryDetailPage – interne Notizen', () => {
  const ANFRAGE = {
    id: 'pi-1', inquiry_number: 'EA-2026-00001', customer_id: 'k-1', customer_name: 'Alpha GmbH',
    items: [], notes: 'an Lieferanten', internal_notes: 'Aus Verkaufsanfrage VA-1: nur für uns',
    status: 'pending',
  };

  it('zeigt sie, lässt sie bearbeiten und speichert sie mit', async () => {
    const apiClient = antworten({ '/purchase-inquiries/pi-1': ANFRAGE });
    zeigen('/purchase/inquiries/pi-1', '/purchase/inquiries/:inquiryId',
      <PurchaseInquiryDetailPage apiClient={apiClient} />);

    expect(await screen.findByText('Aus Verkaufsanfrage VA-1: nur für uns')).toBeInTheDocument();
    expect(screen.getByText('Notizen (gehen an Lieferant und Angebot)')).toBeInTheDocument();
    expect(screen.getByText('Nur intern – steht in keiner Mail und auf keinem Beleg.')).toBeInTheDocument();

    fireEvent.click(screen.getByTestId('edit-btn'));
    const feld = await screen.findByTestId('internal-notes-textarea');
    expect(feld).toHaveValue('Aus Verkaufsanfrage VA-1: nur für uns');
    fireEvent.change(feld, { target: { value: 'geändert' } });
    fireEvent.click(screen.getByTestId('save-btn'));

    await waitFor(() => expect(apiClient.put).toHaveBeenCalled());
    const [pfad, rumpf] = apiClient.put.mock.calls[0];
    expect(pfad).toBe('/purchase-inquiries/pi-1');
    expect(rumpf).toMatchObject({ notes: 'an Lieferanten', internal_notes: 'geändert' });
  });
});

describe('PurchaseOrderDetailPage – interne Notizen', () => {
  const BESTELLUNG = {
    id: 'po-1', order_number: 'BEST-2026-00001', status: 'ordered', items: [],
    customer_name: 'Alpha GmbH', supplier_name: 'Folien AG',
    notes: 'an den Lieferanten',
    internal_notes: '[25.11.2026] Verschoben von KW 46/2026 nach KW 48/2026 - Maschine',
  };

  it('zeigt den KW-Vermerk intern und schickt internal_notes beim Speichern mit', async () => {
    const apiClient = antworten({ '/purchase-orders/po-1': BESTELLUNG });
    zeigen('/purchase/orders/po-1', '/purchase/orders/:orderId',
      <PurchaseOrderDetailPage apiClient={apiClient} />);

    expect(await screen.findByText(/Verschoben von KW 46\/2026 nach KW 48\/2026/)).toBeInTheDocument();

    fireEvent.click(screen.getByText('Bearbeiten'));
    const feld = await screen.findByTestId('internal-notes-textarea');
    fireEvent.change(feld, { target: { value: 'intern geändert' } });
    fireEvent.click(screen.getByText('Speichern'));

    await waitFor(() => expect(apiClient.put).toHaveBeenCalled());
    const [pfad, rumpf] = apiClient.put.mock.calls[0];
    expect(pfad).toBe('/purchase-orders/po-1');
    expect(rumpf).toMatchObject({ notes: 'an den Lieferanten', internal_notes: 'intern geändert' });
  });
});
