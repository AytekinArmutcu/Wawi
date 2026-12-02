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

const apiAttrappe = ({ mitarbeiterHtml = false } = {}) => ({
  get: vi.fn((pfad) => Promise.resolve({
    data: pfad === '/mail-signature-options' ? { mitarbeiter_html: mitarbeiterHtml } : LISTE,
  })),
  put: vi.fn((pfad, rumpf) => {
    if (pfad === '/mail-signature-options') return Promise.resolve({ data: { ...rumpf } });
    const key = pfad.split('/').pop();
    const alt = LISTE.find((s) => s.key === key);
    const neu = { ...alt, ...rumpf, html_entfernt: [] };
    if ('logo_data' in rumpf) neu.logo_quelle = rumpf.logo_data ? 'eigen' : 'firma';
    return Promise.resolve({ data: neu });
  }),
  post: vi.fn().mockResolvedValue({ data: { html: '<p>Vorschau</p>', entfernt: [] } }),
});

/** Die PUT-Aufrufe auf eine Signatur (ohne den Optionen-Schalter). */
const signaturPuts = (apiClient) => apiClient.put.mock.calls.filter(([pfad]) => pfad.startsWith('/mail-signatures/'));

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
      modus: 'felder',
      html: '',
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

// Eigenes HTML (CLAUDE.md §5.9c, „Eigenes HTML“): Umschalter „Gestaltung“,
// Textarea statt Felder, Platzhalter an der Cursorposition, Hinweis auf das
// beim Bereinigen Entfernte, Schalter für das HTML der Mitarbeiter.
describe('MailSignaturenPage – eigenes HTML', () => {
  it('Moduswechsel zeigt die Textarea statt der Felder; die Werte bleiben eingeklappt erhalten', async () => {
    await zeigen();
    expect(screen.getByTestId('signatur-modus-felder')).toHaveAttribute('aria-pressed', 'true');
    expect(screen.queryByTestId('signatur-html')).not.toBeInTheDocument();
    fireEvent.click(screen.getByTestId('signatur-modus-html'));
    expect(screen.getByTestId('signatur-modus-html')).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByTestId('signatur-html')).toBeInTheDocument();
    expect(screen.queryByTestId('signatur-zusatz')).not.toBeInTheDocument();
    expect(screen.queryByTestId('signatur-email')).not.toBeInTheDocument();
    // Werte für die Platzhalter: eingeklappt, aber mit dem bisherigen Stand.
    const werte = screen.getByTestId('signatur-platzhalter-werte');
    expect(werte.tagName).toBe('DETAILS');
    expect(werte).not.toHaveAttribute('open');
    expect(screen.getByTestId('signatur-telefon')).toHaveValue('+49 451 880523-0');
    expect(screen.getByTestId('signatur-bezeichnung-de')).toHaveValue('Einkaufsabteilung');
    // Logo bleibt in beiden Modi.
    expect(screen.getByTestId('signatur-logo-quelle')).toBeInTheDocument();
    fireEvent.change(screen.getByTestId('signatur-html'), { target: { value: '<b>Hallo</b>' } });
    expect(screen.getByTestId('signatur-html-zaehler')).toHaveTextContent('12 / 20.000');
  });

  it('Umschalter ist gesperrt, solange „Firmenblock verwenden“ aus ist', async () => {
    await zeigen();
    fireEvent.click(screen.getByTestId('signatur-aktiv'));
    expect(screen.getByTestId('signatur-modus-html')).toBeDisabled();
  });

  it('PUT- und Vorschau-Rumpf enthalten modus und html', async () => {
    vi.useFakeTimers();
    const apiClient = apiAttrappe();
    render(<MailSignaturenPage apiClient={apiClient} user={ADMIN} />);
    await act(async () => { await Promise.resolve(); });
    await act(async () => { await vi.advanceTimersByTimeAsync(400); });
    expect(apiClient.post.mock.calls[0][1]).toEqual(expect.objectContaining({ modus: 'felder', html: '' }));

    fireEvent.click(screen.getByTestId('signatur-modus-html'));
    fireEvent.change(screen.getByTestId('signatur-html'), { target: { value: '<p>{{name}}</p>' } });
    await act(async () => { await vi.advanceTimersByTimeAsync(400); });
    const letzte = apiClient.post.mock.calls.at(-1)[1];
    expect(letzte).toEqual(expect.objectContaining({ modus: 'html', html: '<p>{{name}}</p>', language: 'de' }));

    fireEvent.click(screen.getByTestId('signatur-speichern'));
    await act(async () => { await Promise.resolve(); });
    const puts = signaturPuts(apiClient);
    expect(puts).toHaveLength(1);
    expect(puts[0][1]).toEqual(expect.objectContaining({ modus: 'html', html: '<p>{{name}}</p>' }));
  });

  it('Platzhalter-Klick fügt an der Cursorposition ein', async () => {
    await zeigen();
    fireEvent.click(screen.getByTestId('signatur-modus-html'));
    const feld = screen.getByTestId('signatur-html');
    fireEvent.change(feld, { target: { value: '<p></p>' } });
    feld.setSelectionRange(3, 3);
    fireEvent.click(screen.getByTestId('platzhalter-funktion'));
    expect(screen.getByTestId('signatur-html')).toHaveValue('<p>{{funktion}}</p>');
    // Markierter Text wird ersetzt; {{logo}} kommt gleich als Bild.
    const feld2 = screen.getByTestId('signatur-html');
    feld2.setSelectionRange(3, 15);
    fireEvent.click(screen.getByTestId('platzhalter-logo'));
    expect(screen.getByTestId('signatur-html')).toHaveValue('<p><img src="{{logo}}"></p>');
  });

  it('`entfernt` aus der Vorschau wird angezeigt', async () => {
    const apiClient = apiAttrappe();
    apiClient.post.mockResolvedValue({ data: { html: '<p>x</p>', entfernt: ['script (1)', 'externes Bild (2)'] } });
    await zeigen(ADMIN, apiClient);
    fireEvent.click(screen.getByTestId('signatur-modus-html'));
    await waitFor(() => expect(screen.getByTestId('signatur-html-entfernt'))
      .toHaveTextContent('Beim Bereinigen entfernt: script (1), externes Bild (2)'), { timeout: 2000 });
  });

  it('nach dem Speichern: bereinigtes HTML aus der Antwort und `html_entfernt` als Hinweis', async () => {
    const apiClient = apiAttrappe();
    apiClient.put.mockImplementation((pfad, rumpf) => Promise.resolve({
      data: { ...LISTE[0], ...rumpf, html: '<b>sauber</b>', html_entfernt: ['script (1)'] },
    }));
    await zeigen(ADMIN, apiClient);
    fireEvent.click(screen.getByTestId('signatur-modus-html'));
    fireEvent.change(screen.getByTestId('signatur-html'), {
      target: { value: '<b>sauber</b><script>alert(1)</script>' },
    });
    fireEvent.click(screen.getByTestId('signatur-speichern'));
    await waitFor(() => expect(screen.getByTestId('signatur-html')).toHaveValue('<b>sauber</b>'));
    expect(screen.getByTestId('signatur-html-entfernt')).toHaveTextContent('script (1)');
    expect(screen.getByTestId('signatur-speichern')).toBeDisabled();
    // Die folgende Vorschau (ohne Fund) löscht die Meldung des Speicherns nicht.
    await waitFor(() => expect(apiClient.post.mock.calls.at(-1)[1].html).toBe('<b>sauber</b>'), { timeout: 2000 });
    expect(screen.getByTestId('signatur-html-entfernt')).toHaveTextContent('script (1)');
  });
});

