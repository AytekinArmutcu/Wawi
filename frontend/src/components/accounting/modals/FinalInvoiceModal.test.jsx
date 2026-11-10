import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// Schlussrechnungs-Dialog (CLAUDE.md §5.6a): die Summen kommen vom Server
// (`final-invoice-preview`), die Positionen gehen mit ihrer `id` zurück.

vi.mock('../../../utils/apiClient', () => ({ default: { post: vi.fn() } }));

import apiClient from '../../../utils/apiClient';
import FinalInvoiceModal, { VORSCHAU_VERZOEGERUNG } from './FinalInvoiceModal';

const VORKASSE = {
  id: 'vk-1', invoice_number: 'AR-2026-00042', vorkasse_amount: 1047.2,
  items: [
    { id: 'p-1', article_name: 'Headerbeutel', article_number: '1234567', quantity: 10000,
      price_per_1000: 50, total_price: 500, tax_rate: 19, cliche_costs: 50, width: 100 },
    { id: 'p-2', article_name: 'Flachbeutel', quantity: 5000, price_per_1000: 40,
      total_price: 200, tax_rate: 0 },
  ],
};

const vorschau = (ueber = {}) => ({
  net_total: 890, tax_total: 157.2, gross_total: 1047.2, goods_total: 700,
  cliche_total: 150, transport_costs: 40, vorkasse_amount: 1047.2, difference: 0,
  difference_label: 'Ausgeglichen', ...ueber,
});

const antwort = (daten) => Promise.resolve({ data: daten });

/** Ein Promise, das der Test selbst erfüllt - fuer die Reihenfolge der Antworten. */
const offen = () => {
  let erfuellen;
  const versprechen = new Promise((resolve) => { erfuellen = resolve; });
  return { versprechen, erfuellen: (daten) => erfuellen({ data: daten }) };
};

const warte = async () => {
  await act(async () => { vi.advanceTimersByTime(VORSCHAU_VERZOEGERUNG + 10); });
};

beforeEach(() => {
  vi.useFakeTimers();
  apiClient.post.mockReset();
});
afterEach(() => { vi.useRealTimers(); });

