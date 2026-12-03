import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

// Notiz für den Lieferanten je Bestellposition (2026-10-21): steht auf dem
// Bestell-PDF unter der Spezifikation (CLAUDE.md §5.5g). Im Bearbeiten-Modus
// eine Eingabe, sonst nur angezeigt, wenn gesetzt.

vi.mock('../../shared/ProductSpecDisplay', () => ({ default: () => null }));
vi.mock('../../shared/TemplateValuesDisplay', () => ({ default: () => null }));
vi.mock('../../shared/DynamicFormRenderer', () => ({ default: () => null }));
// Im Bearbeiten-Modus ein schlichtes Eingabefeld wie das echte (data-testid
// `cliche-costs-item-<index>`), sonst nichts.
vi.mock('../../shared/ClicheCostsDisplay', () => ({
  default: ({ editing, item, onChange, testId }) => (editing ? (
    <input
      data-testid={`cliche-costs-${testId}`}
      value={item?.cliche_costs ?? ''}
      onChange={(e) => onChange(e.target.value === '' ? null : (parseFloat(e.target.value) || 0))}
    />
  ) : null),
}));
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

// Klischee EK prüfen (2026-11-11, CLAUDE.md §5.4): das Angebot berechnet dem
// Kunden Klischee, der Einkauf ist nicht bekannt.
describe('OrderItemCard – Klischee EK prüfen', () => {
  const OFFEN = { ...POSITION, cliche_costs: null, cliche_ek_pruefen: true };

  it('zeigt den Hinweis in der Anzeige', () => {
    zeigen({ item: OFFEN, editing: false });
    expect(screen.getByTestId('cliche-ek-pruefen-0')).toHaveTextContent(
      'Klischee EK prüfen: Im Angebot sind Klischeekosten berechnet, der Einkaufsbetrag des '
      + 'Lieferanten ist nicht bekannt. Bitte hier eintragen (0, wenn keine anfallen).');
  });

  it('blendet ihn ohne Kennzeichen aus', () => {
    zeigen({ item: { ...POSITION, cliche_ek_pruefen: false }, editing: false });
    expect(screen.queryByTestId('cliche-ek-pruefen-0')).toBeNull();
    zeigen({ item: POSITION, editing: false });
    expect(screen.queryByTestId('cliche-ek-pruefen-0')).toBeNull();
  });

  it('zeigt ihn beim Bearbeiten samt leerem Klischeefeld und gibt die Änderung weiter', () => {
    const updateItem = vi.fn();
    zeigen({ item: OFFEN, editItem: OFFEN, editing: true, updateItem });
    expect(screen.getByTestId('cliche-ek-pruefen-0')).toBeInTheDocument();
    const feld = screen.getByTestId('cliche-costs-item-0');
    expect(feld).toHaveValue('');
    fireEvent.change(feld, { target: { value: '0' } });
    expect(updateItem).toHaveBeenCalledWith(0, 'cliche_costs', 0);
  });

  it('richtet sich beim Bearbeiten nach der bearbeiteten Position', () => {
    // `updateItem` der Seite setzt das Kennzeichen beim Ändern zurück
    // (`utils/klischeeEk.klischeeGeprueft`); danach ist der Hinweis weg.
    zeigen({ item: OFFEN, editItem: { ...OFFEN, cliche_costs: 0, cliche_ek_pruefen: false },
      editing: true });
    expect(screen.queryByTestId('cliche-ek-pruefen-0')).toBeNull();
  });
});

// Spezifikation gesperrt (2026-11-12, CLAUDE.md §5.5c, §5.5d): an Lagerware
// und an einer Position mit Ware sind Material, Maße, Druck und Template-Werte
// beim Bearbeiten nur lesbar; Menge, Preis, Klischee, Lieferzeit und Notiz
// bleiben änderbar. Der Server lehnt eine Änderung ohnehin mit 409 ab.
describe('OrderItemCard – Spezifikation gesperrt', () => {
  const bearbeiten = (position) => zeigen({ item: position, editItem: position, editing: true });
  const specFelder = ['item-material-0', 'item-thickness-0', 'item-width-0', 'item-length-0',
    'item-print-sides-0', 'item-color-count-0'];
  const bleibtAenderbar = () => {
    // Das Gewicht gehört nicht zum Artikel und bleibt auch bei gesperrter
    // Spezifikation änderbar.
    ['item-quantity-0', 'item-price-per-1000-0', 'item-delivery-min-0', 'cliche-costs-item-0',
      'order-item-notes-0', 'item-weight-0'].forEach((id) => expect(screen.getByTestId(id)).toBeInTheDocument());
  };

  it('eine normale Position bleibt bearbeitbar, ohne Hinweis', () => {
    bearbeiten(POSITION);
    specFelder.forEach((id) => expect(screen.getByTestId(id)).toBeInTheDocument());
    expect(screen.queryByTestId('spez-gesperrt-0')).toBeNull();
    expect(screen.queryByTestId('spez-lagerware-0')).toBeNull();
  });

  it.each([
    ['is_stock_item', { is_stock_item: true }],
    ['is_stock_shortfall', { is_stock_shortfall: true }],
  ])('Lagerware (%s): nur lesbar, mit Hinweis', (_, kennzeichen) => {
    bearbeiten({ ...POSITION, ...kennzeichen });
    specFelder.forEach((id) => expect(screen.queryByTestId(id)).toBeNull());
    expect(screen.getByTestId('spez-lagerware-0'))
      .toHaveTextContent('Lagerware: Spezifikation wird am Artikel gepflegt.');
    expect(screen.queryByTestId('spez-gesperrt-0')).toBeNull();
    bleibtAenderbar();
  });

  it.each([
    ['received_quantity', { received_quantity: 5000 }],
    ['sent_to_logistics', { sent_to_logistics: true }],
    ['delivered_quantity', { delivered_quantity: 100 }],
    ['deliveries', { deliveries: [{ id: 'l1', quantity: 100 }] }],
    ['sample_quantity', { sample_quantity: 10 }],
  ])('Position mit Ware (%s): nur lesbar, mit Hinweis', (_, ware) => {
    bearbeiten({ ...POSITION, ...ware });
    specFelder.forEach((id) => expect(screen.queryByTestId(id)).toBeNull());
    expect(screen.getByTestId('spez-gesperrt-0'))
      .toHaveTextContent('Spezifikation gesperrt: zu dieser Position ist bereits Ware erfasst.');
    bleibtAenderbar();
  });

  it('leere Lieferungen und Nullmengen sind keine Ware', () => {
    bearbeiten({ ...POSITION, deliveries: [], received_quantity: 0, sample_quantity: '',
      delivered_quantity: null, sent_to_logistics: false });
    expect(screen.queryByTestId('spez-gesperrt-0')).toBeNull();
    expect(screen.getByTestId('item-width-0')).toBeInTheDocument();
  });

  it('außerhalb der Bearbeitung kein Hinweis', () => {
    zeigen({ item: { ...POSITION, received_quantity: 5000, is_stock_item: true }, editing: false });
    expect(screen.queryByTestId('spez-gesperrt-0')).toBeNull();
    expect(screen.queryByTestId('spez-lagerware-0')).toBeNull();
  });
});
