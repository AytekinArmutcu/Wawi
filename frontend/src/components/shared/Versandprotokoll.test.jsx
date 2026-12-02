import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import Versandprotokoll from './Versandprotokoll';

// Versandweg (seit 2026-12-01, CLAUDE.md §5.9a): nur eine Mail über das
// eigene Postfach wird markiert; Resend und Altbestand ohne Feld nicht.
describe('Versandprotokoll – Versandweg', () => {
  const zeigen = (eintraege) => {
    const apiClient = { get: vi.fn(() => Promise.resolve({ data: eintraege })) };
    render(<Versandprotokoll apiClient={apiClient} pfad="/sales-quotes" id="q1" />);
  };
  const eintrag = (felder) => ({ id: 'e1', dispatch_id: 'd1', recipient: 'k@kunde.de', herkunft: 'stamm',
    sent_by_name: 'Vera Verkauf', sent_at: '2026-12-01T10:00:00', subject: 'S', attachments: [], ...felder });

  it('nennt das eigene Postfach bei versandweg smtp', async () => {
    zeigen([eintrag({ versandweg: 'smtp' })]);
    fireEvent.click(await screen.findByTestId('versandprotokoll-toggle'));
    expect(await screen.findByTestId('versandprotokoll-weg-0')).toHaveTextContent('über eigenes Postfach');
  });

  it('bei resend und ohne Feld nichts', async () => {
    zeigen([eintrag({ versandweg: 'resend' }), eintrag({ id: 'e2', dispatch_id: 'd2' })]);
    fireEvent.click(await screen.findByTestId('versandprotokoll-toggle'));
    await screen.findByTestId('versandprotokoll-eintrag-1');
    expect(screen.queryByText('über eigenes Postfach')).not.toBeInTheDocument();
  });
});
