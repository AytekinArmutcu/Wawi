import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import ProfilePage from './ProfilePage';

vi.mock('../shared/AuskunftButton', () => ({ default: () => null }));
// Eigener Test daneben (EigenesPostfachKarte.test.jsx).
vi.mock('./EigenesPostfachKarte', () => ({ default: () => null }));
const TOAST = vi.hoisted(() => vi.fn());
vi.mock('../../hooks/use-toast', () => ({ useToast: () => ({ toast: TOAST }) }));

// Profilseite: die eigene Anrede für die Unterschrift im Mahnbrief
// (CLAUDE.md §5.6c), gespeichert über `PATCH /users/me`.

const nutzer = { id: 'u1', role: 'employee', first_name: 'Nur', last_name: 'Okuslu' };

const apiAttrappe = (gespeichert = {}) => ({
  get: vi.fn().mockResolvedValue({ data: { email: 'nur@firma.de', email_signature: '', ...gespeichert } }),
  patch: vi.fn((pfad, rumpf) => Promise.resolve({ data: { ...rumpf } })),
  post: vi.fn(),
});

describe('ProfilePage – Anrede', () => {
  it('zeigt die gespeicherte Anrede', async () => {
    render(<ProfilePage apiClient={apiAttrappe({ salutation: 'frau' })} user={nutzer} />);
    await waitFor(() => expect(screen.getByTestId('profile-salutation')).toHaveValue('frau'));
    expect(screen.getByRole('option', { name: 'Herr' })).toBeInTheDocument();
  });

  it('speichert die gewählte Anrede über PATCH /users/me', async () => {
    const apiClient = apiAttrappe();
    render(<ProfilePage apiClient={apiClient} user={nutzer} />);
    await waitFor(() => expect(apiClient.get).toHaveBeenCalled());
    fireEvent.change(screen.getByTestId('profile-salutation'), { target: { value: 'frau' } });
    fireEvent.click(screen.getByTestId('save-profile-btn'));
    await waitFor(() => expect(apiClient.patch).toHaveBeenCalled());
    expect(apiClient.patch).toHaveBeenCalledWith('/users/me', expect.objectContaining({ salutation: 'frau' }));
  });

  it('„–" löscht die Anrede (null)', async () => {
    const apiClient = apiAttrappe({ salutation: 'herr' });
    render(<ProfilePage apiClient={apiClient} user={nutzer} />);
    await waitFor(() => expect(screen.getByTestId('profile-salutation')).toHaveValue('herr'));
    fireEvent.change(screen.getByTestId('profile-salutation'), { target: { value: '' } });
    fireEvent.click(screen.getByTestId('save-profile-btn'));
    await waitFor(() => expect(apiClient.patch).toHaveBeenCalled());
    expect(apiClient.patch.mock.calls[0][1].salutation).toBeNull();
  });
});

