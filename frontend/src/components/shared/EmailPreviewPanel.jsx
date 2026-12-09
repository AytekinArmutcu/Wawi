import React, { useState } from 'react';
import DOMPurify from 'dompurify';
import { Eye, RefreshCw, Loader2 } from 'lucide-react';
import { Button } from '../ui/button';

/**
 * Vorschau einer ausgehenden E-Mail — rendert exakt das HTML, das der Versand
 * erzeugen würde (Backend nutzt für Vorschau und Versand denselben Helper).
 *
 * Das HTML wird in einem gesandboxten iframe angezeigt statt inline: die
 * E-Mail bringt ein komplettes Dokument samt <style> mit, das sonst mit dem
 * App-CSS kollidiert — und umgekehrt sähe die Vorschau nicht aus wie die Mail.
 * Sanitisiert wird trotzdem (CLAUDE.md §7).
 *
 * Props:
 *  - apiClient, endpoint: POST-Ziel der Vorschau
 *  - payload: { language, message, subject } — der aktuelle Formularstand;
 *    Angebot und AB schicken dazu `recipient_emails` mit (Anrede, CLAUDE.md §5.9c)
 *  - disabled: Button sperren (z. B. während des Versands)
 */
const EmailPreviewPanel = ({ apiClient, endpoint, payload, disabled = false }) => {
  const [html, setHtml] = useState(null);
  const [attachmentName, setAttachmentName] = useState(null);
  // Von wem die Mail kommt und wohin Antworten gehen (CLAUDE.md §5.9a).
  const [absender, setAbsender] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await apiClient.post(endpoint, payload || {});
      setHtml(res.data?.html || '');
      setAttachmentName(res.data?.attachment_name || null);
      setAbsender(res.data?.absender || null);
    } catch (err) {
      console.error('E-Mail-Vorschau fehlgeschlagen:', err);
      setError(err.response?.data?.detail || 'Vorschau konnte nicht geladen werden');
      setHtml(null);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="border-t pt-4" data-testid="email-preview-panel">
      <div className="flex items-center justify-between mb-2">
        <label className="block text-sm font-medium text-gray-700">Vorschau</label>
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={load}
          disabled={disabled || loading}
          data-testid="email-preview-load-btn"
        >
          {loading ? <Loader2 className="h-3.5 w-3.5 mr-1.5 animate-spin" />
            : html === null ? <Eye className="h-3.5 w-3.5 mr-1.5" />
              : <RefreshCw className="h-3.5 w-3.5 mr-1.5" />}
          {html === null ? 'Vorschau anzeigen' : 'Aktualisieren'}
        </Button>
      </div>

      {error && <p className="text-xs text-red-600" data-testid="email-preview-error">{error}</p>}

      {html === null && !error && (
        <p className="text-xs text-gray-500">
          Zeigt die E-Mail so, wie sie beim Senden erzeugt wird — ohne etwas zu verschicken.
        </p>
      )}

      {html !== null && (
        <>
          {absender?.from && (
            <p className="text-xs text-gray-600 mb-1" data-testid="email-preview-absender">
              Von: <span className="font-mono">{absender.from}</span>
              {absender.reply_to && <> · Antwort an: <span className="font-mono">{absender.reply_to}</span></>}
            </p>
          )}
          <iframe
            title="E-Mail-Vorschau"
            sandbox=""
            srcDoc={DOMPurify.sanitize(html, { WHOLE_DOCUMENT: true })}
            className="w-full versand-vorschau border rounded-lg bg-white"
            data-testid="email-preview-frame"
          />
          <p className="text-xs text-gray-500 mt-1">
            {attachmentName
              ? <>Anhang beim Versand: <span className="font-mono">{attachmentName}</span> (plus gewählte Anlagen).</>
              : 'Betreff und Anlagen siehe oben.'}
          </p>
        </>
      )}
    </div>
  );
};

export default EmailPreviewPanel;
