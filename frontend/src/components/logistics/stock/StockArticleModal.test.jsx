import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

// Lagerware anlegen mit der schlanken Produktauswahl (seit 2026-11-24,
// CLAUDE.md §5.10): Artikelzahl aus `variant_count`, Nummern vom Server, die
// Artikel des gewählten Produkts nachgeladen.

const { api, TOAST } = vi.hoisted(() => ({ api: { get: vi.fn() }, TOAST: { toast: () => {} } }));
vi.mock('../../../utils/apiClient', () => ({ default: api }));
// Ein festes Objekt wie beim echten Hook.
vi.mock('../../../hooks/use-toast', () => ({ useToast: () => TOAST }));

import StockArticleModal from './StockArticleModal';

const ZEILEN = [
  { id: 'a', name: 'Bodenbeutel', is_active: true, variant_count: 37 },
  { id: 'b', name: 'Flachbeutel', is_active: true, variant_count: 1 },
];

beforeEach(() => {
  api.get.mockReset();
  api.get.mockImplementation((pfad, optionen) => {
    if (pfad === '/articles/lookup') return Promise.resolve({ data: ZEILEN });
    if (pfad === '/suppliers') return Promise.resolve({ data: [] });
    if (pfad === '/articles/b') {
      return Promise.resolve({ data: { ...ZEILEN[1], variants: [{ id: 'vb1', article_number_7: '4711001' }] } });
    }
    if (pfad === '/articles/a') {
      return Promise.resolve({ data: { ...ZEILEN[0], variants: [{ id: 'v1', article_number_7: '1000001' }] } });
    }
    if (pfad === '/articles/variant-search') {
      return Promise.resolve({ data: optionen.params.q.startsWith('47') ? [
        { article: { id: 'b', name: 'Flachbeutel', is_active: true },
          variants: [{ id: 'vb1', article_number_7: '4711001' }] },
      ] : [], headers: {} });
    }
    return Promise.reject({ response: { status: 404 } });
  });
});

// Wie auf der Seite: erst geschlossen eingebunden, dann geöffnet – erst
// beim Öffnen übernimmt der Dialog die Vorbelegung.
const oeffnen = (props = {}) => {
  const onConfirm = vi.fn(() => Promise.resolve());
  const ansicht = (open) => (
    <StockArticleModal open={open} onClose={vi.fn()} onConfirm={onConfirm} existing={null} {...props} />);
  const { rerender } = render(ansicht(false));
  rerender(ansicht(true));
  return onConfirm;
};

describe('StockArticleModal – Produktauswahl', () => {
  it('lädt die schlanke Liste und zeigt die Artikelzahl aus variant_count', async () => {
    oeffnen();
    fireEvent.focus(screen.getByTestId('stock-article-product'));
    expect(await screen.findByText('37 Artikel')).toBeInTheDocument();
    const pfade = api.get.mock.calls.map(([p]) => p);
    expect(pfade).toContain('/articles/lookup');
    expect(pfade).not.toContain('/articles');
  });

  it('Nummer tippen: Treffer vom Server setzt Produkt und Artikel', async () => {
    const onConfirm = oeffnen();
    const feld = screen.getByTestId('stock-article-product');
    fireEvent.focus(feld);
    fireEvent.change(feld, { target: { value: '4711' } });
    fireEvent.click(await screen.findByTestId('stock-article-variant-option-vb1'));
    await waitFor(() => expect(screen.getByTestId('stock-article-variant')).toHaveValue('vb1'));
    fireEvent.click(screen.getByTestId('stock-article-save'));
    await waitFor(() => expect(onConfirm).toHaveBeenCalled());
    expect(onConfirm.mock.calls[0][0]).toMatchObject({
      article_id: 'b', article_name: 'Flachbeutel', variant_id: 'vb1', variant_number: '4711001',
    });
  });

  it('Produkt über den Namen: die Artikel stehen danach im zweiten Feld', async () => {
    oeffnen();
    const feld = screen.getByTestId('stock-article-product');
    fireEvent.focus(feld);
    fireEvent.change(feld, { target: { value: 'boden' } });
    fireEvent.click(await screen.findByTestId('stock-article-option-a'));
    expect(await screen.findByRole('option', { name: '1000001' })).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith('/articles/a');
  });

  it('aus einer Bestandszeile: die Artikelnummer kommt aus dem nachgeladenen Produkt', async () => {
    const onConfirm = oeffnen({ presetGroup: { article_id: 'a', variant_id: 'v1', article_name: 'Bodenbeutel' } });
    await waitFor(() => expect(api.get).toHaveBeenCalledWith('/articles/lookup'));
    fireEvent.click(screen.getByTestId('stock-article-save'));
    await waitFor(() => expect(onConfirm).toHaveBeenCalled());
    expect(onConfirm.mock.calls[0][0]).toMatchObject({ article_id: 'a', variant_id: 'v1', variant_number: '1000001' });
  });
});
