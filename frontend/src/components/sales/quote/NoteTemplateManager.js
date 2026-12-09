import React, { useState, useEffect } from 'react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { Plus, Edit, Trash2, X } from 'lucide-react';

import { useConfirm } from '../../../hooks/useConfirm';
const NoteTemplateManager = ({ show, onClose, apiClient, toast, onTemplatesChanged }) => {
  const [noteTemplates, setNoteTemplates] = useState([]);
  const confirm = useConfirm();
  const [newTemplate, setNewTemplate] = useState({ name: '', text: '', category: 'general' });
  const [editingTemplate, setEditingTemplate] = useState(null);

  useEffect(() => {
    if (show) loadTemplates();
  }, [show]);

  const loadTemplates = async () => {
    try {
      const response = await apiClient.get('/note-templates/all');
      setNoteTemplates(response.data);
    } catch (error) {
      console.error('Error loading note templates:', error);
    }
  };

  const saveTemplate = async () => {
    if (!newTemplate.name || !newTemplate.text) {
      toast({ title: "Fehler", description: "Name und Text sind erforderlich", variant: "destructive" });
      return;
    }
    try {
      await apiClient.post('/note-templates', newTemplate);
      toast({ title: "Erfolg", description: "Vorlage erstellt" });
      setNewTemplate({ name: '', text: '', category: 'general' });
      loadTemplates();
      if (onTemplatesChanged) onTemplatesChanged();
    } catch (error) {
      toast({ title: "Fehler", description: "Vorlage konnte nicht erstellt werden", variant: "destructive" });
    }
  };

  const updateTemplate = async (templateId) => {
    if (!editingTemplate) return;
    try {
      await apiClient.put(`/note-templates/${templateId}`, {
        name: editingTemplate.name,
        text: editingTemplate.text,
        category: editingTemplate.category
      });
      toast({ title: "Erfolg", description: "Vorlage aktualisiert" });
      setEditingTemplate(null);
      loadTemplates();
      if (onTemplatesChanged) onTemplatesChanged();
    } catch (error) {
      toast({ title: "Fehler", description: "Vorlage konnte nicht aktualisiert werden", variant: "destructive" });
    }
  };

  const deleteTemplate = async (templateId) => {
    if (!(await confirm('Vorlage wirklich löschen?'))) return;
    try {
      await apiClient.delete(`/note-templates/${templateId}`);
      toast({ title: "Erfolg", description: "Vorlage gelöscht" });
      loadTemplates();
      if (onTemplatesChanged) onTemplatesChanged();
    } catch (error) {
      toast({ title: "Fehler", description: "Vorlage konnte nicht gelöscht werden", variant: "destructive" });
    }
  };

  const categoryLabel = (cat) => {
    const map = { delivery: 'Lieferung', payment: 'Zahlung', quality: 'Qualität' };
    return map[cat] || 'Allgemein';
  };

  if (!show) return null;

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" style={{maxWidth: '700px'}} onClick={(e) => e.stopPropagation()}>
        {/* Schließen-Knopf rechts oben: `modal-header` allein setzt ihn unter den Titel. */}
        <div className="modal-header flex justify-between items-center">
          <h3 className="modal-title">Notizvorlagen verwalten</h3>
          <Button variant="ghost" size="sm" onClick={onClose} aria-label="Schließen" data-testid="note-template-manager-close">
            <X className="h-4 w-4" />
          </Button>
        </div>
        <div className="modal-body max-h-[70vh] overflow-y-auto">
          {/* New Template Form */}
          <div className="bg-blue-50 border border-blue-200 rounded-lg p-4 mb-4">
            <h4 className="font-semibold text-sm mb-3">Neue Vorlage erstellen</h4>
            <div className="grid grid-cols-3 gap-3 mb-3">
              <div className="col-span-1">
                <label className="block text-xs font-medium text-gray-600 mb-1">Name</label>
                <Input
                  value={newTemplate.name}
                  onChange={(e) => setNewTemplate({...newTemplate, name: e.target.value})}
                  placeholder="z.B. Lieferhinweis"
                  className="h-9"
                  data-testid="new-template-name"
                />
              </div>
              <div className="col-span-1">
                <label className="block text-xs font-medium text-gray-600 mb-1">Kategorie</label>
                <select
                  className="form-input form-input-flach h-9 w-full text-sm"
                  value={newTemplate.category}
                  onChange={(e) => setNewTemplate({...newTemplate, category: e.target.value})}
                >
                  <option value="general">Allgemein</option>
                  <option value="delivery">Lieferung</option>
                  <option value="payment">Zahlung</option>
                  <option value="quality">Qualität</option>
                </select>
              </div>
              <div className="col-span-1 flex items-end">
                <Button onClick={saveTemplate} className="w-full h-9" data-testid="save-new-template-btn">
                  <Plus className="h-4 w-4 mr-1" />
                  Erstellen
                </Button>
              </div>
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-600 mb-1">Vorlagentext</label>
              <textarea
                className="form-input w-full text-sm"
                rows="2"
                value={newTemplate.text}
                onChange={(e) => setNewTemplate({...newTemplate, text: e.target.value})}
                placeholder="Der Text, der in die Notizen eingefügt wird..."
                data-testid="new-template-text"
              />
            </div>
          </div>

          {/* Existing Templates */}
          <h4 className="font-semibold text-sm mb-3">Vorhandene Vorlagen ({noteTemplates.length})</h4>
          <div className="space-y-2">
            {noteTemplates.map(template => (
              <div key={template.id} className="border rounded-lg p-3 bg-gray-50">
                {editingTemplate?.id === template.id ? (
                  <div className="space-y-2">
                    <div className="grid grid-cols-3 gap-2">
                      <Input
                        value={editingTemplate.name}
                        onChange={(e) => setEditingTemplate({...editingTemplate, name: e.target.value})}
                        className="h-8"
                      />
                      <select
                        className="form-input form-input-flach h-8 text-sm"
                        value={editingTemplate.category}
                        onChange={(e) => setEditingTemplate({...editingTemplate, category: e.target.value})}
                      >
                        <option value="general">Allgemein</option>
                        <option value="delivery">Lieferung</option>
                        <option value="payment">Zahlung</option>
                        <option value="quality">Qualität</option>
                      </select>
                      <div className="flex gap-1">
                        <Button size="sm" onClick={() => updateTemplate(template.id)}>Speichern</Button>
                        <Button size="sm" variant="ghost" onClick={() => setEditingTemplate(null)}>Abbrechen</Button>
                      </div>
                    </div>
                    <textarea
                      className="form-input w-full text-sm"
                      rows="2"
                      value={editingTemplate.text}
                      onChange={(e) => setEditingTemplate({...editingTemplate, text: e.target.value})}
                    />
                  </div>
                ) : (
                  <div className="flex justify-between items-start">
                    <div className="flex-1">
                      <div className="flex items-center gap-2">
                        <span className="font-medium">{template.name}</span>
                        <span className="text-xs px-2 py-0.5 bg-gray-200 rounded">{categoryLabel(template.category)}</span>
                        {!template.is_active && (
                          <span className="text-xs px-2 py-0.5 bg-red-100 text-red-600 rounded">Inaktiv</span>
                        )}
                      </div>
                      <p className="text-sm text-gray-600 mt-1">{template.text}</p>
                    </div>
                    <div className="flex gap-1 ml-2">
                      <Button size="sm" variant="ghost" onClick={() => setEditingTemplate({...template})}>
                        <Edit className="h-4 w-4" />
                      </Button>
                      <Button size="sm" variant="ghost" className="text-red-600 hover:text-red-700" onClick={() => deleteTemplate(template.id)}>
                        <Trash2 className="h-4 w-4" />
                      </Button>
                    </div>
                  </div>
                )}
              </div>
            ))}
            {noteTemplates.length === 0 && (
              <div className="text-center text-gray-500 py-8">
                Noch keine Vorlagen vorhanden. Erstellen Sie Ihre erste Vorlage oben.
              </div>
            )}
          </div>
        </div>
        <div className="modal-footer">
          <Button variant="ghost" onClick={onClose}>Schließen</Button>
        </div>
      </div>
    </div>
  );
};

export default NoteTemplateManager;
