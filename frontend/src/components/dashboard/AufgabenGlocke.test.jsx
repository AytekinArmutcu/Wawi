import { act, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import AufgabenGlocke, { standText, zahlText } from './AufgabenGlocke';
import { INTERVALL_MS, MINDESTABSTAND_MS } from './useAufgabenGlocke';
import useDashboard from './useDashboard';
import { AUFGABEN_NEU, SPEICHER_NUR_MEINE } from './speicher';
import { Toaster } from '../ui/toaster';

// Die Glocke im Kopf (seit 2026-12-03, CLAUDE.md §5.8): dringende Aufgaben aus
// `GET /dashboard/glocke`, Zahl an der Glocke, Liste je Bereich im Fenster.

const ANTWORT = {
  stand: '2026-12-03T08:05:00+00:00',
  nur_meine: true,
  anzahl: 9,
  bereiche: [
    { bereich: 'verkauf', eintraege: [
      { schluessel: 'angebote_nachfassen', titel: 'Angebote nachfassen', anzahl: 2, betrag: 1000, hinweis: null },
    ] },
    { bereich: 'einkauf', eintraege: [
      { schluessel: 'bestellentwuerfe', titel: 'Bestellentwürfe', anzahl: 3, betrag: null, hinweis: null },
      { schluessel: 'lieferungen_ueberfaellig', titel: 'Lieferungen überfällig', anzahl: 0, betrag: null, hinweis: null },
    ] },
    { bereich: 'lager', eintraege: [
      { schluessel: 'bereit_zur_abholung', titel: 'Im Warenausgang, nicht abgeholt', anzahl: 4, betrag: null, hinweis: null },
    ] },
  ],
};

const fehler = (status) => Object.assign(new Error(`HTTP ${status}`), { response: { status } });

/** `get` liefert der Reihe nach die Antworten, die letzte bleibt. Ein Error wird abgelehnt. */
const api = (...antworten) => {
  let i = 0;
  return {
    get: vi.fn(() => {
      const wert = antworten[Math.min(i, antworten.length - 1)];
      i += 1;
      return wert instanceof Error ? Promise.reject(wert) : Promise.resolve({ data: wert });
    }),
  };
};

function Ort() {
  const ort = useLocation();
  const navigate = useNavigate();
  return (
    <div>
      <p data-testid="ort">{ort.pathname}</p>
      <button type="button" onClick={() => navigate('/customers')}>zu Kunden</button>
      <button type="button" onClick={() => navigate('/stock')}>zum Lager</button>
    </div>
  );
}

const zeigen = (client, { mobil = false, pfad = '/customers' } = {}) => render(
  <MemoryRouter initialEntries={[pfad]}>
    <AufgabenGlocke apiClient={client} mobil={mobil} />
    <Routes>
      <Route path="*" element={<Ort />} />
    </Routes>
    <Toaster />
  </MemoryRouter>,
);

const oeffnen = async () => {
  fireEvent.click(screen.getByTestId('aufgaben-glocke'));
  return screen.findByTestId('aufgaben-glocke-fenster');
};

const flush = () => act(async () => {});

let sichtbarkeit = 'visible';

beforeEach(() => {
  sichtbarkeit = 'visible';
  Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => sichtbarkeit });
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  window.localStorage.clear();
});

describe('zahlText und standText', () => {
  it('keine Zahl bei 0, über 99 „99+“', () => {
    expect(zahlText(0)).toBe('');
    expect(zahlText(undefined)).toBe('');
    expect(zahlText(1)).toBe('1');
    expect(zahlText(99)).toBe('99');
    expect(zahlText(100)).toBe('99+');
  });

  it('Stand als HH:MM, leer ohne lesbaren Wert', () => {
    expect(standText('2026-12-03T08:05:00+00:00')).toMatch(/^\d{2}:\d{2}$/);
    expect(standText('kaputt')).toBe('');
    expect(standText(null)).toBe('');
  });
});

