import React, { useState } from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import DeliveryDetailsCard from './DeliveryDetailsCard';

// Versanddatum und Liefertermin der Bestellung (CLAUDE.md §5.5f): der Server
// rechnet sie aus der Lieferzeit, die Karte schlägt beim Ändern des
// Versanddatums den Liefertermin vor, solange er automatisch ist.

const BESTELLUNG = {
  shipping_date: '2026-11-23T00:00:00',
  delivery_date: '2026-12-04T00:00:00',
  shipping_date_auto: true,
  delivery_date_auto: true,
};

const Bearbeiten = ({ order, editing = true }) => {
  const [form, setForm] = useState(order);
  return <DeliveryDetailsCard order={order} editing={editing} editForm={form} setEditForm={setForm} />;
};

const versand = () => screen.getByTestId('shipping-date-input');
const lieferung = () => screen.getByTestId('delivery-date-input');

describe('DeliveryDetailsCard', () => {
  it('schlägt zum neuen Versanddatum den Liefertermin vor', () => {
    render(<Bearbeiten order={BESTELLUNG} />);
    fireEvent.change(versand(), { target: { value: '2026-12-07' } });
    expect(lieferung()).toHaveValue('2026-12-18');
    expect(screen.getByTestId('shipping-date-source')).toHaveTextContent('von Hand gesetzt');
    expect(screen.getByTestId('delivery-date-source'))
      .toHaveTextContent('automatisch aus der Lieferzeit berechnet');
  });

  it('lässt einen in dieser Bearbeitung gesetzten Liefertermin stehen', () => {
    render(<Bearbeiten order={BESTELLUNG} />);
    fireEvent.change(lieferung(), { target: { value: '2026-12-09' } });
    fireEvent.change(versand(), { target: { value: '2026-12-07' } });
    expect(lieferung()).toHaveValue('2026-12-09');
    expect(screen.getByTestId('delivery-date-source')).toHaveTextContent('von Hand gesetzt');
  });

  it('schlägt nichts vor, wenn der Liefertermin schon von Hand gesetzt ist', () => {
    render(<Bearbeiten order={{ ...BESTELLUNG, delivery_date_auto: false }} />);
    fireEvent.change(versand(), { target: { value: '2026-12-07' } });
    expect(lieferung()).toHaveValue('2026-12-04');
  });

  it('zeigt in der Ansicht, woher die Termine stammen', () => {
    render(<Bearbeiten order={{ ...BESTELLUNG, shipping_date_auto: false }} editing={false} />);
    expect(screen.getByTestId('shipping-date-source')).toHaveTextContent('von Hand gesetzt');
    expect(screen.getByTestId('delivery-date-source'))
      .toHaveTextContent('automatisch aus der Lieferzeit berechnet');
  });

  it('ohne Termin kein Hinweis; Altbestand ohne Kennzeichen gilt als von Hand', () => {
    const { unmount } = render(
      <Bearbeiten order={{ shipping_date_auto: true, delivery_date_auto: true }} editing={false} />,
    );
    expect(screen.queryByTestId('shipping-date-source')).toBeNull();
    expect(screen.queryByTestId('delivery-date-source')).toBeNull();
    unmount();
    render(<Bearbeiten order={{ shipping_date: '2026-11-23T00:00:00' }} editing={false} />);
    expect(screen.getByTestId('shipping-date-source')).toHaveTextContent('von Hand gesetzt');
  });
});
