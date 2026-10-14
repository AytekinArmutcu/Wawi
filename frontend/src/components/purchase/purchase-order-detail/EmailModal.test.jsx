import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import EmailModal from './EmailModal';

// Versand-Dialog der Bestellung (CLAUDE.md §5.9c): die Vorschau bekommt die
// Empfänger wie der Versand – sie bestimmen die Anrede des Lieferanten.

const oeffnen = (apiClient) => render(
  <EmailModal
    apiClient={apiClient} orderId="o1" printFiles={null}
    recipientEmails={['ayse@folien.com.tr']} suppliers={[]}
    customEmail="" setCustomEmail={() => {}}
    emailForm={{ subject: 'Bestellung BEST-1', message: 'Danke' }} setEmailForm={() => {}}
    emailLanguage="tr" setEmailLanguage={() => {}}
    emailAttachments={[]} selectedAttachments={[]} customFileAttachment={null}
    sendingEmail={false}
    onSupplierSelect={() => {}} onAddCustomEmail={() => {}} onRemoveRecipientEmail={() => {}}
    onToggleAttachment={() => {}} onHandleFileAttachment={() => {}}
    onSetCustomFileAttachment={() => {}} onSendEmail={() => {}} onClose={() => {}}
  />,
);

describe('Bestell-EmailModal', () => {
  it('schickt die Empfänger an die Vorschau', async () => {
    // Die Antwort bleibt aus: geprüft wird nur der Rumpf. (DOMPurify mit
    // WHOLE_DOCUMENT läuft unter happy-dom nicht – siehe utils/mailPreview.test.js.)
    const apiClient = { post: vi.fn().mockReturnValue(new Promise(() => {})) };
    oeffnen(apiClient);
    fireEvent.click(screen.getByTestId('email-preview-load-btn'));

    await waitFor(() => expect(apiClient.post).toHaveBeenCalled());
    expect(apiClient.post).toHaveBeenCalledWith('/purchase-orders/o1/email-preview', {
      language: 'tr', message: 'Danke', subject: 'Bestellung BEST-1',
      recipient_emails: ['ayse@folien.com.tr'],
    });
  });
});
