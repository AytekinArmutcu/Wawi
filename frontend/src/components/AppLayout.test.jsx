import { act, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useNavigate } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// Seitenrahmen der angemeldeten Seiten (CLAUDE.md §7).
//
// * „<main> ist positioniert“ (seit 2026-12-01): Ohne `relative` hängen die
//   unsichtbaren Radix-Hilfsfelder an der ganzen Seite und es entstehen zwei
//   Scrollbalken. Bis 2026-12-02 prüfte das ein Test im Quelltext von App.js,
//   seit der Rahmen eine eigene Komponente ist, wird er gerendert.
// * „Schmale Bildschirme“ (seit 2026-12-02): unter 768 px ist die
//   Seitenleiste ein Overlay hinter dem Menüknopf, geschlossen beim Start;
//   ab 768 px bleibt alles wie vorher.

vi.mock('../utils/apiClient', () => ({
  default: { get: vi.fn(() => Promise.resolve({ data: {} })) },
}));

const NUTZER = { id: 'u1', role: 'admin', first_name: 'Anna', last_name: 'Admin', permissions: {} };

function bildschirm(breite) {
  let aktuell = breite;
  const hoerer = new Set();
  const mql = {
    media: '(min-width: 768px)',
    get matches() { return aktuell >= 768; },
    addEventListener: (_typ, f) => hoerer.add(f),
    removeEventListener: (_typ, f) => hoerer.delete(f),
  };
  const abfrage = vi.fn(() => mql);
  vi.stubGlobal('matchMedia', abfrage);
  window.matchMedia = abfrage;
  return {
    breite(neu) {
      aktuell = neu;
      act(() => hoerer.forEach((f) => f({ matches: mql.matches })));
    },
  };
}

// Ein Knopf auf der Seite, der ohne Menü navigiert (wie „Zurück“ im Browser).
function Seite({ name }) {
  const navigate = useNavigate();
  return (
    <div>
      <p data-testid="seite">{name}</p>
      <button type="button" onClick={() => navigate('/customers')}>woanders hin</button>
    </div>
  );
}

async function zeigen(pfad = '/') {
  const AppLayout = (await import('./AppLayout')).default;
  const rahmen = (name) => (
    <AppLayout user={NUTZER} onLogout={() => {}}>
      <Seite name={name} />
    </AppLayout>
  );
  render(
    <MemoryRouter initialEntries={[pfad]}>
      <Routes>
        <Route path="/" element={rahmen('Dashboard')} />
        <Route path="/stock" element={rahmen('Lager')} />
        <Route path="/customers" element={rahmen('Kunden')} />
        <Route path="/sales/quotes" element={rahmen('Angebote')} />
      </Routes>
    </MemoryRouter>,
  );
}

const overlay = () => screen.queryByTestId('seitenleiste-overlay');

describe('Seitenrahmen – <main> ist positioniert', () => {
  afterEach(() => vi.unstubAllGlobals());

  it.each([[1440], [390]])('bei %i px: <main> trägt relative und scrollt', async (breite) => {
    bildschirm(breite);
    await zeigen();
    const main = screen.getByTestId('seiteninhalt');
    expect(main.tagName.toLowerCase()).toBe('main');
    expect(main.className).toMatch(/\brelative\b/);
    expect(main.className).toMatch(/\boverflow-y-auto\b/);
  });
});

