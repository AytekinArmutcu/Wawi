import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import MailServerReiter from './MailServerReiter';
import { MailServerSection } from './MailServerSection';
import { mailServerRumpf } from './useMailServer';

const TOAST = { toast: vi.fn() };
vi.mock('../../../hooks/use-toast', () => ({ useToast: () => TOAST }));

// Einstellungen → E-Mail → Mailserver (CLAUDE.md §5.9a): eigenständig
// gespeichert über PUT /company-settings/mail-server.

const ADMIN = { id: 'a1', role: 'admin' };
const MITARBEITER = { id: 'm1', role: 'employee' };

function client(daten = { company_name: 'X', smtp_host: 'smtp.firma.de', smtp_port: 465 }) {
  return {
    get: vi.fn().mockResolvedValue({ data: daten }),
    put: vi.fn((pfad, rumpf) => Promise.resolve({
      data: { smtp_host: rumpf.smtp_host || null, smtp_port: rumpf.smtp_host ? rumpf.smtp_port : null },
    })),
  };
}

async function zeigen(apiClient, user = ADMIN) {
  render(<MailServerReiter apiClient={apiClient} user={user} />);
  await waitFor(() => expect(screen.getByTestId('company-smtp-host')).toBeInTheDocument());
}

beforeEach(() => TOAST.toast.mockClear());

describe('MailServerSection', () => {
  it('ohne Wert: leerer Server, Port 587', () => {
    render(<MailServerSection formData={{ smtp_host: null, smtp_port: null }} updateField={vi.fn()} />);
    expect(screen.getByTestId('company-smtp-host')).toHaveValue('');
    expect(screen.getByTestId('company-smtp-port')).toHaveValue('587');
    expect(screen.getByText('Mailserver für eigenen Versand (SMTP)')).toBeInTheDocument();
  });

  it('meldet Änderungen, Port als Zahl', () => {
    const updateField = vi.fn();
    render(<MailServerSection formData={{ smtp_host: 'smtp.firma.de', smtp_port: 465 }} updateField={updateField} />);
    fireEvent.change(screen.getByTestId('company-smtp-host'), { target: { value: 'mail.firma.de' } });
    expect(updateField).toHaveBeenCalledWith('smtp_host', 'mail.firma.de');
    fireEvent.change(screen.getByTestId('company-smtp-port'), { target: { value: '587' } });
    expect(updateField).toHaveBeenCalledWith('smtp_port', 587);
  });
});

describe('mailServerRumpf', () => {
  it('Host getrimmt, leer als "", Port als Zahl', () => {
    expect(mailServerRumpf({ smtp_host: ' smtp.firma.de ', smtp_port: '465' }))
      .toEqual({ smtp_host: 'smtp.firma.de', smtp_port: 465 });
    expect(mailServerRumpf({ smtp_host: null, smtp_port: null }))
      .toEqual({ smtp_host: '', smtp_port: 587 });
  });
});

describe('MailServerReiter', () => {
  it('lädt Server und Port aus /company-settings', async () => {
    const api = client();
    await zeigen(api);
    expect(api.get).toHaveBeenCalledWith('/company-settings');
    expect(screen.getByTestId('company-smtp-host')).toHaveValue('smtp.firma.de');
    expect(screen.getByTestId('company-smtp-port')).toHaveValue('465');
  });

  it('Speichern ist ohne Änderung gesperrt', async () => {
    await zeigen(client());
    expect(screen.getByTestId('mailserver-speichern')).toBeDisabled();
  });

  it('speichert nur Server und Port über den eigenen Endpunkt', async () => {
    const api = client();
    await zeigen(api);
    fireEvent.change(screen.getByTestId('company-smtp-host'), { target: { value: ' mail.firma.de ' } });
    fireEvent.change(screen.getByTestId('company-smtp-port'), { target: { value: '587' } });
    fireEvent.click(screen.getByTestId('mailserver-speichern'));
    await waitFor(() => expect(api.put).toHaveBeenCalledTimes(1));
    expect(api.put).toHaveBeenCalledWith('/company-settings/mail-server',
      { smtp_host: 'mail.firma.de', smtp_port: 587 });
    await waitFor(() => expect(TOAST.toast).toHaveBeenCalledWith(
      expect.objectContaining({ description: 'Mailserver gespeichert' })));
    expect(screen.getByTestId('company-smtp-host')).toHaveValue('mail.firma.de');
    expect(screen.getByTestId('mailserver-speichern')).toBeDisabled();
  });

  it('leeren schaltet ab: smtp_host ""', async () => {
    const api = client();
    await zeigen(api);
    fireEvent.change(screen.getByTestId('company-smtp-host'), { target: { value: '' } });
    fireEvent.click(screen.getByTestId('mailserver-speichern'));
    await waitFor(() => expect(api.put).toHaveBeenCalledWith('/company-settings/mail-server',
      { smtp_host: '', smtp_port: 465 }));
  });

  it('Fehlertext des Servers als destruktiver Toast', async () => {
    const api = client();
    api.put = vi.fn().mockRejectedValue({ response: { data: { detail: 'Mailserver-Port: nur 465 (SSL/TLS) oder 587 (STARTTLS)' } } });
    await zeigen(api);
    fireEvent.change(screen.getByTestId('company-smtp-host'), { target: { value: 'mail.firma.de' } });
    fireEvent.click(screen.getByTestId('mailserver-speichern'));
    await waitFor(() => expect(TOAST.toast).toHaveBeenCalledWith(expect.objectContaining({
      description: 'Mailserver-Port: nur 465 (SSL/TLS) oder 587 (STARTTLS)', variant: 'destructive',
    })));
  });

  it('Ladefehler wird gemeldet', async () => {
    const api = client();
    api.get = vi.fn().mockRejectedValue({ response: { status: 500 } });
    render(<MailServerReiter apiClient={api} user={ADMIN} />);
    await waitFor(() => expect(TOAST.toast).toHaveBeenCalledWith(
      expect.objectContaining({ variant: 'destructive' })));
  });

  it('Nicht-Admin: Felder schreibgeschützt, Speichern gesperrt, Hinweis', async () => {
    const api = client();
    await zeigen(api, MITARBEITER);
    expect(screen.getByTestId('company-smtp-host')).toBeDisabled();
    expect(screen.getByTestId('company-smtp-port')).toBeDisabled();
    expect(screen.getByTestId('mailserver-speichern')).toBeDisabled();
    expect(screen.getByText('Nur Administratoren können den Mailserver ändern.')).toBeInTheDocument();
    fireEvent.click(screen.getByTestId('mailserver-speichern'));
    expect(api.put).not.toHaveBeenCalled();
  });
});
