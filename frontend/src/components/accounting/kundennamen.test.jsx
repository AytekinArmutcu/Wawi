import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

vi.mock('../../hooks/useConfirm', () => ({ useConfirm: () => vi.fn(() => Promise.resolve(true)) }));
// Das Aktionsmenü (Radix) öffnet unter happy-dom nicht; hier zählt nur, was
// der Menüpunkt auslöst.
vi.mock('../ui/dropdown-menu', () => {
  const Durch = ({ children }) => <>{children}</>;
  return {
    DropdownMenu: Durch, DropdownMenuTrigger: Durch, DropdownMenuContent: Durch,
    DropdownMenuSeparator: () => null, DropdownMenuLabel: Durch,
    DropdownMenuItem: ({ children, onClick, className: _c, ...rest }) => <button type="button" onClick={onClick} {...rest}>{children}</button>,
  };
});

import AccountingPage from '../AccountingPage';
import CreditNotesTab from './CreditNotesTab';
import { DeliveryNoteSelectionModal, OrderConfirmationSelectionModal } from './modals/SourceSelectionModals';

// Kundennamen in der Buchhaltung (seit 2026-11-24): sie kommen vom Server
// (`customer_name`, `helpers/kunden.mit_kundennamen`). Vorher suchte die Seite
// sie in `GET /customers` (höchstens 2.000) und las `company_name`, das es am
// Kunden nicht gibt – ein Firmenkunde erschien als Person.
const RECHNUNG = {
  id: 'r1', invoice_number: 'AR-2026-00001', invoice_type: 'outgoing', status: 'draft',
  customer_id: 'nicht-in-der-auswahl', customer_name: 'Firma GmbH', items: [],
  invoice_date: '2026-11-01T00:00:00', due_date: '2026-12-01T00:00:00', gross_total: 119,
};

const client = (extra = {}) => ({
  get: vi.fn((pfad) => {
    const daten = {
      '/customers/lookup': [{ id: 'k-1', name: 'Alpha GmbH', is_active: true }],
      '/invoices': [RECHNUNG],
      '/customers/nicht-in-der-auswahl': { id: 'nicht-in-der-auswahl', company: 'Firma GmbH',
        first_name: 'Erika', last_name: 'Person', email_invoices: 're@firma.example.com', language: 'en' },
      ...extra,
    };
    return Promise.resolve({ data: daten[pfad] ?? (pfad === '/product-settings' ? null : []) });
  }),
  post: vi.fn(() => new Promise(() => {})),
});

describe('Buchhaltung – Kundennamen und Kundenauswahl', () => {
  it('lädt die Kundenauswahl, nicht /customers, und zeigt den Namen vom Server', async () => {
    const apiClient = client();
    render(<AccountingPage apiClient={apiClient} />);
    const zeile = await screen.findByTestId('invoice-row-r1');
    expect(within(zeile).getByText('Firma GmbH')).toBeInTheDocument();
    const pfade = apiClient.get.mock.calls.map(([pfad]) => pfad);
    expect(pfade).toContain('/customers/lookup');
    expect(pfade).not.toContain('/customers');
  });

  it('Rechnung ohne Namen zeigt „Unbekannt“ statt eines geratenen', async () => {
    render(<AccountingPage apiClient={client({ '/invoices': [{ ...RECHNUNG, customer_name: null }] })} />);
    const zeile = await screen.findByTestId('invoice-row-r1');
    expect(within(zeile).getByText('Unbekannt')).toBeInTheDocument();
  });

  it('Gutschriften zeigen customer_name vom Server', async () => {
    const apiClient = client({ '/credit-notes': [{ id: 'g1', credit_note_number: 'GS-1', customer_id: 'x',
      customer_name: 'Firma GmbH', items: [], credit_date: '2026-11-02T00:00:00', reason: 'discount' }] });
    render(<CreditNotesTab apiClient={apiClient} toast={vi.fn()} />);
    expect(await screen.findByText('Firma GmbH')).toBeInTheDocument();
    expect(apiClient.get).not.toHaveBeenCalledWith('/customers');
  });

  it('Lieferschein- und AB-Auswahl zeigen den Namen vom Beleg', () => {
    render(<DeliveryNoteSelectionModal onSelect={() => {}} onClose={() => {}}
      deliveryNotes={[{ id: 'd1', delivery_note_number: 'LS-1', customer_name: 'LS Firma', recipient_name: 'Empf' }]} />);
    expect(screen.getByText(/LS Firma/)).toBeInTheDocument();
    render(<OrderConfirmationSelectionModal onSelect={() => {}} onClose={() => {}}
      orderConfirmations={[{ id: 'o1', confirmation_number: 'AB-1', customer_name: 'AB Firma', items: [] }]} />);
    expect(screen.getByText(/AB Firma/)).toBeInTheDocument();
  });

  it('der Versand-Dialog der Rechnung lädt den Kunden der Rechnung gezielt', async () => {
    const apiClient = client();
    render(<AccountingPage apiClient={apiClient} />);
    const zeile = await screen.findByTestId('invoice-row-r1');
    await act(async () => { fireEvent.click(within(zeile).getByTestId('send-email-btn')); });
    const feld = await screen.findByTestId('email-recipient-input');
    await waitFor(() => expect(feld.value).toBe('re@firma.example.com'));
    expect(apiClient.get).toHaveBeenCalledWith('/customers/nicht-in-der-auswahl');
  });
});
