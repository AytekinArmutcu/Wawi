import React from 'react';
import { BelegStatus } from '../../shared/BelegStatusFeld';
import { useVorgaenge } from '../../shared/useVorgaenge';
import { statusOptionen } from '../../shared/belegStatus';

// Wörter aus `shared/belegStatus.js`, damit das Auswahlfeld wie die Pille spricht.
const STATUS_AUSWAHL = statusOptionen(['pending', 'ordered', 'completed', 'cancelled']);

const PurchaseInquiryStatusCard = ({ purchaseInquiry, editing, editForm, setEditForm, displayItemsCount }) => {
  const vorgaenge = useVorgaenge([purchaseInquiry.project_number], purchaseInquiry.status);
  return (
  <div className="card">
    <div className="card-body">
      <div className="grid grid-cols-4 gap-4">
        <div>
          <p className="text-sm text-gray-600">Status</p>
          {editing ? (
            <select
              className="form-input mt-1"
              value={editForm.status}
              onChange={(e) => setEditForm({ ...editForm, status: e.target.value })}
              data-testid="status-select"
            >
              {STATUS_AUSWAHL.map(({ value, label }) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          ) : (
            <BelegStatus status={purchaseInquiry.status} stufe={vorgaenge[purchaseInquiry.project_number]} projekt={purchaseInquiry.project_number} belegart="Einkaufsanfrage" form="detail" />
          )}
        </div>
        <div>
          <p className="text-sm text-gray-600">Erstellt am</p>
          <p className="font-medium">{new Date(purchaseInquiry.created_at).toLocaleDateString('de-DE')}</p>
        </div>
        <div>
          <p className="text-sm text-gray-600">Anzahl Positionen</p>
          <p className="font-medium">{displayItemsCount}</p>
        </div>
        <div>
          <p className="text-sm text-gray-600">Letzte &Auml;nderung</p>
          <p className="font-medium">
            {purchaseInquiry.updated_at ? new Date(purchaseInquiry.updated_at).toLocaleDateString('de-DE') : '-'}
          </p>
        </div>
      </div>
    </div>
  </div>
  );
};

export default PurchaseInquiryStatusCard;
