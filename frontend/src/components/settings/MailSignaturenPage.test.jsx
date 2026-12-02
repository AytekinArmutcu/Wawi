import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import MailSignaturenPage from './MailSignaturenPage';

// Einstellungen → E-Mail-Signaturen (CLAUDE.md §5.9c, „Mail-Signaturen“):
// drei Firmensignaturen, Speichern nur als Admin, Logo nur bei Änderung im
// Rumpf, Vorschau entprellt mit dem ungespeicherten Stand.

const TOAST = vi.fn();
vi.mock('../../hooks/use-toast', () => ({ useToast: () => ({ toast: TOAST }) }));
const bestaetigen = vi.fn(() => Promise.resolve(true));
vi.mock('../../hooks/useConfirm', () => ({ useConfirm: () => bestaetigen }));

const VORGABEN = {
  firma: 'Musterfolien GmbH',
  telefon: '+49 451 0',
  email: 'info@muster.de',
  website: 'www.muster.de',
  anschrift: 'Weg 1, 23552 Lübeck',
};

const signatur = (key, titel, belege, extra = {}) => ({
  key,
  titel,
  belege,
  aktiv: true,
  mit_person: true,
  bezeichnung: { de: '', en: '', tr: '' },
  firma: '',
  telefon: '',
  email: '',
  website: '',
  anschrift: '',
  zusatz: '',
  logo_data: null,
  logo_quelle: 'firma',
  vorgaben: VORGABEN,
  updated_at: null,
  ...extra,
});

const LISTE = [
  signatur('einkauf', 'Einkauf', 'Einkaufsanfrage, Bestellung', {
    bezeichnung: { de: 'Einkaufsabteilung', en: 'Purchasing department', tr: 'Satın alma departmanı' },
    telefon: '+49 451 880523-0',
    logo_quelle: 'vorgabe',
  }),
  signatur('verkauf', 'Verkauf', 'Angebot, Auftragsbestätigung', {
    bezeichnung: { de: 'Verkauf', en: '', tr: '' },
    logo_data: 'data:image/png;base64,iVBORw0KGgo=',
    logo_quelle: 'eigen',
  }),
  signatur('buchhaltung', 'Buchhaltung', 'Rechnung', { mit_person: false }),
];

const ADMIN = { id: 'a1', role: 'admin' };
const MITARBEITER = { id: 'm1', role: 'employee', permissions: { can_view_settings: true } };

const apiAttrappe = () => ({
  get: vi.fn().mockResolvedValue({ data: LISTE }),
  put: vi.fn((pfad, rumpf) => {
    const key = pfad.split('/').pop();
    const alt = LISTE.find((s) => s.key === key);
    const neu = { ...alt, ...rumpf };
    if ('logo_data' in rumpf) neu.logo_quelle = rumpf.logo_data ? 'eigen' : 'firma';
    return Promise.resolve({ data: neu });
  }),
  post: vi.fn().mockResolvedValue({ data: { html: '<p>Vorschau</p>' } }),
});

async function zeigen(user = ADMIN, apiClient = apiAttrappe()) {
  render(<MailSignaturenPage apiClient={apiClient} user={user} />);
  await waitFor(() => expect(screen.getByTestId('signatur-karte-einkauf')).toBeInTheDocument());
  return apiClient;
}

beforeEach(() => {
  TOAST.mockClear();
  bestaetigen.mockClear();
  bestaetigen.mockImplementation(() => Promise.resolve(true));
});
afterEach(() => vi.useRealTimers());

