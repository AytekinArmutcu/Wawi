import React from 'react';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation, useNavigate, useParams } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

import CustomersPage from './CustomersPage';
import { ConfirmProvider } from '../hooks/useConfirm';
import { Toaster } from './ui/toaster';

// Kundenliste seitenweise (2026-11-24, CLAUDE.md §5.10): Tabelle statt Karten,
// 50 je Seite, Suche am Server, Seite und Suche in der URL.

const kunde = (i, mehr = {}) => ({
  id: `k${i}`, customer_number: `K-2026-${String(i).padStart(5, '0')}`,
  company: `Firma ${String(i).padStart(3, '0')}`, first_name: 'Max', last_name: `Muster${i}`,
  customer_type: 'kunde', is_active: true, ...mehr,
});

/** Ein Server im Kleinen: sucht in der Firma, schneidet die Seite aus. */
const server = (bestand) => {
  const get = vi.fn((url, config = {}) => {
    const { q = '', skip = 0, limit = 2000 } = config.params || {};
    const treffer = bestand.filter((k) => !q || (k.company || '').toLowerCase().includes(q.toLowerCase()));
    return Promise.resolve({
      data: treffer.slice(skip, skip + limit),
      headers: { 'x-total-count': String(treffer.length) },
    });
  });
  return {
    get,
    delete: vi.fn(() => Promise.resolve({ data: { art: 'geloescht', meldung: 'Kunde gelöscht.' } })),
    post: vi.fn(() => Promise.resolve({ data: { message: '2 vollstaendig geloescht, 0 pseudonymisiert' } })),
  };
};

const Ort = () => {
  const { pathname, search } = useLocation();
  return <div data-testid="ort">{`${pathname}${search}`}</div>;
};

const Detail = () => <div data-testid="detail">{useParams().id}</div>;

/** Wie der Eintrag „Kunden“ in der Navigation: auf /customers ohne Suche. */
const NavKunden = () => {
  const navigate = useNavigate();
  return <button type="button" data-testid="nav-kunden" onClick={() => navigate('/customers')}>Nav</button>;
};

const zeigen = (client, start = '/customers') => render(
  <ConfirmProvider>
    <MemoryRouter initialEntries={[start]}>
      <Routes>
        <Route path="/customers" element={<><CustomersPage apiClient={client} /><Ort /><NavKunden /></>} />
        <Route path="/customers/:id" element={<Detail />} />
      </Routes>
    </MemoryRouter>
    <Toaster />
  </ConfirmProvider>,
);

const letzterAbruf = (client) => client.get.mock.calls.at(-1)[1].params;

const viele = (n) => Array.from({ length: n }, (_, i) => kunde(i + 1));

describe('Kundenliste – Tabelle', () => {
  it('zeigt Nummer, Kunde, Ort, Art und Status', async () => {
    const client = server([
      kunde(1, { company: 'Folien GmbH', first_name: 'Erika', last_name: 'Muster',
                 billing_address: { postal_code: '44135', city: 'Dortmund' } }),
      kunde(2, { company: '  ', first_name: 'Max', last_name: 'Privat', customer_type: 'interessent' }),
      kunde(3, { company: 'Lager', first_name: '', last_name: '', is_internal_warehouse: true,
                 is_active: false }),
    ]);
    zeigen(client);

    const erste = await screen.findByTestId('customer-row-k1');
    const zellen = within(erste).getAllByRole('cell').map((z) => z.textContent);
    expect(zellen).toEqual(['K-2026-00001', 'Folien GmbHErika Muster', '44135 Dortmund', 'Kunde', 'Aktiv']);
    expect(within(erste).getByText('Folien GmbH')).toHaveClass('font-semibold');

    const zweite = screen.getByTestId('customer-row-k2');
    expect(within(zweite).getByText('Max Privat')).toHaveClass('font-semibold');
    expect(within(zweite).getByText('–')).toBeInTheDocument();
    expect(within(zweite).getByText('Interessent')).toBeInTheDocument();

    const dritte = screen.getByTestId('customer-row-k3');
    expect(within(dritte).getByText('Eigenes Lager')).toHaveAttribute('title');
    expect(within(dritte).getByText('Inaktiv')).toHaveClass('badge-error');

    expect(screen.getByTestId('customers-count')).toHaveTextContent('3 Kunden');
    expect(screen.queryByText(/Erstellt am/)).not.toBeInTheDocument();
  });

  it('fragt seitenweise nach Name, ohne Kappungshinweis', async () => {
    const client = server(viele(3));
    zeigen(client);
    await screen.findByTestId('customer-row-k1');
    expect(client.get).toHaveBeenCalledWith('/customers', {
      params: { q: '', skip: 0, limit: 50, sortierung: 'name' }, seitenweise: true,
    });
  });

  it('keine Treffer: eine Zeile „Keine Kunden gefunden.“', async () => {
    zeigen(server([]));
    expect(await screen.findByText('Keine Kunden gefunden.')).toBeInTheDocument();
    expect(screen.getByTestId('customers-count')).toHaveTextContent('0 Kunden');
  });

  it('ein Ladefehler kommt als Toast, die Seite bleibt bedienbar', async () => {
    const client = server([]);
    client.get.mockImplementationOnce(() => Promise.reject({ response: { status: 500 } }));
    zeigen(client);
    expect(await screen.findByText('Laden fehlgeschlagen')).toBeInTheDocument();
    expect(screen.getByTestId('customers-search')).toBeInTheDocument();
  });

  it('Tausenderpunkt in der Gesamtzahl', async () => {
    const client = server([]);
    client.get.mockImplementation(() => Promise.resolve({ data: viele(50), headers: { 'x-total-count': '2214' } }));
    zeigen(client);
    expect(await screen.findByTestId('customers-count')).toHaveTextContent('2.214 Kunden');
    expect(screen.getByTestId('customers-page')).toHaveTextContent('Seite 1 von 45');
  });
});

