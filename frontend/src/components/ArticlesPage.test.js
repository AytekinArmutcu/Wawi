import React from 'react';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation, useNavigate, useParams } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

import ArticlesPage from './ArticlesPage';
import { ConfirmProvider } from '../hooks/useConfirm';
import { Toaster } from './ui/toaster';

// Produktliste (2026-10-12): die Suche findet auch Artikelnummern, und der
// Treffer führt direkt in den Reiter „Artikel“ des Produkts.
// Seit 2026-11-25 (CLAUDE.md §5.10) eine Tabelle zu 50 je Seite über
// `GET /articles/lookup`; die Artikelnummern sucht der Server
// (`GET /articles/variant-search`), die Treffer stehen über der Tabelle.

const PRODUKTE = [
  { id: 'p1', name: 'Flachbeutel', description: 'Aus LDPE, transparent', variants: [
    { id: 'a', article_number_7: '1111111', material: 'ldpe', material_thickness: 50, width: 100, length: 200 },
    { id: 'b', article_number_7: '1112222', material: 'ldpe', width: 12.5, length: 300 },
  ] },
  { id: 'p2', name: 'Seitenfaltenbeutel', variants: [{ id: 'c', article_number_7: '9999999' }] },
  // Stillgelegt (2026-11-12): standardmäßig ausgeblendet.
  { id: 'p3', name: 'Altbeutel', is_active: false, variants: [{ id: 'd', article_number_7: '5555555' }] },
];

const zeile = (p) => ({
  id: p.id, name: p.name, is_active: p.is_active !== false,
  variant_count: p.variant_count ?? (p.variants || []).length, description: p.description || '',
});

/** Ein Server im Kleinen: Lookup (Name, aktiv, Seite) und Artikelsuche. */
const server = (bestand = PRODUKTE) => {
  const get = vi.fn((url, config = {}) => {
    const params = config.params || {};
    if (url === '/articles/lookup') {
      const { q = '', skip = 0, limit = 2000, aktiv } = params;
      const treffer = bestand
        .filter((p) => !q || p.name.toLowerCase().includes(q.toLowerCase()))
        .filter((p) => aktiv !== true || p.is_active !== false)
        .map(zeile);
      return Promise.resolve({
        data: treffer.slice(skip, skip + limit),
        headers: { 'x-total-count': String(treffer.length), ...(treffer.length > skip + limit ? { 'x-truncated': 'true' } : {}) },
      });
    }
    if (url === '/articles/variant-search') {
      const q = (params.q || '').toLowerCase();
      const data = bestand.map((p) => ({
        article: { id: p.id, name: p.name, is_active: p.is_active !== false },
        variants: (p.variants || []).filter((v) => (v.article_number_7 || '').toLowerCase().includes(q)),
      })).filter((t) => t.variants.length);
      return Promise.resolve({ data, headers: { 'x-total-count': String(data.length) } });
    }
    return Promise.reject(new Error(`unerwartet: ${url}`));
  });
  return { get, post: vi.fn(), delete: vi.fn() };
};

const viele = (n) => Array.from({ length: n }, (_, i) => ({
  id: `p${String(i + 1).padStart(3, '0')}`, name: `Produkt ${String(i + 1).padStart(3, '0')}`, variants: [],
}));

const Ort = () => {
  const { pathname, search } = useLocation();
  return <div data-testid="ort">{`${pathname}${search}`}</div>;
};

const Ziel = () => {
  const { id } = useParams();
  const { search } = useLocation();
  const navigate = useNavigate();
  return (
    <>
      <div data-testid="ziel">{`${id}${search}`}</div>
      <button type="button" data-testid="zurueck" onClick={() => navigate(-1)}>zurück</button>
    </>
  );
};

const zeigen = (client, start = '/articles') => render(
  <ConfirmProvider>
    <MemoryRouter initialEntries={[start]}>
      <Routes>
        <Route path="/articles" element={<><ArticlesPage apiClient={client} /><Ort /></>} />
        <Route path="/articles/:id" element={<Ziel />} />
      </Routes>
    </MemoryRouter>
    <Toaster />
  </ConfirmProvider>,
);

const lookups = (client) => client.get.mock.calls.filter((c) => c[0] === '/articles/lookup');
const letzterLookup = (client) => lookups(client).at(-1)[1].params;