describe('Seitenrahmen – Desktop (ab 768 px) unverändert', () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(() => vi.unstubAllGlobals());

  it('Seitenleiste im Fluss mit Einklapp-Knopf, kein Menüknopf, kein Overlay', async () => {
    bildschirm(1440);
    await zeigen();
    expect(screen.getByRole('navigation')).toBeInTheDocument();
    expect(screen.getByTestId('sidebar-toggle')).toBeInTheDocument();
    expect(screen.queryByTestId('menue-knopf')).not.toBeInTheDocument();
    expect(screen.queryByTestId('kopf-mobil')).not.toBeInTheDocument();
    expect(overlay()).not.toBeInTheDocument();
    expect(screen.queryByTestId('seitenleiste-hintergrund')).not.toBeInTheDocument();
    // Suchfeld 288 px breit wie bisher, Inhalt mit p-6.
    expect(screen.getByTestId('global-search').className).toContain('w-72');
    expect(screen.getByTestId('seiteninhalt').className).toMatch(/\bp-6\b/);
  });

  it('Einklappen geht weiter: Namen weg, Symbole bleiben', async () => {
    bildschirm(1440);
    await zeigen();
    expect(screen.getByRole('link', { name: 'Dashboard' })).toBeInTheDocument();
    fireEvent.click(screen.getByTestId('sidebar-toggle'));
    expect(within(screen.getByRole('navigation')).queryByText('Dashboard')).not.toBeInTheDocument();
    expect(screen.getByTitle('Dashboard')).toBeInTheDocument();
  });

  it('genau 768 px ist schon Desktop', async () => {
    bildschirm(768);
    await zeigen();
    expect(screen.getByTestId('sidebar-toggle')).toBeInTheDocument();
    expect(screen.queryByTestId('menue-knopf')).not.toBeInTheDocument();
  });
});

describe('Seitenrahmen – schmal (unter 768 px)', () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(() => vi.unstubAllGlobals());

  it('startet ohne Seitenleiste, mit Menüknopf und Suchfeld über die ganze Breite', async () => {
    bildschirm(390);
    await zeigen();
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument();
    expect(overlay()).not.toBeInTheDocument();
    expect(screen.queryByTestId('sidebar-toggle')).not.toBeInTheDocument();
    const knopf = screen.getByTestId('menue-knopf');
    expect(knopf).toHaveAttribute('aria-label', 'Menü öffnen');
    expect(knopf).toHaveAttribute('aria-expanded', 'false');
    expect(knopf).toHaveAttribute('aria-controls', 'seitenleiste');
    expect(screen.getByTestId('global-search').className).toContain('w-full');
    expect(screen.getByTestId('global-search').className).not.toContain('w-72');
    expect(screen.getByTestId('seiteninhalt').className).toMatch(/\bp-4\b/);
    expect(screen.getByTestId('seiteninhalt').className).not.toMatch(/\bp-6\b/);
    expect(screen.getByTestId('seite')).toHaveTextContent('Dashboard');
  });

  it('Menüknopf öffnet das Overlay mit Namen, Hintergrund und Fokus auf „Menü schließen“', async () => {
    bildschirm(390);
    await zeigen();
    fireEvent.click(screen.getByTestId('menue-knopf'));
    const leiste = overlay();
    expect(leiste).toBeInTheDocument();
    expect(leiste).toHaveAttribute('id', 'seitenleiste');
    expect(leiste).toHaveAttribute('role', 'dialog');
    expect(leiste).toHaveAttribute('aria-modal', 'true');
    expect(leiste.className).toMatch(/\bfixed\b/);
    expect(screen.getByTestId('seitenleiste-hintergrund')).toBeInTheDocument();
    expect(screen.getByTestId('menue-knopf')).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByRole('link', { name: 'Dashboard' })).toBeInTheDocument();
    // Kein Einklappen im Overlay, stattdessen „Menü schließen“ mit Fokus.
    expect(screen.queryByTestId('sidebar-toggle')).not.toBeInTheDocument();
    expect(screen.getByTestId('sidebar-schliessen')).toHaveFocus();
  });

  it('„Menü schließen“ schließt und gibt den Fokus an den Menüknopf zurück', async () => {
    bildschirm(390);
    await zeigen();
    fireEvent.click(screen.getByTestId('menue-knopf'));
    fireEvent.click(screen.getByTestId('sidebar-schliessen'));
    expect(overlay()).not.toBeInTheDocument();
    expect(screen.getByTestId('menue-knopf')).toHaveFocus();
  });

  it('Escape schließt', async () => {
    bildschirm(390);
    await zeigen();
    fireEvent.click(screen.getByTestId('menue-knopf'));
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(overlay()).not.toBeInTheDocument();
    expect(screen.getByTestId('menue-knopf')).toHaveFocus();
  });

  it('ein Klick neben das Menü schließt', async () => {
    bildschirm(390);
    await zeigen();
    fireEvent.click(screen.getByTestId('menue-knopf'));
    fireEvent.click(screen.getByTestId('seitenleiste-hintergrund'));
    expect(overlay()).not.toBeInTheDocument();
  });

  it('ein Link führt zur Seite und schließt das Menü', async () => {
    bildschirm(390);
    await zeigen();
    fireEvent.click(screen.getByTestId('menue-knopf'));
    fireEvent.click(screen.getByRole('link', { name: 'Lager' }));
    expect(screen.getByTestId('seite')).toHaveTextContent('Lager');
    expect(overlay()).not.toBeInTheDocument();
  });

  it('auch ein Link auf die aktuelle Seite schließt', async () => {
    bildschirm(390);
    await zeigen('/stock');
    fireEvent.click(screen.getByTestId('menue-knopf'));
    fireEvent.click(screen.getByRole('link', { name: 'Lager' }));
    expect(screen.getByTestId('seite')).toHaveTextContent('Lager');
    expect(overlay()).not.toBeInTheDocument();
  });

  it('Untermenüs klappen im Overlay auf, ein Unterpunkt navigiert und schließt', async () => {
    bildschirm(390);
    await zeigen();
    fireEvent.click(screen.getByTestId('menue-knopf'));
    fireEvent.click(screen.getByRole('button', { name: 'Verkauf' }));
    fireEvent.click(screen.getByRole('link', { name: 'Angebote' }));
    expect(screen.getByTestId('seite')).toHaveTextContent('Angebote');
    expect(overlay()).not.toBeInTheDocument();
  });

  it('ein Seitenwechsel ohne Menü schließt es ebenfalls', async () => {
    bildschirm(390);
    await zeigen();
    fireEvent.click(screen.getByTestId('menue-knopf'));
    // Das Overlay liegt über der Seite; hier wird nur der Seitenwechsel
    // nachgestellt (z. B. „Zurück“ im Browser).
    fireEvent.click(screen.getByText('woanders hin'));
    expect(screen.getByTestId('seite')).toHaveTextContent('Kunden');
    expect(overlay()).not.toBeInTheDocument();
  });
});

