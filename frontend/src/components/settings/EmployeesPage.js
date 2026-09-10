import React, { useState, useEffect } from 'react';
import { Plus, Edit, Trash2, Users, Save, X, Check, FileDown } from 'lucide-react';
import { downloadViaServerUrl } from '../../utils/downloadFile';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { useToast } from '../../hooks/use-toast';

import { useConfirm } from '../../hooks/useConfirm';
const EmployeesPage = ({ apiClient }) => {
  const { toast } = useToast();
  const confirm = useConfirm();
  const [employees, setEmployees] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [editingEmployee, setEditingEmployee] = useState(null);
  
  const [formData, setFormData] = useState({
    email: '',
    password: '',
    first_name: '',
    last_name: '',
    role: 'employee',
    permissions: {
      can_view_sales: false,
      can_create_sales: false,
      can_edit_sales: false,
      can_delete_sales: false,
      can_view_purchase: false,
      can_create_purchase: false,
      can_edit_purchase: false,
      can_delete_purchase: false,
      can_view_master_data: false,
      can_create_master_data: false,
      can_edit_master_data: false,
      can_delete_master_data: false,
      can_view_stock: false,
      can_edit_stock: false,
      can_view_logistics: false,
      can_create_logistics: false,
      can_edit_logistics: false,
      can_delete_logistics: false,
      can_view_accounting: false,
      can_create_accounting: false,
      can_edit_accounting: false,
      can_delete_accounting: false,
      can_view_commissions: false,
      can_create_commissions: false,
      can_edit_commissions: false,
      can_delete_commissions: false,
      can_view_settings: false,
      can_edit_settings: false
    }
  });

  useEffect(() => {
    fetchEmployees();
  }, []);

  const fetchEmployees = async () => {
    try {
      const response = await apiClient.get('/users');
      setEmployees(response.data);
    } catch (error) {
      console.error('Error loading employees:', error);
      toast({
        title: "Fehler",
        description: "Mitarbeiter konnten nicht geladen werden",
        variant: "destructive"
      });
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    
    try {
      if (editingEmployee) {
        // Update existing employee
        await apiClient.put(`/users/${editingEmployee.id}`, {
          email: formData.email,
          first_name: formData.first_name,
          last_name: formData.last_name,
          role: formData.role,
          permissions: formData.permissions
        });
        
        toast({
          title: "Erfolg",
          description: "Mitarbeiter erfolgreich aktualisiert"
        });
      } else {
        // Create new employee
        await apiClient.post('/auth/register', formData);
        
        toast({
          title: "Erfolg",
          description: "Mitarbeiter erfolgreich erstellt"
        });
      }
      
      fetchEmployees();
      resetForm();
    } catch (error) {
      console.error('Error saving employee:', error);
      toast({
        title: "Fehler",
        description: error.response?.data?.detail || "Mitarbeiter konnte nicht gespeichert werden",
        variant: "destructive"
      });
    }
  };

  const handleDelete = async (userId) => {
    /* Ein Mitarbeiter wird nie gelöscht, immer pseudonymisiert (AUDIT.md #18):
       sein Datensatz löst `created_by` an jedem Beleg auf. */
    if (!(await confirm('Zugang sperren und den Namen durch einen Platzhalter ersetzen? '
                        + 'An den Belegen steht danach „Gelöschter Nutzer“ statt des Namens. '
                        + 'Der Datensatz selbst bleibt bestehen, sonst zeigten die Belege ins Leere.'))) return;

    try {
      const res = await apiClient.delete(`/users/${userId}`);
      fetchEmployees();
      toast({
        title: "Zugang gesperrt",
        description: res.data?.meldung
      });
    } catch (error) {
      console.error('Error deleting employee:', error);
      toast({
        title: "Fehler",
        description: error.response?.data?.detail || "Mitarbeiter konnte nicht gelöscht werden",
        variant: "destructive"
      });
    }
  };

  const handleEdit = (employee) => {
    setEditingEmployee(employee);
    setFormData({
      email: employee.email,
      password: '',
      first_name: employee.first_name || '',
      last_name: employee.last_name || '',
      role: employee.role,
      permissions: employee.permissions || {
        can_view_sales: false,
        can_create_sales: false,
        can_edit_sales: false,
        can_delete_sales: false,
        can_view_purchase: false,
        can_create_purchase: false,
        can_edit_purchase: false,
        can_delete_purchase: false,
        can_view_master_data: false,
        can_create_master_data: false,
        can_edit_master_data: false,
        can_delete_master_data: false,
        can_view_stock: false,
        can_edit_stock: false,
        can_view_logistics: false,
        can_create_logistics: false,
        can_edit_logistics: false,
        can_delete_logistics: false,
        can_view_accounting: false,
        can_create_accounting: false,
        can_edit_accounting: false,
        can_delete_accounting: false,
        can_view_commissions: false,
        can_create_commissions: false,
        can_edit_commissions: false,
        can_delete_commissions: false,
        can_view_settings: false,
        can_edit_settings: false
      }
    });
    setShowModal(true);
  };

  const resetForm = () => {
    setFormData({
      email: '',
      password: '',
      first_name: '',
      last_name: '',
      role: 'employee',
      permissions: {
        can_view_sales: false,
        can_create_sales: false,
        can_edit_sales: false,
        can_delete_sales: false,
        can_view_purchase: false,
        can_create_purchase: false,
        can_edit_purchase: false,
        can_delete_purchase: false,
        can_view_master_data: false,
        can_create_master_data: false,
        can_edit_master_data: false,
        can_delete_master_data: false,
        can_view_stock: false,
        can_edit_stock: false,
        can_view_logistics: false,
        can_create_logistics: false,
        can_edit_logistics: false,
        can_delete_logistics: false,
        can_view_accounting: false,
        can_create_accounting: false,
        can_edit_accounting: false,
        can_delete_accounting: false,
        can_view_commissions: false,
        can_create_commissions: false,
        can_edit_commissions: false,
        can_delete_commissions: false,
        can_view_settings: false,
        can_edit_settings: false
      }
    });
    setEditingEmployee(null);
    setShowModal(false);
  };

  const togglePermission = (permission) => {
    setFormData({
      ...formData,
      permissions: {
        ...formData.permissions,
        [permission]: !formData.permissions[permission]
      }
    });
  };

  const toggleModule = (module) => {
    const permissions = { ...formData.permissions };
    
    // Check if module is currently enabled (all permissions true)
    const isEnabled = Object.keys(permissions)
      .filter(key => key.includes(module))
      .some(key => permissions[key] === true);
    
    // Toggle all permissions for this module
    Object.keys(permissions).forEach(key => {
      if (key.includes(module)) {
        permissions[key] = !isEnabled;
      }
    });
    
    setFormData({ ...formData, permissions });
  };

  const isModuleEnabled = (module) => {
    return Object.keys(formData.permissions)
      .filter(key => key.includes(module))
      .some(key => formData.permissions[key] === true);
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Mitarbeiter-Verwaltung</h1>
          <p className="text-gray-600">Benutzer und Berechtigungen verwalten</p>
        </div>
        <Button onClick={() => setShowModal(true)}>
          <Plus className="h-4 w-4 mr-2" />
          Neuer Mitarbeiter
        </Button>
      </div>

      {/* Employees List */}
      <div className="card">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-gray-200">
            <thead className="bg-gray-50">
              <tr>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Name</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">E-Mail</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Rolle</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Status</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">Erstellt</th>
                <th className="px-6 py-3 text-right text-xs font-medium text-gray-500 uppercase">Aktionen</th>
              </tr>
            </thead>
            <tbody className="bg-white divide-y divide-gray-200">
              {employees.map(employee => (
                <tr key={employee.id} className="hover:bg-gray-50">
                  <td className="px-6 py-4 whitespace-nowrap">
                    <div className="text-sm font-medium text-gray-900">
                      {employee.first_name && employee.last_name 
                        ? `${employee.first_name} ${employee.last_name}`
                        : employee.email.split('@')[0]}
                    </div>
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-600">
                    {employee.email}
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap">
                    <span className={`px-2 py-1 rounded text-xs font-medium ${
                      employee.role === 'admin' ? 'bg-purple-100 text-purple-800' : 'bg-blue-100 text-blue-800'
                    }`}>
                      {employee.role}
                    </span>
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap">
                    <span className={`px-2 py-1 rounded text-xs font-medium ${
                      employee.is_active ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'
                    }`}>
                      {employee.is_active ? 'Aktiv' : 'Inaktiv'}
                    </span>
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">
                    {new Date(employee.created_at).toLocaleDateString('de-DE')}
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap text-right text-sm">
                    <button
                      onClick={() => handleEdit(employee)}
                      className="text-[#86154B] hover:text-blue-900 mr-3"
                    >
                      <Edit className="h-4 w-4" />
                    </button>
                    {/* Auskunft nach Art. 15 DSGVO (AUDIT.md #39) - alles,
                        was die Anwendung zu dieser Person fuehrt. Diese Seite
                        ist ohnehin nur fuer Administratoren. */}
                    <button
                      onClick={() => downloadViaServerUrl(`/users/${employee.id}/export`)}
                      className="text-gray-600 hover:text-gray-900 mr-3"
                      title="Auskunft (DSGVO) als JSON-Datei"
                    >
                      <FileDown className="h-4 w-4" />
                    </button>
                    <button
                      onClick={() => handleDelete(employee.id)}
                      className="text-red-600 hover:text-red-900"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Modal */}
      {showModal && (
        <div className="modal-overlay" onClick={(e) => {
          if (e.target === e.currentTarget) resetForm();
        }}>
          <div className="modal max-w-4xl" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3 className="modal-title">
                {editingEmployee ? 'Mitarbeiter bearbeiten' : 'Neuer Mitarbeiter'}
              </h3>
            </div>
            <form onSubmit={handleSubmit}>
              <div className="modal-body space-y-6 max-h-[70vh] overflow-y-auto">
                {/* Grunddaten */}
                <div className="space-y-4">
                  <h4 className="font-semibold text-gray-900">Grunddaten</h4>
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="form-label">Vorname</label>
                      <Input
                        value={formData.first_name}
                        onChange={(e) => setFormData({ ...formData, first_name: e.target.value })}
                      />
                    </div>
                    <div>
                      <label className="form-label">Nachname</label>
                      <Input
                        value={formData.last_name}
                        onChange={(e) => setFormData({ ...formData, last_name: e.target.value })}
                      />
                    </div>
                  </div>
                  
                  <div>
                    <label className="form-label">E-Mail *</label>
                    <Input
                      type="email"
                      value={formData.email}
                      onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                      required
                    />
                  </div>
                  
                  {!editingEmployee && (
                    <div>
                      <label className="form-label">Passwort *</label>
                      <Input
                        type="password"
                        value={formData.password}
                        onChange={(e) => setFormData({ ...formData, password: e.target.value })}
                        required={!editingEmployee}
                      />
                    </div>
                  )}
                  
                  <div>
                    <label className="form-label">Rolle</label>
                    <select
                      className="form-input"
                      value={formData.role}
                      onChange={(e) => setFormData({ ...formData, role: e.target.value })}
                    >
                      <option value="employee">Mitarbeiter</option>
                      <option value="admin">Administrator</option>
                    </select>
                    <p className="text-xs text-gray-500 mt-1">
                      Administrator hat vollen Zugriff auf alle Module
                    </p>
                  </div>
                </div>

                {/* Berechtigungen */}
                {formData.role === 'employee' && (
                  <div className="border-t pt-6">
                    <h4 className="font-semibold text-gray-900 mb-4">Modul-Berechtigungen</h4>
                    <p className="text-sm text-gray-600 mb-4">
                      Wählen Sie die Module aus, auf die der Mitarbeiter zugreifen darf. 
                      Bei Auswahl erhält er automatisch alle Rechte (Ansehen, Erstellen, Bearbeiten, Löschen).
                    </p>
                    
                    <div className="grid grid-cols-2 gap-4">
                      {/* Verkauf */}
                      <label className="flex items-center space-x-3 p-4 border rounded-lg hover:bg-gray-50 cursor-pointer">
                        <input 
                          type="checkbox" 
                          checked={isModuleEnabled('sales')} 
                          onChange={() => toggleModule('sales')} 
                          className="h-5 w-5 rounded"
                        />
                        <div>
                          <p className="font-medium text-gray-900">Verkauf</p>
                          <p className="text-xs text-gray-500">Anfragen, Angebote, Auftragsbestätigungen</p>
                        </div>
                      </label>

                      {/* Einkauf */}
                      <label className="flex items-center space-x-3 p-4 border rounded-lg hover:bg-gray-50 cursor-pointer">
                        <input 
                          type="checkbox" 
                          checked={isModuleEnabled('purchase')} 
                          onChange={() => toggleModule('purchase')} 
                          className="h-5 w-5 rounded"
                        />
                        <div>
                          <p className="font-medium text-gray-900">Einkauf</p>
                          <p className="text-xs text-gray-500">Anfragen, Bestellungen, Produktionsplan</p>
                        </div>
                      </label>

                      {/* Stammdaten */}
                      <label className="flex items-center space-x-3 p-4 border rounded-lg hover:bg-gray-50 cursor-pointer">
                        <input 
                          type="checkbox" 
                          checked={isModuleEnabled('master_data')} 
                          onChange={() => toggleModule('master_data')} 
                          className="h-5 w-5 rounded"
                        />
                        <div>
                          <p className="font-medium text-gray-900">Stammdaten</p>
                          <p className="text-xs text-gray-500">Kunden, Lieferanten, Produkte</p>
                        </div>
                      </label>

                      {/* Lagerbestand */}
                      <label className="flex items-center space-x-3 p-4 border rounded-lg hover:bg-gray-50 cursor-pointer">
                        <input 
                          type="checkbox" 
                          checked={isModuleEnabled('stock')} 
                          onChange={() => toggleModule('stock')} 
                          className="h-5 w-5 rounded"
                        />
                        <div>
                          <p className="font-medium text-gray-900">Lager</p>
                          <p className="text-xs text-gray-500">Bestandsübersicht & Verwaltung</p>
                        </div>
                      </label>

                      {/* Logistik */}
                      <label className="flex items-center space-x-3 p-4 border rounded-lg hover:bg-gray-50 cursor-pointer">
                        <input 
                          type="checkbox" 
                          checked={isModuleEnabled('logistics')} 
                          onChange={() => toggleModule('logistics')} 
                          className="h-5 w-5 rounded"
                        />
                        <div>
                          <p className="font-medium text-gray-900">Logistik</p>
                          <p className="text-xs text-gray-500">Versand, Transport, Picklisten</p>
                        </div>
                      </label>

                      {/* Buchhaltung */}
                      <label className="flex items-center space-x-3 p-4 border rounded-lg hover:bg-gray-50 cursor-pointer">
                        <input 
                          type="checkbox" 
                          checked={isModuleEnabled('accounting')} 
                          onChange={() => toggleModule('accounting')} 
                          className="h-5 w-5 rounded"
                        />
                        <div>
                          <p className="font-medium text-gray-900">Buchhaltung</p>
                          <p className="text-xs text-gray-500">Rechnungen, Mahnwesen</p>
                        </div>
                      </label>

                      {/* Provisionen */}
                      <label className="flex items-center space-x-3 p-4 border rounded-lg hover:bg-gray-50 cursor-pointer">
                        <input 
                          type="checkbox" 
                          checked={isModuleEnabled('commissions')} 
                          onChange={() => toggleModule('commissions')} 
                          className="h-5 w-5 rounded"
                        />
                        <div>
                          <p className="font-medium text-gray-900">Provisionen</p>
                          <p className="text-xs text-gray-500">Provisionsabrechnung</p>
                        </div>
                      </label>

                      {/* Einstellungen */}
                      <label className="flex items-center space-x-3 p-4 border rounded-lg hover:bg-gray-50 cursor-pointer">
                        <input 
                          type="checkbox" 
                          checked={isModuleEnabled('settings')} 
                          onChange={() => toggleModule('settings')} 
                          className="h-5 w-5 rounded"
                        />
                        <div>
                          <p className="font-medium text-gray-900">Einstellungen</p>
                          <p className="text-xs text-gray-500">Unternehmenseinstellungen (nur Ansehen)</p>
                        </div>
                      </label>
                    </div>
                  </div>
                )}

                {formData.role === 'admin' && (
                  <div className="bg-purple-50 border border-purple-200 rounded p-4">
                    <p className="text-sm text-purple-800">
                      <strong>Administrator-Rolle:</strong> Hat automatisch vollen Zugriff auf alle Module und Funktionen.
                    </p>
                  </div>
                )}
              </div>
              
              <div className="modal-footer">
                <Button type="button" variant="ghost" onClick={resetForm}>
                  <X className="h-4 w-4 mr-2" />
                  Abbrechen
                </Button>
                <Button type="submit">
                  <Save className="h-4 w-4 mr-2" />
                  {editingEmployee ? 'Aktualisieren' : 'Erstellen'}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default EmployeesPage;
