import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import Dashboard from './Dashboard';
import { Toaster } from './ui/toaster';

// AUDIT.md #131: das Dashboard zeigt nur Kennzahlen, die der Server liefert
// (je Kennzahl ein Leserecht). Nachtrag zu #138: ein Ladefehler sieht nicht
// mehr aus wie "keine Rechte", sondern meldet sich und laesst neu laden.

const zeigen = (apiClient) => render(
  <MemoryRouter>
    <Dashboard apiClient={apiClient} />
    <Toaster />
  </MemoryRouter>,
);

const api = (...antworten) => ({
  get: vi.fn(antworten.reduce(
    (mock, a) => mock.mockImplementationOnce(() => (a instanceof Error ? Promise.reject(a) : Promise.resolve({ data: a }))),
    vi.fn(),
  )),
});

describe('Dashboard', () => {
  it('zeigt nur die gelieferten Kennzahlen', async () => {
    zeigen(api({ total_customers: 12, total_suppliers: 3 }));
    expect(await screen.findByText('Kunden')).toBeInTheDocument();
    expect(screen.getByText('12')).toBeInTheDocument();
    expect(screen.getByText('Lieferanten')).toBeInTheDocument();
    expect(screen.queryByText('Rechnungen')).not.toBeInTheDocument();
    expect(screen.queryByTestId('dashboard-ladefehler')).not.toBeInTheDocument();
  });

  it('ohne jede Kennzahl sagt es das, statt leer zu bleiben', async () => {
    zeigen(api({}));
    expect(await screen.findByTestId('dashboard-ohne-kennzahlen')).toBeInTheDocument();
  });

  it('ein Ladefehler meldet sich und laesst neu laden', async () => {
    const fehler = Object.assign(new Error('Netzwerk'), { response: { status: 500 } });
    const client = api(fehler, { total_customers: 5 });
    zeigen(client);

    expect(await screen.findByTestId('dashboard-ladefehler')).toBeInTheDocument();
    // `findAll`: Radix legt den Toast-Text für Screenreader kurz ein zweites
    // Mal an. Lief die Suite langsam, fand `findByText` beide und scheiterte -
    // etwa jeder vierte Gesamtlauf, auch auf `main` (2026-10-12).
    expect((await screen.findAllByText(/Die Kennzahlen konnten nicht geladen werden\. Bitte/)).length).toBeGreaterThan(0);
    expect(screen.queryByTestId('dashboard-ohne-kennzahlen')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Erneut laden/ }));
    expect(await screen.findByText('Kunden')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByTestId('dashboard-ladefehler')).not.toBeInTheDocument());
    expect(client.get).toHaveBeenCalledTimes(2);
  });
});
