import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// Kopf der Seitenleiste (seit 2026-11-27): mit Logo steht nur das Logo da
// (Name nur fuer Screenreader und beim Draufzeigen), ohne Logo Zeichen und
// Name nebeneinander. Ein langer Name wird auf zwei Zeilen begrenzt, nicht
// auf eine gekürzt.

vi.mock('../utils/apiClient', () => ({ default: { get: vi.fn() } }));

const LOGO = 'data:image/png;base64,AAAA';
const NUTZER = { id: 'u1', role: 'admin', first_name: 'Anna', last_name: 'Admin', permissions: {} };

// Bildgroesse fuer `useLogoSeitenverhaeltnis`: happy-dom laedt keine Bilder.
function logoGroesse(breite, hoehe) {
  vi.stubGlobal('Image', class {
    set src(_wert) {
      this.naturalWidth = breite;
      this.naturalHeight = hoehe;
      setTimeout(() => this.onload && this.onload(), 0);
    }
  });
}

async function zeigen(daten) {
  vi.resetModules();
  const apiClient = (await import('../utils/apiClient')).default;
  apiClient.get.mockResolvedValue({ data: daten });
  const Sidebar = (await import('./Sidebar')).default;
  render(<MemoryRouter><Sidebar user={NUTZER} onLogout={() => {}} /></MemoryRouter>);
}

describe('Sidebar – Firmenkopf', () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(() => vi.unstubAllGlobals());

  it('ohne Firmendaten: Zeichen und „Business Central“', async () => {
    await zeigen({ company_name: null, logo_data: null });
    const name = screen.getByTestId('sidebar-firmenname');
    expect(name).toHaveTextContent('Business Central');
    expect(screen.getByTestId('sidebar-firmenlogo').tagName.toLowerCase()).toBe('svg');
  });

  it('mit Logo: nur das Bild, der Name steht nicht sichtbar daneben', async () => {
    const lang = 'Musterfolien Verpackungen und Folienhandel GmbH & Co. KG';
    logoGroesse(600, 160);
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
    // Unter einem breiten Logo steht nichts mehr (Entscheidung 2026-11-27).
    expect(screen.queryByText('Warenwirtschaft')).not.toBeInTheDocument();
    // Logo und Einklapp-Knopf stehen in einer Zeile.
    expect(bild.parentElement).toContainElement(screen.getByTestId('sidebar-toggle'));
  });

  it('quadratisches Logo: Bildzeichen mit dem Namen daneben', async () => {
    logoGroesse(256, 256);
    await zeigen({ company_name: 'Musterfolien GmbH', logo_data: LOGO });
    // Erst Logo geladen und Seitenverhaeltnis bekannt, dann gilt das Ergebnis.
    await waitFor(() => {
      expect(screen.getByTestId('sidebar-firmenlogo').tagName.toLowerCase()).toBe('img');
      expect(screen.getByTestId('sidebar-firmenname').className).not.toContain('sr-only');
    });
    const name = screen.getByTestId('sidebar-firmenname');
    expect(name).toHaveTextContent('Musterfolien GmbH');
    expect(name.className).toContain('line-clamp-2');
    const bild = screen.getByTestId('sidebar-firmenlogo');
    expect(bild.tagName.toLowerCase()).toBe('img');
    expect(bild).toHaveAttribute('src', LOGO);
    // Der Name steht sichtbar daneben, das Bild ist dann Schmuck.
    expect(bild).toHaveAttribute('alt', '');
  });

  it('ohne Logo, langer Name: zwei Zeilen statt gekürzt', async () => {
    await zeigen({ company_name: 'Sehr langer Firmenname GmbH & Co. KG', logo_data: null });
    const name = await screen.findByText('Sehr langer Firmenname GmbH & Co. KG');
    expect(name.className).toContain('line-clamp-2');
    expect(screen.getByTestId('sidebar-firmenlogo').tagName.toLowerCase()).toBe('svg');
  });
});

// Einstellungen → E-Mail (CLAUDE.md §5.9c): ein Eintrag für Anlagen und
// Signaturen (Reiter), direkt nach „Produkt“, sichtbar wie „Unternehmen“
// (die Route prüft das Modul).
describe('Sidebar – Einstellungen', () => {
  beforeEach(() => vi.clearAllMocks());

  async function einstellungen(pfad) {
    vi.resetModules();
    const apiClient = (await import('../utils/apiClient')).default;
    apiClient.get.mockResolvedValue({ data: {} });
    const Sidebar = (await import('./Sidebar')).default;
    const mitarbeiter = { id: 'm1', role: 'employee', permissions: {} };
    render(
      <MemoryRouter initialEntries={[pfad]}>
        <Sidebar user={mitarbeiter} onLogout={() => {}} />
      </MemoryRouter>,
    );
  }

  it('ein Eintrag „E-Mail“ direkt nach „Produkt“', async () => {
    await einstellungen('/settings/profile');
    const link = await screen.findByRole('link', { name: 'E-Mail' });
    expect(link).toHaveAttribute('href', '/settings/email');
    const namen = screen.getAllByRole('link').map((a) => a.textContent.trim());
    expect(namen[namen.indexOf('Produkt') + 1]).toBe('E-Mail');
    expect(namen).not.toContain('E-Mail-Anlagen');
    expect(namen).not.toContain('E-Mail-Signaturen');
  });

  it('„E-Mail“ ist auch mit ?tab=… aktiv', async () => {
    await einstellungen('/settings/email?tab=signaturen');
    const link = await screen.findByRole('link', { name: 'E-Mail' });
    expect(link.className).toContain('bg-[#86154B] text-white');
    expect(screen.getByRole('link', { name: 'Produkt' }).className).not.toContain('bg-[#86154B] text-white');
  });
});