describe('FinalInvoiceModal', () => {
  it('ruft die Vorschau beim Öffnen und zeigt die Zahlen des Servers', async () => {
    apiClient.post.mockReturnValue(antwort(vorschau()));
    render(<FinalInvoiceModal invoice={VORKASSE} onConfirm={vi.fn()} onClose={vi.fn()} />);
    // vor der Antwort: Platzhalter statt eigener Rechnung
    expect(screen.getByTestId('final-invoice-gross')).toHaveTextContent('…');
    await warte();

    expect(apiClient.post).toHaveBeenCalledTimes(1);
    const [pfad, rumpf] = apiClient.post.mock.calls[0];
    expect(pfad).toBe('/invoices/vk-1/final-invoice-preview');
    expect(rumpf.final_items.map((i) => i.id)).toEqual(['p-1', 'p-2']);

    expect(screen.getByTestId('final-invoice-goods')).toHaveTextContent('700.00 EUR');
    expect(screen.getByTestId('final-invoice-cliche')).toHaveTextContent('150.00 EUR');
    expect(screen.getByTestId('final-invoice-freight')).toHaveTextContent('40.00 EUR');
    expect(screen.getByTestId('final-invoice-tax')).toHaveTextContent('157.20 EUR');
    expect(screen.getByTestId('final-invoice-gross')).toHaveTextContent('1047.20 EUR');
    expect(screen.getByText('Rechnungsbetrag brutto:')).toBeInTheDocument();
    expect(screen.getByTestId('final-invoice-difference')).toHaveTextContent('Ausgeglichen:');
  });

  it('zeigt Klischee- und Frachtzeile nur bei einem Betrag über 0', async () => {
    apiClient.post.mockReturnValue(antwort(vorschau({ cliche_total: 0, transport_costs: null })));
    render(<FinalInvoiceModal invoice={VORKASSE} onConfirm={vi.fn()} onClose={vi.fn()} />);
    await warte();
    expect(screen.getByTestId('final-invoice-gross')).toHaveTextContent('1047.20 EUR');
    expect(screen.queryByTestId('final-invoice-cliche')).toBeNull();
    expect(screen.queryByTestId('final-invoice-freight')).toBeNull();
  });

  it('rechnet nach einer Änderung entprellt neu und schickt die id beim Bestätigen mit', async () => {
    apiClient.post.mockReturnValue(antwort(vorschau()));
    const onConfirm = vi.fn();
    render(<FinalInvoiceModal invoice={VORKASSE} onConfirm={onConfirm} onClose={vi.fn()} />);
    await warte();

    apiClient.post.mockReturnValue(antwort(vorschau({ gross_total: 1106.7, difference: 59.5,
                                                      difference_label: 'Nachzahlung' })));
    fireEvent.change(screen.getByTestId('final-item-qty-0'), { target: { value: '11' } });
    fireEvent.change(screen.getByTestId('final-item-qty-0'), { target: { value: '11000' } });
    await warte();
    // zwei Tastendrücke, eine Anfrage
    expect(apiClient.post).toHaveBeenCalledTimes(2);
    expect(apiClient.post.mock.calls[1][1].final_items[0]).toMatchObject({ id: 'p-1', quantity: 11000 });
    expect(screen.getByTestId('final-invoice-difference')).toHaveTextContent('Nachzahlung:');
    expect(screen.getByTestId('final-invoice-difference')).toHaveTextContent('59.50 EUR');

    fireEvent.click(screen.getByTestId('final-invoice-confirm'));
    const [positionen] = onConfirm.mock.calls[0];
    expect(positionen.map((p) => p.id)).toEqual(['p-1', 'p-2']);
    expect(positionen[0].quantity).toBe(11000);
    expect(positionen[0].total_price).toBe(550);
    // ein Satz 0 bleibt 0 (früher wurde daraus 19)
    expect(positionen[1].tax_rate).toBe(0);
  });

  it('verwirft eine veraltete Antwort', async () => {
    const erste = offen();
    const zweite = offen();
    apiClient.post.mockReturnValueOnce(erste.versprechen).mockReturnValueOnce(zweite.versprechen);
    render(<FinalInvoiceModal invoice={VORKASSE} onConfirm={vi.fn()} onClose={vi.fn()} />);
    await warte();
    fireEvent.change(screen.getByTestId('final-item-price-1'), { target: { value: '44' } });
    await warte();
    expect(apiClient.post).toHaveBeenCalledTimes(2);

    // die neuere Antwort kommt zuerst, die ältere danach - die ältere zählt nicht
    await act(async () => { zweite.erfuellen(vorschau({ gross_total: 1071, difference: 23.8 })); });
    await act(async () => { erste.erfuellen(vorschau({ gross_total: 999, difference: -48.2 })); });
    expect(screen.getByTestId('final-invoice-gross')).toHaveTextContent('1071.00 EUR');
    expect(screen.getByTestId('final-invoice-difference')).toHaveTextContent('Nachzahlung:');
  });

  it('meldet einen Fehler im Summenblock und lässt den Knopf benutzbar', async () => {
    apiClient.post.mockReturnValue(Promise.reject({ response: { status: 500, data: {} } }));
    const onConfirm = vi.fn();
    render(<FinalInvoiceModal invoice={VORKASSE} onConfirm={onConfirm} onClose={vi.fn()} />);
    await warte();
    expect(screen.getByTestId('final-invoice-preview-error'))
      .toHaveTextContent('Die Summen konnten nicht berechnet werden.');
    const knopf = screen.getByTestId('final-invoice-confirm');
    expect(knopf).not.toBeDisabled();
    fireEvent.click(knopf);
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });

  it('zeigt die Meldung des Servers, etwa bei einer abgelehnten Menge', async () => {
    apiClient.post.mockReturnValue(Promise.reject({
      response: { status: 409, data: { detail: 'Zur Vorkasse gibt es bereits die Schlussrechnung AR-2026-00043.' } },
    }));
    render(<FinalInvoiceModal invoice={VORKASSE} onConfirm={vi.fn()} onClose={vi.fn()} />);
    await warte();
    expect(screen.getByTestId('final-invoice-preview-error')).toHaveTextContent('AR-2026-00043');
  });
});