// Durchwahl und Funktion für Kopf und Unterschrift des Angebots-PDFs
// (CLAUDE.md §5.5i), gespeichert über `PATCH /users/me`.
describe('ProfilePage – Durchwahl und Funktion', () => {
  it('zeigt die gespeicherten Werte', async () => {
    render(<ProfilePage apiClient={apiAttrappe({ phone: '0451 880523-14', job_title: 'Verkauf / Sales' })} user={nutzer} />);
    await waitFor(() => expect(screen.getByTestId('profile-phone')).toHaveValue('0451 880523-14'));
    expect(screen.getByTestId('profile-job-title')).toHaveValue('Verkauf / Sales');
    expect(screen.getByLabelText('Telefon (Durchwahl)')).toBeInTheDocument();
    expect(screen.getByLabelText('Funktion')).toBeInTheDocument();
  });

  it('speichert beide über PATCH /users/me', async () => {
    const apiClient = apiAttrappe();
    render(<ProfilePage apiClient={apiClient} user={nutzer} />);
    await waitFor(() => expect(apiClient.get).toHaveBeenCalled());
    fireEvent.change(screen.getByTestId('profile-phone'), { target: { value: ' 0451 99-77 ' } });
    fireEvent.change(screen.getByTestId('profile-job-title'), { target: { value: 'Verkauf / Sales' } });
    fireEvent.click(screen.getByTestId('save-profile-btn'));
    await waitFor(() => expect(apiClient.patch).toHaveBeenCalled());
    expect(apiClient.patch).toHaveBeenCalledWith('/users/me', expect.objectContaining({
      phone: '0451 99-77', job_title: 'Verkauf / Sales',
    }));
  });

  it('leer löscht beide (null)', async () => {
    const apiClient = apiAttrappe({ phone: '0451', job_title: 'Verkauf' });
    render(<ProfilePage apiClient={apiClient} user={nutzer} />);
    await waitFor(() => expect(screen.getByTestId('profile-phone')).toHaveValue('0451'));
    fireEvent.change(screen.getByTestId('profile-phone'), { target: { value: '  ' } });
    fireEvent.change(screen.getByTestId('profile-job-title'), { target: { value: '' } });
    fireEvent.click(screen.getByTestId('save-profile-btn'));
    await waitFor(() => expect(apiClient.patch).toHaveBeenCalled());
    expect(apiClient.patch.mock.calls[0][1].phone).toBeNull();
    expect(apiClient.patch.mock.calls[0][1].job_title).toBeNull();
  });
});

