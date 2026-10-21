import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

// Notiz für den Lieferanten je Bestellposition (2026-10-21): steht auf dem
// Bestell-PDF unter der Spezifikation (CLAUDE.md §5.5g). Im Bearbeiten-Modus
// eine Eingabe, sonst nur angezeigt, wenn gesetzt.

vi.mock('../../shared/ProductSpecDisplay', () => ({ default: () => null }));
vi.mock('../../shared/TemplateValuesDisplay', () => ({ default: () => null }));
vi.mock('../../shared/DynamicFormRenderer', () => ({ default: () => null }));
vi.mock('../../shared/ClicheCostsDisplay', () => ({ default: () => null }));
vi.mock('../../shared/AttachmentUploader', () => ({ default: () => null }));

import OrderItemCard from './OrderItemCard';

const POSITION = {
  id: 'p1', position_number: 1, article_id: 'a1', article_name: 'Faltenbeutel',
  quantity: 50000, purchase_price_per_1000: 13.7, total_price: 685,
};

const zeigen = (props) => render(
  <OrderItemCard index={0} suppliers={[]} productSettings={{}} resolveProperty={(_, v) => v}
    updateItem={vi.fn()} openDecorateModal={vi.fn()} order={{ customer_id: 'k1' }}
    toast={vi.fn()} {...props} />,
);

describe('OrderItemCard – Notiz für den Lieferanten', () => {
  it('zeigt sie an, wenn sie gesetzt ist', () => {
    zeigen({ item: { ...POSITION, notes: 'Fakat baskıda\ndeğişiklik olacak' }, editing: false });
    expect(screen.getByTestId('order-item-notes-view-0'))
      .toHaveTextContent('Fakat baskıda değişiklik olacak');
  });

  it('blendet sie ohne Wert und außerhalb der Bearbeitung aus', () => {
    zeigen({ item: POSITION, editing: false });
    expect(screen.queryByTestId('order-item-notes-view-0')).toBeNull();
    expect(screen.queryByTestId('order-item-notes-0')).toBeNull();
  });

  it('nimmt sie im Bearbeiten-Modus auf', () => {
    const updateItem = vi.fn();
    zeigen({ item: POSITION, editItem: { ...POSITION, notes: 'alt' }, editing: true, updateItem });
    const feld = screen.getByLabelText('Notiz für den Lieferanten');
    expect(feld).toHaveValue('alt');
    expect(feld).toHaveAttribute('maxLength', '2000');
    fireEvent.change(feld, { target: { value: 'Kartons mit Trennwänden' } });
    expect(updateItem).toHaveBeenCalledWith(0, 'notes', 'Kartons mit Trennwänden');
  });
});
