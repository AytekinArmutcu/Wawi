import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

// happy-dom kann kein ganzes Dokument im srcDoc; der Inhalt ist hier nicht Thema.
vi.mock('dompurify', () => ({ default: { sanitize: () => '' } }));
import EmailPreviewPanel from './EmailPreviewPanel';
import Versandprotokoll from './Versandprotokoll';

// Absender der Mails (seit 2026-11-26, CLAUDE.md §5.9a): die Vorschau sagt,
// von wem die Mail kommt und wohin Antworten gehen; das Versandprotokoll
// nennt die Antwortadresse.

describe('EmailPreviewPanel – Absender', () => {
  it('zeigt Von und Antwort an', async () => {
    const apiClient = { post: vi.fn(() => Promise.resolve({ data: {
      html: '<p>x</p>',
      absender: { from: '"Vera Verkauf – Muster GmbH" <angebote@versand.de>', reply_to: 'vera@firma.de' },
    } })) };
    render(<EmailPreviewPanel apiClient={apiClient} endpoint="/sales-quotes/q1/email-preview" />);
    fireEvent.click(screen.getByTestId('email-preview-load-btn'));
    const zeile = await screen.findByTestId('email-preview-absender');
    expect(zeile).toHaveTextContent('Von: "Vera Verkauf – Muster GmbH" <angebote@versand.de>');
    expect(zeile).toHaveTextContent('Antwort an: vera@firma.de');
  });

  it('ohne Angabe keine Zeile', async () => {
    const apiClient = { post: vi.fn(() => Promise.resolve({ data: { html: '<p>x</p>' } })) };
    render(<EmailPreviewPanel apiClient={apiClient} endpoint="/x" />);
    fireEvent.click(screen.getByTestId('email-preview-load-btn'));
    await screen.findByTestId('email-preview-frame');
    expect(screen.queryByTestId('email-preview-absender')).not.toBeInTheDocument();
  });
});

describe('Versandprotokoll – Antwortadresse', () => {
  const zeigen = (eintraege) => {
    const apiClient = { get: vi.fn(() => Promise.resolve({ data: eintraege })) };
    render(<Versandprotokoll apiClient={apiClient} pfad="/sales-quotes" id="q1" />);
  };
  const eintrag = (felder) => ({ id: 'e1', dispatch_id: 'd1', recipient: 'k@kunde.de', herkunft: 'stamm',
    sent_by_name: 'Vera Verkauf', sent_at: '2026-11-26T10:00:00', subject: 'S', attachments: [], ...felder });

  it('nennt die Antwortadresse', async () => {
    zeigen([eintrag({ reply_to: 'vera@firma.de' })]);
    fireEvent.click(await screen.findByRole('button'));
    expect(await screen.findByTestId('versandprotokoll-antwort-0')).toHaveTextContent('Antwort an vera@firma.de');
  });

  it('nach dem Löschen (Kennung statt Adresse) und im Altbestand keine Zeile', async () => {
    zeigen([eintrag({ reply_to: 'u-123' }), eintrag({ id: 'e2', dispatch_id: 'd2' })]);
    fireEvent.click(await screen.findByRole('button'));
    await screen.findByTestId('versandprotokoll-eintrag-0');
    expect(screen.queryByTestId('versandprotokoll-antwort-0')).not.toBeInTheDocument();
    expect(screen.queryByTestId('versandprotokoll-antwort-1')).not.toBeInTheDocument();
  });
});
