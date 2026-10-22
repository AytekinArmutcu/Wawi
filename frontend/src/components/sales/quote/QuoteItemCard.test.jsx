import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

// Kunden-Artikelnummer an der Angebots- und AB-Position (2026-10-20): im
// Bearbeiten-Modus eine Eingabe, sonst nur angezeigt, wenn gesetzt.

vi.mock('../../shared/ProductSpecDisplay', () => ({ default: () => null }));
vi.mock('../../shared/AlternativesDisplay', () => ({ default: () => null }));
vi.mock('../../shared/TemplateValuesDisplay', () => ({ default: () => null }));
vi.mock('../../shared/DynamicFormRenderer', () => ({ default: () => null }));
vi.mock('../../shared/ClicheCostsDisplay', () => ({ default: () => null }));
vi.mock('../../shared/AttachmentUploader', () => ({ default: () => null }));

import QuoteItemCard from './QuoteItemCard';

const POSITION = {
  id: 'i1', position_number: 1, article_id: 'p1', article_name: 'Flachbeutel',
  quantity: 10000, price_per_1000: 50, staffed_prices: [], variants: [],
};

const zeigen = (props) => render(
  <QuoteItemCard index={0} quote={{ status: 'draft' }} productSettings={{}}
    resolveProperty={(_, v) => v} onUpdateItem={vi.fn()} onRemovePosition={vi.fn()}
    onOpenDecorate={vi.fn()} onLoadData={vi.fn()} editForm={{ items: [POSITION] }}
    setEditForm={vi.fn()} suppliers={[]} hidePriceCategories {...props} />,
);

describe('QuoteItemCard – Kunden-Artikelnummer', () => {
  it('zeigt sie an, wenn sie gesetzt ist', () => {
    zeigen({ item: { ...POSITION, customer_article_number: '6025HS/00' }, editing: false });
    expect(screen.getByTestId('quote-item-customer-article-number-view-0')).toHaveTextContent('6025HS/00');
  });

  it('blendet sie ohne Wert und außerhalb der Bearbeitung aus', () => {
    zeigen({ item: POSITION, editing: false });
    expect(screen.queryByTestId('quote-item-customer-article-number-view-0')).toBeNull();
    expect(screen.queryByTestId('quote-item-customer-article-number-0')).toBeNull();
  });

  it('nimmt sie im Bearbeiten-Modus auf', () => {
    const onUpdateItem = vi.fn();
    zeigen({ item: POSITION, editItem: { ...POSITION, customer_article_number: 'alt' },
      editing: true, onUpdateItem });
    const feld = screen.getByTestId('quote-item-customer-article-number-0');
    expect(feld).toHaveValue('alt');
    fireEvent.change(feld, { target: { value: 'KD-4711' } });
    expect(onUpdateItem).toHaveBeenCalledWith(0, 'customer_article_number', 'KD-4711');
  });
});

// Notiz für den Lieferanten (2026-10-21, CLAUDE.md §5.5g): nur auf der
// Angebotsseite (`lieferantenNotiz`), nicht auf der AB, die dieselbe Karte nutzt.
describe('QuoteItemCard – Notiz für den Lieferanten', () => {
  it('zeigt sie auf der Angebotsseite an, wenn sie gesetzt ist', () => {
    zeigen({ item: { ...POSITION, notes: 'Druckposition beachten' }, editing: false, lieferantenNotiz: true });
    expect(screen.getByTestId('quote-item-notes-view-0')).toHaveTextContent('Druckposition beachten');
  });

  it('bleibt ohne den Schalter verborgen (AB-Detailseite)', () => {
    zeigen({ item: { ...POSITION, notes: 'Druckposition beachten' }, editItem: POSITION, editing: true });
    expect(screen.queryByTestId('quote-item-notes-view-0')).toBeNull();
    expect(screen.queryByTestId('quote-item-notes-0')).toBeNull();
  });

  it('nimmt sie im Bearbeiten-Modus auf', () => {
    const onUpdateItem = vi.fn();
    zeigen({ item: POSITION, editItem: { ...POSITION, notes: 'alt' }, editing: true,
      onUpdateItem, lieferantenNotiz: true });
    const feld = screen.getByLabelText('Notiz für den Lieferanten');
    expect(feld).toHaveValue('alt');
    fireEvent.change(feld, { target: { value: 'Kartons mit Trennwänden' } });
    expect(onUpdateItem).toHaveBeenCalledWith(0, 'notes', 'Kartons mit Trennwänden');
  });
});

// Hinweis auf der Angebotsseite (`pdfHinweis`, CLAUDE.md §5.5i): Stückzahlen
// ohne VK stehen im Angebots-PDF mit einem Strich.
describe('QuoteItemCard – Hinweis auf Staffeln ohne VK', () => {
  const mitStaffeln = { ...POSITION, staffed_prices: [{ quantity: 10000 }, { quantity: 30000 }] };

  it('nennt die Staffel ohne Preis', () => {
    zeigen({ item: mitStaffeln, editing: false, pdfHinweis: true });
    expect(screen.getByTestId('quote-pdf-ohne-preis-0'))
      .toHaveTextContent('Staffel 30.000 Stk ohne VK – erscheint im PDF mit Strich');
  });

  it('nennt bei Materialzeilen das Material', () => {
    const item = { ...POSITION, material: 'hdpe', material_thickness: 78, variants: [
      { material: 'hdpe', material_thickness: 78, quantity: 10000, selected_vk_per_1000: 24 },
      { material: 'hdpe', material_thickness: 78, quantity: 20000 },
    ] };
    zeigen({ item, editing: false, pdfHinweis: true, resolveProperty: (wert) => wert.toUpperCase() });
    expect(screen.getByTestId('quote-pdf-ohne-preis-0'))
      .toHaveTextContent('Staffel 20.000 Stk (HDPE 78 µ) ohne VK');
  });

  it('folgt beim Bearbeiten dem Formular', () => {
    zeigen({ item: mitStaffeln, editItem: { ...mitStaffeln, staffed_prices: [{ quantity: 10000 }] },
      editing: true, pdfHinweis: true });
    expect(screen.queryByTestId('quote-pdf-ohne-preis-0')).toBeNull();
  });

  it('fehlt ohne den Schalter (AB-Detailseite)', () => {
    zeigen({ item: mitStaffeln, editing: false });
    expect(screen.queryByTestId('quote-pdf-ohne-preis-0')).toBeNull();
  });

  it('fehlt, wenn jede Stückzahl einen Preis hat', () => {
    zeigen({ item: POSITION, editing: false, pdfHinweis: true });
    expect(screen.queryByTestId('quote-pdf-ohne-preis-0')).toBeNull();
  });
});