describe('ArticlesPage – Tabelle', () => {
  it('zeigt Produkt mit Beschreibung, Artikelzahl und Status', async () => {
    const client = server([
      { ...PRODUKTE[0], variant_count: 12345 }, PRODUKTE[1], PRODUKTE[2],
    ]);
    zeigen(client, '/articles?stillgelegte=1');
    const erste = await screen.findByTestId('produkt-zeile-p1');
    const zellen = within(erste).getAllByRole('cell').map((z) => z.textContent);
    expect(zellen).toEqual(['FlachbeutelAus LDPE, transparent', '12.345', 'Aktiv']);
    expect(within(erste).getByText('Flachbeutel')).toHaveClass('font-semibold');
    expect(within(erste).getByText('Aus LDPE, transparent')).toHaveClass('text-gray-500');
    expect(within(erste).getByText('12.345')).toHaveClass('text-right');
    expect(within(erste).getByText('Aktiv')).toHaveClass('badge-success');
    expect(screen.getByTestId('produkt-inaktiv-p3')).toHaveTextContent('Stillgelegt');
    expect(screen.getByTestId('produkt-inaktiv-p3')).toHaveClass('badge-error');
    expect(screen.getByTestId('produkte-anzahl')).toHaveTextContent('3 Produkte');
  });

  it('fragt den Lookup seitenweise mit Beschreibung, nie die volle Liste', async () => {
    const client = server();
    zeigen(client);
    await screen.findByTestId('produkt-zeile-p1');
    expect(client.get).toHaveBeenCalledWith('/articles/lookup', {
      params: { q: '', skip: 0, limit: 50, beschreibung: true, aktiv: true }, seitenweise: true,
    });
    expect(client.get.mock.calls.some((c) => c[0] === '/articles')).toBe(false);
  });

  it('Tausenderpunkt in der Gesamtzahl und den Seiten', async () => {
    const client = server();
    client.get.mockImplementation((url) => Promise.resolve(url === '/articles/lookup'
      ? { data: viele(50).map(zeile), headers: { 'x-total-count': '1012' } }
      : { data: [], headers: {} }));
    zeigen(client);
    expect(await screen.findByTestId('produkte-anzahl')).toHaveTextContent('1.012 Produkte');
    expect(screen.getByTestId('produkte-seite')).toHaveTextContent('Seite 1 von 21');
  });

  it('keine Treffer: eine Zeile „Keine Produkte gefunden.“', async () => {
    zeigen(server([]));
    expect(await screen.findByText('Keine Produkte gefunden.')).toBeInTheDocument();
    expect(screen.getByTestId('produkte-anzahl')).toHaveTextContent('0 Produkte');
  });

  it('ein Ladefehler kommt als Toast, die Seite bleibt bedienbar', async () => {
    const client = server();
    client.get.mockImplementationOnce(() => Promise.reject({ response: { status: 500 } }));
    zeigen(client);
    expect(await screen.findByText('Laden fehlgeschlagen')).toBeInTheDocument();
    expect(screen.getByTestId('produkt-suche')).toBeInTheDocument();
  });

  it('ein Zeilenklick öffnet das Produkt', async () => {
    zeigen(server());
    fireEvent.click(await screen.findByTestId('produkt-zeile-p2'));
    expect(screen.getByTestId('ziel')).toHaveTextContent(/^p2$/);
  });
});

