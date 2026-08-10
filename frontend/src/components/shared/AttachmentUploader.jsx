/**
 * Positions-Anhänge: hochladen, benennen, herunterladen, entfernen.
 *
 * Ersetzt die vormals vier separaten Upload-Blöcke in Verkaufsanfrage,
 * Einkaufsanfrage-Formular und Einkaufsanfrage-Detail und bringt die Upload-UI
 * erstmals auch in Angebot, Auftragsbestätigung und Bestellung.
 *
 * Der Anzeigename wird in einem Dialog **vor** dem Upload abgefragt. Zwei
 * Gründe: `window.prompt` ist in dieser App verboten (Sandbox-Iframe), und ein
 * nachträgliches Umbenennen gäbe es nur mit einem zusätzlichen Endpunkt — der
 * Drucksachen-Tab beim Kunden ist bewusst read-only. „Abbrechen" bricht vor dem
 * Upload ab, es entsteht also keine unbenannte Karteileiche in der Ablage.
 */
import React, { useRef, useState } from 'react';
import { Paperclip, Upload, Download, Trash2, File as FileIcon, FileText, Image as ImageIcon } from 'lucide-react';
import { Button } from './../ui/button';
import { Input } from './../ui/input';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from './../ui/dialog';
import { downloadAttachment, attachmentLabel } from '../../utils/downloadAttachment';
import useAttachmentUpload, {
  ATTACHMENT_ACCEPT, MAX_ATTACHMENT_MB, stripExtension,
} from './useAttachmentUpload';

