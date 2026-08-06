import React from 'react';
import { FileText as Template, Settings } from 'lucide-react';
import { Button } from '../../ui/button';

const NotesSection = ({
  order,
  editing,
  editForm,
  setEditForm,
  noteTemplates,
  showTemplateDropdown,
  setShowTemplateDropdown,
  insertTemplate,
  onShowTemplateManager,
}) => {
  return (
    <div className="card">
      <div className="card-header flex justify-between items-center">
        <h3 className="card-title">Notizen</h3>
        {editing && (
          <div className="flex gap-2">
            <div className="relative">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setShowTemplateDropdown(!showTemplateDropdown)}
                data-testid="template-dropdown-btn"
              >
                <Template className="h-4 w-4 mr-1" />
                Vorlage einfügen
              </Button>
              {showTemplateDropdown && (
                <div className="absolute right-0 top-full mt-1 bg-white border rounded-lg shadow-lg z-50 min-w-[300px] max-h-[300px] overflow-y-auto">
                  {noteTemplates.filter(t => t.is_active).length === 0 ? (
                    <div className="p-3 text-gray-500 text-sm">Keine Vorlagen vorhanden</div>
                  ) : (
                    noteTemplates.filter(t => t.is_active).map(template => (
                      <button
                        key={template.id}
                        className="w-full text-left px-3 py-2 hover:bg-gray-100 border-b last:border-b-0"
                        onClick={() => insertTemplate(template.text)}
                        data-testid={`template-option-${template.id}`}
                      >
                        <div className="font-medium text-sm">{template.name}</div>
                        <div className="text-xs text-gray-500 truncate">{template.text.substring(0, 60)}...</div>
                      </button>
                    ))
                  )}
                </div>
              )}
            </div>
            <Button
              variant="ghost"
              size="sm"
              onClick={onShowTemplateManager}
              data-testid="manage-templates-btn"
            >
              <Settings className="h-4 w-4" />
            </Button>
          </div>
        )}
      </div>
      <div className="card-body">
        {editing ? (
          <textarea
            className="form-input w-full min-h-[150px]"
            value={editForm.notes || ''}
            onChange={(e) => setEditForm({ ...editForm, notes: e.target.value })}
            placeholder="Notizen zur Bestellung..."
            data-testid="notes-textarea"
          />
        ) : (
          <p className="text-gray-700 whitespace-pre-wrap">
            {order.notes || 'Keine Notizen vorhanden'}
          </p>
        )}
      </div>
    </div>
  );
};

export default NotesSection;