describe('Seitenrahmen – Wechsel der Breite', () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(() => vi.unstubAllGlobals());

  it('breit werden schließt das Overlay, die Leiste steht wieder im Fluss', async () => {
    const fenster = bildschirm(390);
    await zeigen();
    fireEvent.click(screen.getByTestId('menue-knopf'));
    expect(overlay()).toBeInTheDocument();
    fenster.breite(1440);
    expect(overlay()).not.toBeInTheDocument();
    expect(screen.getByTestId('sidebar-toggle')).toBeInTheDocument();
    expect(screen.queryByTestId('menue-knopf')).not.toBeInTheDocument();
    // Wieder schmal: startet geschlossen, nicht im alten Zustand.
    fenster.breite(390);
    expect(overlay()).not.toBeInTheDocument();
    expect(screen.getByTestId('menue-knopf')).toHaveAttribute('aria-expanded', 'false');
  });

  it('ein auf dem Desktop eingeklapptes Menü zeigt im Overlay trotzdem die Namen', async () => {
    const fenster = bildschirm(1440);
    await zeigen();
    fireEvent.click(screen.getByTestId('sidebar-toggle'));
    expect(within(screen.getByRole('navigation')).queryByText('Dashboard')).not.toBeInTheDocument();
    fenster.breite(390);
    fireEvent.click(screen.getByTestId('menue-knopf'));
    expect(screen.getByRole('link', { name: 'Dashboard' })).toBeInTheDocument();
    expect(screen.getByText('Abmelden')).toBeInTheDocument();
  });
});
