import { fireEvent, render, screen } from '@testing-library/react';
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
import ApprovalModal from './ApprovalModal';
import { meldungOhneVerkaufspreis, zielNachUmwandlung } from '../../purchase/inquiry/ohneVerkaufspreis';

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

  // Seit 2026-11-26 zählt Lagerware wie jede Position (Stammsatz ohne Festpreis).
  it('Lagerware mit 0 bekommt den Hinweis, mit Festpreis nicht', () => {
    const { unmount } = zeigen({ item: { ...POSITION, is_stock_item: true }, editing: false, pdfHinweis: true });
    expect(screen.getByTestId('quote-kein-vk-0'))
      .toHaveTextContent('Kein Verkaufspreis – Freigabe, Versand und AB gesperrt');
    unmount();
    zeigen({ item: { ...POSITION, is_stock_item: true, price_per_1000: 45.5 }, editing: false, pdfHinweis: true });
    expect(screen.queryByTestId('quote-kein-vk-0')).toBeNull();
  });

  it('Lagerware: der Preis ist im Bearbeiten-Modus eintragbar, der Hinweis folgt ihm', () => {
    const onUpdateItem = vi.fn();
    const setEditForm = vi.fn();
    zeigen({ item: { ...POSITION, is_stock_item: true }, editItem: { ...POSITION, is_stock_item: true },
      editing: true, pdfHinweis: true, onUpdateItem, setEditForm });
    const feld = screen.getByTestId('edit-price-per-1000-0');
    expect(screen.getByTestId('quote-kein-vk-0')).toBeInTheDocument();
    fireEvent.change(feld, { target: { value: '45.5' } });
    expect(setEditForm).toHaveBeenCalled();
    const neu = setEditForm.mock.calls.at(-1)[0];
    expect(neu.items[0].price_per_1000).toBe(45.5);
  });
});

// Seit 2026-11-26: die Sperre gilt für jedes Angebot, auch ohne
// `purchase_inquiry_id`; nach der Freigabe zählt die gewählte Staffel.
describe('Sperre ohne Verkaufspreis – jedes Angebot', () => {
  it('Direktangebot ohne VK: auf der Angebotsseite als Sperre gesagt', () => {
    zeigen({ item: { ...POSITION, purchase_price_per_1000: null }, editing: false,
      quote: { status: 'draft' }, pdfHinweis: true });
    expect(screen.getByTestId('quote-kein-vk-0'))
      .toHaveTextContent('Kein Verkaufspreis – Freigabe, Versand und AB gesperrt');
  });

  it('Position mit Varianten ganz ohne VK: ebenso', () => {
    zeigen({ item: { ...POSITION, staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }],
      variants: [{ quantity: 10000, is_base: true }, { quantity: 20000 }] },
    editing: false, pdfHinweis: true });
    expect(screen.getByTestId('quote-kein-vk-0')).toHaveTextContent('gesperrt');
  });

  it('freigegebene Staffel ohne VK ist gesperrt, auch wenn eine andere einen hat', () => {
    zeigen({ item: { ...POSITION, selected_quantity: 20000,
      staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }],
      variants: [{ quantity: 10000, is_base: true, selected_vk_per_1000: 120 }, { quantity: 20000 }] },
    editing: false, pdfHinweis: true });
    expect(screen.getByTestId('quote-kein-vk-0')).toBeInTheDocument();
  });

  it('auf der AB nur festgestellt, nicht als Sperre', () => {
    zeigen({ item: POSITION, editing: false });
    expect(screen.getByTestId('quote-kein-vk-0')).toHaveTextContent(/^Kein Verkaufspreis$/);
  });
});

describe('Freigabe-Dialog', () => {
  const quote = {
    items: [{ ...POSITION, staffed_prices: [{ quantity: 10000 }, { quantity: 20000 }],
      variants: [{ quantity: 10000, is_base: true, selected_vk_per_1000: 120 }, { quantity: 20000 }] }],
  };
  const dialog = () => render(
    <ApprovalModal show onClose={vi.fn()} quote={quote} quoteId="q1"
      apiClient={{ get: vi.fn(() => Promise.resolve({ data: {} })), put: vi.fn(), post: vi.fn() }}
      toast={vi.fn()} onDataRefresh={vi.fn()} productSettings={{}} />,
  );

  it('Staffel mit VK gewählt: frei', () => {
    dialog();
    expect(screen.queryByTestId('approval-ohne-vk')).toBeNull();
    expect(screen.getByTestId('confirm-approval-btn')).not.toBeDisabled();
  });

  it('Staffel ohne VK gewählt: gesperrt mit Positionsnummer', () => {
    dialog();
    fireEvent.click(screen.getByText('20.000 Stk'));
    expect(screen.getByTestId('approval-ohne-vk')).toHaveTextContent('Position 1');
    expect(screen.getByTestId('confirm-approval-btn')).toBeDisabled();
  });
});

// Seit 2026-11-26 führt „Einkaufsanfrage → Angebot“ ins neue Angebot – außer
// ohne Leserecht auf den Verkauf (`ProtectedRoute` leitete aufs Dashboard um).
describe('Ziel nach dem Umwandeln', () => {
  const antwort = { quote_id: 'q-7', quote_number: 'ANG-7' };
  it('mit Leserecht Verkauf ins Angebot', () => {
    expect(zielNachUmwandlung(antwort, { role: 'employee', permissions: { can_view_sales: true } }))
      .toBe('/sales/quotes/q-7');
    expect(zielNachUmwandlung(antwort, { role: 'admin' })).toBe('/sales/quotes/q-7');
  });
  it('ohne Leserecht bleibt man bei der Einkaufsanfrage', () => {
    expect(zielNachUmwandlung(antwort, { role: 'employee', permissions: { can_view_sales: false } })).toBeNull();
    expect(zielNachUmwandlung(antwort, null)).toBeNull();
    expect(zielNachUmwandlung({}, { role: 'admin' })).toBeNull();
  });
});
