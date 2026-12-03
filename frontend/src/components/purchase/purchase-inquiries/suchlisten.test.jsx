import { useState } from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import InquiryPositionCard from './InquiryPositionCard';

// Höchstens eine Suchliste offen, über alle Positionen der Einkaufsanfrage
// (memory/prd/2026-12.md, „Suchlisten der Anfrage: nur eine offen“).

vi.mock('../../shared/TemplateFieldsSection', () => ({ default: () => null }));
vi.mock('../../shared/AttachmentUploader', () => ({ default: () => null }));
vi.mock('../../shared/StaffelmengenFeld', () => ({ default: () => null }));

const PRODUKTE = [{ id: 'a', name: 'Flachbeutel', variants: [{ id: 'v1', article_number_7: '1234567' }] }];

function Formular({ positionen, selectArticle = vi.fn() }) {
  const [articleSearchTerms, setArticleSearchTerms] = useState({});
  const [variantSearchTerms, setVariantSearchTerms] = useState({});
  const [showArticleDropdown, setShowArticleDropdown] = useState({});
  const [showVariantDropdown, setShowVariantDropdown] = useState({});
  return positionen.map((position, index) => (
    <div key={index} data-testid={`pos-${index}`}>
      <InquiryPositionCard
        position={{ position_number: index + 1, article_id: '', staffed_prices: [], ...position }}
        index={index} positionsCount={positionen.length}
        articles={PRODUKTE} suppliers={[]} productSettings={{}}
        articleSearchTerms={articleSearchTerms} setArticleSearchTerms={setArticleSearchTerms}
        variantSearchTerms={variantSearchTerms} setVariantSearchTerms={setVariantSearchTerms}
        showArticleDropdown={showArticleDropdown} setShowArticleDropdown={setShowArticleDropdown}
        showVariantDropdown={showVariantDropdown} setShowVariantDropdown={setShowVariantDropdown}
        updatePosition={vi.fn()} updatePositionFields={vi.fn()} removePosition={vi.fn()}
        selectArticle={selectArticle} selectVariant={vi.fn()}
        customerId="k1" apiClient={{}} toast={vi.fn()} setAttachments={vi.fn()}
      />
    </div>
  ));
}

const produktFeld = (i) => screen.getAllByPlaceholderText('Produkt suchen...')[i];

describe('Einkaufsanfrage – Suchlisten', () => {
  it('Fokus auf die Produktsuche der zweiten Position schließt die Liste der ersten', () => {
    render(<Formular positionen={[{}, {}]} />);
    fireEvent.focus(produktFeld(0));
    expect(screen.getAllByText('Flachbeutel')).toHaveLength(1);
    fireEvent.focus(produktFeld(1));
    const offen = screen.getAllByText('Flachbeutel');
    expect(offen).toHaveLength(1);
    expect(screen.getByTestId('pos-1')).toContainElement(offen[0]);
  });

  it('Fokus auf die Artikelsuche schließt die Produktliste', () => {
    render(<Formular positionen={[{ article_id: 'a', article_name: 'Flachbeutel' }]} />);
    fireEvent.focus(produktFeld(0));
    expect(screen.getByText('Flachbeutel', { selector: 'div' })).toBeInTheDocument();
    fireEvent.focus(screen.getByPlaceholderText(/Artikel/));
    expect(screen.queryByText('Flachbeutel', { selector: 'div' })).not.toBeInTheDocument();
  });

  it('Auswahl eines Produkts per Klick klappt weiter', () => {
    const selectArticle = vi.fn();
    render(<Formular positionen={[{}]} selectArticle={selectArticle} />);
    fireEvent.focus(produktFeld(0));
    fireEvent.click(screen.getByText('Flachbeutel'));
    expect(selectArticle).toHaveBeenCalledWith(0, PRODUKTE[0]);
  });
});