describe('ArticlesPage – Suche', () => {
  it('findet ein Produkt über die Artikelnummer und nennt den Artikel', async () => {
    const client = server();
    zeigen(client);
    await screen.findByTestId('produkt-zeile-p1');
    fireEvent.change(screen.getByTestId('produkt-suche'), { target: { value: '111' } });
    const treffer = await screen.findByTestId('produkt-artikeltreffer-p1');
    expect(within(screen.getByTestId('artikel-treffer')).getByText('Artikel-Treffer')).toBeInTheDocument();
    expect(treffer).toHaveTextContent('1111111');
    expect(treffer).toHaveTextContent('1112222');
    // Produktname und Kurzangaben je Treffer.
    expect(within(screen.getByTestId('artikeltreffer-a')).getByText('Flachbeutel')).toBeInTheDocument();
    expect(screen.getByTestId('artikeltreffer-a')).toHaveTextContent('ldpe · 50 µm · 100 × 200 mm');
    expect(screen.getByTestId('artikeltreffer-b')).toHaveTextContent('ldpe · 12,5 × 300 mm');
    expect(screen.queryByTestId('produkt-artikeltreffer-p2')).not.toBeInTheDocument();
    expect(client.get).toHaveBeenCalledWith('/articles/variant-search', { params: { q: '111' }, seitenweise: true });
  });

  it('der Name allein findet weiter, ohne Artikel-Treffer', async () => {
    const client = server();
    zeigen(client);
    await screen.findByTestId('produkt-zeile-p1');
    fireEvent.change(screen.getByTestId('produkt-suche'), { target: { value: 'seitenfalten' } });
    await waitFor(() => expect(screen.queryByTestId('produkt-zeile-p1')).not.toBeInTheDocument());
    expect(screen.getByTestId('produkt-zeile-p2')).toBeInTheDocument();
    expect(letzterLookup(client)).toMatchObject({ q: 'seitenfalten', skip: 0 });
    await new Promise((r) => setTimeout(r, 350));
    expect(screen.queryByTestId('artikel-treffer')).not.toBeInTheDocument();
    expect(screen.getByTestId('produkte-anzahl')).toHaveTextContent('1 Treffer');
  });

  it('ein Klick auf den Artikel öffnet das Produkt mit der Nummer im Suchfeld', async () => {
    zeigen(server());
    await screen.findByTestId('produkt-zeile-p1');
    fireEvent.change(screen.getByTestId('produkt-suche'), { target: { value: '9999999' } });
    fireEvent.click(await screen.findByTestId('artikeltreffer-c'));
    expect(screen.getByTestId('ziel')).toHaveTextContent('p2?artikel=9999999');
  });

  it('bei gekappten Treffern der Hinweis', async () => {
    const client = server();
    const normal = client.get.getMockImplementation();
    client.get.mockImplementation((url, config) => (url === '/articles/variant-search'
      ? Promise.resolve({ data: [{ article: { id: 'p1', name: 'Flachbeutel', is_active: true },
                                   variants: [PRODUKTE[0].variants[0]] }],
                          headers: { 'x-total-count': '40', 'x-truncated': 'true' } })
      : normal(url, config)));
    zeigen(client);
    await screen.findByTestId('produkt-zeile-p1');
    fireEvent.change(screen.getByTestId('produkt-suche'), { target: { value: '11' } });
    expect(await screen.findByTestId('artikel-treffer-gekappt'))
      .toHaveTextContent('Weitere Artikel gefunden – bitte die Suche genauer fassen.');
  });

  it('ist entprellt, fragt einmal nach der letzten Eingabe und springt auf Seite 1', async () => {
    const client = server(viele(120));
    zeigen(client, '/articles?seite=3');
    await screen.findByTestId('produkt-zeile-p101');
    expect(letzterLookup(client)).toMatchObject({ q: '', skip: 100 });
    const vorher = lookups(client).length;

    const feld = screen.getByTestId('produkt-suche');
    fireEvent.change(feld, { target: { value: 'Produkt 0' } });
    await new Promise((r) => setTimeout(r, 150));
    fireEvent.change(feld, { target: { value: 'Produkt 01' } });
    expect(lookups(client).length).toBe(vorher);

    await waitFor(() => expect(letzterLookup(client)).toMatchObject({ q: 'Produkt 01', skip: 0 }));
    expect(lookups(client).length).toBe(vorher + 1);
    expect(screen.getByTestId('ort')).toHaveTextContent('/articles?q=Produkt+01');
    expect(await screen.findByTestId('produkte-anzahl')).toHaveTextContent('10 Treffer');
  });

  it('verwirft eine veraltete Antwort', async () => {
    const offen = {};
    const client = server([]);
    client.get.mockImplementation((url, { params }) => (url !== '/articles/lookup'
      ? Promise.resolve({ data: [], headers: {} })
      : new Promise((resolve) => {
        offen[params.q] = (daten) => resolve({ data: daten.map(zeile), headers: { 'x-total-count': String(daten.length) } });
      })));
    zeigen(client, '/articles?q=alt');
    await waitFor(() => expect(offen.alt).toBeDefined());
    offen.alt([{ id: 'x1', name: 'Alt' }]);
    await screen.findByTestId('produkt-zeile-x1');

    fireEvent.change(screen.getByTestId('produkt-suche'), { target: { value: 'a' } });
    await waitFor(() => expect(offen.a).toBeDefined());
    fireEvent.change(screen.getByTestId('produkt-suche'), { target: { value: 'ab' } });
    await waitFor(() => expect(offen.ab).toBeDefined());

    offen.ab([{ id: 'x2', name: 'Abc' }]);
    await screen.findByTestId('produkt-zeile-x2');
    offen.a([{ id: 'x3', name: 'Axy' }]);
    await new Promise((r) => setTimeout(r, 20));
    expect(screen.queryByTestId('produkt-zeile-x3')).not.toBeInTheDocument();
    expect(screen.getByTestId('produkt-zeile-x2')).toBeInTheDocument();
  });

  it('übernimmt Seite und Suche aus der URL', async () => {
    const client = server(viele(120));
    zeigen(client, '/articles?seite=2&q=Produkt');
    await screen.findByTestId('produkt-zeile-p051');
    expect(lookups(client)[0][1].params).toEqual({ q: 'Produkt', skip: 50, limit: 50, beschreibung: true, aktiv: true });
    expect(screen.getByTestId('produkt-suche')).toHaveValue('Produkt');
    expect(screen.getByTestId('produkte-seite')).toHaveTextContent('Seite 2 von 3');
  });
});

