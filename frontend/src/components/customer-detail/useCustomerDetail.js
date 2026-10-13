import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';

import { useConfirm } from '../../hooks/useConfirm';
import { ladefehler } from '../../utils/ladefehler';
const EMPTY_CUSTOMER = {
  customer_number: '', company: '', salutation: null, first_name: '', last_name: '',
  email_order_confirmation: '', email_invoices: '',
  billing_address: null, delivery_addresses: [], contacts: [],
  payment_terms: 'net_30', payment_method: 'bank_transfer',
  vat_id: '', language: 'de', sales_representative: '',
  is_vat_free: false, delivery_times: '', has_loading_dock: false,
  max_pallet_height: null, pallet_type: 'euro_pallet',
  neutral_labels: false, notes: '', is_active: true
};

export default function useCustomerDetail({ customerId, apiClient, toast }) {
  const navigate = useNavigate();
  const confirm = useConfirm();
  const isNewCustomer = customerId === 'new';

  const [customer, setCustomer] = useState(isNewCustomer ? EMPTY_CUSTOMER : null);
  const [loading, setLoading] = useState(!isNewCustomer);
  const [editing, setEditing] = useState(isNewCustomer);
  const [activeTab, setActiveTab] = useState('details');
  const [editForm, setEditForm] = useState(isNewCustomer ? EMPTY_CUSTOMER : {});

  // Tab data
  const [salesData, setSalesData] = useState(null);
  const [productsData, setProductsData] = useState(null);
  // Statuscode, wenn die Umsätze nicht kamen (403 = kein Buchhaltungsrecht).
  // Vorher blieb der Reiter bei einem Fehler endlos auf „Laden…".
  const [umsatzFehler, setUmsatzFehler] = useState(null);
  const [decoratedArticles, setDecoratedArticles] = useState([]);
  const [documentsData, setDocumentsData] = useState(null);

  // Hinterlegte Dateien (Drucksachen-Tab, oberer Abschnitt)
  const [filesData, setFilesData] = useState(null);
  const [filesLoading, setFilesLoading] = useState(false);
  const [filesQuery, setFilesQuery] = useState('');
  const [filesTypeFilter, setFilesTypeFilter] = useState('');

  useEffect(() => {
    if (!isNewCustomer) loadCustomerData();
  }, [customerId]);

  useEffect(() => {
    if (activeTab !== 'details' && !isNewCustomer) loadTabData();
  }, [activeTab, customerId]);

  // Dateiliste: bewusst OHNE den `if (!data)`-Cache-Guard der anderen Tabs —
  // Suche und Belegart-Filter laufen serverseitig, ein Cache würde sie einfrieren.
  useEffect(() => {
    if (activeTab !== 'documents' || isNewCustomer) return undefined;
    let cancelled = false;
    const handle = setTimeout(async () => {
      setFilesLoading(true);
      try {
        const params = new URLSearchParams();
        if (filesQuery.trim()) params.set('q', filesQuery.trim());
        if (filesTypeFilter) params.set('document_type', filesTypeFilter);
        const qs = params.toString();
        const response = await apiClient.get(`/customers/${customerId}/files${qs ? `?${qs}` : ''}`);
        if (!cancelled) setFilesData(response.data);
      } catch (error) {
        if (!cancelled) {
          console.error('Error loading customer files:', error);
          setFilesData({ files: [], total_files: 0, document_types: {} });
        }
      } finally {
        if (!cancelled) setFilesLoading(false);
      }
    }, 300);
    return () => { cancelled = true; clearTimeout(handle); };
  }, [activeTab, customerId, filesQuery, filesTypeFilter, isNewCustomer]);

  const loadCustomerData = async () => {
    setLoading(true);
    try {
      const response = await apiClient.get(`/customers/${customerId}`);
      setCustomer(response.data);
      setEditForm(response.data);
    } catch {
      toast({ title: 'Fehler', description: 'Kunde konnte nicht geladen werden', variant: 'destructive' });
      navigate('/customers');
    } finally {
      setLoading(false);
    }
  };

  // Umsatz und gekaufte Artikel kommen aus demselben Rechnungsbestand und
  // verlangen beide `can_view_accounting` - geladen wird gemeinsam.
  const loadUmsatz = async () => {
    setUmsatzFehler(null);
    try {
      const [umsatz, artikel] = await Promise.all([
        apiClient.get(`/customers/${customerId}/sales`),
        apiClient.get(`/customers/${customerId}/products`),
      ]);
      setSalesData(umsatz.data);
      setProductsData(artikel.data);
    } catch (error) {
      setUmsatzFehler(error.response?.status || 500);
      if (error.response?.status !== 403) ladefehler(toast, 'Umsätze')(error);
    }
  };

  const loadTabData = async () => {
    try {
      switch (activeTab) {
        case 'sales':
          if (!salesData) await loadUmsatz();
          break;
        case 'products':
          // Nur Schmückungen. Die gekauften Artikel (`/products`) gehören zum
          // Reiter „Umsätze" und verlangen das Buchhaltungsrecht; hier
          // geladen, brach ein 403 auch die Schmückungen ab.
          try {
            const decRes = await apiClient.get(`/decorated-articles?customer_id=${customerId}`);
            setDecoratedArticles(decRes.data || []);
          } catch { setDecoratedArticles([]); }
          break;
        case 'documents':
          if (!documentsData) {
            const response = await apiClient.get(`/customers/${customerId}/documents`);
            setDocumentsData(response.data);
          }
          break;
        default:
          break;
      }
    } catch (error) {
      console.error('Error loading tab data:', error);
    }
  };

  const saveCustomer = async () => {
    setLoading(true);
    try {
      const updateData = {
        ...editForm,
        first_name: editForm.first_name || customer?.first_name || '',
        last_name: editForm.last_name || customer?.last_name || '',
        email_order_confirmation: editForm.email_order_confirmation || null,
        email_invoices: editForm.email_invoices || null,
        company: editForm.company || null,
        customer_number: editForm.customer_number || null,
        vat_id: editForm.vat_id || null,
        sales_representative: editForm.sales_representative || null,
        delivery_times: editForm.delivery_times || null,
        notes: editForm.notes || null
      };

      if (isNewCustomer) {
        const response = await apiClient.post('/customers', updateData);
        toast({ title: 'Erfolg', description: 'Kunde erfolgreich erstellt' });
        navigate(`/customers/${response.data.id}`, { replace: true });
      } else {
        const response = await apiClient.put(`/customers/${customerId}`, updateData);
        setCustomer(response.data);
        setEditForm(response.data);
        setEditing(false);
        toast({ title: 'Erfolg', description: 'Kunde erfolgreich aktualisiert' });
      }
    } catch (error) {
      let errorMessage = 'Speichern fehlgeschlagen';
      if (error.response?.data?.detail) {
        const detail = error.response.data.detail;
        // Eine Validierungsliste kommt von `apiClient` schon als Text.
        if (typeof detail === 'string') errorMessage = detail;
        else if (typeof detail === 'object') errorMessage = detail.msg || JSON.stringify(detail);
      } else if (error.message) {
        errorMessage = error.message;
      }
      toast({ title: 'Fehler beim Speichern', description: errorMessage, variant: 'destructive' });
    } finally {
      setLoading(false);
    }
  };

  const deleteCustomer = async () => {
    if (!(await confirm('Diesen Kunden löschen? Hängen Belege daran, bleibt der Datensatz '
                        + 'gesperrt und ohne persönliche Angaben bestehen — die Belege müssen '
                        + 'aufbewahrt werden.'))) return;
    setLoading(true);
    try {
      // Ob gelöscht oder gesperrt, entscheidet der Server (AUDIT.md #18).
      const res = await apiClient.delete(`/customers/${customerId}`);
      toast({ title: res.data?.art === 'geloescht' ? 'Kunde gelöscht' : 'Kunde gesperrt',
              description: res.data?.meldung });
      navigate('/customers');
    } catch {
      toast({ title: 'Fehler', description: 'Kunde konnte nicht gelöscht werden', variant: 'destructive' });
    } finally {
      setLoading(false);
    }
  };

  // Contact CRUD
  const addContact = () => {
    setEditForm({
      ...editForm,
      contacts: [...(editForm.contacts || []), {
        id: Date.now().toString(), salutation: null, first_name: '', last_name: '',
        function: 'other', email: '', phone: '', mobile: '', notes: '', is_primary: false
      }]
    });
  };

  const updateContact = (index, field, value) => {
    const contacts = [...(editForm.contacts || [])];
    contacts[index] = { ...contacts[index], [field]: value };
    setEditForm({ ...editForm, contacts });
  };

  const removeContact = (index) => {
    const contacts = [...(editForm.contacts || [])];
    contacts.splice(index, 1);
    setEditForm({ ...editForm, contacts });
  };

  // Delivery address CRUD
  const addDeliveryAddress = () => {
    setEditForm({
      ...editForm,
      delivery_addresses: [...(editForm.delivery_addresses || []), {
        id: Date.now().toString(), address_type: 'delivery', name: '', company: '',
        street: '', city: '', postal_code: '', country: 'Deutschland',
        additional_info: '', is_default: false
      }]
    });
  };

  const updateDeliveryAddress = (index, field, value) => {
    const addresses = [...(editForm.delivery_addresses || [])];
    addresses[index] = { ...addresses[index], [field]: value };
    setEditForm({ ...editForm, delivery_addresses: addresses });
  };

  const removeDeliveryAddress = (index) => {
    const addresses = [...(editForm.delivery_addresses || [])];
    addresses.splice(index, 1);
    setEditForm({ ...editForm, delivery_addresses: addresses });
  };

  return {
    customer, loading, editing, setEditing, activeTab, setActiveTab,
    editForm, setEditForm, isNewCustomer,
    salesData, productsData, decoratedArticles, documentsData, umsatzFehler, loadUmsatz,
    filesData, filesLoading, filesQuery, setFilesQuery, filesTypeFilter, setFilesTypeFilter,
    saveCustomer, deleteCustomer,
    addContact, updateContact, removeContact,
    addDeliveryAddress, updateDeliveryAddress, removeDeliveryAddress,
    navigate
  };
}
