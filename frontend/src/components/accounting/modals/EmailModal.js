import React from 'react';
import { Send, FileText } from 'lucide-react';
import Versandprotokoll from '../../shared/Versandprotokoll';
import LaufzettelKarte from '../../shared/LaufzettelKarte';
import EmailPreviewPanel from '../../shared/EmailPreviewPanel';

const EmailModal = ({ emailInvoice, emailForm, setEmailForm, onSubmit, onClose, apiClient }) => {
  return (
    <div className="modal-overlay" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="modal" style={{ maxWidth: '550px' }} onClick={(e) => e.stopPropagation()}>
        <div className="modal-header"><h3 className="modal-title">Rechnung {emailInvoice.invoice_number} versenden</h3></div>
        <form onSubmit={onSubmit}>
          <div className="modal-body space-y-4">
            <div className="form-group">
              <label className="form-label">Empfänger E-Mail *</label>
              <input type="email" className="form-input" required value={emailForm.recipient_email}
                onChange={(e) => setEmailForm({ ...emailForm, recipient_email: e.target.value })} data-testid="email-recipient-input" />
            </div>
            <div className="form-group">
              <label className="form-label">Betreff</label>
              <input type="text" className="form-input" value={emailForm.subject} onChange={(e) => setEmailForm({ ...emailForm, subject: e.target.value })} />
            </div>
            {/* Nur der Mailtext wechselt die Sprache, das Rechnungs-PDF bleibt
                deutsch (CLAUDE.md §5.9c). */}
            <div className="form-group">
              <label className="form-label">Sprache der E-Mail</label>
              <select className="form-input" value={emailForm.language || 'de'}
                onChange={(e) => setEmailForm({ ...emailForm, language: e.target.value })}
                data-testid="email-language-select">
                <option value="de">Deutsch</option>
                <option value="en">English</option>
                <option value="tr">Türkçe</option>
              </select>
            </div>
            <div className="form-group">
              <label className="form-label">Nachricht (optional)</label>
              <textarea className="form-input" rows="4" placeholder="Zusätzliche Nachricht..." value={emailForm.message}
                onChange={(e) => setEmailForm({ ...emailForm, message: e.target.value })}
                data-testid="email-message-input" />
            </div>
            <div className="p-3 bg-gray-50 rounded-md text-sm text-gray-600">
              <div className="flex items-center gap-2 mb-1">
                <FileText className="h-4 w-4" style={{ color: '#86154B' }} />
                <span className="font-medium">Anhang: Rechnung_{emailInvoice.invoice_number}.pdf</span>
              </div>
              <p className="text-xs text-gray-400">Das PDF wird automatisch angehängt.</p>
            </div>

            <EmailPreviewPanel
              apiClient={apiClient}
              endpoint={`/invoices/${emailInvoice.id}/email-preview`}
              payload={{
                language: emailForm.language || 'de', message: emailForm.message, subject: emailForm.subject,
                // Der Empfänger bestimmt die Anrede – die Vorschau zeigt
                // dieselbe wie der Versand (CLAUDE.md §5.9c).
                recipient_emails: emailForm.recipient_email ? [emailForm.recipient_email] : [],
              }}
            />

            {/* Was beim Angebot vereinbart wurde (CLAUDE.md §5.13) */}
            <LaufzettelKarte apiClient={apiClient} pfad="/invoices" id={emailInvoice.id} />

            {/* Die Rechnung hat keine Detailseite — das Versandprotokoll
                (AUDIT.md #7) steht deshalb hier, und das ist ohnehin die
                Stelle, an der die Frage aufkommt: ist die schon raus? */}
            <Versandprotokoll
              apiClient={apiClient}
              pfad="/invoices"
              id={emailInvoice.id}
              reloadKey={emailInvoice.updated_at}
            />
          </div>
          <div className="modal-footer">
            <button type="button" onClick={onClose} className="btn btn-secondary">Abbrechen</button>
            <button type="submit" className="btn btn-primary" data-testid="send-email-submit-btn"><Send className="h-4 w-4" /> Versenden</button>
          </div>
        </form>
      </div>
    </div>
  );
};

export default EmailModal;
