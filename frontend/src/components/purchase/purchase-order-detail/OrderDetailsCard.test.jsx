import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

// `total_amount` der Bestellung ist der Nettobetrag (CLAUDE.md §5.5g). MwSt
// und Gesamtbetrag rechnet der Server beim Lesen wie auf dem Bestell-PDF
// (`net_total`, `tax_rate`, `tax_total`, `gross_total`, `tax_exempt`).

import OrderDetailsCard from './OrderDetailsCard';

const BESTELLUNG = {
  status: 'draft', created_at: '2026-10-21T10:00:00', total_amount: 420,
  net_total: 420, tax_rate: 19, tax_total: 79.8, gross_total: 499.8, tax_exempt: false,
};

const zeigen = (props) => render(
  <OrderDetailsCard order={BESTELLUNG} editing={false} editForm={BESTELLUNG} setEditForm={() => {}} {...props} />,
);

describe('OrderDetailsCard – Summen', () => {
  it('nennt den gespeicherten Betrag Nettobetrag und zeigt MwSt und Gesamtbetrag vom Server', () => {
    zeigen();
    expect(screen.getByText('Nettobetrag')).toBeInTheDocument();
    expect(screen.getByTestId('order-net-total')).toHaveTextContent('420,00 €');
    expect(screen.getByText('MwSt. (19 %)')).toBeInTheDocument();
    expect(screen.getByTestId('order-tax-total')).toHaveTextContent('79,80 €');
    expect(screen.getByTestId('order-gross-total')).toHaveTextContent('499,80 €');
  });

  it('steuerfreier Lieferant: 0 % mit Hinweis', () => {
    zeigen({ order: { ...BESTELLUNG, tax_rate: 0, tax_total: 0, gross_total: 420, tax_exempt: true } });
    expect(screen.getByText('MwSt. (0 %) – steuerfrei')).toBeInTheDocument();
    expect(screen.getByTestId('order-tax-total')).toHaveTextContent('0,00 €');
    expect(screen.getByTestId('order-gross-total')).toHaveTextContent('420,00 €');
  });

  it('beim Bearbeiten nur der laufende Nettobetrag', () => {
    zeigen({ editing: true, editForm: { ...BESTELLUNG, total_amount: 500 } });
    expect(screen.getByTestId('order-net-total')).toHaveTextContent('500,00 €');
    expect(screen.queryByTestId('order-tax-total')).toBeNull();
    expect(screen.queryByTestId('order-gross-total')).toBeNull();
  });

  it('ohne Summen vom Server (alte Antwort) bleibt der Nettobetrag', () => {
    const { net_total: _n, gross_total: _g, tax_total: _t, ...alt } = BESTELLUNG;
    zeigen({ order: alt });
    expect(screen.getByTestId('order-net-total')).toHaveTextContent('420,00 €');
    expect(screen.queryByText('Gesamtbetrag')).toBeNull();
  });
});
