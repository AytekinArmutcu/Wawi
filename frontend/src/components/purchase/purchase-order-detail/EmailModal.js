import React, { useMemo, useState } from 'react';
import { Mail, Send, Plus, X } from 'lucide-react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import EmailPreviewPanel from '../../shared/EmailPreviewPanel';
import PrintDataSelector from '../../shared/PrintDataSelector';
import SearchField from '../../shared/SearchField';

/** Adresse, an die die Bestellung geht — Bestell-Postfach vor Anfrage-Postfach. */
const supplierEmail = (supplier) =>
  supplier?.email_orders || supplier?.email_inquiries || supplier?.email || '';

const EmailModal = ({
  apiClient,
  orderId,
  printFiles,
  recipientEmails,
  suppliers,
  customEmail,
  setCustomEmail,
  emailForm,
  setEmailForm,
  emailLanguage,
  setEmailLanguage,
  emailAttachments,
  selectedAttachments,
  customFileAttachment,
  sendingEmail,
  onSupplierSelect,
  onAddCustomEmail,
  onRemoveRecipientEmail,
  onToggleAttachment,
  onHandleFileAttachment,
  onSetCustomFileAttachment,
  onSendEmail,
  onClose,
}) => {
  const [supplierSearch, setSupplierSearch] = useState('');

  // Nur Lieferanten mit Adresse stehen zur Wahl — sie sind die Bezugsgröße
  // der Trefferanzeige.
  const selectableSuppliers = useMemo(
    () => (suppliers || []).filter(s => supplierEmail(s)),
    [suppliers],
  );
  const filteredSuppliers = useMemo(() => {
    const needle = supplierSearch.trim().toLowerCase();
    if (!needle) return selectableSuppliers;
    return selectableSuppliers.filter(s =>
      (s.name || '').toLowerCase().includes(needle)
      || supplierEmail(s).toLowerCase().includes(needle));
  }, [selectableSuppliers, supplierSearch]);

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal versand-dialog" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h3 className="modal-title flex items-center gap-2">
            <Mail className="h-5 w-5" />
            Bestellung per E-Mail senden
          </h3>
        </div>
        <div className="modal-body space-y-4">
          <div className="bg-blue-50 border border-blue-200 rounded-lg p-3 text-sm text-blue-700">
            <strong>Hinweis:</strong> Die Bestellungs-PDF wird automatisch als Anhang mitgesendet.
          </div>

          {/* Ausgewählte Empfänger */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              Ausgewählte Empfänger ({recipientEmails.length})
            </label>
            <div className="flex flex-wrap gap-2 min-h-[36px] p-2 border rounded-lg bg-gray-50">
              {recipientEmails.length === 0 ? (
                <span className="text-sm text-gray-400">Keine Empfänger ausgewählt</span>
              ) : (
                recipientEmails.map((email, idx) => (
                  <span key={idx} className="inline-flex items-center gap-1 px-2 py-1 bg-blue-100 text-blue-800 rounded-full text-sm">
                    {email}
                    <button type="button" onClick={() => onRemoveRecipientEmail(email)} className="hover:text-[#86154B]">
                      <X className="h-3 w-3" />
                    </button>
                  </span>
                ))
              )}
            </div>
          </div>

          {/* Lieferant auswählen */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Lieferant auswählen</label>
            <SearchField
              className="mb-2"
              value={supplierSearch}
              onChange={setSupplierSearch}
              placeholder="Lieferant oder E-Mail suchen..."
              resultCount={filteredSuppliers.length}
              totalCount={selectableSuppliers.length}
              entityLabel="Lieferanten"
              emptyText="Kein Lieferant gefunden"
              testId="supplier-search"
            />
            <select
              className="form-input w-full"
              onChange={(e) => { if (e.target.value) { onSupplierSelect(e.target.value); e.target.value = ''; } }}
              data-testid="supplier-select"
            >
              <option value="">-- Lieferant wählen --</option>
              {filteredSuppliers.map(s => (
                <option key={s.id} value={s.id}>{s.name} ({supplierEmail(s)})</option>
              ))}
            </select>
          </div>

          {/* Eigene E-Mail */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Eigene E-Mail-Adresse hinzufügen</label>
            <div className="flex gap-2">
              <Input
                type="email"
                placeholder="weitere@email.de"
                value={customEmail}
                onChange={(e) => setCustomEmail(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), onAddCustomEmail())}
                className="flex-1"
              />
              <Button type="button" variant="outline" onClick={onAddCustomEmail}>
                <Plus className="h-4 w-4" />
              </Button>
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Betreff</label>
            <Input
              placeholder="Bestellung..."
              value={emailForm.subject}
              onChange={(e) => setEmailForm({ ...emailForm, subject: e.target.value })}
              data-testid="email-subject-input"
            />
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Sprache</label>
              <select
                className="form-input w-full"
                value={emailLanguage}
                onChange={(e) => setEmailLanguage(e.target.value)}
                data-testid="email-language-select"
              >
                <option value="de">Deutsch</option>
                <option value="en">English</option>
                <option value="tr">Türkçe</option>
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Individueller Anhang</label>
              <input
                type="file"
                onChange={onHandleFileAttachment}
                className="block w-full text-sm text-gray-500 file:mr-2 file:py-1.5 file:px-3 file:rounded file:border-0 file:text-sm file:font-medium file:bg-blue-50 file:text-blue-700 hover:file:bg-blue-100"
                data-testid="email-custom-file"
              />
              {customFileAttachment && (
                <div className="flex items-center gap-2 mt-1 text-xs text-green-700">
                  <span>{customFileAttachment.filename}</span>
                  <button onClick={() => onSetCustomFileAttachment(null)} className="text-red-500 hover:text-red-700"><X className="h-3 w-3" /></button>
                </div>
              )}
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Nachricht (optional)</label>
            <textarea
              className="form-input w-full"
              rows="3"
              placeholder="Zusätzliche Nachricht an den Lieferanten..."
              value={emailForm.message}
              onChange={(e) => setEmailForm({ ...emailForm, message: e.target.value })}
              data-testid="email-message-input"
            />
          </div>

          {/* Druckdaten der Positionen */}
          {printFiles && (
            <PrintDataSelector
              files={printFiles.files}
              loading={printFiles.loading}
              selectedIds={printFiles.selectedIds}
              onToggle={printFiles.toggle}
              onSetAll={printFiles.setAll}
              testId="order-print-data"
              hint="Diese Dateien hängen an den Positionen der Bestellung und ihrer Vorbelege. Standardmäßig wird keine mitgeschickt."
            />
          )}

          {/* Feste E-Mail-Anlagen */}
          {emailAttachments.length > 0 && (
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                Zusätzliche Anlagen (optional)
              </label>
              <div className="border rounded-lg divide-y max-h-32 overflow-auto">
                {emailAttachments.map(attachment => (
                  <label key={attachment.id} className="flex items-center gap-3 p-2 hover:bg-gray-50 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={selectedAttachments.includes(attachment.id)}
                      onChange={() => onToggleAttachment(attachment.id)}
                      className="rounded"
                    />
                    <div className="flex-1">
                      <div className="font-medium text-sm">{attachment.name}</div>
                      <div className="text-xs text-gray-500">{attachment.filename}</div>
                    </div>
                  </label>
                ))}
              </div>
            </div>
          )}

          {apiClient && orderId && (
            <EmailPreviewPanel
              apiClient={apiClient}
              endpoint={`/purchase-orders/${orderId}/email-preview`}
              payload={{
                language: emailLanguage,
                message: emailForm.message,
                subject: emailForm.subject,
                // Die Empfänger bestimmen die Anrede wie beim Versand (CLAUDE.md §5.9c).
                recipient_emails: recipientEmails,
              }}
              disabled={sendingEmail}
            />
          )}
        </div>
        <div className="modal-footer">
          <Button variant="ghost" onClick={onClose} disabled={sendingEmail}>
            Abbrechen
          </Button>
          <Button onClick={onSendEmail} disabled={sendingEmail || recipientEmails.length === 0} data-testid="send-email-confirm-btn">
            {sendingEmail ? (
              <>
                <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>
                Wird gesendet...
              </>
            ) : (
              <>
                <Send className="h-4 w-4 mr-2" />
                An {recipientEmails.length} Empfänger senden
                {(selectedAttachments.length + (printFiles?.selectedIds.length || 0)) > 0
                  && ` (+${selectedAttachments.length + (printFiles?.selectedIds.length || 0)} Anhang/Anhänge)`}
              </>
            )}
          </Button>
        </div>
      </div>
    </div>
  );
};

export default EmailModal;
