import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import StaffelmengenFeld from './StaffelmengenFeld';

// Gemeinsames Feld aus Verkaufs- und Einkaufsanfrage (seit 2026-10-13):
// Eingabe in Tausend, gespeichert in Stück, die erste Zeile ist die Menge.

describe('StaffelmengenFeld', () => {
  it('ohne Staffeln: Hinweis, kein Eingabefeld', () => {
    render(<StaffelmengenFeld staffedPrices={[]} onChange={() => {}} testId="feld" />);
    expect(screen.getByTestId('feld')).toHaveTextContent('Staffelmengen');
    expect(screen.getByText('Keine Staffelmengen')).toBeInTheDocument();
    expect(screen.queryByRole('spinbutton')).toBeNull();
  });

  it('erste Zeile heißt „Menge:", die weiteren sind durchgezählt', () => {
    render(<StaffelmengenFeld staffedPrices={[{ quantity: 10000 }, { quantity: 25000 }]} onChange={() => {}} />);
    expect(screen.getByText('Menge:')).toBeInTheDocument();
    expect(screen.getByText('2.')).toBeInTheDocument();
  });

  it('zeigt Stück in Tausend an', () => {
    render(<StaffelmengenFeld staffedPrices={[{ quantity: 12500 }]} onChange={() => {}} />);
    expect(screen.getByRole('spinbutton')).toHaveValue(12.5);
  });

  it('Eingabe in Tausend wird als Stück gemeldet', () => {
    const onChange = vi.fn();
    render(<StaffelmengenFeld staffedPrices={[{ quantity: '' }, { quantity: 5000 }]} onChange={onChange} />);
    fireEvent.change(screen.getAllByRole('spinbutton')[0], { target: { value: '12.5' } });
    expect(onChange).toHaveBeenCalledWith([{ quantity: 12500 }, { quantity: 5000 }]);
  });

  it('leere Eingabe ergibt eine leere Zeile, keine 0', () => {
    const onChange = vi.fn();
    render(<StaffelmengenFeld staffedPrices={[{ quantity: 10000 }]} onChange={onChange} />);
    fireEvent.change(screen.getByRole('spinbutton'), { target: { value: '' } });
    expect(onChange).toHaveBeenCalledWith([{ quantity: '' }]);
  });

  it('„Staffel" hängt eine leere Zeile an', () => {
    const onChange = vi.fn();
    render(<StaffelmengenFeld staffedPrices={[{ quantity: 10000 }]} onChange={onChange} />);
    fireEvent.click(screen.getByRole('button', { name: /Staffel$/ }));
    expect(onChange).toHaveBeenCalledWith([{ quantity: 10000 }, { quantity: '' }]);
  });

  it('auch ohne Liste (undefined) lässt sich eine Zeile anlegen', () => {
    const onChange = vi.fn();
    render(<StaffelmengenFeld onChange={onChange} />);
    fireEvent.click(screen.getByRole('button', { name: /Staffel$/ }));
    expect(onChange).toHaveBeenCalledWith([{ quantity: '' }]);
  });

  it('entfernt genau die angeklickte Zeile', () => {
    const onChange = vi.fn();
    render(<StaffelmengenFeld staffedPrices={[{ quantity: 1000 }, { quantity: 2000 }, { quantity: 3000 }]} onChange={onChange} />);
    fireEvent.click(screen.getByRole('button', { name: 'Staffel 2 entfernen' }));
    expect(onChange).toHaveBeenCalledWith([{ quantity: 1000 }, { quantity: 3000 }]);
  });
});
