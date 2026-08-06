import React from 'react';
import { Input } from '../ui/input';

const CustomerBasicFields = ({ editing, editForm, setEditForm, customer }) => (
  <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
    {/* Grunddaten */}
    <div className="space-y-4">
      <h3 className="text-lg font-medium">Grunddaten</h3>
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">Kundennummer</label>
        {editing ? (
          <Input value={editForm.customer_number || ''} onChange={(e) => setEditForm({ ...editForm, customer_number: e.target.value })} />
        ) : (
          <p className="text-gray-900">{customer.customer_number}</p>
        )}
      </div>
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">Unternehmen</label>
        {editing ? (
          <Input value={editForm.company || ''} onChange={(e) => setEditForm({ ...editForm, company: e.target.value })} />
        ) : (
          <p className="text-gray-900">{customer.company || '-'}</p>
        )}
      </div>
      <div className="grid grid-cols-2 gap-4">
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Vorname</label>
          {editing ? (
            <Input value={editForm.first_name || ''} onChange={(e) => setEditForm({ ...editForm, first_name: e.target.value })} />
          ) : (
            <p className="text-gray-900">{customer.first_name}</p>
          )}
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Nachname</label>
          {editing ? (
            <Input value={editForm.last_name || ''} onChange={(e) => setEditForm({ ...editForm, last_name: e.target.value })} />
          ) : (
            <p className="text-gray-900">{customer.last_name}</p>
          )}
        </div>
      </div>
    </div>

    {/* E-Mail-Adressen */}
    <div className="space-y-4">
      <h3 className="text-lg font-medium">E-Mail-Adressen</h3>
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">E-Mail für Auftragsbestätigungen</label>
        {editing ? (
          <Input type="email" value={editForm.email_order_confirmation || ''} onChange={(e) => setEditForm({ ...editForm, email_order_confirmation: e.target.value })} />
        ) : (
          <p className="text-gray-900">{customer.email_order_confirmation || '-'}</p>
        )}
      </div>
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">E-Mail für Rechnungen</label>
        {editing ? (
          <Input type="email" value={editForm.email_invoices || ''} onChange={(e) => setEditForm({ ...editForm, email_invoices: e.target.value })} />
        ) : (
          <p className="text-gray-900">{customer.email_invoices || '-'}</p>
        )}
      </div>
    </div>
  </div>
);

export default CustomerBasicFields;
