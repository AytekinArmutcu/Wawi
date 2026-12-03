import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import EigenesPostfachKarte from './EigenesPostfachKarte';
import { ConfirmProvider } from '../../hooks/useConfirm';

const TOAST = { toast: vi.fn() };
vi.mock('../../hooks/use-toast', () => ({ useToast: () => TOAST }));

// Eigener Mailversand im Profil (CLAUDE.md §5.9a, „Eigenes Postfach (SMTP)“).

const SERVER = { host: 'smtp.firma.de', port: 587, verschluesselung: 'STARTTLS' };
const stand = (felder = {}) => ({
  verfuegbar: true, grund: null, server: SERVER, eingerichtet: false,
  username: null, from_address: null, from_address_vorgabe: 'vera@firma.de',
  bcc_self: false, passwort_lesbar: null, verified_at: null, updated_at: null, ...felder,
});
const EINGERICHTET = { eingerichtet: true, username: 'vera@firma.de', passwort_lesbar: true };

const apiAttrappe = (start, weitere = {}) => ({
  get: vi.fn().mockResolvedValue({ data: start }),
  put: vi.fn((pfad, rumpf) => Promise.resolve({ data: stand({ ...EINGERICHTET, username: rumpf.username }) })),
  delete: vi.fn().mockResolvedValue({ data: stand() }),
  post: vi.fn(),
  ...weitere,
});

const zeigen = (apiClient) => render(
  <ConfirmProvider><EigenesPostfachKarte apiClient={apiClient} /></ConfirmProvider>,
);

beforeEach(() => { TOAST.toast.mockClear(); });

describe('EigenesPostfachKarte – Verfügbarkeit', () => {
  it('nicht verfügbar: zeigt den Grund und keine Eingabe', async () => {
    zeigen(apiAttrappe(stand({ verfuegbar: false, grund: 'Kein Mailserver in den Firmendaten.', server: null })));
    expect(await screen.findByTestId('smtp-nicht-verfuegbar')).toHaveTextContent('Kein Mailserver in den Firmendaten.');
    expect(screen.queryByTestId('smtp-username')).not.toBeInTheDocument();
    expect(screen.queryByTestId('smtp-save-btn')).not.toBeInTheDocument();
    expect(screen.queryByTestId('smtp-remove-btn')).not.toBeInTheDocument();
  });

  it('nicht verfügbar, aber hinterlegt: Entfernen bleibt', async () => {
    zeigen(apiAttrappe(stand({ verfuegbar: false, grund: 'aus', ...EINGERICHTET })));
    expect(await screen.findByTestId('smtp-remove-btn')).toBeInTheDocument();
  });

  it('verfügbar: zeigt den Mailserver', async () => {
    zeigen(apiAttrappe(stand()));
    expect(await screen.findByTestId('smtp-server')).toHaveTextContent('smtp.firma.de, Port 587 (STARTTLS)');
    expect(screen.getByTestId('smtp-from-address')).toHaveAttribute('placeholder', 'vera@firma.de');
  });
});

describe('EigenesPostfachKarte – Abschnitt Signatur', () => {
  it('steht oben, mit Trennlinie zum Abschnitt „Postfach“', async () => {
    render(<ConfirmProvider><EigenesPostfachKarte apiClient={apiAttrappe(stand())} signatur={<p>SIG</p>} /></ConfirmProvider>);
    await screen.findByTestId('smtp-username');
    expect(screen.getByTestId('smtp-abschnitt-signatur')).toHaveTextContent('E-Mail-Signatur');
    expect(screen.getByTestId('smtp-abschnitt-postfach').className).toContain('border-t');
  });

  it('bleibt, wenn der Postfach-Stand nicht geladen werden kann', async () => {
    const apiClient = apiAttrappe(null, { get: vi.fn().mockRejectedValue({ response: { status: 500 } }) });
    render(<ConfirmProvider><EigenesPostfachKarte apiClient={apiClient} signatur={<p>SIG</p>} /></ConfirmProvider>);
    await waitFor(() => expect(apiClient.get).toHaveBeenCalled());
    expect(screen.getByTestId('smtp-card')).toHaveTextContent('SIG');
    expect(screen.queryByTestId('smtp-abschnitt-postfach')).not.toBeInTheDocument();
  });
});