describe('ArticlesPage – Seiten', () => {
  it('blättert mit dem richtigen skip und sperrt die Enden', async () => {
    const client = server(viele(120));
    zeigen(client);
    await screen.findByTestId('produkt-zeile-p001');
    expect(screen.getByTestId('produkte-zurueck')).toBeDisabled();
    expect(screen.getByTestId('produkte-seite')).toHaveTextContent('Seite 1 von 3');

    fireEvent.click(screen.getByTestId('produkte-weiter'));
    await screen.findByTestId('produkt-zeile-p051');
    expect(letzterLookup(client)).toMatchObject({ skip: 50, limit: 50 });
    expect(screen.getByTestId('ort')).toHaveTextContent('/articles?seite=2');

    fireEvent.click(screen.getByTestId('produkte-weiter'));
    await screen.findByTestId('produkt-zeile-p101');
    expect(letzterLookup(client)).toMatchObject({ skip: 100 });
    expect(screen.getByTestId('produkte-weiter')).toBeDisabled();

    fireEvent.click(screen.getByTestId('produkte-zurueck'));
    await screen.findByTestId('produkt-zeile-p051');
    expect(letzterLookup(client)).toMatchObject({ skip: 50 });
  });

  it('eine Seite jenseits des Endes fällt auf die letzte zurück', async () => {
    const client = server(viele(120));
    zeigen(client, '/articles?seite=99');
    await screen.findByTestId('produkt-zeile-p101');
    expect(lookups(client).map((c) => c[1].params.skip)).toEqual([4900, 100]);
    expect(screen.getByTestId('produkte-seite')).toHaveTextContent('Seite 3 von 3');
    expect(screen.getByTestId('ort')).toHaveTextContent('/articles?seite=3');
  });

  it('„Zurück“ aus dem Produkt landet auf derselben Seite und Suche', async () => {
    const client = server(viele(120));
    zeigen(client, '/articles?seite=2&q=Produkt');
    fireEvent.click(await screen.findByTestId('produkt-zeile-p060'));
    expect(screen.getByTestId('ziel')).toHaveTextContent('p060');
    fireEvent.click(screen.getByTestId('zurueck'));
    await screen.findByTestId('produkt-zeile-p060');
    expect(screen.getByTestId('produkt-suche')).toHaveValue('Produkt');
    expect(letzterLookup(client)).toMatchObject({ q: 'Produkt', skip: 50 });
  });
});

// Stilllegen und Löschen (CLAUDE.md §5.1a, 2026-11-12).
describe('ArticlesPage – stillgelegte Produkte', () => {
  it('blendet stillgelegte Produkte aus, auch für die Artikelsuche', async () => {
    const client = server();
    zeigen(client);
    await screen.findByTestId('produkt-zeile-p1');
    expect(screen.queryByText('Altbeutel')).not.toBeInTheDocument();
    fireEvent.change(screen.getByTestId('produkt-suche'), { target: { value: '5555555' } });
    await waitFor(() => expect(client.get).toHaveBeenCalledWith(
      '/articles/variant-search', { params: { q: '5555555' }, seitenweise: true }));
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByTestId('produkt-artikeltreffer-p3')).not.toBeInTheDocument();
    expect(screen.queryByText('Altbeutel')).not.toBeInTheDocument();
  });

  it('der Schalter zeigt sie mit Kennzeichen, fragt den Server ohne Filter und die Suche findet sie dann', async () => {
    const client = server();
    zeigen(client);
    await screen.findByTestId('produkt-zeile-p1');
    fireEvent.click(screen.getByTestId('articles-show-inactive'));
    await screen.findByTestId('produkt-zeile-p3');
    expect(screen.getByTestId('produkt-inaktiv-p3')).toHaveTextContent('Stillgelegt');
    expect(screen.queryByTestId('produkt-inaktiv-p1')).not.toBeInTheDocument();
    expect(letzterLookup(client)).toEqual({ q: '', skip: 0, limit: 50, beschreibung: true });
    expect(screen.getByTestId('ort')).toHaveTextContent('/articles?stillgelegte=1');

    fireEvent.change(screen.getByTestId('produkt-suche'), { target: { value: '5555555' } });
    const treffer = await screen.findByTestId('produkt-artikeltreffer-p3');
    expect(treffer).toHaveTextContent('5555555');
    expect(treffer).toHaveTextContent('Altbeutel');
  });
});

