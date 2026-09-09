/**
 * Download eines Positions-Anhangs.
 *
 * Anhänge sind Referenzen auf die zentrale Kundendatei-Ablage (`customer_files`)
 * und werden über den Server-Endpunkt geladen. Legacy-Anhänge, die die Datei noch
 * als Base64 inline tragen (vor der Migration angelegt), laufen weiter über die
 * `data:`-URL — sonst wären sie bis zum Migrationslauf nicht herunterladbar.
 */
import downloadViaServerUrl from './downloadFile';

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

export const downloadAttachment = async (att) => {
  if (!att) return false;
  if (att.file_id) {
    return await downloadViaServerUrl(`/customer-files/${att.file_id}/download`);
  }
  if (att.file_data) {
    downloadInline(att);
    return true;
  }
  return false;
};

export default downloadAttachment;
