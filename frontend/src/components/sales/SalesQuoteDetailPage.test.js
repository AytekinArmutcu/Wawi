import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import SalesQuoteDetailPage from './SalesQuoteDetailPage';
import { ConfirmProvider } from '../../hooks/useConfirm';
import { Toaster } from '../ui/toaster';

// CLAUDE.md §5.1c (2026-10-12): ein gelöschtes Sammelangebot gibt seine
// Quellen frei, eine Quelle selbst ist nicht löschbar. Die Seite sagt beides:
// die Freigabe in der Erfolgsmeldung, den Grund einer Absage aus dem Server.

const ANGEBOT = {
  id: 'q1', quote_number: 'ANG-2026-00009', status: 'draft', items: [],
  customer_name: 'Testkunde', merged_from: ['ANG-2026-00001', 'ANG-2026-00002'],
};

const api = (angebot, loeschen) => ({
  get: vi.fn((pfad) => Promise.resolve({
    data: pfad === `/sales-quotes/${angebot.id}` ? angebot : (pfad.endsWith('s') ? [] : null),
  })),
  delete: vi.fn(loeschen),
});

const zeigen = (apiClient) => render(
  <ConfirmProvider>
    <MemoryRouter initialEntries={['/sales/quotes/q1']}>
      <Routes>
        <Route path="/sales/quotes/:quoteId" element={<SalesQuoteDetailPage apiClient={apiClient} />} />
        <Route path="/sales/quotes" element={<div>Angebotsliste</div>} />
      </Routes>
    </MemoryRouter>
    <Toaster />
  </ConfirmProvider>,
);

const loeschenBestaetigen = async () => {
  fireEvent.click(await screen.findByTestId('delete-quote-btn'));
  fireEvent.click(await screen.findByTestId('confirm-dialog-confirm'));
};

describe('SalesQuoteDetailPage: Löschen', () => {
  it('nennt beim Sammelangebot die Quellen, die wieder frei werden', async () => {
    const client = api(ANGEBOT, () => Promise.resolve({
      data: { freigegeben: ['ANG-2026-00001', 'ANG-2026-00002'] },
    }));
    zeigen(client);

    fireEvent.click(await screen.findByTestId('delete-quote-btn'));
    expect(await screen.findByText(/Die Angebote ANG-2026-00001, ANG-2026-00002 werden wieder freigegeben/))
      .toBeInTheDocument();
    fireEvent.click(screen.getByTestId('confirm-dialog-confirm'));

    expect(await screen.findByText(/Wieder freigegeben: ANG-2026-00001, ANG-2026-00002\./))
      .toBeInTheDocument();
    expect(client.delete).toHaveBeenCalledWith('/sales-quotes/q1');
    expect(await screen.findByText('Angebotsliste')).toBeInTheDocument();
  });

  it('zeigt bei einer Absage den Grund vom Server', async () => {
    const detail = 'Angebot ANG-2026-00001 ist im Sammelangebot ANG-2026-00009 aufgegangen.';
    const fehler = Object.assign(new Error('409'), { response: { status: 409, data: { detail } } });
    zeigen(api({ ...ANGEBOT, merged_from: [], merged_into: 'ANG-2026-00009' },
      () => Promise.reject(fehler)));

    await loeschenBestaetigen();
    expect(await screen.findByText(detail)).toBeInTheDocument();
    expect(screen.queryByText('Angebotsliste')).not.toBeInTheDocument();
  });

  it('fällt ohne Text vom Server auf die allgemeine Meldung zurück', async () => {
    zeigen(api({ ...ANGEBOT, merged_from: [] }, () => Promise.reject(new Error('Netzwerk'))));

    await loeschenBestaetigen();
    expect(await screen.findByText('Angebot konnte nicht gelöscht werden.')).toBeInTheDocument();
  });
});