describe('ArticlesPage – Löschmodus', () => {
  it('nennt gelöschte und nicht gelöschte Produkte mit Grund', async () => {
    const client = server();
    client.post.mockResolvedValue({ data: {
      deleted_count: 1,
      nicht_geloescht: [{ id: 'p2', name: 'Seitenfaltenbeutel', grund: 'kommt vor in: 3 Angeboten' }],
    } });
    zeigen(client);
    await screen.findByTestId('produkt-zeile-p1');
    fireEvent.click(screen.getByText('Löschen'));
    fireEvent.click(screen.getByTestId('produkte-seite-auswaehlen'));
    const abrufe = lookups(client).length;
    fireEvent.click(screen.getByText('2 Löschen'));
    fireEvent.click(await screen.findByTestId('confirm-dialog-confirm'));

    expect(await screen.findByText(/1 Produkt gelöscht\. Nicht gelöscht: Seitenfaltenbeutel \(kommt vor in: 3 Angeboten\)/))
      .toBeInTheDocument();
    expect(screen.getByText('Teilweise gelöscht')).toBeInTheDocument();
    expect(client.post).toHaveBeenCalledWith('/articles/bulk-delete', ['p1', 'p2']);
    await waitFor(() => expect(lookups(client).length).toBe(abrufe + 1));
  });

  it('im Löschmodus wählt der Zeilenklick, statt zu öffnen', async () => {
    zeigen(server());
    await screen.findByTestId('produkt-zeile-p2');
    fireEvent.click(screen.getByText('Löschen'));
    fireEvent.click(screen.getByTestId('produkt-zeile-p2'));
    expect(screen.queryByTestId('ziel')).not.toBeInTheDocument();
    expect(screen.getByTestId('produkt-auswahl-p2')).toBeChecked();
    expect(screen.getByText('1 Löschen')).toBeInTheDocument();
  });

  it('„alle auf dieser Seite“ wählt nur die sichtbaren 50, Blättern leert die Auswahl', async () => {
    const client = server(viele(120));
    zeigen(client);
    await screen.findByTestId('produkt-zeile-p001');
    fireEvent.click(screen.getByText('Löschen'));
    fireEvent.click(screen.getByTestId('produkte-seite-auswaehlen'));
    expect(screen.getByText('50 Löschen')).toBeInTheDocument();
    expect(screen.getByTestId('produkt-auswahl-p050')).toBeChecked();

    fireEvent.click(screen.getByTestId('produkte-weiter'));
    await screen.findByTestId('produkt-zeile-p051');
    expect(screen.queryByText('50 Löschen')).not.toBeInTheDocument();
    expect(screen.getByTestId('produkte-seite-auswaehlen')).not.toBeChecked();
  });

  it('eine neue Suche leert die Auswahl', async () => {
    const client = server(viele(120));
    zeigen(client);
    await screen.findByTestId('produkt-zeile-p001');
    fireEvent.click(screen.getByText('Löschen'));
    fireEvent.click(screen.getByTestId('produkt-zeile-p001'));
    expect(screen.getByText('1 Löschen')).toBeInTheDocument();
    fireEvent.change(screen.getByTestId('produkt-suche'), { target: { value: 'Produkt 00' } });
    await waitFor(() => expect(letzterLookup(client)).toMatchObject({ q: 'Produkt 00' }));
    await waitFor(() => expect(screen.queryByText('1 Löschen')).not.toBeInTheDocument());
  });
});
