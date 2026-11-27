import { render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

// Anmeldeseite (seit 2026-11-27): mit Firmenlogo steht das Logo ohne die
// Überschrift „Business Central“, ohne Logo Standardzeichen und Überschrift.

vi.mock('../utils/apiClient', () => ({ default: { get: vi.fn() } }));

const LOGO = 'data:image/png;base64,AAAA';

async function zeigen(daten) {
  vi.resetModules();
  const apiClient = (await import('../utils/apiClient')).default;
  apiClient.get.mockResolvedValue({ data: daten });
  const LoginForm = (await import('./LoginForm')).default;
  render(<LoginForm onLogin={() => {}} apiClient={apiClient} />);
}

describe('LoginForm – Firmenauftritt', () => {
  beforeEach(() => vi.clearAllMocks());

  it('ohne Logo: Überschrift „Business Central“', async () => {
    await zeigen({ company_name: null, logo_data: null });
    expect(screen.getByRole('heading', { name: 'Business Central' })).toBeInTheDocument();
  });

  it('mit Logo: Logo statt Überschrift', async () => {
    await zeigen({ company_name: 'Musterfolien GmbH', logo_data: LOGO });
    const bild = await screen.findByRole('img', { name: 'Musterfolien GmbH' });
    expect(bild).toHaveAttribute('src', LOGO);
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Business Central' })).not.toBeInTheDocument());
    expect(screen.getByText('Warenwirtschaftssystem für deutsche Unternehmen')).toBeInTheDocument();
  });
});