// Eigenes HTML im Profil (CLAUDE.md §5.9c, „Eigenes HTML“): nur mit
// Freigabe (`signatur_html_erlaubt`), gespeichert mit „Profil speichern“.
describe('ProfilePage – HTML-Signatur', () => {
  it('ohne Freigabe kein Umschalter, kein HTML im Rumpf', async () => {
    const apiClient = apiAttrappe({ email_signature: 'Gruß', signatur_html_erlaubt: false });
    render(<ProfilePage apiClient={apiClient} user={nutzer} />);
    await waitFor(() => expect(screen.getByTestId('profile-email-signature')).toHaveValue('Gruß'));
    expect(screen.queryByTestId('profil-signatur-modus-html')).not.toBeInTheDocument();
    expect(screen.queryByTestId('profil-signatur-html-gesperrt')).not.toBeInTheDocument();
    fireEvent.click(screen.getByTestId('save-profile-btn'));
    await waitFor(() => expect(apiClient.patch).toHaveBeenCalled());
    const rumpf = apiClient.patch.mock.calls[0][1];
    expect(rumpf.email_signature).toBe('Gruß');
    expect('email_signature_modus' in rumpf).toBe(false);
    expect('email_signature_html' in rumpf).toBe(false);
  });

  it('ohne Freigabe, aber gespeichertem HTML-Modus: grauer Hinweis', async () => {
    render(<ProfilePage apiClient={apiAttrappe({ email_signature_modus: 'html', email_signature_html: '<b>x</b>' })} user={nutzer} />);
    await waitFor(() => expect(screen.getByTestId('profil-signatur-html-gesperrt'))
      .toHaveTextContent('Ihre HTML-Signatur ist derzeit nicht freigegeben – es gilt der Text.'));
  });

  it('mit Freigabe: Umschalter, PATCH mit Modus und HTML, bereinigtes HTML und Hinweis aus der Antwort', async () => {
    const apiClient = apiAttrappe({ signatur_html_erlaubt: true });
    apiClient.patch.mockImplementation((pfad, rumpf) => Promise.resolve({
      data: {
        ...rumpf,
        email_signature_html: '<b>Hallo</b>',
        signatur_html_erlaubt: true,
        email_signature_html_entfernt: ['script (1)'],
      },
    }));
    render(<ProfilePage apiClient={apiClient} user={nutzer} />);
    await waitFor(() => expect(screen.getByTestId('profil-signatur-modus-text')).toHaveAttribute('aria-pressed', 'true'));
    fireEvent.click(screen.getByTestId('profil-signatur-modus-html'));
    expect(screen.queryByTestId('profile-email-signature')).not.toBeInTheDocument();
    fireEvent.change(screen.getByTestId('profil-signatur-html'), { target: { value: '<b>Hallo</b><script>x</script>' } });
    expect(screen.getByTestId('profil-signatur-html-zaehler')).toHaveTextContent('30 / 20.000');
    // Mitarbeiter ohne Einstellungsrecht: keine Live-Vorschau, nur der Hinweis.
    expect(screen.getByTestId('profil-signatur-vorschau-hinweis')).toBeInTheDocument();
    fireEvent.click(screen.getByTestId('save-profile-btn'));
    await waitFor(() => expect(apiClient.patch).toHaveBeenCalled());
    expect(apiClient.patch.mock.calls[0][1]).toEqual(expect.objectContaining({
      email_signature: null,
      email_signature_modus: 'html',
      email_signature_html: '<b>Hallo</b><script>x</script>',
    }));
    await waitFor(() => expect(screen.getByTestId('profil-signatur-html')).toHaveValue('<b>Hallo</b>'));
    expect(screen.getByTestId('profil-signatur-html-entfernt')).toHaveTextContent('Beim Bereinigen entfernt: script (1)');
    expect(apiClient.post).not.toHaveBeenCalled();
  });

  it('mit Einstellungsrecht: Vorschau des gespeicherten Stands über „Verkauf“', async () => {
    const apiClient = apiAttrappe({ signatur_html_erlaubt: true, email_signature_modus: 'html', email_signature_html: '<b>x</b>' });
    apiClient.post.mockResolvedValue({ data: { html: '<p>Vorschau</p>', entfernt: [] } });
    render(<ProfilePage apiClient={apiClient} user={{ ...nutzer, permissions: { can_edit_settings: true } }} />);
    await waitFor(() => expect(screen.getByTestId('profil-signatur-vorschau')).toHaveAttribute('srcdoc', '<p>Vorschau</p>'));
    expect(screen.getByTestId('profil-signatur-vorschau')).toHaveAttribute('sandbox', '');
    expect(apiClient.post).toHaveBeenCalledWith('/mail-signatures/verkauf/preview', { language: 'de' });
    expect(screen.getByText('Vorschau des gespeicherten Stands')).toBeInTheDocument();
  });

  it('Platzhalter-Klick fügt an der Cursorposition ein', async () => {
    render(<ProfilePage apiClient={apiAttrappe({ signatur_html_erlaubt: true, email_signature_modus: 'html', email_signature_html: 'AB' })} user={nutzer} />);
    await waitFor(() => expect(screen.getByTestId('profil-signatur-html')).toHaveValue('AB'));
    screen.getByTestId('profil-signatur-html').setSelectionRange(1, 1);
    fireEvent.click(screen.getByTestId('platzhalter-durchwahl'));
    expect(screen.getByTestId('profil-signatur-html')).toHaveValue('A{{durchwahl}}B');
    expect(screen.queryByTestId('platzhalter-firma')).not.toBeInTheDocument();
  });

  it('409 erscheint als Fehlertoast', async () => {
    const apiClient = apiAttrappe({ signatur_html_erlaubt: true });
    apiClient.patch.mockRejectedValue({
      response: { status: 409, data: { detail: 'Eigene HTML-Signaturen sind nicht freigegeben – bitte den Administrator fragen.' } },
    });
    render(<ProfilePage apiClient={apiClient} user={nutzer} />);
    await waitFor(() => expect(screen.getByTestId('profil-signatur-modus-html')).toBeInTheDocument());
    fireEvent.click(screen.getByTestId('profil-signatur-modus-html'));
    fireEvent.click(screen.getByTestId('save-profile-btn'));
    await waitFor(() => expect(TOAST).toHaveBeenCalledWith(expect.objectContaining({
      description: 'Eigene HTML-Signaturen sind nicht freigegeben – bitte den Administrator fragen.',
      variant: 'destructive',
    })));
  });
});
