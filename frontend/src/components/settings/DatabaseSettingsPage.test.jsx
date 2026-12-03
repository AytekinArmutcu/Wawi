import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import DatabaseSettingsPage, { HINWEIS_ZUGAENGE_DEAKTIVIERT } from './DatabaseSettingsPage';

const { confirmAttrappe, toastAttrappe } = vi.hoisted(() => ({
  confirmAttrappe: vi.fn(), toastAttrappe: vi.fn(),
}));
vi.mock('../../hooks/useConfirm', () => ({ useConfirm: () => confirmAttrappe }));
vi.mock('../../hooks/use-toast', () => ({ useToast: () => ({ toast: toastAttrappe }) }));
vi.mock('react-router-dom', () => ({ useNavigate: () => vi.fn() }));

// DB-Reset mit drei Betriebsarten (`seed_mode`, CLAUDE.md §5.16) und dem
// Schutz gebuchter Belege (§6, 409 -> RESET-INCLUDING-INVOICES).

const STARK = 'RESET-INCLUDING-INVOICES';

const antwort = (felder = {}) => ({ data: { success: true, message: 'Erledigt', details: {}, ...felder } });

const ausloesen = () => {
  fireEvent.change(screen.getByTestId('reset-confirm-input'), { target: { value: 'RESET' } });
  fireEvent.click(screen.getByTestId('reset-confirm-btn'));
};

beforeEach(() => {
  confirmAttrappe.mockReset();
  confirmAttrappe.mockResolvedValue(true);
  toastAttrappe.mockReset();
});

