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