describe('MailSignaturenPage – Laden und Auswahl', () => {
  it('zeigt drei Karten mit Titel und Belegen, die erste gewählt', async () => {
    await zeigen();
    expect(screen.getByTestId('signatur-karte-einkauf')).toHaveTextContent('Einkauf');
    expect(screen.getByTestId('signatur-karte-einkauf')).toHaveTextContent('Einkaufsanfrage, Bestellung');
    expect(screen.getByTestId('signatur-karte-verkauf')).toHaveTextContent('Angebot, Auftragsbestätigung');
    expect(screen.getByTestId('signatur-karte-buchhaltung')).toHaveTextContent('Rechnung');
    expect(screen.getByTestId('signatur-karte-einkauf')).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByTestId('signatur-bezeichnung-de')).toHaveValue('Einkaufsabteilung');
    expect(screen.getByTestId('signatur-bezeichnung-tr')).toHaveValue('Satın alma departmanı');
    expect(screen.getByTestId('signatur-logo-quelle')).toHaveTextContent('Mitgeliefertes Logo');
  });

  it('Platzhalter kommen aus den Vorgaben', async () => {
    await zeigen();
    expect(screen.getByTestId('signatur-firma')).toHaveAttribute('placeholder', 'Musterfolien GmbH');
    expect(screen.getByTestId('signatur-website')).toHaveAttribute('placeholder', 'www.muster.de');
    expect(screen.getByTestId('signatur-telefon')).toHaveValue('+49 451 880523-0');
  });

  it('Wechsel der Karte zeigt deren Werte, ohne Änderungen ohne Rückfrage', async () => {
    await zeigen();
    fireEvent.click(screen.getByTestId('signatur-karte-verkauf'));
    await waitFor(() => expect(screen.getByTestId('signatur-bezeichnung-de')).toHaveValue('Verkauf'));
    expect(bestaetigen).not.toHaveBeenCalled();
    expect(screen.getByTestId('signatur-logo-quelle')).toHaveTextContent('Eigenes Logo');
    expect(screen.getByTestId('signatur-logo-bild')).toHaveAttribute('src', LISTE[1].logo_data);
    fireEvent.click(screen.getByTestId('signatur-karte-buchhaltung'));
    await waitFor(() => expect(screen.getByTestId('signatur-mit_person')).not.toBeChecked());
  });

  it('mit ungespeicherten Änderungen fragt der Wechsel nach; „Abbrechen“ bleibt stehen', async () => {
    bestaetigen.mockImplementation(() => Promise.resolve(false));
    await zeigen();
    fireEvent.change(screen.getByTestId('signatur-firma'), { target: { value: 'Neu GmbH' } });
    fireEvent.click(screen.getByTestId('signatur-karte-verkauf'));
    await waitFor(() => expect(bestaetigen).toHaveBeenCalled());
    expect(bestaetigen.mock.calls[0][0].description).toBe('Ungespeicherte Änderungen verwerfen?');
    expect(screen.getByTestId('signatur-firma')).toHaveValue('Neu GmbH');
    expect(screen.getByTestId('signatur-karte-einkauf')).toHaveAttribute('aria-pressed', 'true');
  });

  it('Ladefehler wird gemeldet', async () => {
    const apiClient = apiAttrappe();
    apiClient.get.mockRejectedValue({ response: { status: 500 } });
    render(<MailSignaturenPage apiClient={apiClient} user={ADMIN} />);
    await waitFor(() => expect(TOAST).toHaveBeenCalled());
    expect(TOAST.mock.calls[0][0].variant).toBe('destructive');
  });
});

