/**
 * Upload von Positions-Anhängen in die zentrale Kundendatei-Ablage.
 *
 * Der Upload passiert **vor** dem Speichern des Belegs: erst wandert die Datei
 * nach `customer_files`, dann landet nur noch die Referenz in `item.attachments`.
 * Dadurch bleibt das Beleg-Dokument klein und die Datei ist beim Kunden
 * hinterlegt, auch wenn der Beleg später konvertiert oder gelöscht wird.
 *
 * Vorher lag diese FileReader-Logik viermal im Frontend (Verkaufsanfrage,
 * Einkaufsanfrage-Formular, Einkaufsanfrage-Detail, jeweils mit abweichenden
 * Limits und accept-Listen) — dieser Hook ist der einzige Ort.
 */
import { useState, useCallback } from 'react';

export const MAX_ATTACHMENT_MB = 10;

export const ATTACHMENT_ACCEPT =
  '.pdf,.doc,.docx,.xls,.xlsx,.csv,.txt,.rtf,' +
  '.png,.jpg,.jpeg,.gif,.bmp,.webp,.tif,.tiff,' +
  '.ai,.eps,.psd,.svg,.cdr,.indd,.zip,.rar,.7z';

/** Dateiname ohne Endung — Vorbelegung für den Anzeigenamen. */
export const stripExtension = (filename) => {
  const name = (filename || '').trim();
  const dot = name.lastIndexOf('.');
  return dot > 0 ? name.slice(0, dot) : name;
};

const readAsBase64 = (file) =>
  new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = (e) => resolve(String(e.target.result).split(',')[1]);
    reader.onerror = () => reject(new Error('Datei konnte nicht gelesen werden'));
    reader.readAsDataURL(file);
  });

export default function useAttachmentUpload({ apiClient, toast, maxSizeMb = MAX_ATTACHMENT_MB }) {
  const [uploading, setUploading] = useState(false);

  /**
   * @param {string} customerId  Kunde, bei dem die Dateien hinterlegt werden
   * @param {Array<{file: File, displayName: string}>} entries
   * @returns {Promise<Array>} Referenz-Attachments für `item.attachments`
   */
  const uploadFiles = useCallback(async (customerId, entries) => {
    if (!customerId) {
      toast?.({ title: 'Fehler', description: 'Bitte zuerst einen Kunden auswählen', variant: 'destructive' });
      return [];
    }
    const list = (entries || []).filter((e) => e?.file);
    if (list.length === 0) return [];

    const maxBytes = maxSizeMb * 1024 * 1024;
    const tooLarge = list.filter((e) => e.file.size > maxBytes);
    if (tooLarge.length > 0) {
      toast?.({
        title: 'Datei zu groß',
        description: `${tooLarge.map((e) => e.file.name).join(', ')} — Maximum: ${maxSizeMb} MB`,
        variant: 'destructive',
      });
      return [];
    }

    setUploading(true);
    const refs = [];
    const failed = [];
    try {
      for (const { file, displayName } of list) {
        try {
          const fileData = await readAsBase64(file);
          const { data } = await apiClient.post('/customer-files', {
            customer_id: customerId,
            display_name: (displayName || '').trim() || stripExtension(file.name),
            filename: file.name,
            file_type: file.type,
            file_size: file.size,
            file_data: fileData,
          });
          refs.push({
            id: crypto.randomUUID(),
            file_id: data.id,
            display_name: data.display_name,
            filename: data.filename,
            file_type: data.file_type,
            file_size: data.file_size,
          });
        } catch (err) {
          failed.push(`${file.name}: ${err?.response?.data?.detail || 'Upload fehlgeschlagen'}`);
        }
      }
    } finally {
      setUploading(false);
    }

    if (failed.length > 0) {
      toast?.({ title: 'Fehler beim Hochladen', description: failed.join(' · '), variant: 'destructive' });
    }
    if (refs.length > 0) {
      toast?.({
        title: 'Erfolg',
        description: refs.length === 1 ? 'Datei hinzugefügt' : `${refs.length} Dateien hinzugefügt`,
      });
    }
    return refs;
  }, [apiClient, toast, maxSizeMb]);

  return { uploading, uploadFiles };
}
