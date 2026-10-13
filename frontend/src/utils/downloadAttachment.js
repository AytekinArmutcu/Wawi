/**
 * Positions-Anhang bzw. Kundendatei öffnen.
 *
 * Anhänge sind Referenzen auf die zentrale Kundendatei-Ablage (`customer_files`).
 * Sie öffnen sich in einem **neuen Tab**: PDF und Bilder schickt der Server
 * `inline` und der Browser zeigt sie an; gespeichert wird bei Bedarf aus dem
 * Viewer, wie bei den Beleg-PDFs. Was der Browser nicht anzeigt (.ai, .zip,
 * SVG …), bekommt `attachment` und landet trotz Tab im Download-Ordner.
 *
 * Legacy-Anhänge, die die Datei noch als Base64 inline tragen (vor der
 * Migration angelegt), werden weiter per `<a download>` heruntergeladen:
 * eine `data:`-URL im neuen Tab blockiert Chrome.
 */
import { openInNewTab } from './downloadFile';
import { toast } from '../hooks/use-toast';

export const attachmentLabel = (att) =>
  att?.display_name || att?.filename || 'Anhang';

const downloadInline = (att) => {
  const link = document.createElement('a');
  link.href = `data:${att.file_type || 'application/octet-stream'};base64,${att.file_data}`;
  link.download = att.filename || 'Anhang';
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
};

/**
 * @returns {Promise<boolean>} `false`, wenn nichts zu öffnen war, der
 *   Popup-Blocker zugeschlagen hat oder kein Download-Token zu bekommen war
 *   (dann mit Toast).
 */
export const oeffneAnhang = async (att) => {
  if (!att) return false;
  if (att.file_id) {
    const ok = await openInNewTab(`/customer-files/${att.file_id}/download`);
    if (!ok) {
      toast({
        title: 'Fehler',
        description: 'Datei konnte nicht geöffnet werden — bitte Popup-Blocker prüfen',
        variant: 'destructive',
      });
    }
    return ok;
  }
  if (att.file_data) {
    downloadInline(att);
    return true;
  }
  return false;
};

export default oeffneAnhang;