describe('MailSignaturenPage – Speichern', () => {
  it('ohne Änderung gesperrt; mit Änderung PUT ohne logo_data', async () => {
    const apiClient = await zeigen();
    expect(screen.getByTestId('signatur-speichern')).toBeDisabled();
    fireEvent.change(screen.getByTestId('signatur-zusatz'), { target: { value: 'GF: Max Muster' } });
    expect(screen.getByTestId('signatur-zusatz-zaehler')).toHaveTextContent('14 / 1000');
    fireEvent.click(screen.getByTestId('signatur-speichern'));
    await waitFor(() => expect(apiClient.put).toHaveBeenCalled());
    const [pfad, rumpf] = apiClient.put.mock.calls[0];
    expect(pfad).toBe('/mail-signatures/einkauf');
    expect(rumpf).toEqual({
      aktiv: true,
      mit_person: true,
      bezeichnung: { de: 'Einkaufsabteilung', en: 'Purchasing department', tr: 'Satın alma departmanı' },
      firma: '',
      telefon: '+49 451 880523-0',
      email: '',
      website: '',
      anschrift: '',
      zusatz: 'GF: Max Muster',
    });
    expect('logo_data' in rumpf).toBe(false);
    await waitFor(() => expect(TOAST).toHaveBeenCalledWith(expect.objectContaining({ title: 'Signatur gespeichert' })));
    expect(screen.getByTestId('signatur-speichern')).toBeDisabled();
  });

  it('nach dem Hochladen geht das Logo als Data-URL mit', async () => {
    const apiClient = await zeigen();
    const datei = new globalThis.File([new Uint8Array([137, 80, 78, 71])], 'logo.png', { type: 'image/png' });
    fireEvent.change(screen.getByTestId('signatur-logo-input'), { target: { files: [datei] } });
    await waitFor(() => expect(screen.getByTestId('signatur-logo-bild')).toBeInTheDocument());
    expect(screen.getByTestId('signatur-logo-quelle')).toHaveTextContent('Eigenes Logo');
    fireEvent.click(screen.getByTestId('signatur-speichern'));
    await waitFor(() => expect(apiClient.put).toHaveBeenCalled());
    expect(apiClient.put.mock.calls[0][1].logo_data).toMatch(/^data:image\/png;base64,/);
  });

  it('„Eigenes Logo entfernen“ schickt logo_data: null', async () => {
    const apiClient = await zeigen();
    fireEvent.click(screen.getByTestId('signatur-karte-verkauf'));
    await waitFor(() => expect(screen.getByTestId('signatur-logo-entfernen')).toBeInTheDocument());
    fireEvent.click(screen.getByTestId('signatur-logo-entfernen'));
    expect(screen.queryByTestId('signatur-logo-bild')).not.toBeInTheDocument();
    fireEvent.click(screen.getByTestId('signatur-speichern'));
    await waitFor(() => expect(apiClient.put).toHaveBeenCalled());
    const rumpf = apiClient.put.mock.calls[0][1];
    expect('logo_data' in rumpf).toBe(true);
    expect(rumpf.logo_data).toBeNull();
  });

  it.each([
    ['falscher Typ', new globalThis.File(['<svg/>'], 'logo.svg', { type: 'image/svg+xml' })],
    ['zu groß', new globalThis.File([new Uint8Array(500 * 1024 + 1)], 'gross.png', { type: 'image/png' })],
  ])('%s wird abgelehnt, der Zustand bleibt', async (_name, datei) => {
    await zeigen();
    fireEvent.change(screen.getByTestId('signatur-logo-input'), { target: { files: [datei] } });
    await waitFor(() => expect(TOAST).toHaveBeenCalledWith(
      expect.objectContaining({ description: 'Nur PNG, JPEG oder GIF bis 500 KB.', variant: 'destructive' }),
    ));
    expect(screen.queryByTestId('signatur-logo-bild')).not.toBeInTheDocument();
    expect(screen.getByTestId('signatur-speichern')).toBeDisabled();
  });

  it('422 zeigt den Text des Servers', async () => {
    const apiClient = apiAttrappe();
    apiClient.put.mockRejectedValue({ response: { status: 422, data: { detail: 'Telefon: höchstens 60 Zeichen' } } });
    await zeigen(ADMIN, apiClient);
    fireEvent.change(screen.getByTestId('signatur-firma'), { target: { value: 'X' } });
    fireEvent.click(screen.getByTestId('signatur-speichern'));
    await waitFor(() => expect(TOAST).toHaveBeenCalledWith(
      expect.objectContaining({ description: 'Telefon: höchstens 60 Zeichen', variant: 'destructive' }),
    ));
  });

  it('Nicht-Admin: Felder gesperrt, Speichern gesperrt, Hinweis', async () => {
    const apiClient = await zeigen(MITARBEITER);
    expect(screen.getByTestId('signatur-nur-admin')).toHaveTextContent('Nur Administratoren können Signaturen ändern.');
    expect(screen.getByTestId('signatur-firma')).toBeDisabled();
    expect(screen.getByTestId('signatur-aktiv')).toBeDisabled();
    expect(screen.getByTestId('signatur-speichern')).toBeDisabled();
    expect(apiClient.put).not.toHaveBeenCalled();
  });

  it('„Firmenblock verwenden“ aus sperrt die Felder, nicht die zweite Checkbox', async () => {
    await zeigen();
    fireEvent.click(screen.getByTestId('signatur-aktiv'));
    expect(screen.getByTestId('signatur-aktiv')).not.toBeChecked();
    expect(screen.getByTestId('signatur-firma')).toBeDisabled();
    expect(screen.getByTestId('signatur-bezeichnung-de')).toBeDisabled();
    expect(screen.getByTestId('signatur-zusatz')).toBeDisabled();
    expect(screen.getByTestId('signatur-mit_person')).not.toBeDisabled();
    expect(screen.getByTestId('signatur-speichern')).not.toBeDisabled();
  });
});

