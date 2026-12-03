import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

// Kunden-Artikelnummer im Neuanlage-Formular (2026-10-20): eigene Eingabe an
// der Position, läuft bis in die AB und steht nur auf dem Lieferschein.

vi.mock('../../salesinquiry/InquiryPositionForm', () => ({ InquiryPositionForm: () => null }));
vi.mock('../QuoteItemCard', () => ({ QuoteVariantsSection: () => null }));
vi.mock('./StockArticlePicker', () => ({ default: () => null }));
vi.mock('../../../shared/ClicheCostsDisplay', () => ({ default: () => null }));
vi.mock('./useQuoteForm', () => ({ positionQuantity: () => 5000 }));

import QuotePositionForm from './QuotePositionForm';

const qf = (felder = {}) => ({
  updatePosition: vi.fn(),
  updatePositionFields: vi.fn(),
  availableStock: () => 0,
  form: { items: [{}] },
  articleSearchTerms: {}, showArticleDropdown: {}, variantSearchTerms: {}, showVariantDropdown: {},
  setArticleSearchTerms: vi.fn(), setShowArticleDropdown: vi.fn(),
  setVariantSearchTerms: vi.fn(), setShowVariantDropdown: vi.fn(),
  suppliers: [], stockArticles: [], colorCountOptions: [],
  ...felder,
});

describe('QuotePositionForm – Kunden-Artikelnummer', () => {
  it('zeigt den gespeicherten Wert und meldet Änderungen an die Position', () => {
    const formular = qf();
    render(<QuotePositionForm qf={formular} posIndex={0}
      position={{ article_id: 'p1', customer_article_number: '6025HS/00', staffed_prices: [] }} />);
    const feld = screen.getByTestId('quote-pos-customer-article-number-0');
    expect(feld).toHaveValue('6025HS/00');
    expect(feld).toHaveAttribute('maxlength', '60');
    fireEvent.change(feld, { target: { value: 'KD-4711' } });
    expect(formular.updatePosition).toHaveBeenCalledWith(0, 'customer_article_number', 'KD-4711');
  });

  it('sagt, dass ein leeres Feld die gemerkte Nummer bekommt (2026-11-11)', () => {
    render(<QuotePositionForm qf={qf()} posIndex={0}
      position={{ article_id: 'p1', staffed_prices: [] }} />);
    const hinweis = screen.getByTestId('quote-pos-customer-article-number-hint-0');
    expect(hinweis).toHaveTextContent(
      'Leer lassen: die zuletzt für diesen Kunden und Artikel verwendete Nummer wird eingesetzt.');
    expect(hinweis).toHaveClass('text-xs', 'text-gray-500');
  });

  it('steht auch bei Lagerware zur Verfügung', () => {
    render(<QuotePositionForm qf={qf()} posIndex={1}
      position={{ article_id: 'p1', is_stock_item: true, staffed_prices: [] }} />);
    expect(screen.getByLabelText('Kunden-Artikelnummer')).toHaveValue('');
  });
});
