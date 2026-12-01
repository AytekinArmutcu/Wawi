import React from 'react';
import { BelegStatus } from '../../shared/BelegStatusFeld';
import { statusOptionen } from '../../shared/belegStatus';

// Wörter aus `shared/belegStatus.js`, damit das Auswahlfeld wie die Pille spricht.
const STATUS_AUSWAHL = statusOptionen(['pending', 'ordered', 'delivered', 'completed']);

const euro = (wert) => new Intl.NumberFormat('de-DE', { style: 'currency', currency: 'EUR' }).format(wert || 0);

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
                  {STATUS_AUSWAHL.map(({ value, label }) => (
                    <option key={value} value={value}>{label}</option>
                  ))}
                </select>
              ) : (
                <BelegStatus status={order.status} stufe={vorgang} projekt={order.project_number} belegart="Bestellung" form="detail" />
              )}
            </div>
          </div>
          {/* `total_amount` ist der Nettobetrag. MwSt und Gesamtbetrag rechnet
              der Server beim Lesen wie auf dem Bestell-PDF (CLAUDE.md §5.5g);
              beim Bearbeiten stünden sie auf dem alten Stand und fehlen. */}
          <div>
            <label className="text-sm font-medium text-gray-500">Nettobetrag</label>
            <p className="mt-1 text-lg font-semibold" data-testid="order-net-total">
              {euro(editing ? editForm.total_amount : (order.net_total ?? order.total_amount))}
            </p>
          </div>
          {!editing && order.gross_total != null && (
            <>
              <div>
                <label className="text-sm font-medium text-gray-500">
                  MwSt. ({order.tax_rate ?? 0} %){order.tax_exempt ? ' – steuerfrei' : ''}
                </label>
                <p className="mt-1" data-testid="order-tax-total">{euro(order.tax_total)}</p>
              </div>
              <div>
                <label className="text-sm font-medium text-gray-500">Gesamtbetrag</label>
                <p className="mt-1 font-semibold" data-testid="order-gross-total">{euro(order.gross_total)}</p>
              </div>
            </>
          )}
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
