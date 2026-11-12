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
  // Stillgelegt (2026-11-12): standardmäßig ausgeblendet.
  { id: 'p3', name: 'Altbeutel', is_active: false, variants: [{ id: 'd', article_number_7: '5555555' }] },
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

// Stilllegen und Löschen (CLAUDE.md §5.1a, 2026-11-12).
describe('ArticlesPage – inaktive Produkte', () => {
  it('blendet inaktive Produkte aus, auch für die Suche', async () => {
    zeigen();
    await screen.findByText('Flachbeutel');
    expect(screen.queryByText('Altbeutel')).not.toBeInTheDocument();
    fireEvent.change(screen.getByTestId('produkt-suche'), { target: { value: '5555555' } });
    expect(screen.queryByText('Altbeutel')).not.toBeInTheDocument();
  });

  it('der Umschalter zeigt sie mit Kennzeichen, die Suche findet sie dann', async () => {
    zeigen();
    await screen.findByText('Flachbeutel');
    fireEvent.click(screen.getByTestId('articles-show-inactive'));
    expect(screen.getByText('Altbeutel')).toBeInTheDocument();
    expect(screen.getByTestId('produkt-inaktiv-p3')).toHaveTextContent('Inaktiv');
    expect(screen.queryByTestId('produkt-inaktiv-p1')).not.toBeInTheDocument();
    fireEvent.change(screen.getByTestId('produkt-suche'), { target: { value: '5555555' } });
    expect(screen.getByText('Altbeutel')).toBeInTheDocument();
    expect(screen.queryByText('Flachbeutel')).not.toBeInTheDocument();
  });
});

describe('ArticlesPage – Mehrfach-Löschen', () => {
  it('nennt gelöschte und nicht gelöschte Produkte mit Grund', async () => {
    const { ConfirmProvider } = await import('../hooks/useConfirm');
    const { Toaster } = await import('./ui/toaster');
    const client = {
      ...apiClient(),
      post: vi.fn(() => Promise.resolve({ data: {
        deleted_count: 1,
        nicht_geloescht: [{ id: 'p2', name: 'Seitenfaltenbeutel', grund: 'kommt vor in: 3 Angeboten' }],
      } })),
    };
    render(
      <ConfirmProvider>
        <MemoryRouter initialEntries={['/articles']}>
          <Routes><Route path="/articles" element={<ArticlesPage apiClient={client} />} /></Routes>
        </MemoryRouter>
        <Toaster />
      </ConfirmProvider>,
    );
    await screen.findByText('Flachbeutel');
    fireEvent.click(screen.getByText('Löschen'));
    fireEvent.click(screen.getByText('Alle auswählen'));
    fireEvent.click(screen.getByText('2 Löschen'));
    fireEvent.click(await screen.findByTestId('confirm-dialog-confirm'));

    expect(await screen.findByText(/1 Produkt gelöscht\. Nicht gelöscht: Seitenfaltenbeutel \(kommt vor in: 3 Angeboten\)/))
      .toBeInTheDocument();
    expect(screen.getByText('Teilweise gelöscht')).toBeInTheDocument();
    expect(client.post).toHaveBeenCalledWith('/articles/bulk-delete', ['p1', 'p2']);
  });
});