describe('EigenesPostfachKarte – Statuszeile', () => {
  it('nicht hinterlegt', async () => {
    zeigen(apiAttrappe(stand()));
    expect(await screen.findByTestId('smtp-status')).toHaveTextContent('Noch kein Postfach hinterlegt');
  });

  it('hinterlegt und getestet', async () => {
    zeigen(apiAttrappe(stand({ ...EINGERICHTET, verified_at: '2026-12-01T09:30:00' })));
    const zeile = await screen.findByTestId('smtp-status');
    expect(zeile).toHaveTextContent('Zuletzt erfolgreich getestet am 01.12.2026');
    expect(zeile.className).toContain('green');
  });

  it('hinterlegt, nicht getestet', async () => {
    zeigen(apiAttrappe(stand(EINGERICHTET)));
    const zeile = await screen.findByTestId('smtp-status');
    expect(zeile).toHaveTextContent('Noch nicht getestet');
    expect(zeile.className).toContain('amber');
  });

  it('Passwort nicht mehr lesbar', async () => {
    zeigen(apiAttrappe(stand({ ...EINGERICHTET, passwort_lesbar: false, verified_at: '2026-12-01T09:30:00' })));
    const zeile = await screen.findByTestId('smtp-status');
    expect(zeile).toHaveTextContent('Das gespeicherte Passwort ist nicht mehr lesbar. Bitte neu eintragen.');
    expect(zeile.className).toContain('red');
  });
});

describe('EigenesPostfachKarte – Speichern', () => {
  it('erstes Speichern schickt Benutzer, Passwort, Absender, BCC', async () => {
    const apiClient = apiAttrappe(stand());
    zeigen(apiClient);
    fireEvent.change(await screen.findByTestId('smtp-username'), { target: { value: ' vera@firma.de ' } });
    fireEvent.change(screen.getByTestId('smtp-password'), { target: { value: 'geheim' } });
    fireEvent.click(screen.getByTestId('smtp-bcc-self'));
    fireEvent.click(screen.getByTestId('smtp-save-btn'));
    await waitFor(() => expect(apiClient.put).toHaveBeenCalled());
    expect(apiClient.put).toHaveBeenCalledWith('/auth/smtp', {
      username: 'vera@firma.de', password: 'geheim', from_address: '', bcc_self: true,
    });
    await waitFor(() => expect(screen.getByTestId('smtp-password')).toHaveValue(''));
    expect(TOAST.toast).toHaveBeenCalledWith(expect.objectContaining({
      description: 'Postfach gespeichert – bitte Verbindung testen',
    }));
  });

  it('leeres Passwort wird nicht mitgeschickt, wenn eines hinterlegt ist', async () => {
    const apiClient = apiAttrappe(stand(EINGERICHTET));
    zeigen(apiClient);
    const passwort = await screen.findByTestId('smtp-password');
    expect(passwort).toHaveValue('');
    expect(passwort.getAttribute('placeholder')).toContain('hinterlegt');
    fireEvent.change(screen.getByTestId('smtp-from-address'), { target: { value: 'angebote@firma.de' } });
    fireEvent.click(screen.getByTestId('smtp-save-btn'));
    await waitFor(() => expect(apiClient.put).toHaveBeenCalled());
    const rumpf = apiClient.put.mock.calls[0][1];
    expect(rumpf).not.toHaveProperty('password');
    expect(rumpf.from_address).toBe('angebote@firma.de');
  });

  it('zeigt den Fehlertext des Servers', async () => {
    const apiClient = apiAttrappe(stand(), {
      put: vi.fn().mockRejectedValue({ response: { status: 422, data: { detail: 'Passwort fehlt' } } }),
    });
    zeigen(apiClient);
    fireEvent.change(await screen.findByTestId('smtp-username'), { target: { value: 'x' } });
    fireEvent.click(screen.getByTestId('smtp-save-btn'));
    await waitFor(() => expect(TOAST.toast).toHaveBeenCalledWith(expect.objectContaining({
      description: 'Passwort fehlt', variant: 'destructive',
    })));
  });
});

