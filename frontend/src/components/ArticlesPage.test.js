import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation, useParams } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import ArticlesPage from './ArticlesPage';

// Produktliste (2026-10-12): die Suche findet auch Artikelnummern, und der
// Treffer führt direkt in den Reiter „Artikel“ des Produkts.

const PRODUKTE = [
  { id: 'p1', name: 'Flachbeutel', variants: [
    { id: 'a', article_number_7: '1111111' }, { id: 'b', article_number_7: '1112222' },
  ] },
  { id: 'p2', name: 'Seitenfaltenbeutel', variants: [{ id: 'c', article_number_7: '9999999' }] },
];

const apiClient = () => ({
  get: vi.fn((url) => Promise.resolve({ data: url === '/articles' ? PRODUKTE : [] })),
});

const Ziel = () => {
  const { id } = useParams();
  const { search } = useLocation();
  return <div data-testid="ziel">{`${id}${search}`}</div>;
};

const zeigen = () => render(
  <MemoryRouter initialEntries={['/articles']}>
    <Routes>
      <Route path="/articles" element={<ArticlesPage apiClient={apiClient()} />} />
      <Route path="/articles/:id" element={<Ziel />} />
    </Routes>
  </MemoryRouter>,
);

describe('ArticlesPage', () => {
  it('findet ein Produkt über die Artikelnummer und nennt den Artikel', async () => {
    zeigen();
    await screen.findByText('Flachbeutel');
    fireEvent.change(screen.getByTestId('produkt-suche'), { target: { value: '111' } });
    expect(screen.getByText('Flachbeutel')).toBeInTheDocument();
    expect(screen.queryByText('Seitenfaltenbeutel')).not.toBeInTheDocument();
    const treffer = screen.getByTestId('produkt-artikeltreffer-p1');
    expect(treffer).toHaveTextContent('Artikel 1111111');
    expect(treffer).toHaveTextContent('Artikel 1112222');
  });

  it('der Name allein findet weiter, ohne Artikelzeile', async () => {
    zeigen();
    await screen.findByText('Flachbeutel');
    fireEvent.change(screen.getByTestId('produkt-suche'), { target: { value: 'seitenfalten' } });
    expect(screen.getByText('Seitenfaltenbeutel')).toBeInTheDocument();
    expect(screen.queryByText('Flachbeutel')).not.toBeInTheDocument();
    expect(screen.queryByTestId('produkt-artikeltreffer-p2')).not.toBeInTheDocument();
  });

  it('ein Klick auf den Artikel öffnet das Produkt mit der Nummer im Suchfeld', async () => {
    zeigen();
    await screen.findByText('Flachbeutel');
    fireEvent.change(screen.getByTestId('produkt-suche'), { target: { value: '9999999' } });
    fireEvent.click(screen.getByText('Artikel 9999999'));
    expect(screen.getByTestId('ziel')).toHaveTextContent('p2?artikel=9999999');
  });
});
