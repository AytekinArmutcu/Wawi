import { useState } from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import CreditNoteModal from './CreditNoteModal';
import { gutschriftPosition } from './gutschriftPositionen';

// Gutschrift-Dialog: die beiden Liefermengen je Position (CLAUDE.md §5.6d).

const FELDER = ['article_id', 'article_name', 'article_number', 'quantity', 'price_per_1000',
  'total_price', 'tax_rate', 'customer_article_number'];

const rechnung = {
  id: 'r-1', invoice_number: 'AR-2026-00007',
  items: [
    { id: 'rp-1', article_name: 'Headerbeutel', quantity: 10000, price_per_1000: 100, total_price: 1000, tax_rate: 19 },
    { id: 'rp-2', article_name: 'Flachbeutel', quantity: 5000, price_per_1000: 80, total_price: 400, tax_rate: 19 },
  ],
};

/** Der Dialog haelt keinen eigenen Zustand - der Test spielt den Elternteil. */
const Rahmen = ({ onSubmit = vi.fn(), beobachter = () => {} }) => {
  const [daten, setDaten] = useState({
    original_invoice_id: rechnung.id, reason: 'return', settlement_type: 'verrechnung',
    reason_description: '', notes: '',
    items: rechnung.items.map((item) => gutschriftPosition(item, FELDER)),
  });
  beobachter(daten);
  return (
    <CreditNoteModal selectedInvoice={rechnung} creditNoteData={daten} setCreditNoteData={setDaten}
      onSubmit={onSubmit} onClose={() => {}} />
  );
};

describe('CreditNoteModal – Liefermengen', () => {
  it('belegt „Liefermenge laut Rechnung" aus der Rechnungsposition vor, die tatsächliche bleibt leer', () => {
    render(<Rahmen />);
    expect(screen.getByTestId('credit-item-invoiced-qty-0')).toHaveValue(10000);
    expect(screen.getByTestId('credit-item-actual-qty-0')).toHaveValue(null);
    expect(screen.getByTestId('credit-item-qty-0')).toHaveValue(10000);
    expect(screen.getAllByText('Liefermenge laut Rechnung', { exact: false })).toHaveLength(2);
  });

  it('schlägt die Differenz als Menge vor und rechnet den Betrag neu', () => {
    let stand;
    render(<Rahmen beobachter={(d) => { stand = d; }} />);
    fireEvent.change(screen.getByTestId('credit-item-actual-qty-0'), { target: { value: '9800' } });
    expect(screen.getByTestId('credit-item-qty-0')).toHaveValue(200);
    expect(stand.items[0].total_price).toBe(20);
    expect(stand.items[0].actual_quantity).toBe('9800');
    // die zweite Position bleibt unberuehrt
    expect(screen.getByTestId('credit-item-qty-1')).toHaveValue(5000);
  });

  it('lässt die vorgeschlagene Menge änderbar', () => {
    let stand;
    render(<Rahmen beobachter={(d) => { stand = d; }} />);
    fireEvent.change(screen.getByTestId('credit-item-actual-qty-0'), { target: { value: '9800' } });
    fireEvent.change(screen.getByTestId('credit-item-qty-0'), { target: { value: '150' } });
    expect(screen.getByTestId('credit-item-qty-0')).toHaveValue(150);
    expect(stand.items[0].total_price).toBe(15);
    expect(stand.items[0].actual_quantity).toBe('9800');
  });

  it('schlägt ohne beide Mengen nichts vor - der Dialog bleibt wie bisher', () => {
    render(<Rahmen />);
    fireEvent.change(screen.getByTestId('credit-item-invoiced-qty-0'), { target: { value: '' } });
    fireEvent.change(screen.getByTestId('credit-item-actual-qty-0'), { target: { value: '9000' } });
    expect(screen.getByTestId('credit-item-qty-0')).toHaveValue(10000);
    fireEvent.change(screen.getByTestId('credit-item-qty-0'), { target: { value: '300' } });
    expect(screen.getByTestId('credit-item-qty-0')).toHaveValue(300);
  });

  it('begrenzt den Vorschlag auf die Menge der Rechnungsposition, auch nach dem Entfernen einer Zeile', () => {
    render(<Rahmen />);
    fireEvent.click(screen.getByTestId('credit-item-remove-0'));
    // jetzt steht die Flachbeutel-Position (5.000) an erster Stelle
    fireEvent.change(screen.getByTestId('credit-item-invoiced-qty-0'), { target: { value: '9000' } });
    fireEvent.change(screen.getByTestId('credit-item-actual-qty-0'), { target: { value: '1000' } });
    expect(screen.getByTestId('credit-item-qty-0')).toHaveValue(5000);
  });
});
