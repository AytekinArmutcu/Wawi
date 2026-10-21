import React, { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Button } from './ui/button';
import { Input } from './ui/input';
import { useToast } from '../hooks/use-toast';
import { ArrowLeft, Edit, Save, X, Plus, Trash2, Building2, Mail, Phone } from 'lucide-react';
import { CONTACT_FUNCTIONS, SALUTATIONS, contactName, contactFunctionLabel, salutationLabel } from './shared/contactLabels';
import AuskunftButton from './shared/AuskunftButton';

import { useConfirm } from '../hooks/useConfirm';
const SupplierDetailPage = ({ apiClient }) => {
  const { supplierId } = useParams();
  const confirm = useConfirm();
  const navigate = useNavigate();
  const { toast } = useToast();
  
  // Check if we're creating a new supplier
  const isNewSupplier = supplierId === 'new';
  
  const [supplier, setSupplier] = useState(null);
  const [loading, setLoading] = useState(!isNewSupplier);
  const [editing, setEditing] = useState(isNewSupplier);
  
  // Default empty supplier for new creation
  const emptySupplier = {
    name: '',
    supplier_number: '',
    supplier_address: null,
    email_inquiries: '',
    email_orders: '',
    email_print_data: '',
    contacts: [],
    payment_terms: 'net_30',
    payment_method: 'bank_transfer',
    language: 'de',
    vat_id: '',
    is_vat_free: false,
    datev_kreditor_account: '',
    customer_number_at_supplier: '',
    notes: '',
    is_active: true,
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString()
  };
  
  // Edit form state
  const [editForm, setEditForm] = useState(isNewSupplier ? emptySupplier : {});

  useEffect(() => {
    if (!isNewSupplier) {
      loadSupplierData();
    } else {
      // Set empty supplier for new creation mode
      setSupplier(emptySupplier);
      setEditForm(emptySupplier);
    }
  }, [supplierId]);

  const loadSupplierData = async () => {
    setLoading(true);
    try {
      const response = await apiClient.get(`/suppliers/${supplierId}`);
      setSupplier(response.data);
      setEditForm(response.data);
    } catch (error) {
      console.error('Error loading supplier:', error);
      toast({
        title: "Fehler",
        description: "Lieferant konnte nicht geladen werden",
        variant: "destructive"
      });
      navigate('/suppliers');
    } finally {
      setLoading(false);
    }
  };

  const saveSupplier = async () => {
    setLoading(true);
    try {
      const updateData = {
        ...editForm,
        name: editForm.name || supplier?.name || '',
        // Convert empty strings to null for optional email fields
        email_inquiries: editForm.email_inquiries || null,
        email_orders: editForm.email_orders || null,
        email_print_data: editForm.email_print_data || null,
        notes: editForm.notes || null,
        // Leer heißt „keine“; der Server bereinigt (CLAUDE.md §5.5g).
        customer_number_at_supplier: (editForm.customer_number_at_supplier || '').trim() || null
      };

      let response;
      if (isNewSupplier) {
        // Create new supplier
        response = await apiClient.post('/suppliers', updateData);
        toast({
          title: "Erfolg",
          description: "Lieferant erfolgreich erstellt",
        });
        // Navigate to the new supplier's detail page
        navigate(`/suppliers/${response.data.id}`, { replace: true });
      } else {
        // Update existing supplier
        response = await apiClient.put(`/suppliers/${supplierId}`, updateData);
        setSupplier(response.data);
        setEditForm(response.data);
        setEditing(false);
        toast({
          title: "Erfolg",
          description: "Lieferant erfolgreich aktualisiert",
        });
      }
    } catch (error) {
      console.error('Error saving supplier:', error);
      
      // Text oder Objekt - eine Validierungsliste macht `apiClient` schon zu Text.
      let errorMessage = 'Lieferant konnte nicht gespeichert werden';
      if (error.response?.data?.detail) {
        const detail = error.response.data.detail;
        if (typeof detail === 'string') {
          errorMessage = detail;
        } else if (typeof detail === 'object') {
          errorMessage = detail.msg || JSON.stringify(detail);
        }
      } else if (error.message) {
        errorMessage = error.message;
      }
      
      toast({
        title: "Fehler",
        description: errorMessage,
        variant: "destructive"
      });
    } finally {
      setLoading(false);
    }
  };

  const deleteSupplier = async () => {
    if (!(await confirm('Diesen Lieferanten löschen? Hängen Bestellungen oder '
                        + 'Eingangsrechnungen daran, bleibt der Datensatz gesperrt und ohne '
                        + 'persönliche Angaben bestehen — die Belege müssen aufbewahrt werden.'))) {
      return;
    }

    setLoading(true);
    try {
      // Ob gelöscht oder gesperrt, entscheidet der Server (AUDIT.md #18).
      const res = await apiClient.delete(`/suppliers/${supplierId}`);
      toast({
        title: res.data?.art === 'geloescht' ? 'Lieferant gelöscht' : 'Lieferant gesperrt',
        description: res.data?.meldung,
      });
      navigate('/suppliers');
    } catch (error) {
      console.error('Error deleting supplier:', error);
      toast({
        title: "Fehler",
        description: error.response?.data?.detail || "Lieferant konnte nicht gelöscht werden",
        variant: "destructive"
      });
      setLoading(false);
    }
  };

  const addContact = () => {
    const newContact = {
      id: `new-${Date.now()}`,
      salutation: null,
      first_name: '',
      last_name: '',
      function: 'other',
      email: '',
      phone: '',
      mobile: '',
      notes: '',
      is_primary: false
    };
    setEditForm({
      ...editForm,
      contacts: [...(editForm.contacts || []), newContact]
    });
  };

  const updateContact = (index, field, value) => {
    const updatedContacts = [...(editForm.contacts || [])];
    updatedContacts[index] = {
      ...updatedContacts[index],
      [field]: value
    };
    setEditForm({
      ...editForm,
      contacts: updatedContacts
    });
  };

  const removeContact = (index) => {
    const updatedContacts = [...(editForm.contacts || [])];
    updatedContacts.splice(index, 1);
    setEditForm({
      ...editForm,
      contacts: updatedContacts
    });
  };

  if (loading && !supplier) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary"></div>
      </div>
    );
  }

  if (!supplier) {
    return (
      <div className="text-center py-8">
        <p className="text-gray-500">Lieferant nicht gefunden</p>
      </div>
    );
  }

  const displayData = editing ? editForm : supplier;

  return (
    <div className="space-y-6 pb-10">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center space-x-4">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => navigate('/suppliers')}
          >
            <ArrowLeft className="h-4 w-4 mr-2" />
            Zurück
          </Button>
          <div>
            <h1 className="text-2xl font-bold text-gray-900">
              {isNewSupplier ? 'Neuer Lieferant' : supplier.name}
            </h1>
            {!isNewSupplier && (
              <p className="text-sm text-gray-500">Lieferant #{supplier.supplier_number}</p>
            )}
          </div>
        </div>
        
        <div className="flex items-center space-x-2">
          {editing ? (
            <>
              <Button
                variant="ghost"
                onClick={() => {
                  if (isNewSupplier) {
                    navigate('/suppliers');
                  } else {
                    setEditing(false);
                    setEditForm(supplier);
                  }
                }}
              >
                <X className="h-4 w-4 mr-2" />
                Abbrechen
              </Button>
              <Button onClick={saveSupplier} disabled={loading}>
                <Save className="h-4 w-4 mr-2" />
                Speichern
              </Button>
            </>
          ) : (
            <>
              {!isNewSupplier && (
                <AuskunftButton pfad={`/suppliers/${supplierId}/export`} />
              )}
              <Button variant="outline" onClick={deleteSupplier}>
                <Trash2 className="h-4 w-4 mr-2" />
                Löschen
              </Button>
              <Button onClick={() => setEditing(true)}>
                <Edit className="h-4 w-4 mr-2" />
                Bearbeiten
              </Button>
            </>
          )}
        </div>
      </div>

      {/* Main Content */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column - Main Info */}
        <div className="lg:col-span-2 space-y-6">
          {/* Basic Info */}
          <div className="card">
            <div className="card-header">
              <h3 className="card-title">Grundinformationen</h3>
            </div>
            <div className="card-body space-y-4">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="form-label">Firmenname *</label>
                  {editing ? (
                    <Input
                      value={editForm.name || ''}
                      onChange={(e) => setEditForm({ ...editForm, name: e.target.value })}
                    />
                  ) : (
                    <p className="text-gray-900">{displayData.name || '-'}</p>
                  )}
                </div>
                <div>
                  <label className="form-label">Lieferantennummer</label>
                  <p className="text-gray-900">{displayData.supplier_number || '-'}</p>
                </div>
                <div>
                  <label className="form-label">USt-IdNr.</label>
                  {editing ? (
                    <Input
                      value={editForm.vat_id || ''}
                      onChange={(e) => setEditForm({ ...editForm, vat_id: e.target.value })}
                      placeholder="z. B. IT01234567890"
                      data-testid="supplier-vat-id"
                    />
                  ) : (
                    <p className="text-gray-900">{displayData.vat_id || '-'}</p>
                  )}
                </div>
                {/* Unsere Kundennummer beim Lieferanten: steht auf dem
                    Bestell-PDF im zweiten Kasten (CLAUDE.md §5.5g). */}
                <div>
                  <label className="form-label" htmlFor="supplier-customer-number">Unsere Kundennummer beim Lieferanten</label>
                  {editing ? (
                    <Input
                      id="supplier-customer-number"
                      value={editForm.customer_number_at_supplier || ''}
                      onChange={(e) => setEditForm({ ...editForm, customer_number_at_supplier: e.target.value })}
                      maxLength={40}
                      data-testid="supplier-customer-number"
                    />
                  ) : (
                    <p className="text-gray-900" data-testid="supplier-customer-number-view">
                      {displayData.customer_number_at_supplier || '-'}
                    </p>
                  )}
                </div>
              </div>
            </div>
          </div>

          {/* Address */}
          <div className="card">
            <div className="card-header">
              <h3 className="card-title">Lieferantenadresse</h3>
            </div>
            <div className="card-body space-y-4">
              {editing ? (
                <>
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="form-label">Firma</label>
                      <Input
                        value={editForm.supplier_address?.company || ''}
                        onChange={(e) => setEditForm({
                          ...editForm,
                          supplier_address: {
                            ...(editForm.supplier_address || {}),
                            company: e.target.value,
                            address_type: 'billing',
                            street: editForm.supplier_address?.street || '',
                            city: editForm.supplier_address?.city || '',
                            postal_code: editForm.supplier_address?.postal_code || ''
                          }
                        })}
                      />
                    </div>
                  </div>
                  <div>
                    <label className="form-label">Straße</label>
                    <Input
                      value={editForm.supplier_address?.street || ''}
                      onChange={(e) => setEditForm({
                        ...editForm,
                        supplier_address: {
                          ...(editForm.supplier_address || {}),
                          street: e.target.value,
                          address_type: 'billing',
                          city: editForm.supplier_address?.city || '',
                          postal_code: editForm.supplier_address?.postal_code || ''
                        }
                      })}
                    />
                  </div>
                  <div className="grid grid-cols-3 gap-4">
                    <div>
                      <label className="form-label">PLZ</label>
                      <Input
                        value={editForm.supplier_address?.postal_code || ''}
                        onChange={(e) => setEditForm({
                          ...editForm,
                          supplier_address: {
                            ...(editForm.supplier_address || {}),
                            postal_code: e.target.value,
                            address_type: 'billing',
                            street: editForm.supplier_address?.street || '',
                            city: editForm.supplier_address?.city || ''
                          }
                        })}
                      />
                    </div>
                    <div className="col-span-2">
                      <label className="form-label">Stadt</label>
                      <Input
                        value={editForm.supplier_address?.city || ''}
                        onChange={(e) => setEditForm({
                          ...editForm,
                          supplier_address: {
                            ...(editForm.supplier_address || {}),
                            city: e.target.value,
                            address_type: 'billing',
                            street: editForm.supplier_address?.street || '',
                            postal_code: editForm.supplier_address?.postal_code || ''
                          }
                        })}
                      />
                    </div>
                  </div>
                  <div>
                    <label className="form-label">Land</label>
                    <Input
                      value={editForm.supplier_address?.country || 'Deutschland'}
                      onChange={(e) => setEditForm({
                        ...editForm,
                        supplier_address: {
                          ...(editForm.supplier_address || {}),
                          country: e.target.value,
                          address_type: 'billing',
                          street: editForm.supplier_address?.street || '',
                          city: editForm.supplier_address?.city || '',
                          postal_code: editForm.supplier_address?.postal_code || ''
                        }
                      })}
                    />
                  </div>
                </>
              ) : (
                <div>
                  {displayData.supplier_address ? (
                    <div className="text-gray-900">
                      {displayData.supplier_address.company && (
                        <p className="font-medium">{displayData.supplier_address.company}</p>
                      )}
                      <p>{displayData.supplier_address.street}</p>
                      <p>{displayData.supplier_address.postal_code} {displayData.supplier_address.city}</p>
                      <p>{displayData.supplier_address.country}</p>
                    </div>
                  ) : (
                    <p className="text-gray-500">Keine Adresse hinterlegt</p>
                  )}
                </div>
              )}
            </div>
          </div>

          {/* Email Addresses */}
          <div className="card">
            <div className="card-header">
              <h3 className="card-title">E-Mail-Adressen</h3>
            </div>
            <div className="card-body space-y-4">
              <div>
                <label className="form-label">Mail für Anfragen</label>
                {editing ? (
                  <Input
                    type="email"
                    value={editForm.email_inquiries || ''}
                    onChange={(e) => setEditForm({ ...editForm, email_inquiries: e.target.value })}
                  />
                ) : (
                  <p className="text-gray-900">{displayData.email_inquiries || '-'}</p>
                )}
              </div>
              <div>
                <label className="form-label">Mail für Bestellung</label>
                {editing ? (
                  <Input
                    type="email"
                    value={editForm.email_orders || ''}
                    onChange={(e) => setEditForm({ ...editForm, email_orders: e.target.value })}
                  />
                ) : (
                  <p className="text-gray-900">{displayData.email_orders || '-'}</p>
                )}
              </div>
              <div>
                <label className="form-label">Mail für Druckdatenbearbeitung</label>
                {editing ? (
                  <Input
                    type="email"
                    value={editForm.email_print_data || ''}
                    onChange={(e) => setEditForm({ ...editForm, email_print_data: e.target.value })}
                  />
                ) : (
                  <p className="text-gray-900">{displayData.email_print_data || '-'}</p>
                )}
              </div>
            </div>
          </div>

          {/* Contacts */}
          <div className="card">
            <div className="card-header flex justify-between items-center">
              <h3 className="card-title">Ansprechpartner</h3>
              {editing && (
                <Button size="sm" variant="outline" onClick={addContact}>
                  <Plus className="h-4 w-4 mr-2" />
                  Hinzufügen
                </Button>
              )}
            </div>
            <div className="card-body space-y-4">
              {(editing ? editForm.contacts : displayData.contacts)?.length > 0 ? (
                (editing ? editForm.contacts : displayData.contacts).map((contact, index) => (
                  <div key={contact.id || index} className="p-4 border border-gray-200 rounded-lg space-y-3">
                    {editing ? (
                      <>
                        <div className="flex justify-between items-start">
                          <div className="grid grid-cols-2 gap-3 flex-1">
                            <div>
                              <label className="form-label">Vorname</label>
                              <Input
                                value={contact.first_name || ''}
                                onChange={(e) => updateContact(index, 'first_name', e.target.value)}
                              />
                            </div>
                            <div>
                              <label className="form-label">Nachname</label>
                              <Input
                                value={contact.last_name || ''}
                                onChange={(e) => updateContact(index, 'last_name', e.target.value)}
                              />
                            </div>
                          </div>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => removeContact(index)}
                            className="ml-2"
                          >
                            <Trash2 className="h-4 w-4 text-red-500" />
                          </Button>
                        </div>
                        <div className="grid grid-cols-2 gap-3">
                          {/* Anrede fuer Einkaufsanfrage und Bestellung (CLAUDE.md §5.9c); "–" = keine Angabe. */}
                          <div>
                            <label className="form-label">Anrede</label>
                            <select
                              className="form-input"
                              value={contact.salutation || ''}
                              onChange={(e) => updateContact(index, 'salutation', e.target.value || null)}
                              data-testid={`supplier-contact-salutation-${index}`}
                            >
                              <option value="">–</option>
                              {SALUTATIONS.map(s => (
                                <option key={s.value} value={s.value}>{s.label}</option>
                              ))}
                            </select>
                          </div>
                          <div>
                            <label className="form-label">Funktion</label>
                            <select
                              className="form-input"
                              value={contact.function || 'other'}
                              onChange={(e) => updateContact(index, 'function', e.target.value)}
                            >
                              {CONTACT_FUNCTIONS.map(f => (
                                <option key={f.value} value={f.value}>{f.label}</option>
                              ))}
                            </select>
                          </div>
                        </div>
                        <div className="grid grid-cols-2 gap-3">
                          <div>
                            <label className="form-label">E-Mail</label>
                            <Input
                              type="email"
                              value={contact.email || ''}
                              onChange={(e) => updateContact(index, 'email', e.target.value)}
                            />
                          </div>
                          <div>
                            <label className="form-label">Telefon</label>
                            <Input
                              value={contact.phone || ''}
                              onChange={(e) => updateContact(index, 'phone', e.target.value)}
                            />
                          </div>
                        </div>
                      </>
                    ) : (
                      <div>
                        <div className="flex items-start justify-between">
                          <div>
                            <p className="font-medium text-gray-900">
                              {[salutationLabel(contact.salutation), contactName(contact)].filter(Boolean).join(' ')}
                            </p>
                            <p className="text-sm text-gray-600">
                              {contactFunctionLabel(contact.function)}
                            </p>
                          </div>
                        </div>
                        <div className="mt-2 space-y-1">
                          {contact.email && (
                            <div className="flex items-center text-sm text-gray-600">
                              <Mail className="h-4 w-4 mr-2" />
                              <a href={`mailto:${contact.email}`} className="hover:text-primary">
                                {contact.email}
                              </a>
                            </div>
                          )}
                          {contact.phone && (
                            <div className="flex items-center text-sm text-gray-600">
                              <Phone className="h-4 w-4 mr-2" />
                              <a href={`tel:${contact.phone}`} className="hover:text-primary">
                                {contact.phone}
                              </a>
                            </div>
                          )}
                        </div>
                      </div>
                    )}
                  </div>
                ))
              ) : (
                <p className="text-gray-500">Keine Ansprechpartner hinterlegt</p>
              )}
            </div>
          </div>

        </div>

        {/* Right Column - Additional Info */}
        <div className="space-y-6">
          {/* Extended Info */}
          <div className="card">
            <div className="card-header">
              <h3 className="card-title">Erweiterte Infos</h3>
            </div>
            <div className="card-body space-y-4">
              <div>
                <label className="form-label">Zahlungsbedingungen</label>
                {editing ? (
                  <select
                    className="form-input"
                    value={editForm.payment_terms || 'net_30'}
                    onChange={(e) => setEditForm({ ...editForm, payment_terms: e.target.value })}
                  >
                    <option value="immediate">Sofort</option>
                    <option value="net_7">7 Tage</option>
                    <option value="net_14">14 Tage</option>
                    <option value="net_30">30 Tage</option>
                    <option value="net_60">60 Tage</option>
                    <option value="prepayment">Vorkasse</option>
                  </select>
                ) : (
                  <p className="text-gray-900">
                    {displayData.payment_terms === 'immediate' ? 'Sofort' :
                     displayData.payment_terms === 'net_7' ? '7 Tage' :
                     displayData.payment_terms === 'net_14' ? '14 Tage' :
                     displayData.payment_terms === 'net_30' ? '30 Tage' :
                     displayData.payment_terms === 'net_60' ? '60 Tage' :
                     displayData.payment_terms === 'prepayment' ? 'Vorkasse' : '-'}
                  </p>
                )}
              </div>

              <div>
                <label className="form-label">DATEV-Kreditorenkonto</label>
                {editing ? (
                  <input
                    className="form-input"
                    value={editForm.datev_kreditor_account || ''}
                    onChange={(e) => setEditForm({ ...editForm, datev_kreditor_account: e.target.value })}
                    placeholder="z. B. 70001"
                    data-testid="datev-kreditor-input"
                  />
                ) : (
                  <p className="text-gray-900">{displayData.datev_kreditor_account || '-'}</p>
                )}
                <p className="text-xs text-gray-400 mt-1">Leer lassen — beim DATEV-Export wird eine Nummer vergeben.</p>
              </div>

              <div>
                <label className="form-label">Zahlungsart</label>
                {editing ? (
                  <select
                    className="form-input"
                    value={editForm.payment_method || 'bank_transfer'}
                    onChange={(e) => setEditForm({ ...editForm, payment_method: e.target.value })}
                  >
                    <option value="bank_transfer">Überweisung</option>
                    <option value="direct_debit">Lastschrift</option>
                    <option value="credit_card">Kreditkarte</option>
                    <option value="cash">Bar</option>
                    <option value="paypal">PayPal</option>
                    <option value="check">Scheck</option>
                  </select>
                ) : (
                  <p className="text-gray-900">
                    {displayData.payment_method === 'bank_transfer' ? 'Überweisung' :
                     displayData.payment_method === 'direct_debit' ? 'Lastschrift' :
                     displayData.payment_method === 'credit_card' ? 'Kreditkarte' :
                     displayData.payment_method === 'cash' ? 'Bar' :
                     displayData.payment_method === 'paypal' ? 'PayPal' :
                     displayData.payment_method === 'check' ? 'Scheck' : '-'}
                  </p>
                )}
              </div>

              <div>
                <label className="form-label">Sprache</label>
                {editing ? (
                  <select
                    className="form-input"
                    value={editForm.language || 'de'}
                    onChange={(e) => setEditForm({ ...editForm, language: e.target.value })}
                  >
                    <option value="de">Deutsch</option>
                    <option value="en">Englisch</option>
                    <option value="tr">Türkisch</option>
                  </select>
                ) : (
                  <p className="text-gray-900">
                    {displayData.language === 'de' ? 'Deutsch' :
                     displayData.language === 'en' ? 'Englisch' :
                     displayData.language === 'tr' ? 'Türkisch' : '-'}
                  </p>
                )}
              </div>

              <div className="flex items-center space-x-2">
                {editing ? (
                  <input
                    type="checkbox"
                    checked={editForm.is_vat_free || false}
                    onChange={(e) => setEditForm({ ...editForm, is_vat_free: e.target.checked })}
                    className="h-4 w-4"
                  />
                ) : (
                  <div className={`h-4 w-4 rounded border ${displayData.is_vat_free ? 'bg-primary border-primary' : 'border-gray-300'}`}>
                    {displayData.is_vat_free && (
                      <svg className="h-4 w-4 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                      </svg>
                    )}
                  </div>
                )}
                <label className="form-label mb-0">MwSt. frei</label>
              </div>
              
              {/* Lieferzeit */}
              <div>
                <label className="form-label">Lieferzeit (Wochen)</label>
                {editing ? (
                  <div className="flex items-center gap-2">
                    <input
                      type="number"
                      min="0"
                      className="form-input w-20"
                      value={editForm.delivery_time_min || ''}
                      onChange={(e) => setEditForm({ ...editForm, delivery_time_min: parseInt(e.target.value) || null })}
                      placeholder="Von"
                    />
                    <span className="text-gray-500">bis</span>
                    <input
                      type="number"
                      min="0"
                      className="form-input w-20"
                      value={editForm.delivery_time_max || ''}
                      onChange={(e) => setEditForm({ ...editForm, delivery_time_max: parseInt(e.target.value) || null })}
                      placeholder="Bis"
                    />
                    <span className="text-gray-500">Wochen</span>
                  </div>
                ) : (
                  <p className="text-gray-900">
                    {displayData.delivery_time_min && displayData.delivery_time_max 
                      ? `${displayData.delivery_time_min} - ${displayData.delivery_time_max} Wochen`
                      : displayData.delivery_time_min 
                        ? `ab ${displayData.delivery_time_min} Wochen`
                        : displayData.delivery_time_max 
                          ? `bis ${displayData.delivery_time_max} Wochen`
                          : '-'}
                  </p>
                )}
              </div>

              {/* FOB zu DAP */}
              <div>
                <label className="form-label">FOB zu DAP</label>
                {editing ? (
                  <select
                    className="form-input"
                    value={editForm.fob_to_dap ? 'ja' : 'nein'}
                    onChange={(e) => setEditForm({ ...editForm, fob_to_dap: e.target.value === 'ja' })}
                    data-testid="fob-to-dap-select"
                  >
                    <option value="nein">Nein</option>
                    <option value="ja">Ja</option>
                  </select>
                ) : (
                  <p className="text-gray-900" data-testid="fob-to-dap-display">
                    {displayData.fob_to_dap ? 'Ja' : 'Nein'}
                  </p>
                )}
              </div>
            </div>
          </div>

          {/* Notes */}
          <div className="card">
            <div className="card-header">
              <h3 className="card-title">Notizen</h3>
            </div>
            <div className="card-body">
              {editing ? (
                <textarea
                  className="form-input"
                  rows="6"
                  value={editForm.notes || ''}
                  onChange={(e) => setEditForm({ ...editForm, notes: e.target.value })}
                  placeholder="Interne Notizen zum Lieferanten..."
                />
              ) : (
                <p className="text-gray-900 whitespace-pre-wrap">{displayData.notes || 'Keine Notizen'}</p>
              )}
            </div>
          </div>

          {/* Status */}
          <div className="card">
            <div className="card-header">
              <h3 className="card-title">Status</h3>
            </div>
            <div className="card-body space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-sm text-gray-600">Aktiv</span>
                <span className={`px-2 py-1 rounded-full text-xs font-medium ${
                  displayData.is_active ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'
                }`}>
                  {displayData.is_active ? 'Ja' : 'Nein'}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-sm text-gray-600">Erstellt am</span>
                <span className="text-sm text-gray-900">
                  {new Date(displayData.created_at).toLocaleDateString('de-DE')}
                </span>
              </div>
              {displayData.updated_at && (
                <div className="flex items-center justify-between">
                  <span className="text-sm text-gray-600">Aktualisiert am</span>
                  <span className="text-sm text-gray-900">
                    {new Date(displayData.updated_at).toLocaleDateString('de-DE')}
                  </span>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default SupplierDetailPage;
