import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

// Kopf der Seitenleiste (seit 2026-11-27): mit Logo steht nur das Logo da
// (Name nur fuer Screenreader und beim Draufzeigen), ohne Logo Zeichen und
// Name nebeneinander. Ein langer Name wird auf zwei Zeilen begrenzt, nicht
// auf eine gekürzt.

vi.mock('../utils/apiClient', () => ({ default: { get: vi.fn() } }));

const LOGO = 'data:image/png;base64,AAAA';
const NUTZER = { id: 'u1', role: 'admin', first_name: 'Anna', last_name: 'Admin', permissions: {} };

async function zeigen(daten) {
  vi.resetModules();
  const apiClient = (await import('../utils/apiClient')).default;
  apiClient.get.mockResolvedValue({ data: daten });
  const Sidebar = (await import('./Sidebar')).default;
  render(<MemoryRouter><Sidebar user={NUTZER} onLogout={() => {}} /></MemoryRouter>);
}

describe('Sidebar – Firmenkopf', () => {
  beforeEach(() => vi.clearAllMocks());

  it('ohne Firmendaten: Zeichen und „Business Central“', async () => {
    await zeigen({ company_name: null, logo_data: null });
    const name = screen.getByTestId('sidebar-firmenname');
    expect(name).toHaveTextContent('Business Central');
    expect(screen.getByTestId('sidebar-firmenlogo').tagName.toLowerCase()).toBe('svg');
  });

  it('mit Logo: nur das Bild, der Name steht nicht sichtbar daneben', async () => {
    const lang = 'Musterfolien Verpackungen und Folienhandel GmbH & Co. KG';
    await zeigen({ company_name: lang, logo_data: LOGO });
    // Erst nach dem Laden steht das Bild da, vorher das Zeichen.
    await waitFor(() => expect(screen.getByTestId('sidebar-firmenlogo').tagName.toLowerCase()).toBe('img'));
    const bild = screen.getByTestId('sidebar-firmenlogo');
    expect(bild).toHaveAttribute('src', LOGO);
    expect(bild).toHaveAttribute('alt', lang);
    expect(bild).toHaveAttribute('title', lang);
    const name = screen.getByTestId('sidebar-firmenname');
    expect(name).toHaveTextContent(lang);
    expect(name.className).toContain('sr-only');
    expect(screen.getByText('Warenwirtschaft')).toBeInTheDocument();
    // Logo und Einklapp-Knopf stehen in einer Zeile.
    expect(bild.parentElement).toContainElement(screen.getByTestId('sidebar-toggle'));
  });

  it('ohne Logo, langer Name: zwei Zeilen statt gekürzt', async () => {
    await zeigen({ company_name: 'Sehr langer Firmenname GmbH & Co. KG', logo_data: null });
    const name = await screen.findByText('Sehr langer Firmenname GmbH & Co. KG');
    expect(name.className).toContain('line-clamp-2');
    expect(screen.getByTestId('sidebar-firmenlogo').tagName.toLowerCase()).toBe('svg');
  });
});
