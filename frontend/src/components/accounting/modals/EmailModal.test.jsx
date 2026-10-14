import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { useState } from 'react';
import EmailModal from './EmailModal';

// Rechnungs-Versanddialog (CLAUDE.md §5.9c): Sprachwahl und Vorschau über
// denselben Rumpf wie der Versand, mit dem Empfänger für die Anrede.

const rechnung = { id: 'i1', invoice_number: 'AR-2026-00042', updated_at: 'x' };

function Rahmen({ apiClient, onSubmit }) {
  const [emailForm, setEmailForm] = useState({
    recipient_email: 'erika@kunde.de', subject: 'Rechnung AR-2026-00042', message: '', language: 'de',
  });
  return (
    <EmailModal emailInvoice={rechnung} emailForm={emailForm} setEmailForm={setEmailForm}
      apiClient={apiClient} onSubmit={(e) => { e.preventDefault(); onSubmit(emailForm); }}
      onClose={() => {}} />
  );
}

const apiClientAttrappe = () => ({
  get: vi.fn().mockResolvedValue({ data: [] }),
  post: vi.fn().mockResolvedValue({ data: { html: '<p>Hallo</p>', attachment_name: 'Rechnung_AR.pdf' } }),
});

describe('Rechnungs-EmailModal', () => {
  it('schickt Sprache, Freitext und Empfänger an die Vorschau', async () => {
    const apiClient = apiClientAttrappe();
    render(<Rahmen apiClient={apiClient} onSubmit={() => {}} />);

    fireEvent.change(screen.getByTestId('email-language-select'), { target: { value: 'en' } });
    fireEvent.change(screen.getByTestId('email-message-input'), { target: { value: 'Danke' } });
    fireEvent.click(screen.getByTestId('email-preview-load-btn'));

    await waitFor(() => expect(apiClient.post).toHaveBeenCalled());
    expect(apiClient.post).toHaveBeenCalledWith('/invoices/i1/email-preview', {
      language: 'en', message: 'Danke', subject: 'Rechnung AR-2026-00042',
      recipient_emails: ['erika@kunde.de'],
    });
  });

  it('gibt die Sprache an den Versand weiter', () => {
    const onSubmit = vi.fn();
    render(<Rahmen apiClient={apiClientAttrappe()} onSubmit={onSubmit} />);
    fireEvent.change(screen.getByTestId('email-language-select'), { target: { value: 'tr' } });
    fireEvent.click(screen.getByTestId('send-email-submit-btn'));
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ language: 'tr' }));
  });
});