describe('Glocke: Zahl', () => {
  it('zeigt die Summe in Markenfarbe und nennt sie im aria-label', async () => {
    zeigen(api(ANTWORT));
    const zahl = await screen.findByTestId('aufgaben-glocke-zahl');
    expect(zahl).toHaveTextContent('9');
    expect(zahl.className).toContain('bg-[#86154B]');
    expect(zahl.className).toContain('text-white');
    expect(screen.getByTestId('aufgaben-glocke')).toHaveAttribute('aria-label', 'Aufgaben (9)');
  });

  it('über 99 steht „99+“', async () => {
    zeigen(api({ ...ANTWORT, anzahl: 250 }));
    expect(await screen.findByTestId('aufgaben-glocke-zahl')).toHaveTextContent('99+');
    expect(screen.getByTestId('aufgaben-glocke')).toHaveAttribute('aria-label', 'Aufgaben (250)');
  });

  it('bei 0 keine Zahl, im Fenster „Nichts zu erledigen“', async () => {
    zeigen(api({ stand: ANTWORT.stand, nur_meine: true, anzahl: 0, bereiche: [] }));
    await waitFor(() => expect(screen.getByTestId('aufgaben-glocke'))
      .toHaveAttribute('aria-label', 'Aufgaben (0)'));
    expect(screen.queryByTestId('aufgaben-glocke-zahl')).not.toBeInTheDocument();
    await oeffnen();
    expect(screen.getByTestId('aufgaben-glocke-leer')).toHaveTextContent('Nichts zu erledigen');
  });
});

describe('Glocke: Fenster', () => {
  it('Gruppen je Bereich, nur Zeilen mit Anzahl, Stand und Link zum Dashboard', async () => {
    zeigen(api(ANTWORT));
    await screen.findByTestId('aufgaben-glocke-zahl');
    const fenster = await oeffnen();
    expect(fenster).toHaveTextContent('Zu erledigen');
    expect(fenster).toHaveTextContent(`Stand ${standText(ANTWORT.stand)}`);
    expect(screen.getByTestId('aufgaben-gruppe-verkauf')).toHaveTextContent('Verkauf · nur meine');
    expect(screen.getByTestId('aufgaben-gruppe-einkauf')).toHaveTextContent('Einkauf');
    expect(screen.getByTestId('aufgaben-gruppe-lager')).toHaveTextContent('Lager & Logistik');
    expect(screen.getByTestId('aufgaben-zeile-bestellentwuerfe')).toHaveTextContent('Bestellentwürfe3');
    expect(screen.queryByTestId('aufgaben-zeile-lieferungen_ueberfaellig')).not.toBeInTheDocument();
    expect(screen.getByTestId('aufgaben-zeile-angebote_nachfassen')).toHaveAttribute('href', '/sales/quotes');
    expect(screen.getByTestId('aufgaben-glocke-dashboard')).toHaveAttribute('href', '/dashboard');
  });

  it('ein Klick auf eine Zeile navigiert und schließt das Fenster', async () => {
    zeigen(api(ANTWORT));
    await screen.findByTestId('aufgaben-glocke-zahl');
    await oeffnen();
    fireEvent.click(screen.getByTestId('aufgaben-zeile-bereit_zur_abholung'));
    await waitFor(() => expect(screen.getByTestId('ort')).toHaveTextContent('/stock'));
    await waitFor(() => expect(screen.queryByTestId('aufgaben-glocke-fenster')).not.toBeInTheDocument());
  });

  it('„Zum Dashboard“ navigiert und schließt', async () => {
    zeigen(api(ANTWORT));
    await screen.findByTestId('aufgaben-glocke-zahl');
    await oeffnen();
    fireEvent.click(screen.getByTestId('aufgaben-glocke-dashboard'));
    await waitFor(() => expect(screen.getByTestId('ort')).toHaveTextContent('/dashboard'));
    await waitFor(() => expect(screen.queryByTestId('aufgaben-glocke-fenster')).not.toBeInTheDocument());
  });

  it('mobil nimmt das Fenster fast die volle Breite ein', async () => {
    zeigen(api(ANTWORT), { mobil: true });
    await screen.findByTestId('aufgaben-glocke-zahl');
    const fenster = await oeffnen();
    expect(fenster.className).toContain('w-[calc(100vw-1.5rem)]');
    expect(fenster.className).toContain('max-w-[calc(100vw-1.5rem)]');
  });

  it('Ladefehler: kleiner Hinweis mit „Erneut versuchen“, kein Toast', async () => {
    const client = api(fehler(500), ANTWORT);
    zeigen(client);
    await waitFor(() => expect(client.get).toHaveBeenCalledTimes(1));
    await flush();
    expect(screen.queryByText(/nicht geladen/)).not.toBeInTheDocument(); // kein Toast
    expect(screen.queryByTestId('aufgaben-glocke-zahl')).not.toBeInTheDocument();

    await oeffnen();
    expect(screen.getByTestId('aufgaben-glocke-fehler'))
      .toHaveTextContent('Aufgaben konnten nicht geladen werden');
    expect(screen.getAllByText(/nicht geladen/)).toHaveLength(1);
    fireEvent.click(screen.getByTestId('aufgaben-glocke-erneut'));
    expect(await screen.findByTestId('aufgaben-zeile-bestellentwuerfe')).toBeInTheDocument();
    expect(client.get).toHaveBeenCalledTimes(2);
    expect(screen.queryByTestId('aufgaben-glocke-fehler')).not.toBeInTheDocument();
  });
});

