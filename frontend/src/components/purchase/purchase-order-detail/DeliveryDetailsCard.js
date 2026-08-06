import React from 'react';
import { Input } from '../../ui/input';

const DeliveryDetailsCard = ({ order, editing, editForm, setEditForm }) => {
  return (
    <div className="card">
      <div className="card-header">
        <h3 className="card-title">Lieferdetails</h3>
      </div>
      <div className="card-body space-y-3">
        {/* Lieferart */}
        <div>
          <label className="text-xs font-medium text-gray-500">Lieferart</label>
          {editing ? (
            <select
              className="form-input w-full mt-1"
              value={editForm.delivery_method || ''}
              onChange={(e) => setEditForm({ ...editForm, delivery_method: e.target.value })}
              data-testid="delivery-method-select"
            >
              <option value="">Standard</option>
              <option value="Abholung">Abholung</option>
              <option value="Spedition">Spedition</option>
              <option value="Paketdienst">Paketdienst</option>
              <option value="Express">Express</option>
              <option value="Selbstlieferung">Selbstlieferung</option>
            </select>
          ) : (
            <p className="text-sm mt-1">{order.delivery_method || 'Standard'}</p>
          )}
        </div>

        {/* Liefertermin */}
        <div>
          <label className="text-xs font-medium text-gray-500">Liefertermin</label>
          {editing ? (
            <Input
              type="date"
              className="w-full mt-1"
              value={editForm.delivery_date ? editForm.delivery_date.split('T')[0] : ''}
              onChange={(e) => setEditForm({ ...editForm, delivery_date: e.target.value })}
              data-testid="delivery-date-input"
            />
          ) : (
            <p className="text-sm mt-1">
              {order.delivery_date
                ? new Date(order.delivery_date).toLocaleDateString('de-DE')
                : 'Nach Vereinbarung'}
            </p>
          )}
        </div>

        {/* Versanddatum */}
        <div>
          <label className="text-xs font-medium text-gray-500">Versanddatum</label>
          {editing ? (
            <Input
              type="date"
              className="w-full mt-1"
              value={editForm.shipping_date ? editForm.shipping_date.split('T')[0] : ''}
              onChange={(e) => setEditForm({ ...editForm, shipping_date: e.target.value })}
              data-testid="shipping-date-input"
            />
          ) : (
            <p className="text-sm mt-1">
              {order.shipping_date
                ? new Date(order.shipping_date).toLocaleDateString('de-DE')
                : '-'}
            </p>
          )}
        </div>

        {/* Zahlungsfrist */}
        <div>
          <label className="text-xs font-medium text-gray-500">Zahlungsfrist</label>
          {editing ? (
            <select
              className="form-input w-full mt-1"
              value={editForm.payment_terms || ''}
              onChange={(e) => setEditForm({ ...editForm, payment_terms: e.target.value })}
              data-testid="payment-terms-select"
            >
              <option value="">30 Tage netto</option>
              <option value="Sofort">Sofort</option>
              <option value="7 Tage netto">7 Tage netto</option>
              <option value="14 Tage netto">14 Tage netto</option>
              <option value="30 Tage netto">30 Tage netto</option>
              <option value="60 Tage netto">60 Tage netto</option>
              <option value="Vorkasse">Vorkasse</option>
              <option value="Bei Lieferung">Bei Lieferung</option>
            </select>
          ) : (
            <p className="text-sm mt-1">{order.payment_terms || '30 Tage netto'}</p>
          )}
        </div>
      </div>
    </div>
  );
};

export default DeliveryDetailsCard;
