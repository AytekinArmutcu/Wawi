import { render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import EmailAttachmentsPage from './EmailAttachmentsPage';

// Als Reiter in Einstellungen → E-Mail (`eingebettet`): ohne eigene
// Überschrift; Satz und „Neue Anlage“ bleiben.

vi.mock('../../hooks/use-toast', () => ({ useToast: () => ({ toast: vi.fn() }) }));
vi.mock('../../hooks/useConfirm', () => ({ useConfirm: () => vi.fn() }));

const apiAttrappe = () => ({ get: vi.fn().mockResolvedValue({ data: [] }) });

async function zeigen(props) {
  render(<EmailAttachmentsPage apiClient={apiAttrappe()} {...props} />);
  await waitFor(() => expect(screen.getByTestId('add-attachment-btn')).toBeInTheDocument());
}

describe('EmailAttachmentsPage – eingebettet', () => {
  it('ohne `eingebettet` mit Überschrift', async () => {
    await zeigen({});
    expect(screen.getByRole('heading', { level: 1, name: 'E-Mail-Anlagen' })).toBeInTheDocument();
  });

  it('mit `eingebettet` ohne <h1>, Satz und Knopf bleiben', async () => {
    await zeigen({ eingebettet: true });
    expect(screen.queryByRole('heading', { level: 1 })).not.toBeInTheDocument();
    expect(screen.getByText(/Verwalten Sie feste Anlagen/)).toBeInTheDocument();
    expect(screen.getByTestId('add-attachment-btn')).toBeVisible();
  });
});
