import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import PurchaseInquiryEmailModal, { groupRecipientsBySupplier } from './PurchaseInquiryEmailModal';

// Versand-Dialog der Einkaufsanfrage (CLAUDE.md §5.9c): Anrede, Einleitung,
// Schluss und Gruß stehen fest im Backend; der Dialog schickt nur noch den
// Freitext (`message`) – vorher Einleitung und Schluss als `custom_text`.
// Vorschau und Versand bekommen dieselben Angaben, samt Empfängern.

const lieferanten = [
  { id: 's1', name: 'Folien A.S.', email_inquiries: 'teklif@folien.com.tr',
    contacts: [{ first_name: 'Ayşe', last_name: 'Demir', email: 'ayse@folien.com.tr' }] },
  { id: 's2', name: 'Beutel GmbH', email_inquiries: 'anfrage@beutel.de' },
];
const anfrage = { id: 'ea1', items: [{ id: 'p1', position_number: 1, article_name: 'Flachbeutel', quantity: 5000 }] };

// Die Positionsliste lädt der Dialog selbst (ohne `message`); die Antwort
// auf die Vorschau der ganzen Mail (mit `message`) bleibt aus – DOMPurify mit
// WHOLE_DOCUMENT läuft unter happy-dom nicht, geprüft wird nur der Rumpf.
const apiClientAttrappe = () => ({
  get: vi.fn().mockResolvedValue({ data: [] }),
  post: vi.fn().mockImplementation((pfad, rumpf) => {
    if (pfad.endsWith('/send-email')) return Promise.resolve({ data: { success: true } });
    if (rumpf && 'message' in rumpf) return new Promise(() => {});
    return Promise.resolve({ data: { html: '<p>Merhaba,</p>', positions_html: '<div>Position 1</div>' } });
  }),
});

const oeffnen = async (apiClient) => {
  render(<PurchaseInquiryEmailModal apiClient={apiClient} inquiryId="ea1" suppliers={lieferanten}
    purchaseInquiry={anfrage} salesInquiry={null} onClose={() => {}} />);
  await waitFor(() => expect(apiClient.post).toHaveBeenCalledWith(
    '/purchase-inquiries/ea1/email-preview', expect.anything()));
};

const waehlen = (wert) => fireEvent.change(screen.getByTestId('supplier-email-select'),
  { target: { value: wert } });

describe('PurchaseInquiryEmailModal', () => {
  it('hat keine Felder mehr für Einleitung und Schluss, nur den Freitext', async () => {
    await oeffnen(apiClientAttrappe());
    expect(screen.queryByTestId('email-intro-input')).toBeNull();
    expect(screen.queryByTestId('email-closing-input')).toBeNull();
    expect(screen.getByTestId('email-message-input')).toHaveValue('');
  });

  it('schickt Freitext, Sprache und die Empfänger der ersten Mail an die Vorschau', async () => {
    const apiClient = apiClientAttrappe();
    await oeffnen(apiClient);
    waehlen('s1|ayse@folien.com.tr');
    waehlen('s2|anfrage@beutel.de');
    fireEvent.change(screen.getByTestId('email-language-select'), { target: { value: 'tr' } });
    fireEvent.change(screen.getByTestId('email-message-input'), { target: { value: 'Acil lütfen' } });
    expect(screen.getByTestId('email-preview-first-mail-hint')).toHaveTextContent('ayse@folien.com.tr');

    apiClient.post.mockClear();
    fireEvent.click(screen.getByTestId('email-preview-load-btn'));
    await waitFor(() => expect(apiClient.post).toHaveBeenCalled());
    expect(apiClient.post).toHaveBeenCalledWith('/purchase-inquiries/ea1/email-preview', {
      language: 'tr', message: 'Acil lütfen',
      selected_item_ids: ['p1'], rpt_selections: { p1: [] },
      recipient_emails: ['ayse@folien.com.tr'], filter_supplier_id: 's1', selected_file_ids: [],
    });
  });

  it('versendet je Lieferant eine Mail mit `message` statt `custom_text`', async () => {
    const apiClient = apiClientAttrappe();
    await oeffnen(apiClient);
    waehlen('s1|ayse@folien.com.tr');
    waehlen('s1|teklif@folien.com.tr');
    waehlen('s2|anfrage@beutel.de');
    fireEvent.change(screen.getByTestId('email-message-input'), { target: { value: 'Danke' } });

    apiClient.post.mockClear();
    fireEvent.click(screen.getByTestId('send-email-submit-btn'));
    await waitFor(() => expect(apiClient.post).toHaveBeenCalledTimes(2));
    const aufrufe = apiClient.post.mock.calls.map(([pfad, rumpf]) => ({ pfad, rumpf }));
    expect(aufrufe.map(a => a.pfad)).toEqual(['/purchase-inquiries/ea1/send-email',
      '/purchase-inquiries/ea1/send-email']);
    expect(aufrufe[0].rumpf).toMatchObject({
      recipient_emails: ['ayse@folien.com.tr', 'teklif@folien.com.tr'],
      filter_supplier_id: 's1', language: 'de', message: 'Danke',
    });
    expect(aufrufe[1].rumpf).toMatchObject({ recipient_emails: ['anfrage@beutel.de'], filter_supplier_id: 's2' });
    for (const { rumpf } of aufrufe) expect(rumpf).not.toHaveProperty('custom_text');
  });

  it('ohne Empfänger: Vorschau ohne Empfänger und ohne Druckdatenauswahl', async () => {
    const apiClient = apiClientAttrappe();
    await oeffnen(apiClient);
    expect(screen.queryByTestId('email-preview-first-mail-hint')).toBeNull();
    apiClient.post.mockClear();
    fireEvent.click(screen.getByTestId('email-preview-load-btn'));
    await waitFor(() => expect(apiClient.post).toHaveBeenCalled());
    const rumpf = apiClient.post.mock.calls[0][1];
    expect(rumpf).toMatchObject({ recipient_emails: [], filter_supplier_id: null, message: '' });
    expect(rumpf).not.toHaveProperty('selected_file_ids');
  });
});

describe('groupRecipientsBySupplier', () => {
  it('bündelt je Lieferant, frei eingetippte Adressen einzeln', () => {
    expect(groupRecipientsBySupplier(['a@x.de', 'b@y.de', 'c@x.de', 'frei@z.de'],
      { 'a@x.de': 's1', 'c@x.de': 's1', 'b@y.de': 's2' })).toEqual([
      { supplierId: 's1', emails: ['a@x.de', 'c@x.de'] },
      { supplierId: 's2', emails: ['b@y.de'] },
      { supplierId: null, emails: ['frei@z.de'] },
    ]);
  });
});