describe('MailSignaturenPage – Vorschau', () => {
  it('entprellt, mit Sprache und ungespeichertem Stand; setzt srcDoc', async () => {
    vi.useFakeTimers();
    const apiClient = apiAttrappe();
    render(<MailSignaturenPage apiClient={apiClient} user={ADMIN} />);
    await act(async () => { await Promise.resolve(); });
    expect(screen.getByTestId('signatur-karte-einkauf')).toBeInTheDocument();

    await act(async () => { await vi.advanceTimersByTimeAsync(399); });
    expect(apiClient.post).not.toHaveBeenCalled();
    await act(async () => { await vi.advanceTimersByTimeAsync(1); });
    expect(apiClient.post).toHaveBeenCalledTimes(1);
    expect(apiClient.post.mock.calls[0][0]).toBe('/mail-signatures/einkauf/preview');
    expect(apiClient.post.mock.calls[0][1].language).toBe('de');
    expect(screen.getByTestId('signatur-vorschau')).toHaveAttribute('srcdoc', '<p>Vorschau</p>');
    expect(screen.getByTestId('signatur-vorschau')).toHaveAttribute('sandbox', '');

    // Mehrere Änderungen kurz hintereinander: ein Aufruf.
    fireEvent.change(screen.getByTestId('signatur-firma'), { target: { value: 'A' } });
    await act(async () => { await vi.advanceTimersByTimeAsync(200); });
    fireEvent.change(screen.getByTestId('signatur-firma'), { target: { value: 'AB' } });
    await act(async () => { await vi.advanceTimersByTimeAsync(400); });
    expect(apiClient.post).toHaveBeenCalledTimes(2);
    expect(apiClient.post.mock.calls[1][1].firma).toBe('AB');
    expect('logo_data' in apiClient.post.mock.calls[1][1]).toBe(false);

    fireEvent.click(screen.getByTestId('signatur-sprache-tr'));
    await act(async () => { await vi.advanceTimersByTimeAsync(400); });
    expect(apiClient.post).toHaveBeenCalledTimes(3);
    expect(apiClient.post.mock.calls[2][1].language).toBe('tr');
  });

  it('Fehler der Vorschau als rote Zeile, nicht als Toast', async () => {
    const apiClient = apiAttrappe();
    apiClient.post.mockRejectedValue({ response: { status: 422, data: { detail: 'Zusatz: höchstens 1000 Zeichen' } } });
    await zeigen(ADMIN, apiClient);
    await waitFor(() => expect(screen.getByTestId('signatur-vorschau-fehler'))
      .toHaveTextContent('Zusatz: höchstens 1000 Zeichen'), { timeout: 2000 });
    expect(TOAST).not.toHaveBeenCalled();
  });
});

// Als Reiter in Einstellungen → E-Mail (`eingebettet`): ohne eigene
// Überschrift, der erklärende Satz bleibt.
describe('MailSignaturenPage – eingebettet', () => {
  it('ohne `eingebettet` mit Überschrift', async () => {
    await zeigen();
    expect(screen.getByRole('heading', { level: 1, name: 'E-Mail-Signaturen' })).toBeInTheDocument();
  });

  it('mit `eingebettet` ohne <h1>, der Satz bleibt', async () => {
    render(<MailSignaturenPage apiClient={apiAttrappe()} user={ADMIN} eingebettet />);
    await waitFor(() => expect(screen.getByTestId('signatur-karte-einkauf')).toBeInTheDocument());
    expect(screen.queryByRole('heading', { level: 1 })).not.toBeInTheDocument();
    expect(screen.getByText(/Der Firmenblock unter Ihren Mails/)).toBeInTheDocument();
  });
});
