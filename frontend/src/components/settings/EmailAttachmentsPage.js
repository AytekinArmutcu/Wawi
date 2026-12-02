import React, { useState, useEffect, useRef } from 'react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { useToast } from '../../hooks/use-toast';
import { Plus, Trash2, FileText, Upload, Download, X, Edit, Save } from 'lucide-react';

import { useConfirm } from '../../hooks/useConfirm';
// `eingebettet`: als Reiter in Einstellungen → E-Mail, ohne eigene Überschrift.
const EmailAttachmentsPage = ({ apiClient, eingebettet = false }) => {
  const { toast } = useToast();
  const confirm = useConfirm();
  const fileInputRef = useRef(null);
  
  const [attachments, setAttachments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [uploading, setUploading] = useState(false);
  
  const [formData, setFormData] = useState({
    name: '',
    description: '',
    filename: '',
    file_size: 0,
    file_data: ''
  });

  useEffect(() => {
    loadAttachments();
  }, []);

  const loadAttachments = async () => {
    try {
      const response = await apiClient.get('/email-attachments');
      setAttachments(response.data);
    } catch (error) {
      console.error('Error loading attachments:', error);
      toast({
        title: "Fehler",
        description: "Anlagen konnten nicht geladen werden",
        variant: "destructive"
      });
    } finally {
      setLoading(false);
    }
  };

  const handleFileSelect = (e) => {
    const file = e.target.files[0];
    if (!file) return;

    // Check file type
    if (!file.name.toLowerCase().endsWith('.pdf')) {
      toast({
        title: "Ungültiger Dateityp",
        description: "Nur PDF-Dateien sind erlaubt",
        variant: "destructive"
      });
      return;
    }

    // Check file size (max 10MB)
    if (file.size > 10 * 1024 * 1024) {
      toast({
        title: "Datei zu groß",
        description: "Maximale Dateigröße ist 10 MB",
        variant: "destructive"
      });
      return;
    }

    // Read file as base64
    const reader = new FileReader();
    reader.onload = () => {
      const base64 = reader.result.split(',')[1];
      setFormData(prev => ({
        ...prev,
        filename: file.name,
        file_size: file.size,
        file_data: base64
      }));
    };
    reader.readAsDataURL(file);
  };

  const openCreateModal = () => {
    setEditingId(null);
    setFormData({
      name: '',
      description: '',
      filename: '',
      file_size: 0,
      file_data: ''
    });
    setShowModal(true);
  };

  const openEditModal = (attachment) => {
    setEditingId(attachment.id);
    setFormData({
      name: attachment.name,
      description: attachment.description || '',
      filename: attachment.filename,
      file_size: attachment.file_size,
      file_data: attachment.file_data
    });
    setShowModal(true);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    
    if (!formData.name.trim()) {
      toast({
        title: "Fehler",
        description: "Bitte geben Sie einen Namen ein",
        variant: "destructive"
      });
      return;
    }

    if (!formData.file_data) {
      toast({
        title: "Fehler",
        description: "Bitte wählen Sie eine PDF-Datei aus",
        variant: "destructive"
      });
      return;
    }

    setUploading(true);
    try {
      if (editingId) {
        await apiClient.put(`/email-attachments/${editingId}`, formData);
        toast({
          title: "Erfolg",
          description: "Anlage wurde aktualisiert"
        });
      } else {
        await apiClient.post('/email-attachments', formData);
        toast({
          title: "Erfolg",
          description: "Anlage wurde erstellt"
        });
      }
      
      setShowModal(false);
      loadAttachments();
    } catch (error) {
      console.error('Error saving attachment:', error);
      toast({
        title: "Fehler",
        description: error.response?.data?.detail || "Anlage konnte nicht gespeichert werden",
        variant: "destructive"
      });
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (id, name) => {
    if (!(await confirm(`Möchten Sie "${name}" wirklich löschen?`))) return;

    try {
      await apiClient.delete(`/email-attachments/${id}`);
      toast({
        title: "Erfolg",
        description: "Anlage wurde gelöscht"
      });
      loadAttachments();
    } catch (error) {
      console.error('Error deleting attachment:', error);
      toast({
        title: "Fehler",
        description: "Anlage konnte nicht gelöscht werden",
        variant: "destructive"
      });
    }
  };

  const downloadAttachment = (attachment) => {
    const link = document.createElement('a');
    link.href = `data:application/pdf;base64,${attachment.file_data}`;
    link.download = attachment.filename;
    link.click();
  };

  const formatFileSize = (bytes) => {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-[#86154B]"></div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          {eingebettet ? null : <h1 className="text-2xl font-bold">E-Mail-Anlagen</h1>}
          <p className={eingebettet ? 'text-gray-600' : 'text-gray-600 mt-1'}>
            Verwalten Sie feste Anlagen wie AGB, DSGVO oder andere Dokumente, die Sie an E-Mails anhängen können.
          </p>
        </div>
        <Button onClick={openCreateModal} data-testid="add-attachment-btn">
          <Plus className="h-4 w-4 mr-2" />
          Neue Anlage
        </Button>
      </div>

      {attachments.length === 0 ? (
        <div className="card">
          <div className="card-body text-center py-12">
            <FileText className="h-12 w-12 text-gray-400 mx-auto mb-4" />
            <h3 className="text-lg font-medium text-gray-900">Keine Anlagen vorhanden</h3>
            <p className="text-gray-500 mt-1">
              Erstellen Sie Ihre erste E-Mail-Anlage, um sie bei E-Mails optional anzuhängen.
            </p>
            <Button onClick={openCreateModal} className="mt-4">
              <Plus className="h-4 w-4 mr-2" />
              Erste Anlage erstellen
            </Button>
          </div>
        </div>
      ) : (
        <div className="card">
          <div className="card-body p-0">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Dateiname</th>
                  <th>Größe</th>
                  <th>Beschreibung</th>
                  <th className="text-right">Aktionen</th>
                </tr>
              </thead>
              <tbody>
                {attachments.map((attachment) => (
                  <tr key={attachment.id}>
                    <td className="font-medium">
                      <div className="flex items-center gap-2">
                        <FileText className="h-4 w-4 text-red-500" />
                        {attachment.name}
                      </div>
                    </td>
                    <td className="text-gray-600">{attachment.filename}</td>
                    <td className="text-gray-600">{formatFileSize(attachment.file_size)}</td>
                    <td className="text-gray-500 text-sm">{attachment.description || '-'}</td>
                    <td className="text-right">
                      <div className="flex items-center justify-end gap-2">
                        <Button 
                          variant="ghost" 
                          size="sm"
                          onClick={() => downloadAttachment(attachment)}
                          title="Herunterladen"
                        >
                          <Download className="h-4 w-4" />
                        </Button>
                        <Button 
                          variant="ghost" 
                          size="sm"
                          onClick={() => openEditModal(attachment)}
                          title="Bearbeiten"
                        >
                          <Edit className="h-4 w-4" />
                        </Button>
                        <Button 
                          variant="ghost" 
                          size="sm"
                          onClick={() => handleDelete(attachment.id, attachment.name)}
                          className="text-red-500 hover:text-red-700"
                          title="Löschen"
                        >
                          <Trash2 className="h-4 w-4" />
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Create/Edit Modal */}
      {showModal && (
        <div className="modal-overlay" onClick={() => setShowModal(false)}>
          <div className="modal max-w-lg" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3 className="modal-title">
                {editingId ? 'Anlage bearbeiten' : 'Neue Anlage erstellen'}
              </h3>
            </div>
            <form onSubmit={handleSubmit}>
              <div className="modal-body space-y-4">
                <div>
                  <label className="form-label">Name *</label>
                  <Input
                    value={formData.name}
                    onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                    placeholder="z.B. AGB, DSGVO, Widerrufsbelehrung"
                    data-testid="attachment-name-input"
                  />
                </div>

                <div>
                  <label className="form-label">Beschreibung</label>
                  <Input
                    value={formData.description}
                    onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                    placeholder="Optionale Beschreibung"
                  />
                </div>

                <div>
                  <label className="form-label">PDF-Datei *</label>
                  <input
                    type="file"
                    ref={fileInputRef}
                    onChange={handleFileSelect}
                    accept=".pdf"
                    className="hidden"
                  />
                  
                  {formData.filename ? (
                    <div className="flex items-center gap-3 p-3 bg-gray-50 rounded-lg border">
                      <FileText className="h-8 w-8 text-red-500" />
                      <div className="flex-1">
                        <p className="font-medium text-sm">{formData.filename}</p>
                        <p className="text-xs text-gray-500">{formatFileSize(formData.file_size)}</p>
                      </div>
                      <Button 
                        type="button" 
                        variant="outline" 
                        size="sm"
                        onClick={() => fileInputRef.current?.click()}
                      >
                        Ändern
                      </Button>
                    </div>
                  ) : (
                    <div 
                      onClick={() => fileInputRef.current?.click()}
                      className="border-2 border-dashed border-gray-300 rounded-lg p-6 text-center cursor-pointer hover:border-[#86154B] hover:bg-blue-50 transition-colors"
                    >
                      <Upload className="h-8 w-8 text-gray-400 mx-auto mb-2" />
                      <p className="text-sm text-gray-600">
                        Klicken Sie hier, um eine PDF-Datei auszuwählen
                      </p>
                      <p className="text-xs text-gray-400 mt-1">
                        Maximal 10 MB
                      </p>
                    </div>
                  )}
                </div>
              </div>
              <div className="modal-footer">
                <Button type="button" variant="ghost" onClick={() => setShowModal(false)}>
                  Abbrechen
                </Button>
                <Button type="submit" disabled={uploading} data-testid="save-attachment-btn">
                  {uploading ? (
                    <>
                      <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>
                      Speichern...
                    </>
                  ) : (
                    <>
                      <Save className="h-4 w-4 mr-2" />
                      Speichern
                    </>
                  )}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default EmailAttachmentsPage;
