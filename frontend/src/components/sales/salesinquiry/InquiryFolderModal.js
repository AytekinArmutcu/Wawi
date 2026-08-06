import React from 'react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';

export const InquiryFolderModal = ({
  show, folderName, onFolderNameChange, folderColor, onFolderColorChange,
  folderIsPublic = false, onFolderIsPublicChange, onClose, onCreate
}) => {
  if (!show) return null;

  return (
    <div className="modal-overlay" data-testid="folder-modal" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h3 className="modal-title">Neuer Ordner</h3>
        </div>
        <div className="modal-body space-y-4">
          <div>
            <label className="form-label">Ordner-Name</label>
            <Input
              value={folderName}
              onChange={(e) => onFolderNameChange(e.target.value)}
              placeholder="z.B. Wichtig, Großkunden, Q1 2025"
              data-testid="folder-name-input"
            />
          </div>
          <div>
            <label className="form-label">Farbe</label>
            <input
              type="color"
              value={folderColor}
              onChange={(e) => onFolderColorChange(e.target.value)}
              className="h-10 w-full rounded border"
              data-testid="folder-color-input"
            />
          </div>
          <label className="flex items-center gap-2 cursor-pointer select-none text-sm">
            <input
              type="checkbox"
              checked={!!folderIsPublic}
              onChange={(e) => onFolderIsPublicChange && onFolderIsPublicChange(e.target.checked)}
              className="h-4 w-4 accent-[#86154B]"
              data-testid="folder-is-public-input"
            />
            <span>Ordner öffentlich (für alle User sichtbar)</span>
          </label>
        </div>
        <div className="modal-footer">
          <Button variant="ghost" onClick={onClose}>Abbrechen</Button>
          <Button onClick={onCreate} data-testid="folder-create-btn">Erstellen</Button>
        </div>
      </div>
    </div>
  );
};