describe('MailSignaturenPage – Schalter für Mitarbeiter-HTML', () => {
  it('lädt den Stand und speichert beim Umschalten sofort', async () => {
    const apiClient = await zeigen();
    const schalter = screen.getByTestId('signatur-option-mitarbeiter-html');
    await waitFor(() => expect(schalter).not.toBeDisabled());
    expect(schalter).not.toBeChecked();
    fireEvent.click(schalter);
    await waitFor(() => expect(apiClient.put).toHaveBeenCalledWith('/mail-signature-options', { mitarbeiter_html: true }));
    await waitFor(() => expect(TOAST).toHaveBeenCalledWith(expect.objectContaining({ title: 'Gespeichert' })));
    expect(screen.getByTestId('signatur-option-mitarbeiter-html')).toBeChecked();
  });

  it('bei Fehler zurück und Fehlertoast', async () => {
    const apiClient = apiAttrappe({ mitarbeiterHtml: true });
    apiClient.put.mockRejectedValue({ response: { status: 500 } });
    await zeigen(ADMIN, apiClient);
    const schalter = screen.getByTestId('signatur-option-mitarbeiter-html');
    await waitFor(() => expect(schalter).toBeChecked());
    fireEvent.click(schalter);
    await waitFor(() => expect(TOAST).toHaveBeenCalledWith(expect.objectContaining({ variant: 'destructive' })));
    expect(screen.getByTestId('signatur-option-mitarbeiter-html')).toBeChecked();
  });

  it('Nicht-Admin kann ihn nicht ändern', async () => {
    const apiClient = apiAttrappe({ mitarbeiterHtml: true });
    await zeigen(MITARBEITER, apiClient);
    await waitFor(() => expect(screen.getByTestId('signatur-option-mitarbeiter-html')).toBeChecked());
    expect(screen.getByTestId('signatur-option-mitarbeiter-html')).toBeDisabled();
    fireEvent.click(screen.getByTestId('signatur-option-mitarbeiter-html'));
    expect(apiClient.put).not.toHaveBeenCalled();
  });
});
