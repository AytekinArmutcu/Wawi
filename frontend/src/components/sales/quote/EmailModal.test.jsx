import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import EmailModal from './EmailModal';

// Versand-Dialog von Angebot und AB (seit 2026-11-24): der Kunde des Belegs
// wird gezielt geladen (Adresse und Sprache), die übrigen kommen aus der
// schlanken Auswahl, und erst die Wahl eines anderen lädt dessen vollen Satz.
const AUSWAHL = [
  { id: 'k-1', name: 'Eigen GmbH', customer_number: 'K-1', has_email: true, is_active: true },
  { id: 'k-2', name: 'Andere AG', customer_number: 'K-2', has_email: true, is_active: true },
  { id: 'k-3', name: 'Ohne Adresse KG', customer_number: 'K-3', has_email: false, is_active: true },
  { id: 'k-4', name: 'Gesperrt OHG', customer_number: 'K-4', has_email: true, is_active: false },
];
const VOLL = {
  'k-1': { id: 'k-1', company: 'Eigen GmbH', email_order_confirmation: 'ab@eigen.example.com', language: 'en' },
  'k-2': { id: 'k-2', company: 'Andere AG', contacts: [{ email: '' }, { email: 'einkauf@andere.example.com' }], language: 'tr' },
};

const client = () => ({
  get: vi.fn((pfad) => {
    if (pfad === '/customers/lookup') return Promise.resolve({ data: AUSWAHL });
    const id = pfad.startsWith('/customers/') ? pfad.split('/')[2] : null;
    if (id) return VOLL[id] ? Promise.resolve({ data: VOLL[id] }) : Promise.reject({ response: { status: 404 } });
    return Promise.resolve({ data: [] });
  }),
  post: vi.fn(() => new Promise(() => {})),
});

const oeffnen = (apiClient, toast = vi.fn()) => render(
  <EmailModal show onClose={() => {}} quote={{ id: 'q1', customer_id: 'k-1', quote_number: 'ANG-1' }}
    quoteId="q1" apiClient={apiClient} toast={toast} onDataRefresh={() => {}} />,
);

describe('Angebots-EmailModal – Kunden', () => {
  it('belegt Adresse und Sprache aus dem gezielt geladenen Kunden vor', async () => {
    const apiClient = client();
    oeffnen(apiClient);
    expect(await screen.findByText('ab@eigen.example.com')).toBeInTheDocument();
    expect(screen.getByTestId('email-language-select').value).toBe('en');
    const pfade = apiClient.get.mock.calls.map(([pfad]) => pfad);
    expect(pfade).toContain('/customers/k-1');
    expect(pfade).toContain('/customers/lookup');
    expect(pfade).not.toContain('/customers');
  });

  it('bietet nur aktive Kunden mit Adresse an, ohne Adressen in der Liste', async () => {
    oeffnen(client());
    const optionen = () => within(screen.getByTestId('customer-select')).getAllByRole('option');
    await waitFor(() => expect(optionen()).toHaveLength(3));
    const texte = optionen().map((o) => o.textContent);
    expect(texte).toEqual(['-- Kunde wählen --', 'Eigen GmbH (K-1)', 'Andere AG (K-2)']);
  });

  it('lädt erst bei der Wahl eines anderen Kunden dessen Adressen', async () => {
    const apiClient = client();
    oeffnen(apiClient);
    await screen.findByText('ab@eigen.example.com');
    expect(apiClient.get).not.toHaveBeenCalledWith('/customers/k-2');
    fireEvent.change(screen.getByTestId('customer-select'), { target: { value: 'k-2' } });
    expect(await screen.findByText('einkauf@andere.example.com')).toBeInTheDocument();
    expect(apiClient.get).toHaveBeenCalledWith('/customers/k-2');
    expect(screen.getByTestId('email-language-select').value).toBe('tr');
  });

  it('meldet, wenn der Kunde des Belegs nicht zu laden ist', async () => {
    const apiClient = client();
    const toast = vi.fn();
    render(<EmailModal show onClose={() => {}} quote={{ id: 'q1', customer_id: 'weg' }} quoteId="q1"
      apiClient={apiClient} toast={toast} onDataRefresh={() => {}} />);
    await waitFor(() => expect(toast).toHaveBeenCalledWith(expect.objectContaining({ title: 'Laden fehlgeschlagen' })));
    expect(screen.getByText('Keine Empfänger ausgewählt')).toBeInTheDocument();
  });
});
