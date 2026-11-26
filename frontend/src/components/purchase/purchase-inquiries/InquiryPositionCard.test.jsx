import { render, screen, waitFor } from '@testing-library/react';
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

// Schlanke Produktauswahl (seit 2026-11-24, CLAUDE.md §5.10): die Artikel des
// gewählten Produkts werden nachgeladen; Suche über Nummer und Namen, auch
// wenn ein Artikel oder Produkt keinen Namen hat.
describe('InquiryPositionCard – Artikel des gewählten Produkts', () => {
  const karte = (props) => render(
    <InquiryPositionCard
      position={{ position_number: 1, article_id: 'a', staffed_prices: [] }}
      index={0} positionsCount={1} suppliers={[]} productSettings={{}}
      articleSearchTerms={{}} setArticleSearchTerms={vi.fn()}
      variantSearchTerms={{}} setVariantSearchTerms={vi.fn()}
      showArticleDropdown={{}} setShowArticleDropdown={vi.fn()}
      showVariantDropdown={{ 0: true }} setShowVariantDropdown={vi.fn()}
      updatePosition={vi.fn()} updatePositionFields={vi.fn()} removePosition={vi.fn()}
      selectArticle={vi.fn()} selectVariant={vi.fn()}
      customerId="k1" apiClient={{}} toast={vi.fn()} setAttachments={vi.fn()}
      {...props}
    />,
  );

  it('lädt die Artikel des gewählten Produkts und zeigt solange „wird geladen“', async () => {
    const mitArtikeln = vi.fn();
    karte({ articles: [{ id: 'a', name: 'Beutel', variant_count: 3 }], mitArtikeln, laedtArtikel: () => true });
    await waitFor(() => expect(mitArtikeln).toHaveBeenCalledWith('a'));
    expect(screen.getAllByText('Artikel werden geladen…').length).toBeGreaterThan(0);
  });

  it('stürzt ohne Artikelnamen nicht ab und findet über die Nummer', () => {
    karte({
      articles: [{ id: 'a', name: 'Beutel', variants: [
        { id: 'v1', article_number_7: '1234567', material: 'LDPE' },
        { id: 'v2', article_number_7: '7654321', name: 'groß' },
      ] }, { id: 'ohne-name' }],
      variantSearchTerms: { 0: '1234' },
      showArticleDropdown: { 0: true },
      articleSearchTerms: { 0: 'beu' },
    });
    expect(screen.getByText('1234567')).toBeInTheDocument();
    expect(screen.queryByText('groß')).not.toBeInTheDocument();
  });

  // Die Maße eines Artikels sind Millimeter. Bis 2026-11-26 stand „200x300cm“
  // in der Auswahl; ohne Länge (Meterware) steht die Breite mit Namen da.
  it('zeigt die Maße der Artikel in mm', () => {
    karte({
      articles: [{ id: 'a', name: 'Beutel', variants: [
        { id: 'v1', article_number_7: '1111111', material: 'LDPE', width: 200, length: 300 },
        { id: 'v2', article_number_7: '2222222', width: 400 },
      ] }],
    });
    expect(screen.getByText('LDPE | 200 x 300 mm')).toBeInTheDocument();
    expect(screen.getByText('Breite 400 mm')).toBeInTheDocument();
    expect(screen.queryByText(/cm/)).not.toBeInTheDocument();
  });
});
