import React from 'react';
import { BelegStatus } from '../../shared/BelegStatusFeld';

const OrderDetailsCard = ({ order, editing, editForm, setEditForm, vorgang }) => {
  return (
    <div className="card">
      <div className="card-header">
        <h3 className="card-title">Bestelldetails</h3>
      </div>
      <div className="card-body space-y-4">
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="text-sm font-medium text-gray-500">Status</label>
            <div className="mt-1">
              {editing ? (
                <select
                  className="form-input w-full"
                  value={editForm.status}
                  onChange={(e) => setEditForm({ ...editForm, status: e.target.value })}
                >
                  <option value="pending">Offen</option>
                  <option value="ordered">Bestellt</option>
                  <option value="delivered">Geliefert</option>
                  <option value="completed">Abgeschlossen</option>
                </select>
              ) : (
                <BelegStatus status={order.status} stufe={vorgang} projekt={order.project_number} belegart="Bestellung" form="detail" />
              )}
            </div>
          </div>
          <div>
            <label className="text-sm font-medium text-gray-500">Gesamtbetrag</label>
            <p className="mt-1 text-lg font-semibold">
              {new Intl.NumberFormat('de-DE', { style: 'currency', currency: 'EUR' }).format(editing ? (editForm.total_amount || 0) : (order.total_amount || 0))}
            </p>
          </div>
          <div>
            <label className="text-sm font-medium text-gray-500">Erstellt am</label>
            <p className="mt-1">
              {new Date(order.created_at).toLocaleDateString('de-DE', { year: 'numeric', month: 'long', day: 'numeric' })}
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};

export default OrderDetailsCard;