describe('Kundenliste – Suche', () => {
  it('ist entprellt, fragt einmal nach der letzten Eingabe und springt auf Seite 1', async () => {
    const client = server(viele(120));
    zeigen(client, '/customers?seite=3');
    await screen.findByTestId('customer-row-k101');
    expect(letzterAbruf(client)).toMatchObject({ q: '', skip: 100 });
    const vorher = client.get.mock.calls.length;

    const feld = screen.getByTestId('customers-search');
    fireEvent.change(feld, { target: { value: 'Firma 0' } });
    await new Promise((r) => setTimeout(r, 150));
    fireEvent.change(feld, { target: { value: 'Firma 01' } });
    expect(client.get.mock.calls.length).toBe(vorher);

    await waitFor(() => expect(letzterAbruf(client)).toMatchObject({ q: 'Firma 01', skip: 0 }));
    expect(client.get.mock.calls.length).toBe(vorher + 1);
    expect(screen.getByTestId('ort')).toHaveTextContent('/customers?q=Firma+01');
    expect(await screen.findByTestId('customers-count')).toHaveTextContent('10 Treffer');
  });

  it('verwirft eine veraltete Antwort', async () => {
    const offen = {};
    const client = server([]);
    client.get.mockImplementation((url, { params }) => new Promise((resolve) => {
      offen[params.q] = (daten) => resolve({ data: daten, headers: { 'x-total-count': String(daten.length) } });
    }));
    zeigen(client, '/customers?q=alt');
    await waitFor(() => expect(offen.alt).toBeDefined());
    offen.alt([kunde(1)]);
    await screen.findByTestId('customer-row-k1');

    fireEvent.change(screen.getByTestId('customers-search'), { target: { value: 'a' } });
    await waitFor(() => expect(offen.a).toBeDefined());
    fireEvent.change(screen.getByTestId('customers-search'), { target: { value: 'ab' } });
    await waitFor(() => expect(offen.ab).toBeDefined());

    offen.ab([kunde(2, { company: 'Abc' })]);
    await screen.findByTestId('customer-row-k2');
    offen.a([kunde(3, { company: 'Axy' })]);
    await new Promise((r) => setTimeout(r, 20));
    expect(screen.queryByTestId('customer-row-k3')).not.toBeInTheDocument();
    expect(screen.getByTestId('customer-row-k2')).toBeInTheDocument();
  });

  it('übernimmt Seite und Suche aus der URL', async () => {
    const client = server(viele(120));
    zeigen(client, '/customers?seite=2&q=Firma');
    await screen.findByTestId('customer-row-k51');
    expect(client.get.mock.calls[0][1].params).toEqual({ q: 'Firma', skip: 50, limit: 50, sortierung: 'name' });
    expect(screen.getByTestId('customers-search')).toHaveValue('Firma');
    expect(screen.getByTestId('customers-page')).toHaveTextContent('Seite 2 von 3');
  });
  it('eine Navigation auf /customers ohne Suche leert das Feld und bleibt dabei', async () => {
    const client = server(viele(120));
    zeigen(client, '/customers?seite=2&q=Firma');
    await screen.findByTestId('customer-row-k51');

    fireEvent.click(screen.getByTestId('nav-kunden'));
    await screen.findByTestId('customer-row-k1');
    expect(screen.getByTestId('customers-search')).toHaveValue('');
    // Die Entprellung schreibt den alten Begriff nicht zurück.
    await new Promise((r) => setTimeout(r, 400));
    expect(screen.getByTestId('ort')).toHaveTextContent(/^\/customers$/);
    expect(letzterAbruf(client)).toMatchObject({ q: '', skip: 0 });
  });
});

