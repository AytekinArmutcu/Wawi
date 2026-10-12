import { fireEvent, render, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import ArticleVariantsTab from './ArticleVariantsTab';

// Reiter „Artikel“ (2026-10-12): Tabelle mit Suche, Merkmale aus dem
// Template im Klartext, Details zum Aufklappen.

const SCHEMA = {
  id: 'TPL-REITER', name: 'Beutel', version: 3,
  fields: [
    { key: 'stanzung', label: 'Stanzung', type: 'select', order: 0,
      options: [{ value: 'euroloch_rund', label: 'Euroloch rund' }, { value: 'ohne', label: 'Ohne' }] },
  ],
};

const PRODUKT = {
  id: 'p1', name: 'Flachbeutel', has_material: true, has_printing: true,
  variants: [
    { id: 'a', article_number_7: '1111111', width: 200, length: 300, material: 'ldpe',
      material_thickness: 50, template_id: 'TPL-REITER', template_version: 3,
      template_values: { stanzung: 'ohne' } },
    { id: 'b', article_number_7: '2222222', width: 200, length: 300, material: 'ldpe',
      material_thickness: 50, template_id: 'TPL-REITER', template_version: 3,
      template_values: { stanzung: 'euroloch_rund' } },
  ],
};

const apiClient = () => ({
  get: vi.fn((url) => (url === '/product-templates/TPL-REITER/versions/3'
    ? Promise.resolve({ data: SCHEMA })
    : Promise.reject(new Error(`unerwartet: ${url}`)))),
});

const zeigen = (props = {}) => {
  const onDeleteVariant = vi.fn();
  const client = apiClient();
  render(<ArticleVariantsTab article={PRODUKT} productSettings={null} apiClient={client}
    onDeleteVariant={onDeleteVariant} onChangeNumber={vi.fn()} {...props} />);
  return { onDeleteVariant, client };
};

describe('ArticleVariantsTab', () => {
  it('zeigt die Merkmale im Klartext - der Unterschied zweier gleich großer Artikel', async () => {
    const { client } = zeigen();
    expect(await screen.findByText('Stanzung: Euroloch rund')).toBeInTheDocument();
    expect(screen.getByTestId('artikel-merkmale-a')).toHaveTextContent('Stanzung: Ohne');
    expect(screen.getAllByText('200 × 300')).toHaveLength(2);
    // Ein Schema je Template und Version, nicht eines je Zeile.
    expect(client.get).toHaveBeenCalledTimes(1);
  });

  it('die Suche filtert nach Template-Werten und zählt mit', async () => {
    zeigen();
    await screen.findByText('Stanzung: Euroloch rund');
    fireEvent.change(screen.getByTestId('artikel-suche'), { target: { value: 'euroloch' } });
    expect(screen.queryByTestId('artikel-zeile-a')).not.toBeInTheDocument();
    expect(screen.getByTestId('artikel-zeile-b')).toBeInTheDocument();
    expect(screen.getByTestId('artikel-suche-count')).toHaveTextContent('1 von 2 Artikeln');

    fireEvent.change(screen.getByTestId('artikel-suche'), { target: { value: 'pet' } });
    expect(screen.getByTestId('artikel-suche-count')).toHaveTextContent('Kein Artikel passt zu dieser Suche');
  });

  it('löscht über die Stelle im Produkt, nicht über die in der Trefferliste', async () => {
    const { onDeleteVariant } = zeigen();
    await screen.findByText('Stanzung: Euroloch rund');
    fireEvent.change(screen.getByTestId('artikel-suche'), { target: { value: '2222' } });
    fireEvent.click(screen.getByTestId('artikel-loeschen-b'));
    expect(onDeleteVariant).toHaveBeenCalledWith(1);
  });

  it('klappt eine Zeile auf und zeigt dort die Template-Werte', async () => {
    zeigen();
    await screen.findByText('Stanzung: Euroloch rund');
    expect(screen.queryByTestId('variant-details-b')).not.toBeInTheDocument();
    fireEvent.click(screen.getByTestId('artikel-zeile-b'));
    const details = screen.getByTestId('variant-details-b');
    expect(within(details).getByText('50 µ')).toBeInTheDocument();
    expect(await within(details).findByTestId('template-values-display')).toHaveTextContent('Euroloch rund');

    fireEvent.click(screen.getByTestId('artikel-alle-umschalten'));
    expect(screen.getByTestId('variant-details-a')).toBeInTheDocument();
  });

  it('die Artikelnummer zu ändern klappt die Zeile nicht auf', async () => {
    zeigen();
    await screen.findByText('Stanzung: Euroloch rund');
    fireEvent.click(screen.getByTestId('variant-number-edit-a'));
    expect(screen.getByTestId('variant-number-input-a')).toBeInTheDocument();
    expect(screen.queryByTestId('variant-details-a')).not.toBeInTheDocument();
  });

  it('aus der Produktliste mit einer Nummer: gefiltert und aufgeklappt', async () => {
    zeigen({ initialSearch: '1111111' });
    expect(screen.getByTestId('artikel-suche')).toHaveValue('1111111');
    expect(screen.queryByTestId('artikel-zeile-b')).not.toBeInTheDocument();
    expect(screen.getByTestId('variant-details-a')).toBeInTheDocument();
  });

  it('ohne Artikel der Hinweis, dass sie automatisch entstehen', () => {
    render(<ArticleVariantsTab article={{ ...PRODUKT, variants: [] }} apiClient={apiClient()}
      onDeleteVariant={vi.fn()} onChangeNumber={vi.fn()} />);
    expect(screen.getByText(/Artikel entstehen automatisch/)).toBeInTheDocument();
    expect(screen.queryByTestId('artikel-suche')).not.toBeInTheDocument();
  });
});
