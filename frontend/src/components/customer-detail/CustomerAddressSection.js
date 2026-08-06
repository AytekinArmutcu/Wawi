import React from 'react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Plus, Trash2 } from 'lucide-react';

const COUNTRIES = [
  'Deutschland', 'Österreich', 'Schweiz', 'Niederlande', 'Belgien',
  'Frankreich', 'Dänemark', 'Schweden', 'Tschechien', 'Türkei'
];

const CountrySelect = ({ value, onChange, className }) => (
  <select className={className || 'form-input'} value={value || 'Deutschland'} onChange={onChange}>
    {COUNTRIES.map(c => <option key={c} value={c}>{c}</option>)}
  </select>
);

const CustomerAddressSection = ({
  editing, editForm, setEditForm, customer,
  addDeliveryAddress, updateDeliveryAddress, removeDeliveryAddress
}) => {
  const updateBillingField = (field, value) => {
    setEditForm({
      ...editForm,
      billing_address: {
        ...(editForm.billing_address || {}),
        address_type: 'billing',
        street: editForm.billing_address?.street || '',
        city: editForm.billing_address?.city || '',
        postal_code: editForm.billing_address?.postal_code || '',
        country: editForm.billing_address?.country || 'Deutschland',
        [field]: value
      }
    });
  };

  return (
    <>
      {/* Rechnungsadresse */}
      <div className="mt-8">
        <h3 className="text-lg font-medium mb-4">Rechnungsadresse</h3>
        {editing ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Input placeholder="Straße" value={editForm.billing_address?.street || ''} onChange={(e) => updateBillingField('street', e.target.value)} />
            <Input placeholder="Stadt" value={editForm.billing_address?.city || ''} onChange={(e) => updateBillingField('city', e.target.value)} />
            <Input placeholder="PLZ" value={editForm.billing_address?.postal_code || ''} onChange={(e) => updateBillingField('postal_code', e.target.value)} />
            <CountrySelect value={editForm.billing_address?.country} onChange={(e) => updateBillingField('country', e.target.value)} />
          </div>
        ) : (
          customer.billing_address ? (
            <div className="text-gray-900">
              <p>{customer.billing_address.street}</p>
              <p>{customer.billing_address.postal_code} {customer.billing_address.city}</p>
              <p>{customer.billing_address.country}</p>
            </div>
          ) : (
            <p className="text-gray-500">Keine Rechnungsadresse hinterlegt</p>
          )
        )}
      </div>

      {/* Lieferadressen */}
      <div className="mt-8">
        <div className="flex justify-between items-center mb-4">
          <h3 className="text-lg font-medium">Lieferadressen</h3>
          {editing && (
            <Button onClick={addDeliveryAddress} variant="outline" size="sm">
              <Plus className="h-4 w-4 mr-2" />Adresse hinzufügen
            </Button>
          )}
        </div>
        {editing ? (
          <div className="space-y-4">
            {editForm.delivery_addresses?.map((address, index) => (
              <div key={index} className="border border-gray-200 rounded-lg p-4">
                <div className="flex justify-between items-center mb-2">
                  <h4 className="font-medium">Lieferadresse {index + 1}</h4>
                  <Button onClick={() => removeDeliveryAddress(index)} variant="outline" size="sm">
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
                <div className="grid grid-cols-2 gap-4">
                  <Input placeholder="Straße" value={address.street || ''} onChange={(e) => updateDeliveryAddress(index, 'street', e.target.value)} />
                  <Input placeholder="Stadt" value={address.city || ''} onChange={(e) => updateDeliveryAddress(index, 'city', e.target.value)} />
                  <Input placeholder="PLZ" value={address.postal_code || ''} onChange={(e) => updateDeliveryAddress(index, 'postal_code', e.target.value)} />
                  <CountrySelect value={address.country} onChange={(e) => updateDeliveryAddress(index, 'country', e.target.value)} />
                </div>
              </div>
            ))}
          </div>
        ) : (
          customer.delivery_addresses?.length > 0 ? (
            <div className="space-y-4">
              {customer.delivery_addresses.map((address, index) => (
                <div key={index} className="border border-gray-200 rounded-lg p-4">
                  <h4 className="font-medium mb-2">Lieferadresse {index + 1}</h4>
                  <div className="text-gray-900">
                    <p>{address.street}</p>
                    <p>{address.postal_code} {address.city}</p>
                    <p>{address.country}</p>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-gray-500">Keine Lieferadressen hinterlegt</p>
          )
        )}
      </div>
    </>
  );
};

export default CustomerAddressSection;
