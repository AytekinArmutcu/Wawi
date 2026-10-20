import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import ProfilePage from './ProfilePage';

vi.mock('../shared/AuskunftButton', () => ({ default: () => null }));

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