describe('DatabaseSettingsPage – Betriebsart', () => {
  it('zeigt drei Optionen, Stammdaten-Beispiele vorausgewählt', () => {
    render(<DatabaseSettingsPage apiClient={{ post: vi.fn() }} />);
    const kasten = screen.getByTestId('seed-data-toggle');
    expect(kasten).toHaveTextContent('Nach dem Zurücksetzen');
    const radios = screen.getAllByRole('radio');
    expect(radios.map((r) => r.dataset.testid)).toEqual(['reset-mode-none', 'reset-mode-basic', 'reset-mode-demo']);
    radios.forEach((r) => expect(r).toHaveAttribute('name', 'reset-mode'));
    expect(screen.getByTestId('reset-mode-basic')).toBeChecked();
    expect(screen.getByLabelText(/Leer lassen/)).toBe(screen.getByTestId('reset-mode-none'));
    expect(screen.getByLabelText(/Vollständiger Demobestand/)).toBe(screen.getByTestId('reset-mode-demo'));
    expect(kasten).toHaveTextContent('Vier Demo-Mitarbeiter werden angelegt.');
    expect(screen.getByTestId('reset-confirm-btn')).toHaveTextContent('Reset mit Beispieldaten');
  });

  it.each([
    ['none', 'Reset ohne Daten', false, 'Die Datenbank wird komplett leer sein.'],
    ['basic', 'Reset mit Beispieldaten', true, 'durch Beispieldaten ersetzt!'],
    ['demo', 'Reset mit Demobestand', true, 'durch den Demobestand ersetzt!'],
  ])('Modus %s: Knopf, Rückfrage und gesendeter Rumpf', async (modus, knopf, seedData, rueckfrage) => {
    const apiClient = { post: vi.fn().mockResolvedValue(antwort()) };
    render(<DatabaseSettingsPage apiClient={apiClient} />);
    fireEvent.click(screen.getByTestId(`reset-mode-${modus}`));
    expect(screen.getByTestId('reset-confirm-btn')).toHaveTextContent(knopf);
    ausloesen();
    await waitFor(() => expect(apiClient.post).toHaveBeenCalled());
    expect(confirmAttrappe.mock.calls[0][0]).toContain(rueckfrage);
    expect(apiClient.post).toHaveBeenCalledWith('/settings/reset-database',
      { confirm: 'RESET', seed_mode: modus, seed_data: seedData });
  });

  it('zeigt während des Demo-Laufs „Demobestand wird angelegt..."', async () => {
    let fertig;
    const apiClient = { post: vi.fn(() => new Promise((r) => { fertig = r; })) };
    render(<DatabaseSettingsPage apiClient={apiClient} />);
    fireEvent.click(screen.getByTestId('reset-mode-demo'));
    ausloesen();
    await waitFor(() => expect(screen.getByTestId('reset-confirm-btn')).toHaveTextContent('Demobestand wird angelegt...'));
    expect(screen.getByTestId('reset-mode-none')).toBeDisabled();
    fertig(antwort());
    await waitFor(() => expect(screen.getByTestId('reset-confirm-btn')).toHaveTextContent('Reset mit Demobestand'));
  });

  it('andere Modi zeigen „Wird zurückgesetzt..."', async () => {
    const apiClient = { post: vi.fn(() => new Promise(() => {})) };
    render(<DatabaseSettingsPage apiClient={apiClient} />);
    fireEvent.click(screen.getByTestId('reset-mode-none'));
    ausloesen();
    await waitFor(() => expect(screen.getByTestId('reset-confirm-btn')).toHaveTextContent('Wird zurückgesetzt...'));
  });

  it('nach dem Demobestand: Meldung, bei deaktivierten Zugängen mit Hinweis', async () => {
    const apiClient = { post: vi.fn().mockResolvedValue(antwort({
      message: '3 Datensätze gelöscht, Demobestand angelegt: 12 Kunden',
      demo: { mengen: { kunden: 12 }, schritte: 40, zugaenge_aktiv: false },
    })) };
    render(<DatabaseSettingsPage apiClient={apiClient} />);
    fireEvent.click(screen.getByTestId('reset-mode-demo'));
    ausloesen();
    await waitFor(() => expect(toastAttrappe).toHaveBeenCalled());
    const { description } = toastAttrappe.mock.calls[0][0];
    expect(description).toContain('Demobestand angelegt: 12 Kunden');
    expect(description).toContain(HINWEIS_ZUGAENGE_DEAKTIVIERT);
  });

  it('ohne Hinweis, wenn die Zugänge aktiv sind', async () => {
    const apiClient = { post: vi.fn().mockResolvedValue(antwort({
      message: 'Demobestand angelegt', demo: { zugaenge_aktiv: true },
    })) };
    render(<DatabaseSettingsPage apiClient={apiClient} />);
    fireEvent.click(screen.getByTestId('reset-mode-demo'));
    ausloesen();
    await waitFor(() => expect(toastAttrappe).toHaveBeenCalled());
    expect(toastAttrappe.mock.calls[0][0].description).toBe('Demobestand angelegt');
  });

  it('409 wegen gebuchter Belege: zweiter Schritt sendet das starke Wort mit demselben Modus', async () => {
    const sperre = { response: { status: 409, data: { detail: `Gebuchte Belege: 3 Ausgangsrechnungen. Sende ${STARK}.` } } };
    const apiClient = { post: vi.fn()
      .mockRejectedValueOnce(sperre)
      .mockResolvedValueOnce(antwort({ demo: { zugaenge_aktiv: true } })) };
    render(<DatabaseSettingsPage apiClient={apiClient} />);
    fireEvent.click(screen.getByTestId('reset-mode-demo'));
    ausloesen();
    expect(await screen.findByTestId('reset-sperre')).toHaveTextContent('3 Ausgangsrechnungen');
    fireEvent.change(screen.getByTestId('reset-sperre-input'), { target: { value: STARK } });
    fireEvent.click(screen.getByTestId('reset-sperre-btn'));
    await waitFor(() => expect(apiClient.post).toHaveBeenCalledTimes(2));
    expect(apiClient.post).toHaveBeenLastCalledWith('/settings/reset-database',
      { confirm: STARK, seed_mode: 'demo', seed_data: true });
    await waitFor(() => expect(screen.queryByTestId('reset-sperre')).not.toBeInTheDocument());
  });

  it('ein anderer Fehler landet als Toast', async () => {
    const apiClient = { post: vi.fn().mockRejectedValue({ response: { status: 500,
      data: { detail: 'Die Datenbank ist jetzt teilweise gefüllt.' } } }) };
    render(<DatabaseSettingsPage apiClient={apiClient} />);
    fireEvent.click(screen.getByTestId('reset-mode-demo'));
    ausloesen();
    await waitFor(() => expect(toastAttrappe).toHaveBeenCalled());
    expect(toastAttrappe.mock.calls[0][0]).toMatchObject({ variant: 'destructive',
      description: 'Die Datenbank ist jetzt teilweise gefüllt.' });
  });
});
