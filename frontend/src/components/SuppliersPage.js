import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, Search, Building2, ChevronRight, Trash2 } from 'lucide-react';

import { useToast } from '../hooks/use-toast';
import { useConfirm } from '../hooks/useConfirm';
const SuppliersPage = ({ apiClient }) => {
  const navigate = useNavigate();
  const confirm = useConfirm();
  const { toast } = useToast();
  const [suppliers, setSuppliers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedSuppliers, setSelectedSuppliers] = useState([]);
  const [deleteMode, setDeleteMode] = useState(false);

  useEffect(() => {
    fetchSuppliers();
  }, []);

  const fetchSuppliers = async () => {
    try {
      const response = await apiClient.get('/suppliers');
      setSuppliers(response.data);
    } catch (error) {
      console.error('Fehler beim Laden der Lieferanten:', error);
    } finally {
      setLoading(false);
    }
  };

  const handleSupplierClick = (supplierId) => {
    navigate(`/suppliers/${supplierId}`);
  };

  const handleBulkDelete = async () => {
    if (selectedSuppliers.length === 0) {
      toast({ title: 'Keine Auswahl', description: 'Bitte wählen Sie mindestens einen Lieferanten aus' });
      return;
    }

    if ((await confirm(`${selectedSuppliers.length} Lieferant(en) wirklich löschen? Wo Belege dranhängen, bleibt der Datensatz gesperrt bestehen.`))) {
      try {
        const res = await apiClient.post('/suppliers/bulk-delete', selectedSuppliers);
        setSelectedSuppliers([]);
        fetchSuppliers();
        toast({ title: 'Erledigt', description: res.data?.message });
      } catch (error) {
        toast({ title: 'Fehler beim Löschen',
                description: error.response?.data?.detail || 'Nur Admins können Lieferanten löschen',
                variant: 'destructive' });
      }
    }
  };

  const toggleSupplierSelection = (supplierId) => {
    if (selectedSuppliers.includes(supplierId)) {
      setSelectedSuppliers(selectedSuppliers.filter(id => id !== supplierId));
    } else {
      setSelectedSuppliers([...selectedSuppliers, supplierId]);
    }
  };

  const toggleSelectAll = () => {
    if (selectedSuppliers.length === filteredSuppliers.length) {
      setSelectedSuppliers([]);
    } else {
      setSelectedSuppliers(filteredSuppliers.map(s => s.id));
    }
  };

  const filteredSuppliers = suppliers.filter(supplier =>
    supplier.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
    (supplier.email_inquiries && supplier.email_inquiries.toLowerCase().includes(searchTerm.toLowerCase())) ||
    (supplier.supplier_address?.city && supplier.supplier_address.city.toLowerCase().includes(searchTerm.toLowerCase()))
  );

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
          <h1 className="text-2xl font-bold text-gray-900">Lieferanten</h1>
          <p className="text-gray-600">Verwalten Sie Ihre Geschäftspartner</p>
        </div>
        <div className="flex items-center space-x-2">
          {deleteMode ? (
            <>
              <button
                onClick={() => {
                  setDeleteMode(false);
                  setSelectedSuppliers([]);
                }}
                className="btn btn-secondary"
              >
                Abbrechen
              </button>
              {selectedSuppliers.length > 0 && (
                <button
                  onClick={handleBulkDelete}
                  className="btn btn-danger"
                >
                  <Trash2 className="h-4 w-4 mr-2" />
                  {selectedSuppliers.length} Löschen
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
                onClick={() => navigate('/suppliers/new')}
                className="btn btn-primary"
              >
                <Plus className="h-4 w-4" />
                Neuer Lieferant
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
                placeholder="Lieferanten suchen..."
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
                {selectedSuppliers.length === filteredSuppliers.length && filteredSuppliers.length > 0 ? 'Alle abwählen' : 'Alle auswählen'}
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Suppliers Table */}
      <div className="card">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-gray-200">
            <thead className="bg-gray-50">
              <tr>
                {deleteMode && <th className="px-6 py-3 text-left w-12"></th>}
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Lieferant
                </th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Lieferantennummer
                </th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Kontakt
                </th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Standort
                </th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Erstellt
                </th>
                <th className="px-6 py-3 text-right text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Aktion
                </th>
              </tr>
            </thead>
            <tbody className="bg-white divide-y divide-gray-200">
              {filteredSuppliers.map((supplier) => {
                const primaryContact = supplier.contacts?.find(c => c.is_primary) || supplier.contacts?.[0];
                return (
                  <tr 
                    key={supplier.id}
                    className={`hover:bg-gray-50 transition-colors ${
                      selectedSuppliers.includes(supplier.id) ? 'bg-blue-50' : ''
                    }`}
                  >
                    {deleteMode && (
                      <td className="px-6 py-4 whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
                        <input
                          type="checkbox"
                          checked={selectedSuppliers.includes(supplier.id)}
                          onChange={() => toggleSupplierSelection(supplier.id)}
                          className="h-4 w-4 rounded border-gray-300 cursor-pointer"
                        />
                      </td>
                    )}
                    <td className="px-6 py-4 whitespace-nowrap cursor-pointer" onClick={() => !deleteMode && handleSupplierClick(supplier.id)}>
                      <div className="flex items-center">
                        <div className="flex-shrink-0 h-10 w-10 bg-primary bg-opacity-10 rounded-lg flex items-center justify-center">
                          <Building2 className="h-5 w-5 text-primary" />
                        </div>
                        <div className="ml-4">
                          <div className="text-sm font-medium text-gray-900">{supplier.name}</div>
                          {supplier.is_vat_free && (
                            <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-medium bg-blue-100 text-blue-800">
                              MwSt. frei
                            </span>
                          )}
                        </div>
                      </div>
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap cursor-pointer" onClick={() => !deleteMode && handleSupplierClick(supplier.id)}>
                      <div className="text-sm text-gray-900">{supplier.supplier_number || '-'}</div>
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap cursor-pointer" onClick={() => !deleteMode && handleSupplierClick(supplier.id)}>
                      <div className="text-sm text-gray-900">
                        {primaryContact ? (
                          <div>
                            <div>{primaryContact.first_name} {primaryContact.last_name}</div>
                            {primaryContact.email && (
                              <div className="text-xs text-gray-500">{primaryContact.email}</div>
                            )}
                          </div>
                        ) : supplier.email_inquiries ? (
                          <div className="text-xs text-gray-500">{supplier.email_inquiries}</div>
                        ) : (
                          '-'
                        )}
                      </div>
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap cursor-pointer" onClick={() => !deleteMode && handleSupplierClick(supplier.id)}>
                      <div className="text-sm text-gray-900">
                        {supplier.supplier_address ? (
                          <div>
                            <div>{supplier.supplier_address.city}</div>
                            {supplier.supplier_address.country && supplier.supplier_address.country !== 'Deutschland' && (
                              <div className="text-xs text-gray-500">{supplier.supplier_address.country}</div>
                            )}
                          </div>
                        ) : (
                          '-'
                        )}
                      </div>
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500 cursor-pointer" onClick={() => !deleteMode && handleSupplierClick(supplier.id)}>
                      {new Date(supplier.created_at).toLocaleDateString('de-DE')}
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap text-right text-sm font-medium cursor-pointer" onClick={() => !deleteMode && handleSupplierClick(supplier.id)}>
                      <ChevronRight className="h-5 w-5 text-gray-400" />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        
        {filteredSuppliers.length === 0 && (
          <div className="text-center py-12">
            <Building2 className="h-16 w-16 mx-auto mb-4 text-gray-300" />
            <h3 className="text-lg font-medium text-gray-900 mb-2">Keine Lieferanten gefunden</h3>
            <p className="text-gray-500">
              {searchTerm 
                ? 'Versuchen Sie einen anderen Suchbegriff.' 
                : 'Fügen Sie Ihren ersten Lieferanten hinzu, um zu beginnen.'}
            </p>
          </div>
        )}
      </div>
    </div>
  );
};

export default SuppliersPage;