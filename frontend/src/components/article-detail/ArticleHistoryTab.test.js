import { fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import ArticleHistoryTab from './ArticleHistoryTab';

// Reiter „Historie“ am Produkt (2026-10-12): der Artikel wird über ein
// durchsuchbares Feld gewählt, mit derselben Suche wie im Reiter „Artikel“.

const SCHEMA = {
  id: 'TPL-HIST', name: 'Beutel', version: 1,
  fields: [{ key: 'stanzung', label: 'Stanzung', type: 'select', order: 0,
    options: [{ value: 'euroloch', label: 'Euroloch' }, { value: 'ohne', label: 'Ohne' }] }],
};

const VARIANTEN = [
  { id: 'a', article_number_7: '1111111', width: 200, length: 300, material: 'ldpe', material_thickness: 50,
    template_id: 'TPL-HIST', template_version: 1, template_values: { stanzung: 'ohne' } },
  { id: 'b', article_number_7: '2222222', width: 200, length: 300, material: 'ldpe', material_thickness: 50,
    template_id: 'TPL-HIST', template_version: 1, template_values: { stanzung: 'euroloch' } },
  { id: 'c', article_number_7: 'SONDER-9', width: 120, length: 80, material: 'pet', material_thickness: 12 },
];

const historie = (variantId) => ({
  article_id: 'p1',
  artikel: VARIANTEN.map((v) => ({ id: v.id, nummer: v.article_number_7 })),
  sichtbar: { quote: true, confirmation: true, purchase_order: true, invoice: true },
  jahre: ['2026'],
  kennzahlen: {},
  eintraege: [{ typ: 'quote', beleg_id: 'q1', nummer: `ANG-${variantId || 'alle'}`, datum: '2026-10-01',
    zaehlt: true, menge: 1000, preis_je_1000: 100, netto: 100 }],
});

const apiClient = () => ({
  get: vi.fn((url) => {
    if (url.startsWith('/articles/p1/history')) {
      const id = new URLSearchParams(url.split('?')[1]).get('variant_id');
      return Promise.resolve({ data: historie(id) });
    }
    if (url === '/product-templates/TPL-HIST/versions/1') return Promise.resolve({ data: SCHEMA });
    return Promise.reject(new Error(`unerwartet: ${url}`));
  }),
});

const zeigen = (props = {}) => {
  const client = apiClient();
  render(
    <MemoryRouter>
      <ArticleHistoryTab articleId="p1" apiClient={client} toast={vi.fn()} variants={VARIANTEN} {...props} />
    </MemoryRouter>,
  );
  return client;
};

const oeffnen = async () => {
  fireEvent.click(await screen.findByTestId('historie-artikel'));
  return screen.getByTestId('historie-artikel-suche');
};

describe('ArticleHistoryTab – Artikel suchen', () => {
  it('zeigt jede Option mit Maßen und Merkmalen', async () => {
    zeigen();
    await oeffnen();
    expect(screen.getByTestId('historie-artikel-alle')).toBeInTheDocument();
    expect(await screen.findByText(/Stanzung: Euroloch/)).toBeInTheDocument();
    expect(screen.getByTestId('historie-artikel-option-c')).toHaveTextContent('120 × 80');
  });

  it('filtert über Template-Werte und lädt die Historie des gewählten Artikels', async () => {
    const client = zeigen();
    const suche = await oeffnen();
    await screen.findByText(/Stanzung: Euroloch/);
    fireEvent.change(suche, { target: { value: 'euroloch' } });
    expect(screen.queryByTestId('historie-artikel-option-a')).not.toBeInTheDocument();
    expect(screen.getByTestId('historie-artikel-anzahl')).toHaveTextContent('1 von 3 Artikeln');

    fireEvent.click(screen.getByTestId('historie-artikel-option-b'));
    expect(await screen.findByText('ANG-b')).toBeInTheDocument();
    expect(client.get).toHaveBeenCalledWith('/articles/p1/history?variant_id=b');
    expect(screen.getByTestId('historie-artikel')).toHaveTextContent('2222222 · 200 × 300');
  });

  it('Tastatur: Enter nimmt den ersten Treffer, Escape schließt', async () => {
    zeigen();
    const suche = await oeffnen();
    fireEvent.change(suche, { target: { value: 'pet' } });
    fireEvent.keyDown(suche, { key: 'Enter' });
    expect(await screen.findByText('ANG-c')).toBeInTheDocument();

    const wieder = await oeffnen();
    fireEvent.keyDown(wieder, { key: 'Escape' });
    expect(screen.queryByTestId('historie-artikel-suche')).not.toBeInTheDocument();
  });

  it('„Alle Artikel“ hebt die Auswahl wieder auf', async () => {
    zeigen();
    let suche = await oeffnen();
    fireEvent.change(suche, { target: { value: '1111' } });
    fireEvent.keyDown(suche, { key: 'Enter' });
    expect(await screen.findByText('ANG-a')).toBeInTheDocument();

    suche = await oeffnen();
    fireEvent.keyDown(suche, { key: 'ArrowDown' });
    fireEvent.keyDown(suche, { key: 'ArrowUp' });
    fireEvent.keyDown(suche, { key: 'Enter' });
    expect(await screen.findByText('ANG-alle')).toBeInTheDocument();
    expect(screen.getByTestId('historie-artikel')).toHaveTextContent('Alle Artikel');
  });

  it('ohne mitgegebene Artikel reichen die Nummern vom Server', async () => {
    zeigen({ variants: undefined });
    const suche = await oeffnen();
    fireEvent.change(suche, { target: { value: 'sonder' } });
    expect(screen.getByTestId('historie-artikel-option-c')).toHaveTextContent('SONDER-9');
    expect(within(screen.getByRole('listbox')).getAllByRole('option')).toHaveLength(1);
  });
});
