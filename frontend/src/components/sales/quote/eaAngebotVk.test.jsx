import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

// Einkaufsanfrage → Angebot (seit 2026-11-25, CLAUDE.md §5.1b): eine Position
// ohne Verkaufspreis steht auf 0, nie auf dem Einkaufspreis. Die Oberfläche
// sagt es nach dem Umwandeln und an der Position; das Preisfeld heißt
// „Verkaufspreis/1000“.

vi.mock('../../shared/ProductSpecDisplay', () => ({ default: () => null }));
vi.mock('../../shared/AlternativesDisplay', () => ({ default: () => null }));
vi.mock('../../shared/TemplateValuesDisplay', () => ({ default: () => null }));
vi.mock('../../shared/DynamicFormRenderer', () => ({ default: () => null }));
vi.mock('../../shared/ClicheCostsDisplay', () => ({ default: () => null }));
vi.mock('../../shared/AttachmentUploader', () => ({ default: () => null }));

import QuoteItemCard from './QuoteItemCard';
import { meldungOhneVerkaufspreis } from '../../purchase/inquiry/ohneVerkaufspreis';

const POSITION = {
  id: 'i1', position_number: 1, article_id: 'p1', article_name: 'Flachbeutel',
  quantity: 10000, price_per_1000: 0, purchase_price_per_1000: 80, staffed_prices: [], variants: [],
};

const zeigen = (props) => render(
  <QuoteItemCard index={0} quote={{ status: 'draft' }} productSettings={{}}
    resolveProperty={(_, v) => v} onUpdateItem={vi.fn()} onRemovePosition={vi.fn()}
    onOpenDecorate={vi.fn()} onLoadData={vi.fn()} editForm={{ items: [POSITION] }}
    setEditForm={vi.fn()} suppliers={[]} hidePriceCategories {...props} />,
);

describe('Meldung nach dem Umwandeln', () => {
  it('nennt Angebot und Positionen ohne Verkaufspreis', () => {
    const m = meldungOhneVerkaufspreis({ quote_number: 'ANG-2026-00007', positions_without_price: [1, 3] });
    expect(m.title).toBe('Verkaufspreis fehlt');
    expect(m.description).toContain('ANG-2026-00007');
    expect(m.description).toContain('Position 1, 3');
    expect(m.variant).toBe('destructive');
  });

  it('schweigt, wenn alle einen haben (auch bei älterer Antwort ohne Feld)', () => {
    expect(meldungOhneVerkaufspreis({ quote_number: 'ANG-1', positions_without_price: [] })).toBeNull();
    expect(meldungOhneVerkaufspreis({ quote_number: 'ANG-1' })).toBeNull();
  });
});

describe('QuoteItemCard – Verkaufspreis', () => {
  it('beschriftet das Feld als Verkaufspreis und meldet „Kein Verkaufspreis“', () => {
    zeigen({ item: POSITION, editing: false });
    expect(screen.getByText('Verkaufspreis/1000')).toBeInTheDocument();
    expect(screen.queryByText('Preis pro 1.000 Stk.')).toBeNull();
    expect(screen.getByTestId('quote-kein-vk-0')).toHaveTextContent('Kein Verkaufspreis');
  });

  it('im Bearbeiten-Modus nach dem eingegebenen Preis, testid bleibt', () => {
    zeigen({ item: POSITION, editItem: { ...POSITION, price_per_1000: 120 }, editing: true });
    expect(screen.getByTestId('edit-price-per-1000-0')).toHaveValue(120);
    expect(screen.queryByTestId('quote-kein-vk-0')).toBeNull();
  });

  it('mit Preis kein Hinweis', () => {
    zeigen({ item: { ...POSITION, price_per_1000: 120 }, editing: false });
    expect(screen.queryByTestId('quote-kein-vk-0')).toBeNull();
  });

  it('Lagerware mit 0 bekommt keinen Hinweis', () => {
    zeigen({ item: { ...POSITION, is_stock_item: true }, editing: false });
    expect(screen.queryByTestId('quote-kein-vk-0')).toBeNull();
  });
});
