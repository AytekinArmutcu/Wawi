import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import InquiryPositionCard from './InquiryPositionCard';

// Stillgelegte Produkte stehen in keiner Auswahl für neue Positionen
// (CLAUDE.md §5.1a, 2026-11-12) – ein schon gewähltes bleibt stehen.

vi.mock('../../shared/TemplateFieldsSection', () => ({ default: () => null }));
vi.mock('../../shared/AttachmentUploader', () => ({ default: () => null }));
vi.mock('../../shared/StaffelmengenFeld', () => ({ default: () => null }));

const PRODUKTE = [
  { id: 'a', name: 'Flachbeutel', variants: [] },
  { id: 'b', name: 'Altbeutel', is_active: false, variants: [] },
];

const zeigen = (position) => render(
  <InquiryPositionCard
    position={{ position_number: 1, article_id: '', staffed_prices: [], ...position }}
    index={0} positionsCount={1}
    articles={PRODUKTE} suppliers={[]} productSettings={{}}
    articleSearchTerms={{}} setArticleSearchTerms={vi.fn()}
    variantSearchTerms={{}} setVariantSearchTerms={vi.fn()}
    showArticleDropdown={{ 0: true }} setShowArticleDropdown={vi.fn()}
    showVariantDropdown={{}} setShowVariantDropdown={vi.fn()}
    updatePosition={vi.fn()} updatePositionFields={vi.fn()} removePosition={vi.fn()}
    selectArticle={vi.fn()} selectVariant={vi.fn()}
    customerId="k1" apiClient={{}} toast={vi.fn()} setAttachments={vi.fn()}
  />,
);

describe('InquiryPositionCard – Produktauswahl', () => {
  it('bietet ein stillgelegtes Produkt nicht an', () => {
    zeigen();
    expect(screen.getByText('Flachbeutel')).toBeInTheDocument();
    expect(screen.queryByText('Altbeutel')).not.toBeInTheDocument();
  });

  it('ein schon gewähltes stillgelegtes Produkt bleibt in der Auswahl', () => {
    zeigen({ article_id: 'b', article_name: 'Altbeutel' });
    expect(screen.getAllByText('Altbeutel').length).toBeGreaterThan(0);
  });
});