const formatFileSize = (bytes) => {
  if (!bytes) return '';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1048576).toFixed(1)} MB`;
};

const getFileIcon = (fileType) => {
  if (!fileType) return FileIcon;
  if (fileType.startsWith('image/')) return ImageIcon;
  if (fileType.includes('pdf')) return FileText;
  return FileIcon;
};

const AttachmentUploader = ({
  customerId,
  attachments,
  onChange,
  apiClient,
  toast,
  readOnly = false,
  multiple = true,
  maxSizeMb = MAX_ATTACHMENT_MB,
  accept = ATTACHMENT_ACCEPT,
  compact = false,
  label = 'Anhänge',
  testIdPrefix = 'attachment',
  disabledHint = 'Bitte zuerst einen Kunden auswählen',
  readOnlyHint = '',
  className = '',
}) => {
  const inputRef = useRef(null);
  const [pending, setPending] = useState([]); // [{ file, displayName }]
  const { uploading, uploadFiles } = useAttachmentUpload({ apiClient, toast, maxSizeMb });

  const list = attachments || [];
  const canUpload = !readOnly && Boolean(customerId) && Boolean(apiClient);

  const handleFilesSelected = (event) => {
    const files = Array.from(event.target.files || []);
    if (event.target) event.target.value = '';
    if (files.length === 0) return;
    setPending(files.map((file) => ({ file, displayName: stripExtension(file.name) })));
  };

  const handleConfirmUpload = async () => {
    const entries = pending;
    setPending([]);
    const refs = await uploadFiles(customerId, entries);
    if (refs.length > 0) onChange?.([...list, ...refs]);
  };

  const handleRemove = (attachmentId) => {
    // Entfernt nur die Referenz an dieser Position — die Datei bleibt beim
    // Kunden hinterlegt und im Drucksachen-Tab auffindbar.
    onChange?.(list.filter((a) => a.id !== attachmentId));
  };

  const uploadButton = !readOnly && (
    <>
      <input
        type="file"
        ref={inputRef}
        multiple={multiple}
        accept={accept}
        onChange={handleFilesSelected}
        className="hidden"
      />
      <Button
        type="button"
        size="sm"
        variant="outline"
        disabled={!canUpload || uploading}
        title={canUpload ? undefined : disabledHint}
        onClick={() => inputRef.current?.click()}
        data-testid={`${testIdPrefix}-upload-button`}
      >
        <Upload className="h-3 w-3 mr-1" />
        {uploading ? 'Wird hochgeladen…' : 'Datei hinzufügen'}
      </Button>
    </>
  );

  const nameDialog = (
    <Dialog open={pending.length > 0} onOpenChange={(open) => { if (!open) setPending([]); }}>
      <DialogContent className="sm:max-w-lg" data-testid={`${testIdPrefix}-name-dialog`}>
        <DialogHeader>
          <DialogTitle>Name für {pending.length === 1 ? 'die Datei' : 'die Dateien'} vergeben</DialogTitle>
          <DialogDescription>
            Unter diesem Namen wird die Datei beim Kunden hinterlegt und ist in den Drucksachen auffindbar.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3 max-h-80 overflow-y-auto">
          {pending.map((entry, i) => (
            <div key={`${entry.file.name}-${entry.file.lastModified}-${i}`} className="space-y-1">
              <p className="text-xs text-gray-500 truncate" title={entry.file.name}>
                {entry.file.name} · {formatFileSize(entry.file.size)}
              </p>
              <Input
                value={entry.displayName}
                onChange={(e) => setPending((prev) => prev.map(
                  (p, idx) => (idx === i ? { ...p, displayName: e.target.value } : p),
                ))}
                placeholder="Anzeigename"
                data-testid={`${testIdPrefix}-name-input-${i}`}
              />
            </div>
          ))}
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => setPending([])}>
            Abbrechen
          </Button>
          <Button
            type="button"
            onClick={handleConfirmUpload}
            disabled={uploading}
            data-testid={`${testIdPrefix}-name-confirm`}
          >
            Hochladen
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );

  if (compact) {
    return (
      <div className={`space-y-2 ${className}`} data-testid={`${testIdPrefix}-section`}>
        <div className="flex items-center gap-2 flex-wrap">
          <Paperclip className="h-3.5 w-3.5 text-gray-400 shrink-0" />
          {list.length === 0 && <span className="text-xs text-gray-400">Keine Anhänge</span>}
          {list.map((att, i) => (
            <span
              key={att.id || att.file_id || i}
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium bg-blue-50 text-blue-700 border border-blue-200"
            >
              <button
                type="button"
                onClick={(e) => { e.stopPropagation(); downloadAttachment(att); }}
                className="inline-flex items-center gap-1 hover:underline"
                title={`${attachmentLabel(att)} (${formatFileSize(att.file_size)})`}
                data-testid={`${testIdPrefix}-download-${i}`}
              >
                <Download className="h-3 w-3" />
                {attachmentLabel(att)}
              </button>
              {!readOnly && (
                <button
                  type="button"
                  onClick={(e) => { e.stopPropagation(); handleRemove(att.id); }}
                  className="text-red-500 hover:text-red-700"
                  title="Anhang von dieser Position entfernen"
                  data-testid={`${testIdPrefix}-remove-${i}`}
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              )}
            </span>
          ))}
          {uploadButton}
        </div>
        {nameDialog}
      </div>
    );
  }

  return (
    <div className={`border-t pt-4 ${className}`} data-testid={`${testIdPrefix}-section`}>
      <div className="flex justify-between items-center mb-3">
        <h5 className="text-sm font-medium text-gray-700 flex items-center gap-2">
          <Paperclip className="h-4 w-4 text-gray-500" />
          {label} {list.length > 0 && `(${list.length})`}
        </h5>
        {uploadButton}
      </div>

      {list.length > 0 ? (
        <div className="space-y-2">
          {list.map((att, i) => {
            const IconComp = getFileIcon(att.file_type);
            return (
              <div
                key={att.id || att.file_id || i}
                className="flex items-center gap-3 p-2 border rounded bg-white"
              >
                <IconComp className="h-4 w-4 text-gray-400 shrink-0" />
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium truncate">{attachmentLabel(att)}</p>
                  <p className="text-xs text-gray-500 truncate">
                    {att.display_name && att.filename && att.display_name !== att.filename
                      ? `${att.filename}${att.file_size ? ` · ${formatFileSize(att.file_size)}` : ''}`
                      : formatFileSize(att.file_size)}
                  </p>
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={(e) => { e.stopPropagation(); downloadAttachment(att); }}
                  title={`${attachmentLabel(att)} herunterladen`}
                  data-testid={`${testIdPrefix}-download-${i}`}
                >
                  <Download className="h-4 w-4" />
                </Button>
                {!readOnly && (
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={(e) => { e.stopPropagation(); handleRemove(att.id); }}
                    title="Anhang von dieser Position entfernen (Datei bleibt beim Kunden hinterlegt)"
                    data-testid={`${testIdPrefix}-remove-${i}`}
                  >
                    <Trash2 className="h-4 w-4 text-red-500" />
                  </Button>
                )}
              </div>
            );
          })}
        </div>
      ) : (
        <p className="text-xs text-gray-400 text-center py-2">Keine Anhänge</p>
      )}

      {!readOnly && !customerId && (
        <p className="text-xs text-amber-600 mt-2">{disabledHint}</p>
      )}

      {/* In der Nur-Lese-Ansicht ist sonst nicht erkennbar, wo man hochlädt. */}
      {readOnly && readOnlyHint && list.length === 0 && (
        <p className="text-xs text-gray-400 text-center">{readOnlyHint}</p>
      )}

      {nameDialog}
    </div>
  );
};

export default AttachmentUploader;