describe('EigenesPostfachKarte – Verbindung testen', () => {
  it('gesperrt ohne Postfach und bei ungespeicherten Änderungen', async () => {
    zeigen(apiAttrappe(stand(EINGERICHTET)));
    const knopf = await screen.findByTestId('smtp-test-btn');
    expect(knopf).not.toBeDisabled();
    fireEvent.change(screen.getByTestId('smtp-username'), { target: { value: 'anders' } });
    expect(knopf).toBeDisabled();
  });

  it('nicht eingerichtet: gesperrt', async () => {
    zeigen(apiAttrappe(stand()));
    expect(await screen.findByTestId('smtp-test-btn')).toBeDisabled();
  });

  it('Erfolg: Toast mit der Meldung, Stand aus der Antwort', async () => {
    const apiClient = apiAttrappe(stand(EINGERICHTET), {
      post: vi.fn().mockResolvedValue({ data: {
        ...stand({ ...EINGERICHTET, verified_at: '2026-12-01T10:00:00' }),
        message: 'Testmail an vera@firma.de verschickt',
      } }),
    });
    zeigen(apiClient);
    fireEvent.click(await screen.findByTestId('smtp-test-btn'));
    await waitFor(() => expect(apiClient.post).toHaveBeenCalledWith('/auth/smtp/test'));
    await waitFor(() => expect(TOAST.toast).toHaveBeenCalledWith(expect.objectContaining({
      description: 'Testmail an vera@firma.de verschickt',
    })));
    expect(screen.getByTestId('smtp-status')).toHaveTextContent('Zuletzt erfolgreich getestet');
  });

  it('Fehler: Toast mit detail, Stand neu geladen', async () => {
    const apiClient = apiAttrappe(stand({ ...EINGERICHTET, verified_at: '2026-12-01T09:00:00' }), {
      post: vi.fn().mockRejectedValue({ response: { status: 502, data: { detail: 'Anmeldung abgelehnt – App-Passwort?' } } }),
    });
    zeigen(apiClient);
    await screen.findByTestId('smtp-test-btn');
    apiClient.get.mockResolvedValue({ data: stand(EINGERICHTET) });
    fireEvent.click(screen.getByTestId('smtp-test-btn'));
    await waitFor(() => expect(TOAST.toast).toHaveBeenCalledWith(expect.objectContaining({
      description: 'Anmeldung abgelehnt – App-Passwort?', variant: 'destructive',
    })));
    await waitFor(() => expect(screen.getByTestId('smtp-status')).toHaveTextContent('Noch nicht getestet'));
    expect(apiClient.get).toHaveBeenCalledTimes(2);
  });
});

describe('EigenesPostfachKarte – Entfernen', () => {
  it('ruft DELETE erst nach der Bestätigung', async () => {
    const apiClient = apiAttrappe(stand(EINGERICHTET));
    zeigen(apiClient);
    fireEvent.click(await screen.findByTestId('smtp-remove-btn'));
    expect(await screen.findByTestId('confirm-dialog')).toHaveTextContent('Ihre Mails gehen danach wieder über den zentralen Versand.');
    expect(apiClient.delete).not.toHaveBeenCalled();
    fireEvent.click(screen.getByTestId('confirm-dialog-confirm'));
    await waitFor(() => expect(apiClient.delete).toHaveBeenCalledWith('/auth/smtp'));
    await waitFor(() => expect(screen.getByTestId('smtp-status')).toHaveTextContent('Noch kein Postfach hinterlegt'));
  });

  it('Abbrechen löscht nichts', async () => {
    const apiClient = apiAttrappe(stand(EINGERICHTET));
    zeigen(apiClient);
    fireEvent.click(await screen.findByTestId('smtp-remove-btn'));
    fireEvent.click(await screen.findByTestId('confirm-dialog-cancel'));
    await waitFor(() => expect(screen.queryByTestId('confirm-dialog')).not.toBeInTheDocument());
    expect(apiClient.delete).not.toHaveBeenCalled();
  });
});