describe('Kundenliste – Seiten', () => {
  it('blättert mit dem richtigen skip und sperrt die Enden', async () => {
    const client = server(viele(120));
    zeigen(client);
    await screen.findByTestId('customer-row-k1');
    expect(screen.getByTestId('customers-prev')).toBeDisabled();
    expect(screen.getByTestId('customers-page')).toHaveTextContent('Seite 1 von 3');

    fireEvent.click(screen.getByTestId('customers-next'));
    await screen.findByTestId('customer-row-k51');
    expect(letzterAbruf(client)).toMatchObject({ skip: 50, limit: 50 });
    expect(screen.getByTestId('ort')).toHaveTextContent('/customers?seite=2');

    fireEvent.click(screen.getByTestId('customers-next'));
    await screen.findByTestId('customer-row-k101');
    expect(letzterAbruf(client)).toMatchObject({ skip: 100 });
    expect(screen.getByTestId('customers-next')).toBeDisabled();

    fireEvent.click(screen.getByTestId('customers-prev'));
    await screen.findByTestId('customer-row-k51');
    expect(letzterAbruf(client)).toMatchObject({ skip: 50 });
  });

  it('eine Seite jenseits des Endes fällt auf die letzte zurück', async () => {
    const client = server(viele(120));
    zeigen(client, '/customers?seite=9');
    await screen.findByTestId('customer-row-k101');
    expect(client.get.mock.calls.map((c) => c[1].params.skip)).toEqual([400, 100]);
    expect(screen.getByTestId('customers-page')).toHaveTextContent('Seite 3 von 3');
    expect(screen.getByTestId('ort')).toHaveTextContent('/customers?seite=3');
  });
});

describe('Kundenliste – Zeilenklick und Löschmodus', () => {
  it('ein Zeilenklick öffnet den Kunden', async () => {
    zeigen(server(viele(3)));
    fireEvent.click(await screen.findByTestId('customer-row-k2'));
    expect(screen.getByTestId('detail')).toHaveTextContent('k2');
  });

  it('im Löschmodus wählt der Zeilenklick, statt zu öffnen', async () => {
    zeigen(server(viele(3)));
    await screen.findByTestId('customer-row-k2');
    fireEvent.click(screen.getByText('Löschen'));
    fireEvent.click(screen.getByTestId('customer-row-k2'));
    expect(screen.queryByTestId('detail')).not.toBeInTheDocument();
    expect(screen.getByTestId('customer-select-k2')).toBeChecked();
    expect(screen.getByText('1 Löschen')).toBeInTheDocument();
  });

  it('„alle auf dieser Seite“ wählt nur die sichtbaren 50, Blättern leert die Auswahl', async () => {
    const client = server(viele(120));
    zeigen(client);
    await screen.findByTestId('customer-row-k1');
    fireEvent.click(screen.getByText('Löschen'));
    fireEvent.click(screen.getByTestId('customers-select-page'));
    expect(screen.getByText('50 Löschen')).toBeInTheDocument();
    expect(screen.getByTestId('customer-select-k50')).toBeChecked();

    fireEvent.click(screen.getByTestId('customers-next'));
    await screen.findByTestId('customer-row-k51');
    expect(screen.queryByText('50 Löschen')).not.toBeInTheDocument();
    expect(screen.getByTestId('customers-select-page')).not.toBeChecked();
  });

  it('mehrere über bulk-delete, danach lädt die Seite neu', async () => {
    const client = server(viele(3));
    zeigen(client);
    await screen.findByTestId('customer-row-k1');
    fireEvent.click(screen.getByText('Löschen'));
    fireEvent.click(screen.getByTestId('customer-select-k1'));
    fireEvent.click(screen.getByTestId('customer-select-k3'));
    const abrufe = client.get.mock.calls.length;
    fireEvent.click(screen.getByText('2 Löschen'));
    fireEvent.click(await screen.findByTestId('confirm-dialog-confirm'));

    expect(await screen.findByText('2 vollstaendig geloescht, 0 pseudonymisiert')).toBeInTheDocument();
    expect(client.post).toHaveBeenCalledWith('/customers/bulk-delete', ['k1', 'k3']);
    await waitFor(() => expect(client.get.mock.calls.length).toBe(abrufe + 1));
  });

  it('einer über DELETE, mit der Meldung des Servers', async () => {
    const client = server(viele(3));
    client.delete.mockResolvedValueOnce({ data: { art: 'pseudonymisiert', meldung: 'Belege hängen daran.' } });
    zeigen(client);
    await screen.findByTestId('customer-row-k1');
    fireEvent.click(screen.getByText('Löschen'));
    fireEvent.click(screen.getByTestId('customer-select-k2'));
    fireEvent.click(screen.getByText('1 Löschen'));
    fireEvent.click(await screen.findByTestId('confirm-dialog-confirm'));

    expect(await screen.findByText('Kunde gesperrt')).toBeInTheDocument();
    expect(screen.getByText('Belege hängen daran.')).toBeInTheDocument();
    expect(client.delete).toHaveBeenCalledWith('/customers/k2');
  });
});
