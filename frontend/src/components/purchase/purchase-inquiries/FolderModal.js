import React from 'react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';

const FolderModal = ({
  folderName, setFolderName, folderColor, setFolderColor,
  folderIsPublic = false, setFolderIsPublic, onCreate, onClose,
}) => (
  <div className="modal-overlay" onClick={onClose}>
    <div className="modal" onClick={(e) => e.stopPropagation()}>
      <div className="modal-header"><h3 className="modal-title">Neuer Ordner</h3></div>
      <div className="modal-body space-y-4">
        <div>
          <label className="form-label">Ordner-Name</label>
          <Input
            value={folderName}
            onChange={(e) => setFolderName(e.target.value)}
            placeholder="z.B. Dringende Anfragen"
            data-testid="folder-name-input"
          />
        </div>
        <div>
          <label className="form-label">Farbe</label>
          <input
            type="color"
            value={folderColor}
            onChange={(e) => setFolderColor(e.target.value)}
            className="w-full h-10 cursor-pointer"
            data-testid="folder-color-input"
          />
        </div>
        <label className="flex items-center gap-2 cursor-pointer select-none text-sm">
          <input
            type="checkbox"
            checked={!!folderIsPublic}
            onChange={(e) => setFolderIsPublic && setFolderIsPublic(e.target.checked)}
            className="h-4 w-4 accent-[#86154B]"
            data-testid="folder-is-public-input"
          />
          <span>Ordner öffentlich (für alle User sichtbar)</span>
        </label>
      </div>
      <div className="modal-footer">
        <Button variant="outline" onClick={onClose}>Abbrechen</Button>
        <Button onClick={onCreate} data-testid="folder-create-btn">Erstellen</Button>
      </div>
    </div>
  </div>
);

export default FolderModal;