// CLAUDE.md §5.1b (2026-11-12): der Artikel folgt einer geänderten
// Spezifikation. Nach dem Speichern meldet die Seite, welche Position jetzt
// welchen Artikel trägt, und lädt den Stand des Servers neu.
describe('SalesQuoteDetailPage: Speichern', () => {
  const POSITION = {
    id: 'p1', position_number: 1, article_id: 'a1', article_name: 'Beutel',
    variant_id: 'v-alt', variant_number: '1111111', quantity: 5000, width: 100,
  };
  const speichern = async (antwortItems) => {
    let angebot = { ...ANGEBOT, merged_from: [], items: [POSITION] };
    const client = {
      ...api(angebot),
      get: vi.fn((pfad) => Promise.resolve({
        data: pfad === '/sales-quotes/q1' ? angebot : (pfad.endsWith('s') ? [] : null),
      })),
      put: vi.fn(() => {
        angebot = { ...angebot, items: antwortItems };
        return Promise.resolve({ data: angebot });
      }),
    };
    zeigen(client);
    fireEvent.click(await screen.findByTitle('Bearbeiten'));
    fireEvent.click(await screen.findByRole('button', { name: /Speichern/ }));
    return client;
  };

  it('meldet den neuen Artikel und lädt den Stand des Servers', async () => {
    const client = await speichern([{ ...POSITION, width: 150, variant_id: 'v-neu', variant_number: '7654321' }]);
    await vi.waitFor(() => expect(screen.getByText(
      'Angebot gespeichert. Position 1: Spezifikation geändert – Artikel jetzt 7654321.',
    )).toBeInTheDocument());
    expect(client.put).toHaveBeenCalledWith('/sales-quotes/q1', expect.objectContaining({
      items: [expect.objectContaining({ id: 'p1', variant_id: 'v-alt' })],
    }));
    // Neu geladen: ein zweites Speichern schickt den neuen Artikel.
    await screen.findByTitle('Bearbeiten');
    expect(client.get.mock.calls.filter(([p]) => p === '/sales-quotes/q1').length).toBeGreaterThanOrEqual(2);
    fireEvent.click(screen.getByTitle('Bearbeiten'));
    fireEvent.click(await screen.findByRole('button', { name: /Speichern/ }));
    await vi.waitFor(() => expect(client.put).toHaveBeenCalledTimes(2));
    expect(client.put.mock.calls[1][1].items[0]).toMatchObject({ variant_id: 'v-neu', variant_number: '7654321' });
  });

  it('bleibt ohne Artikelwechsel bei der bisherigen Meldung', async () => {
    await speichern([{ ...POSITION, quantity: 7000 }]);
    await vi.waitFor(() => expect(screen.getByText('Angebot gespeichert')).toBeInTheDocument());
    expect(screen.queryByText(/Spezifikation geändert/)).not.toBeInTheDocument();
  });
});

// CLAUDE.md §5.4 (2026-11-11): ist der Klischee-Einkauf einer Position nicht
// bekannt, meldet `convert-to-purchase-order` sie in `cliche_ek_offen`.
describe('SalesQuoteDetailPage: Bestellung erzeugen', () => {
  const bestellen = async (antwort) => {
    const client = {
      ...api({ ...ANGEBOT, merged_from: [], status: 'approved', approved: true }),
      post: vi.fn(() => Promise.resolve({ data: antwort })),
    };
    zeigen(client);
    fireEvent.click(await screen.findByTestId('forward-btn'));
    fireEvent.click(await screen.findByTestId('forward-to-order-btn'));
    return client;
  };

  it('meldet Positionen ohne bekannten Klischee-Einkauf', async () => {
    const client = await bestellen({
      order_number: 'BEST-2026-00042',
      cliche_ek_offen: [{ order_number: 'BEST-2026-00042', position_number: 1, article_name: 'Beutel' }],
    });
    expect(await screen.findByText(
      /Einkaufsbestellung BEST-2026-00042 erstellt Klischee-Einkauf prüfen: bei 1 Position\(en\) ist der Einkaufsbetrag nicht bekannt\. Bitte in der Bestellung eintragen\./,
    )).toBeInTheDocument();
    expect(client.post).toHaveBeenCalledWith('/sales-quotes/q1/convert-to-purchase-order');
  });

  it('bleibt ohne Fund bei der bisherigen Meldung', async () => {
    await bestellen({ order_number: 'BEST-2026-00043' });
    expect(await screen.findByText('Einkaufsbestellung BEST-2026-00043 erstellt')).toBeInTheDocument();
  });
});