describe('Glocke: „Nur meine“ aus dem Dashboard', () => {
  const param = (client, i = 0) => client.get.mock.calls[i][1].params.nur_meine;

  it('Vorgabe „Nur meine“', async () => {
    const client = api(ANTWORT);
    zeigen(client);
    await waitFor(() => expect(client.get).toHaveBeenCalled());
    expect(client.get.mock.calls[0][0]).toBe('/dashboard/glocke');
    expect(param(client)).toBe(true);
  });

  it('gemerktes „Alle“ zählt alle, Überschrift sagt es', async () => {
    window.localStorage.setItem(SPEICHER_NUR_MEINE, 'false');
    const client = api({ ...ANTWORT, nur_meine: false });
    zeigen(client);
    await screen.findByTestId('aufgaben-glocke-zahl');
    expect(param(client)).toBe(false);
    await oeffnen();
    expect(screen.getByTestId('aufgaben-gruppe-verkauf')).toHaveTextContent('Verkauf · alle');
  });

  it('kaputter Speicher: Vorgabe statt Fehler', async () => {
    vi.spyOn(window.Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('gesperrt'); });
    const client = api(ANTWORT);
    zeigen(client);
    await screen.findByTestId('aufgaben-glocke-zahl');
    expect(param(client)).toBe(true);
  });

  it('das Ereignis vom Dashboard lädt sofort neu, mit der neuen Wahl', async () => {
    const client = api(ANTWORT);
    zeigen(client);
    await screen.findByTestId('aufgaben-glocke-zahl');
    window.localStorage.setItem(SPEICHER_NUR_MEINE, 'false');
    act(() => { window.dispatchEvent(new window.Event(AUFGABEN_NEU)); });
    await waitFor(() => expect(client.get).toHaveBeenCalledTimes(2));
    expect(param(client, 1)).toBe(false);
  });

  it('das Dashboard meldet das Umschalten', async () => {
    const hoerer = vi.fn();
    window.addEventListener(AUFGABEN_NEU, hoerer);
    const client = { get: vi.fn(() => Promise.resolve({ data: { bereiche: [] } })) };
    const toast = vi.fn(); // fest, sonst laedt der Hook bei jedem Rendern neu
    const { result } = renderHook(() => useDashboard({ apiClient: client, toast }));
    await flush();
    act(() => result.current.setzeNurMeine(false));
    window.removeEventListener(AUFGABEN_NEU, hoerer);
    expect(hoerer).toHaveBeenCalledTimes(1);
    expect(window.localStorage.getItem(SPEICHER_NUR_MEINE)).toBe('false');
  });
});

describe('Glocke: wann geladen wird', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] });
    vi.setSystemTime(new Date('2026-12-03T09:00:00Z'));
  });

  it('Seitenwechsel lädt höchstens alle 30 s', async () => {
    const client = api(ANTWORT);
    zeigen(client);
    await flush();
    expect(client.get).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByText('zum Lager'));
    await flush();
    expect(client.get).toHaveBeenCalledTimes(1); // zu früh

    act(() => { vi.advanceTimersByTime(MINDESTABSTAND_MS); });
    fireEvent.click(screen.getByText('zu Kunden'));
    await flush();
    expect(client.get).toHaveBeenCalledTimes(2);
  });

  it('alle 5 Minuten', async () => {
    const client = api(ANTWORT);
    zeigen(client);
    await flush();
    act(() => { vi.advanceTimersByTime(INTERVALL_MS); });
    await flush();
    expect(client.get).toHaveBeenCalledTimes(2);
  });

  it('verborgener Tab lädt nicht, sichtbar wird nachgeholt', async () => {
    sichtbarkeit = 'hidden';
    const client = api(ANTWORT);
    zeigen(client);
    await flush();
    expect(client.get).not.toHaveBeenCalled();

    act(() => { vi.advanceTimersByTime(INTERVALL_MS * 2); });
    fireEvent.click(screen.getByText('zum Lager'));
    await flush();
    expect(client.get).not.toHaveBeenCalled();

    sichtbarkeit = 'visible';
    act(() => { document.dispatchEvent(new window.Event('visibilitychange')); });
    await flush();
    expect(client.get).toHaveBeenCalledTimes(1);
  });
});
