import React, { useState, useEffect, useMemo } from 'react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { Mail, Send, Plus, X } from 'lucide-react';
import EmailPreviewPanel from '../../shared/EmailPreviewPanel';
import PrintDataSelector from '../../shared/PrintDataSelector';
import SearchField from '../../shared/SearchField';
import { usePrintFiles } from '../../shared/usePrintFiles';
import { waehlbareKunden } from '../../../utils/kundenAuswahl';

/** Anzeigename eines Kunden — Firma vor Personenname. */
const customerName = (c) =>
  c?.company || c?.company_name || `${c?.first_name || ''} ${c?.last_name || ''}`.trim();

/** Adresse für Belege: allgemeine vor AB- vor Rechnungs-Postfach, sonst Kontakt. */
const customerEmail = (c) =>
  c?.email || c?.email_order_confirmation || c?.email_invoices || c?.contacts?.[0]?.email || '';

const EmailModal = ({ show, onClose, quote, quoteId, apiClient, toast, onDataRefresh, documentType, documentNumber }) => {
  const sendEndpoint = documentType === 'confirmation'
    ? `/order-confirmations/${quoteId}/send-email`
    : `/sales-quotes/${quoteId}/send-email`;
  const previewEndpoint = documentType === 'confirmation'
    ? `/order-confirmations/${quoteId}/email-preview`
    : `/sales-quotes/${quoteId}/email-preview`;
  const printFileDocType = documentType === 'confirmation' ? 'order_confirmation' : 'sales_quote';
  const docLabel = documentType === 'confirmation' ? 'Auftragsbestätigung' : 'Angebot';
  const docNumber = documentNumber || quote?.quote_number || quote?.confirmation_number || '';
  const [sendingEmail, setSendingEmail] = useState(false);
  const [customEmail, setCustomEmail] = useState('');
  const [emailAttachments, setEmailAttachments] = useState([]);
  const [selectedAttachments, setSelectedAttachments] = useState([]);
  const [emailLanguage, setEmailLanguage] = useState('de');
  const [customFileAttachment, setCustomFileAttachment] = useState(null);
  const [emailCustomers, setEmailCustomers] = useState([]);
  const [customerSearch, setCustomerSearch] = useState('');
  const [emailForm, setEmailForm] = useState({
    recipient_emails: [],
    subject: '',
    message: ''
  });

  // Druckdaten der Positionen. Beim Angebot und der AB gingen sie bisher nie
  // mit — deshalb standardmäßig nichts angehakt, sonst verschickte der erste
  // Versand nach dem Update ungefragt Kundendateien zurück an den Kunden.
  const printFiles = usePrintFiles(apiClient, printFileDocType, quoteId, {
    enabled: show,
    defaultSelected: false,
  });

  // Die Kundenliste umfasst den gesamten Stamm — ohne Suche wird das Dropdown
  // schnell unbenutzbar. Gesucht wird auch über die Kundennummer, weil im
  // Alltag oft danach gegriffen wird.
  const filteredCustomers = useMemo(() => {
    const needle = customerSearch.trim().toLowerCase();
    const auswahl = waehlbareKunden(emailCustomers);
    if (!needle) return auswahl;
    return auswahl.filter(c =>
      customerName(c).toLowerCase().includes(needle)
      || (c.customer_number || '').toLowerCase().includes(needle)
      || customerEmail(c).toLowerCase().includes(needle));
  }, [emailCustomers, customerSearch]);

  useEffect(() => {
    if (show && quote) initEmailModal();
  }, [show]);

  const initEmailModal = async () => {
    setCustomEmail('');
    // Das Modal bleibt gemountet — ohne Reset klebte die Suche des letzten Aufrufs.
    setCustomerSearch('');
    setSelectedAttachments([]);
    setCustomFileAttachment(null);
    setEmailLanguage('de');

    try {
      const attachmentsRes = await apiClient.get('/email-attachments/list');
      setEmailAttachments(attachmentsRes.data);
    } catch (error) {
      setEmailAttachments([]);
    }

    let allCustomers = [];
    try {
      const custRes = await apiClient.get('/customers');
      allCustomers = custRes.data || [];
    } catch { allCustomers = []; }
    setEmailCustomers(allCustomers);

    const quoteCustomer = allCustomers.find(c => c.id === quote.customer_id);
    const prefillEmails = [];
    if (quoteCustomer) {
      const custEmail = quoteCustomer.email || quoteCustomer.email_order_confirmation || quoteCustomer.email_invoices || quoteCustomer.contacts?.[0]?.email;
      if (custEmail) prefillEmails.push(custEmail);
    }

    if (quoteCustomer?.language) {
      const langMap = { 'Türkisch': 'tr', 'Englisch': 'en', 'Deutsch': 'de', 'Turkish': 'tr', 'English': 'en', 'German': 'de', 'de': 'de', 'en': 'en', 'tr': 'tr' };
      setEmailLanguage(langMap[quoteCustomer.language] || 'de');
    }

    setEmailForm({
      recipient_emails: prefillEmails,
      subject: `${docLabel} ${docNumber}`,
      message: ''
    });
  };

  const onCustomerSelect = (customerId) => {
    const customer = emailCustomers.find(c => c.id === customerId);
    if (!customer) return;
    const email = customer.email || customer.email_order_confirmation || customer.email_invoices || (customer.contacts?.[0]?.email);
    if (email && !emailForm.recipient_emails.includes(email)) {
      setEmailForm(prev => ({ ...prev, recipient_emails: [...prev.recipient_emails, email] }));
    }
    const langMap = { 'Türkisch': 'tr', 'Englisch': 'en', 'Deutsch': 'de', 'Turkish': 'tr', 'English': 'en', 'German': 'de', 'de': 'de', 'en': 'en', 'tr': 'tr' };
    if (customer.language && langMap[customer.language]) {
      setEmailLanguage(langMap[customer.language]);
    }
  };

  const handleFileAttachment = (e) => {
    const file = e.target.files?.[0];
    if (!file) { setCustomFileAttachment(null); return; }
    const reader = new FileReader();
    reader.onload = () => {
      const base64 = reader.result.split(',')[1];
      setCustomFileAttachment({ filename: file.name, content: base64 });
    };
    reader.readAsDataURL(file);
  };

  const addCustomEmail = () => {
    if (!customEmail || !customEmail.includes('@')) {
      toast({ title: "Fehler", description: "Bitte geben Sie eine gültige E-Mail-Adresse ein", variant: "destructive" });
      return;
    }
    if (emailForm.recipient_emails.includes(customEmail)) {
      toast({ title: "Hinweis", description: "Diese E-Mail-Adresse ist bereits hinzugefügt", variant: "destructive" });
      return;
    }
    setEmailForm(prev => ({
      ...prev,
      recipient_emails: [...(prev.recipient_emails || []), customEmail]
    }));
    setCustomEmail('');
  };

  const removeEmail = (email) => {
    setEmailForm(prev => ({
      ...prev,
      recipient_emails: (prev.recipient_emails || []).filter(e => e !== email)
    }));
  };

  const toggleAttachmentSelection = (attachmentId) => {
    setSelectedAttachments(prev => prev.includes(attachmentId) ? prev.filter(id => id !== attachmentId) : [...prev, attachmentId]);
  };

  const sendQuoteEmail = async () => {
    if (!emailForm.recipient_emails || emailForm.recipient_emails.length === 0) {
      toast({ title: "Fehler", description: "Bitte wählen Sie mindestens einen Empfänger aus", variant: "destructive" });
      return;
    }
    setSendingEmail(true);
    try {
      // **Eine** Mail an alle Empfänger, die sich damit gegenseitig sehen.
      // Vorher ging je Adresse eine eigene Mail raus, und zwei Postfächer
      // desselben Kunden wussten nichts voneinander.
      //
      // Hier ist das gefahrlos: Angebot und Auftragsbestätigung gehören zu
      // genau **einem** Kunden. Bei der Einkaufsanfrage ist das anders, die
      // gruppiert deshalb je Lieferant (CLAUDE.md §5.9b).
      await apiClient.post(sendEndpoint, {
        recipient_emails: emailForm.recipient_emails,
        subject: emailForm.subject,
        message: emailForm.message,
        language: emailLanguage,
        attachment_ids: selectedAttachments,
        selected_file_ids: printFiles.selectedIds,
        custom_attachment: customFileAttachment
      });
      const extras = [];
      if (printFiles.selectedIds.length > 0) extras.push(`${printFiles.selectedIds.length} Druckdatei(en)`);
      if (selectedAttachments.length > 0) extras.push(`${selectedAttachments.length} zusätzliche Anlage(n)`);
      const attachmentText = extras.length > 0 ? ` mit ${extras.join(' und ')}` : '';
      const anzahl = emailForm.recipient_emails.length;
      toast({ title: "E-Mail gesendet",
              description: `${docLabel} ging in einer E-Mail an ${anzahl} Empfänger${attachmentText}` });
      onClose();
      onDataRefresh();
    } catch (error) {
      toast({ title: "Fehler", description: error.response?.data?.detail || "E-Mail konnte nicht gesendet werden", variant: "destructive" });
    } finally {
      setSendingEmail(false);
    }
  };

  if (!show) return null;

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal max-w-2xl" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h3 className="modal-title flex items-center gap-2">
            <Mail className="h-5 w-5" />
            Angebot per E-Mail senden
          </h3>
        </div>
        <div className="modal-body space-y-4">
          <div className="bg-blue-50 border border-blue-200 rounded-lg p-3 text-sm text-blue-700">
            <strong>Hinweis:</strong> Das Angebot-PDF wird automatisch als Anhang mitgesendet.
          </div>

          {/* Ausgewählte Empfänger */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              Ausgewählte Empfänger ({emailForm.recipient_emails?.length || 0})
            </label>
            <div className="flex flex-wrap gap-2 min-h-[40px] p-2 border rounded-lg bg-gray-50">
              {emailForm.recipient_emails?.length === 0 && (
                <span className="text-gray-400 text-sm">Keine Empfänger ausgewählt</span>
              )}
              {emailForm.recipient_emails?.map((email, idx) => (
                <span key={idx} className="inline-flex items-center gap-1 px-2 py-1 bg-blue-100 text-blue-800 text-sm rounded-full">
                  {email}
                  <button onClick={() => removeEmail(email)} className="hover:text-red-600">
                    <X className="h-3 w-3" />
                  </button>
                </span>
              ))}
            </div>
          </div>

          {/* Kunde auswählen */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Kunde auswählen</label>
            <SearchField
              className="mb-2"
              value={customerSearch}
              onChange={setCustomerSearch}
              placeholder="Kunde, Kundennummer oder E-Mail suchen..."
              resultCount={filteredCustomers.length}
              totalCount={emailCustomers.length}
              entityLabel="Kunden"
              emptyText="Kein Kunde gefunden"
              testId="customer-search"
            />
            <select
              className="form-input w-full"
              onChange={(e) => { if (e.target.value) { onCustomerSelect(e.target.value); e.target.value = ''; } }}
              data-testid="customer-select"
            >
              <option value="">-- Kunde wählen --</option>
              {filteredCustomers.map(c => {
                const custEmail = customerEmail(c);
                const custName = customerName(c);
                return (
                  <option key={c.id} value={c.id}>{custName}{custEmail ? ` (${custEmail})` : ''}</option>
                );
              })}
            </select>
          </div>

          {/* Eigene E-Mail eingeben */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Eigene E-Mail-Adresse hinzufügen</label>
            <div className="flex gap-2">
              <Input
                type="email"
                placeholder="weitere@email.de"
                value={customEmail}
                onChange={(e) => setCustomEmail(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), addCustomEmail())}
                className="flex-1"
              />
              <Button type="button" variant="outline" onClick={addCustomEmail}>
                <Plus className="h-4 w-4" />
              </Button>
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Betreff</label>
            <Input
              placeholder="Angebot..."
              value={emailForm.subject}
              onChange={(e) => setEmailForm({...emailForm, subject: e.target.value})}
              data-testid="email-subject-input"
            />
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Sprache des Angebots</label>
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
                onChange={handleFileAttachment}
                className="block w-full text-sm text-gray-500 file:mr-2 file:py-1.5 file:px-3 file:rounded file:border-0 file:text-sm file:font-medium file:bg-blue-50 file:text-blue-700 hover:file:bg-blue-100"
                data-testid="email-custom-file"
              />
              {customFileAttachment && (
                <div className="flex items-center gap-2 mt-1 text-xs text-green-700">
                  <span>{customFileAttachment.filename}</span>
                  <button onClick={() => setCustomFileAttachment(null)} className="text-red-500 hover:text-red-700"><X className="h-3 w-3" /></button>
                </div>
              )}
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Nachricht (optional)</label>
            <textarea
              className="form-input w-full"
              rows="3"
              placeholder="Zusätzliche Nachricht..."
              value={emailForm.message}
              onChange={(e) => setEmailForm({...emailForm, message: e.target.value})}
              data-testid="email-message-input"
            />
          </div>

          {/* Druckdaten der Positionen */}
          <PrintDataSelector
            files={printFiles.files}
            loading={printFiles.loading}
            selectedIds={printFiles.selectedIds}
            onToggle={printFiles.toggle}
            onSetAll={printFiles.setAll}
            testId="quote-print-data"
            hint={`Diese Dateien hängen an den Positionen. Standardmäßig wird keine mitgeschickt — wählen Sie aus, was der Empfänger zum ${docLabel} bekommen soll.`}
          />

          {/* Feste Anlagen */}
          {emailAttachments.length > 0 && (
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">Zusätzliche Anlagen (optional)</label>
              <div className="border rounded-lg divide-y max-h-32 overflow-auto">
                {emailAttachments.map(attachment => (
                  <label key={attachment.id} className="flex items-center gap-3 p-2 hover:bg-gray-50 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={selectedAttachments.includes(attachment.id)}
                      onChange={() => toggleAttachmentSelection(attachment.id)}
                      className="rounded"
                    />
                    <div className="flex-1">
                      <div className="font-medium text-sm">{attachment.name}</div>
                      <div className="text-xs text-gray-500">{attachment.filename}</div>
                    </div>
                  </label>
                ))}
              </div>
              <p className="text-xs text-gray-500 mt-1">Diese Dokumente werden zusätzlich zum Angebot-PDF angehängt.</p>
            </div>
          )}

          <EmailPreviewPanel
            apiClient={apiClient}
            endpoint={previewEndpoint}
            payload={{
              language: emailLanguage, message: emailForm.message, subject: emailForm.subject,
              // Die Empfänger bestimmen die Anrede – die Vorschau zeigt
              // dieselbe wie der Versand (CLAUDE.md §5.9c).
              recipient_emails: emailForm.recipient_emails,
            }}
            disabled={sendingEmail}
          />
        </div>
        <div className="modal-footer">
          <Button variant="ghost" onClick={onClose} disabled={sendingEmail}>Abbrechen</Button>
          <Button
            onClick={sendQuoteEmail}
            disabled={sendingEmail || !emailForm.recipient_emails?.length}
            data-testid="send-email-confirm-btn"
          >
            {sendingEmail ? (
              <>
                <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>
                Wird gesendet...
              </>
            ) : (
              <>
                <Send className="h-4 w-4 mr-2" />
                An {emailForm.recipient_emails?.length || 0} Empfänger senden
                {(selectedAttachments.length + printFiles.selectedIds.length) > 0
                  && ` (+${selectedAttachments.length + printFiles.selectedIds.length} Anhang/Anhänge)`}
              </>
            )}
          </Button>
        </div>
      </div>
    </div>
  );
};

export default EmailModal;
