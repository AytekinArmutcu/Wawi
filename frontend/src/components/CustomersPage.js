import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, Trash2, Users, Search, Mail, Phone, Building, History, MessageSquare, Calendar, User, ExternalLink } from 'lucide-react';

import { useToast } from '../hooks/use-toast';
import { useConfirm } from '../hooks/useConfirm';
const CustomersPage = ({ apiClient }) => {
  const navigate = useNavigate();
  const confirm = useConfirm();
  const { toast } = useToast();
  const [customers, setCustomers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showHistoryModal, setShowHistoryModal] = useState(false);
  const [selectedCustomer, setSelectedCustomer] = useState(null);
  const [customerHistory, setCustomerHistory] = useState([]);
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedCustomers, setSelectedCustomers] = useState([]);
  const [deleteMode, setDeleteMode] = useState(false);
  const [historyData, setHistoryData] = useState({
    interaction_type: 'note',
    subject: '',
    description: ''
  });

  const interactionTypes = [
    { value: 'note', label: 'Notiz', icon: MessageSquare },
    { value: 'email', label: 'E-Mail', icon: Mail },
    { value: 'phone', label: 'Telefonat', icon: Phone },
    { value: 'meeting', label: 'Termin', icon: Calendar },
    { value: 'order', label: 'Bestellung', icon: Building },
    { value: 'complaint', label: 'Beschwerde', icon: User }
  ];

  useEffect(() => {
    fetchCustomers();
  }, []);

  const fetchCustomers = async () => {
    try {
      const response = await apiClient.get('/customers');
      setCustomers(response.data);
    } catch (error) {
      console.error('Fehler beim Laden der Kunden:', error);
    } finally {
      setLoading(false);
    }
  };

  const fetchCustomerHistory = async (customerId) => {
    try {
      const response = await apiClient.get(`/customers/${customerId}/history`);
      setCustomerHistory(response.data);
    } catch (error) {
      console.error('Fehler beim Laden der Kundenhistorie:', error);
    }
  };

  const handleHistorySubmit = async (e) => {
    e.preventDefault();
    try {
      await apiClient.post(`/customers/${selectedCustomer.id}/history`, historyData);
      fetchCustomerHistory(selectedCustomer.id);
      setHistoryData({
        interaction_type: 'note',
        subject: '',
        description: ''
      });
    } catch (error) {
      console.error('Fehler beim Speichern der Historie:', error);
    }
  };

  const handleDelete = async (id) => {
    /* Was tatsächlich passiert, entscheidet der Server (AUDIT.md #18): ohne
       Beleg wird der Kunde gelöscht, sonst gesperrt und von persönlichen
       Angaben befreit. Deshalb steht hier seine Meldung, nicht unsere. */
    if ((await confirm('Kunde wirklich löschen? Hängen Belege daran, bleibt der Datensatz gesperrt und ohne persönliche Angaben bestehen — die Belege müssen aufbewahrt werden.'))) {
      try {
        const res = await apiClient.delete(`/customers/${id}`);
        fetchCustomers();
        toast({ title: res.data?.art === 'geloescht' ? 'Kunde gelöscht' : 'Kunde gesperrt',
                description: res.data?.meldung });
      } catch (error) {
        toast({ title: 'Fehler beim Löschen',
                description: error.response?.data?.detail || 'Nur Admins können Kunden löschen',
                variant: 'destructive' });
      }
    }
  };

  const handleBulkDelete = async () => {
    if (selectedCustomers.length === 0) {
      toast({ title: 'Keine Auswahl', description: 'Bitte wählen Sie mindestens einen Kunden aus' });
      return;
    }

    if ((await confirm(`${selectedCustomers.length} Kunde(n) wirklich löschen? Wo Belege dranhängen, bleibt der Datensatz gesperrt bestehen.`))) {
      try {
        const res = await apiClient.post('/customers/bulk-delete', selectedCustomers);
        setSelectedCustomers([]);
        fetchCustomers();
        toast({ title: 'Erledigt', description: res.data?.message });
      } catch (error) {
        toast({ title: 'Fehler beim Löschen',
                description: error.response?.data?.detail || 'Nur Admins können Kunden löschen',
                variant: 'destructive' });
      }
    }
  };

  const toggleCustomerSelection = (customerId) => {
    if (selectedCustomers.includes(customerId)) {
      setSelectedCustomers(selectedCustomers.filter(id => id !== customerId));
    } else {
      setSelectedCustomers([...selectedCustomers, customerId]);
    }
  };

  const toggleSelectAll = () => {
    if (selectedCustomers.length === filteredCustomers.length) {
      setSelectedCustomers([]);
    } else {
      setSelectedCustomers(filteredCustomers.map(c => c.id));
    }
  };

  const handleDeleteHistory = async (historyId) => {
    if ((await confirm('Historieneintrag löschen?'))) {
      try {
        await apiClient.delete(`/customers/${selectedCustomer.id}/history/${historyId}`);
        fetchCustomerHistory(selectedCustomer.id);
      } catch (error) {
        console.error('Fehler beim Löschen des Historieneintrags:', error);
      }
    }
  };

  const handleCustomerClick = (customerId) => {
    navigate(`/customers/${customerId}`);
  };

  const handleShowHistory = (customer) => {
    setSelectedCustomer(customer);
    fetchCustomerHistory(customer.id);
    setShowHistoryModal(true);
  };

  const getCustomerDisplayName = (customer) => {
    if (customer.company) {
      return `${customer.company} (${customer.first_name} ${customer.last_name})`;
    }
    return `${customer.first_name} ${customer.last_name}`;
  };

  const getInteractionTypeLabel = (type) => {
    const interactionType = interactionTypes.find(t => t.value === type);
    return interactionType ? interactionType.label : type;
  };

  const getInteractionTypeIcon = (type) => {
    const interactionType = interactionTypes.find(t => t.value === type);
    return interactionType ? interactionType.icon : MessageSquare;
  };

  const filteredCustomers = customers.filter(customer => {
    const searchLower = searchTerm.toLowerCase();
    return (
      customer.first_name.toLowerCase().includes(searchLower) ||
      customer.last_name.toLowerCase().includes(searchLower) ||
      (customer.company && customer.company.toLowerCase().includes(searchLower)) ||
      (customer.email_order_confirmation && customer.email_order_confirmation.toLowerCase().includes(searchLower)) ||
      customer.customer_number.toLowerCase().includes(searchLower)
    );
  });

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
          <h1 className="text-2xl font-bold text-gray-900">Kunden</h1>
          <p className="text-gray-600">Verwalten Sie Ihre Kundendaten und Kommunikationshistorie</p>
        </div>
        <div className="flex items-center space-x-2">
          {deleteMode ? (
            <>
              <button
                onClick={() => {
                  setDeleteMode(false);
                  setSelectedCustomers([]);
                }}
                className="btn btn-secondary"
              >
                Abbrechen
              </button>
              {selectedCustomers.length > 0 && (
                <button
                  onClick={handleBulkDelete}
                  className="btn btn-danger"
                >
                  <Trash2 className="h-4 w-4 mr-2" />
                  {selectedCustomers.length} Löschen
                </button>
              )}
            </>
          ) : (
            <>
              <button
                onClick={() => setDeleteMode(true)}
                className="btn btn-outline"
              >
                <Trash2 className="h-4 w-4 mr-2" />
                Löschen
              </button>
              <button
                onClick={() => navigate('/customers/new')}
                className="btn btn-primary"
              >
                <Plus className="h-4 w-4" />
                Neuer Kunde
              </button>
            </>
          )}
        </div>
      </div>

      {/* Search & Bulk Actions */}
      <div className="card">
        <div className="card-body">
          <div className="flex items-center gap-4">
            <div className="relative flex-1">
              <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 h-4 w-4 text-gray-400" />
              <input
                type="text"
                placeholder="Kunden suchen..."
                className="form-input pl-10"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
            </div>
            {deleteMode && (
              <button
                onClick={toggleSelectAll}
                className="btn btn-secondary whitespace-nowrap"
              >
                {selectedCustomers.length === filteredCustomers.length && filteredCustomers.length > 0 ? 'Alle abwählen' : 'Alle auswählen'}
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Customers Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {filteredCustomers.map((customer) => (
          <div 
            key={customer.id} 
            className={`card hover:shadow-lg transition-shadow group relative ${
              selectedCustomers.includes(customer.id) ? 'ring-2 ring-blue-500' : ''
            }`}
          >
            {/* Selection Checkbox - Only in Delete Mode */}
            {deleteMode && (
              <div 
                className="absolute top-4 left-4 z-10"
                onClick={(e) => e.stopPropagation()}
              >
                <input
                  type="checkbox"
                  checked={selectedCustomers.includes(customer.id)}
                  onChange={() => toggleCustomerSelection(customer.id)}
                  className="h-5 w-5 rounded border-gray-300 cursor-pointer"
                />
              </div>
            )}
            
            <div 
              className={`card-body cursor-pointer ${deleteMode ? 'pl-14' : ''}`}
              onClick={() => !deleteMode && handleCustomerClick(customer.id)}
            >
              <div className="flex items-start justify-between mb-4">
                <div className="flex items-center flex-1">
                  <div className="p-2 bg-blue-50 rounded-lg group-hover:bg-blue-100 transition-colors">
                    <Users className="h-6 w-6 text-[#86154B]" />
                  </div>
                  <div className="ml-3 flex-1">
                    <div className="flex items-center">
                      <h3 className="text-lg font-semibold text-gray-900 group-hover:text-[#86154B] transition-colors">
                        {getCustomerDisplayName(customer)}
                      </h3>
                      <ExternalLink className="h-4 w-4 ml-2 text-gray-400 group-hover:text-blue-500 transition-colors" />
                    </div>
                    <p className="text-sm text-gray-500 flex items-center gap-2">
                      #{customer.customer_number}
                      {customer.is_internal_warehouse ? (
                        <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-[#86154B] text-white font-medium"
                          title="Systemdatensatz für das eigene Lager – auswählbar wie ein Kunde, damit Ware direkt eingelagert werden kann">
                          Eigenes Lager
                        </span>
                      ) : customer.customer_type === 'interessent' ? (
                        <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-700 font-medium">Interessent</span>
                      ) : (
                        <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-green-100 text-green-700 font-medium">Kunde</span>
                      )}
                    </p>
                  </div>
                </div>
              </div>

              <div className="space-y-2">
                {customer.email && (
                  <div className="flex items-center text-sm text-gray-600">
                    <Mail className="h-4 w-4 mr-2" />
                    <a href={`mailto:${customer.email}`} className="hover:text-primary">
                      {customer.email}
                    </a>
                  </div>
                )}
                {customer.phone && (
                  <div className="flex items-center text-sm text-gray-600">
                    <Phone className="h-4 w-4 mr-2" />
                    <a href={`tel:${customer.phone}`} className="hover:text-primary">
                      {customer.phone}
                    </a>
                  </div>
                )}
                {customer.company && (
                  <div className="flex items-center text-sm text-gray-600">
                    <Building className="h-4 w-4 mr-2" />
                    <span>{customer.company}</span>
                  </div>
                )}
                {customer.city && (
                  <div className="flex items-start text-sm text-gray-600">
                    <span>📍 {customer.postal_code} {customer.city}</span>
                  </div>
                )}
              </div>

              <div className="mt-4 pt-4 border-t border-gray-200 flex justify-between items-center">
                <div className="flex items-center">
                  <span className={`badge ${customer.is_active ? 'badge-success' : 'badge-error'}`}>
                    {customer.is_active ? 'Aktiv' : 'Inaktiv'}
                  </span>
                </div>
                <p className="text-xs text-gray-500">
                  Erstellt am {new Date(customer.created_at).toLocaleDateString('de-DE')}
                </p>
              </div>
            </div>
          </div>
        ))}
      </div>

      {filteredCustomers.length === 0 && (
        <div className="text-center py-12">
          <Users className="h-16 w-16 mx-auto mb-4 text-gray-300" />
          <h3 className="text-lg font-medium text-gray-900 mb-2">Keine Kunden gefunden</h3>
          <p className="text-gray-500">Fügen Sie Ihren ersten Kunden hinzu, um zu beginnen.</p>
        </div>
      )}

      {/* History Modal */}
      {showHistoryModal && selectedCustomer && (
        <div className="modal-overlay" onClick={(e) => {
          if (e.target === e.currentTarget) setShowHistoryModal(false);
        }}>
          <div className="modal" style={{maxWidth: '800px'}} onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3 className="modal-title">
                Kommunikationshistorie - {getCustomerDisplayName(selectedCustomer)}
              </h3>
            </div>
            <div className="modal-body">
              {/* Add new history entry */}
              <form onSubmit={handleHistorySubmit} className="mb-6 p-4 bg-gray-50 rounded-lg">
                <h4 className="font-semibold mb-3">Neuer Eintrag</h4>
                <div className="grid grid-cols-2 gap-4 mb-3">
                  <div className="form-group">
                    <label className="form-label">Typ</label>
                    <select
                      className="form-input"
                      value={historyData.interaction_type}
                      onChange={(e) => setHistoryData({ ...historyData, interaction_type: e.target.value })}
                    >
                      {interactionTypes.map((type) => (
                        <option key={type.value} value={type.value}>{type.label}</option>
                      ))}
                    </select>
                  </div>
                  <div className="form-group">
                    <label className="form-label">Betreff *</label>
                    <input
                      type="text"
                      className="form-input"
                      value={historyData.subject}
                      onChange={(e) => setHistoryData({ ...historyData, subject: e.target.value })}
                      required
                    />
                  </div>
                </div>
                <div className="form-group">
                  <label className="form-label">Beschreibung *</label>
                  <textarea
                    className="form-input"
                    rows="3"
                    value={historyData.description}
                    onChange={(e) => setHistoryData({ ...historyData, description: e.target.value })}
                    required
                  />
                </div>
                <button type="submit" className="btn btn-primary btn-sm">
                  <Plus className="h-3 w-3" />
                  Eintrag hinzufügen
                </button>
              </form>

              {/* History entries */}
              <div className="space-y-4 max-h-96 overflow-y-auto">
                {customerHistory.map((entry) => {
                  const IconComponent = getInteractionTypeIcon(entry.interaction_type);
                  return (
                    <div key={entry.id} className="border border-gray-200 rounded-lg p-4">
                      <div className="flex items-start justify-between">
                        <div className="flex items-start">
                          <div className="p-2 bg-gray-100 rounded-lg mr-3">
                            <IconComponent className="h-4 w-4 text-gray-600" />
                          </div>
                          <div className="flex-1">
                            <div className="flex items-center mb-1">
                              <span className="badge badge-info mr-2">
                                {getInteractionTypeLabel(entry.interaction_type)}
                              </span>
                              <h5 className="font-semibold text-gray-900">{entry.subject}</h5>
                            </div>
                            <p className="text-sm text-gray-600 mb-2">{entry.description}</p>
                            <p className="text-xs text-gray-500">
                              {new Date(entry.timestamp).toLocaleString('de-DE')}
                            </p>
                          </div>
                        </div>
                        <button
                          onClick={() => handleDeleteHistory(entry.id)}
                          className="btn btn-sm btn-danger"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      </div>
                    </div>
                  );
                })}
                {customerHistory.length === 0 && (
                  <div className="text-center py-8 text-gray-500">
                    <History className="h-12 w-12 mx-auto mb-4 text-gray-300" />
                    <p>Noch keine Einträge vorhanden</p>
                  </div>
                )}
              </div>
            </div>
            <div className="modal-footer">
              <button
                onClick={() => setShowHistoryModal(false)}
                className="btn btn-secondary"
              >
                Schließen
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default CustomersPage;